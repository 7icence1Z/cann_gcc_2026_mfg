#include "kernel_inc.h"

template <class T> class KernelSoftplus {
  public:
    __aicore__ inline KernelSoftplus() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, float beta, int length, int tile_length) {
        InitSocState();

        tile_len   = tile_length;
        tile_num   = (length / tile_len);
        last_len   = length - tile_len * tile_num;
        this->beta = beta;
        if (last_len > 0) tile_num++;
        else last_len = tile_len;

        x_global.SetGlobalBuffer((__gm__ T *)x, length);
        y_global.SetGlobalBuffer((__gm__ T *)y, length);
    }
    __aicore__ inline void Process() {
        LocalTensor<T> x_local[MANUAL_BUFFER_NUM] = {
            LocalTensor<T>(TPosition::VECIN, 0, tile_len),
            LocalTensor<T>(TPosition::VECIN, tile_len * 2 * sizeof(calc_t<T>), tile_len),
        };
        LocalTensor<T> y_local[MANUAL_BUFFER_NUM] = {
            LocalTensor<T>(TPosition::VECOUT, tile_len * sizeof(calc_t<T>), tile_len),
            LocalTensor<T>(TPosition::VECOUT, tile_len * 3 * sizeof(calc_t<T>), tile_len),
        };

        for (int i = 0; i < tile_num; i += MANUAL_BUFFER_NUM) {
            for (int j = 0; j < MANUAL_BUFFER_NUM; j++) {
                // ================ BEGIN Tiling ================
                int tile = i + j;
                if (tile >= tile_num) break;
                int cur_len = (tile == tile_num - 1) ? last_len : tile_len;

                bool set_backward  = (tile + MANUAL_BUFFER_NUM < tile_num);
                bool wait_backward = (tile >= MANUAL_BUFFER_NUM);
                // ================ END Tiling ================
                if (wait_backward) WaitFlag<HardEvent::V_MTE2>(j);
                // ================ BEGIN CopyIn ================
                int cast_offset = (is_casting<T> ? tile_len : 0);
                DataCopy(x_local[j][cast_offset], x_global[tile * tile_len], cur_len);
                // ================ END CopyIn ================
                SetFlag<HardEvent::MTE2_V>(j);
                if (wait_backward) WaitFlag<HardEvent::MTE3_V>(j);
                WaitFlag<HardEvent::MTE2_V>(j);
                // ================ BEGIN Compute ================
                using U     = calc_t<T>;
                auto x_calc = VCAST(U, x_local[j]);
                auto y_calc = VCAST(U, y_local[j]);
                if constexpr (is_casting<T>)
                    Cast(x_calc, x_local[j][cast_offset], RoundMode::CAST_NONE, cur_len);

                // in type U
                if (beta == 1) {
                    Exp(y_calc, x_calc, cur_len);
                    if constexpr (is_same_v<U, float>)
                        if (set_backward) SetFlag<HardEvent::V_MTE2>(j);
                    Adds(y_calc, y_calc, SCAST<U>(1), cur_len);
                    Ln(y_calc, y_calc, cur_len);
                } else {
                    Muls(y_calc, x_calc, SCAST<U>(beta), cur_len);
                    if constexpr (is_same_v<U, float>)
                        if (set_backward) SetFlag<HardEvent::V_MTE2>(j);
                    Exp(y_calc, y_calc, cur_len);
                    Adds(y_calc, y_calc, SCAST<U>(1), cur_len);
                    Ln(y_calc, y_calc, cur_len);
                    Muls(y_calc, y_calc, SCAST<U>(1 / beta), cur_len);
                }
                if constexpr (!is_same_v<U, float>) {
                    Max(y_calc, x_calc, y_calc, cur_len);
                    if (set_backward) SetFlag<HardEvent::V_MTE2>(j);
                }

                if constexpr (is_casting<T>)
                    Cast(y_local[j], y_calc, RoundMode::CAST_RINT, cur_len);
                // ================ END Compute ================
                SetFlag<HardEvent::V_MTE3>(j);
                WaitFlag<HardEvent::V_MTE3>(j);
                // ================ BEGIN CopyOut ================
                DataCopy(y_global[tile * tile_len], y_local[j], cur_len);
                if (set_backward) SetFlag<HardEvent::MTE3_V>(j);
                // ================ END CopyOut ================
            }
        }
    }

  private:
    GlobalTensor<T> x_global;
    GlobalTensor<T> y_global;

    int   tile_num;
    int   tile_len;
    int   last_len;
    float beta;
};

extern "C" __global__ __aicore__ void softplus(GM_ADDR x, GM_ADDR y, GM_ADDR workspace,
                                               GM_ADDR tiling) {
    GET_TILING_DATA(tiling_data, tiling);
    KernelSoftplus<DTYPE_X> op;

    op.Init(x, y, tiling_data.beta, tiling_data.length, tiling_data.tile_length);
    op.Process();
}
