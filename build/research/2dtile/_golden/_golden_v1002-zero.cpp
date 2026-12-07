// 自动生成，勿手改（build/_golden_cmp.py）  v1002-zero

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


#include <cstdint>
// float -> half 位模式（只处理正规数; 造数据用, 不是被测代码）
static uint16_t half_quant(float v) {
    uint32_t u;
    memcpy(&u, &v, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) return (uint16_t)s;
    if (e >= 31) return (uint16_t)(s | 0x7C00u);
    // 就近舍（半精度尾数保留 10 位）
    uint32_t half_m = m >> 13;
    const uint32_t rem = m & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (half_m & 1u))) ++half_m;
    if (half_m == 0x400u) { half_m = 0; ++e; if (e >= 31) return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | half_m);
}


// 独立实现的 fp16->fp32（用 2 的幂缩放, 与 kernel 里的位拼装完全不同的写法）
static float ref_half(uint16_t h) {
    const int s = (h >> 15) & 1;
    const int e = (h >> 10) & 0x1F;
    const int m = h & 0x3FF;
    double v;
    if (e == 0) {
        v = (double)m * std::ldexp(1.0, -24);
    } else if (e == 31) {
        v = (m == 0) ? std::numeric_limits<double>::infinity()
                     : std::numeric_limits<double>::quiet_NaN();
    } else {
        v = (double)(1024 + m) * std::ldexp(1.0, e - 15 - 10);
    }
    return (float)(s ? -v : v);
}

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
#define RADIUS_HAVE_VEC 1

struct RadiusCoreArgs {
    int64_t m, k, by, bx, n, q0, q1;
    float   r2;
    float   r = 0.0f;
    bool    ignSame;
    __gm__ uint8_t *x, *y;
    __gm__ int64_t *px, *py;
    bool    seg = false;
    bool    probe = false;
    bool    bhead = false;
    __gm__ int64_t *o0, *o1;
    int64_t qblk = 0, n0 = 0, head = 0;
};

__aicore__ inline float RzBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器半精度内建；与 numpy float16->float32 逐位一致）
__aicore__ inline float RzHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) { return RzBitsToFloat(s); }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) { m <<= 1; ++shift; }
        m &= 0x3FFu;
        return RzBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) { return RzBitsToFloat(s | 0x7F800000u | (m << 13)); }
    return RzBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离；加序必须与题面/参考实现一致：(a0^2 + a1^2) + a2^2
template <int DD, bool FP16>
__aicore__ inline float RzD2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RzHalf2Float(p[0]) - y0;
        float a1 = RzHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) { float a2 = RzHalf2Float(p[2]) - y2; d2 = d2 + a2 * a2; }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) { float a2 = p[2] - y2; d2 = d2 + a2 * a2; }
    return d2;
}

__aicore__ inline void RzPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                             int64_t vi, int64_t vj,
                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }
    if (s >= a1 && s < b1) { o1[s] = vj; }
}

// 查询 i 所在 batch 的 x 窗口起点（px[b]）；找不到就夹到最后一个 batch。
__aicore__ inline int64_t RzBatchStart(const RadiusCoreArgs &a, int64_t i, int64_t &xe) {
    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0, hi = a.by - 1;
        while (lo < hi) {
            int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= i) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    xe = (a.bx > b + 1) ? a.px[b + 1] : a.n;
    if (xe > a.n) { xe = a.n; }
    int64_t xb = (a.bx > b) ? a.px[b] : 0;
    if (xb < 0) { xb = 0; }
    if (xb > a.n) { xb = a.n; }
    return xb;
}

// ---------------------------------------------------------------------
// 基准臂（A 列 / 回退臂）：逐查询标量链。它就是本地 oracle。
// ---------------------------------------------------------------------
template <int DD, bool FP16>
__aicore__ void RzChain(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                        int64_t g0, int64_t gb0, int64_t g1, int64_t gb1) {
    const int64_t k = a.k;
    const int64_t n = a.n;
    if (k <= 0) { return; }
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    for (int64_t i = qs0; i < qs1; ++i) {
        const int64_t slot = i * k;
        float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yp = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RzHalf2Float(yp[0]);
            y1 = RzHalf2Float(yp[1]);
            if (DD == 3) { y2 = RzHalf2Float(yp[2]); }
        } else {
            __gm__ float *yp = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yp[0];
            y1 = yp[1];
            if (DD == 3) { y2 = yp[2]; }
        }
        int64_t xe = n;
        int64_t xb = RzBatchStart(a, i, xe);
        int64_t cnt = 0;
        if (canScan) {
            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xb : 0;
                const int64_t je = (pass == 0) ? n : xb;
                for (int64_t j = jb; j < je; ++j) {
                    if (RzD2<DD, FP16>(a.x, j, y0, y1, y2) <= a.r2) {
                        if (!(a.ignSame && j == i)) {
                            RzPut(a.o0, a.o1, slot + cnt, i, j, g0, gb0, g1, gb1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        }
        for (; cnt < k; ++cnt) {
            RzPut(a.o0, a.o1, slot + cnt, -1, -1, g0, gb0, g1, gb1);
        }
    }
}

#ifdef RADIUS_HAVE_VEC
// =====================================================================
// 新臂（B 列）：一遍精确 + 位图位扫描 + 整行模板化落盘
//   准入（全部满足才走，否则回退标量链 —— 本臂不改任何语义）：
//     单 batch、r2 > 0、0 < k <= RZ_KMAX、k % 4 == 0、n > 0
// =====================================================================
constexpr int64_t RZ_CH   = 2048;    // 每 tile 点数
constexpr int64_t RZ_QB   = 16;      // 每轮查询数（行缓冲深度）
constexpr int64_t RZ_KMAX = 128;     // 行缓冲槽数上限

// UB 静态布局（字节，全部 32 B 对齐；合计 128 KB < 192 KB）
constexpr uint32_t RZ_RAW  = 0;        // 交错点块（fp32: 4 B/元素；fp16: 2 B/元素）
constexpr uint32_t RZ_C0   = 24576;    // 平铺后第 0 分量
constexpr uint32_t RZ_C1   = 32768;
constexpr uint32_t RZ_C2   = 40960;
constexpr uint32_t RZ_D2   = 49152;
constexpr uint32_t RZ_TT   = 57344;
constexpr uint32_t RZ_CF   = 65536;    // fp16 解码目标（float，2048*3 元素 = 24576 B）
constexpr uint32_t RZ_IDX  = 90112;    // 交错->平面 字节偏移表（2048 * 4 = 8192 B）
constexpr uint32_t RZ_MK   = 98304;    // 位压缩掩码（2048 lane / 8 = 256 B）
constexpr uint32_t RZ_ROWI = 98816;    // int64 行缓冲（RZ_QB * RZ_KMAX * 8 = 16384 B）
constexpr uint32_t RZ_ROWJ = 115200;   // 合计 131584 B = 128.5 KB < 192 KB

__aicore__ inline uint32_t RzLsbPos(uint32_t w) {
    uint32_t b = 0u;
    if ((w & 0x0000FFFFu) == 0u) { b += 16u; w >>= 16; }
    if ((w & 0x000000FFu) == 0u) { b += 8u;  w >>= 8;  }
    if ((w & 0x0000000Fu) == 0u) { b += 4u;  w >>= 4;  }
    if ((w & 0x00000003u) == 0u) { b += 2u;  w >>= 2;  }
    if ((w & 0x00000001u) == 0u) { b += 1u; }
    return b;
}

template <int DD, bool FP16>
__aicore__ bool RzOnePass(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    const int64_t n = a.n;
    const int64_t k = a.k;
    const int64_t m = a.m;
    if (!(a.bx == 1 && a.by == 1)) { return false; }          // 多 batch 不接管
    if (a.bhead) { return false; }
    if (a.ignSame) { return false; }                          // j == i 自剔除交给标量链（保正确，不赌）
    if (!(a.r2 > 0.0f)) { return false; }                     // r <= 0 整段留空 -> 交给标量链
    if (!(k > 0 && k <= RZ_KMAX)) { return false; }
    if ((k & 3) != 0) { return false; }                       // 整行 DMA 需 k*8 % 32 == 0
    if (!(n > 0)) { return false; }
    if (!(qs0 >= 0 && qs1 <= m && qs0 < qs1)) { return false; }

    LocalTensor<float> raw (TPosition::VECCALC, RZ_RAW,  (uint32_t)(RZ_CH * DD));
    LocalTensor<float> cf  (TPosition::VECCALC, RZ_CF,   (uint32_t)(RZ_CH * DD));
    LocalTensor<float> c0  (TPosition::VECCALC, RZ_C0,   (uint32_t)RZ_CH);
    LocalTensor<float> c1  (TPosition::VECCALC, RZ_C1,   (uint32_t)RZ_CH);
    LocalTensor<float> c2  (TPosition::VECCALC, RZ_C2,   (uint32_t)RZ_CH);
    LocalTensor<float> d2  (TPosition::VECCALC, RZ_D2,   (uint32_t)RZ_CH);
    LocalTensor<float> tt  (TPosition::VECCALC, RZ_TT,   (uint32_t)RZ_CH);
    LocalTensor<uint8_t> mk(TPosition::VECCALC, RZ_MK,   (uint32_t)(RZ_CH / 8));
    LocalTensor<int64_t> ri(TPosition::VECCALC, RZ_ROWI, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int64_t> rj(TPosition::VECCALC, RZ_ROWJ, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int32_t> ri32 = ri.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rj32 = rj.ReinterpretCast<int32_t>();
    LocalTensor<uint32_t> mkw = mk.ReinterpretCast<uint32_t>();

    // 交错 -> 平面的字节偏移表（Gather 的 srcOffset/srcBaseAddr 都是**字节**域；
    //   这一形态是在榜内核真机 8/8 编过的那一条，逐字沿用同一约定）。
    LocalTensor<uint32_t> idx(TPosition::VECCALC, RZ_IDX, (uint32_t)RZ_CH);
    const uint32_t chN = (uint32_t)((n < RZ_CH) ? n : RZ_CH);
    for (uint32_t e = 0; e < chN; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    GlobalTensor<float> gxf;
    GlobalTensor<half>  gxh;
    GlobalTensor<int64_t> go0, go1;
    gxf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
    go0.SetGlobalBuffer(a.o0);
    go1.SetGlobalBuffer(a.o1);

    const int64_t nTile = (n + RZ_CH - 1) / RZ_CH;

    for (int64_t qb = qs0; qb < qs1; qb += RZ_QB) {
        const int64_t nq = ((qs1 - qb) < RZ_QB) ? (qs1 - qb) : RZ_QB;
        int64_t cnt[RZ_QB];
        int64_t done   = 0;
        int64_t remain = 0;
        // 行缓冲整行预填 (-1,-1)：int64 的 -1 是全 1，按 int32 双写即是 -1
        Duplicate(ri32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        Duplicate(rj32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        for (int64_t q = 0; q < nq; ++q) { cnt[q] = 0; }
        remain = nq;
        if (remain <= 0) { continue; }

        for (int64_t it = 0; it < nTile && done < nq; ++it) {
            const int64_t base  = it * RZ_CH;
            const int64_t valid = ((n - base) < RZ_CH) ? (n - base) : RZ_CH;
            const uint32_t nf   = (uint32_t)(valid * DD);
            const uint32_t nf8  = (nf + 7u) & ~7u;
            const uint32_t al   = (uint32_t)(((valid + 63) / 64) * 64);
            // ---- 取点子块（交错）----
            if (FP16) {
                LocalTensor<half> rawh(TPosition::VECCALC, RZ_RAW, (uint32_t)(RZ_CH * DD));
                DataCopy(rawh, gxh[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Duplicate(cf, 3.0e38f, (uint32_t)(RZ_CH * DD));
                PipeBarrier<PIPE_V>();
                Cast(cf, rawh, RoundMode::CAST_NONE, (int32_t)nf8);
                PipeBarrier<PIPE_V>();
            } else {
                DataCopy(raw, gxf[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            // 尾块兜底不靠清 raw：Gather 只覆盖 [0, valid) 个通道，其余通道由下面
            //   三行 Duplicate(cN, FAR) 预填成远点 ⇒ d2 = +inf ⇒ 指示位恒 0。
            Duplicate(c0, 3.0e38f, (uint32_t)RZ_CH);
            Duplicate(c1, 3.0e38f, (uint32_t)RZ_CH);
            if (DD == 3) { Duplicate(c2, 3.0e38f, (uint32_t)RZ_CH); }
            PipeBarrier<PIPE_V>();
            if (FP16) {
                Gather(c0, cf, idx, 0u, (uint32_t)valid);
                Gather(c1, cf, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, cf, idx, 8u, (uint32_t)valid); }
            } else {
                Gather(c0, raw, idx, 0u, (uint32_t)valid);
                Gather(c1, raw, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            }
            PipeBarrier<PIPE_V>();

            for (int64_t q = 0; q < nq; ++q) {
                if (cnt[q] >= k) { continue; }
                const int64_t qi = qb + q;
                float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                if (FP16) {
                    __gm__ uint16_t *yp = reinterpret_cast<__gm__ uint16_t *>(a.y) + qi * DD;
                    y0 = RzHalf2Float(yp[0]);
                    y1 = RzHalf2Float(yp[1]);
                    if (DD == 3) { y2 = RzHalf2Float(yp[2]); }
                } else {
                    __gm__ float *yp = reinterpret_cast<__gm__ float *>(a.y) + qi * DD;
                    y0 = yp[0];
                    y1 = yp[1];
                    if (DD == 3) { y2 = yp[2]; }
                }
                // d2 = (a0^2 + a1^2) [+ a2^2]，加序与标量链逐位相同
                Adds(d2, c0, -y0, (uint32_t)al);
                Mul(d2, d2, d2, (uint32_t)al);
                Adds(tt, c1, -y1, (uint32_t)al);
                Mul(tt, tt, tt, (uint32_t)al);
                Add(d2, d2, tt, (uint32_t)al);
                if (DD == 3) {
                    Adds(tt, c2, -y2, (uint32_t)al);
                    Mul(tt, tt, tt, (uint32_t)al);
                    Add(d2, d2, tt, (uint32_t)al);
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                const uint32_t nw = al >> 5;
                int64_t *pi = &cnt[q];
                for (uint32_t w = 0; w < nw; ++w) {
                    uint32_t word = mkw.GetValue(w);
                    while (word != 0u) {
                        const uint32_t b = RzLsbPos(word);
                        word &= ~(1u << b);
                        const uint32_t lane = w * 32u + b;
                        if (lane >= (uint32_t)valid) { continue; }
                        const int64_t j = base + (int64_t)lane;
                        ri.SetValue((uint32_t)(q * k + *pi), qi);
                        rj.SetValue((uint32_t)(q * k + *pi), j);
                        ++(*pi);
                        if (*pi >= k) { break; }
                    }
                    if (*pi >= k) { break; }
                }
                if (cnt[q] >= k) { ++done; }
            }
        }
        // ---- 整行落盘：一行一条 DataCopy（槽起点 32 B 对齐需 k % 4 == 0，准入已保证）----
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (qb + q) * k;
            GlobalTensor<int64_t> h0, h1;
            h0.SetGlobalBuffer(a.o0 + slot);
            h1.SetGlobalBuffer(a.o1 + slot);
            LocalTensor<int64_t> v0 = ri[(uint32_t)(q * k)];
            LocalTensor<int64_t> v1 = rj[(uint32_t)(q * k)];
            DataCopy(h0, v0, (uint32_t)k);
            DataCopy(h1, v1, (uint32_t)k);
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
}
#endif  // RADIUS_HAVE_VEC

// ---------------------------------------------------------------------
// 分派
// ---------------------------------------------------------------------
template <int DD, bool FP16>
__aicore__ void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                               int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (qs1 <= qs0) { return; }
#ifdef RADIUS_HAVE_VEC
    const int64_t E = a.m * a.k;
    const bool fullGuard = (a0 <= 0) && (a1 <= 0) && (b0 >= E) && (b1 >= E);
    if (fullGuard) {
        if (RzOnePass<DD, FP16>(a, qs0, qs1)) { return; }
    }
#endif
    RzChain<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
}

template <int DD, bool FP16>
__aicore__ void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}

// 设备侧入口用：把整区间按两段跑（保留原内核的分段形态）
struct RzSeg { int64_t q0, q1, a0, b0, a1, b1; };

template <int DD, bool FP16>
__aicore__ void RadiusRunSegs(const RadiusCoreArgs &a, const RzSeg *s, int64_t ns) {
    for (int64_t t = 0; t < ns; ++t) {
        RadiusRunRange<DD, FP16>(a, s[t].q0, s[t].q1, s[t].a0, s[t].b0, s[t].a1, s[t].b1);
    }
}

// =====================================================================
// [2dtile 模拟器驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 同一个二进制里只装**一列**；两列分别编译（ab2dt.py 负责拼 TU）：
//   col 0 = 基线列：ops/radius/v325-multiplex 的 [CORE-BEGIN]..[CORE-END] 原样，
//           **不给** RADIUS_HAVE_VEC ⇒ 走 v325 出厂路径（逐查询标量扫描，qblk=0）
//   col 1 = 新列  ：ops/radius/v331-2dtile-fp32 的 [CORE-BEGIN]..[CORE-END] 原样，
//           **给** #define RADIUS_HAVE_VEC 1 ⇒ !seg && n>=256 && k>0 时走本发的二维分块向量路径
// 两列喂同一个用例文件、同一套 RadiusCoreArgs，落两个输出文件后逐字节比对。
//
// 用法: sim <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]
// 输出格式：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个（与 radius_ref/hostsim 一致）。
// stderr:  GATE ... / STAT ...（本目录桩的计数器，证明分块生效；真机读不到）
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

static int g_fail = 0;

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
// 写守卫按"快路"放开（a0=0,b0=E,a1=0,b1=E）：慢路的守卫几何与本次改动无关（两侧 RadiusPut
// 调用点逐字相同），慢路本地不覆盖 —— 见 NOTES §7。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) { continue; }
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);      // v317/v325 的 SetTiling 门控
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        RadiusRunRange<DD, FP16>(a);
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.xbuf = io_unhex(io_tok(f));
    c.ybuf = io_unhex(io_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配 N*D*isz\n");
        return 2;
    }
    const int64_t col  = atoll(argv[3]);
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    // 门控统计打到 stderr（ab2dt.py 汇总）：col0 = 计数形态、col1 = 位型数组形态
    fprintf(stderr, "GATE A_calls=%ld A_pos=%ld A_nan=%ld B_calls=%ld B_pos=%ld B_nan=%ld\n",
            AscendC::g_wrm_calls[0], AscendC::g_wrm_pos[0], AscendC::g_wrm_nan[0],
            AscendC::g_wrm_calls[1], AscendC::g_wrm_pos[1], AscendC::g_wrm_nan[1]);
    // [2dtile] 结构性工作量：dc = GM->UB 元素数、get/set = 标量 UB 读写次数、vec = 向量指令条数
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld wrmCalls=%ld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm,
            AscendC::g_wrm_inv[0] + AscendC::g_wrm_inv[1]);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\n",
            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);

    FILE *o = fopen(argv[2], "wb");
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
