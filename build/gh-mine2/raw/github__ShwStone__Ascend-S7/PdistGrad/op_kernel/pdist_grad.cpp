#include "kernel_inc.h"

class PdistGradKernel {
  public:
    __aicore__ inline void Init(GM_ADDR grad, GM_ADDR input, GM_ADDR pdist, GM_ADDR out, int N,
                                int M, float p) {
        InitSocState();

        grad_global.SetGlobalBuffer((__gm__ float *)grad, N * (N - 1) / 2);
        input_global.SetGlobalBuffer((__gm__ float *)input, N * M);
        pdist_global.SetGlobalBuffer((__gm__ float *)pdist, N * (N - 1) / 2);
        out_global.SetGlobalBuffer((__gm__ float *)out, N * M);

        this->N = N;
        this->M = M;
        this->p = p;
    }
    __aicore__ inline void Process() {
        int residue = N % GetBlockNum();
        int count, begin;
        int is_more = -1;

        int Mtile = min(4096, M);
        int Mpad  = (Mtile * 4 + 31) / 32 * 32 / 4;

        if (residue > GetBlockNum() / 2 || Mpad >= M) {
            int extra = (GetBlockIdx() < residue ? 1 : 0);
            count     = N / GetBlockNum() + extra;
            begin     = count * GetBlockIdx() + (1 - extra) * residue;
        } else {
            int extra = min(residue, (GetBlockIdx() + 1) / 2);
            count     = N / GetBlockNum();
            begin     = count * GetBlockIdx() + extra;
            if (GetBlockIdx() < residue * 2) is_more = GetBlockIdx() % 2;
        }

        // assert(count <= 4);

        int ub_pos = 0, max_count = count + (is_more != -1 ? 1 : 0);

        LocalTensor<float> x(TPosition::VECIN, ub_pos, Mpad * max_count);
        ub_pos += Mpad * max_count * 4;

        LocalTensor<float> res(TPosition::VECOUT, ub_pos, Mpad * max_count);
        ub_pos += Mpad * max_count * 4;

        LocalTensor<float> y[2] = {
            LocalTensor<float>(TPosition::VECIN, ub_pos, Mpad),
            LocalTensor<float>(TPosition::VECIN, ub_pos + Mpad * 4, Mpad),
        };
        ub_pos += Mpad * 2 * 4;

        LocalTensor<float> sub_buf(TPosition::VECCALC, ub_pos, Mpad);
        ub_pos += Mpad * 4;
        LocalTensor<float> abs_buf(TPosition::VECCALC, ub_pos, Mpad);
        ub_pos += Mpad * 4;

        PRINTF("count: %d\n"
               "begin: %d\n"
               "is_more: %d\n",
               count, begin, is_more);

        for (int pos = 0; pos < M; pos += Mpad) {
            if (is_more == 0 && pos == 0) count++;
            if (is_more == 1 && pos != 0) begin--, count++;

            PRINTF("pos: %d\n"
                   "begin: %d\n"
                   "count: %d\n",
                   pos, begin, count);

            int real_len = min(Mpad, M - pos);
            int pad_len  = (real_len * 4 + 31) / 32 * 32 / 4;
            {
                uint32_t          srcStride    = (M - real_len) * 4;
                uint32_t          dstStride    = (Mpad - pad_len) * 4 / 32;
                uint8_t           rightPadding = (pad_len - real_len);
                DataCopyExtParams copyParams{SCAST<uint16_t>(count), SCAST<uint32_t>(real_len * 4),
                                             srcStride, dstStride, 0};
                DataCopyPadExtParams<float> padParams{true, 0, rightPadding, 0.0f};
                DataCopyPad(x, input_global[begin * M + pos], copyParams, padParams);
            }
            Duplicate(res, 0.0f, Mpad * count);
            PipeBarrier<PIPE_ALL>();
            for (int i = 0; i < N; i += BUFFER_NUM) {
                for (int j = 0; j < BUFFER_NUM; j++) {
                    int iter = (i + j);
                    if (iter >= N) break;

                    bool set_backward  = (iter + BUFFER_NUM < N);
                    bool wait_backward = (iter >= BUFFER_NUM);

                    if (wait_backward) WaitFlag<HardEvent::V_MTE2>(j);
                    DataCopy(y[j], input_global[iter * M + pos], pad_len);

                    SetFlag<HardEvent::MTE2_V>(j);
                    WaitFlag<HardEvent::MTE2_V>(j);

                    for (int k = 0; k < count; k++) {
                        if (iter == begin + k) continue;
                        int id = calc_id(iter, begin + k);
                        if (p == 1) {
                            float dy = grad_global(id);
                            Sub(sub_buf, x[k * Mpad], y[j], pad_len);
                            Abs(abs_buf, sub_buf, pad_len);
                            Div(sub_buf, sub_buf, abs_buf, pad_len);
                            Axpy(res[k * Mpad], sub_buf, dy, pad_len);
                        } else if (p == 2) {
                            float dy    = grad_global(id);
                            float pdist = pdist_global(id);
                            Sub(sub_buf, x[k * Mpad], y[j], pad_len);
                            Axpy(res[k * Mpad], sub_buf, dy / pdist, pad_len);
                        } else if (p == 3) {
                            float dy    = grad_global(id);
                            float pdist = pdist_global(id);
                            Sub(sub_buf, x[k * Mpad], y[j], pad_len);
                            Abs(abs_buf, sub_buf, pad_len);
                            Mul(sub_buf, sub_buf, abs_buf, pad_len);
                            Axpy(res[k * Mpad], sub_buf, dy / pdist / pdist, pad_len);
                        } else {
                            float dy    = grad_global(id);
                            float pdist = pdist_global(id);
                            Sub(sub_buf, x[k * Mpad], y[j], pad_len);
                            Abs(abs_buf, sub_buf, pad_len);

                            Muls(abs_buf, abs_buf, 1.0f / pdist, pad_len);
                            Ln(abs_buf, abs_buf, pad_len);
                            Muls(abs_buf, abs_buf, (p - 2), pad_len);
                            Exp(abs_buf, abs_buf, pad_len);

                            Mul(sub_buf, sub_buf, abs_buf, pad_len);
                            Axpy(res[k * Mpad], sub_buf, dy / pdist, pad_len);
                        }
                    }
                    if (set_backward) SetFlag<HardEvent::V_MTE2>(j);
                }
            }
            PipeBarrier<PIPE_ALL>();
            {
                uint32_t          srcStride = (Mpad - pad_len) * 4 / 32;
                uint32_t          dstStride = (M - real_len) * 4;
                DataCopyExtParams copyParams{SCAST<uint16_t>(count), SCAST<uint32_t>(real_len * 4),
                                             srcStride, dstStride, 0};
                DataCopyPad(out_global[begin * M + pos], res, copyParams);
            }
            PipeBarrier<PIPE_ALL>();
            if (is_more == 0 && pos == 0) count--;
            if (is_more == 1 && pos != 0) begin++, count--;
        }
    }

  private:
    __aicore__ inline int calc_id(int i, int j) {
        if (i > j) {
            int k = i;
            i     = j;
            j     = k;
        }
        return (N - 1 + N - i) * i / 2 + j - i - 1;
        // n - 1 + ... + n - i + j - i - 1
    }
    GlobalTensor<float> grad_global, input_global, pdist_global, out_global;
    int                 N, M;
    float               p;
};

extern "C" __global__ __aicore__ void pdist_grad(GM_ADDR grad, GM_ADDR input, GM_ADDR pdist,
                                                 GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    GET_TILING_DATA(tiling_data, tiling);
    PdistGradKernel op;
    op.Init(grad, input, pdist, out, tiling_data.vector_count, tiling_data.vector_length,
            tiling_data.p);
    op.Process();
}