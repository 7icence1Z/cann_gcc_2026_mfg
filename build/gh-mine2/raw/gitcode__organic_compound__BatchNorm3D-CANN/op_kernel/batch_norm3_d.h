/*!
 * \file batch_norm3_d.h
 * \brief BatchNorm3D 算子 kernel 类定义
 *
 * 方案（correctness baseline，与 docs/implementation_plan.md 一致）：
 *   - 按 C 切核：每核独占通道区间 [cBegin, cEnd)，一通道统计只在一核完成，无跨核通信
 *   - 中心化两遍统计：pass1 求 sum -> mean；pass2 求 sum((x-mean)^2) -> var；
 *     pass3 归一化 + 仿射写回。与 numpy golden 算法同构，规避灾难性抵消
 *   - 统计全程 fp32；fp16 输入先 Cast 到 fp32 缓冲，输出前 Cast 回 fp16
 *   - 所有 vector 指令按 <=64 元素分块调用（单 repeat=256B 约束），mask 处理尾块
 *   - GM<->UB 搬运一律 DataCopyPad（精确字节长度，任意对齐安全）
 */

#ifndef BATCHNORM3D_H
#define BATCHNORM3D_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "batch_norm3_d_tiling_data.h"
#include "batch_norm3_d_tiling_key.h"

namespace NsBatchNorm3D {

using namespace AscendC;

constexpr int32_t BUFFER_NUM = 2;
constexpr int32_t ELEMS_PER_REPEAT = 64;   // fp32 域：vector 指令单 repeat = 64 元素（256B fp32）
constexpr int32_t MATH_BUF_ELEMS = 128;    // 512B：ReduceSum dst(32B) + tmp(256B) + 标量计算区

template <typename T>
class BatchNorm3D {
public:
    __aicore__ inline BatchNorm3D(){};

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR scale, GM_ADDR offset, GM_ADDR y, GM_ADDR save_mean, GM_ADDR save_variance, const BatchNorm3DTilingData* tilingData);
    __aicore__ inline void Process();

private:
    // ---- TBuf -> LocalTensor 视图（TBuf 不能直接当 tensor 用） ----
    __aicore__ inline LocalTensor<float> AccBuf() { return accBuf_.Get<float>(); }
    __aicore__ inline LocalTensor<float> SqBuf() { return sqBuf_.Get<float>(); }
    __aicore__ inline LocalTensor<float> WorkF32() { return workF32_.Get<float>(); }
    __aicore__ inline LocalTensor<float> MathBuf() { return mathBuf_.Get<float>(); }

    // ---- 分块 vector 工具（fp32 域，每调用 <=64 元素） ----
    // 参数统一 const&（与 AscendC 官方 API 一致），允许传 TBuf::Get<>() 临时视图
    __aicore__ inline void VecDuplicate(const LocalTensor<float>& dst, float v, int32_t count);
    __aicore__ inline void VecAdds(const LocalTensor<float>& dst, const LocalTensor<float>& src, float scalar, int32_t count);
    __aicore__ inline void VecMuls(const LocalTensor<float>& dst, const LocalTensor<float>& src, float scalar, int32_t count);
    __aicore__ inline void VecMul(const LocalTensor<float>& dst, const LocalTensor<float>& src0, const LocalTensor<float>& src1, int32_t count);
    __aicore__ inline void VecAdd(const LocalTensor<float>& dst, const LocalTensor<float>& src0, const LocalTensor<float>& src1, int32_t count);
    __aicore__ inline void VecCastF32FromHalf(const LocalTensor<float>& dst, const LocalTensor<half>& src, int32_t count);
    __aicore__ inline void VecCastHalfFromF32(const LocalTensor<half>& dst, const LocalTensor<float>& src, int32_t count);
    // 分块 ReduceSum：src 前 count 元素求和返回标量
    __aicore__ inline float VecReduceSum(const LocalTensor<float>& src, int32_t count);
    // 标量 1/sqrt(v)：vector 单元计算（Sqrt+Reciprocal），v<=0 返回 0
    __aicore__ inline float VecInvSqrt(float v);

    // ---- 三遍扫描的 tile 处理 ----
    // pass1：tile 加载到 UB（fp32 域）后累加进 accBuf_
    __aicore__ inline void Pass1AccumulateTile(int64_t base, int64_t off, int32_t len);
    // pass2：tile 中心化后平方，累加进 accBuf_
    __aicore__ inline void Pass2AccumulateTile(int64_t base, int64_t off, int32_t len, float mean);
    // pass3：tile 仿射后写回 GM
    __aicore__ inline void Pass3WriteTile(int64_t base, int64_t off, int32_t len, float mean, float a, float offsetC);

private:
    TPipe pipe;
    TQue<QuePosition::VECIN, BUFFER_NUM> inputQueueX_;
    TQue<QuePosition::VECOUT, BUFFER_NUM> outputQueueY_;
    TBuf<QuePosition::VECCALC> workF32_;   // fp16 路径的 f32 计算缓冲（fp32 路径不使用）
    TBuf<QuePosition::VECCALC> sqBuf_;     // 平方缓冲
    TBuf<QuePosition::VECCALC> accBuf_;    // 跨 tile 累加器
    TBuf<QuePosition::VECCALC> mathBuf_;   // ReduceSum dst/tmp + 标量计算

    GlobalTensor<T> inputGMX_;
    GlobalTensor<T> outputGMY_;
    GlobalTensor<float> scaleGm_;
    GlobalTensor<float> offsetGm_;
    GlobalTensor<float> meanGm_;
    GlobalTensor<float> varGm_;

    int64_t n_ = 0;
    int64_t c_ = 0;
    int64_t dhw_ = 0;
    int64_t s_ = 0;
    int64_t ubFactor_ = 1;
    int64_t channelsPerCore_ = 1;
    float eps_ = 1e-5f;
    int64_t blockIdx_ = 0;
    uint32_t evtVToS_ = 0;
};

/* ===================== 分块 vector 工具 ===================== */

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecDuplicate(const LocalTensor<float>& dst, float v, int32_t count)
{
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        // 块步长 1（32B）、repeat 步长 8（256B）→ 连续布局
        Duplicate<float, false>(dst, v, MASK_PLACEHOLDER, static_cast<uint8_t>(full), 1, 8);
    }
    if (tail > 0) {
        Duplicate(dst[full * ELEMS_PER_REPEAT], v, tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecAdds(const LocalTensor<float>& dst, const LocalTensor<float>& src, float scalar, int32_t count)
{
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Adds<float, false>(dst, src, scalar, MASK_PLACEHOLDER, static_cast<uint8_t>(full), UnaryRepeatParams());
    }
    if (tail > 0) {
        Adds(dst[full * ELEMS_PER_REPEAT], src[full * ELEMS_PER_REPEAT], scalar, tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecMuls(const LocalTensor<float>& dst, const LocalTensor<float>& src, float scalar, int32_t count)
{
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Muls<float, false>(dst, src, scalar, MASK_PLACEHOLDER, static_cast<uint8_t>(full), UnaryRepeatParams());
    }
    if (tail > 0) {
        Muls(dst[full * ELEMS_PER_REPEAT], src[full * ELEMS_PER_REPEAT], scalar, tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecMul(const LocalTensor<float>& dst, const LocalTensor<float>& src0, const LocalTensor<float>& src1, int32_t count)
{
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Mul<float, false>(dst, src0, src1, MASK_PLACEHOLDER, static_cast<uint8_t>(full), BinaryRepeatParams());
    }
    if (tail > 0) {
        Mul(dst[full * ELEMS_PER_REPEAT], src0[full * ELEMS_PER_REPEAT], src1[full * ELEMS_PER_REPEAT], tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecAdd(const LocalTensor<float>& dst, const LocalTensor<float>& src0, const LocalTensor<float>& src1, int32_t count)
{
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Add<float, false>(dst, src0, src1, MASK_PLACEHOLDER, static_cast<uint8_t>(full), BinaryRepeatParams());
    }
    if (tail > 0) {
        Add(dst[full * ELEMS_PER_REPEAT], src0[full * ELEMS_PER_REPEAT], src1[full * ELEMS_PER_REPEAT], tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecCastF32FromHalf(const LocalTensor<float>& dst, const LocalTensor<half>& src, int32_t count)
{
    // dst 为 fp32：单 repeat = 64 个 dst 元素（256B）
    // src 为 half：每 repeat 消费 128B = 4 块 → srcRepStride=4（默认 8 会让检查按 256B 步长算越界）
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Cast<float, half, false>(dst, src, RoundMode::CAST_NONE, MASK_PLACEHOLDER,
                                 static_cast<uint8_t>(full), UnaryRepeatParams{1, 1, 8, 4});
    }
    if (tail > 0) {
        Cast(dst[full * ELEMS_PER_REPEAT], src[full * ELEMS_PER_REPEAT], RoundMode::CAST_NONE, tail);
    }
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::VecCastHalfFromF32(const LocalTensor<half>& dst, const LocalTensor<float>& src, int32_t count)
{
    // vcvt 单 repeat = 64 个 dst 元素（固定）：dst half 64 元素 = 128B = 4 块 → dstRepStride=4；
    // src fp32 64 元素 = 256B = 8 块 → srcRepStride=8
    int32_t full = count / ELEMS_PER_REPEAT;
    int32_t tail = count % ELEMS_PER_REPEAT;
    if (full > 0) {
        Cast<half, float, false>(dst, src, RoundMode::CAST_RINT, MASK_PLACEHOLDER,
                                 static_cast<uint8_t>(full), UnaryRepeatParams{1, 1, 4, 8});
    }
    if (tail > 0) {
        Cast(dst[full * ELEMS_PER_REPEAT], src[full * ELEMS_PER_REPEAT], RoundMode::CAST_RINT, tail);
    }
}

template <typename T>
__aicore__ inline float BatchNorm3D<T>::VecReduceSum(const LocalTensor<float>& src, int32_t count)
{
    float total = 0.0f;
    int32_t off = 0;
    while (off < count) {
        int32_t chunk = (count - off) > ELEMS_PER_REPEAT ? ELEMS_PER_REPEAT : (count - off);
        // dst 区 [0,32)，tmp 区 [32,96)（256B），ReduceSum 内部完成 V->S 同步
        ReduceSum(MathBuf()[0], src[off], MathBuf()[32], chunk);
        total += MathBuf().GetValue(0);
        off += chunk;
    }
    return total;
}

template <typename T>
__aicore__ inline float BatchNorm3D<T>::VecInvSqrt(float v)
{
    if (v <= 0.0f) {
        return 0.0f;  // var+eps <= 0：a=scale*0=0，y 恒等于 offset，规避 0/0
    }
    // 注意 1：不能用 Reciprocal/Rsqrt 求倒数——910B 上二者是低精度近似
    // （CPU 模拟实测 Reciprocal 相对误差可达 2.3e-1，Rsqrt 约 2e-3），
    // 会直接放大为 y 的失败误差。Sqrt + 全精度 Div 实测相对误差 8.5e-8，
    // 与 numpy 的 1.0/sqrt() 路径数值同构。
    // 注意 2：vector 指令 dst 地址必须 32B 对齐（CPU debug 强制检查），
    // 标量计算区用 [0]（偏移 0）与 [8]（偏移 32B），不能用 [1] 这类非对齐下标。
    Duplicate(MathBuf()[0], v, 1);                    // [0] = v
    Sqrt(MathBuf()[0], MathBuf()[0], 1);              // [0] = sqrt(v)
    Duplicate(MathBuf()[8], 1.0f, 1);                 // [8] = 1.0
    Div(MathBuf()[8], MathBuf()[8], MathBuf()[0], 1); // [8] = 1.0 / sqrt(v)
    SetFlag<HardEvent::V_S>(evtVToS_);
    WaitFlag<HardEvent::V_S>(evtVToS_);
    return MathBuf().GetValue(8);
}

/* ===================== Init / Process ===================== */

template <typename T>
__aicore__ inline void BatchNorm3D<T>::Init(GM_ADDR x, GM_ADDR scale, GM_ADDR offset, GM_ADDR y, GM_ADDR save_mean, GM_ADDR save_variance, const BatchNorm3DTilingData* tilingData)
{
    n_ = tilingData->n;
    c_ = tilingData->c;
    dhw_ = tilingData->dhw;
    s_ = tilingData->s;
    ubFactor_ = tilingData->ubFactor;
    channelsPerCore_ = tilingData->channelsPerCore;
    eps_ = tilingData->eps;

    inputGMX_.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(x), n_ * c_ * dhw_);
    outputGMY_.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(y), n_ * c_ * dhw_);
    scaleGm_.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(scale), c_);
    offsetGm_.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(offset), c_);
    meanGm_.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(save_mean), c_);
    varGm_.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(save_variance), c_);

    pipe.InitBuffer(inputQueueX_, BUFFER_NUM, static_cast<uint32_t>(ubFactor_ * sizeof(T)));
    pipe.InitBuffer(outputQueueY_, BUFFER_NUM, static_cast<uint32_t>(ubFactor_ * sizeof(T)));
    pipe.InitBuffer(accBuf_, static_cast<uint32_t>(ubFactor_ * sizeof(float)));
    pipe.InitBuffer(sqBuf_, static_cast<uint32_t>(ubFactor_ * sizeof(float)));
    if constexpr (std::is_same<T, half>::value) {
        pipe.InitBuffer(workF32_, static_cast<uint32_t>(ubFactor_ * sizeof(float)));
    }
    pipe.InitBuffer(mathBuf_, MATH_BUF_ELEMS * sizeof(float));

    blockIdx_ = GetBlockIdx();
    evtVToS_ = pipe.FetchEventID(HardEvent::V_S);
}

// pass1：加载 tile（fp32 域）并累加到 accBuf_
template <typename T>
__aicore__ inline void BatchNorm3D<T>::Pass1AccumulateTile(int64_t base, int64_t off, int32_t len)
{
    LocalTensor<T> in = inputQueueX_.AllocTensor<T>();
    DataCopyPad(in, inputGMX_[base + off], DataCopyExtParams{1, static_cast<uint32_t>(len * sizeof(T)), 0, 0, 0},
        DataCopyPadExtParams<T>{});
    inputQueueX_.EnQue(in);
    in = inputQueueX_.DeQue<T>();
    if constexpr (std::is_same<T, half>::value) {
        VecCastF32FromHalf(WorkF32(), in, len);
        VecAdd(AccBuf(), WorkF32(), AccBuf(), len);
    } else {
        VecAdd(AccBuf(), in, AccBuf(), len);
    }
    inputQueueX_.FreeTensor(in);
}

// pass2：加载 tile，中心化（-mean）后平方，累加到 accBuf_
template <typename T>
__aicore__ inline void BatchNorm3D<T>::Pass2AccumulateTile(int64_t base, int64_t off, int32_t len, float mean)
{
    LocalTensor<T> in = inputQueueX_.AllocTensor<T>();
    DataCopyPad(in, inputGMX_[base + off], DataCopyExtParams{1, static_cast<uint32_t>(len * sizeof(T)), 0, 0, 0},
        DataCopyPadExtParams<T>{});
    inputQueueX_.EnQue(in);
    in = inputQueueX_.DeQue<T>();
    if constexpr (std::is_same<T, half>::value) {
        VecCastF32FromHalf(WorkF32(), in, len);
        VecAdds(WorkF32(), WorkF32(), -mean, len);           // 中心化
        VecMul(SqBuf(), WorkF32(), WorkF32(), len);          // 平方（独立缓冲）
        VecAdd(AccBuf(), SqBuf(), AccBuf(), len);
    } else {
        VecAdds(in, in, -mean, len);                         // 中心化（in 就地，GM 数据不受影响）
        VecMul(SqBuf(), in, in, len);
        VecAdd(AccBuf(), SqBuf(), AccBuf(), len);
    }
    inputQueueX_.FreeTensor(in);
}

// pass3：加载 tile，y = (x - mean)*a + offsetC，cast 回 T 后写回 GM
// 注意：必须用中心化形式 (x-mean)*a + offset，不能用 x*a + b（b=offset-mean*a）——
// 大均值通道下 x*a 与 b 是同量级大数，相减发生灾难性相消（fp32 实测误差 ~3e-3），
// golden（numpy）是中心化形式，二者必须数值同构。
template <typename T>
__aicore__ inline void BatchNorm3D<T>::Pass3WriteTile(int64_t base, int64_t off, int32_t len, float mean, float a, float offsetC)
{
    LocalTensor<T> in = inputQueueX_.AllocTensor<T>();
    DataCopyPad(in, inputGMX_[base + off], DataCopyExtParams{1, static_cast<uint32_t>(len * sizeof(T)), 0, 0, 0},
        DataCopyPadExtParams<T>{});
    inputQueueX_.EnQue(in);
    in = inputQueueX_.DeQue<T>();

    LocalTensor<T> out = outputQueueY_.AllocTensor<T>();
    if constexpr (std::is_same<T, half>::value) {
        VecCastF32FromHalf(WorkF32(), in, len);
        VecAdds(WorkF32(), WorkF32(), -mean, len);      // 中心化
        VecMuls(WorkF32(), WorkF32(), a, len);          // * (scale/sqrt(var+eps))
        VecAdds(WorkF32(), WorkF32(), offsetC, len);    // + offset
        VecCastHalfFromF32(out, WorkF32(), len);
    } else {
        VecAdds(out, in, -mean, len);
        VecMuls(out, out, a, len);
        VecAdds(out, out, offsetC, len);
    }
    outputQueueY_.EnQue(out);
    out = outputQueueY_.DeQue<T>();
    DataCopyPad(outputGMY_[base + off], out, DataCopyExtParams{1, static_cast<uint32_t>(len * sizeof(T)), 0, 0, 0});
    outputQueueY_.FreeTensor(out);
    inputQueueX_.FreeTensor(in);
}

template <typename T>
__aicore__ inline void BatchNorm3D<T>::Process()
{
    int64_t cBegin = blockIdx_ * channelsPerCore_;
    int64_t cEnd = cBegin + channelsPerCore_;
    if (cEnd > c_) {
        cEnd = c_;
    }
    if (cBegin >= c_) {
        return;  // 空核直接退出（无任何跨核同步，不会死锁）
    }

    for (int64_t cIdx = cBegin; cIdx < cEnd; ++cIdx) {
        // ---------- pass1: sum ----------
        VecDuplicate(AccBuf(), 0.0f, static_cast<int32_t>(ubFactor_));
        for (int64_t nIdx = 0; nIdx < n_; ++nIdx) {
            int64_t base = (nIdx * c_ + cIdx) * dhw_;
            for (int64_t off = 0; off < dhw_; off += ubFactor_) {
                int32_t len = static_cast<int32_t>((dhw_ - off) > ubFactor_ ? ubFactor_ : (dhw_ - off));
                Pass1AccumulateTile(base, off, len);
            }
        }
        float sum = VecReduceSum(AccBuf(), static_cast<int32_t>(ubFactor_));
        float mean = sum / static_cast<float>(s_);

        // ---------- pass2: 中心化平方和 ----------
        VecDuplicate(AccBuf(), 0.0f, static_cast<int32_t>(ubFactor_));
        for (int64_t nIdx = 0; nIdx < n_; ++nIdx) {
            int64_t base = (nIdx * c_ + cIdx) * dhw_;
            for (int64_t off = 0; off < dhw_; off += ubFactor_) {
                int32_t len = static_cast<int32_t>((dhw_ - off) > ubFactor_ ? ubFactor_ : (dhw_ - off));
                Pass2AccumulateTile(base, off, len, mean);
            }
        }
        float sqSum = VecReduceSum(AccBuf(), static_cast<int32_t>(ubFactor_));
        float var = sqSum / static_cast<float>(s_);
        if (var < 0.0f) {
            var = 0.0f;  // 浮点舍入导致的小负值截 0
        }

        // ---------- per-channel 参数与统计量写回 ----------
        float scaleC = scaleGm_.GetValue(cIdx);
        float offsetC = offsetGm_.GetValue(cIdx);
        float invStd = VecInvSqrt(var + eps_);
        float a = scaleC * invStd;
        // 统计量写回必须走 UB->GM DataCopyPad（MTE2 有缓存一致性保证）。
        // 不能用 GlobalTensor::SetValue（标量直写 GM 无 flush）——真机实测
        // 部分通道的 save_mean/save_variance 不落盘（非确定性，CPU 模拟无缓存测不出）。
        // [96] 偏移 384B、[104] 偏移 416B，均 32B 对齐。
        Duplicate(MathBuf()[96], mean, 1);
        DataCopyPad(meanGm_[cIdx], MathBuf()[96], DataCopyExtParams{1, 4, 0, 0, 0});
        Duplicate(MathBuf()[104], var, 1);
        DataCopyPad(varGm_[cIdx], MathBuf()[104], DataCopyExtParams{1, 4, 0, 0, 0});

        // ---------- pass3: 中心化 + 归一化 + 仿射 ----------
        for (int64_t nIdx = 0; nIdx < n_; ++nIdx) {
            int64_t base = (nIdx * c_ + cIdx) * dhw_;
            for (int64_t off = 0; off < dhw_; off += ubFactor_) {
                int32_t len = static_cast<int32_t>((dhw_ - off) > ubFactor_ ? ubFactor_ : (dhw_ - off));
                Pass3WriteTile(base, off, len, mean, a, offsetC);
            }
        }
    }
}

} // namespace NsBatchNorm3D
#endif // BATCHNORM3D_H
