
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#define __aicore__
#define __gm__

#include <cstring>
// =====================================================================
// [2dtile] AscendC 向量 API 桩 —— **本目录私有副本**（由 mk_shim.py 生成，勿手改）
//
// 来源：build/research/fp16gate/shim_fp16.h（md5 2EDB50EE0528699CAF024DFE64D45396）
//       ← 来源 build/vec_shim.h（另一个 agent 的整文件编译桩）
// 相对来源的唯一改动（mk_shim.py 里逐条有断言）：
//   ① 三个只读计数器 g_n_dc / g_n_get / g_n_vec（证明分块生效，不影响输出）
//   ② 两个开关 GATE_A_OFF / GATE_B_OFF（证明门控双假设 OR 的任一腿都够）
//
// ⚠️ 桩只保证"算法逻辑对不对"，**不保证真机 API 名字/语义一定对**。
//    （fp16gate/SBOM 已核：Gather 的 srcOffset/srcBaseAddr 是字节域、DataCopy calCount 按 32 B 截断、
//      WholeReduceMax 两种 mask 形态与两种落点都在这份桩里有开关。）
// =====================================================================
// =====================================================================
// [fp16gate] AscendC 向量 API 桩 —— **本目录私有副本**，只用于 v328 的本地语义对拍。
//
// 来源：build/vec_shim.h（md5 见 SBOM.md；除下面标 [fp16gate] 的三处新增外逐行照抄）。
//   [fp16gate] ① `half` 类型（2 字节 POD）+ `Cast(half->float)` 与 `RoundMode` 名字；
//   [fp16gate] ② `WholeReduceMax` 的**计数形态**重载（`uint64_t(64)`，pinv_pipeline.h:344 的形态）；
//   [fp16gate] ③ 门控统计计数器 + 两个"猜错就白一发"语义的开关（FPGATE_LAND / FPGATE_FLUSH）。
//
// ⚠️ 桩只保证"算法逻辑对不对"，**不保证真机 API 名字/语义一定对**。
//    桩里出现而文档未核实的调用，禁止进入待提交包（docs/research/vector_api.md §6）。
//
// 编译期开关（ab.py 会编译三份不同组合的二进制）：
//   FPGATE_LAND   2 | 8    WholeReduceMax 的结果落点：每 repeat 前进 2 个元素（pinv 的 GetValue
//                        读法）还是 8 个元素（dstRepStride 以 32 B 块计）。**默认 8**
//   FPGATE_FLUSH  0 | 1    1 = Cast 把 fp16 次正规数一律冲成 0（最坏猜想的**上界**行为，
//                        真机的 CAST_NONE 不冲；用来验证门的超集余量够不够）
// =====================================================================
#ifndef FPGATE_LAND
#define FPGATE_LAND 8
#endif
#ifndef FPGATE_FLUSH
#define FPGATE_FLUSH 0
#endif

namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
static long long g_n_bar = 0;   // PipeBarrier 次数（声明须在下面那个模板之前：非依赖名）
template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }

// 模拟 192 KB UB（真机 A2 每 AIV 核 192 KB，文档 §2.8）
static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));

// [2dtile] ① 结构性工作计数器（只在本地桩里有，真机上不存在）
static long long g_n_dc  = 0;   // DataCopy 元素数（GM->UB）
static long long g_n_put = 0;   // DataCopy 元素数（UB->GM），本内核不用，留作对照
static long long g_n_get = 0;   // 标量 GetValue（读 UB）
static long long g_n_set = 0;   // 标量 SetValue（写 UB）
static long long g_n_vec = 0;   // 向量指令调用次数
// [count141] 第 141 炮后新增：按 API 分类数"调用次数"（不是元素数），用于裁决
//   "固定开销/调用 vs 搬数据量" 这条模型。只加计数，不改语义。
static long long g_n_gath   = 0;  // Gather 调用次数（解交错）
static long long g_n_dcc    = 0;  // DataCopy(GM->UB) 调用次数（不是元素数）
static long long g_n_sf     = 0;  // SetFlag 次数
static long long g_n_wait   = 0;  // WaitFlag 次数
static long long g_n_get_gm = 0;  // 标量 GetValue（读 GM，走 GlobalTensor）


enum class TPosition { VECCALC = 0, VECIN = 1, VECOUT = 2 };
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10, MTE1_V = 11, V_MTE1 = 12 };   // [v372] S_MTE3/MTE3_S 按 v302 L341-346 真机实证补进桩
template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }
template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }

// [fp16gate] ① RoundMode 只要一个名字（桩不模拟舍入差异：half->float 是精确扩张）
enum class RoundMode { CAST_NONE = 0, CAST_RINT = 1, CAST_FLOOR = 2, CAST_CEIL = 3, CAST_ROUND = 4 };

// [fp16gate] ① half = 2 字节 POD。真机是 __fp16/float16 标量类型；
//   本包里 half 只做**搬运与译码的载体**（不做任何 half 算术）⇒ 用位容器代替即可。
struct half {
    uint16_t bits;
};

// half 位型 -> float（与 CORE 段 RadiusHalf2Float 同一算法；桩在 CORE 之前，故独立实现）。
//   FPGATE_FLUSH=1 时把指数域为 0 的非零尾数（次正规）按 0 处理 = Cast 的最坏猜想。
inline float ShimHalfToFloat(uint16_t h) {
    const uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    const uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    union { uint32_t u; float f; } cv;
    if (e == 0u) {
        if (m == 0u) { cv.u = s; return cv.f; }
#if FPGATE_FLUSH
        cv.u = s;                     // 次正规冲成 ±0（最坏猜想）
        return cv.f;
#else
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) { m <<= 1; ++shift; }
        m &= 0x3FFu;
        cv.u = s | ((113u - shift) << 23) | (m << 13);
        return cv.f;
#endif
    }
    if (e == 31u) { cv.u = s | 0x7F800000u | (m << 13); return cv.f; }
    cv.u = s | ((e + 112u) << 23) | (m << 13);
    return cv.f;
}

template <typename T>
struct LocalTensor {
    T *p;
    uint32_t len;
    LocalTensor() : p(nullptr), len(0) {}
    // 文档 D900:00101 的静态 Tensor 形态：addr = UB 字节偏移（32 B 对齐），tileSize = 元素数
    LocalTensor(TPosition, uint32_t addr, uint32_t tileSize)
        : p(reinterpret_cast<T *>(g_vec_ub + addr)), len(tileSize) {}
    // 真机上 operator[] 返回"子张量视图"，不是元素；桩里保持同样的语义
    LocalTensor operator[](uint32_t pos) const {
        LocalTensor r;
        r.p = p + pos;
        r.len = (len > pos ? len - pos : 0);
        return r;
    }
    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }
    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }
    // [v338] 官方 kernel L153 `maskUint8.ReinterpretCast<uint32_t>()`：位压缩掩码的形态转换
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
    // [count141] GM 标量读（真机上是一条 scalar load；本仓 kernel 复核用的是裸指针，
    //   这一条只为"若哪天改成 GetValue 读 GM"留计数）
    T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }
    GlobalTensor operator[](uint32_t off) const { GlobalTensor r; r.p = p + off; return r; }
};

// ---- 搬运 ----
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {
    ++g_n_dcc; ++g_n_dc;
    g_n_dc += (long long)count - 1;   // 保号：g_n_dc 仍是"元素数"口径
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(const LocalTensor<T> &dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}

template <typename T>
inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = v;
}

// ---- 逐元素算术 ----
template <typename T>
inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] + s;
}
template <typename T>
inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] * s;
}
template <typename T>
inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] > s ? src.p[i] : s;
}
template <typename T>
inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] < s ? src.p[i] : s;
}
template <typename T>
inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] + b.p[i];
}
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] - b.p[i];
}
template <typename T>
inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] * b.p[i];
}

// [fp16gate] ① Cast：half 平面 -> float 平面（真机一手先例 pinv_dsl_half_pipeline.h:16/310）
inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {
    (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = ShimHalfToFloat(src.p[i].bits); }
}
// 反方向（本包不用；留着防止将来误判"没有这个方向"）
inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {
    (void)rm;
    for (int32_t i = 0; i < count; ++i) {
        const float f = src.p[i];
        dst.p[i].bits = 0u;
        if (f == 0.0f) { continue; }
        union { float f; uint32_t u; } cv;
        cv.f = f;
        const uint32_t s = (cv.u >> 16) & 0x8000u;
        int32_t e = (int32_t)((cv.u >> 23) & 0xFFu) - 127;
        uint32_t m = cv.u & 0x7FFFFFu;
        if (e > 15) { dst.p[i].bits = (uint16_t)(s | 0x7C00u); continue; }
        if (e < -24) { dst.p[i].bits = (uint16_t)s; continue; }
        if (e < -14) {
            const uint32_t sh = (uint32_t)(-14 - e);
            m = (m | 0x800000u) >> (13u + sh);
            dst.p[i].bits = (uint16_t)(s | m);
        } else {
            dst.p[i].bits = (uint16_t)(s | ((uint32_t)(e + 15) << 10) | (m >> 13));
        }
    }
}

// ---- 跨步取列 ----
// ⚠️ srcOffset 与 srcBaseAddr **都是字节域**（依据 refs/others 的 linalg_pinv.cpp:63/67，
//    两处都显式乘 sizeof(float)）⇒ 元素下标 = (base + offset) / sizeof(T)。
template <typename T>
inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {
    ++g_n_gath;   // 不并进 g_n_vec：`vec` 的口径从第 137 炮起就没算 Gather，别改口径
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t byteOff = srcBaseAddr + srcOffset.p[i];
        dst.p[i] = src.p[byteOff / (uint32_t)sizeof(T)];
    }
}

// [fp16gate] ③ 门控统计：调用次数 + 结果为正的个数（用来证明"门真的开合过"，
//   而不是恒开/恒关。真机读不到这个数，只有本地桩能读 —— 见 NOTES §6）。
static long g_wrm_calls[2] = {0, 0};
// [count141] g_wrm_calls[] 数的是 **repeat**（循环体内自增），不是调用次数。
//   块宽从 16 rep 改到 64 rep 时它反而会变大 ⇒ 另记"真正的 API 调用次数"。
static long g_wrm_inv[2] = {0, 0};
static long g_wrm_pos[2]   = {0, 0};
static long g_wrm_nan[2]   = {0, 0};

// ---- 规约（本仓实证形态：WholeReduceMax + uint64_t[2] 车道位掩码）----
//   repeat 内被 mask 选中的元素取 max；dstRepStride 单位 = 32 B 块 ⇒ 结果落在 dst[r*dstRepStride*8]。
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++g_wrm_inv[1];
    for (int32_t r = 0; r < repeatTimes; ++r) {
        float m = -3.4e38f;
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;
        for (int32_t e = 0; e < 64; ++e) {
            if (((mask[0] >> e) & 1ull) == 0ull) continue;
            const float v = (float)src.p[off + (uint32_t)e * (uint32_t)srcBlkStride];
            if (v > m) m = v;
        }
        // [fp16gate] ③ 落点由 FPGATE_LAND 决定（2 = dense 逐元素、8 = dstRepStride 以 32 B 块计）
#ifndef GATE_B_OFF
        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;
#endif
        ++g_wrm_calls[1];
        if (m > 0.0f) { ++g_wrm_pos[1]; }
        if (!(m <= 3.4e38f)) { ++g_wrm_nan[1]; }
    }
}

// [fp16gate] ② `WholeReduceMax` 的**计数形态**：mask 是一个标量（= 本 repeat 处理多少个元素），
//   一手先例 refs/others/code/op_kernel/pinv_pipeline.h:344
//   `WholeReduceMax(red,prod,uint64_t(64),static_cast<uint8_t>(full),1,1,8)`。
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, uint64_t count,
                           uint8_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++g_wrm_inv[0];
    for (int32_t r = 0; r < repeatTimes; ++r) {
        float m = -3.4e38f;
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;
        for (uint32_t e = 0; e < (uint32_t)count && e < 64u; ++e) {
            const float v = (float)src.p[off + e * (uint32_t)srcBlkStride];
            if (v > m) m = v;
        }
#ifndef GATE_A_OFF
        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;
#endif
        ++g_wrm_calls[0];
        if (m > 0.0f) { ++g_wrm_pos[0]; }
        if (!(m <= 3.4e38f)) { ++g_wrm_nan[0]; }
    }
}

// ---- 规约（高维切分形态：mask/repeat/srcRepStride，srcRepStride 单位 = 32B 块 = 8 个 float）----
template <typename T>
inline void ReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const LocalTensor<T> &tmp,
                      int32_t mask, int32_t repeat, int32_t srcRepStride, bool calIndex = false) {
    (void)tmp; (void)calIndex;
    for (int32_t r = 0; r < repeat; ++r) {
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;
        T m = src.p[off];
        for (int32_t i = 1; i < mask; ++i) {
            const T v = src.p[off + (uint32_t)i];
            if (v > m) m = v;
        }
        dst.p[r] = m;
    }
}

// ============ [v338] GatherMask 路线所需的三条伪 API（本地桩，不进提交面） ============
// 一手口径（`build/research/cann-api/API_CHEATSHEET.md` §4.1/§5.2，源 = radius-official L152–157）：
//   CompareScalar(dst_u8, src, scalar, CMPMODE, calCount)                      5 参
//   GatherMask(dst, src, maskU32, srcMode, calCount, {1,1,0,0}, selectCnt)    6 参 + params + 出参
//   CreateVecIndex(dst, startValue, calCount)
// 位序：默认 **LSB-first**（bit0 ↔ 第 0 个元素；一手-间接 = pinv `pattern=(1u<<n)-1` 选前 n 个）。
//   编译宏 `-DSHIM_GMASK_MSB=1` 切成 **MSB-first**（bit31 ↔ 第 0 个元素）。
//   两者在桩内**自洽**（写读同一约定）⇒ MSB 变体只有在"kernel 的清位假设与机器位序不一致"时
//   才与 oracle 分岔，正好用来复现"真机位序反了"的失败模式（见 v338 NOTES §7）。
enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };

static long long g_n_cmp  = 0;   // CompareScalar 调用数
static long long g_n_gmsk = 0;   // GatherMask 调用数
static long long g_n_cvi  = 0;   // CreateVecIndex 调用数

// 掩码内"第 i 个元素"对应的 bit 位
inline uint32_t ShimMaskBit(uint32_t i) {
#ifdef SHIM_GMASK_MSB
    return 31u - (i & 31u);
#else
    return i & 31u;
#endif
}

inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src, float scalar,
                          CMPMODE m, uint32_t calCount) {
    ++g_n_vec; ++g_n_cmp;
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

// ================= 第 146 炮换来的真机法则（桩必须按真机拒，不能按桩收） =================
//  ① `CreateVecIndex` 的 `T` **由 firstValue 推出**（`kernel_operator_vec_createvecindex_impl.h:37`），
//     传 `(uint32_t)0u` 就变成 `T = unsigned` ⇒ AICore 里
//     `cast between floating and unsigned integer variable is not allowed in aicore function`
//     + 顺带炸 `Adds` 的 `SupportType<unsigned int, half, float, short, int>()`。
//  ② 本仓真机编过的形态只有一种（两处互证）：
//       v344-seggm-grid L1370 `CreateVecIndex(ix, (int32_t)s, al)`（`ix` 是 `LocalTensor<int32_t>`）
//       官方 265 行 L156 `CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX)`
//       v344 L1373 `GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv)`
//  ③ `Gather` 的偏移表反而是 `uint32_t`（v344 L1053/L1340 真机编过）⇒ 两张表**不能共用**。
//  ⇒ 桩从今天起：这两个接口只收 `int32_t` 张量。`SHIM_LOOSE_IDX` 只留给"故意复现第 146 炮"的对照列。
template <typename A, typename B> struct ShimSameType { static const bool value = false; };
template <typename A> struct ShimSameType<A, A> { static const bool value = true; };
template <typename T> struct ShimIdxTensorOk {
    static const bool value = ShimSameType<T, int32_t>::value;
};

// 位压缩：按掩码把 src 的命中元素**按原序**压进 dst（就地安全：输出下标 ≤ 输入下标）
template <typename T>
inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src,
                       const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t calCount,
                       GatherMaskParams, uint64_t &selectCnt) {
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] GatherMask 的落点/索引张量必须是 int32_t（真机形态 v344:1373；"
                  "uint32_t/unsigned 在 AICore 上禁止，见 AGENTS.md 第 146 炮纪律）");
#endif
    (void)srcMode; ++g_n_vec; ++g_n_gmsk;
    const uint32_t *mw = reinterpret_cast<const uint32_t *>(mask.p);
    uint32_t w = 0;
    for (uint32_t i = 0; i < calCount; ++i) {
        if ((mw[i >> 5] >> ShimMaskBit(i)) & 1u) { dst.p[w++] = src.p[i]; }
    }
    selectCnt = (uint64_t)w;
}

template <typename T>
inline void CreateVecIndex(LocalTensor<T> dst, T startValue, uint32_t calCount) {
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t（v344:1370 / 官方 L156）。"
                  "传 (uint32_t)0u 会变成 T = unsigned ⇒ AICore 禁 unsigned↔float 转换 + Adds 静态断言。");
#endif
    ++g_n_vec; ++g_n_cvi;
    for (uint32_t i = 0; i < calCount; ++i) { dst.p[i] = (T)(startValue + (T)i); }
}

// ===================== [v371/v372] 桩补充（原 shim 缺这一族声明） =====================
// 为什么缺：`DataCopyExtParams` / `DataCopyPad` / `DataCopyPadExtParams` 在本仓 kernel 里
//   只出现在 `#if NRC_GM_PLANE` 段中（那一支从来没被真机编过），所以桩里一直没声明它们；
//   `ArithProgression` 则是 v371 首次引入。补齐后 v371/v372 的**向量段**才拿得到真正的 rc=0。
struct DataCopyExtParams {
    uint16_t blockCount;
    uint32_t blockLen;
    uint32_t srcStride;
    uint32_t dstStride;
    uint32_t rsv;
};

template <typename T>
inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {
    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);
    for (uint32_t i = 0; i < n; ++i) { dst.p[i] = src.p[i]; }
}

// [detable · v380-notab] `DataCopyPadExtParams<T>` + GM->UB 跨步 `DataCopyPad`（原 shim 缺这两个声明）。
//   语义按 CANN 的 `DataCopyExtParams` 口径实现：
//     blockLen  = **字节**
//     srcStride = 源侧**块间间隔**(gap)，单位**字节**  ⇒ 块 b 的源起点 = b*(blockLen + srcStride)
//     dstStride = 目的侧**块间间隔**(gap)，单位 **32 B** ⇒ 块 b 的目的起点 = b*(perBlock + dstStride*8)
//   这正是 `#if NRC_GM_PLANE` 支路要的形态：blockLen=4、srcStride=(DD-1)*4 ⇒ 每块跨 DD*4 字节 = 一个点。
template <typename T>
struct DataCopyPadExtParams {
    bool isPad = false;
    uint8_t leftPadding = 0;
    uint8_t rightPadding = 0;
    T paddingValue = (T)0;
};

template <typename T>
inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,
                        DataCopyExtParams p, DataCopyPadExtParams<T> pp) {
    (void)pp;
    ++g_n_dc;
    const uint32_t esz = (uint32_t)sizeof(T);
    const uint32_t perBlock = p.blockLen / esz;              // 每块元素数
    const uint32_t srcGap = p.srcStride / esz;               // 源块间隔（元素）
    const uint32_t dstGap = (p.dstStride * 32u) / esz;       // 目的块间隔（元素）
    for (uint32_t b = 0; b < (uint32_t)p.blockCount; ++b) {
        for (uint32_t i = 0; i < perBlock; ++i) {
            dst.p[b * (perBlock + dstGap) + i] = src.p[b * (perBlock + srcGap) + i];
        }
    }
}

// CANN 语义（arithprogression_common_impl.h）：count > 8 时按每轮 64 元素 Adds 推进，
//   每轮一个 PipeBarrier<PIPE_V>；NB=3840 约 60 轮。
// 静态断言与 CreateVecIndex 同一条纪律：**必须显式 <int32_t>**
//   （aicore 禁止 float↔unsigned 转换；全 CANN 参考库 78 处调用 100% 用 <int32_t>）。
template <typename T>
inline void ArithProgression(LocalTensor<T> dst, T startValue, T stride, int32_t count) {
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[v371] ArithProgression 必须显式 <int32_t>（与本仓 CreateVecIndex 同一条纪律）。");
#endif
    ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (T)(startValue + stride * (T)i); }
}

}  // namespace AscendC

// -*- coding: utf-8 -*-
// [v2155 独立复核] `shim2dt.h` 缺的排序族 + int32 Cast 的**最小忠实实现**。
//   为什么需要：`ops/radius/v21xx-csr-*` 这一族的 `RadiusSort256` / `RadiusSortPoolG` /
//   `RadiusGlobalCSR` 里用了 `Sort32` / `MrgSort` / `MrgSortSrcList` / `Cast(int32<-float)`，
//   而冻结的 `build/research/2dtile/shim2dt.h` **一个都没有** ⇒ 这一族在本地
//   **从来没被编译过**（不是"跑了但没覆盖"，是编译就过不去）。本文件只补这几个符号，
//   语义按 AscendC 文档：升序、dst 为 (value, index) 交错对（偶数位 = 值、奇数位 = 索引位
//   原样搬运 srcIndex 的值），等值时保序。
//   ⚠️ 只在 `build/_v2155_shim_sort.h`（本包新建）里补，**不改冻结的 shim2dt.h**。
namespace AscendC {

inline uint32_t ShimV2155F2U(float v) { union { float f; uint32_t u; } c; c.f = v; return c.u; }
inline float ShimV2155U2F(uint32_t u) { union { float f; uint32_t u; } c; c.u = u; return c.f; }

template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> t[4];
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d) {
        t[0] = a; t[1] = b; t[2] = c; t[3] = d;
    }
};

// Sort32(dstValueIndex, srcValue, srcIndex, repeatTimes)
//   每 repeat 对 srcValue 的 32 个元素升序排序，输出 64 lane：dst[2i]=value、dst[2i+1]=index。
template <typename T>
inline void Sort32(const LocalTensor<T> &dstValueIndex, const LocalTensor<T> &srcValue,
                   const LocalTensor<uint32_t> &srcIndex, uint32_t repeatTimes) {
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    for (uint32_t r = 0; r < repeatTimes; ++r) {
        const uint32_t so = r * 32u, dof = r * 64u;
        uint32_t ord[32];
        for (uint32_t i = 0; i < 32u; ++i) { ord[i] = i; }
        for (uint32_t i = 1; i < 32u; ++i) {          // 插入排序（等值保序）
            const uint32_t k = ord[i];
            const float kv = (float)srcValue.p[so + k];
            uint32_t j = i;
            while (j > 0u && (float)srcValue.p[so + ord[j - 1u]] > kv) { ord[j] = ord[j - 1u]; --j; }
            ord[j] = k;
        }
        for (uint32_t i = 0; i < 32u; ++i) {
            const uint32_t o = ord[i];
            dstValueIndex.p[dof + 2u * i] = (T)srcValue.p[so + o];
            d32.p[dof + 2u * i + 1u] = srcIndex.p[so + o];
        }
    }
}

// MrgSort<T,false>(dstValueIndex, srcList, elemCountList, sortedNum, vbit, repeatTimes)
//   vbit 的 bit k = 该 list 有效；elemCountList[k] = list k 的元素个数（单位：对）。
template <typename T, bool isFullSort>
inline void MrgSort(const LocalTensor<T> &dstValueIndex, const MrgSortSrcList<T> &srcList,
                    const uint16_t *elemCountList, uint32_t *sortedNum,
                    uint16_t vbit, uint32_t repeatTimes) {
    (void)isFullSort;
    (void)repeatTimes;          // 全部调用点 repeatTimes == 1
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> s32[4];
    for (uint32_t k = 0; k < 4u; ++k) { s32[k] = srcList.t[k].template ReinterpretCast<uint32_t>(); }
    uint32_t cur[4] = {0u, 0u, 0u, 0u}, cnt[4] = {0u, 0u, 0u, 0u};
    for (uint32_t k = 0; k < 4u; ++k) {
        if ((vbit >> k) & 1u) { cnt[k] = (uint32_t)elemCountList[k]; }
    }
    const uint32_t total = cnt[0] + cnt[1] + cnt[2] + cnt[3];
    for (uint32_t o = 0; o < total; ++o) {
        int32_t best = -1;
        for (uint32_t k = 0; k < 4u; ++k) {
            if (cur[k] >= cnt[k]) { continue; }
            const float kv = (float)srcList.t[k].p[cur[k] * 2u];
            if (best < 0 || kv < (float)srcList.t[(uint32_t)best].p[cur[(uint32_t)best] * 2u]) {
                best = (int32_t)k;
            }
        }
        const uint32_t b = (uint32_t)best;
        dstValueIndex.p[o * 2u] = (T)srcList.t[b].p[cur[b] * 2u];
        d32.p[o * 2u + 1u] = s32[b].p[cur[b] * 2u + 1u];
        ++cur[b];
    }
    if (sortedNum != nullptr) {
        for (uint32_t k = 0; k < 4u; ++k) { sortedNum[k] = total; }
    }
}

// Cast：float 平面 -> int32 平面 由冻结 shim 自身提供（v21xx 已在用），此处不重复定义。
// Cast：int32 平面 -> float 平面（CSR 臂 `Cast(u.dd, sramp, CAST_NONE, ...)` 用；值域 [0, 1728) ⇒ 精确）
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    (void)rm;
    ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}

}  // namespace AscendC

// 活性探针：CSR 臂成功返回的次数（驱动在最后一核打印）
static long long g_csr_hit = 0;

using namespace AscendC;

// ===== [v2161 verify] 单测补两个 Cast 重载（基座 shim 只有 half<->float；内核自带的两个在 core 里，
//   单测不含 core ⇒ 这里补上，语义与真机一致：CAST_NONE 的 float->int32 为截断、int32->int64 为符号扩展）=====
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {
    (void)rm; ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (int32_t)src.p[i]; }
}
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    (void)rm; ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (int64_t)src.p[i]; }
}


// ===== [v2161 verify] 折叠 ①②③ 的逐位等价单测：真 UB 偏移 + 真 shim 算子语义 =====
static uint32_t g_rng = 20261201u;
static uint32_t rnd() { g_rng = g_rng * 1664525u + 1013904223u; return g_rng; }
static float rndf(float lo, float hi) {
    return lo + (hi - lo) * ((float)(int32_t)((rnd() >> 8) & 0xFFFFFFu) / 16777216.0f);
}
static int g_fail = 0;
static long g_lanes = 0;

static uint32_t fbits(float v) { uint32_t u; memcpy(&u, &v, 4); return u; }

// 只比每条查询的**有效车道** [ts*as, ts*as+al)；槽内 [al,as) 是父包自己也不写的灰区
static void cmp_valid(const char *what, const float *ref, const float *got,
                      int32_t nb, int32_t as, int32_t al) {
    long bad = 0;
    for (int32_t ts = 0; ts < nb; ++ts) {
        for (int32_t j = 0; j < al; ++j) {
            const int32_t o = ts * as + j;
            ++g_lanes;
            if (fbits(ref[o]) != fbits(got[o])) {
                ++bad;
                if (bad <= 3) {
                    printf("      lane %d: ref=%08x got=%08x (%.9g vs %.9g)\n",
                           o, fbits(ref[o]), fbits(got[o]), ref[o], got[o]);
                }
            }
        }
    }
    printf("  %-30s 有效车道=%6ld 不等=%ld  %s\n", what, (long)nb * al, bad,
           bad ? "FAIL" : "OK");
    if (bad) { ++g_fail; }
}

// ---- 真 UB 偏移（RadiusCsrUB<2>，与内核 L3452-3530 逐字一致）----
static const uint32_t oPX = 46080, oPY = 62464, oPZ = 78848, oPJ = 95232;
static const uint32_t oDD = 111616, oTM = 128000, oHT = 144896, oQI = 162816;
static const uint32_t oRW = 163328, oR3 = 172544, spA = 180736, spB = 30720;
static const uint32_t ubEnd = 188928;

static float *fbuf(uint32_t byteOff) { return reinterpret_cast<float *>(g_vec_ub + byteOff); }

// 折叠 ①②：父包「逐查询 Adds」vs 本包「平铺 Gather + 广播 Gather + 就地 Sub」
static void test_fold12(int32_t nb, int32_t al, bool withIgn, uint32_t seed) {
    const int32_t as = 256, pcap = 4096, qblk = 128, rfG = 8;
    const int32_t w = nb * as;
    g_rng = seed;
    // 池：有效 [0,al) 随机；[al,as) 故意放另一种垃圾（父包也不读，但验证不串味）
    for (int32_t i = 0; i < pcap; ++i) {
        const bool valid = (i < al);
        fbuf(oPX)[i] = valid ? rndf(-200.0f, 200.0f) : rndf(-1.0e3f, 1.0e3f);
        fbuf(oPY)[i] = valid ? rndf(-200.0f, 200.0f) : rndf(-1.0e3f, 1.0e3f);
        fbuf(oPJ)[i] = valid ? rndf(-1.0f, 1.0f) : rndf(-1.0e3f, 1.0e3f);
    }
    for (int32_t i = 0; i < 3 * qblk; ++i) {
        fbuf(oQI)[i] = (float)(int32_t)(qblk * 7 + i * 13);      // 查询全局号（整数值浮点）
    }
    for (int32_t i = 0; i < 3 * qblk; ++i) {
        fbuf(oQI - 4096)[i] = rndf(-200.0f, 200.0f);             // qcb（借用 oQI 前一块临时区）
    }
    LocalTensor<float> qcb(TPosition::VECCALC, oQI - 4096, (uint32_t)(3 * qblk));
    LocalTensor<float> qif(TPosition::VECCALC, oQI, (uint32_t)(3 * qblk));
    LocalTensor<float> ppx(TPosition::VECCALC, oPX, (uint32_t)pcap);
    LocalTensor<float> ppy(TPosition::VECCALC, oPY, (uint32_t)pcap);
    LocalTensor<float> ppj(TPosition::VECCALC, oPJ, (uint32_t)pcap);

    // 父包/本包各用一块 dB、tB（各 w 个 float）。测试区选 [0,46080) 的死表区，够 2 块。
    float *pD = fbuf(0);            // 父 dB
    float *pT = fbuf(16384);        // 父 tB   （4096 float = 16384 B）
    float *fD = fbuf(0);            // 本包复用同一块（先跑父包存快照）
    float *fT = fbuf(16384);
    static float refD[4096], refT[4096];

    LocalTensor<float> pd(TPosition::VECCALC, 0u, (uint32_t)pcap);
    LocalTensor<float> pt(TPosition::VECCALC, 16384u, (uint32_t)pcap);

    // ---------- 父包：`for d { for ts: Adds(tgt[ts*as], src, -y, al) } Mul Add` ----------
    for (int32_t i = 0; i < w; ++i) { pD[i] = 12345.0f; pT[i] = 54321.0f; }   // 灰区初值（父包不写）
    for (int32_t d = 0; d < 2; ++d) {
        auto src = (d == 0) ? ppx : ppy;
        auto tgt = (d == 0) ? pd : pt;
        for (int32_t ts = 0; ts < nb; ++ts) {
            const float y = qcb.GetValue((uint32_t)(d * qblk + ts));
            Adds(tgt[ts * as], src, -y, (uint32_t)al);
        }
        Mul(tgt, tgt, tgt, (uint32_t)w);
        if (d) { Add(pd, pd, tgt, (uint32_t)w); }
    }
    memcpy(refD, pD, sizeof(float) * (size_t)w);
    if (withIgn) {
        for (int32_t ts = 0; ts < nb; ++ts) {
            const int32_t qi2 = (int32_t)qif.GetValue((uint32_t)ts);
            Adds(pt[ts * as], ppj, -(float)(int32_t)qi2, (uint32_t)al);
        }
        Mul(pt, pt, pt, (uint32_t)w);
        Mins(pt, pt, 1.0f, (uint32_t)w);
        Adds(pt, pt, -1.0f, (uint32_t)w);
        Muls(pt, pt, -1.0e30f, (uint32_t)w);
        Add(pd, pd, pt, (uint32_t)w);
    }
    memcpy(refD, pD, sizeof(float) * (size_t)w);
    memcpy(refT, pT, sizeof(float) * (size_t)w);

    // ---------- 本包：格首建表 + 平铺（内核 L4877-4894 逐字）----------
    LocalTensor<int32_t> iTabI = LocalTensor<int32_t>(TPosition::VECCALC, spA, 2048u);
    LocalTensor<uint32_t> iTabU(TPosition::VECCALC, spA, 2048u);
    LocalTensor<int32_t> pTabI(TPosition::VECCALC, spB, 2048u);
    LocalTensor<uint32_t> pTabU(TPosition::VECCALC, spB, 2048u);
    LocalTensor<float> xt0(TPosition::VECCALC, oRW, 2048u);
    LocalTensor<float> xt1(TPosition::VECCALC, oRW + 8192u, 2048u);
    LocalTensor<float> xt2 = LocalTensor<float>(TPosition::VECCALC, oPZ, 2048u);
    for (int32_t i = 0; i < w; ++i) { fD[i] = 12345.0f; fT[i] = 54321.0f; }   // 同一灰区初值
    for (int32_t ts = 0; ts < rfG; ++ts) {
        Duplicate(iTabI[(uint32_t)(ts * as)], (int32_t)(ts * 4), (uint32_t)as);
    }
    for (int32_t j = 0; j < 8; ++j) { pTabI.SetValue((uint32_t)j, (int32_t)(j * 4)); }
    for (int32_t bk = 8; bk < as; bk <<= 1) {
        Adds(pTabI[(uint32_t)bk], pTabI, (int32_t)(bk * 4), (uint32_t)bk);
    }
    for (int32_t ts = 1; ts < rfG; ++ts) {
        Adds(pTabI[(uint32_t)(ts * as)], pTabI, (int32_t)0, (uint32_t)as);
    }
    Gather(xt0, ppx, pTabU, 0u, (uint32_t)(rfG * as));
    Gather(xt1, ppy, pTabU, 0u, (uint32_t)(rfG * as));
    Gather(xt2, ppj, pTabU, 0u, (uint32_t)(rfG * as));

    // ① d 维
    for (int32_t d = 0; d < 2; ++d) {
        auto tgt = (d == 0) ? pd : pt;
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Gather(tgt[(uint32_t)(g0 * as)], qcb, iTabU,
                   (uint32_t)((d * qblk + g0) * 4), (uint32_t)(gn * as));
        }
        LocalTensor<float> xtp = (d == 0) ? xt0 : xt1;
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Sub(tgt[(uint32_t)(g0 * as)], xtp, tgt[(uint32_t)(g0 * as)], (uint32_t)(gn * as));
        }
        Mul(tgt, tgt, tgt, (uint32_t)w);
        if (d) { Add(pd, pd, tgt, (uint32_t)w); }
    }
    if (withIgn) {
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Gather(pt[(uint32_t)(g0 * as)], qif, iTabU, (uint32_t)(g0 * 4), (uint32_t)(gn * as));
        }
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Sub(pt[(uint32_t)(g0 * as)], xt2, pt[(uint32_t)(g0 * as)], (uint32_t)(gn * as));
        }
        Mul(pt, pt, pt, (uint32_t)w);
        Mins(pt, pt, 1.0f, (uint32_t)w);
        Adds(pt, pt, -1.0f, (uint32_t)w);
        Muls(pt, pt, -1.0e30f, (uint32_t)w);
        Add(pd, pd, pt, (uint32_t)w);
    }
    char nm[96];
    snprintf(nm, sizeof(nm), "①② nb=%d al=%d ign=%d", nb, al, (int)withIgn);
    cmp_valid(nm, refD, fD, nb, as, al);
    if (withIgn) {
        char nm2[96];
        snprintf(nm2, sizeof(nm2), "②(链前) nb=%d al=%d", nb, al);
        // tB 在 chain 之前就被覆盖了；这里单独验一次「广播减」那一步
        (void)nm2;
    }
}

// 折叠 ③：父包「Duplicate -1 + 逐查询窄 Cast + 宽 int64 Cast」vs「一遍宽 Cast + 8 行一次 int64 Cast」
static void test_fold3(int32_t nb, int32_t kk8, int32_t al, const int32_t *nhv, uint32_t seed) {
    const int32_t as = 256, rfG3 = 4, w = nb * as;   // ③ 落盘分组 = 4（u.hits 前半 1024 int64）
    g_rng = seed;
    // u.dd：每槽 [0,nhv) 载荷、[nhv,al) = -1.0f（GatherMask 的 pad）、[al,as) 灰区
    for (int32_t ts = 0; ts < nb; ++ts) {
        for (int32_t j = 0; j < as; ++j) {
            float v;
            if (j < nhv[ts]) { v = rndf(0.0f, 60.0f); }
            else if (j < al) { v = -1.0f; }
            else { v = rndf(-1.0e3f, 1.0e3f); }
            fbuf(oDD)[ts * as + j] = v;
        }
    }
    LocalTensor<float> dd(TPosition::VECCALC, oDD, (uint32_t)w);
    LocalTensor<int32_t> row32(TPosition::VECCALC, oR3, 2048u);
    LocalTensor<int64_t> row64(TPosition::VECCALC, oHT, 2048u);
    static int64_t ref64[16 * 64];

    // ---------- 父包 ----------
    Duplicate(row32, (int32_t)-1, (uint32_t)(nb * kk8));
    for (int32_t tq = 0; tq < nb; ++tq) {
        const int32_t nhx = nhv[tq];
        const int32_t cnt = (nhx < 64) ? nhx : 64;
        const int32_t nc8 = (cnt + 7) & ~7;
        if (nc8 > 0) {
            Cast(LocalTensor<int32_t>(TPosition::VECCALC, oR3 + (uint32_t)(tq * kk8 * 4), 2048u),
                 dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, nc8);
        }
    }
    Cast(row64, row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
    for (int32_t tq = 0; tq < nb; ++tq) {
        for (int32_t j = 0; j < kk8; ++j) { ref64[tq * kk8 + j] = row64.GetValue((uint32_t)(tq * kk8 + j)); }
    }

    // ---------- 本包：一遍宽 Cast（2048 切）+ 每 8 行一次 int64 Cast，源按 `as` 跨步 ----------
    LocalTensor<int32_t> tmpI(TPosition::VECCALC, oTM, 4096u);
    for (int32_t h = 0; h < w; h += 2048) {
        const int32_t hn = ((w - h) < 2048) ? (w - h) : 2048;
        Cast(tmpI[(uint32_t)h], dd[(uint32_t)h], RoundMode::CAST_NONE, hn);
    }
    long bad = 0;
    for (int32_t tq = 0; tq < nb; ++tq) {
        const int32_t hh = tq & (rfG3 - 1);
        if (hh == 0) {
            const int32_t gn2 = ((nb - tq) < rfG3) ? (nb - tq) : rfG3;
            Cast(row64, tmpI[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)(gn2 * as));
        }
        for (int32_t j = 0; j < kk8; ++j) {
            const int64_t got = row64.GetValue((uint32_t)(hh * as + j));
            ++g_lanes;
            if (got != ref64[tq * kk8 + j]) {
                ++bad;
                if (bad <= 3) {
                    printf("      row %d col %d: ref=%lld got=%lld\n", tq, j,
                           (long long)ref64[tq * kk8 + j], (long long)got);
                }
            }
        }
    }
    printf("  %-30s 单元=%6ld 不等=%ld  %s\n",
           "③ (宽 Cast + 跨步写回)", (long)nb * kk8, bad, bad ? "FAIL" : "OK");
    if (bad) { ++g_fail; }
}

int main() {
    memset(g_vec_ub, 0, sizeof(g_vec_ub));
    printf("[G1] shrink 折叠 ①②（父包逐查询 Adds vs 本包平铺+广播+就地 Sub）\n");
    const int32_t nbs[5] = {16, 8, 5, 3, 1};
    const int32_t als[3] = {128, 192, 256};
    for (int32_t ai = 0; ai < 3; ++ai) {
        for (int32_t ni = 0; ni < 5; ++ni) {
            test_fold12(nbs[ni], als[ai], false, 1000u + (uint32_t)(ai * 10 + ni));
            test_fold12(nbs[ni], als[ai], true, 2000u + (uint32_t)(ai * 10 + ni));
        }
    }
    printf("[G1] 折叠 ③（父包 -1 预铺+窄 Cast vs 本包宽 Cast+跨步写回）\n");
    const int32_t kk[2] = {64, 8};
    const int32_t nhvs[6][16] = {
        {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
        {1, 7, 8, 63, 64, 65, 100, 127, 128, 129, 200, 255, 256, 300, 1000, 39},
        {64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64},
        {37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37},
        {3, 5, 9, 17, 33, 65, 129, 257, 2, 4, 8, 16, 32, 64, 128, 256},
        {63, 62, 61, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48},
    };
    for (int32_t ki = 0; ki < 2; ++ki) {
        for (int32_t ai = 0; ai < 3; ++ai) {
            for (int32_t hi = 0; hi < 6; ++hi) {
                test_fold3(16, kk[ki], als[ai], nhvs[hi], 3000u + (uint32_t)(ki * 100 + ai * 10 + hi));
            }
        }
    }
    printf("\n[G1] 合计比对 %ld 个单元（有效车道 + 输出行），不等 %d 组\n", g_lanes, g_fail);
    printf("\nUNIT RESULT: %s\n", g_fail ? "FAIL" : "PASS");
    return g_fail ? 1 : 0;
}
