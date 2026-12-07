#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cmath>
#include <vector>
#include <string>
#define FPGATE_FLUSH 0
#define __gm__
#define __aicore__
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
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8 };   // [v372] S_MTE3/MTE3_S 按 v302 L341-346 真机实证补进桩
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

using namespace AscendC;
// 与 host / 离线驱动器共享的核心参数（字段名沿用本仓 drv.cpp 的写法，便于本地复算）
struct RadiusCoreArgs {
    uint32_t m, k, bx, by, n;
    uint32_t q0, q1;          // 本核负责的查询区间 [q0,q1)
    float r, r2;
    uint32_t ignSame, seg, probe, bhead, qblk;
    uint32_t gcap;            // [v571] 查询块宽 G
    uint32_t chunk;           // [v571] 点块宽 L
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
};

namespace ss571 {

constexpr float SS_FAR = 3.0e38f;      // 远点哨兵：平方后溢出成 inf ⇒ 必不命中
constexpr uint32_t SS_GMAX = 16;       // pos[] 寄存器数组上限
constexpr uint32_t SS_UB_CAP = 168u * 1024u;

__aicore__ inline uint32_t Up64(uint32_t v) { return (v + 63u) & ~63u; }

template <int DD, bool FP16>
class Scan {
public:
    __aicore__ inline Scan(const RadiusCoreArgs &args) : a(args) {}

    __aicore__ inline void Run() {
        Layout();
        if (ubBytes_ > SS_UB_CAP) { return; }   // 布不下（host 已保证不会）
        ReadTables();
        Duplicate(raw_, SS_FAR, L_ * (uint32_t)DD);   // 尾 lane 安全垫
        if (a.seg) { RunSeg(); } else { RunBlock(); }
    }

private:
    // ---------------- UB 规划 ----------------
    __aicore__ inline void Layout() {
        uint32_t L = a.chunk ? a.chunk : 64u;
        if (L < 64u) { L = 64u; }
        if (L > 2048u) { L = 2048u; }
        L_ = Up64(L);
        uint32_t o = 0;
        rawOff_ = o; o += L_ * (uint32_t)DD * 4u;              // fp32 交错点块
        if (FP16) { hfOff_ = o; o += L_ * (uint32_t)DD * 2u; } // 原始 fp16 交错块
        p0Off_ = o; o += L_ * 4u;                              // 各维平面
        p1Off_ = o; o += L_ * 4u;
        p2Off_ = o; o += L_ * 4u;
        t1Off_ = o; o += L_ * 4u;
        d2Off_ = o; o += L_ * 4u;
        o = (o + 255u) & ~255u; mkOff_ = o; o += (L_ + 7u) / 8u + 32u;  // 位掩码
        o = (o + 31u) & ~31u; ixsOff_ = o; o += L_ * 4u;       // 恒等 int32（压实用）
        selOff_ = o; o += L_ * 4u;                             // 压实输出
        ixOff_ = o; o += L_ * 4u;                              // 字节偏移表（解交错用）
        yfOff_ = o; o += 64u * 4u;                             // 查询坐标
        if (FP16) { yhOff_ = o; o += 64u * 2u; }
        ubBytes_ = (o + 31u) & ~31u;

        raw_ = LocalTensor<float>(TPosition::VECCALC, rawOff_, L_ * (uint32_t)DD);
        if (FP16) { hf_ = LocalTensor<half>(TPosition::VECCALC, hfOff_, L_ * (uint32_t)DD); }
        p0_ = LocalTensor<float>(TPosition::VECCALC, p0Off_, L_);
        p1_ = LocalTensor<float>(TPosition::VECCALC, p1Off_, L_);
        p2_ = LocalTensor<float>(TPosition::VECCALC, p2Off_, L_);
        t1_ = LocalTensor<float>(TPosition::VECCALC, t1Off_, L_);
        d2_ = LocalTensor<float>(TPosition::VECCALC, d2Off_, L_);
        mk_ = LocalTensor<uint8_t>(TPosition::VECCALC, mkOff_, L_);
        mk32_ = mk_.ReinterpretCast<uint32_t>();
        ixs_ = LocalTensor<int32_t>(TPosition::VECCALC, ixsOff_, L_);
        sel_ = LocalTensor<int32_t>(TPosition::VECCALC, selOff_, L_);
        ix_ = LocalTensor<uint32_t>(TPosition::VECCALC, ixOff_, L_);
        yf_ = LocalTensor<float>(TPosition::VECCALC, yfOff_, 64u);
        if (FP16) { yh_ = LocalTensor<half>(TPosition::VECCALC, yhOff_, 64u); }

        xf_.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        xh_.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        ygF_.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
        ygH_.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));
    }

    // ---------------- 造表（每核每次启动一次） ----------------
    __aicore__ inline void ReadTables() {
        // 解交错表：dst[i] = raw[i*DD] ⇒ 字节偏移 i*DD*4
        for (uint32_t i = 0; i < L_; ++i) { ix_.SetValue(i, i * (uint32_t)DD * 4u); }
#ifdef SS571_SCALAR_IXS
        for (uint32_t i = 0; i < L_; ++i) { ixs_.SetValue(i, static_cast<int32_t>(i)); }
#else
        CreateVecIndex(ixs_, static_cast<int32_t>(0), L_);   // 与 v344 同形（int32 恒等表）
#endif
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);
    }

    // ---------------- 取点块：DMA + 解交错 ----------------
    __aicore__ inline void PrepareChunk(uint32_t c0, uint32_t Lc) {
        const uint32_t Lcp = Up64(Lc);
        if (Lc < L_) {
            // 尾 lane 必须是远点：先把整块铺 FAR，再让 DMA 覆盖有效前缀（只发生在段尾块）
            Duplicate(raw_, SS_FAR, L_ * (uint32_t)DD);
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
        const uint32_t bytes = Lc * (uint32_t)DD * (FP16 ? 2u : 4u);
        const DataCopyExtParams cp{1, bytes, 0, 0, 0};   // 起点 c0*DD，c0 恒 64 倍 ⇒ 32 B 对齐
        if (FP16) {
            half hz{};
            DataCopyPad(hf_, xh_[c0 * (uint32_t)DD], cp, DataCopyPadExtParams<half>{false, 0, 0, hz});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            // 只 cast 有效前缀：尾 lane 必须保留 raw_ 里的 FAR 垫（cast 到 Lcp*DD 会用 hf_ 的垃圾盖掉它）
            Cast(raw_, hf_, RoundMode::CAST_NONE, static_cast<int32_t>(Lc * (uint32_t)DD));
        } else {
            DataCopyPad(raw_, xf_[c0 * (uint32_t)DD], cp, DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        // 解交错：第 k 维 = raw[i*DD + k]，srcBaseAddr 是**字节**基址（+4/+8）
        Gather(p0_, raw_, ix_, 0u, Lcp);
        Gather(p1_, raw_, ix_, 4u, Lcp);
        if (DD == 3) { Gather(p2_, raw_, ix_, 8u, Lcp); }
        PipeBarrier<PIPE_V>();
    }

    // ---------------- 一条查询吃一块点块 ----------------
    __aicore__ inline uint32_t EvalQuery(uint32_t qi, uint64_t slot, uint32_t pos,
                                         uint32_t c0, uint32_t Lcp,
                                         float qx, float qy, float qz) {
        // ① d2：与参考同算式、同求和顺序（(a²+b²)+c²）
        Adds(t1_, p0_, -qx, Lcp);
        Mul(d2_, t1_, t1_, Lcp);
        Adds(t1_, p1_, -qy, Lcp);
        Mul(t1_, t1_, t1_, Lcp);
        Add(d2_, d2_, t1_, Lcp);
        if (DD == 3) {
            Adds(t1_, p2_, -qz, Lcp);
            Mul(t1_, t1_, t1_, Lcp);
            Add(d2_, d2_, t1_, Lcp);
        }
        // ② 掩码 + 压实（LSB = 最小 lane ⇒ 输出天然升序）
        CompareScalar(mk_, d2_, a.r2, CMPMODE::LE, Lcp);
        PipeBarrier<PIPE_V>();
        uint64_t cnt = 0;
        GatherMask(sel_, ixs_, mk32_, true, Lcp, {1, 1, 0, 0}, cnt);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        // ③ 逐槽落位（跳过 j == i；不改变相对顺序）
        uint32_t take = 0;
        const uint32_t lim = static_cast<uint32_t>(cnt);
        for (uint32_t t = 0; t < lim; ++t) {
            if (pos + take >= a.k) { break; }
            const int64_t j = static_cast<int64_t>(sel_.GetValue(t)) + static_cast<int64_t>(c0);
            if (a.ignSame && j == static_cast<int64_t>(qi)) { continue; }
            a.o0[slot + pos + take] = static_cast<int64_t>(qi);
            a.o1[slot + pos + take] = j;
            ++take;
        }
        return take;
    }

    __aicore__ inline uint32_t ScanSpan(uint32_t qi, uint64_t slot, uint32_t pos,
                                        uint32_t beg, uint32_t end, const float *q) {
        uint32_t done = 0;
        for (uint32_t c0 = beg; c0 < end; c0 += L_) {
            uint32_t Lc = end - c0;
            if (Lc > L_) { Lc = L_; }
            PrepareChunk(c0, Lc);
            done += EvalQuery(qi, slot, pos + done, c0, Up64(Lc), q[0], q[1], q[2]);
            if (pos + done >= a.k) { break; }
        }
        return done;
    }

    __aicore__ inline void PutEmpty(uint64_t slot, uint32_t pos) {
        for (uint32_t t = pos; t < a.k; ++t) {
            a.o0[slot + t] = static_cast<int64_t>(-1);
            a.o1[slot + t] = static_cast<int64_t>(-1);
        }
    }

    // ---------------- 取查询坐标 ----------------
    __aicore__ inline void LoadYBlock(uint32_t qb, uint32_t Gq) {
        const uint32_t ae = (FP16 ? 16u : 8u);            // 32 B 对齐的元素数
        const uint32_t off = qb * (uint32_t)DD;
        const uint32_t base = (off / ae) * ae;
        yRel_ = off - base;
        const uint32_t bytes = (yRel_ + Gq * (uint32_t)DD) * (FP16 ? 2u : 4u);
        const DataCopyExtParams cp{1, bytes, 0, 0, 0};
        if (FP16) {
            half hz{};
            DataCopyPad(yh_, ygH_[base], cp, DataCopyPadExtParams<half>{false, 0, 0, hz});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(yf_, yh_, RoundMode::CAST_NONE, 64);
        } else {
            DataCopyPad(yf_, ygF_[base], cp, DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
    }

    __aicore__ inline void GetQ(uint32_t g, float *q) const {
        for (int d = 0; d < DD; ++d) { q[d] = yf_.GetValue(yRel_ + g * (uint32_t)DD + (uint32_t)d); }
        for (int d = DD; d < 3; ++d) { q[d] = 0.0f; }
    }

    // ---------------- 形状 A：多批（bx>1 || by>1），G 恒 1 ----------------
    __aicore__ inline void RunSeg() {
        uint32_t b = 0;
        for (uint32_t qi = a.q0; qi < a.q1; ++qi) {
            while (b + 1u < a.by && a.py[b + 1u] <= static_cast<int64_t>(qi)) { ++b; }
            const uint32_t bc = (b < a.bx) ? b : (a.bx - 1u);
            uint32_t xb = static_cast<uint32_t>(a.px[bc]);
            uint32_t xbe = static_cast<uint32_t>(a.px[bc + 1u]);
            if (xbe > a.n) { xbe = a.n; }
            if (xb > xbe) { xb = xbe; }
            const uint64_t slot = static_cast<uint64_t>(qi) * a.k;
            LoadYBlock(qi, 1u);
            float q[3];
            GetQ(0u, q);
            uint32_t pos = 0;
            pos += ScanSpan(qi, slot, pos, xb, xbe, q);
            if (pos < a.k && xbe < a.n) { pos += ScanSpan(qi, slot, pos, xbe, a.n, q); }
            if (pos < a.k && xb > 0u) { pos += ScanSpan(qi, slot, pos, 0u, xb, q); }
            PutEmpty(slot, pos);
        }
    }

    // ---------------- 形状 B：单批，窗口恒 [0,n)，G 条查询共用点块 ----------------
    __aicore__ inline void RunBlock() {
        uint32_t G = a.gcap ? a.gcap : (a.qblk ? a.qblk : 1u);
        if (G > SS_GMAX) { G = SS_GMAX; }
        for (uint32_t qb = a.q0; qb < a.q1; qb += G) {
            const uint32_t Gq = (qb + G <= a.q1) ? G : (a.q1 - qb);
            LoadYBlock(qb, Gq);
            float qc[SS_GMAX * 3];
            for (uint32_t g = 0; g < Gq; ++g) { GetQ(g, &qc[g * 3u]); }
            uint32_t pos[SS_GMAX];
            for (uint32_t g = 0; g < Gq; ++g) { pos[g] = 0u; }
            for (uint32_t c0 = 0; c0 < a.n; c0 += L_) {
                uint32_t Lc = a.n - c0;
                if (Lc > L_) { Lc = L_; }
                PrepareChunk(c0, Lc);
                const uint32_t Lcp = Up64(Lc);
                uint32_t live = 0;
                for (uint32_t g = 0; g < Gq; ++g) {
                    if (pos[g] >= a.k) { continue; }
                    ++live;
                    const uint64_t slot = static_cast<uint64_t>(qb + g) * a.k;
                    pos[g] += EvalQuery(qb + g, slot, pos[g], c0, Lcp,
                                        qc[g * 3u + 0u], qc[g * 3u + 1u], qc[g * 3u + 2u]);
                }
                if (live == 0u) { break; }
            }
            for (uint32_t g = 0; g < Gq; ++g) { PutEmpty(static_cast<uint64_t>(qb + g) * a.k, pos[g]); }
        }
    }

    const RadiusCoreArgs &a;
    uint32_t L_ = 0, ubBytes_ = 0, yRel_ = 0;
    uint32_t rawOff_ = 0, hfOff_ = 0, p0Off_ = 0, p1Off_ = 0, p2Off_ = 0;
    uint32_t t1Off_ = 0, d2Off_ = 0, mkOff_ = 0, ixsOff_ = 0, selOff_ = 0, ixOff_ = 0;
    uint32_t yfOff_ = 0, yhOff_ = 0;
    LocalTensor<float> raw_, p0_, p1_, p2_, t1_, d2_, yf_;
    LocalTensor<half> hf_, yh_;
    LocalTensor<uint8_t> mk_;
    LocalTensor<uint32_t> mk32_, ix_;
    LocalTensor<int32_t> ixs_, sel_;
    GlobalTensor<float> xf_, ygF_;
    GlobalTensor<half> xh_, ygH_;
};

template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    Scan<DD, FP16> op(a);
    op.Run();
}

}  // namespace ss571
// =============================== 
// ------------------------------- driver -------------------------------
using namespace ss571;
struct Case571 {
    int n, d, m, k, bx, by, ign;
    float r, r2;
    std::vector<float> x, y;
    std::vector<long long> px, py;
};

static bool ReadCase571(const char *path, Case571 &c)
{
    FILE *f = fopen(path, "rb");
    if (!f) { return false; }
    int hdr[8] = {0};
    float rr[2] = {0.0f, 0.0f};
    if (fscanf(f, "%d %d %d %d %d %d %d %f %f", &hdr[0], &hdr[1], &hdr[2], &hdr[3], &hdr[4],
                &hdr[5], &hdr[6], &rr[0], &rr[1]) != 9) { fclose(f); return false; }
    c.n = hdr[0]; c.d = hdr[1]; c.m = hdr[2]; c.k = hdr[3];
    c.bx = hdr[4]; c.by = hdr[5]; c.ign = hdr[6];
    c.r = rr[0]; c.r2 = rr[1];
    c.x.resize((size_t)c.n * c.d);
    c.y.resize((size_t)c.m * c.d);
    c.px.resize((size_t)c.bx + 1);
    c.py.resize((size_t)c.by + 1);
    for (size_t i = 0; i < c.x.size(); ++i) { if (fscanf(f, "%f", &c.x[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.y.size(); ++i) { if (fscanf(f, "%f", &c.y[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.px.size(); ++i) { if (fscanf(f, "%lld", &c.px[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.py.size(); ++i) { if (fscanf(f, "%lld", &c.py[i]) != 1) { fclose(f); return false; } }
    fclose(f);
    return true;
}

static unsigned short F2H571(float f)
{
    unsigned int u;
    memcpy(&u, &f, 4);
    const unsigned int s = (u >> 16) & 0x8000u;
    int e = (int)((u >> 23) & 0xFFu) - 127 + 15;
    unsigned int mant = u & 0x7FFFFFu;
    if (((u >> 23) & 0xFFu) == 0xFFu) { return (unsigned short)(s | 0x7C00u | (mant ? 0x200u : 0u)); }
    if (f == 0.0f) { return (unsigned short)s; }
    if (e <= 0) { return (unsigned short)s; }
    if (e >= 31) { return (unsigned short)(s | 0x7C00u); }
    unsigned int h = s | ((unsigned int)e << 10) | (mant >> 13);
    return (unsigned short)h;
}

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage: exe <case> <bn> <out>\n"); return 2; }
    Case571 c;
    if (!ReadCase571(argv[1], c)) { fprintf(stderr, "bad case\n"); return 3; }
    const int bn = atoi(argv[2]);
    const size_t E = (size_t)c.m * c.k;
    std::vector<long long> o0(E, 0), o1(E, 0);
    // fp16 载体：坐标全在 1/4 网格上，可精确表示
    std::vector<unsigned short> xh(c.x.size()), yh(c.y.size());
    for (size_t i = 0; i < c.x.size(); ++i) { xh[i] = F2H571(c.x[i]); }
    for (size_t i = 0; i < c.y.size(); ++i) { yh[i] = F2H571(c.y[i]); }
    const int isFp16 = (argc >= 5 && atoi(argv[4]) != 0) ? 1 : 0;

    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(isFp16 ? (void *)xh.data() : (void *)c.x.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(isFp16 ? (void *)yh.data() : (void *)c.y.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *op0 = reinterpret_cast<__gm__ int64_t *>(o0.data());
    __gm__ int64_t *op1 = reinterpret_cast<__gm__ int64_t *>(o1.data());

    for (int bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        memset(&a, 0, sizeof(a));
        a.m = (uint32_t)c.m;
        a.k = (uint32_t)c.k;
        a.bx = (uint32_t)c.bx;
        a.by = (uint32_t)c.by;
        a.n = (uint32_t)c.n;
        a.q0 = (uint32_t)((long long)c.m * bid / bn);
        a.q1 = (uint32_t)((long long)c.m * (bid + 1) / bn);
        a.r = c.r;
        a.r2 = c.r2;
        a.ignSame = (uint32_t)c.ign;
        a.seg = (c.bx > 1 || c.by > 1) ? 1u : 0u;
        a.probe = 0u;
        a.bhead = 0u;
        a.qblk = 0u;
        a.gcap = (uint32_t)(argc >= 6 ? atoi(argv[5]) : 0);
        a.chunk = (uint32_t)(argc >= 7 ? atoi(argv[6]) : 64);
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = op0;
        a.o1 = op1;
        if (a.q0 >= a.q1) { continue; }
        if (isFp16) {
            if (c.d == 3) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<2, true>(a); }
        } else {
            if (c.d == 3) { RadiusRunRange<3, false>(a); } else { RadiusRunRange<2, false>(a); }
        }
    }

    FILE *f = fopen(argv[3], "wb");
    if (!f) { return 4; }
    for (size_t i = 0; i < E; ++i) { fprintf(f, "%lld %lld\n", o0[i], o1[i]); }
    fclose(f);
    return 0;
}
