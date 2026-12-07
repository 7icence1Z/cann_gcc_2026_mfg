#include "kernel_inc.h"

template <class T> class KernelFmax {
  public:
    __aicore__ inline KernelFmax() {}
    __aicore__ inline void Init(GM_ADDR input, GM_ADDR other, GM_ADDR out, int64_t iterations,
                                int64_t tile_len, int64_t iter_per_vec, int64_t real_res,
                                int64_t pad_res, int64_t *input_shape, int64_t *other_shape) {

        InitSocState();

        for (int i = 0; i < MAX_SHAPE; i++) {
            input_stride[i] = (input_shape[i] < other_shape[i] ? 0 : 1);
            other_stride[i] = (other_shape[i] < input_shape[i] ? 0 : 1);
            out_shape[i]    = max(input_shape[i], other_shape[i]);
        }

        int64_t xprod = 1, yprod = 1, oprod = 1;
        for (int i = DIM_LAST - 1; i >= 0; i--) {
            input_prod[i] = xprod;
            other_prod[i] = yprod;
            out_prod[i]   = oprod;
            xprod *= input_shape[i];
            yprod *= other_shape[i];
            oprod *= out_shape[i];
        }
        int64_t iprod = 1;
        for (int i = DIM_LAST - 1; i >= 0; i--) {
            if (!input_stride[i]) {
                iter_prod_input_order[i] = iprod;
                iprod *= out_shape[i];
            }
        }
        iter_prod_input_order[DIM_LAST] = iprod;
        iprod *= iter_per_vec;
        for (int i = DIM_LAST - 1; i >= 0; i--) {
            if (input_stride[i]) {
                iter_prod_input_order[i] = iprod;
                iprod *= out_shape[i];
            }
        }

        input_prod[DIM_LAST] = input_shape[DIM_LAST];
        other_prod[DIM_LAST] = other_shape[DIM_LAST];
        out_prod[DIM_LAST]   = max(input_shape[DIM_LAST], other_shape[DIM_LAST]);

        input_global.SetGlobalBuffer((__gm__ T *)input, xprod * input_prod[DIM_LAST]);
        other_global.SetGlobalBuffer((__gm__ T *)other, yprod * other_prod[DIM_LAST]);
        out_global.SetGlobalBuffer((__gm__ T *)out, oprod * out_prod[DIM_LAST]);

        this->tile_len     = tile_len;
        this->iterations   = iterations;
        this->iter_per_vec = iter_per_vec;
        this->real_res     = real_res;
        this->pad_res      = pad_res;

        PRINTF("tile_len:       %ld\n"
               "iterations:     %ld\n"
               "iter_per_vec:   %ld\n"
               "real_res:       %ld\n"
               "pad_res:        %ld\n",
               tile_len, iterations, iter_per_vec, real_res, pad_res);

        PRINTF("out_shape:              (%ld, %ld, %ld, %ld)\n"
               "iter_prod_input_order:  (%ld, %ld, %ld, %ld)\n",
               out_shape[0], out_shape[1], out_shape[2], out_shape[3], iter_prod_input_order[0],
               iter_prod_input_order[1], iter_prod_input_order[2], iter_prod_input_order[3]);
    }
    __aicore__ inline void Process() {
        int64_t type_size = max(sizeof(T), 2), scale = type_size / sizeof(T);
        int64_t buffer_num = (out_shape[DIM_LAST] > 8192 ? 1 : 2);

        LocalTensor<T> input_local[2] = {
            LocalTensor<T>(TPosition::VECIN, 0 * tile_len * type_size, tile_len * scale),
            LocalTensor<T>(TPosition::VECIN, 2 * (buffer_num - 1) * tile_len * type_size,
                           tile_len * scale),
        };
        LocalTensor<T> other_local[2] = {
            LocalTensor<T>(TPosition::VECIN, 1 * tile_len * type_size, tile_len * scale),
            LocalTensor<T>(TPosition::VECIN, (1 + 2 * (buffer_num - 1)) * tile_len * type_size,
                           tile_len * scale),
        };
        LocalTensor<T> out_local[2] = {
            LocalTensor<T>(TPosition::VECOUT, 1 * tile_len * type_size, tile_len * scale),
            LocalTensor<T>(TPosition::VECOUT, (1 + 2 * (buffer_num - 1)) * tile_len * type_size,
                           tile_len * scale),
        };
        int64_t pre_input_iter[2] = {-1, -1};

        int64_t iter_begin      = GetBlockIdx();
        int64_t iter_buf_step   = GetBlockNum();
        int64_t iter_total_step = iter_buf_step * buffer_num;

        for (int64_t i = iter_begin; i < iterations; i += iter_total_step) {
            for (int j = 0; j < buffer_num; j++) {
                // ================= BEGIN Tiling =================
                int64_t iter = i + j * iter_buf_step;
                if (iter >= iterations) break;

                int64_t input_vec, other_vec, out_vec, tile;
                calc_vec(iter, input_vec, other_vec, out_vec, tile);
                int64_t input_iter = iter_per_vec * input_vec + tile * input_stride[DIM_LAST];

                bool    is_last  = (tile == iter_per_vec - 1);
                int64_t cur_len  = is_last ? pad_res : tile_len;
                int64_t real_len = is_last ? real_res : tile_len;
                int64_t offset   = tile * tile_len;

                int64_t input_len   = (input_stride[DIM_LAST] ? cur_len : block_n<T>);
                int64_t other_len   = (other_stride[DIM_LAST] ? cur_len : block_n<T>);
                int64_t cast_offset = (is_bit_8<T> ? tile_len : 0);

                bool wait_backward = (iter >= iter_total_step);
                bool set_backward  = (iter + iter_total_step < iterations);
                // ================= END Tiling =================
                PRINTF("iter:       %ld\n"
                       "input_vec:  %ld\n"
                       "other_vec:  %ld\n"
                       "out_vec:    %ld\n"
                       "tile:       %ld\n"
                       "input_iter: %ld\n",
                       iter, input_vec, other_vec, out_vec, tile, input_iter);
                // ================= BEGIN CopyIn =================
                if (wait_backward) WaitFlag<HardEvent::MTE3_MTE2>(j);
                if (input_iter != pre_input_iter[j]) {
                    DataCopy(input_local[j][cast_offset],
                             input_global[input_vec * input_prod[DIM_LAST] +
                                          offset * input_stride[DIM_LAST]],
                             input_len);
                }
                DataCopy(other_local[j][cast_offset],
                         other_global[other_vec * other_prod[DIM_LAST] +
                                      offset * other_stride[DIM_LAST]],
                         other_len);
                // ================= END CopyIn =================
                SetFlag<HardEvent::MTE2_V>(j);
                WaitFlag<HardEvent::MTE2_V>(j);
                // ================= BEGIN Compute =================
                using U         = std::conditional_t<is_bit_8<T>, float16_t,
                                                     std::conditional_t<is_bit_64<T>, int32_t, T>>;
                auto input_calc = VCAST(U, input_local[j]);
                auto other_calc = VCAST(U, other_local[j]);
                auto out_calc   = VCAST(U, out_local[j]);
                if constexpr (is_bit_64<T>) {
                    for (int64_t k = 0; k < cur_len; k++) {
                        T x             = input_local[j](k * input_stride[DIM_LAST]);
                        T y             = other_local[j](k * other_stride[DIM_LAST]);
                        out_local[j](k) = max(x, y);
                    }
                } else {
                    if constexpr (is_bit_8<T>) {
                        if (input_iter != pre_input_iter[j]) {
                            Cast(input_calc, input_local[j][tile_len], RoundMode::CAST_NONE,
                                 input_len);
                        }
                        Cast(other_calc, other_local[j][tile_len], RoundMode::CAST_NONE, other_len);
                    }

                    if (input_stride[DIM_LAST] && other_stride[DIM_LAST])
                        Max(out_calc, input_calc, other_calc, cur_len);
                    else if (input_stride[DIM_LAST])
                        Maxs(out_calc, input_calc, SCAST<U>(other_calc(0)), cur_len);
                    else Maxs(out_calc, other_calc, SCAST<U>(input_calc(0)), cur_len);

                    if constexpr (is_bit_8<T>)
                        Cast(out_local[j], out_calc, RoundMode::CAST_RINT, cur_len);
                }
                // ================= END Compute =================
                SetFlag<HardEvent::V_MTE3>(j);
                WaitFlag<HardEvent::V_MTE3>(j);
                // ================= BEGIN CopyOut =================
                int64_t contentSize = real_len * sizeof(T);
                int64_t alignSize   = cur_len * sizeof(T);
                int64_t srcStride   = (alignSize - (contentSize + 31) / 32 * 32) / 32;
                int64_t pos         = out_vec * out_prod[DIM_LAST] + offset;

                DataCopyExtParams copyParams{SCAST<uint16_t>(1), SCAST<uint32_t>(contentSize),
                                             SCAST<uint32_t>(srcStride), 0, 0};
                DataCopyPad(out_global[pos], out_local[j], copyParams);
                // ================= END CopyOut =================
                pre_input_iter[j] = input_iter;
                if (set_backward) SetFlag<HardEvent::MTE3_MTE2>(j);
            }
        }
    }

  private:
    __aicore__ inline void calc_vec(int64_t iter, int64_t &input_vec, int64_t &other_vec,
                                    int64_t &out_vec, int64_t &tile) {
        input_vec = other_vec = out_vec = 0;
        for (int i = 0; i < DIM_LAST; i++) {
            if (input_stride[i]) {
                int64_t id = iter / iter_prod_input_order[i];
                iter %= iter_prod_input_order[i];
                input_vec += id * input_prod[i];
                other_vec += id * other_stride[i] * other_prod[i];
                out_vec += id * out_prod[i];
            }
        }
        tile = iter / iter_prod_input_order[DIM_LAST];
        iter %= iter_prod_input_order[DIM_LAST];
        for (int i = 0; i < DIM_LAST; i++) {
            if (!input_stride[i]) {
                int64_t id = iter / iter_prod_input_order[i];
                iter %= iter_prod_input_order[i];
                other_vec += id * other_stride[i] * other_prod[i];
                out_vec += id * out_prod[i];
            }
        }
    }

  private:
    GlobalTensor<T> input_global, other_global;
    GlobalTensor<T> out_global;

    int64_t tile_len;
    int64_t iterations, iter_per_vec;
    int64_t real_res, pad_res;
    int64_t out_prod[MAX_SHAPE], input_prod[MAX_SHAPE], other_prod[MAX_SHAPE],
        iter_prod_input_order[MAX_SHAPE], out_shape[MAX_SHAPE];
    int8_t input_stride[MAX_SHAPE], other_stride[MAX_SHAPE];
};

extern "C" __global__ __aicore__ void fmax(GM_ADDR input, GM_ADDR other, GM_ADDR out,
                                           GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    GET_TILING_DATA(tiling_data, tiling);

    using input_t = reduce_t<DTYPE_INPUT>;
    KernelFmax<input_t> op;

    if (!tiling_data.iter_idx) {
        op.Init(input, other, out, tiling_data.iterations, tiling_data.tile_length,
                tiling_data.iter_per_vector, tiling_data.real_residue, tiling_data.pad_residue,
                tiling_data.input_shape, tiling_data.other_shape);
    } else {
        op.Init(other, input, out, tiling_data.iterations, tiling_data.tile_length,
                tiling_data.iter_per_vector, tiling_data.real_residue, tiling_data.pad_residue,
                tiling_data.other_shape, tiling_data.input_shape);
    }
    op.Process();
}
