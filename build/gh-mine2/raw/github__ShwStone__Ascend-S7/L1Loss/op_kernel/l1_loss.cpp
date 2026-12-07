#include "kernel_inc.h"

inline __aicore__ void ReduceSum255(const LocalTensor<float> &res, const LocalTensor<float> &x,
                                    int64_t len) {
    int64_t repeats = len / repeat_n<float>;
    int64_t count   = repeats / 255;

    for (int64_t i = 0; i < count; i++) {
        int64_t pos = i * 255 * repeat_n<float>;
        WholeReduceSum(x[pos], x[pos], 64, 255, 1, 1, 8);
        Add(res, res, x[pos], 255);
    }

    int64_t residue = repeats - count * 255;
    if (residue) {
        int64_t pos = count * 255 * repeat_n<float>;
        WholeReduceSum(x[pos], x[pos], 64, residue, 1, 1, 8);
        Add(res, res, x[pos], residue);
    }

    residue = len - repeats * repeat_n<float>;
    if (residue) {
        int64_t pos = repeats * repeat_n<float>;
        Add(res, res, x[pos], residue);
    }
}

inline __aicore__ void L1LossScalar(const LocalTensor<float> &out, const LocalTensor<float> &x,
                                    const LocalTensor<float> &y, int64_t len) {

    Adds(out, x, -SCAST<float>(y(0)), len);
    Abs(out, out, len);
}

inline __aicore__ void L1LossFull(const LocalTensor<float> &out, const LocalTensor<float> &x,
                                  const LocalTensor<float> &y, int64_t len) {
    Sub(out, x, y, len);
    Abs(out, out, len);
}

template <class T> class KernelL1Loss {
  public:
    __aicore__ inline KernelL1Loss() {}
    __aicore__ inline void Init(GM_ADDR input, GM_ADDR other, GM_ADDR out, int64_t iterations,
                                int64_t tile_len, int64_t iter_per_vec, int64_t real_res,
                                int64_t pad_res, int64_t *input_shape, int64_t *other_shape,
                                char reduction) {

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

        this->total_len = oprod * out_prod[DIM_LAST];
        int64_t out_buf = (reduction == 'n') ? total_len : 1;
        this->tot_div   = 1.0f / SCAST<float>(total_len);

        input_global.SetGlobalBuffer((__gm__ T *)input, xprod * input_prod[DIM_LAST]);
        other_global.SetGlobalBuffer((__gm__ T *)other, yprod * other_prod[DIM_LAST]);
        out_global.SetGlobalBuffer((__gm__ T *)out, out_buf);

        this->tile_len     = tile_len;
        this->iterations   = iterations;
        this->iter_per_vec = iter_per_vec;
        this->real_res     = real_res;
        this->pad_res      = pad_res;
        this->reduction    = reduction;

        PRINTF("tile_len:       %ld\n"
               "iterations:     %ld\n"
               "iter_per_vec:   %ld\n"
               "real_res:       %ld\n"
               "pad_res:        %ld\n",
               tile_len, iterations, iter_per_vec, real_res, pad_res);

        PRINTF("out_shape:     (%ld, %ld, %ld, %ld)\n"
               "input_stride:  (%ld, %ld, %ld, %ld)\n"
               "other_stride:  (%ld, %ld, %ld, %ld)\n",
               out_shape[0], out_shape[1], out_shape[2], out_shape[3], input_stride[0],
               input_stride[1], input_stride[2], input_stride[3], other_stride[0], other_stride[1],
               other_stride[2], other_stride[3]);
    }
    __aicore__ inline void Process() {
        auto res_float = LocalTensor<float>(TPosition::VECCALC, 0, 256);
        Duplicate(res_float, 0.0f, 256);
        PipeBarrier<PIPE_ALL>();

        int64_t scale = 4 / sizeof(T), buffer_num = 2;

        LocalTensor<T> input_local[2] = {
            LocalTensor<T>(TPosition::VECIN, 1024 + 0 * tile_len * 4, tile_len * scale),
            LocalTensor<T>(TPosition::VECIN, 1024 + 2 * tile_len * 4, tile_len * scale),
        };
        LocalTensor<T> other_local[2] = {
            LocalTensor<T>(TPosition::VECIN, 1024 + 1 * tile_len * 4, tile_len * scale),
            LocalTensor<T>(TPosition::VECIN, 1024 + 3 * tile_len * 4, tile_len * scale),
        };
        LocalTensor<T> out_local[2] = {
            LocalTensor<T>(TPosition::VECOUT, 1024 + 1 * tile_len * 4, tile_len * scale),
            LocalTensor<T>(TPosition::VECOUT, 1024 + 3 * tile_len * 4, tile_len * scale),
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
                int64_t cast_offset = (is_casting<T> ? tile_len : 0);

                bool wait_backward = (iter >= iter_total_step);
                bool set_backward  = (iter + iter_total_step < iterations);
                // ================= END Tiling =================
                PRINTF("iter:       %ld\n"
                       "tile:       %ld\n"
                       "input_iter: %ld\n"
                       "cur_len:    %ld\n"
                       "real_len:   %ld\n"
                       "offset:     %ld\n",
                       iter, tile, input_iter, cur_len, real_len, offset);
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
                auto input_calc = VCAST(float, input_local[j]);
                auto other_calc = VCAST(float, other_local[j]);
                auto out_calc   = VCAST(float, out_local[j]);
                if constexpr (is_casting<T>) {
                    if (input_iter != pre_input_iter[j]) {
                        Cast(input_calc, input_local[j][tile_len], RoundMode::CAST_NONE, input_len);
                    }
                    Cast(other_calc, other_local[j][tile_len], RoundMode::CAST_NONE, other_len);
                }
                if (input_stride[DIM_LAST] && other_stride[DIM_LAST])
                    L1LossFull(out_calc, input_calc, other_calc, cur_len);
                else if (input_stride[DIM_LAST])
                    L1LossScalar(out_calc, input_calc, other_calc, cur_len);
                else L1LossScalar(out_calc, other_calc, input_calc, cur_len);

                if (reduction == 'n') {
                    if constexpr (is_casting<T>)
                        Cast(out_local[j], out_calc, RoundMode::CAST_RINT, cur_len);
                } else {
                    if (reduction == 'm') Muls(out_calc, out_calc, tot_div, cur_len);
                    ReduceSum255(res_float, out_calc, real_len);
                }
                // ================= END Compute =================
                SetFlag<HardEvent::V_MTE3>(j);
                WaitFlag<HardEvent::V_MTE3>(j);
                // ================= BEGIN CopyOut =================
                if (reduction == 'n') {
                    int64_t contentSize = real_len * sizeof(T);
                    int64_t alignSize   = cur_len * sizeof(T);
                    int64_t srcStride   = (alignSize - (contentSize + 31) / 32 * 32) / 32;
                    int64_t pos         = out_vec * out_prod[DIM_LAST] + offset;

                    DataCopyExtParams copyParams{SCAST<uint16_t>(1), SCAST<uint32_t>(contentSize),
                                                 SCAST<uint32_t>(srcStride), 0, 0};
                    DataCopyPad(out_global[pos], out_local[j], copyParams);
                }
                // ================= END CopyOut =================
                pre_input_iter[j] = input_iter;
                if (set_backward) SetFlag<HardEvent::MTE3_MTE2>(j);
            }
        }
        PipeBarrier<PIPE_ALL>();
        if (reduction != 'n') {
            WholeReduceSum(res_float, res_float, 64, 4, 1, 1, 8);
            res_float(0) = res_float(0) + res_float(1) + res_float(2) + res_float(3);
            if constexpr (is_casting<T>) {
                auto res_local = VCAST(T, res_float);
                Cast(res_local, res_float, RoundMode::CAST_RINT, block_n<float>);
                out_global(0) = res_local(0);
            } else out_global(0) = res_float(0);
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
    int64_t total_len;
    float   tot_div;
    char    reduction;
    int64_t out_prod[MAX_SHAPE], input_prod[MAX_SHAPE], other_prod[MAX_SHAPE],
        iter_prod_input_order[MAX_SHAPE], out_shape[MAX_SHAPE];
    int8_t input_stride[MAX_SHAPE], other_stride[MAX_SHAPE];
};

extern "C" __global__ __aicore__ void l1_loss(GM_ADDR x, GM_ADDR target, GM_ADDR y,
                                              GM_ADDR workspace, GM_ADDR tiling) {
    GET_TILING_DATA(tiling_data, tiling);
    KernelL1Loss<DTYPE_X> op;

    if (!tiling_data.iter_idx) {
        op.Init(x, target, y, tiling_data.iterations, tiling_data.tile_length,
                tiling_data.iter_per_vector, tiling_data.real_residue, tiling_data.pad_residue,
                tiling_data.input_shape, tiling_data.other_shape, tiling_data.reduction);
    } else {
        op.Init(target, x, y, tiling_data.iterations, tiling_data.tile_length,
                tiling_data.iter_per_vector, tiling_data.real_residue, tiling_data.pad_residue,
                tiling_data.other_shape, tiling_data.input_shape, tiling_data.reduction);
    }
    op.Process();
}
//12933.761
//12891.168