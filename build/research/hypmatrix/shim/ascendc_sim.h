// =====================================================================
// hypmatrix —— 参数化 AscendC 模拟层（H1/H2/H3/H4 四个真机语义假设全部做成运行期开关）
//
// 纪律（AGENTS.md §9⑤、用户任务书）：
//   * 这里**不许**把任何一个假设硬编码成"真相"：四个开关的默认值只是"仓内证据支持的那一档"，
//     每一次跑都必须由 argv 显式给出（run.py 就是这么干的），日志里带 combo 标签。
//   * 本文件只做"位语义/落点语义"的模拟，**不模拟**：真机非法访存(RE)、向量精度以外的
//     NaN/次正规细节、SetFlag/WaitFlag 时序（全部退化为顺序执行的 no-op）。
//   * 出处：桩骨架照抄 build/research/veckernel/vec_shim2.h（同一套 192 KiB UB + LocalTensor 视图），
//     新增的只有三个参数化点 + 标量 mask 的 WholeReduceMax 重载。
//
// 四个假设的语义定义（每条都写清"另一种可能"到底是什么）：
//   H1 `WholeReduceMax(dst, src, uint64_t mask, rep, dstRepStride, srcBlkStride, srcRepStride)`
//      标量 mask：0 = COUNT（mask 当"每 repeat 取前 mask 个元素"，64 ⇒ 全 64 个）
//                1 = BIT  （mask 当 64 位位型，第 e 位选第 e 个元素 ⇒ 64 = bit6 ⇒ 只选元素 6）
//   H2 `WholeReduceMax(..., const uint64_t* mask, ...)` 指针 mask（本包传 {~0ull, 0ull}）：
//      0 = LOW64   （mask[0] = 元素 0..63 的位型；mask[1] = 64..127 ⇒ 全选 64 个）
//      1 = HIGH64  （mask[0] = 元素 64..127，mask[1] = 0..63 ⇒ 选**空集**）
//      2 = PERREP  （repeat r 用 mask[r]：r=0 全选，r>=1 读到数组外 ⇒ 按 0 处理，选空集）
//   H3 结果落点：0 = dense（第 r 次 repeat 落 dst[2r] 值 / dst[2r+1] 索引，pinv_stable.h:1146 的一手先例）
//               1 = strided8（落 dst[8r] / dst[8r+1]，v133 当初的读法）
//   H4 `Gather(dst, src, srcOffset, srcBaseAddr, count)` 基址域：
//      0 = BYTE   （下标 = (srcBaseAddr + srcOffset[i]) / sizeof(T)，仓内三处互证）
//      1 = ELEMENT（下标 = srcBaseAddr + srcOffset[i]，元素域）
//      ELEMENT 档在真机上会读到 UB 里**别的平面**的数据（不是 x 的坐标）⇒ d2 全错 ⇒ 门可能漏。
//      本模拟器照真机行为：按 UB 内的字节偏移去读（越出 192 KiB 才计 OOB 并读 0），
//      这样 H4=ELEMENT 的失败是"读错数据"的结构性失败，不是靠人造哨兵值造出来的。
// =====================================================================
#ifndef HYPMATRIX_ASCENDC_SIM_H
#define HYPMATRIX_ASCENDC_SIM_H

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>

// ---------------------------------------------------------------- 假设开关
struct HypCfg {
    int h1;   // 0=COUNT 1=BIT
    int h2;   // 0=LOW64 1=HIGH64 2=PERREP
    int h3;   // 0=dense2r 1=strided8r
    int h4;   // 0=BYTE 1=ELEMENT
};

struct HypStats {
    long long wrmax_calls = 0;   // WholeReduceMax 调用次数
    long long wrmax_sel0 = 0;    // 选中 0 个元素的 repeat 次数（门必关的那些）
    long long gather_calls = 0;
    long long gather_elem_oob = 0;   // H4=ELEMENT 时越出 192 KiB UB 的读
};

static HypCfg   g_hyp{0, 0, 0, 0};
static HypStats g_hstats;
static int32_t  g_block_num = 1;
static int32_t  g_block_idx = 0;

// 192 KiB UB（A2 每 AIV 核）
static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(64)));

// UB 清零：每跑一条用例前调用。
//   为什么可以清零而不是"留随机垃圾"：UNWRITTEN 的 gate 槽在真机上是 UB 垃圾，
//   垃圾 > 0 只会**多开**块（多花标量复核），垃圾 <= 0 等价于清零。
//   ⇒ 清零是"最保守"的建模（对门超集性质最不利的那一侧），且可复现。
static inline void HypResetUb() {
    std::memset(g_vec_ub, 0, sizeof(g_vec_ub));
}

// ---------------------------------------------------------------- 伪 CANN 环境
typedef unsigned char *GM_ADDR;
#define __aicore__
#define __gm__
#define __global__

#define KERNEL_TYPE_AIV_ONLY 0
#define KERNEL_TASK_TYPE_DEFAULT(x)
#define REGISTER_TILING_DEFAULT(T)
#define GET_TILING_DATA_WITH_STRUCT(T, v, p) T v {}

namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
template <int32_t P> inline void PipeBarrier() {}

enum class TPosition { VECCALC = 0, VECIN = 1, VECOUT = 2 };
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5,
                       MTE2_MTE3 = 6, S_MTE3 = 7, V_MTE2b = 8 };
template <HardEvent E> inline void SetFlag(int32_t) {}
template <HardEvent E> inline void WaitFlag(int32_t) {}

inline int32_t GetBlockNum() { return ::g_block_num; }
inline int32_t GetBlockIdx() { return ::g_block_idx; }

template <typename T>
struct LocalTensor {
    T *p;
    uint32_t len;
    LocalTensor() : p(nullptr), len(0) {}
    LocalTensor(TPosition, uint32_t addr, uint32_t tileSize)
        : p(reinterpret_cast<T *>(::g_vec_ub + addr)), len(tileSize) {}
    LocalTensor operator[](uint32_t pos) const {
        LocalTensor r;
        r.p = p + pos;
        r.len = (len > pos ? len - pos : 0);
        return r;
    }
    T GetValue(uint32_t i) const { return p[i]; }
    void SetValue(uint32_t i, T v) { p[i] = v; }

    // [v338] 官方 kernel 的 `maskUint8.ReinterpretCast<uint32_t>()`：位压缩掩码的形态转换
    template <typename U>
    LocalTensor<U> ReinterpretCast() const {
        LocalTensor<U> r;
        r.p = reinterpret_cast<U *>(p);
        r.len = (uint32_t)(len / (uint32_t)sizeof(U));
        return r;
    }
};

template <typename T>
struct GlobalTensor {
    T *p;
    GlobalTensor() : p(nullptr) {}
    void SetGlobalBuffer(T *ptr) { p = ptr; }
    void SetGlobalBuffer(T *ptr, uint32_t) { p = ptr; }
    GlobalTensor operator[](uint32_t off) const { GlobalTensor r; r.p = p + off; return r; }
};

// ---- 搬运 ----
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = v;
}

// ---- 逐元素 ----
template <typename T>
inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] + s;
}
template <typename T>
inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] * s;
}
template <typename T>
inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] > s ? src.p[i] : s;
}
template <typename T>
inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] < s ? src.p[i] : s;
}
template <typename T>
inline void Add(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] + s1.p[i];
}
template <typename T>
inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] * s1.p[i];
}
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] - s1.p[i];
}

// ---- Gather（H4 参数化）----
// 真机行为建模：无论哪种基址域，最终都变成"以 UB 内的字节偏移去取一个 T"。
//   BYTE    : byte = srcBaseAddr + srcOffset[i]
//   ELEMENT : byte = (srcBaseAddr + srcOffset[i]) * sizeof(T)
// 越出 192 KiB 才计 OOB 并读 0（真机是未定义，这里给一个确定值，不影响结论方向）。
template <typename T>
inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {
    ++::g_hstats.gather_calls;
    const unsigned char *base_all = ::g_vec_ub;
    const unsigned char *src_byte = reinterpret_cast<const unsigned char *>(src.p);
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t off = srcOffset.GetValue(i);
        int64_t byte;
        if (::g_hyp.h4 == 0) {
            byte = (int64_t)srcBaseAddr + (int64_t)off;
        } else {
            byte = ((int64_t)srcBaseAddr + (int64_t)off) * (int64_t)sizeof(T);
        }
        const int64_t pos = (int64_t)(src_byte - base_all) + byte;
        if (pos >= 0 && pos + (int64_t)sizeof(T) <= (int64_t)sizeof(::g_vec_ub)) {
            std::memcpy(&dst.p[i], base_all + pos, sizeof(T));
        } else {
            ++::g_hstats.gather_elem_oob;
            dst.p[i] = (T)0;
        }
    }
}

// ---- WholeReduceMax 公共核 ----
// sel[e] = 1 表示第 e 个元素被 mask 选中（e < 64）。
// 落点：slot = r * dstRepStride * (H3 ? 8 : 2)；值在 slot，索引（uint32 位型）在 slot+1。
template <typename T>
inline void HypReduceImpl(LocalTensor<T> &dst, const LocalTensor<T> &src, int32_t repeatTimes,
                          int32_t dstRepStride, int32_t srcBlkStride, int32_t srcRepStride,
                          const uint8_t *sel, bool with_idx) {
    (void)srcBlkStride;
    ++::g_hstats.wrmax_calls;
    const int32_t per = srcRepStride * 8;          // 每个 repeat 跨过的元素数（32B 块 = 8 个 fp32）
    const int32_t mul = (::g_hyp.h3 == 0) ? 2 : 8;
    for (int32_t r = 0; r < repeatTimes; ++r) {
        // 该 repeat 的 mask 选择（H2=PERREP 时逐 repeat 变；其余情况同一组 sel）
        uint8_t s64[64];
        if (sel == nullptr) { for (int e = 0; e < 64; ++e) s64[e] = 0; }
        else { for (int e = 0; e < 64; ++e) s64[e] = sel[e]; }
        int any = 0;
        for (int e = 0; e < 64; ++e) any += s64[e];
        if (!any) ++::g_hstats.wrmax_sel0;
        const int32_t off = r * per;
        T mx = (T)(-3.4028234663852886e38f);
        uint32_t mi = 0u;
        for (int e = 0; e < 64; ++e) {
            if (!s64[e]) continue;
            const T v = src.p[off + e];
            if (v > mx) { mx = v; mi = (uint32_t)e; }
        }
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * (uint32_t)mul;
        dst.p[slot] = mx;
        if (with_idx) {
            if (sizeof(T) == 4u) {
                std::memcpy(&dst.p[slot + 1u], &mi, 4u);
            } else {
                dst.p[slot + 1u] = (T)mi;
            }
        }
    }
}

// H1：标量 mask
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, uint64_t mask,
                          int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                          int32_t srcRepStride) {
    uint8_t sel[64];
    if (::g_hyp.h1 == 0) {                       // COUNT：前 mask 个
        uint64_t cnt = mask > 64u ? 64u : mask;
        for (int e = 0; e < 64; ++e) sel[e] = (e < (int)cnt) ? 1 : 0;
    } else {                                     // BIT：第 e 位选第 e 个
        for (int e = 0; e < 64; ++e) sel[e] = (uint8_t)((mask >> e) & 1ull);
    }
    HypReduceImpl<T>(dst, src, repeatTimes, dstRepStride, srcBlkStride, srcRepStride, sel, true);
}

// H2：指针 mask（本包传 {~0ull, 0ull}）
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                          int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                          int32_t srcRepStride) {
    ++::g_hstats.wrmax_calls;
    const int32_t per = srcRepStride * 8;
    const int32_t mul = (::g_hyp.h3 == 0) ? 2 : 8;
    for (int32_t r = 0; r < repeatTimes; ++r) {
        uint64_t w0 = 0ull, w1 = 0ull;
        if (::g_hyp.h2 == 0) {                    // LOW64：mask[0] = 元素 0..63
            w0 = mask[0];
            w1 = mask[1];
        } else if (::g_hyp.h2 == 1) {             // HIGH64：mask[0] = 元素 64..127
            w0 = mask[1];
            w1 = mask[0];
        } else {                                  // PERREP：repeat r 用 mask[r]
            if (r == 0) { w0 = mask[0]; w1 = mask[1]; }
            else if (r == 1) { w0 = mask[1]; w1 = 0ull; }
            else { w0 = 0ull; w1 = 0ull; }
        }
        (void)w1;                                 // 一个 repeat 只有 64 个元素 ⇒ 高位字在本形态下无用
        int any = 0;
        for (int e = 0; e < 64; ++e) any += (int)((w0 >> e) & 1ull);
        if (!any) ++::g_hstats.wrmax_sel0;
        const int32_t off = r * per;
        T mx = (T)(-3.4028234663852886e38f);
        uint32_t mi = 0u;
        for (int e = 0; e < 64; ++e) {
            if (!((w0 >> e) & 1ull)) continue;
            const T v = src.p[off + e];
            if (v > mx) { mx = v; mi = (uint32_t)e; }
        }
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * (uint32_t)mul;
        dst.p[slot] = mx;
        if (sizeof(T) == 4u) {
            std::memcpy(&dst.p[slot + 1u], &mi, 4u);
        } else {
            dst.p[slot + 1u] = (T)mi;
        }
    }
}

// ======== [v338] 官方 DrivingSDK 路线用到的三个 API（CompareScalar + GatherMask + CreateVecIndex）========
//   一手：build/refhunt/_driving/kernels__op_kernel__radius.cpp L141-169。
//   桩只保证**行为等价**：掩码 LSB-first（bit k <-> 第 k 个元素），GatherMask 按下标升序压紧。
//   共享桩不带计数器；计数版见 build/research/2dtile/shim2dt.h。
enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };

inline uint32_t ShimMaskBit(uint32_t i) { return i & 31u; }

inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src, float scalar,
                          CMPMODE m, uint32_t calCount) {
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    for (uint32_t i = 0; i < calCount; ++i) {
        const float a = src.p[i];
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  scalar); break;
            case CMPMODE::LE: r = (a <= scalar); break;
            case CMPMODE::GT: r = (a >  scalar); break;
            case CMPMODE::GE: r = (a >= scalar); break;
            case CMPMODE::EQ: r = (a == scalar); break;
            case CMPMODE::NE: r = (a != scalar); break;
            default:          r = false;         break;
        }
        if (r) { w32[i >> 5] |= (1u << ShimMaskBit(i)); }
    }
}

struct GatherMaskParams {
    uint8_t  src1Pattern;
    uint8_t  src0BlockStride;
    uint16_t src0RepeatStride;
    uint16_t src1RepeatStride;
};

// 就地安全（输出下标 <= 输入下标）；按掩码把命中元素**按原序**压进 dst
inline void GatherMask(LocalTensor<int32_t> dst, const LocalTensor<int32_t> &src,
                       const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t calCount,
                       GatherMaskParams, uint64_t &selectCnt) {
    (void)srcMode;
    const uint32_t *mw = reinterpret_cast<const uint32_t *>(mask.p);
    uint32_t w = 0;
    for (uint32_t i = 0; i < calCount; ++i) {
        if ((mw[i >> 5] >> ShimMaskBit(i)) & 1u) { dst.p[w++] = src.p[i]; }
    }
    selectCnt = (uint64_t)w;
}

inline void CreateVecIndex(LocalTensor<int32_t> dst, int32_t startValue, uint32_t calCount) {
    for (uint32_t i = 0; i < calCount; ++i) { dst.p[i] = startValue + (int32_t)i; }
}

}  // namespace AscendC

#endif  // HYPMATRIX_ASCENDC_SIM_H
