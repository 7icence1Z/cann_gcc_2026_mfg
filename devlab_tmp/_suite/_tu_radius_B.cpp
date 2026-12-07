// 自动生成，勿手改（build/_suite_vec.py）  devlab_tmp/v2658-q2x-gated/op_kernel/radius.cpp  B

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

// =====================================================================
// [verify_us4 专用] Sort 族空桩 —— **只用于让 `RADIUS_HAVE_VEC` 列编过**。
//
// 为什么需要：`build/research/2dtile/shim2dt.h`（冻结区）从来没实现过
//   `Sort32` / `MrgSortSrcList` / `MrgSort`。父包 v2571-yub 的 B 列在 shim 下
//   **逐字复现同一批 "not declared in this scope"** ⇒ 这是脚手架的历史缺口，
//   不是本包引入的。我不改冻结区的 shim，只在本目录补一层空桩。
//
// ⚠️ 语义警告：这些是**空实现**，排序结果恒为 0。凡是走 `Sort32` / `MrgSort`
//   的腿（`RadiusQueryCells` 的格首排池、`RadiusGlobalCSR` 的段排序），在这里跑出来的
//   字节**没有语义**。所以本桩只允许用于 **`-c` 编译检查**，
//   **绝不允许**拿它跑 A/B 逐字节对拍（那样的 A==B 或 A!=B 都不能下结论）。
//   真正的排序语义验证在真机（判题/910B3）上做。
// =====================================================================
#ifndef VERIFY_US4_SORT_STUB_H
#define VERIFY_US4_SORT_STUB_H

// shim2dt.h 的 `HardEvent` 枚举**没有** `MTE2_S`（父包 v2571-yub 的 L2649/L2650 就在用，
// 逐字同缺 ⇒ 又一次脚手架缺口，不是本包引入）。这里只做词法替换让它编过；
// 编译检查只看类型与语法，硬事件对的含义在这里不参与任何语义。
#define MTE2_S MTE2_V

namespace AscendC {

// 源列表：真机形态是 4 个 64-lane 段的首地址。空桩只保留构造形态。
template <typename T>
struct MrgSortSrcList {
    template <typename A, typename B, typename C, typename D>
    MrgSortSrcList(A &&, B &&, C &&, D &&) {}
};

// Sort32(dst, src, idx, repeatTimes)
template <typename A1, typename A2, typename A3, typename A4>
inline void Sort32(A1 &&, A2 &&, A3 &&, A4 &&) {}

// MrgSort<T, isDesc>(dst, srcList, elemCount, validBit, repeatTimes)
template <typename T, bool DESC, typename A1, typename A2, typename A3, typename A4, typename A5,
          typename A6>
inline void MrgSort(A1 &&, A2 &&, A3 &&, A4 &&, A5 &&, A6 &&) {}

}  // namespace AscendC

#endif

using namespace AscendC;
#define RADIUS_HAVE_VEC 1


struct RadiusCoreArgs {
    int64_t m;
    int64_t k;
    int64_t by;
    int64_t bx;
    int64_t n;
    int64_t q0;
    int64_t q1;
    float r2;
    float r = 0.0f;
    bool ignSame;
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    bool seg = false;
    bool probe = false;
    bool bhead = false;
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
    int64_t qblk = 0;
    int64_t n0 = 0;
    int64_t head = 0;
    int64_t bn  = 0;
    int64_t bid = 0;
};

__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);
        }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

template <typename HT, typename = void> struct RadiusHalfArith {
    static constexpr bool value = false;
};
template <typename HT> struct RadiusHalfArith<HT, decltype(void(HT() + HT()))> {
    static constexpr bool value = true;
};

__aicore__ inline uint16_t RadiusF32ToF16Bits(float f) {
    union { float fv; uint32_t uv; } cv;
    cv.fv = f;
    const uint32_t u = cv.uv;
    const uint32_t s = (u >> 16) & 0x8000u;
    const uint32_t eu = (u >> 23) & 0xFFu;
    const uint32_t m = u & 0x7FFFFFu;
    if (eu == 0xFFu) { return (uint16_t)(s | 0x7C00u | ((m != 0u) ? 0x200u : 0u)); }
    const int32_t e = (int32_t)eu - 127;
    if (eu == 0u) { return (uint16_t)s; }
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }
    if (e >= -14) {
        const uint32_t keep = m >> 13;
        const uint32_t rest = m & 0x1FFFu;
        uint32_t bits = s | ((uint32_t)(e + 15) << 10) | keep;
        if (rest > 0x1000u || (rest == 0x1000u && ((keep & 1u) != 0u))) { ++bits; }
        return (uint16_t)bits;
    }
    if (e < -30) { return (uint16_t)s; }
    {
        const uint32_t mm = m | 0x800000u;
        const uint32_t sh = (uint32_t)(-e - 1);
        uint32_t q = mm >> sh;
        const uint32_t drop = (1u << sh);
        const uint32_t rem = mm & (drop - 1u);
        const uint32_t hlf = drop >> 1;
        if (rem > hlf || (rem == hlf && ((q & 1u) != 0u))) { ++q; }
        return (uint16_t)(s | q);
    }
}

template <typename HT> __aicore__ inline HT RadiusHalfFromBits(uint16_t b) {
    union { uint16_t ub; HT hb; } cv;
    cv.ub = b;
    return cv.hb;
}
template <typename HT> __aicore__ inline HT RadiusHalfFromFloat(float f) {
    return RadiusHalfFromBits<HT>(RadiusF32ToF16Bits(f));
}

template <typename HT>
__aicore__ inline void RadiusChainBatch(LocalTensor<HT> d2, LocalTensor<HT> tt,
                                        LocalTensor<HT> c0, LocalTensor<HT> c1,
                                        const HT *neg0, const HT *neg1, uint32_t na, uint32_t al,
                                        uint32_t mcnt, HT thr, LocalTensor<uint8_t> mk) {
    for (uint32_t t = 0; t < na; ++t) {
        const uint32_t off = t * al;
        Adds(d2[off], c0, neg0[t], (int32_t)al);
        Adds(tt[off], c1, neg1[t], (int32_t)al);
        PipeBarrier<PIPE_V>();
    }
    Mul(d2, d2, d2, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Mul(tt, tt, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Add(d2, d2, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    CompareScalar(mk, d2, thr, CMPMODE::LE, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
}

template <int DD>
__aicore__ inline bool RadiusBandHit(LocalTensor<int32_t> d2i, LocalTensor<float> c0,
                                     LocalTensor<float> c1, uint32_t loBits, uint32_t li,
                                     uint32_t liD2, float r2, float y0, float y1) {
    const uint32_t w = (uint32_t)d2i.GetValue(liD2 >> 1u);
    const uint32_t db = (((liD2 & 1u) == 0u) ? (w & 0xFFFFu) : (w >> 16));
    if (db <= loBits) { return true; }
    const float a0 = c0.GetValue(li) - y0;
    const float a1 = c1.GetValue(li) - y1;
    const float s0 = a0 * a0;
    const float s1 = a1 * a1;
    (void)DD;
    return ((s0 + s1) <= r2);
}

#ifdef V2047_C3_BAND_PROBE
static thread_local long long g_c3dbg[64] = {0};
static thread_local long long g_c3dbg_n = 0;
#endif

template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

__aicore__ inline void RadiusPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                                 int64_t vi, int64_t vj,
                                 int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }
    if (s >= a1 && s < b1) { o1[s] = vj; }
}

struct RadiusSeg {
    int64_t q0;
    int64_t q1;
    int64_t a0;
    int64_t b0;
    int64_t a1;
    int64_t b1;
};

template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t a0 = 0, int64_t b0 = 0x7FFFFFFFFFFFFFFFLL,
                                       int64_t a1 = 0, int64_t b1 = 0x7FFFFFFFFFFFFFFFLL,
                                       bool probe = false,
                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {
    (void)yb;
    const int64_t slot = i * k;
    int64_t cnt = 0;
    const bool v313 = probe && (xbe > xb) && (n > 0);
    if (r > 0.0f || r2 > 0.0f) {
        if (v313) {
            int64_t c = 0;
            for (int64_t t = xb; t < xbe; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) { ++c; }
                }
            }
            const int64_t ch = (c < k) ? c : k;
            for (int64_t t = 0; t < n && cnt < ch; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                        ++cnt;
                    }
                }
            }
            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xbe : 0;
                const int64_t je = (pass == 0) ? n : xb;
                for (int64_t t = jb; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        } else {
        int64_t j = xb;
        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
        const int64_t p0end = bhead ? xbe : xe;
        const int64_t p1end = bhead ? n : xb;
        const int64_t jend = (pass == 0) ? p0end : p1end;
        for (; j + 4 <= jend; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && (j + 0) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 0, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && (j + 1) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 1, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && (j + 2) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 2, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && (j + 3) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 3, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
        }
        for (; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
            j = 0;
        }
        }
    }
radius_done:
    for (int64_t c = cnt; c < k; ++c) {
        RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);
    }
}


template <int DD, bool FP16>
__aicore__ inline void RadiusLoadPoint(__gm__ uint8_t *base, int64_t j,
                                       float &c0, float &c1, float &c2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        c0 = RadiusHalf2Float(p[0]);
        c1 = RadiusHalf2Float(p[1]);
        c2 = (DD == 3) ? RadiusHalf2Float(p[2]) : 0.0f;
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
        c0 = p[0];
        c1 = p[1];
        c2 = (DD == 3) ? p[2] : 0.0f;
    }
}

template <int DD, bool FP16, int QB>
__aicore__ inline void RadiusScanBlock(const RadiusCoreArgs &a, int64_t i0, int64_t nq,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t k = a.k;
    float q0y[QB];
    float q1y[QB];
    float q2y[QB];
    int64_t cnt[QB];
    int64_t slot[QB];
    for (int64_t q = 0; q < QB; ++q) {
        cnt[q] = 0;
        slot[q] = 0;
        q0y[q] = 0.0f;
        q1y[q] = 0.0f;
        q2y[q] = 0.0f;
    }
    for (int64_t q = 0; q < QB; ++q) {
        if (q >= nq) { break; }
        const int64_t i = i0 + q;
        slot[q] = i * k;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            q0y[q] = RadiusHalf2Float(yh[0]);
            q1y[q] = RadiusHalf2Float(yh[1]);
            if (DD == 3) { q2y[q] = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            q0y[q] = yf[0];
            q1y[q] = yf[1];
            if (DD == 3) { q2y[q] = yf[2]; }
        }
    }
    if (k > 0 && (a.r > 0.0f || a.r2 > 0.0f)) {
        const float r2 = a.r2;
        const int64_t n = a.n;
        const bool ign = a.ignSame;
        int64_t nfull = 0;
        int64_t j = 0;
        for (; j + 4 <= n; j += 4) {
            float x0[4];
            float x1[4];
            float x2[4];
            RadiusLoadPoint<DD, FP16>(a.x, j + 0, x0[0], x1[0], x2[0]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 1, x0[1], x1[1], x2[1]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 2, x0[2], x1[2], x2[2]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 3, x0[3], x1[3], x2[3]);
            for (int64_t q = 0; q < QB; ++q) {
                if (q >= nq) { break; }
                if (cnt[q] >= k) { continue; }
                for (int u = 0; u < 4; ++u) {
                    const float d0 = x0[u] - q0y[q];
                    const float d1 = x1[u] - q1y[q];
                    float d2 = d0 * d0 + d1 * d1;
                    if (DD == 3) {
                        const float dz = x2[u] - q2y[q];
                        d2 = d2 + dz * dz;
                    }
                    if (d2 <= r2) {
                        if (!(ign && (j + u) == i0 + q)) {
                            RadiusPut(a.o0, a.o1, slot[q] + cnt[q], i0 + q, j + u, a0, b0, a1, b1);
                            ++cnt[q];
                            if (cnt[q] >= k) { ++nfull; break; }
                        }
                    }
                }
            }
            if (nfull >= nq) { goto block_tail; }
        }
        for (; j < n; ++j) {
            float v0 = 0.0f;
            float v1 = 0.0f;
            float v2 = 0.0f;
            RadiusLoadPoint<DD, FP16>(a.x, j, v0, v1, v2);
            for (int64_t q = 0; q < QB; ++q) {
                if (q >= nq) { break; }
                if (cnt[q] >= k) { continue; }
                const float d0 = v0 - q0y[q];
                const float d1 = v1 - q1y[q];
                float d2 = d0 * d0 + d1 * d1;
                if (DD == 3) {
                    const float dz = v2 - q2y[q];
                    d2 = d2 + dz * dz;
                }
                if (d2 <= r2) {
                    if (!(ign && j == i0 + q)) {
                        RadiusPut(a.o0, a.o1, slot[q] + cnt[q], i0 + q, j, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] >= k) { ++nfull; }
                    }
                }
            }
            if (nfull >= nq) { break; }
        }
    }
block_tail:
    for (int64_t q = 0; q < QB; ++q) {
        if (q >= nq) { break; }
        for (int64_t c = cnt[q]; c < k; ++c) {
            RadiusPut(a.o0, a.o1, slot[q] + c, -1, -1, a0, b0, a1, b1);
        }
    }
}

template <int DD, bool FP16>
__aicore__ inline void RadiusRunRangeBlocked(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    int64_t qb = a.qblk;
    qb = (qb >= 8) ? 8 : ((qb >= 4) ? 4 : ((qb >= 2) ? 2 : 1));
    for (int64_t i0 = qs0; i0 < qs1; i0 += qb) {
        const int64_t nq = ((qs1 - i0) < qb) ? (qs1 - i0) : qb;
        if (qb == 8) {
            RadiusScanBlock<DD, FP16, 8>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 4) {
            RadiusScanBlock<DD, FP16, 4>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 2) {
            RadiusScanBlock<DD, FP16, 2>(a, i0, nq, a0, b0, a1, b1);
        } else {
            RadiusScanBlock<DD, FP16, 1>(a, i0, nq, a0, b0, a1, b1);
        }
    }
}


#ifdef RADIUS_HAVE_VEC
using namespace AscendC;

constexpr int64_t VEC_CH  = 1024;
constexpr int64_t VEC_REP = VEC_CH / 64;
constexpr int64_t VEC_QB  = 16;
constexpr int64_t VEC_GSL = 256;
constexpr float   VEC_FAR = 1.0e30f;

template <int DD>
__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.01f + 1e-30f;
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);

    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GSL));

    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);

    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (bq + q) * DD;
            y0[q] = yf[0];
            y1[q] = yf[1];
            y2[q] = (DD == 3) ? yf[2] : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;
            if (!full[q]) { ++remain; }
        }
        const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            const int64_t base = it * VEC_CH;
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, idx, 0u, (uint32_t)valid);
            Gather(c1, raw, idx, 4u, (uint32_t)valid);
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);

            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                Mul(d2, d2, d2, (uint32_t)VEC_CH);
                Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                Mul(tt, tt, tt, (uint32_t)VEC_CH);
                Add(d2, d2, tt, (uint32_t)VEC_CH);
                if (DD == 3) {
                    Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                }
                PipeBarrier<PIPE_V>();
                Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                PipeBarrier<PIPE_V>();
                const int64_t gb = q * VEC_GSL;
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);

            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gb = q * VEC_GSL;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                    const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                    for (uint32_t e = 0; e < 64u; ++e) {
                        const int64_t jj = rb * 64 + (int64_t)e;
                        if (jj >= valid) { break; }
                        const int64_t g = base + jj;
                        if (a.ignSame && g == (bq + q)) { continue; }
                        if (!(RadiusDist2<DD, false>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
                        RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] == kk) { full[q] = true; --remain; break; }
                    }
                    if (full[q]) { break; }
                }
            }
        }
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}


template <int DD>
__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.02f + 1e-4f;
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    const int     castN = (int)(VEC_CH * DD);

    uint32_t cur = 0u;
    const uint32_t oRawH = cur; cur += (uint32_t)(VEC_CH * DD * 2);
    const uint32_t oRawF = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG   = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);

    LocalTensor<half>     rawH(TPosition::VECCALC, oRawH, (uint32_t)(VEC_CH * DD));
    LocalTensor<float>    rawF(TPosition::VECCALC, oRawF, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx (TPosition::VECCALC, oIdx,  (uint32_t)VEC_CH);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,   (uint32_t)VEC_CH);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,   (uint32_t)VEC_CH);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,   (uint32_t)VEC_CH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,   (uint32_t)VEC_CH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,   (uint32_t)VEC_CH);
    LocalTensor<float>    gg  (TPosition::VECCALC, oGG,   (uint32_t)(VEC_QB * VEC_GSL));

    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ half *xgph = reinterpret_cast<__gm__ half *>(a.x);
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(xgph);

    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (bq + q) * DD;
            y0[q] = RadiusHalf2Float(yh[0]);
            y1[q] = RadiusHalf2Float(yh[1]);
            y2[q] = (DD == 3) ? RadiusHalf2Float(yh[2]) : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;
            if (!full[q]) { ++remain; }
        }
        const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            const int64_t base  = it * VEC_CH;
            const int64_t valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            const uint32_t nf16  = (nf + 15u) & ~15u;
            DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(rawF, rawH, RoundMode::CAST_NONE, castN);
            PipeBarrier<PIPE_V>();
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            const uint32_t nG = ((uint32_t)valid + 7u) & ~7u;
            Gather(c0, rawF, idx, 0u, nG);
            Gather(c1, rawF, idx, 4u, nG);
            if (DD == 3) { Gather(c2, rawF, idx, 8u, nG); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);

            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                Mul(d2, d2, d2, (uint32_t)VEC_CH);
                Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                Mul(tt, tt, tt, (uint32_t)VEC_CH);
                Add(d2, d2, tt, (uint32_t)VEC_CH);
                if (DD == 3) {
                    Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                }
                PipeBarrier<PIPE_V>();
                Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                PipeBarrier<PIPE_V>();
                const int64_t gb = q * VEC_GSL;
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);

            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gb = q * VEC_GSL;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                    const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                    for (uint32_t e = 0; e < 64u; ++e) {
                        const int64_t jj = rb * 64 + (int64_t)e;
                        if (jj >= valid) { break; }
                        const int64_t g = base + jj;
                        if (a.ignSame && g == (bq + q)) { continue; }
                        if (!(RadiusDist2<DD, true>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
                        RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] == kk) { full[q] = true; --remain; break; }
                    }
                    if (full[q]) { break; }
                }
            }
        }
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}

constexpr int64_t GRID_NB     = 2048;
constexpr int64_t GRID_QMAX   = 512;
constexpr int64_t GRID_NS2    = 45;
constexpr int64_t GRID_NS3    = 12;
constexpr int64_t GRID_NC2    = GRID_NS2 * GRID_NS2;
constexpr int64_t GRID_NC3    = GRID_NS3 * GRID_NS3 * GRID_NS3;
constexpr int64_t GRID_CELMAX = 27;
constexpr int64_t GRID_DEG_DIV = 4;
constexpr float   GRID_MAGIC  = 8388608.0f;
constexpr float   GRID_FAR    = 1.0e30f;

template <int DD> struct GridDims {};
template <> struct GridDims<2> { enum { NS = (int)GRID_NS2, NC = (int)GRID_NC2 }; };
template <> struct GridDims<3> { enum { NS = (int)GRID_NS3, NC = (int)GRID_NC3 }; };


#ifndef NRC_GM_PLANE
#define NRC_GM_PLANE 0
#ifndef V352_LSB
#define V352_LSB 1
#endif
#endif

template <int DD>
struct GrdChunk {
    enum { NB = 2048 };
    enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };
};


template <typename T>
__aicore__ inline LocalTensor<T> &RadiusMutable(const LocalTensor<T> &t) {
    return const_cast<LocalTensor<T> &>(t);
}

template <int DD>
__aicore__ inline void RadiusBuildDeintMask(const LocalTensor<int32_t> &pm, uint32_t nwtot) {
    LocalTensor<int32_t> &pmw = RadiusMutable(pm);
    if constexpr (DD == 2) {
        Duplicate(pmw, (int32_t)0x55555555, (int32_t)nwtot);
        Duplicate(pmw[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);
        PipeBarrier<PIPE_ALL>();
    } else if constexpr (DD == 3) {

        const int32_t W0 = (int32_t)0x49249249;
        const int32_t W1 = (int32_t)0x92492492;
        const int32_t W2 = (int32_t)0x24924924;
        for (int p = 0; p < 3; ++p) {
            const uint32_t off = (uint32_t)p * nwtot;
            const int32_t a0 = (p == 0) ? W0 : ((p == 1) ? W1 : W2);
            const int32_t a1 = (p == 0) ? W1 : ((p == 1) ? W2 : W0);
            const int32_t a2 = (p == 0) ? W2 : ((p == 1) ? W0 : W1);
            const uint32_t seed = (nwtot < 24u) ? nwtot : 24u;
            for (uint32_t j = 0u; j < seed; ++j) {
                const uint32_t r = j % 3u;
                pmw.SetValue(off + j, (r == 0u) ? a0 : ((r == 1u) ? a1 : a2));
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t k = 24u;
            while (k < nwtot) {
                const uint32_t nb = ((nwtot - k) < k) ? (nwtot - k) : k;
                Adds(pmw[off + k], pmw[off], (int32_t)0, (int32_t)nb);
                PipeBarrier<PIPE_V>();
                k += nb;
            }
        }
        PipeBarrier<PIPE_ALL>();
    }
}

struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};

template <typename ARGS>
__aicore__ inline void RadiusPut2(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
                                  int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (sk.burst) {
        sk.Put(s, vi, vj);
        return;
    }
    RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);
}


#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }
}





inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
}
#endif








template <int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {

    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);
    const int64_t QM  = GRID_QMAX;
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);
    const uint32_t oMK  = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);
    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);

    const uint32_t oQYB  = cur; cur = ((cur + (uint32_t)((QM * DD + 16) * 4) + 63u) & ~63u);
    const uint32_t oQYBH = cur; cur = ((cur + (uint32_t)(FP16 ? ((QM * DD + 16) * 2) : 0) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    enum { WSLOT = 4096 };
    enum { WCHUNK = 4096 };
    const uint32_t oW0 = (ubEnd + 63u) & ~63u;
    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
    if (ubEnd > (188u * 1024u)) { return false; }
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;


    enum { VCAP = 512 };
    const uint32_t vcap = (DD == 2) ? (uint32_t)VCAP : 8u;
    const uint32_t oBW0 = (wEnd + 63u) & ~63u;
    const uint32_t oBW1 = oBW0 + vcap * 4u;
    const uint32_t vEnd = oBW1 + vcap * 4u;
    const bool vOK = wOK && (vEnd <= (188u * 1024u));
    LocalTensor<int32_t> rw0(TPosition::VECCALC, oBW0, vcap);
    LocalTensor<int32_t> rw1(TPosition::VECCALC, oBW1, vcap);

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,  (uint32_t)NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,  (uint32_t)NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,  (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)NB);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);
    LocalTensor<int32_t>  pmsk(TPosition::VECCALC, oIX,  (uint32_t)NB);
#if !NRC_GM_PLANE
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);
    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));
#endif
#if !NRC_GM_PLANE
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));
    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD) : 1));
#endif
    LocalTensor<float>    qy0 (TPosition::VECCALC, oQY0, (uint32_t)QM);
    LocalTensor<float>    qy1 (TPosition::VECCALC, oQY1, (uint32_t)QM);
    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);
    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    LocalTensor<float>    qyb (TPosition::VECCALC, oQYB,  (uint32_t)(QM * DD + 16));
    LocalTensor<half>     qybh(TPosition::VECCALC, oQYBH, (uint32_t)(FP16 ? (QM * DD + 16) : 1));

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

    GlobalTensor<float> gy;
    gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    GlobalTensor<half> gyh;
    gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));


#if NRC_GM_PLANE
    if (n >= 8) {
        DataCopyExtParams cpp;
        cpp.blockCount = (uint16_t)8u; cpp.blockLen = 4u;
        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
        DataCopyPadExtParams<float> ppp;
        ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
        DataCopyPad(c0, gx[0], cpp, ppp);
        DataCopyPad(c1, gx[1], cpp, ppp);
        if (DD == 3) { DataCopyPad(c2, gx[2], cpp, ppp); }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        bool ok = true;
        for (uint32_t e = 0; e < 8u; ++e) {
            if (c0.GetValue(e) != xgp[e * (uint32_t)DD + 0u]) { ok = false; }
            if (c1.GetValue(e) != xgp[e * (uint32_t)DD + 1u]) { ok = false; }
            if (DD == 3) {
                if (c2.GetValue(e) != xgp[e * (uint32_t)DD + 2u]) { ok = false; }
            }
        }
        if (!ok) { return false; }
    }
#endif


    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);


    const int32_t st = (int32_t)((DD == 2) ? 1 : (DD * 4));

    int64_t preNb = -1;
#if !NRC_GM_PLANE
    {
        const int64_t pLo = a.n0;
        const int64_t pHi = n;
        if (pLo < pHi) {
            const int64_t pvalid = ((pHi - pLo) < NB) ? (pHi - pLo) : NB;
            if (FP16) {
                const uint32_t pnfh = (uint32_t)(((pvalid * DD) + 15) & ~((int64_t)15));
                DataCopy(rawH, gxh[(uint32_t)(pLo * DD)], pnfh);
            } else {
                const uint32_t pnf8 = (uint32_t)(((pvalid * DD) + 7) & ~((int64_t)7));
                DataCopy(raw, gx[(uint32_t)(pLo * DD)], pnf8);
            }
            preNb = pLo;
        }
    }
#endif

#if !NRC_GM_PLANE
    {
        LocalTensor<int32_t> ixi_tab = ix.template ReinterpretCast<int32_t>();
        const uint32_t seed = (ntab < 8u) ? ntab : 8u;
        for (uint32_t j = 0u; j < seed; ++j) {
            ixi_tab.SetValue(j, (int32_t)j * st);
        }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
            const uint32_t cnt = ((ntab - sp) < sp) ? (ntab - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixi_tab[sp], ixi_tab, (int32_t)sp * st, c8);
            PipeBarrier<PIPE_V>();
        }
    }
#endif
    PipeBarrier<PIPE_ALL>();

    const uint32_t nwtot = (uint32_t)((int64_t)DD * NB / 32);
    if constexpr (DD == 2) {
        RadiusBuildDeintMask<DD>(pmsk, nwtot);
    } else {
        (void)nwtot;
    }


    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        const int64_t sbase = qbase * kk;
        const int64_t nslot = nq * kk;
        bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                  (((nslot * 8) & 31) == 0) &&
                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);

        const bool vecOK = vOK && bs && (DD == 2) && (!a.ignSame) && (kk >= 64) &&
                           (kk <= (int64_t)vcap) && ((kk & 7) == 0);
        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;

        if (bs) {
            LocalTensor<int32_t> w0v = sk.u0.template ReinterpretCast<int32_t>();
            LocalTensor<int32_t> w1v = sk.u1.template ReinterpretCast<int32_t>();
            Duplicate(w0v, (int32_t)-1, (uint32_t)(2 * nslot));
            Duplicate(w1v, (int32_t)-1, (uint32_t)(2 * nslot));
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
        }
        int64_t remain = 0;
        bool vecUBw = false;




        const int64_t yLen  = nq * DD;
        const int64_t yGran = FP16 ? 16 : 8;
        const int64_t y0    = qbase * DD;
        const int64_t ybase = y0 & ~(yGran - 1);
        const int64_t yoff  = y0 - ybase;
        const int64_t yfin  = ((yoff + yLen + yGran - 1) / yGran) * yGran;
        const bool ybulk = (yfin <= (int64_t)(QM * DD + 16)) && (ybase + yfin <= a.m * DD);
        if (ybulk) {
            if (FP16) {
                DataCopy(qybh, gyh[(uint32_t)ybase], (uint32_t)yfin);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(qyb, qybh, RoundMode::CAST_NONE, (int32_t)yfin);
            } else {
                DataCopy(qyb, gy[(uint32_t)ybase], (uint32_t)yfin);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            PipeBarrier<PIPE_ALL>();
        }
        for (int64_t q = 0; q < nq; ++q) {
            if (!ybulk) {
                if (FP16) {
                    __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                    qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                    qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                    if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }
                } else {
                    __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
                    qy0.SetValue((uint32_t)q, yf[0]);
                    qy1.SetValue((uint32_t)q, yf[1]);
                    if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
                }
            }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();

        for (int64_t rot = 0; rot < 2 && remain > 0; ++rot) {
            const int64_t lo = (rot == 0) ? a.n0 : 0;
            const int64_t hi = (rot == 0) ? n : (a.n0 + a.head);
        for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {
            const int64_t valid = ((hi - nbase) < NB) ? (hi - nbase) : NB;
            const uint32_t nvu = (uint32_t)valid;
            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);

#if NRC_GM_PLANE
            DataCopyExtParams cpp;
            cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;
            cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
            DataCopyPadExtParams<float> ppp;
            ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
            DataCopyPad(c0, gx[(uint32_t)(nbase * DD) + 0u], cpp, ppp);
            DataCopyPad(c1, gx[(uint32_t)(nbase * DD) + 1u], cpp, ppp);
            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp); }
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
#else
            const bool pre = (rot == 0 && nbase == preNb);
            if (pre) { preNb = -1; }
            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
            if (FP16) {
                const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
                if (!pre) { DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh); }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
            } else {
                if (!pre) { DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8); }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }

            if constexpr (DD == 2) {
                {
                    const uint32_t nacnt = (uint32_t)(nvu * (uint32_t)DD);
                    LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
                    uint64_t rsv = 0;
                    GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
                               true, nacnt, {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
                               true, nacnt, {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                }
                const uint32_t nvu8 = (uint32_t)((nvu + 7u) & ~7u);
                if (nvu < al) {
                    for (uint32_t e = nvu; e < nvu8; ++e) {
                        c0.SetValue(e, GRID_FAR);
                        c1.SetValue(e, GRID_FAR);
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (nvu8 < al) {
                        Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                        Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                    }
                    PipeBarrier<PIPE_V>();
                }
            } else {
                const uint32_t pf  = (uint32_t)((nvu / 64u) * 64u);
                const uint32_t pfl = (uint32_t)(al - pf);
                if (pfl > 0u) {
                    Duplicate(c0[pf], GRID_FAR, pfl);
                    Duplicate(c1[pf], GRID_FAR, pfl);
                    if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
                }
                PipeBarrier<PIPE_V>();
                Gather(c0, raw, ix, 0u, nvu);
                Gather(c1, raw, ix, 4u, nvu);
                if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
                PipeBarrier<PIPE_V>();
            }
            if (rot == 0 && a.head > 0 && nbase == lo) {
                for (int64_t p = 0; p < a.head; ++p) {
                    c0.SetValue((uint32_t)p, GRID_FAR);
                    c1.SetValue((uint32_t)p, GRID_FAR);
                    if (DD == 3) { c2.SetValue((uint32_t)p, GRID_FAR); }
                }
                PipeBarrier<PIPE_ALL>();
            }
#endif

            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }

                const uint32_t yq = (uint32_t)(yoff + q * DD);
                const float yy0 = ybulk ? qyb.GetValue(yq)       : qy0.GetValue((uint32_t)q);
                const float yy1 = ybulk ? qyb.GetValue(yq + 1u)  : qy1.GetValue((uint32_t)q);
                const float yy2 = (DD == 3) ? (ybulk ? qyb.GetValue(yq + 2u)
                                                     : qy2.GetValue((uint32_t)q)) : 0.0f;

                const int64_t qi   = qbase + q;
                const int64_t qrow = qi * kk;

                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);


                if constexpr (DD == 2) {
                    if (vecOK && cntq == 0 && qrow >= a0 && (qrow + kk) <= b0 &&
                        qrow >= a1 && (qrow + kk) <= b1) {
                        uint64_t selv = 0;
                        GatherMask(sel, ix.template ReinterpretCast<int32_t>(),
                                   mk8.template ReinterpretCast<uint32_t>(), true, nvu,
                                   {1, 1, 0, 0}, selv);
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        int64_t nh = (int64_t)selv;
                        if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                        if (nh >= kk) {

                            const uint32_t sl = (uint32_t)(qrow - sbase);
                            Duplicate(rw0, (int32_t)qi, (int32_t)kk);
                            Adds(rw1, sel, (int32_t)0, (int32_t)kk);
                            PipeBarrier<PIPE_V>();
                            Cast(sk.u0[sl], rw0, RoundMode::CAST_NONE, (int32_t)kk);
                            Cast(sk.u1[sl], rw1, RoundMode::CAST_NONE, (int32_t)kk);
                            vecUBw = true;
                            cntq = kk;
                        } else {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                        qct.SetValue((uint32_t)q, (uint32_t)cntq);
                        if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
                        continue;
                    }
                }
                if (!segGate) {

                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(sel, ix.template ReinterpretCast<int32_t>(), mk8.template ReinterpretCast<uint32_t>(), true, nvu,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    int64_t nh = (int64_t)selv;
                    if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                    auto sel2 = sel.template ReinterpretCast<int64_t>();
                    if (a.ignSame) {
                        int64_t r = 0;
                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / st);
                            if (g != qi) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }
                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / st);
                            if (g != qi) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }
                        }
                        for (; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / st);
                            if (g == qi) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    } else {
                        int64_t r = 0;
                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / st);
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / st);
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                        }
                        for (; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / st);
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }
                } else {

                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    PipeBarrier<PIPE_ALL>();
                    const int32_t nseg = (int32_t)(al >> 5);
                    for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                        if (mkw.GetValue((uint32_t)s) == 0u) { continue; }
                        LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 32) * 4u), 32u);
                        LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 4)), 1u);
                        uint64_t selv = 0;
                        GatherMask(sel, ixseg.template ReinterpretCast<int32_t>(), mkseg, true, 32,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > 32) { nh = 32; }
                        if (a.ignSame) {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / st);
                                if (g == qi) { continue; }
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        } else {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / st);
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                    }
                }
                qct.SetValue((uint32_t)q, (uint32_t)cntq);
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }
        }

        if (!bs) {
            for (int64_t q = 0; q < nq; ++q) {
                const int64_t i = qbase + q;
                const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
                for (int64_t c = cs; c < kk; ++c) {
                    RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
                }
            }
        }

        if (sk.burst) {
            if (vecUBw) {
                SetFlag<HardEvent::V_MTE3>(0);
                WaitFlag<HardEvent::V_MTE3>(0);
            }
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw0;
            GlobalTensor<int64_t> gw1;
            gw0.SetGlobalBuffer(a.o0);
            gw1.SetGlobalBuffer(a.o1);
            for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {
                const int64_t rem = nslot - f;
                const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen   = (uint32_t)(len * 8);
                cp.srcStride  = 0u;
                cp.dstStride  = 0u;
                cp.rsv        = 0u;
                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
                DataCopyPad(gw0[sbase + f], v0, cp);
                DataCopyPad(gw1[sbase + f], v1, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
        }
    }
    return true;
}


#ifdef V2007_C3AN_PROBE
static long long g_v2007_launch  = 0;
static long long g_v2007_batches = 0;
static long long g_v2007_hits    = 0;
static long long g_v2007_queries = 0;
static long long g_v2007_chunks  = 0;
#endif

template <int DD, bool FP16, typename HT = half>
__aicore__ __attribute__((noinline)) bool RadiusTile4Scan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (DD != 2) {
        return false;
    } else {
        const int64_t n  = a.n;
        const int64_t kk = a.k;
        const int64_t nq = qs1 - qs0;
        const int64_t NB = (int64_t)GrdChunk<DD>::NB;

        if (n < 1024 || n > 65536) { return false; }
        if (kk < 8 || kk > 512 || ((kk & 7) != 0)) { return false; }
        if (nq < 1) { return false; }
        if (a.seg || a.ignSame) { return false; }
        if (a.bx != 1 || a.by != 1) { return false; }
        if (a.head != 0 || a.n0 != 0) { return false; }
        if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.4e38f)) { return false; }
        if (a.m <= 0 || a.m > 16777215) { return false; }

        const int64_t sbase = qs0 * kk;
        const int64_t nslot = nq * kk;
        if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }
        if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }

        int64_t qchunk = (int64_t)2048 / kk;
        if (qchunk > 32) { qchunk = 32; }
        if (qchunk < 4) { return false; }
        if (kk > 32) { return false; }

        HT hR2Hi{};
        uint16_t r2LoBits = 0u;
        if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
            hR2Hi = RadiusHalfFromFloat<HT>(a.r2 * 1.02f);
            r2LoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);
        }
        const bool hfastRun = ((DD == 2) && FP16 && RadiusHalfArith<HT>::value &&
                               (a.r >= 0.01f) && (a.r <= 100.0f));

        uint32_t cur = 0u;
        const uint32_t NBu = (uint32_t)NB;
        const uint32_t nwtot = (uint32_t)((int64_t)DD * NB / 32);
        const uint32_t oMKP  = cur; cur = ((cur + 2u * nwtot * 4u + 63u) & ~63u);
        const uint32_t oIX   = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);
        const uint32_t oRAW  = cur; cur = ((cur + NBu * (uint32_t)DD * 4u + 63u) & ~63u);
        const uint32_t oRAWH = cur; cur = ((cur + (FP16 ? (NBu * (uint32_t)DD * 2u) : 0u) + 63u) & ~63u);
        const uint32_t oC0   = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);
        const uint32_t oC1   = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);
        const uint32_t oC0H  = cur; cur = ((cur + (FP16 ? NBu * 2u : 0u) + 63u) & ~63u);
        const uint32_t oC1H  = cur; cur = ((cur + (FP16 ? NBu * 2u : 0u) + 63u) & ~63u);
        const uint32_t oD2B  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oTTB  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oSEL  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oMK4  = cur; cur = ((cur + 576u + 63u) & ~63u);
        const uint32_t oQY0  = cur; cur = ((cur + 32u * 4u + 63u) & ~63u);
        const uint32_t oQY1  = cur; cur = ((cur + 32u * 4u + 63u) & ~63u);
        const uint32_t ubEnd = cur;

        const uint32_t WSLOT4 = 2048u;
        const uint32_t nblk  = (uint32_t)(((int64_t)n + NB - 1) / NB);
        const uint32_t PST   = 32u * nblk;
        const uint32_t MST   = ((4u * nblk + 31u) & ~31u);
        const uint32_t SEQB  = 2u * PST * 4u;
        const uint32_t tailCap = (188u * 1024u) - 2u * WSLOT4 * 8u - ubEnd;
        if (tailCap <= SEQB + 4u * (PST * 4u + MST)) { return false; }
        {
            const uint32_t perQ = PST * 4u + MST;
            const int64_t  pcq  = (int64_t)((tailCap - SEQB) / perQ);
            if (pcq < qchunk) { qchunk = pcq; }
            if (qchunk < 4) { return false; }
        }
        const uint32_t oSEQ  = (ubEnd + 63u) & ~63u;
        const uint32_t oJM   = (oSEQ + SEQB + 63u) & ~63u;
        const uint32_t oPOOL = (oJM + (uint32_t)qchunk * MST + 63u) & ~63u;
        const uint32_t oW0 = (oPOOL + (uint32_t)qchunk * PST * 4u + 63u) & ~63u;
        const uint32_t oW1 = oW0 + WSLOT4 * 8u;
        const uint32_t wEnd = oW1 + WSLOT4 * 8u;
        if (wEnd > (188u * 1024u)) { return false; }

        LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oMKP, (uint32_t)(2u * nwtot));
        LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,  NBu);
        LocalTensor<int64_t>  ix64 (TPosition::VECCALC, oIX,  (uint32_t)(NBu / 2u));
        LocalTensor<float>    raw  (TPosition::VECCALC, oRAW, (uint32_t)(NBu * (uint32_t)DD));
        LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH,
                                    (uint32_t)(FP16 ? (NBu * (uint32_t)DD) : 1u));
        LocalTensor<float>    c0   (TPosition::VECCALC, oC0,  NBu);
        LocalTensor<float>    c1   (TPosition::VECCALC, oC1,  NBu);
        LocalTensor<float>    d2b  (TPosition::VECCALC, oD2B, 2u * NBu);
        LocalTensor<float>    ttb  (TPosition::VECCALC, oTTB, 2u * NBu);
        LocalTensor<uint8_t>  mk4  (TPosition::VECCALC, oMK4, 576u);
        LocalTensor<float>    qy0  (TPosition::VECCALC, oQY0, 32u);
        LocalTensor<float>    qy1  (TPosition::VECCALC, oQY1, 32u);
        LocalTensor<int32_t>  jseq (TPosition::VECCALC, oSEQ, PST);
        LocalTensor<int32_t>  iseq (TPosition::VECCALC, (uint32_t)(oSEQ + PST * 4u), PST);
        LocalTensor<uint32_t> jm   (TPosition::VECCALC, oJM, (uint32_t)((uint32_t)qchunk * (MST >> 2)));
        LocalTensor<HT>      c0h  (TPosition::VECCALC, oC0H, FP16 ? NBu : 1u);
        LocalTensor<HT>      c1h  (TPosition::VECCALC, oC1H, FP16 ? NBu : 1u);
        LocalTensor<HT>      d2h  (TPosition::VECCALC, oD2B, 4u * NBu);
        LocalTensor<HT>      tth  (TPosition::VECCALC, oTTB, 4u * NBu);
        LocalTensor<int32_t> d2i  (TPosition::VECCALC, oD2B, 2u * NBu);

        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

        int64_t preNb = -1;
        {
            const int64_t pvalid = (n < NB) ? n : NB;
            if (FP16) {
                uint32_t pnfh = (uint32_t)(((pvalid * DD) + 15) & ~((int64_t)15));
                DataCopy(rawH, gxh[(uint32_t)0], pnfh);
            } else {
                uint32_t pnf8 = (uint32_t)(((pvalid * DD) + 7) & ~((int64_t)7));
                DataCopy(raw, gx[0], pnf8);
            }
            preNb = 0;
        }





        {
            LocalTensor<int32_t> ixt = ix.template ReinterpretCast<int32_t>();
            const uint32_t ntab = (uint32_t)NB;
            const uint32_t seed = (ntab < 8u) ? ntab : 8u;
            for (uint32_t j = 0u; j < seed; ++j) {
                ixt.SetValue(j, (int32_t)j);
            }
            PipeBarrier<PIPE_ALL>();
            for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
                const uint32_t cnt = ((ntab - sp) < sp) ? (ntab - sp) : sp;
                const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
                Adds(ixt[sp], ixt, (int32_t)sp, c8);
                PipeBarrier<PIPE_V>();
            }
        }
        PipeBarrier<PIPE_ALL>();
        RadiusBuildDeintMask<DD>(pmsk, nwtot);


        for (int64_t qoff = 0; qoff < nq; qoff += qchunk) {
            const int64_t cnq    = ((nq - qoff) < qchunk) ? (nq - qoff) : qchunk;
            const int64_t cqs0   = qs0 + qoff;
            const int64_t csbase = cqs0 * kk;
            const int64_t cnslot = cnq * kk;
            if (cnslot > (int64_t)WSLOT4) { return false; }
#ifdef V2007_C3AN_PROBE
            ++g_v2007_chunks;
#endif

            for (int64_t q = 0; q < cnq; ++q) {
                if (FP16) {
                    __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (cqs0 + q) * DD;
                    qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                    qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                } else {
                    __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (cqs0 + q) * DD;
                    qy0.SetValue((uint32_t)q, yf[0]);
                    qy1.SetValue((uint32_t)q, yf[1]);
                }
            }
            PipeBarrier<PIPE_ALL>();

            {
                LocalTensor<int32_t> jmz = jm.template ReinterpretCast<int32_t>();
                Duplicate(jmz, (int32_t)0, (uint32_t)((uint32_t)qchunk * (MST >> 2)));
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);
            }

            int32_t cntA[32];
            for (uint32_t z = 0; z < 32u; ++z) { cntA[z] = 0; }
            int64_t remain = cnq;

            for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
                const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
                const uint32_t nbi = (uint32_t)(nbase / NB);
                const uint32_t nvu = (uint32_t)valid;
                const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
                const bool pre = (nbase == preNb);
                if (pre) { preNb = -1; }

                if (FP16) {
                    uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
                    if (!pre) { DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh); }
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                    Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
                    PipeBarrier<PIPE_V>();
                } else {
                    uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
                    if (!pre) { DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8); }
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                }
                {
                    const uint32_t nacnt = (uint32_t)(nvu * (uint32_t)DD);
                    LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
                    uint64_t rsv = 0;
                    GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
                               true, nacnt, {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
                               true, nacnt, {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                }
                const uint32_t nvu8 = (uint32_t)((nvu + 7u) & ~7u);
                if (nvu < al) {
                    for (uint32_t e = nvu; e < nvu8; ++e) {
                        c0.SetValue(e, GRID_FAR);
                        c1.SetValue(e, GRID_FAR);
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (nvu8 < al) {
                        Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                        Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                    }
                    PipeBarrier<PIPE_V>();
                }

                if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
                    if (hfastRun) {
                        Cast(c0h, c0, RoundMode::CAST_NONE, (int32_t)al);
                        Cast(c1h, c1, RoundMode::CAST_NONE, (int32_t)al);
                        PipeBarrier<PIPE_V>();
                    }
                }

                const uint32_t tbc = (uint32_t)(4096u / al);
                const uint32_t tbMax = (tbc < 1u) ? 1u : ((tbc < 2u) ? tbc : 2u);
                for (int64_t q = 0; q < cnq; ) {
                    int32_t qi4[4];
                    float y0v[4];
                    float y1v[4];
                    uint32_t na = 0u;
                    while (q < cnq && na < tbMax) {
                        if (cntA[q] < (int32_t)kk) {
                            qi4[na] = (int32_t)q;
                            y0v[na] = qy0.GetValue((uint32_t)q);
                            y1v[na] = qy1.GetValue((uint32_t)q);
                            ++na;
                        }
                        ++q;
                    }
                    if (na == 0u) { break; }
                    const uint32_t mcnt = na * al;
                    const uint32_t mcntH = (uint32_t)((mcnt + 127u) & ~127u);
                    float ny0[4];
                    float ny1[4];
                    for (uint32_t t = 0; t < na; ++t) { ny0[t] = -y0v[t]; ny1[t] = -y1v[t]; }
                    if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
                        if (hfastRun) {
                            HT hn0[4];
                            HT hn1[4];
                            for (uint32_t t = 0; t < na; ++t) {
                                hn0[t] = RadiusHalfFromFloat<HT>(ny0[t]);
                                hn1[t] = RadiusHalfFromFloat<HT>(ny1[t]);
                            }
                            RadiusChainBatch<HT>(d2h, tth, c0h, c1h, hn0, hn1, na, al, mcntH, hR2Hi, mk4);
                        } else {
                            RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);
                        }
                    } else {
                        RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);
                    }
#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    uint64_t selv4[4];
                    for (uint32_t t0 = 0; t0 < 4u; ++t0) { selv4[t0] = 0ull; }
                    for (uint32_t t = 0; t < na; ++t) {
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        LocalTensor<int32_t> selt(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), NBu);
                        GatherMask(selt, ix.template ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv4[t]);
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        int64_t nh = (int64_t)selv4[t];
                        if (nh > NB) { nh = NB; }
                        const uint32_t pch = (uint32_t)((uint32_t)qq * PST + nbi * 32u);
                        LocalTensor<int32_t> poolc(TPosition::VECCALC, (uint32_t)(oPOOL + pch * 4u), 32u);
                        LocalTensor<int64_t> sel2(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), (uint32_t)(NBu >> 1));
                        const int64_t end = kk - (int64_t)cntA[qq];
                        int64_t r = 0;
                        int64_t pos = 0;
                        uint64_t curw = 0ull;
                        while (r < nh && pos < end) {
                            if (((uint32_t)r & 1u) == 0u) { curw = (uint64_t)sel2.GetValue((uint32_t)(r >> 1)); }
                            const uint32_t li = ((((uint32_t)r & 1u) == 0u)
                                                     ? (uint32_t)(curw & 0xFFFFFFFFULL)
                                                     : (uint32_t)((curw >> 32) & 0xFFFFFFFFULL));
                            bool okc = true;
                            if (hfastRun) {
                                okc = RadiusBandHit<DD>(d2i, c0, c1, (uint32_t)r2LoBits, li,
                                                        (uint32_t)(t * al + li),
                                                        a.r2, y0v[t], y1v[t]);
                            }
                            if (okc) {
                                poolc.SetValue((uint32_t)pos, (int32_t)(nbase + (int64_t)li));
                                ++pos;
                            }
                            ++r;
                        }
                        cntA[qq] += (int32_t)pos;
                        if (cntA[qq] >= (int32_t)kk) { --remain; }
                        jm.SetValue((uint32_t)((uint32_t)qq * (MST >> 2) + nbi),
                                    (pos >= 32) ? 0xFFFFFFFFu
                                                : (uint32_t)((1ULL << (uint32_t)pos) - 1ULL));
#ifdef V2047_C3_BAND_PROBE
                        g_c3dbg[44] += pos;
                        if (pos > g_c3dbg[46]) { g_c3dbg[46] = pos; }
                        if (a.bid == 0 && g_c3dbg[45] < 8) {
                            const long long k4 = g_c3dbg[45] * 4;
                            g_c3dbg[k4 + 0] = qq;
                            g_c3dbg[k4 + 1] = nh;
                            g_c3dbg[k4 + 2] = pos;
                            g_c3dbg[k4 + 3] = (long long)nbi;
                            ++g_c3dbg[45];
                        }
#endif
#ifdef V2007_C3AN_PROBE
                        g_v2007_hits += pos;
#endif
                    }
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);
                    if (remain <= 0) { break; }
                }
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_MTE2>(1);
                WaitFlag<HardEvent::V_MTE2>(1);
            }


            PipeBarrier<PIPE_ALL>();
            for (int64_t q = 0; q < cnq; ++q) {
                const int64_t qi = cqs0 + q;
                LocalTensor<int32_t> poolq(TPosition::VECCALC,
                    (uint32_t)(oPOOL + (uint32_t)q * PST * 4u), PST);
                LocalTensor<uint32_t> jmq(TPosition::VECCALC,
                    (uint32_t)(oJM + (uint32_t)q * MST), nblk);
                LocalTensor<int64_t> sjr(TPosition::VECCALC,
                    (uint32_t)(oW1 + (uint32_t)(q * kk) * 8u), (uint32_t)kk);
                LocalTensor<int64_t> sir(TPosition::VECCALC,
                    (uint32_t)(oW0 + (uint32_t)(q * kk) * 8u), (uint32_t)kk);
                uint64_t rsv = 0ull;
                Duplicate(jseq, (int32_t)-1, PST);
                PipeBarrier<PIPE_V>();
                GatherMask(jseq, poolq, jmq, true, PST, {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                Cast(sjr, jseq, RoundMode::CAST_NONE, (int32_t)kk);
                PipeBarrier<PIPE_V>();
                Duplicate(iseq, (int32_t)-1, PST);
                Duplicate(jseq, (int32_t)qi, PST);
                PipeBarrier<PIPE_V>();
                GatherMask(iseq, jseq, jmq, true, PST, {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                Cast(sir, iseq, RoundMode::CAST_NONE, (int32_t)kk);
                PipeBarrier<PIPE_V>();
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);

            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw0;
            GlobalTensor<int64_t> gw1;
            gw0.SetGlobalBuffer(a.o0);
            gw1.SetGlobalBuffer(a.o1);
            for (int64_t f = 0; f < cnslot; f += (int64_t)WSLOT4) {
                const int64_t rem = cnslot - f;
                const int64_t len = (rem < (int64_t)WSLOT4) ? rem : (int64_t)WSLOT4;
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen   = (uint32_t)(len * 8);
                cp.srcStride  = 0u;
                cp.dstStride  = 0u;
                cp.rsv        = 0u;
                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
                DataCopyPad(gw0[csbase + f], v0, cp);
                DataCopyPad(gw1[csbase + f], v1, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
            PipeBarrier<PIPE_ALL>();
        }

#ifdef V2007_C3AN_PROBE
        ++g_v2007_launch;
        g_v2007_queries += (long long)nq;
#endif
        return true;
    }
}

#endif

#ifdef RADIUS_HAVE_VEC









static constexpr int32_t RADIUS_CUB_W   = 4096;
static constexpr int32_t RADIUS_CUB_QW  = 2048;
static constexpr int32_t RADIUS_CUB_NB  = 2048;
static constexpr int32_t RADIUS_CUB_MWI = 128;
static constexpr float   RADIUS_CUB_BIG = 3.402823466e38f;

struct RadiusCubUB {
    LocalTensor<float>   xh0{TPosition::VECCALC,   0 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   xh1{TPosition::VECCALC,  16 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   xhj{TPosition::VECCALC,  32 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   t1 {TPosition::VECCALC,  48 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   t2 {TPosition::VECCALC,  64 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   gf {TPosition::VECCALC,  80 * 1024, RADIUS_CUB_W};
    LocalTensor<float>   raw{TPosition::VECCALC,  96 * 1024, 2 * RADIUS_CUB_NB};
    LocalTensor<float>   p0 {TPosition::VECCALC, 112 * 1024, RADIUS_CUB_NB};
    LocalTensor<float>   p1 {TPosition::VECCALC, 120 * 1024, RADIUS_CUB_NB};
    LocalTensor<float>   rmp{TPosition::VECCALC, 128 * 1024, RADIUS_CUB_NB};
    LocalTensor<float>   rmf{TPosition::VECCALC, 136 * 1024, RADIUS_CUB_NB};
    LocalTensor<float>   qc0{TPosition::VECCALC, 144 * 1024, RADIUS_CUB_QW};
    LocalTensor<float>   qc1{TPosition::VECCALC, 152 * 1024, RADIUS_CUB_QW};
    LocalTensor<float>   qcj{TPosition::VECCALC, 160 * 1024, RADIUS_CUB_QW};
    LocalTensor<int32_t> hi {TPosition::VECCALC, 168 * 1024, 512};
    LocalTensor<int32_t> r32{TPosition::VECCALC, 170 * 1024, 256};
    LocalTensor<int64_t> r64{TPosition::VECCALC, 171 * 1024, 256};
    LocalTensor<int64_t> r64b{TPosition::VECCALC, 173 * 1024, 256};
    LocalTensor<uint8_t> msk{TPosition::VECCALC, 175 * 1024, 512};
    LocalTensor<int32_t> dmk{TPosition::VECCALC, 176 * 1024, 256};
};

static_assert(177 * 1024 <= 184 * 1024, "v2599-c4cellub UB budget exceeded");


template <bool FP16>
__aicore__ inline void RadiusCubDeint(RadiusCubUB &u, __gm__ uint8_t *base, int64_t st,
                                      int32_t bulk) {
    const uint32_t nacnt = (uint32_t)bulk * 2u;
    LocalTensor<int32_t> rawI = u.raw.template ReinterpretCast<int32_t>();
    if constexpr (!FP16) {
        GlobalTensor<float> gm;
        gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
        DataCopy(u.raw, gm[st * 2], nacnt);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    } else {
        GlobalTensor<half> gmh;
        gmh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
        LocalTensor<half> rwh = u.raw.template ReinterpretCast<half>();
        DataCopy(rwh, gmh[st * 2], nacnt);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Cast(u.t1, rwh, RoundMode::CAST_NONE, (int32_t)nacnt);
        PipeBarrier<PIPE_V>();
        rawI = u.t1.template ReinterpretCast<int32_t>();
    }
    uint64_t rsv = 0;
    GatherMask(u.p0.template ReinterpretCast<int32_t>(), rawI,
               u.dmk[0].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
    PipeBarrier<PIPE_V>();
    GatherMask(u.p1.template ReinterpretCast<int32_t>(), rawI,
               u.dmk[RADIUS_CUB_MWI].template ReinterpretCast<uint32_t>(), true, nacnt,
               {1, 1, 0, 0}, rsv);
    PipeBarrier<PIPE_V>();
}



__aicore__ inline void RadiusCubRect(RadiusCubUB &u, int32_t al, float lo0, float hi0,
                                     float lo1, float hi1) {
    const uint32_t n = (uint32_t)al;
    Maxs(u.t1, u.p0, lo0, n);
    PipeBarrier<PIPE_V>();
    Mins(u.t1, u.t1, hi0, n);
    PipeBarrier<PIPE_V>();
    Sub (u.t1, u.t1, u.p0, n);
    PipeBarrier<PIPE_V>();
    Mul (u.t1, u.t1, u.t1, n);
    PipeBarrier<PIPE_V>();
    Maxs(u.t2, u.p1, lo1, n);
    PipeBarrier<PIPE_V>();
    Mins(u.t2, u.t2, hi1, n);
    PipeBarrier<PIPE_V>();
    Sub (u.t2, u.t2, u.p1, n);
    PipeBarrier<PIPE_V>();
    Mul (u.t2, u.t2, u.t2, n);
    PipeBarrier<PIPE_V>();
    Add (u.t1, u.t1, u.t2, n);
    PipeBarrier<PIPE_V>();
    CompareScalar(u.msk, u.t1, 0.0f, CMPMODE::LE, n);
    PipeBarrier<PIPE_V>();
}


__aicore__ inline int32_t RadiusCubQVec(RadiusCubUB &u, const RadiusCoreArgs &a, float q0,
                                        float q1, float qf, int32_t nx, int32_t al) {
    const int32_t kk = (int32_t)a.k;
    Duplicate(u.hi, (int32_t)-1, (uint32_t)kk);
    Duplicate(u.gf, -1.0f, (uint32_t)(((kk + 7) & ~7) + 8));
    PipeBarrier<PIPE_V>();
    if (nx <= 0) { return 0; }
    const uint32_t n = (uint32_t)al;
    Adds(u.t1, u.xh0, -q0, n);
    PipeBarrier<PIPE_V>();
    Mul (u.t1, u.t1, u.t1, n);
    PipeBarrier<PIPE_V>();
    Adds(u.t2, u.xh1, -q1, n);
    PipeBarrier<PIPE_V>();
    Mul (u.t2, u.t2, u.t2, n);
    PipeBarrier<PIPE_V>();
    Add (u.t1, u.t1, u.t2, n);
    PipeBarrier<PIPE_V>();
    if (a.ignSame) {

        Adds(u.t2, u.xhj, -qf, n);
        PipeBarrier<PIPE_V>();
        Mul (u.t2, u.t2, u.t2, n);
        PipeBarrier<PIPE_V>();
        Mins(u.t2, u.t2, 1.0f, n);
        PipeBarrier<PIPE_V>();
        Adds(u.t2, u.t2, -1.0f, n);
        PipeBarrier<PIPE_V>();
        Muls(u.t2, u.t2, -1.0e30f, n);
        PipeBarrier<PIPE_V>();
        Add (u.t1, u.t1, u.t2, n);
        PipeBarrier<PIPE_V>();
    }
    CompareScalar(u.msk, u.t1, a.r2, CMPMODE::LE, n);
    PipeBarrier<PIPE_V>();
    uint64_t rsv = 0;
    GatherMask(u.gf.template ReinterpretCast<int32_t>(),
               u.xhj.template ReinterpretCast<int32_t>(),
               u.msk.template ReinterpretCast<uint32_t>(), true, n, {1, 1, 0, 0}, rsv);
    PipeBarrier<PIPE_V>();
    int32_t got = (int32_t)rsv;
    if (got > kk) { got = kk; }
    if (got <= 0) { return 0; }
    const int32_t g8 = (got + 7) & ~7;
    Cast(u.hi, u.gf, RoundMode::CAST_ROUND, (int32_t)g8);
    PipeBarrier<PIPE_ALL>();

    for (int32_t t = got; t < g8; ++t) { u.hi.SetValue((uint32_t)t, (int32_t)-1); }
    if (g8 != got) { PipeBarrier<PIPE_ALL>(); }
    return got;
}


// [v2657q2x] two queries in flight: one PIPE_V interval serves both, so the
// dependency-chain drains (8 per query in RadiusCubQVec) are paid once per pair.
// Arithmetic per query is bit-identical to RadiusCubQVec (same operands/order per lane);
// only the barrier structure changes. Hit lists land compacted in u.gf (A) / u.raw (B).
// Preconditions (caller guarantees): al (table width) <= RADIUS_CUB_QW, so the four
// 2048-lane scratch planes (rmf/p0/p1/rmp) and the 512 B mask region suffice.
__aicore__ inline void RadiusCubQVec2(RadiusCubUB &u, const RadiusCoreArgs &a, float q0a,
                                      float q1a, float qfa, float q0b, float q1b, float qfb,
                                      int32_t nx, int32_t al, int32_t &gotA, int32_t &gotB) {
    const int32_t kk = (int32_t)a.k;
    const uint32_t pre = (uint32_t)(((kk + 7) & ~7) + 8);
    gotA = 0;
    gotB = 0;
    Duplicate(u.gf, -1.0f, pre);
    Duplicate(u.raw, -1.0f, pre);
    PipeBarrier<PIPE_V>();
    if (nx <= 0) { return; }
    const uint32_t n = (uint32_t)al;
    // A and B lanes are independent: four Adds back to back, one drain.
    Adds(u.t1,  u.xh0, -q0a, n);
    Adds(u.t2,  u.xh0, -q0b, n);
    Adds(u.rmf, u.xh1, -q1a, n);
    Adds(u.p0,  u.xh1, -q1b, n);
    PipeBarrier<PIPE_V>();
    Mul(u.t1,  u.t1,  u.t1,  n);
    Mul(u.t2,  u.t2,  u.t2,  n);
    Mul(u.rmf, u.rmf, u.rmf, n);
    Mul(u.p0,  u.p0,  u.p0,  n);
    PipeBarrier<PIPE_V>();
    Add(u.t1, u.t1, u.rmf, n);
    Add(u.t2, u.t2, u.p0,  n);
    PipeBarrier<PIPE_V>();
    if (a.ignSame) {
        Adds(u.p1,  u.xhj, -qfa, n);
        Adds(u.rmp, u.xhj, -qfb, n);
        PipeBarrier<PIPE_V>();
        Mul(u.p1,  u.p1,  u.p1,  n);
        Mul(u.rmp, u.rmp, u.rmp, n);
        PipeBarrier<PIPE_V>();
        Mins(u.p1,  u.p1,  1.0f, n);
        Mins(u.rmp, u.rmp, 1.0f, n);
        PipeBarrier<PIPE_V>();
        Adds(u.p1,  u.p1,  -1.0f, n);
        Adds(u.rmp, u.rmp, -1.0f, n);
        PipeBarrier<PIPE_V>();
        Muls(u.p1,  u.p1,  -1.0e30f, n);
        Muls(u.rmp, u.rmp, -1.0e30f, n);
        PipeBarrier<PIPE_V>();
        Add(u.t1, u.t1, u.p1,  n);
        Add(u.t2, u.t2, u.rmp, n);
        PipeBarrier<PIPE_V>();
    }
    // Both mask halves are 32 B aligned inside the 512 B mask plane: A at byte 0,
    // B at byte 256 (n <= 2048 => one half never exceeds 256 B).
    CompareScalar(u.msk,        u.t1, a.r2, CMPMODE::LE, n);
    CompareScalar(u.msk[256u],  u.t2, a.r2, CMPMODE::LE, n);
    PipeBarrier<PIPE_V>();
    uint64_t rsvA = 0;
    uint64_t rsvB = 0;
    GatherMask(u.gf.template ReinterpretCast<int32_t>(),
               u.xhj.template ReinterpretCast<int32_t>(),
               u.msk.template ReinterpretCast<uint32_t>(), true, n, {1, 1, 0, 0}, rsvA);
    GatherMask(u.raw.template ReinterpretCast<int32_t>(),
               u.xhj.template ReinterpretCast<int32_t>(),
               u.msk[256u].template ReinterpretCast<uint32_t>(), true, n, {1, 1, 0, 0}, rsvB);
    PipeBarrier<PIPE_V>();
    int32_t ga = (int32_t)rsvA;
    int32_t gb = (int32_t)rsvB;
    if (ga > kk) { ga = kk; }
    if (gb > kk) { gb = kk; }
    if (ga > 0) { gotA = ga; }
    if (gb > 0) { gotB = gb; }
}


template <bool FP16>
__aicore__ inline int32_t RadiusCubQEsc(const RadiusCoreArgs &a, RadiusCubUB &u, float q0,
                                        float q1, int32_t qj, float lo0, float hi0, float lo1,
                                        float hi1, int64_t jf, int32_t cnt) {
    const int32_t kk = (int32_t)a.k;
    for (int64_t j = jf; j < a.n && cnt < kk; ++j) {
        float px = 0.0f, py = 0.0f, pz = 0.0f;
        RadiusLoadPoint<2, FP16>(a.x, j, px, py, pz);
        if (!(px >= lo0 && px <= hi0 && py >= lo1 && py <= hi1)) { continue; }
        if (a.ignSame && (j == (int64_t)qj)) { continue; }
        const float dx = px - q0;
        const float dy = py - q1;
        const float qx = dx * dx;
        const float qy = dy * dy;
        const float d2 = qx + qy;
        if (!(d2 <= a.r2)) { continue; }
        u.hi.SetValue((uint32_t)cnt, (int32_t)j);
        ++cnt;
    }
    if (cnt > 0) { PipeBarrier<PIPE_ALL>(); }
    return cnt;
}


// [v2648wb] stage one query row into UB slot `slot`; no GM traffic, no MTE3 wait.
__aicore__ inline void RadiusCubRowStage(RadiusCubUB &u, const RadiusCoreArgs &a, int64_t qid,
                                         int32_t cnt, int32_t slot) {
    const int32_t kk = (int32_t)a.k;
    const uint32_t off = (uint32_t)(slot * kk);
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);
    PipeBarrier<PIPE_V>();
    if (cnt > 0) {
        Duplicate(u.r32, (int32_t)qid, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        const int32_t c8 = (cnt + 7) & ~7;
        if (c8 > cnt) {
            if (c8 < kk) { Duplicate(u.r32[(uint32_t)c8], (int32_t)-1, (uint32_t)(kk - c8)); }
            PipeBarrier<PIPE_V>();
            for (int32_t t = cnt; t < c8; ++t) { u.r32.SetValue((uint32_t)t, (int32_t)-1); }
        }
        PipeBarrier<PIPE_V>();
    }
    Cast(u.r64[off], u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    Cast(u.r64b[off], u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_V>();
}

// [v2648wb] flush a batch of staged rows: all DMAs issued back to back, one MTE3 wait.
__aicore__ inline void RadiusCubRowFlush(RadiusCubUB &u, const RadiusCoreArgs &a,
                                         const int64_t *qid, int32_t nq) {
    const int32_t kk = (int32_t)a.k;
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < nq; ++t) {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(a.o0 + qid[t] * a.k);
        g1.SetGlobalBuffer(a.o1 + qid[t] * a.k);
        DataCopyPad(g0, u.r64[(uint32_t)(t * kk)], {1, (uint32_t)(kk * 8), 0, 0, 0});
        DataCopyPad(g1, u.r64b[(uint32_t)(t * kk)], {1, (uint32_t)(kk * 8), 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    PipeBarrier<PIPE_ALL>();
}


// [v2657q2x] per-query tail of the paired path: compacted list -> u.hi -> QEsc -> staged row.
// Identical semantics to the tail of RadiusCubQVec + the caller's QEsc/RowStage sequence.
template <bool FP16>
__aicore__ inline void RadiusCubQFin(RadiusCubUB &u, const RadiusCoreArgs &a,
                                     const LocalTensor<float> &lst, int32_t got, float q0,
                                     float q1, int32_t qj, float lo0, float hi0, float lo1,
                                     float hi1, int64_t lastJ, int32_t kk, int64_t *bq,
                                     int32_t &bqn, int32_t bmax) {
    Duplicate(u.hi, (int32_t)-1, (uint32_t)kk);
    if (got > 0) {
        PipeBarrier<PIPE_V>();
        const int32_t g8 = (got + 7) & ~7;
        Cast(u.hi, lst, RoundMode::CAST_ROUND, (int32_t)g8);
        PipeBarrier<PIPE_ALL>();
        for (int32_t t = got; t < g8; ++t) { u.hi.SetValue((uint32_t)t, (int32_t)-1); }
        if (g8 != got) { PipeBarrier<PIPE_ALL>(); }
    } else {
        PipeBarrier<PIPE_ALL>();
    }
    int32_t cnt = got;
    if (cnt < kk) {
        cnt = RadiusCubQEsc<FP16>(a, u, q0, q1, qj, lo0, hi0, lo1, hi1, lastJ + 1, cnt);
    }
    bq[bqn] = (int64_t)qj;
    RadiusCubRowStage(u, a, (int64_t)qj, cnt, bqn);
    ++bqn;
    if (bqn >= bmax) { RadiusCubRowFlush(u, a, bq, bqn); bqn = 0; }
}


static constexpr bool RadiusCub2DOn = true;

template <int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusCellUB2D(const RadiusCoreArgs &a) {
    if constexpr (DD != 2) {
        return false;
    } else {

        if (a.seg) { return false; }
        if (a.bn < 1 || a.bn > 64) { return false; }
        if (a.m <= 0 || a.m > 32768) { return false; }



        if (a.m < a.bn) { return false; }
        if (a.k < 32 || a.k > 256 || (a.k & 7) != 0) { return false; }
        if (a.n < 256 || a.n > 262144) { return false; }
        if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= RADIUS_CUB_BIG)) { return false; }
        if (a.bid < 0 || a.bid >= a.bn) { return false; }
#ifndef FPGATE_LAND


        if ((((uint64_t)(a.o0)) & 31u) != 0u) { return false; }
        if ((((uint64_t)(a.o1)) & 31u) != 0u) { return false; }
        if ((((uint64_t)(a.x)) & 31u) != 0u) { return false; }
        if ((((uint64_t)(a.y)) & 31u) != 0u) { return false; }
#endif
        const int32_t kk = (int32_t)a.k;
        const int64_t mm = a.m;
        const int64_t nn = a.n;
        const float rr = a.r;
        RadiusCubUB u;

        RadiusBuildDeintMask<2>(u.dmk, (uint32_t)RADIUS_CUB_MWI);

        for (int32_t i = 0; i < 8; ++i) { u.rmp.SetValue((uint32_t)i, (float)i); }
        PipeBarrier<PIPE_ALL>();
        int32_t half = 8;
        while (half < RADIUS_CUB_NB) {
            Adds(u.rmp[(uint32_t)half], u.rmp, (float)half, (int32_t)half);
            PipeBarrier<PIPE_V>();
            half <<= 1;
        }
        PipeBarrier<PIPE_ALL>();


        float xmn = RADIUS_CUB_BIG, xmx = -RADIUS_CUB_BIG;
        float ymn = RADIUS_CUB_BIG, ymx = -RADIUS_CUB_BIG;
        for (int32_t i = 0; i < 32; ++i) {
            const int64_t j = (nn * (int64_t)i) / 32;
            float px = 0.0f, py = 0.0f, pz = 0.0f;
            RadiusLoadPoint<2, FP16>(a.x, j, px, py, pz);
            if (px < xmn) { xmn = px; }
            if (px > xmx) { xmx = px; }
            if (py < ymn) { ymn = py; }
            if (py > ymx) { ymx = py; }
        }
        const float s0 = (xmx > xmn) ? (xmx - xmn) : 0.0f;
        const float s1 = (ymx > ymn) ? (ymx - ymn) : 0.0f;
        // [v2641] density gate: the point-partitioned grid pays off only when a query sees few
        // candidates; with ~n*pi*r^2/area hits >= k/2 the vector scan arm is strictly cheaper
        // (measured on 910B2: dense D=2 fp32 c4 40.5us scan vs 47.5us grid).
        {
            const float area = (s0 > 0.0f ? s0 : 1.0f) * (s1 > 0.0f ? s1 : 1.0f);
            const float hits = 3.14159265f * rr * rr * (float)nn / area;
            if (hits > 0.5f * (float)kk) { return false; }
        }
        const int32_t nbg = (int32_t)a.bn;

        int32_t gx = 1;
        int32_t gy = nbg;
        if (s0 > 0.0f && s1 > 0.0f) {
            float best = RADIUS_CUB_BIG;
            for (int32_t gg = 1; gg <= nbg; ++gg) {
                if ((nbg % gg) != 0) { continue; }
                const int32_t hh = nbg / gg;
                const float w0 = s0 / (float)gg + 2.0f * rr;
                const float w1 = s1 / (float)hh + 2.0f * rr;
                const float w = w0 * w1;
                if (w < best) { best = w; gx = gg; gy = hh; }
            }
        } else if (s0 > 0.0f) {
            gx = nbg;
            gy = 1;
        }
        const int32_t mx = (int32_t)(a.bid % (int64_t)gx);
        const int32_t my = (int32_t)(a.bid / (int64_t)gx);
        if (mx >= gx || my >= gy) { return true; }
        const float st0 = (gx > 1) ? (s0 / (float)gx) : 0.0f;
        const float st1 = (gy > 1) ? (s1 / (float)gy) : 0.0f;
        float lo0 = -RADIUS_CUB_BIG, hi0 = RADIUS_CUB_BIG;
        float lo1 = -RADIUS_CUB_BIG, hi1 = RADIUS_CUB_BIG;
        if (gx > 1) {
            lo0 = xmn + (float)mx * st0 - rr;
            hi0 = xmn + (float)(mx + 1) * st0 + rr;
            if (mx == 0) { lo0 = -RADIUS_CUB_BIG; }
            if (mx == gx - 1) { hi0 = RADIUS_CUB_BIG; }
        }
        if (gy > 1) {
            lo1 = ymn + (float)my * st1 - rr;
            hi1 = ymn + (float)(my + 1) * st1 + rr;
            if (my == 0) { lo1 = -RADIUS_CUB_BIG; }
            if (my == gy - 1) { hi1 = RADIUS_CUB_BIG; }
        }



        const float ql0 = (mx == 0) ? -RADIUS_CUB_BIG : (xmn + (float)mx * st0);
        const float qh0 = (mx == gx - 1) ? RADIUS_CUB_BIG : (xmn + (float)(mx + 1) * st0);
        const float ql1 = (my == 0) ? -RADIUS_CUB_BIG : (ymn + (float)my * st1);
        const float qh1 = (my == gy - 1) ? RADIUS_CUB_BIG : (ymn + (float)(my + 1) * st1);


        Duplicate(u.xh0, RADIUS_CUB_BIG, (uint32_t)RADIUS_CUB_W);
        Duplicate(u.xh1, RADIUS_CUB_BIG, (uint32_t)RADIUS_CUB_W);
        Duplicate(u.xhj, -1.0f, (uint32_t)RADIUS_CUB_W);
        PipeBarrier<PIPE_V>();
        int32_t nx = 0;
        int64_t lastJ = -1;
        for (int64_t st = 0; st < nn; st += RADIUS_CUB_NB) {
            const int32_t len = (int32_t)(((nn - st) < RADIUS_CUB_NB) ? (nn - st) : RADIUS_CUB_NB);
            const int32_t bulk = len & ~63;
            if (nx + bulk + 8 > RADIUS_CUB_W) { break; }
            if (bulk > 0) {
                RadiusCubDeint<FP16>(u, a.x, st, bulk);
                Adds(u.rmf, u.rmp, (float)(int32_t)st, (uint32_t)bulk);
                PipeBarrier<PIPE_V>();
                RadiusCubRect(u, bulk, lo0, hi0, lo1, hi1);
                uint64_t rsv = 0;
                GatherMask(u.gf.template ReinterpretCast<int32_t>(),
                           u.p0.template ReinterpretCast<int32_t>(),
                           u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                           {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                const int32_t c = (int32_t)rsv;
                if (c > 0) {
                    const int32_t c8 = (c + 7) & ~7;
                    GatherMask(u.t1.template ReinterpretCast<int32_t>(),
                               u.p1.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    GatherMask(u.t2.template ReinterpretCast<int32_t>(),
                               u.rmf.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xh0[(uint32_t)nx], u.gf, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xh1[(uint32_t)nx], u.t1, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xhj[(uint32_t)nx], u.t2, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    for (int32_t e = c; e < c8; ++e) {
                        u.xh1.SetValue((uint32_t)(nx + e), RADIUS_CUB_BIG);
                    }
                    if (c8 != c) { PipeBarrier<PIPE_ALL>(); }
                    nx += c8;
                }
                lastJ = st + bulk - 1;
            }
        }
        const int32_t alx = (nx + 63) & ~63;
        int32_t bmax = (int32_t)(256 / ((kk < 1) ? 1 : kk));
        if (bmax > 8) { bmax = 8; }
        if (bmax < 1) { bmax = 1; }


        const int32_t nblk = (int32_t)((mm + RADIUS_CUB_NB - 1) / RADIUS_CUB_NB);
        for (int32_t ci = 0; ci < nblk; ++ci) {
            const int64_t st = (int64_t)ci * RADIUS_CUB_NB;
            const int32_t len = (int32_t)(((mm - st) < RADIUS_CUB_NB) ? (mm - st) : RADIUS_CUB_NB);
            const int32_t bulk = len & ~63;
            const int32_t al = (len + 63) & ~63;
            int32_t qn = 0;
            Duplicate(u.qc0, RADIUS_CUB_BIG, (uint32_t)RADIUS_CUB_QW);
            Duplicate(u.qc1, RADIUS_CUB_BIG, (uint32_t)RADIUS_CUB_QW);
            Duplicate(u.qcj, -1.0f, (uint32_t)RADIUS_CUB_QW);
            PipeBarrier<PIPE_V>();
            int32_t c = 0;
            if (bulk > 0) {
                RadiusCubDeint<FP16>(u, a.y, st, bulk);
                Adds(u.rmf, u.rmp, (float)(int32_t)st, (uint32_t)bulk);
                PipeBarrier<PIPE_V>();
                RadiusCubRect(u, bulk, lo0, hi0, lo1, hi1);
                uint64_t rsv = 0;
                GatherMask(u.qc0.template ReinterpretCast<int32_t>(),
                           u.p0.template ReinterpretCast<int32_t>(),
                           u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                           {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                c = (int32_t)rsv;
                if (c > 0) {
                    GatherMask(u.qc1.template ReinterpretCast<int32_t>(),
                               u.p1.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    GatherMask(u.qcj.template ReinterpretCast<int32_t>(),
                               u.rmf.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                }
            }
            qn = c;
            for (int32_t t = bulk; t < len; ++t) {
                float px = 0.0f, py = 0.0f, pz = 0.0f;
                RadiusLoadPoint<2, FP16>(a.y, st + t, px, py, pz);
                if (px >= ql0 && px < qh0 && py >= ql1 && py < qh1) {
                    u.qc0.SetValue((uint32_t)qn, px);
                    u.qc1.SetValue((uint32_t)qn, py);
                    u.qcj.SetValue((uint32_t)qn, (float)(int32_t)(st + t));
                    ++qn;
                }
            }
            if (qn <= 0) { continue; }
            PipeBarrier<PIPE_ALL>();
            int64_t bq[8];
            int32_t bqn = 0;
            // [v2657q2x] pair consecutive accepted queries; odd tail (and tables wider than
            // the 2048-lane scratch planes) fall back to the untouched single-query path.
            // [v2658] + density gate: the paired path shares one PIPE_V drain chain between two
            // queries, which only pays off when a core owns enough queries to keep the pipe busy
            // (>= 32 per core). Below that the extra tail handling dominates and c3 regressed
            // (+0.74%). c4 (2048/40=51) and c6 (4096/40=102) stay paired; c3 (346/40=8.7) does not.
            const bool pairOK = (alx <= RADIUS_CUB_QW) && (a.m >= 32 * a.bn);
            int32_t pend = -1;
            float pa0 = 0.0f, pa1 = 0.0f;
            int32_t paj = 0;
            for (int32_t t = 0; t < qn; ++t) {
                const int32_t qj = (int32_t)u.qcj.GetValue((uint32_t)t);
                if (qj < 0) { continue; }
                const float q0 = u.qc0.GetValue((uint32_t)t);
                const float q1 = u.qc1.GetValue((uint32_t)t);
                if (!(q0 >= ql0 && q0 < qh0 && q1 >= ql1 && q1 < qh1)) { continue; }
                if (pairOK && pend < 0) {
                    pend = t;
                    pa0 = q0;
                    pa1 = q1;
                    paj = qj;
                    continue;
                }
                if (pairOK) {
                    int32_t cA = 0, cB = 0;
                    RadiusCubQVec2(u, a, pa0, pa1, (float)paj, q0, q1, (float)qj, nx, alx, cA, cB);
                    RadiusCubQFin<FP16>(u, a, u.gf, cA, pa0, pa1, paj, lo0, hi0, lo1, hi1, lastJ,
                                        kk, bq, bqn, bmax);
                    RadiusCubQFin<FP16>(u, a, u.raw, cB, q0, q1, qj, lo0, hi0, lo1, hi1, lastJ,
                                        kk, bq, bqn, bmax);
                    pend = -1;
                    continue;
                }
                int32_t cnt = RadiusCubQVec(u, a, q0, q1, (float)qj, nx, alx);
                if (cnt < kk) {
                    cnt = RadiusCubQEsc<FP16>(a, u, q0, q1, qj, lo0, hi0, lo1, hi1, lastJ + 1, cnt);
                }
                bq[bqn] = (int64_t)qj;
                RadiusCubRowStage(u, a, (int64_t)qj, cnt, bqn);
                ++bqn;
                if (bqn >= bmax) { RadiusCubRowFlush(u, a, bq, bqn); bqn = 0; }
            }
            if (pairOK && pend >= 0) {
                int32_t cnt = RadiusCubQVec(u, a, pa0, pa1, (float)paj, nx, alx);
                if (cnt < kk) {
                    cnt = RadiusCubQEsc<FP16>(a, u, pa0, pa1, paj, lo0, hi0, lo1, hi1, lastJ + 1, cnt);
                }
                bq[bqn] = (int64_t)paj;
                RadiusCubRowStage(u, a, (int64_t)paj, cnt, bqn);
                ++bqn;
                if (bqn >= bmax) { RadiusCubRowFlush(u, a, bq, bqn); bqn = 0; }
            }
            if (bqn > 0) { RadiusCubRowFlush(u, a, bq, bqn); }
        }
        return true;
    }
}

struct RadiusCellUB {
    __aicore__ inline RadiusCellUB() {}
    static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;
    LocalTensor<uint32_t> stride{TPosition::VECCALC, 0, slab};
    LocalTensor<float> serial{TPosition::VECCALC, 8*1024, slab};
    __aicore__ inline LocalTensor<float> plane(int d) {
        return LocalTensor<float>(TPosition::VECCALC, (16+8*d)*1024, slab);
    }
    __aicore__ inline LocalTensor<float> packed(int d) {
        return LocalTensor<float>(TPosition::VECCALC, (40+16*d)*1024, capacity);
    }
    LocalTensor<float> raw{TPosition::VECCALC, 104*1024, 3*slab};
    LocalTensor<half> halves{TPosition::VECCALC, 128*1024, 3*slab};
    LocalTensor<float> dist{TPosition::VECCALC, 104*1024, capacity};
    LocalTensor<float> term{TPosition::VECCALC, 120*1024, capacity};
    LocalTensor<float> work{TPosition::VECCALC, 136*1024, capacity};
    LocalTensor<int32_t> hits{TPosition::VECCALC, 136*1024, capacity};
    LocalTensor<uint8_t> mask{TPosition::VECCALC, 152*1024, capacity/8};
    __aicore__ inline LocalTensor<uint8_t> cut(int t) {
        return LocalTensor<uint8_t>(TPosition::VECCALC, 152*1024+512+256*t, 256);
    }
    LocalTensor<uint16_t> rows{TPosition::VECCALC, 154*1024, 8192};
    LocalTensor<float> ys{TPosition::VECCALC, 170*1024, 3*512};
    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
    LocalTensor<int32_t> i32{TPosition::VECCALC, 16*1024, 256};
    LocalTensor<int64_t> o0row{TPosition::VECCALC, 16*1024+1024, 256};
    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};
    LocalTensor<int64_t> o0tie{TPosition::VECCALC, 24*1024, 512};
    LocalTensor<int64_t> o1tie{TPosition::VECCALC, 28*1024, 512};
    LocalTensor<float>   idtie{TPosition::VECCALC, 178*1024, 512};
    LocalTensor<int32_t> i32tie{TPosition::VECCALC, 180*1024, 512};
    LocalTensor<int32_t> cvtie{TPosition::VECCALC, 182*1024, 512};
    LocalTensor<int32_t> dmsk{TPosition::VECCALC, 184*1024, 1024};
};
static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");
static_assert(16*1024+1024+2048+2048 <= 24*1024, "v809 row buffers inside the dead plane(0) slab");
static_assert(24*1024+4096+4096 <= 32*1024, "v1720 qtile tiles inside the dead plane(1) slab");
static_assert(182*1024+2048 <= 192512, "v1720 qtile tail buffers");
static_assert(184*1024+1024*4 <= 192512, "v1996 de-interleave mask in the free UB tail");
static_assert(3 * (2048 / 32 * 3) <= 1024, "v2015 DD=3 de-interleave masks (3 x 192 words) must fit dmsk");

template<int DD, bool FP16>
__aicore__ inline void RadiusCellLoad(RadiusCellUB &u, __gm__ uint8_t *base, int64_t start, int len) {
    int bulk = len & ~(FP16 ? 15 : 7);
    if (bulk) {
        if (FP16) {
            GlobalTensor<half> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
            DataCopy(u.halves, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
            Cast(u.raw, u.halves, RoundMode::CAST_NONE, bulk*DD);
            PipeBarrier<PIPE_V>();
        } else {
            GlobalTensor<float> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
            DataCopy(u.raw, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        }

        if constexpr (DD == 2) {
            const uint32_t nacnt = (uint32_t)bulk * (uint32_t)DD;
            const uint32_t mstep = (uint32_t)(u.slab * DD / 32);
            LocalTensor<int32_t> rawI = u.raw.template ReinterpretCast<int32_t>();
            uint64_t rsv = 0;
            GatherMask(u.plane(0).template ReinterpretCast<int32_t>(), rawI,
                       u.dmsk[0u].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(u.plane(1).template ReinterpretCast<int32_t>(), rawI,
                       u.dmsk[mstep].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
        } else if constexpr (DD == 3) {

            const uint32_t nacnt = (uint32_t)bulk * 3u;
            const uint32_t mstep = (uint32_t)(u.slab * 3 / 32);
            LocalTensor<int32_t> rawI = u.raw.template ReinterpretCast<int32_t>();
            uint64_t rsv = 0;
            GatherMask(u.plane(0).template ReinterpretCast<int32_t>(), rawI,
                       u.dmsk[0u].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(u.plane(1).template ReinterpretCast<int32_t>(), rawI,
                       u.dmsk[mstep].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(u.plane(2).template ReinterpretCast<int32_t>(), rawI,
                       u.dmsk[2u * mstep].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);
        } else {
            for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        }
        PipeBarrier<PIPE_ALL>();
    }
    for (int j=bulk; j<len; ++j) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(base, start+j, p[0], p[1], p[2]);
        for (int d=0; d<DD; ++d) { u.plane(d).SetValue(j, p[d]); }
    }
    if (bulk != len) { PipeBarrier<PIPE_ALL>(); }
}

template<int DD, bool FP16>
__aicore__ inline int RadiusCellRows(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                     int length, const int *bin, const int *width,
                                     const float cuts[3][16]) {
    int found = 0;
    for (int st=0; st<length; st+=u.slab) {
        int len = length-st < u.slab ? length-st : u.slab;
        int al = (len+63)&~63;
        RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);
        for (int d=0; d<DD; ++d) {
            if (bin[d]) { CompareScalar(u.cut(2*d), u.plane(d), cuts[d][bin[d]], CMPMODE::LT, al); }
            if (bin[d]+1<width[d]) { CompareScalar(u.cut(2*d+1), u.plane(d), cuts[d][bin[d]+1], CMPMODE::LT, al); }
        }
        PipeBarrier<PIPE_ALL>();
        auto words = u.mask.template ReinterpretCast<uint32_t>();
        auto words64 = u.mask.template ReinterpretCast<int64_t>();
        for (int w=0; w<(len+63)/64; ++w) {
            uint64_t bits = ~0ull;
            for (int d=0; d<DD; ++d) {
                if (bin[d]) { bits &= ~(uint64_t)u.cut(2*d).template ReinterpretCast<int64_t>().GetValue(w); }
                if (bin[d]+1<width[d]) { bits &= (uint64_t)u.cut(2*d+1).template ReinterpretCast<int64_t>().GetValue(w); }
            }
            words64.SetValue(w,(int64_t)bits);
        }
        PipeBarrier<PIPE_ALL>();
        uint64_t count = 0;
        GatherMask(u.hits, u.stride.template ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);
        PipeBarrier<PIPE_ALL>();
        for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }
    }
    return found;
}

template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used, bool isLast) {
    const int al = (used+63)&~63;
    int pending = 0;

    const int kk = (int)a.k;
    const bool canTile = (kk > 0 && kk <= 64 && (kk & 7) == 0);
    for (int q0 = 0; q0 < nq; q0 += 8) {
        const int rem = (nq - q0 < 8) ? (nq - q0) : 8;
        if (canTile) {
            Duplicate(u.i32tie, (int32_t)(-1), rem * kk);
            Duplicate(u.idtie, -1.0f, rem * kk);
            PipeBarrier<PIPE_V>();
        }
        int hitCnt = 0;
        int hitQq[8];
        int64_t hitI[8];
        for (int qq = 0; qq < rem; ++qq) {
            const int q = q0 + qq;
            int count = u.counts.GetValue(q);
            if (count == a.k) { continue; }
            int64_t i = epoch + u.rows.GetValue(first+q);
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            uint64_t nh = 0;
            GatherMask(u.hits, u.packed(3).template ReinterpretCast<int32_t>(), u.mask.template ReinterpretCast<uint32_t>(),
                       true,(uint32_t)used,{1,1,0,0},nh);
            PipeBarrier<PIPE_ALL>();
            PipeBarrier<PIPE_ALL>();
            auto ids = u.hits.template ReinterpretCast<float>();
            if (canTile && count == 0 && ((int)nh >= kk || isLast)) {
                const int wr = ((int)nh < kk) ? (int)nh : kk;
                __gm__ int64_t *p0 = &a.o0[i*a.k];
                __gm__ int64_t *p1 = &a.o1[i*a.k];
                int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;
                if (ok && wr > 0) {
                    float last = ids.GetValue((uint32_t)(wr-1));
                    if (!(last >= 0.0f)) { ok = 0; }
                    if (ok && a.ignSame) {
                        int lo = 0, hi = wr-1, hit = 0;
                        while (lo <= hi) {
                            int mid = (lo+hi) >> 1;
                            int v = (int)ids.GetValue((uint32_t)mid);
                            if (v == (int)i) { hit = 1; break; }
                            if (v < (int)i) { lo = mid+1; } else { hi = mid-1; }
                        }
                        if (hit) { ok = 0; }
                    }
                }
                if (ok) {
                    if (wr > 0) {
                        const int wr8 = (wr + 7) & ~7;
                        Duplicate(u.i32tie[qq * kk], (int32_t)i, wr8);
                        Adds(u.idtie[qq * kk], ids, 0.0f, wr8);
                        PipeBarrier<PIPE_ALL>();
                        for (int j = wr; j < wr8; ++j) {
                            u.i32tie.SetValue((uint32_t)(qq * kk + j), (int32_t)(-1));
                            u.idtie.SetValue((uint32_t)(qq * kk + j), -1.0f);
                        }
                    }
                    hitQq[hitCnt] = qq;
                    hitI[hitCnt] = i;
                    ++hitCnt;
                    u.counts.SetValue(q, kk);
                    continue;
                }
            }
            for (int j=0; j<(int)nh && count<a.k; ++j) {
                int id = (int)ids.GetValue(j);
                if (id<0 || (a.ignSame && id==i)) { continue; }
                a.o0[i*a.k+count] = i;
                a.o1[i*a.k+count] = id;
                ++count;
            }
            u.counts.SetValue(q,count);
            pending += count < a.k;
            PipeBarrier<PIPE_ALL>();
        }
        if (hitCnt > 0) {
            const int tot = rem * kk;
            PipeBarrier<PIPE_ALL>();
            Cast(u.o0tie, u.i32tie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_V>();
            Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);
            PipeBarrier<PIPE_V>();
            Cast(u.o1tie, u.cvtie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_ALL>();
            for (int h = 0; h < hitCnt; ++h) {
                const int hqq = hitQq[h];
                const int64_t hi = hitI[h];
                GlobalTensor<int64_t> g0;
                GlobalTensor<int64_t> g1;
                g0.SetGlobalBuffer(&a.o0[hi * a.k]);
                g1.SetGlobalBuffer(&a.o1[hi * a.k]);
                DataCopyPad(g0, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
                DataCopyPad(g1, u.o1tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
    }
    return pending;
}


template<int DD>
__aicore__ inline void RadiusCellExactFast(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                           int first, int nq, int used) {
    const int al = (used+63)&~63;
    const int kk = (int)a.k;
    int qb = (kk > 0 && kk <= 32) ? (512 / kk) : 8;
    if (qb > 32) { qb = 32; }
    if (qb < 1) { qb = 1; }

    const int as = (al > 0) ? ((al + 255) & ~255) : 256;
    int Tb = 4096 / (al > 0 ? al : 1);
    if (Tb > 4) { Tb = 4; }
    if (Tb < 1) { Tb = 1; }
    int TbS = 4096 / (as > 0 ? as : 256);
    if (TbS > 4) { TbS = 4; }
    if (TbS < 1) { TbS = 1; }
    const bool cmpB = (TbS >= Tb);
    const int stride = cmpB ? as : al;
    const bool canB = (DD == 2 || DD == 3) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);
    const int tt = Tb * stride;
    LocalTensor<float> dB = u.dist;
    LocalTensor<float> tB = u.term;
    LocalTensor<float> iT1B = u.plane(2);
    for (int q0 = 0; q0 < nq; q0 += qb) {
        const int rem = (nq - q0 < qb) ? (nq - q0) : qb;
        int64_t rowI[32];
        for (int qq = 0; qq < rem; ++qq) {
            rowI[qq] = epoch + u.rows.GetValue(first + q0 + qq);
        }

        for (int qq = 0; qq < rem; ++qq) {
            Duplicate(iT1B[qq * kk], (float)(int32_t)(rowI[qq] + 1), (uint32_t)kk);
        }
        PipeBarrier<PIPE_V>();
        int cov = 0;
        {
            int qq = 0;
            while (canB && (qq + Tb) <= rem) {
                const int qa = q0 + qq;
                for (int d = 0; d < DD; ++d) {
                    auto tgt = d ? tB : dB;
                    for (int t = 0; t < Tb; ++t) {
                        Adds(tgt[t * stride], u.packed(d), -u.ys.GetValue(d * 512 + qa + t), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Mul(tgt, tgt, tgt, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(dB, dB, tgt, (uint32_t)tt); PipeBarrier<PIPE_V>(); }
                }
                if (a.ignSame) {
                    for (int t = 0; t < Tb; ++t) {
                        Adds(tB[t * stride], u.packed(3), -(float)(int32_t)(rowI[qq + t]), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Mul(tB, tB, tB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mins(tB, tB, 1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Adds(tB, tB, -1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Muls(tB, tB, -1.0e30f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Add(dB, dB, tB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }
                if (cmpB) {
                    PipeBarrier<PIPE_V>();
                    CompareScalar(u.mask, dB, a.r2, CMPMODE::LE, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }
                LocalTensor<uint32_t> maskU = u.mask.template ReinterpretCast<uint32_t>();
                for (int t = 0; t < Tb; ++t) {
                    Duplicate(u.work[(qq + t) * kk], -1.0f, (uint32_t)kk);
                    PipeBarrier<PIPE_V>();
                    if (!cmpB) {
                        CompareScalar(u.mask, dB[t * stride], a.r2, CMPMODE::LE, (uint32_t)al);
                        PipeBarrier<PIPE_V>();
                    }
                    const uint32_t mOff = cmpB ? ((uint32_t)(t * stride) >> 5u) : 0u;
                    uint64_t selv = 0;
                    GatherMask(u.work[(qq + t) * kk].template ReinterpretCast<int32_t>(),
                               u.packed(3).template ReinterpretCast<int32_t>(),
                               maskU[mOff], true, (uint32_t)used,
                               {1,1,0,0}, selv);
                    PipeBarrier<PIPE_V>();
                }
                qq += Tb;
            }
            cov = qq;
        }
        for (int qq = cov; qq < rem; ++qq) {
            const int64_t i = rowI[qq];
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q0+qq), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
            if (a.ignSame) {
                Adds(u.term, u.packed(3), -(float)(int32_t)i, al);
                PipeBarrier<PIPE_V>();
                Mul(u.term, u.term, u.term, al);
                PipeBarrier<PIPE_V>();
                Mins(u.term, u.term, 1.0f, al);
                PipeBarrier<PIPE_V>();
                Adds(u.term, u.term, -1.0f, al);
                PipeBarrier<PIPE_V>();
                Muls(u.term, u.term, -1.0e30f, al);
                PipeBarrier<PIPE_V>();
                Add(u.dist, u.dist, u.term, al);
                PipeBarrier<PIPE_V>();
            }
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            Duplicate(u.work[qq*kk], -1.0f, (uint32_t)kk);
            PipeBarrier<PIPE_V>();
            uint64_t selv = 0;
            GatherMask(u.work[qq*kk].template ReinterpretCast<int32_t>(), u.packed(3).template ReinterpretCast<int32_t>(),
                       u.mask.template ReinterpretCast<uint32_t>(), true, (uint32_t)used, {1,1,0,0}, selv);
            PipeBarrier<PIPE_V>();
        }
        const int tot = rem * kk;
        PipeBarrier<PIPE_ALL>();
        Cast(u.i32tie, u.work, RoundMode::CAST_ROUND, tot);
        PipeBarrier<PIPE_V>();
        Mins(u.idtie, u.work, 0.0f, tot);
        PipeBarrier<PIPE_V>();
        Adds(u.idtie, u.idtie, 1.0f, tot);
        PipeBarrier<PIPE_V>();
        Mul(u.idtie, u.idtie, iT1B, tot);
        PipeBarrier<PIPE_V>();
        Adds(u.idtie, u.idtie, -1.0f, tot);
        PipeBarrier<PIPE_V>();
        Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);
        PipeBarrier<PIPE_V>();
        Cast(u.o0tie, u.cvtie, RoundMode::CAST_NONE, tot);
        PipeBarrier<PIPE_V>();
        Cast(u.o1tie, u.i32tie, RoundMode::CAST_NONE, tot);
        SetFlag<HardEvent::V_MTE3>(0);
        WaitFlag<HardEvent::V_MTE3>(0);
        for (int qq = 0; qq < rem; ++qq) {
            const int64_t hi = rowI[qq];
            GlobalTensor<int64_t> g0;
            GlobalTensor<int64_t> g1;
            g0.SetGlobalBuffer(&a.o0[hi * a.k]);
            g1.SetGlobalBuffer(&a.o1[hi * a.k]);
            DataCopyPad(g0, u.o0tie[qq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
            DataCopyPad(g1, u.o1tie[qq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
}

template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                       int first, int nq) {
    float lo[3]={}, hi[3]={};
    for (int q=0; q<nq; ++q) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
        for (int d=0; d<DD; ++d) {
            u.ys.SetValue(d*512+q,p[d]);
            float v = (p[d]>=-3.402823466e38f && p[d]<=3.402823466e38f) ? p[d] : 0.0f;
            if (!q || v<lo[d]) { lo[d]=v; }
            if (!q || v>hi[d]) { hi[d]=v; }
        }
        u.counts.SetValue(q,0);
    }
    const int  kkG = (int)a.k;
    const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0
                        && (!a.ignSame || a.r2 < 1.0e28f)
                        && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)
                        && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);
    bool cleanSinglePass = true;
    bool writtenAll = false;
    int used=0;
    for (int st=0; st<a.n; st+=u.slab) {
        int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;
        int al = (len+63)&~63;
        RadiusCellLoad<DD,FP16>(u,a.x,st,len);

        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            PipeBarrier<PIPE_V>();
            Mins(v,v,hi[d],al);
            PipeBarrier<PIPE_V>();
            Sub(u.work,u.plane(d),v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
        }
        Adds(u.work,u.serial,(float)st,al);
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();
        auto mask = u.mask.template ReinterpretCast<uint32_t>();

        uint64_t count = 1;
        if (used > u.packet) {
            count = 0;
            GatherMask(u.dist.template ReinterpretCast<int32_t>(),u.work.template ReinterpretCast<int32_t>(),
                       mask,true,(uint32_t)len,{1,1,0,0},count);
            PipeBarrier<PIPE_ALL>();
            int need = ((int)count+7)&~7;
            if (count>0 && used+need>u.capacity) {
                cleanSinglePass = false;
                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,false)) { used=0; break; }
                used=0;
                RadiusCellLoad<DD,FP16>(u,a.x,st,len);
                for (int d=0; d<DD; ++d) {
                    auto v = d ? u.term : u.dist;
                    Maxs(v,u.plane(d),lo[d],al); PipeBarrier<PIPE_V>();
                    Mins(v,v,hi[d],al); PipeBarrier<PIPE_V>();
                    Sub(u.work,u.plane(d),v,al); PipeBarrier<PIPE_V>();
                    if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
                    else   { Mul(u.dist,u.work,u.work,al); }
                    PipeBarrier<PIPE_V>();
                }
                Adds(u.work,u.serial,(float)st,al);
                CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
                PipeBarrier<PIPE_V>();
            }
        }
        if (count>0) {
            count = 0;
            for (int d=0; d<DD; ++d) {
                auto dest = u.packed(d)[used].template ReinterpretCast<int32_t>();
                GatherMask(dest,u.plane(d).template ReinterpretCast<int32_t>(),mask,true,(uint32_t)len,{1,1,0,0},count);
            }
            GatherMask(u.packed(3)[used].template ReinterpretCast<int32_t>(),u.work.template ReinterpretCast<int32_t>(),
                       mask,true,(uint32_t)len,{1,1,0,0},count);
            PipeBarrier<PIPE_ALL>();
            int end = used+(int)count;
            used = (end+7)&~7;
            for (int j=end; j<used; ++j) {
                for (int d=0; d<DD; ++d) { u.packed(d).SetValue(j, 1.0e30f); }
                u.packed(3).SetValue(j,-1.0f);
            }
            PipeBarrier<PIPE_ALL>();
        }
        if (used && st+len==a.n) {
            if (fastOk && cleanSinglePass) {
                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);
                writtenAll = true;
                used=0;
            } else {
                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }
                used=0;
            }
        }
    }
    if (!writtenAll) {
        for (int q=0; q<nq; ++q) {
            int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
            for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
        }
    }
}

template<int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusQueryCells(const RadiusCoreArgs &a,int64_t qs0,int64_t qs1,
                                        int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    const int64_t slots=a.m*a.k;
    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||
        !(a.r>0.0f) || !(a.r2<=3.402823466e38f) || (reinterpret_cast<uint64_t>(a.o0)&63u) ||
        a0!=0 || a1!=0 || b0<slots || b1<slots) { return false; }
    const int nc = (a.n > 32768) ? 40 : 80;
    int width[3];
    if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }
    else if (nc == 80) { width[0]=10; width[1]=8; width[2]=1; }
    else         { width[0]=8; width[1]=5; width[2]=1; }
    float lo[3]={}, hi[3]={}, sample[3][32], cuts[3][16];
    for (int s=0; s<32; ++s) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(a.y, s*(a.m-1)/31, p[0],p[1],p[2]);
        for (int d=0; d<DD; ++d) {
            if (!(p[d]>=-1.0e30f && p[d]<=1.0e30f)) { return false; }
            sample[d][s]=p[d];
            if (!s || p[d]<lo[d]) { lo[d]=p[d]; }
            if (!s || p[d]>hi[d]) { hi[d]=p[d]; }
        }
    }
    bool spread=false;
    for (int d=0; d<DD; ++d) {
        float step=(hi[d]-lo[d])/width[d];
        spread |= step>0;
        for (int b=1; b<width[d]; ++b) { cuts[d][b]=lo[d]+step*b; }
        if (!(step>0)) { continue; }
        int freq[16]={}, peak=0;
        for (int j=0; j<32; ++j) {
            float pos=(sample[d][j]-lo[d])/step;
            int b=pos>=width[d] ? width[d]-1 : (int)pos;
            int f=++freq[b];
            if (f>peak) { peak=f; }
        }
        if (peak<=16) { continue; }
        for (int j=1; j<32; ++j) {
            float v=sample[d][j];
            int pos=j;
            while (pos && sample[d][pos-1]>v) { sample[d][pos]=sample[d][pos-1]; --pos; }
            sample[d][pos]=v;
        }
        for (int b=1; b<width[d]; ++b) { cuts[d][b]=sample[d][32*b/width[d]]; }
    }
    if (!spread) { return false; }
    RadiusCellUB u;
    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.slab/2);
    for (int j=0; j<u.slab; j+=2) {
        uint64_t lo=(uint64_t)(j*DD*4), hi=(uint64_t)((j+1)*DD*4);
        stridePairs.SetValue(j/2,(int64_t)((hi<<32)|lo));
    }
    for (int j=0; j<8; ++j) { u.serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int span=8; span<u.slab; span*=2) {
        Adds(u.serial[span],u.serial,(float)span,span);
        PipeBarrier<PIPE_V>();
    }
    if constexpr (DD == 2 || DD == 3) {
        RadiusBuildDeintMask<DD>(u.dmsk, (uint32_t)((uint32_t)u.slab / 32u * (uint32_t)DD));
    }
    for (int cell=0; cell<nc; ++cell) {
        int64_t ticket=(int64_t)cell*a.m/nc;
        if (ticket<qs0 || ticket>=qs1) { continue; }
        int bin[3]={cell%width[0], (cell/width[0])%width[1],cell/(width[0]*width[1])};
        for (int64_t epoch=0; epoch<a.m; epoch+=65536) {
            int length=a.m-epoch<65536 ? (int)(a.m-epoch) : 65536;
            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);
            for (int first=0; first<size; first+=512) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}

#endif

#ifdef RADIUS_HAVE_VEC
template <int DD>
__aicore__ inline bool RadiusRunSegVecF32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                          int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t msk = (DD == 3) ? 7 : 3;
    int64_t lo = 0, hi = a.by - 1;
    while (lo < hi) {
        const int64_t mid = (lo + hi + 1) >> 1;
        if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
    }
    for (int64_t b = lo; b < a.by && a.py[b] < qs1; ++b) {
        int64_t qlo = (a.py[b] > qs0) ? a.py[b] : qs0;
        int64_t qhi = (b + 1 < a.by) ? a.py[b + 1] : qs1;
        if (qhi > qs1) { qhi = qs1; }
        if (qlo >= qhi) { continue; }
        const int64_t xb = (b < a.bx) ? b : (a.bx - 1);
        const int64_t rb = a.px[xb];
        RadiusCoreArgs ax = a;
        ax.n0   = rb & ~msk;
        ax.head = rb - ax.n0;
        if (!RadiusGridScan<DD, false>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }
    }
    return true;
}
#endif

#ifdef V2111_PROBE
static long long g_v2111_mb_enter = 0;
static long long g_v2111_mb_seg   = 0;
static long long g_v2111_mb_rot   = 0;
static long long g_v2111_mb_q     = 0;
#endif

#ifdef V2093_QVPROBE

static long long g_v2093_qv_batch = 0;
static long long g_v2093_qv_multi = 0;
static long long g_v2093_qv_query = 0;
static long long g_v2093_qv_save  = 0;
#endif

#ifdef RADIUS_HAVE_VEC
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                         bool entryFull = false) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;












    const bool gate322 = ((a.bx > 1) || (a.by > 1)) && (FP16 || kk >= 64 || DD >= 3) && (n < 131072);





    const bool segA = false;
    (void)gate322;

    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64 || n > 2048 || kk <= 0 || kk > 64 ||
        nq <= 0 || ((!entryFull) && ((kk & 7) != 0)) || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||
        a.m >= 16777215) {
        return false;
    }
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    const uint32_t kk8u = (uint32_t)((kk + 7) & ~(int64_t)7);
    const int64_t  kk8  = (int64_t)kk8u;
    const int64_t  tot8 = nq * kk8;
    if (kk8 == kk) {
        if (nq > 16) { return false; }
    } else {
        if (tot8 > 1024) { return false; }
    }
    const bool fastW = ((kk & 7) == 0) && sLo >= a0 && sHi <= b0 && sLo >= a1 && sHi <= b1;
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if (((kk & 7) == 0) && !fastW) {
        return false;
    }
    if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||
                  ((((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {
        return false;
    }











    if ((kk8 != kk) &&
        ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||
         ((((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {
        return false;
    }


    constexpr uint32_t NB = 2048u;
    constexpr uint32_t NBB = 4096u;
    constexpr uint32_t oMK   = 0u;
    constexpr uint32_t oC0   = 512u;
    constexpr uint32_t oC1   = oC0 + 8192u;
    constexpr uint32_t oC2   = oC1 + 8192u;
    constexpr uint32_t oD2   = oC2 + 8192u;
    constexpr uint32_t oTT   = oD2 + 16384u;
    constexpr uint32_t oIX   = oTT + 16384u;
    constexpr uint32_t oIXI  = oIX + 8192u;
    constexpr uint32_t oRAW  = oIXI + 8192u;
    constexpr uint32_t oRAWH = oRAW + 24576u;
    constexpr uint32_t oO0I  = oRAWH + 12288u;
    constexpr uint32_t oO1I  = oO0I + 4096u;
    constexpr uint32_t oO0   = oO1I + 12288u;
    constexpr uint32_t oO1   = oO0 + 8192u;
    constexpr uint32_t oMKP  = oO1 + 8192u;
    constexpr uint32_t oPK32 = oMKP + 128u;
    constexpr uint32_t oIXF  = oPK32 + 4096u;
    constexpr uint32_t oIXB  = oIXF + 8192u;

    constexpr uint32_t oYDC  = oIXB + 8192u;
    constexpr uint32_t uEnd  = oYDC + 1536u;






    constexpr uint32_t NBM   = 6144u;
    constexpr uint32_t oMKB  = uEnd;
    constexpr uint32_t uEnd2 = oMKB + NBM / 8u;
    static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");
    static_assert(uEnd2 <= 188u * 1024u, "v2548: 加宽批缓冲越 188 KB");
    static_assert((oMKB & 31u) == 0u, "v2548: 加宽掩码区必须 32 B 对齐");
    static_assert(NBB * 4u == 16384u, "v1998: oD2/oTT 各 16 KB = 4096 float");
    static_assert((NBB >> 5u) * 4u == 512u, "v1998: oMK 512 B = 4096 bit 掩码");
    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");

    constexpr uint32_t YN = 384u;
    static_assert(YN * 4u <= 24576u, "v2006: rawY 越过 oRAW 的 24 KB");
    static_assert(YN * 2u <= 12288u, "v2006: rawYu 越过 oRAWH 的 12 KB");
    static_assert(YN * 4u <= 1536u, "v2025: oYDC 装不下 YN 个 fp32");
    static_assert(YN * 2u <= 1536u, "v2025: oYDC 装不下 YN 个 fp16");

    LocalTensor<float>    c0   (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1   (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    c2   (TPosition::VECCALC, oC2,   NB);


    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<float>    ixf  (TPosition::VECCALC, oIXI,  NB);
    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);
    LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH, NB * 3u);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  1024u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  3072u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   1024u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   1024u);
    LocalTensor<uint8_t>  mkp  (TPosition::VECCALC, oMKP,  128u);
    LocalTensor<int32_t>  mkpi (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<uint32_t> mkpu (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<int32_t>  pk32 (TPosition::VECCALC, oPK32, 1024u);
    LocalTensor<float>    rawY (TPosition::VECCALC, oYDC,  YN);
    LocalTensor<uint16_t> rawYu(TPosition::VECCALC, oYDC,  YN);
    LocalTensor<half>     rawYh(TPosition::VECCALC, oYDC,  YN);
    LocalTensor<float>    rawYf(TPosition::VECCALC, oRAWH, YN);
    LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oIX,   256u);

    const uint32_t nvu = (uint32_t)n;
    const uint32_t al  = (nvu + 63u) & ~63u;

    const uint32_t as  = (al + 255u) & ~255u;
    const int32_t  tot8i = (int32_t)tot8;

    if (FP16) {
        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        const uint32_t nfh = (uint32_t)(((n * DD) + 15) & ~((int64_t)15));
        DataCopy(rawH, gxh, nfh);
    } else {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        const uint32_t nf8 = (uint32_t)(((n * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx, nf8);
    }


    const uint32_t ynd = (uint32_t)(nq * (int64_t)DD);
    const uint32_t yby = ynd * (uint32_t)(FP16 ? 2 : 4);
    const int64_t  ySrc = qs0 * (int64_t)DD;
    const bool yUb = (yby > 0u) && (ynd <= YN);
    if (yUb) {
        DataCopyExtParams ycp;
        ycp.blockCount = (uint16_t)1u;
        ycp.blockLen   = yby;
        ycp.srcStride  = 0u;
        ycp.dstStride  = 0u;
        ycp.rsv        = 0u;
        if (FP16) {
            GlobalTensor<uint16_t> gyu;
            gyu.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y) + ySrc);
            DataCopyPadExtParams<uint16_t> padY;
            padY.isPad = false; padY.leftPadding = 0u; padY.rightPadding = 0u; padY.paddingValue = 0u;
            DataCopyPad(rawYu, gyu, ycp, padY);
        } else {
            GlobalTensor<float> gyf;
            gyf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + ySrc);
            DataCopyPadExtParams<float> padY;
            padY.isPad = false; padY.leftPadding = 0u; padY.rightPadding = 0u; padY.paddingValue = 0.0f;
            DataCopyPad(rawY, gyf, ycp, padY);
        }
    }

    const int32_t st = (int32_t)(DD * 4);








    constexpr float invTab = 1.0f / (float)(DD * 4);
    constexpr float negSt  = -(float)(DD * 4);
    for (int32_t j = 0; j < 8; ++j) {
        if constexpr (DD != 2) { ixf.SetValue((uint32_t)j, (float)(int32_t)(j * st)); }
        else                   { ixf.SetValue((uint32_t)j, (float)j); }
    }
    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;
        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);
        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);
    }
    SetFlag<HardEvent::S_V>(0);
    WaitFlag<HardEvent::S_V>(0);
    for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
        const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);


        if constexpr (DD != 2) { Adds(ixf[sp], ixf, (float)(int32_t)((int32_t)sp * st), c8); }
        else                   { Adds(ixf[sp], ixf, (float)(int32_t)sp,                c8); }
        PipeBarrier<PIPE_V>();
    }


    if constexpr (DD != 2) {
        Cast(ixs, ixf, RoundMode::CAST_ROUND, (int32_t)((nvu + 7u) & ~7u));
        PipeBarrier<PIPE_V>();
    }

    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * (uint32_t)DD));
        PipeBarrier<PIPE_V>();
    }

    if (FP16 && yUb) {
        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);
        PipeBarrier<PIPE_V>();
    }

    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;

        const uint32_t nacnt = nvu * (uint32_t)DD;
        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
        uint64_t rsv = 0;
        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        const uint32_t nvu8 = (uint32_t)((nvu + 7u) & ~7u);
        if (nvu < al) {
            for (uint32_t e = nvu; e < nvu8; ++e) {
                c0.SetValue(e, GRID_FAR);
                c1.SetValue(e, GRID_FAR);
            }








            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            if (nvu8 < al) {
                Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
            }
            PipeBarrier<PIPE_V>();
        }
    } else {
        const uint32_t pf  = (nvu / 64u) * 64u;
        const uint32_t pfl = al - pf;
        if (pfl > 0u) {
            Duplicate(c0[pf], GRID_FAR, pfl);
            Duplicate(c1[pf], GRID_FAR, pfl);
            if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
            PipeBarrier<PIPE_V>();
        }
        Gather(c0, raw, ix, 0u, nvu);
        Gather(c1, raw, ix, 4u, nvu);
        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
        PipeBarrier<PIPE_V>();
    }

    if (yUb) {
        if (FP16) {
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
        } else {
            SetFlag<HardEvent::MTE2_S>(0);
            WaitFlag<HardEvent::MTE2_S>(0);
        }
    }

    const int32_t kk8i = (int32_t)kk8;
    LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NBB);
    LocalTensor<float> ft  (TPosition::VECCALC, oD2, NBB);
    LocalTensor<float> cS  (TPosition::VECCALC, oIX,         1024u);
    LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);

    const int32_t Tb0 = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);




    int32_t Tb = Tb0;
    if constexpr ((DD == 2) && FP16) {
        int32_t T3 = (int32_t)(NBM / as);
        if (T3 > 4) { T3 = 4; }
        if ((T3 > Tb0) &&
            ((nq + (int64_t)T3 - 1) / (int64_t)T3 < (nq + (int64_t)Tb0 - 1) / (int64_t)Tb0)) {
            Tb = T3;
        }
    }

    const bool bigB = (Tb > Tb0);
    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, bigB ? oMKB : oMK, bigB ? (NBM / 8u) : 512u);
    LocalTensor<float>    d2   (TPosition::VECCALC, bigB ? oC2  : oD2, bigB ? NBM : NBB);
    LocalTensor<float>    tt   (TPosition::VECCALC, bigB ? oRAW : oTT, bigB ? NBM : NBB);
    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();




    int64_t scB = 0;
    if (segA) {
        int64_t lo2 = 0;
        int64_t hi2 = a.by - 1;
        while (lo2 < hi2) {
            const int64_t mid = (lo2 + hi2 + 1) >> 1;
            if (a.py[mid] <= qs0) { lo2 = mid; } else { hi2 = mid - 1; }
        }
        scB = lo2;
    }
    int64_t qseg = nq;
    for (int64_t qcur = 0; qcur < nq; qcur = qseg) {
        qseg = nq;
    for (int64_t q0 = qcur; q0 < qseg; q0 += (int64_t)Tb) {
        const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);
        const int32_t tl  = rem * (int32_t)as;
        const int32_t asw = (int32_t)as;
        float yy0[4], yy1[4], yy2[4];
        if (yUb) {
            for (int32_t t = 0; t < rem; ++t) {
                const uint32_t yb = (uint32_t)((q0 + (int64_t)t) * (int64_t)DD);
                if constexpr (FP16) {
                    yy0[t] = rawYf.GetValue(yb);
                    yy1[t] = rawYf.GetValue(yb + 1u);
                    yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f;
                } else {
                    yy0[t] = rawY.GetValue(yb);
                    yy1[t] = rawY.GetValue(yb + 1u);
                    yy2[t] = (DD == 3) ? rawY.GetValue(yb + 2u) : 0.0f;
                }
            }
        } else {
            for (int32_t t = 0; t < rem; ++t) {
                RadiusLoadPoint<DD, FP16>(a.y, qs0 + q0 + (int64_t)t, yy0[t], yy1[t], yy2[t]);
            }
        }







        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }

        if (a.ignSame) {
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (int32_t t = 0; t < rem; ++t) {
                const int64_t qi = qs0 + q0 + (int64_t)t;
                if (qi >= 0 && qi < n) {
                    const int64_t pp = qi;
                    d2.SetValue((uint32_t)(t * asw + (int32_t)pp), GRID_FAR);
                }
            }
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
        }
        const bool batchMask = (rem >= 2);








        const bool q2c = bigB;
        if (batchMask) {
            PipeBarrier<PIPE_V>();





            for (int32_t moff = 0; moff < tl; moff += 4096) {
                const uint32_t mcnt = (uint32_t)(((tl - moff) < 4096) ? (tl - moff) : 4096);
                CompareScalar(mk8[(uint32_t)(moff >> 3)], d2[moff], a.r2, CMPMODE::LE, mcnt);
            }
            PipeBarrier<PIPE_V>();
        }
























        if (!batchMask) {
            for (int32_t t = 0; t < rem; ++t) {
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
        }



        if (!segA && !q2c) {


            if constexpr (DD != 2) { Duplicate(tmpf, negSt, (int32_t)(rem * asw)); }
            else                   { Duplicate(tmpf, -1.0f, (int32_t)(rem * asw)); }
        } else {
            for (int32_t t = 0; t < rem; ++t) {

                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;
            if (q2c) {
                GatherMask(cS[(uint32_t)((q0 + (int64_t)t) * kk8)].template ReinterpretCast<int32_t>(),
                           ixf.template ReinterpretCast<int32_t>(),
                           mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            } else {
                GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                           ixf.template ReinterpretCast<int32_t>(),
                           mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            }
        }
        PipeBarrier<PIPE_V>();
        if (!q2c) {
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);


            if constexpr (DD != 2) { Muls(cS[rowOff], tmpf[t * asw], invTab, kk8i); }
            else                   { Adds(cS[rowOff], tmpf[t * asw], 0.0f,   kk8i); }
        }
        PipeBarrier<PIPE_V>();
        }
        } else {

















        int64_t selCnt[4] = {0, 0, 0, 0};
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;
            GatherMask(d2[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            selCnt[t] = (int64_t)selv;
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        for (int32_t t = 0; t < rem; ++t) {
            const int64_t qi = qs0 + q0 + (int64_t)t;
            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            } else {
                scB = a.bx - 1;
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }
            const uint32_t base = (uint32_t)(t * asw);
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            const int64_t H = selCnt[t];
            int64_t nA = 0;
            int64_t nAC = H;
            if (xb > 0) {
                int64_t lo2 = 0;
                int64_t hi2 = H;
                while (lo2 < hi2) {
                    const int64_t mid = (lo2 + hi2) >> 1;
                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } else { hi2 = mid; }
                }
                nA = lo2;
            }
            if (xbe < n) {
                int64_t lo2 = nA;
                int64_t hi2 = H;
                while (lo2 < hi2) {
                    const int64_t mid = (lo2 + hi2) >> 1;
                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } else { hi2 = mid; }
                }
                nAC = lo2;
            }
            int64_t nSl = 0;
            if (xbe > xb) {
                const int64_t cW = nAC - nA;
                const int64_t ch = (cW < kk) ? cW : kk;
                for (int64_t s = 0; s < ch; ++s) {
                    cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                    ++nSl;
                }
            }
            int64_t s = (xbe > xb) ? nAC : nA;
            while (s < H && nSl < kk) {
                cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
            s = 0;
            while (s < nA && nSl < kk) {
                cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
        }
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);
        }
#ifdef V2093_QVPROBE
        ++g_v2093_qv_batch;
        g_v2093_qv_query += (long long)rem;
        if (rem >= 2) { ++g_v2093_qv_multi; g_v2093_qv_save += 3 * (rem - 1); }
#endif
    }
    }














    Duplicate(qv, (float)(int32_t)(qs0 + 1), (uint32_t)kk8i);
    for (int64_t sp = 1; sp < nq; sp <<= 1) {
        const int64_t cnt = ((nq - sp) < sp) ? (nq - sp) : sp;
        PipeBarrier<PIPE_V>();
        Adds(qv[(uint32_t)(sp * kk8)], qv, (float)(int32_t)sp, (int32_t)(cnt * kk8));
    }
    PipeBarrier<PIPE_V>();
    Cast(o1i, cS, RoundMode::CAST_ROUND, tot8i);
    Mins(ft, cS, 0.0f, tot8i);
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, 1.0f, tot8i);
    PipeBarrier<PIPE_V>();
    Mul(ft, ft, qv, (uint32_t)tot8i);
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, -1.0f, tot8i);
    PipeBarrier<PIPE_V>();
    Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);
    PipeBarrier<PIPE_V>();

    if (kk8 == kk) {
    Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);
    Cast(o1l, o1i, RoundMode::CAST_NONE, tot8i);
    SetFlag<HardEvent::V_MTE3>(0);
    WaitFlag<HardEvent::V_MTE3>(0);
    if (fastW)
    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        const uint32_t nbytes = (uint32_t)(tot8 * 8);
        DataCopyPad(g0, o0l, {1, nbytes, 0, 0, 0});
        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    return true;
    }
    const uint32_t gtot  = (uint32_t)(nq * kk);
    const uint32_t gdma  = (gtot >> 2) << 2;
    const uint32_t gdma8 = (gdma + 7u) & ~7u;
    const uint32_t prow  = (uint32_t)(kk8 >> 3);
    const uint8_t  lastb = (uint8_t)((1u << ((uint32_t)kk & 7u)) - 1u);
    Duplicate(mkpi, (int32_t)-1, 32u);
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
        mkp.SetValue(r * prow + prow - 1u, lastb);
    }
    SetFlag<HardEvent::S_V>(0);
    WaitFlag<HardEvent::S_V>(0);




















    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        if (gdma > 0u) {
            LocalTensor<int32_t> pk32b(TPosition::VECCALC, oO1I + 8192u, 1024u);
            uint64_t sv0 = 0;
            uint64_t sv1 = 0;
            GatherMask(pk32,  o0i, mkpu, true, (uint32_t)tot8, {1, 1, 0, 0}, sv0);
            GatherMask(pk32b, o1i, mkpu, true, (uint32_t)tot8, {1, 1, 0, 0}, sv1);
            PipeBarrier<PIPE_V>();
            Cast(o0l, pk32,  RoundMode::CAST_NONE, (int32_t)gdma8);
            Cast(o1l, pk32b, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(g0, o0l, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            DataCopyPad(g1, o1l, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        if (gdma < gtot) {
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (uint32_t s = gdma; s < gtot; ++s) {
                const uint32_t rr = s / (uint32_t)kk;
                const uint32_t tt2 = s % (uint32_t)kk;
                p0[(int64_t)s] = (int64_t)o0i.GetValue(rr * (uint32_t)kk8 + tt2);
                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}
#endif

#ifdef RADIUS_HAVE_VEC
template <int DD, bool FP16>
__aicore__ inline bool RadiusRunSegVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);
    int64_t lo = 0, hi = a.by - 1;
    while (lo < hi) {
        const int64_t mid = (lo + hi + 1) >> 1;
        if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
    }
    for (int64_t b = lo; b < a.by && a.py[b] < qs1; ++b) {
        int64_t qlo = (a.py[b] > qs0) ? a.py[b] : qs0;
        int64_t qhi = (b + 1 < a.by) ? a.py[b + 1] : qs1;
        if (qhi > qs1) { qhi = qs1; }
        if (qlo >= qhi) { continue; }
        const int64_t xb = (b < a.bx) ? b : (a.bx - 1);
        const int64_t rb = a.px[xb];
        RadiusCoreArgs ax = a;
        ax.n0   = rb & ~msk;
        ax.head = rb - ax.n0;
        if (!RadiusGridScan<DD, FP16>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }
    }
    return true;
}
#endif

#ifdef RADIUS_HAVE_VEC

template <int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusUbDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (DD != 2 || FP16) { return false; } else {
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.ignSame) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 512 || n > 8192) { return false; }
    if (kk <= 0 || kk > 32) { return false; }
    if (mm <= 0) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;

    if (a0 == 0 && b0 == 0) { return true; }
    if ((kk & 7) == 0) { return false; }

    const int32_t kk32 = (int32_t)kk;
    const int32_t kpad = ((kk32 + 7) >> 3) << 3;
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));

    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    if (q1 <= q0) { return true; }
    const int64_t nq = q1 - q0;

    const uint32_t alN = (uint32_t)(((n + 511) / 512) * 512);
    const int32_t  nu  = (int32_t)(alN >> 9);

    if (alN < 512u) { return false; }

    const int32_t uMK   = 0;
    const int32_t uIXI  = 1024;
    const int32_t uC0   = 33920;
    const int32_t uC1   = 66688;
    const int32_t uRAW  = 99456;
    const int32_t uIXC  = 132224;
    const int32_t uT0   = 148608;
    const int32_t uT1   = 156800;
    const int32_t uD2   = 164992;
    const int32_t uTT   = 167040;
    const int32_t uROWA = 169088;
    const int32_t uROWB = 171136;
    const int32_t uROWJ = 179712;
    const int32_t uMKB  = 173184;
    const int32_t uPK32 = 173312;
    const int32_t uPK64 = 175360;
    const int32_t uYI   = 179456;
    const int32_t uEnd  = 183808;
    static_assert(uEnd <= 188 * 1024, "v1970 UB budget violated");

    constexpr int32_t CH  = 4096;
    constexpr int32_t GRP = 16;


    const int32_t uTMPL = uEnd;
    const int32_t uEndT = uTMPL + GRP * 32 * 4;
    static_assert(uEndT <= 188 * 1024, "v2052 tmpl UB budget violated");

    LocalTensor<uint8_t> mk  (TPosition::VECCALC, uMK,  (uint32_t)(alN >> 3));
    LocalTensor<int32_t> ixi (TPosition::VECCALC, uIXI, (uint32_t)alN);
    LocalTensor<float>   c0  (TPosition::VECCALC, uC0,  (uint32_t)alN);
    LocalTensor<float>   c1  (TPosition::VECCALC, uC1,  (uint32_t)alN);
    LocalTensor<float>   raw (TPosition::VECCALC, uRAW, (uint32_t)(CH * DD));
    LocalTensor<int32_t> ixc (TPosition::VECCALC, uIXC, (uint32_t)CH);
    LocalTensor<uint32_t> ixcU = ixc.template ReinterpretCast<uint32_t>();
    LocalTensor<int32_t> cqi (TPosition::VECCALC, uRAW, (uint32_t)alN);
    LocalTensor<uint32_t> mkw = mk.template ReinterpretCast<uint32_t>();

    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < (uint32_t)alN; sp <<= 1) {
        const uint32_t cnt = (((uint32_t)alN - sp) < sp) ? ((uint32_t)alN - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixi[sp], ixi, (int32_t)sp, c8);
        PipeBarrier<PIPE_V>();
    }

    {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        for (int32_t j = 0; j < 8; ++j) { ixc.SetValue((uint32_t)j, j * (int32_t)(DD * 4)); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < (uint32_t)CH; sp <<= 1) {
            const uint32_t cnt = (((uint32_t)CH - sp) < sp) ? ((uint32_t)CH - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixc[sp], ixc, (int32_t)sp * (int32_t)(DD * 4), c8);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();
        for (int64_t base = 0; base < n; base += CH) {
            const int64_t left = n - base;
            const int64_t cnt  = (left < CH) ? left : CH;
            const uint32_t nf  = (uint32_t)(((cnt * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            if (base + cnt >= n) {
                const uint32_t pf  = (uint32_t)((n >> 6) << 6);
                const uint32_t pfl = (uint32_t)(alN - pf);
                if (pfl > 0u) {
                    Duplicate(c0[pf], GRID_FAR, pfl);
                    Duplicate(c1[pf], GRID_FAR, pfl);
                    PipeBarrier<PIPE_V>();
                }
            }
            Gather(c0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(c1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
    }


    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, 128u);
    if (kpad != kk32) {
        Duplicate(mkp.template ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
        PipeBarrier<PIPE_ALL>();
        for (int32_t r = 0; r < GRP; ++r) {
            for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
                const uint32_t b = (uint32_t)(t >> 3);
                uint8_t v = mkp.GetValue(b);
                v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
                mkp.SetValue(b, v);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }

    LocalTensor<int32_t> rowI(TPosition::VECCALC, uROWA, (uint32_t)(GRP * kpad));
    LocalTensor<int32_t> rowJ(TPosition::VECCALC, uROWJ, (uint32_t)(GRP * kpad + 512));
    LocalTensor<int32_t> pk32(TPosition::VECCALC, uPK32, (uint32_t)(GRP * kpad));
    LocalTensor<int64_t> pk64(TPosition::VECCALC, uPK64, (uint32_t)(GRP * kpad));
    LocalTensor<float>   d2  (TPosition::VECCALC, uD2, 512);
    LocalTensor<float>   tt  (TPosition::VECCALC, uTT, 512);
    LocalTensor<int32_t> tmp0(TPosition::VECCALC, uT0, 2048);
    LocalTensor<int32_t> tmp1(TPosition::VECCALC, uT1, 2048);
    LocalTensor<float>   yi  (TPosition::VECCALC, uYI, (uint32_t)(GRP * DD));

    LocalTensor<int32_t> tmpl(TPosition::VECCALC, uTMPL, (uint32_t)(GRP * kpad));

    LocalTensor<float>   d2b (TPosition::VECCALC, uRAW,         4096);
    LocalTensor<float>   ttb (TPosition::VECCALC, uRAW + 16384, 4096);
    LocalTensor<int32_t> tmp8(TPosition::VECCALC, uT0,          4096);
    LocalTensor<uint8_t>  mkb8(TPosition::VECCALC, uMK, 512u);
    LocalTensor<uint32_t> mkbu = mkb8.template ReinterpretCast<uint32_t>();


    for (int32_t r = 0; r < GRP; ++r) {
        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);
    }
    PipeBarrier<PIPE_V>();

    for (int64_t gb = 0; gb < nq; gb += GRP) {
        const int64_t qg = q0 + gb;
        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;
        {
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            if (((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && (((qg * DD) & 7) == 0)) {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_ALL>();
            } else {
                for (int64_t t = 0; t < gn; ++t) {
                    float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0, y1, y2);
                    yi.SetValue((uint32_t)(t * DD), y0);
                    yi.SetValue((uint32_t)(t * DD + 1), y1);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }

        Adds(rowI, tmpl, (int32_t)qg, (uint32_t)(gn * kpad));
        PipeBarrier<PIPE_V>();

        uint32_t fastMask = 0u;
        int64_t qb = 0;
        for (; qb + 8 <= gn; qb += 8) {
            float y0v[8], y1v[8];
            for (int32_t t = 0; t < 8; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 4096u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();

            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 8; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 8; ++t) {
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask << (uint32_t)qb);
        }
        for (; qb + 4 <= gn; qb += 4) {
            float y0v[4], y1v[4];
            for (int32_t t = 0; t < 4; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 2048u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);
            PipeBarrier<PIPE_V>();
            uint64_t selv4[4];
            for (int32_t t = 0; t < 4; ++t) { selv4[t] = 0; }
            for (int32_t t = 0; t < 4; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask4 = 0u;
            for (int32_t t = 0; t < 4; ++t) {
                if (selv4[t] >= (uint64_t)kk32) { bmask4 |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask4 << (uint32_t)qb);
        }










        int32_t bad[GRP];
        int32_t nbad = 0;
        for (int32_t t = 0; t < (int32_t)gn; ++t) {
            if (((fastMask >> (uint32_t)t) & 1u) == 0u) { bad[nbad] = t; ++nbad; }
        }
        int32_t still[GRP];
        int32_t stillh[GRP];
        int32_t nstill = 0;
        if (alN >= 1024u) {
            for (int32_t b0 = 0; b0 < nbad; b0 += 4) {
                const int32_t  mm = (((nbad - b0) < 4) ? (nbad - b0) : 4);
                const uint32_t tl = (uint32_t)(mm * 1024);
                float yA[4], yB[4];
                for (int32_t t = 0; t < mm; ++t) {
                    yA[t] = yi.GetValue((uint32_t)(bad[b0 + t] * DD));
                    yB[t] = yi.GetValue((uint32_t)(bad[b0 + t] * DD + 1));
                }
                for (int32_t t = 0; t < mm; ++t) { Adds(d2b[t * 1024u], c0, -yA[t], 1024u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, tl);
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < mm; ++t) { Adds(ttb[t * 1024u], c1, -yB[t], 1024u); }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, tl);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, tl);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, tl);
                PipeBarrier<PIPE_V>();
                uint64_t sv[4];
                for (int32_t t = 0; t < mm; ++t) { sv[t] = 0; }
                for (int32_t t = 0; t < mm; ++t) {
                    GatherMask(tmp8[t * 1024u], ixi, mkbu[(uint32_t)(t * 32)], true, 1024u,
                               {1, 1, 0, 0}, sv[t]);
                }
                PipeBarrier<PIPE_ALL>();
                for (int32_t t = 0; t < mm; ++t) {
                    if (sv[t] >= (uint64_t)kk32) {
                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], tmp8[t * 1024u], (int32_t)0,
                             (uint32_t)kpad);
                    } else {


                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], tmp8[t * 1024u], (int32_t)0,
                             (uint32_t)kpad);
                        still[nstill] = bad[b0 + t];
                        stillh[nstill] = (int32_t)sv[t];
                        ++nstill;
                    }
                }
                PipeBarrier<PIPE_V>();
            }
        } else {
            for (int32_t t = 0; t < nbad; ++t) { still[nstill] = bad[t]; stillh[nstill] = 0; ++nstill; }
        }
        int32_t low[GRP];
        int32_t lowh[GRP];
        int32_t nlow = 0;
        if (alN >= 2048u) {
            for (int32_t b0 = 0; b0 < nstill; b0 += 2) {
                const int32_t  mm = (((nstill - b0) < 2) ? (nstill - b0) : 2);
                const uint32_t tl = (uint32_t)(mm * 2048);
                float yA[2], yB[2];
                for (int32_t t = 0; t < mm; ++t) {
                    yA[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD));
                    yB[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD + 1));
                }
                for (int32_t t = 0; t < mm; ++t) { Adds(d2b[t * 2048u], c0, -yA[t], 2048u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, tl);
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < mm; ++t) { Adds(ttb[t * 2048u], c1, -yB[t], 2048u); }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, tl);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, tl);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, tl);
                PipeBarrier<PIPE_V>();
                uint64_t sv[2];
                for (int32_t t = 0; t < mm; ++t) { sv[t] = 0; }
                for (int32_t t = 0; t < mm; ++t) {
                    GatherMask(tmp8[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u,
                               {1, 1, 0, 0}, sv[t]);
                }
                PipeBarrier<PIPE_ALL>();
                for (int32_t t = 0; t < mm; ++t) {
                    if (sv[t] >= (uint64_t)kk32) {
                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmp8[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                    } else {

                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmp8[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                        low[nlow] = ((4 << 16) | still[b0 + t]);
                        lowh[nlow] = (int32_t)sv[t];
                        ++nlow;
                    }
                }
                PipeBarrier<PIPE_V>();
            }
        } else {

            const int32_t nmz = (alN >= 1024u) ? 2 : 0;
            for (int32_t t = 0; t < nstill; ++t) {
                low[nlow] = ((nmz << 16) | still[t]);
                lowh[nlow] = stillh[t];
                ++nlow;
            }
        }
        PipeBarrier<PIPE_ALL>();




        for (int32_t lb = 0; lb < nlow; ++lb) {
            const int32_t nm0 = (int32_t)(low[lb] >> 16);
            const int32_t h0  = lowh[lb];
            const int64_t qq = (int64_t)(low[lb] & 0xFFFF);
            const int64_t qi = qg + qq;
            const float yy0 = yi.GetValue((uint32_t)(qq * DD));
            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));
            const uint32_t rof = (uint32_t)(qq * kpad);
            int32_t nmask = nm0;
            int32_t fast  = 0;
            int64_t S = ((int64_t)alN < 512) ? (int64_t)alN : 512;
            for (int32_t rg = 0; rg < 2 && nm0 == 0; ++rg) {
                const int32_t need = (int32_t)(S >> 9);
                while (nmask < need) {
                    const uint32_t uof = (uint32_t)(nmask * 512);

                    Adds(d2, c0[uof], -yy0, 512u);
                    PipeBarrier<PIPE_V>();
                    Mul(d2, d2, d2, 512u);
                    PipeBarrier<PIPE_V>();
                    Adds(tt, c1[uof], -yy1, 512u);
                    PipeBarrier<PIPE_V>();
                    Mul(tt, tt, tt, 512u);
                    PipeBarrier<PIPE_V>();
                    Add(d2, d2, tt, 512u);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                    PipeBarrier<PIPE_V>();
                    ++nmask;
                }
                PipeBarrier<PIPE_V>();
                Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(tmp1, ixi, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)S, {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }
                if (S >= (int64_t)alN || S >= 2048) { break; }
                S = ((int64_t)alN < 2048) ? (int64_t)alN : 2048;
            }
            if (fast != 0) {
                Adds(rowJ[rof], tmp1, (int32_t)0, (uint32_t)kpad);
                Duplicate(rowI[rof], (int32_t)qi, (uint32_t)kpad);
                PipeBarrier<PIPE_V>();
            } else {
                if (nm0 == 0) {
                    Duplicate(rowI[rof], (int32_t)-1, (uint32_t)kpad);
                    Duplicate(rowJ[rof], (int32_t)-1, (uint32_t)kpad);
                } else {


                    Duplicate(rowI[rof + (uint32_t)h0], (int32_t)-1, (uint32_t)(kpad - h0));
                    Duplicate(rowJ[rof + (uint32_t)h0], (int32_t)-1, (uint32_t)(kpad - h0));
                }
                PipeBarrier<PIPE_V>();
                int32_t h = h0;
                for (int32_t u0 = nm0; u0 < nu && h < kk32; u0 += 4) {
                    const int32_t m = ((nu - u0) < 4) ? (nu - u0) : 4;
                    while (nmask < u0 + m) {
                        const uint32_t uof = (uint32_t)(nmask * 512);

                        Adds(d2, c0[uof], -yy0, 512u);
                        PipeBarrier<PIPE_V>();
                        Mul(d2, d2, d2, 512u);
                        PipeBarrier<PIPE_V>();
                        Adds(tt, c1[uof], -yy1, 512u);
                        PipeBarrier<PIPE_V>();
                        Mul(tt, tt, tt, 512u);
                        PipeBarrier<PIPE_V>();
                        Add(d2, d2, tt, 512u);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                        PipeBarrier<PIPE_V>();
                        ++nmask;
                    }
                    PipeBarrier<PIPE_V>();
                    const uint32_t cnt = (uint32_t)(m * 512);
                    Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_V>();

                    PipeBarrier<PIPE_ALL>();
                    uint64_t selv = 0;
                    GatherMask(tmp1, ixi[(uint32_t)(u0 * 512)], mkw[(uint32_t)(u0 * 16)], true,
                               cnt, {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    int32_t nh = (int32_t)selv;
                    if (nh > (kk32 - h)) { nh = kk32 - h; }
                    for (int32_t t = 0; t < nh; ++t) {
                        const int64_t jv = (int64_t)tmp1.GetValue((uint32_t)t);
                        rowI.SetValue(rof + (uint32_t)h, (int32_t)qi);
                        rowJ.SetValue(rof + (uint32_t)h, (int32_t)jv);
                        ++h;
                    }
                }
                PipeBarrier<PIPE_V>();
            }
        }
        const uint32_t gtot = (uint32_t)(gn * kk);
        const uint32_t gdma = (uint32_t)((gtot >> 2) << 2);
        const uint32_t gdma8 = (gdma + 7u) & ~7u;
        if (gdma > 0u) {
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowI, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp = 0;
                GatherMask(pk32, rowI, mkp.template ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }

            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp2 = 0;
                GatherMask(pk32, rowJ, mkp.template ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp2);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qg * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qg * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t));
            }
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
    }
}
#endif

template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
#ifdef RADIUS_HAVE_VEC
    if constexpr (SMALL_US) {
        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
    if constexpr (!SMALL_US) {
        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;
        if (a.bx == 1 && a.by == 1 && armWorth &&
            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }

    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
    if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {
        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
    if constexpr (!FP16) {
        if ((!a.seg || a.bx == 1) && a.n >= 256) {
            if constexpr (!USE_CSR || !SMALL_US) {
                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            }
            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);
            return;
        }
    } else {
        if ((!a.seg || a.bx == 1) && a.n >= 256) {
            if constexpr (!USE_CSR) {
                if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            }
            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
            return;
        }
    }
#endif
    if (!a.seg && a.qblk > 0) {
        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        int64_t xbe = 0;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;
            } else {
                b = a.bx - 1;
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;
            }
        }
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
    }
}


template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}

template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunSegs(const RadiusCoreArgs &a,
                                     const RadiusSeg &s0, const RadiusSeg &s1) {
    if (s0.q0 < s0.q1) {
        RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, s0.q0, s0.q1, s0.a0, s0.b0, s0.a1, s0.b1);
    }
    if (s1.q0 < s1.q1) {
        RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, s1.q0, s1.q1, s1.a0, s1.b0, s1.a1, s1.b1);
    }
}


#ifdef RADIUS_HAVE_VEC
struct RadiusCsrNoSync { __aicore__ inline void operator()() const {} };


template <int DD>
struct RadiusCsrUB {
    static constexpr int ccap = (DD == 2) ? 1280 : 1736;
    static constexpr int pcap = (DD == 2) ? 4096 : 2048;
    static constexpr int nmax = (DD == 2) ? 1024 : 1728;
    static constexpr int spcap = 2 * nmax;
    static constexpr int qblk = 128;
    static constexpr int pblk = 512;
    static constexpr int mskB = 512;
    static constexpr int oPX = 9 * ccap * 4;
    static constexpr int oPY = oPX + pcap * 4;
    static constexpr int oPZ = oPY + pcap * 4;
    static constexpr int oPJ = oPZ + pcap * 4;
    static constexpr int oDD = oPJ + pcap * 4;
    static constexpr int oTM = oDD + pcap * 4;
    static constexpr int oMK = oTM + pcap * 4;
    static constexpr int oHT = oMK + mskB;
    static constexpr int oQC = oHT + pcap * 4;
    static constexpr int oQI = oQC + 3 * qblk * 4;
    static constexpr int oRW = oQI + qblk * 4;
    static constexpr int oHV = oRW + 3 * pblk * 4;
    static constexpr int oR3 = oHV + 3 * pblk * 2;
    static constexpr int oSR = oR3 + 2048 * 4;
    static constexpr int oOF = oSR + nmax * 4;
    static constexpr int oSA = oOF + nmax * 4;
    static constexpr int oSB = oSA + spcap * 4;
    static constexpr int srampOff = (DD == 2) ?  5120 : oSR;
    static constexpr int off8Off  = (DD == 2) ? 20480 : oOF;
    static constexpr int spAOff   = (DD == 2) ? 180736 : oSA;
    static constexpr int spBOff   = (DD == 2) ? 30720 : oSB;






    static constexpr int cidIOff  = (DD == 2) ? oPZ : (oSB + spcap * 4);
    static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);





    static constexpr int rampL  = 512;
    static constexpr int oRM    = (DD == 2) ? ubEnd : oPX;
    static constexpr int ubEndR = (DD == 2) ? (oRM + rampL * 4) : ubEnd;
    LocalTensor<int32_t>  rmp {TPosition::VECCALC, oRM, rampL};
    LocalTensor<int32_t>  cOff {TPosition::VECCALC, 0 * ccap * 4, ccap};
    LocalTensor<int32_t>  cMy  {TPosition::VECCALC, 1 * ccap * 4, ccap};
    LocalTensor<int32_t>  cTot {TPosition::VECCALC, 2 * ccap * 4, ccap};
    LocalTensor<int32_t>  qOff {TPosition::VECCALC, 3 * ccap * 4, ccap};
    LocalTensor<int32_t>  qMy  {TPosition::VECCALC, 4 * ccap * 4, ccap};
    LocalTensor<int32_t>  qTot {TPosition::VECCALC, 5 * ccap * 4, ccap};
    LocalTensor<float>    cAcc {TPosition::VECCALC, 6 * ccap * 4, ccap};
    LocalTensor<float>    qAcc {TPosition::VECCALC, 7 * ccap * 4, ccap};
    LocalTensor<float>    hrow {TPosition::VECCALC, 8 * ccap * 4, ccap};
    LocalTensor<float>    ppx  {TPosition::VECCALC, oPX, pcap};
    LocalTensor<float>    ppy  {TPosition::VECCALC, oPY, pcap};
    LocalTensor<float>    ppz  {TPosition::VECCALC, oPZ, pcap};
    LocalTensor<float>    ppj  {TPosition::VECCALC, oPJ, pcap};
    LocalTensor<float>    dd   {TPosition::VECCALC, oDD, pcap};
    LocalTensor<float>    tmp  {TPosition::VECCALC, oTM, pcap};
    LocalTensor<uint8_t>  msk  {TPosition::VECCALC, oMK, mskB};
    LocalTensor<int32_t>  hits {TPosition::VECCALC, oHT, pcap};
    LocalTensor<float>    qcb  {TPosition::VECCALC, oQC, 3 * qblk};
    LocalTensor<float>    qif  {TPosition::VECCALC, oQI, qblk};
    LocalTensor<float>    raw  {TPosition::VECCALC, oRW, 3 * pblk};
    LocalTensor<half>     halves{TPosition::VECCALC, oHV, 3 * pblk};

    LocalTensor<int32_t>  row32{TPosition::VECCALC, oR3, 2048};

    LocalTensor<int32_t>  sramp{TPosition::VECCALC, srampOff, (DD == 2) ? 1280 : nmax};
    LocalTensor<int32_t>  off8 {TPosition::VECCALC, off8Off,  (DD == 2) ? 1280 : nmax};
    LocalTensor<float>    spA  {TPosition::VECCALC, spAOff, spcap};
    LocalTensor<float>    spB  {TPosition::VECCALC, spBOff, spcap};
    LocalTensor<float>    hblk {TPosition::VECCALC, oPX, 8 * 1024};

    LocalTensor<int32_t>  cidA {TPosition::VECCALC, cidIOff, pblk};
    LocalTensor<int32_t>  cidB {TPosition::VECCALC, cidIOff +     pblk * 4, pblk};
    LocalTensor<int32_t>  cidC {TPosition::VECCALC, cidIOff + 2 * pblk * 4, pblk};
    LocalTensor<int32_t>  cidD {TPosition::VECCALC, cidIOff + 3 * pblk * 4, pblk};
    LocalTensor<int32_t>  cidE {TPosition::VECCALC, cidIOff + 4 * pblk * 4, pblk};
    __aicore__ inline LocalTensor<int64_t> row64() const { return hits.template ReinterpretCast<int64_t>(); }
};
static_assert(RadiusCsrUB<2>::oPX == 46080, "v2045 DD==2 ppx offset must equal v2043");
static_assert(RadiusCsrUB<2>::oHT == 144896, "v2045 DD==2 hits offset must equal v2043");
static_assert(RadiusCsrUB<2>::oHV == 169472, "v2045 DD==2 halves offset must equal v2043");
static_assert(RadiusCsrUB<2>::oR3 == 172544, "v2045 DD==2 row32 offset must equal v2043");
static_assert(RadiusCsrUB<2>::ubEnd == 188928, "v2045 DD==2 UB peak must equal v2043");
static_assert(RadiusCsrUB<2>::oRM == RadiusCsrUB<2>::ubEnd, "v2221 ramp tail starts at the v2174 peak");
static_assert(RadiusCsrUB<2>::ubEndR <= 192512, "v2221 ramp tail inside the 188 KB self-imposed line");
static_assert(RadiusCsrUB<2>::spBOff + 2048 * 4 <= 40960, "v2045 DD==2 spB aliases dead cAcc/qAcc");
static_assert(RadiusCsrUB<2>::ubEnd <= 192512, "v2045 DD==2 csr UB end");
static_assert(RadiusCsrUB<3>::ubEnd <= 188 * 1024, "v2045 RadiusCsrUB<3> peak must be <= 188 KB");
static_assert(RadiusCsrUB<3>::oSR >= RadiusCsrUB<3>::oR3 + 2048 * 4, "v2045 DD==3 sramp clear of row32");
static_assert(RadiusCsrUB<3>::oOF >= RadiusCsrUB<3>::oSR + RadiusCsrUB<3>::nmax * 4, "v2112 DD==3 off8 clear of sramp");
static_assert(RadiusCsrUB<3>::oSA >= RadiusCsrUB<3>::oOF + RadiusCsrUB<3>::nmax * 4, "v2112 DD==3 spA clear of off8");
static_assert(RadiusCsrUB<3>::oSB >= RadiusCsrUB<3>::oSA + RadiusCsrUB<3>::spcap * 4, "v2112 DD==3 spB clear of spA");
static_assert(RadiusCsrUB<3>::ccap >= 1729, "v2112 DD==3 C=1728 + offT[C] must fit the 9 ccap tables");
static_assert(4 * 1728 * 4 <= 8 * 1024 * 4, "v2112 DD==3 4-row hist staging must fit the hblk alias window");
static_assert(RadiusCsrUB<3>::oPX + 8 * 1024 * 4 <= RadiusCsrUB<3>::oPJ + RadiusCsrUB<3>::pcap * 4,
              "v2112 DD==3 hblk aliases ppx..ppj only");
static_assert(RadiusCsrUB<2>::cidIOff == RadiusCsrUB<2>::oPZ,
              "v2174 DD==2 cid int planes must alias the dead ppz window");
static_assert(RadiusCsrUB<2>::cidIOff + 5 * RadiusCsrUB<2>::pblk * 4 <= RadiusCsrUB<2>::oPJ,
              "v2174 DD==2 cid int planes must stay inside [oPZ, oPJ)");
static_assert(RadiusCsrUB<3>::cidIOff >= RadiusCsrUB<3>::oSB + RadiusCsrUB<3>::spcap * 4,
              "v2174 DD==3 cid int planes start past the v2112 UB end");
static_assert(RadiusCsrUB<3>::ubEnd <= 192512, "v2174 DD==3 csr UB end");



template <int DD>
__aicore__ inline void RadiusSort256(RadiusCsrUB<DD> &u, const LocalTensor<float> &sf,
                                     const LocalTensor<uint32_t> &idx) {
    Sort32(u.spA, sf, idx, 8);
    PipeBarrier<PIPE_V>();
    const uint16_t cnt1[4] = {32u, 32u, 32u, 32u};
    uint32_t snum[4];
    {
        MrgSortSrcList<float> s1(u.spA[0], u.spA[64], u.spA[128], u.spA[192]);
        MrgSort<float, false>(u.spB, s1, cnt1, snum, 15u, 1);
    }
    PipeBarrier<PIPE_V>();
    {
        MrgSortSrcList<float> s2(u.spA[256], u.spA[320], u.spA[384], u.spA[448]);
        MrgSort<float, false>(u.spB[256], s2, cnt1, snum, 15u, 1);
    }
    PipeBarrier<PIPE_V>();
    const uint16_t cnt2[4] = {128u, 128u, 0u, 0u};
    {
        MrgSortSrcList<float> s3(u.spB[0], u.spB[256], u.spB[0], u.spB[0]);
        MrgSort<float, false>(u.spA, s3, cnt2, snum, 3u, 1);
    }
    PipeBarrier<PIPE_V>();
}

__aicore__ inline void RadiusSortTabs(LocalTensor<int32_t> &sramp,
                                      LocalTensor<int32_t> &off8, int32_t nmax) {
    for (int32_t j = 0; j < 8; ++j) { sramp.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();

    for (int32_t sp = 8; sp < nmax; sp = sp << 1) {
        const int32_t len = ((sp << 1) <= nmax) ? sp : (nmax - sp);
        Adds(sramp[sp], sramp[0], (int32_t)sp, (uint32_t)len);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t sp = 0; sp < nmax; sp += 64) {
        Adds(off8[sp], sramp[sp], (int32_t)0, 64u);
        Add(off8[sp], off8[sp], off8[sp], 64u);
        Add(off8[sp], off8[sp], off8[sp], 64u);
        Add(off8[sp], off8[sp], off8[sp], 64u);
    }
    PipeBarrier<PIPE_V>();
}


template <int DD>
__aicore__ inline LocalTensor<float> RadiusSortGP(RadiusCsrUB<DD> &u, const LocalTensor<float> &sf,
                                                  const LocalTensor<uint32_t> &idx, uint32_t n) {
    const uint32_t nb = n / 32u;
    if (nb <= 32u) {
        Sort32(u.spA, sf, idx, (int32_t)nb);
        PipeBarrier<PIPE_V>();
    } else {
        for (uint32_t b0 = 0; b0 < nb; b0 += 32u) {
            const uint32_t bi = (nb - b0 < 32u) ? (nb - b0) : 32u;
            Sort32(u.spA[b0 * 64u], sf[b0 * 32u], idx[b0 * 32u], (int32_t)bi);
            PipeBarrier<PIPE_V>();
        }
    }
    int32_t rl[64];
    for (uint32_t i = 0; i < nb; ++i) { rl[i] = 32; }
    uint32_t nrun = nb, inA = 1u, snum[4];
    while (nrun > 1u) {
        LocalTensor<float> &srcT = inA ? u.spA : u.spB;
        LocalTensor<float> &dstT = inA ? u.spB : u.spA;
        int32_t nl2[64];
        uint32_t r = 0u, o = 0u, g = 0u, srcOff = 0u;
        while (r < nrun) {
            uint32_t take = nrun - r;
            if (take > 4u) { take = 4u; }
            if (take == 1u) {
                const uint32_t len = (uint32_t)rl[r];
                Adds(dstT.template ReinterpretCast<int32_t>()[o * 2u],
                     srcT.template ReinterpretCast<int32_t>()[srcOff * 2u], (int32_t)0, len * 2u);
                nl2[g++] = rl[r];
                o += len; srcOff += len; r += 1u;
                continue;
            }
            uint32_t offs[4];
            uint16_t cl[4];
            uint32_t acc = srcOff;
            for (uint32_t k = 0u; k < take; ++k) {
                offs[k] = acc;
                cl[k]   = (uint16_t)rl[r + k];
                acc += (uint32_t)rl[r + k];
            }
            for (uint32_t k = take; k < 4u; ++k) { offs[k] = offs[0]; cl[k] = cl[0]; }
            const uint16_t vbit = (uint16_t)((1u << take) - 1u);
            MrgSortSrcList<float> sl(srcT[offs[0] * 2u], srcT[offs[1] * 2u],
                                     srcT[offs[2] * 2u], srcT[offs[3] * 2u]);
            MrgSort<float, false>(dstT[o * 2u], sl, cl, snum, vbit, 1);
            nl2[g++] = (int32_t)(acc - srcOff);
            o += acc - srcOff;
            srcOff = acc;
            r += take;
        }
        PipeBarrier<PIPE_V>();
        for (uint32_t i = 0; i < g; ++i) { rl[i] = nl2[i]; }
        nrun = g;
        inA ^= 1u;
    }
    return inA ? u.spA : u.spB;
}

template <int DD>
__aicore__ inline void RadiusSortPoolG(RadiusCsrUB<DD> &u, uint32_t pbase, uint32_t n,
                                       const LocalTensor<int32_t> &sramp,
                                       const LocalTensor<int32_t> &off8) {
    Muls(u.dd, u.ppj, -1.0f, n);
    Maxs(u.tmp, u.dd, 0.0f, n);
    Mins(u.tmp, u.tmp, 1.0f, n);
    Muls(u.tmp, u.tmp, 1.0e30f, n);
    Sub(u.dd, u.dd, u.tmp, n);
    PipeBarrier<PIPE_V>();
    LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, sramp.template ReinterpretCast<uint32_t>(), n);
    Gather(u.hits, res.template ReinterpretCast<int32_t>(), off8.template ReinterpretCast<uint32_t>(), pbase, n);
    PipeBarrier<PIPE_V>();
    Add(u.hits, u.hits, u.hits, n);
    Add(u.hits, u.hits, u.hits, n);
    PipeBarrier<PIPE_V>();
    Gather(u.tmp, u.ppx, u.hits.template ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppx, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_V>();
    Gather(u.tmp, u.ppy, u.hits.template ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppy, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_V>();
    if (DD == 3) {
        Gather(u.tmp, u.ppz, u.hits.template ReinterpretCast<uint32_t>(), 0u, n);
        PipeBarrier<PIPE_V>();
        Adds(u.ppz, u.tmp, 0.0f, n);
        PipeBarrier<PIPE_V>();
    }
    Gather(u.tmp, u.ppj, u.hits.template ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppj, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_ALL>();
}

template <int DD>
__aicore__ inline int32_t RadiusSortCalib(RadiusCsrUB<DD> &u, uint32_t &pbase,
                                          const LocalTensor<int32_t> &sramp,
                                          const LocalTensor<int32_t> &off8,
                                          int32_t &ok96) {
    ok96 = 0;
    Cast(u.dd, sramp, RoundMode::CAST_NONE, 256u);
    Adds(u.qTot, sramp, (int32_t)7, 256u);
    PipeBarrier<PIPE_V>();
    RadiusSort256<DD>(u, u.dd, u.qTot.template ReinterpretCast<uint32_t>());
    SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
    const LocalTensor<int32_t> pi = u.spA.template ReinterpretCast<int32_t>();
    if (u.spA.GetValue(0u) == 255.0f && pi.GetValue(1u) == 262) { pbase = 4u; }
    else if (pi.GetValue(0u) == 262 && u.spA.GetValue(1u) == 255.0f) { pbase = 0u; }
    else { return 0; }
    const uint32_t lo = (pbase == 4u) ? 1u : 0u;
    for (int32_t s = 0; s < 256; ++s) {
        if (pi.GetValue((uint32_t)(2 * s) + lo) != 262 - s) { return 0; }
    }
    const int32_t nleg = (DD == 3) ? 3 : 2;
    for (int32_t pass = 0; pass < nleg; ++pass) {
        const uint32_t nn = (pass == 0) ? 96u : ((pass == 1) ? 1024u : 1728u);
        Cast(u.dd, sramp, RoundMode::CAST_NONE, nn);
        Adds(u.hits, sramp, (int32_t)7, nn);
        PipeBarrier<PIPE_V>();
        LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, u.hits.template ReinterpretCast<uint32_t>(), nn);
        SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
        const LocalTensor<int32_t> ri = res.template ReinterpretCast<int32_t>();
        const uint32_t stp = (nn > 256u) ? 32u : 1u;
        const uint32_t slo = 1u - lo;
        int32_t bad = 0;
        for (uint32_t s = 0; s < nn; s += stp) {
            if (res.GetValue(2u * s + slo) != (float)(int32_t)(nn - 1u - s)) { bad = 1; break; }
            if (ri.GetValue(2u * s + lo) != (int32_t)(nn + 6u - s)) { bad = 1; break; }
        }
        if (bad == 0 && nn == 1728u) {
            for (uint32_t s = nn - 32u; s < nn; ++s) {
                if (res.GetValue(2u * s + slo) != (float)(int32_t)(nn - 1u - s)) { bad = 1; break; }
                if (ri.GetValue(2u * s + lo) != (int32_t)(nn + 6u - s)) { bad = 1; break; }
            }
        }
        if (bad != 0) { return (nn <= 1024u) ? 256 : 1024; }
        if (nn == 96u) { ok96 = 1; }
    }
    return (DD == 3) ? RadiusCsrUB<DD>::nmax : 1024;
}

template <int DD, bool FP16>
__aicore__ inline void RadiusCsrLoadPts(const LocalTensor<float> &raw, const LocalTensor<half> &halves,
                                        __gm__ uint8_t *base, int64_t st, int32_t len) {
    LocalTensor<float> &rawp = RadiusMutable(raw);
    LocalTensor<half>  &hlf  = RadiusMutable(halves);
    const int32_t unit = FP16 ? 16 : 8;
    int32_t bulk = len & ~(unit - 1);
    if (bulk > 0) {
        if (FP16) {
            GlobalTensor<half> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
            DataCopy(hlf, gm[(uint32_t)(st * DD)], (uint32_t)(bulk * DD));
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
            Cast(rawp, hlf, RoundMode::CAST_NONE, bulk * DD);
            PipeBarrier<PIPE_V>();
        } else {
            GlobalTensor<float> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
            DataCopy(rawp, gm[(uint32_t)(st * DD)], (uint32_t)(bulk * DD));
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        }
    }
    for (int32_t t = bulk; t < len; ++t) {
        float p0 = 0.0f, p1 = 0.0f, p2 = 0.0f;
        RadiusLoadPoint<DD, FP16>(base, st + t, p0, p1, p2);
        rawp.SetValue((uint32_t)(t * DD + 0), p0);
        rawp.SetValue((uint32_t)(t * DD + 1), p1);
        if (DD == 3) { rawp.SetValue((uint32_t)(t * DD + 2), p2); }
    }
    if (bulk != len) { PipeBarrier<PIPE_ALL>(); }
}

__aicore__ inline int32_t RadiusCsrCid(const float *mn, const float *iv, const int32_t *gn,
                                       int DD, float x, float y, float z) {
    int32_t ix = (int32_t)((x - mn[0]) * iv[0]);
    int32_t iy = (int32_t)((y - mn[1]) * iv[1]);
    int32_t iz = (DD == 3) ? (int32_t)((z - mn[2]) * iv[2]) : 0;
    ix = ix < 0 ? 0 : (ix >= gn[0] ? gn[0] - 1 : ix);
    iy = iy < 0 ? 0 : (iy >= gn[1] ? gn[1] - 1 : iy);
    iz = iz < 0 ? 0 : (iz >= gn[2] ? gn[2] - 1 : iz);
    return ix + iy * gn[0] + iz * gn[0] * gn[1];
}

__aicore__ inline void RadiusCsrGatherTab(int32_t DDv, const LocalTensor<int32_t> &tab,
                                          const LocalTensor<int32_t> &wk, int32_t nb) {
    LocalTensor<int32_t> r = wk;
    LocalTensor<int32_t> t2 = wk[nb];
    LocalTensor<int32_t> t4 = wk[2 * nb];
    for (int32_t j = 0; j < 8; ++j) { r.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < nb; sp <<= 1) {
        Adds(r[sp], r[0], sp, (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    Add(t2, r, r, (uint32_t)nb);                   PipeBarrier<PIPE_V>();
    Add(t4, t2, t2, (uint32_t)nb);                 PipeBarrier<PIPE_V>();
    Add(tab, t4, t4, (uint32_t)nb);                PipeBarrier<PIPE_V>();
    if (DDv == 3) { Add(tab, tab, t4, (uint32_t)nb); PipeBarrier<PIPE_V>(); }
}

__aicore__ inline void RadiusCsrCidPlanesF(int32_t DDv, const LocalTensor<float> &src,
                                           const LocalTensor<uint32_t> &idxt,
                                           const float *mn, const float *iv, const int32_t *gn,
                                           int32_t len,
                                           const LocalTensor<float> &px,
                                           const LocalTensor<float> &py,
                                           const LocalTensor<float> &pz) {
    const uint32_t n = (uint32_t)len;
    Gather(px, src, idxt, 0u, n);                        PipeBarrier<PIPE_V>();
    Gather(py, src, idxt, 4u, n);                        PipeBarrier<PIPE_V>();
    if (DDv == 3) { Gather(pz, src, idxt, 8u, n);        PipeBarrier<PIPE_V>(); }
    Adds(px, px, -mn[0], n);                             PipeBarrier<PIPE_V>();
    Muls(px, px, iv[0], n);                              PipeBarrier<PIPE_V>();
    Maxs(px, px, 0.0f, n);                               PipeBarrier<PIPE_V>();
    Mins(px, px, (float)(gn[0] - 1), n);                 PipeBarrier<PIPE_V>();
    Adds(py, py, -mn[1], n);                             PipeBarrier<PIPE_V>();
    Muls(py, py, iv[1], n);                              PipeBarrier<PIPE_V>();
    Maxs(py, py, 0.0f, n);                               PipeBarrier<PIPE_V>();
    Mins(py, py, (float)(gn[1] - 1), n);                 PipeBarrier<PIPE_V>();
    if (DDv == 3) {
        Adds(pz, pz, -mn[2], n);                         PipeBarrier<PIPE_V>();
        Muls(pz, pz, iv[2], n);                          PipeBarrier<PIPE_V>();
        Maxs(pz, pz, 0.0f, n);                           PipeBarrier<PIPE_V>();
        Mins(pz, pz, (float)(gn[2] - 1), n);             PipeBarrier<PIPE_V>();
    }
}



















__aicore__ inline void RadiusCsrIntMulScalar(const LocalTensor<int32_t> &dst,
                                             const LocalTensor<int32_t> &src,
                                             int32_t c, int32_t len,
                                             const LocalTensor<int32_t> &wk) {
    const uint32_t n = (uint32_t)len;
    Adds(dst, src, (int32_t)0, n);                             PipeBarrier<PIPE_V>();
    int32_t last = 0;
    while ((c >> (last + 1)) != 0) { ++last; }
    LocalTensor<int32_t> cur = dst;
    LocalTensor<int32_t> alt = wk;
    for (int32_t b = last - 1; b >= 0; --b) {
        Add(alt, cur, cur, n);                                 PipeBarrier<PIPE_V>();
        LocalTensor<int32_t> nxt = alt;
        alt = cur;
        cur = nxt;
        if (((c >> b) & 1) != 0) {
            Add(cur, cur, src, n);                             PipeBarrier<PIPE_V>();
        }
    }
    if ((last & 1) != 0) { Adds(dst, cur, (int32_t)0, n);      PipeBarrier<PIPE_V>(); }
}

template <int DD>
__aicore__ inline void RadiusCsrCidInt(const RadiusCsrUB<DD> &u,
                                       const LocalTensor<float> &src,
                                       const LocalTensor<uint32_t> &idxt,
                                       const float *mn, const float *iv, const int32_t *gn,
                                       int32_t len, int32_t gx, int32_t gy) {
    LocalTensor<float> px = u.tmp;
    LocalTensor<float> py = u.hits.template ReinterpretCast<float>();
    LocalTensor<float> pz = u.ppz;
    RadiusCsrCidPlanesF((int32_t)DD, src, idxt, mn, iv, gn, len, px, py, pz);
    const uint32_t n = (uint32_t)len;










#ifdef FPGATE_LAND
    constexpr RoundMode cidRM = RoundMode::CAST_RINT;
#else
    constexpr RoundMode cidRM = RoundMode::CAST_TRUNC;
#endif
    LocalTensor<int32_t> a = u.cidA;
    LocalTensor<int32_t> b = u.cidB;
    LocalTensor<int32_t> c = u.cidC;
    LocalTensor<int32_t> d = u.cidD;
    Cast(a, px, cidRM, len);                                   PipeBarrier<PIPE_V>();
    Cast(b, py, cidRM, len);                                   PipeBarrier<PIPE_V>();
    if constexpr (DD == 3) {
        LocalTensor<int32_t> e = u.cidE;
        Cast(c, pz, cidRM, len);                               PipeBarrier<PIPE_V>();
        RadiusCsrIntMulScalar(d, c, gy, len, e);
        Add(b, b, d, n);                                       PipeBarrier<PIPE_V>();
        RadiusCsrIntMulScalar(c, b, gx, len, d);
        Add(a, a, c, n);                                       PipeBarrier<PIPE_V>();
    } else {
        RadiusCsrIntMulScalar(c, b, gx, len, d);
        Add(a, a, c, n);                                       PipeBarrier<PIPE_V>();
    }
}

template <int DD>
__aicore__ inline void RadiusCsrPrefixVec(RadiusCsrUB<DD> &u, const LocalTensor<float> &src,
                                          const LocalTensor<float> &pre,
                                          LocalTensor<int32_t> offT,
                                          const LocalTensor<int32_t> &myT,
                                          const LocalTensor<int32_t> &totT, int32_t C) {
    const int32_t c8 = (C + 7) & ~7;
    const uint32_t n8 = (uint32_t)c8;
    LocalTensor<float> A = u.ppx, B = u.ppy, E = u.ppz;
    LocalTensor<int32_t> iA = u.ppj.template ReinterpretCast<int32_t>();
    LocalTensor<int32_t> iP = u.tmp.template ReinterpretCast<int32_t>();
#ifdef RADIUS_PROBE
    RadiusProbeHook(10, 1);
#endif
    Duplicate(A, 0.0f, n8 + 8u);
    PipeBarrier<PIPE_V>();
    Adds(A, src, 0.0f, n8);
    for (int32_t j = 0; j < 8; ++j) { iA.SetValue((uint32_t)j, j * 4); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < c8; sp <<= 1) {
        const int32_t rn = ((c8 - sp) < sp) ? (c8 - sp) : sp;
        Adds(iA[(uint32_t)sp], iA[0], (int32_t)(sp * 4), (uint32_t)rn);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t s = 1; s <= 4; s <<= 1) {
        Adds(iP, iA, (int32_t)(-4 * s), n8);
        PipeBarrier<PIPE_V>();
        for (int32_t p = 0; p < s; ++p) { iP.SetValue((uint32_t)p, (int32_t)(c8 * 4)); }
        PipeBarrier<PIPE_ALL>();
        Gather(B, A, iP.template ReinterpretCast<uint32_t>(), 0u, n8);
        PipeBarrier<PIPE_ALL>();
        Add(A, A, B, n8);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t s = 8; s < c8; s <<= 1) {
        Adds(B, A, 0.0f, (uint32_t)s);
        PipeBarrier<PIPE_V>();
        Add(B[(uint32_t)s], A[(uint32_t)s], A[0], (uint32_t)(c8 - s));
        PipeBarrier<PIPE_V>();
        Adds(A, B, 0.0f, n8);
        PipeBarrier<PIPE_V>();
    }
    Sub(E, A, src, n8);
    PipeBarrier<PIPE_V>();
    Cast(offT, E, RoundMode::CAST_ROUND, C);
    PipeBarrier<PIPE_V>();
    Add(E, E, pre, n8);
    PipeBarrier<PIPE_V>();
    Cast(myT, E, RoundMode::CAST_ROUND, C);
    Cast(totT, src, RoundMode::CAST_ROUND, C);
    PipeBarrier<PIPE_ALL>();
    offT.SetValue((uint32_t)C, (int32_t)A.GetValue((uint32_t)(C - 1)));
}

__aicore__ inline void RadiusCsrPoolLoadH(LocalTensor<float> dst, LocalTensor<half> hbuf,
                                          __gm__ uint8_t *base, int32_t st, int32_t cnt) {
    GlobalTensor<half> gm;
    gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
    const int32_t bulk = cnt & ~15;
    const int32_t n16 = (cnt + 15) & ~15;
    DataCopy(hbuf, gm[(uint32_t)st], (uint32_t)n16);
    PipeBarrier<PIPE_ALL>();
    if (bulk > 0) { Cast(dst, hbuf, RoundMode::CAST_NONE, (uint32_t)bulk); }
    LocalTensor<uint16_t> hb16 = hbuf.ReinterpretCast<uint16_t>();
    for (int32_t t = bulk; t < cnt; ++t) {
        dst.SetValue((uint32_t)t, RadiusHalf2Float(hb16.GetValue((uint32_t)t)));
    }
    PipeBarrier<PIPE_ALL>();
}




#define RADIUS_ROWSCAL(_dst, _base, _src, _off, _n) \
    do { \
        for (int32_t _t = 0; _t < (int32_t)(_n); ++_t) { \
            (_dst)[(int64_t)(_base) + (int64_t)_t] = \
                (int64_t)(int32_t)(_src).GetValue((uint32_t)((_off) + (int64_t)_t)); \
        } \
    } while (0)

#ifdef RADIUS_PROBE



__aicore__ inline void RadiusAlnProbe(int64_t byteOff, int64_t byteLen) {
    RadiusProbeHook(20, 1);
    if (((byteOff & 31) != 0) || ((byteLen & 7) != 0)) { RadiusProbeHook(21, 1); }
}
#define RPAD(off, len) RadiusAlnProbe((int64_t)(off), (int64_t)(len))
#else
#define RPAD(off, len) do {} while (0)
#endif



template <int DD>
__aicore__ inline void RadiusCsrCut(RadiusCsrUB<DD> &u, const DataCopyPadExtParams<float> &pf,
                                    const GlobalTensor<float> &qx, const GlobalTensor<float> &qy,
                                    const GlobalTensor<float> &qz, const float *mn, const float *cs,
                                    int32_t cx, int32_t cy, int32_t cz, float rr,
                                    int32_t qn, int32_t qLo, int32_t c[6]) {
    c[0] = -1; c[1] = 1; c[2] = -1; c[3] = 1; c[4] = -1; c[5] = 1;
    if (DD != 3) { return; }
    const int32_t QB = (int32_t)RadiusCsrUB<DD>::qblk;
    if (!(rr > 0.0f) || qn <= 0 || qn > QB) { return; }
    LocalTensor<float> qc = u.row32.template ReinterpretCast<float>();
    const uint32_t qb = (uint32_t)(qn * 4);
    DataCopyPad(qc[0], qx[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    DataCopyPad(qc[QB], qy[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    DataCopyPad(qc[2 * QB], qz[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    PipeBarrier<PIPE_ALL>();
    const float fx = mn[0] + (float)cx * cs[0];
    const float fy = mn[1] + (float)cy * cs[1];
    const float fz = mn[2] + (float)cz * cs[2];
    int32_t lx = 0, hx = 0, ly = 0, hy = 0, lz = 0, hz = 0;
    for (int32_t i = 0; i < qn; ++i) {
        const float x0 = qc.GetValue((uint32_t)i);
        const float y0 = qc.GetValue((uint32_t)(QB + i));
        const float z0 = qc.GetValue((uint32_t)(2 * QB + i));
        if (x0 - rr <= fx) { lx = 1; }
        if (x0 + rr >= fx + cs[0]) { hx = 1; }
        if (y0 - rr <= fy) { ly = 1; }
        if (y0 + rr >= fy + cs[1]) { hy = 1; }
        if (z0 - rr <= fz) { lz = 1; }
        if (z0 + rr >= fz + cs[2]) { hz = 1; }
    }
    c[0] = -lx; c[1] = hx; c[2] = -ly; c[3] = hy; c[4] = -lz; c[5] = hz;
}

template <int DD, bool FP16, class SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {
    if (a.seg || a.bn != 40) { return false; }
    if (a.bid < 0 || a.bid >= 40) { return false; }











    const bool kAny = false;
    const bool kW = ((a.k & 7) != 0);
    const bool kAln = ((a.k & 3) != 0);
    if (a.m < (kW ? (int64_t)1024 : (int64_t)128)) { return false; }
    if (a.n > 16777216) { return false; }
    if (a.n > 8388608) { return false; }
    if (!kAny) {
        if (a.n < 4096) { return false; }
        if (a.m > 131072) { return false; }
        if (kW) {
            if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }
        } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {
            return false;
        }
    }
    if (DD == 3 && a.k > 1024) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }
    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }
    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }
    const int64_t m = a.m, n = a.n, kk = a.k;
    const int32_t rst = kW ? ((((int32_t)kk + 7) & ~7)) : (int32_t)kk;
    const int32_t kk8 = rst;
    const int32_t qa = kAln ? (((((int32_t)kk) & 1) == 0) ? 2 : 4) : 1;
    const int64_t q0r = m * a.bid / 40, q1r = m * (a.bid + 1) / 40;
    const int64_t q0 = (q0r / qa) * qa, q1 = (a.bid == 39) ? m : (q1r / qa) * qa;
    const int64_t p0 = n * a.bid / 40, p1 = n * (a.bid + 1) / 40;
    const int64_t npt = p1 - p0, nq = q1 - q0;
    if (npt <= 0 || nq <= 0) { return false; }
    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }
    constexpr int HALO_GP = 1361;
    const uint64_t pStep = (4ull * (uint64_t)n + 31ull) & ~31ull;
    const uint64_t pSH = (36ull * (uint64_t)n + 31ull) & ~31ull;
    const uint64_t htB = ((uint64_t)HALO_GP * 4ull + 31ull) & ~31ull;
    const uint64_t qStep = (4ull * (uint64_t)m + 31ull) & ~31ull;
    const int32_t npA = (DD == 2) ? 3 : 4;
    const int32_t nqA = (DD == 2) ? 4 : 5;
    bool haloG = false;
    uint64_t pSE = haloG ? pSH : pStep;
    uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;
    bool kScal = false;
    constexpr bool F16P = (DD == 2) && FP16;

    const bool f16s = F16P && !kW && !haloG;
    const uint64_t pHB = (2ull * (uint64_t)n + 31ull) & ~31ull;
    const uint64_t planeXY = f16s ? pHB : pSE;
    int32_t G = (DD == 2) ? 32 : 10;
    int32_t C = (DD == 2) ? 1024 : 1000;
    bool hInO1 = false;
    int32_t qInO0 = (DD == 2) ? 4 : 5;
    {
        const uint64_t gO = (uint64_t)m * (uint64_t)kk * 8ull;
        if ((DD == 2) && (kk <= 64)) {
            const int32_t gsC[5] = {32, 24, 16, 12, 8};







            int32_t ci0 = 0;
            if (f16s && kk > 0 && n > 0) {
                int32_t g0 = 8;
                const int64_t want = (n + kk - 1) / kk;
                while (g0 < 32 && ((int64_t)(g0 + 1) * (int64_t)(g0 + 1) <= want)) { ++g0; }
                while (g0 < 32) {
                    const int64_t gg = (int64_t)g0 * (int64_t)g0;
                    const int64_t cap = 9 * (((int64_t)n + gg - 1) / gg);
                    if (cap * 2 <= (int64_t)RadiusCsrUB<DD>::pcap) { break; }
                    ++g0;
                }
                while (ci0 < 4 && gsC[ci0] > g0) { ++ci0; }
            }
#ifdef RADIUS_PROBE
            RadiusProbeHook(16, (int32_t)gsC[ci0]);
#endif
            bool picked = false;
            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {
                const int32_t cp = (gsC[ci] * gsC[ci] + 7) & ~7;
                const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp * 4ull;
                const uint64_t plA = f16s ? (2ull * pHB + pSE) : ((uint64_t)npA * pSE);
                const int32_t hN = f16s ? 1 : 2;
                for (int32_t hi = 0; hi < hN && !picked; ++hi) {
                    const bool hO1c = f16s ? true : (hi == 1);
                    const int32_t sN = kW ? 2 : 1;
                    for (int32_t si = 0; si < sN && !picked; ++si) {
                        const bool stg = (si == 0);
                        const uint64_t stBc = (kW && stg)
                            ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;


                        const int32_t qsMin = (kW && stg) ? 0 : (int32_t)nqA;
                        for (int32_t qs = (int32_t)nqA; qs >= qsMin && !picked; --qs) {
                            const uint64_t a0 = (uint64_t)qs * qStep + plA + (hO1c ? 0ull : hB) + stBc;
                            const uint64_t a1 = (hO1c ? hB : 0ull) + (uint64_t)((int32_t)nqA - qs) * qStep;
                            if ((a0 + 32ull <= gO) && (a1 + 32ull <= gO)) {
                                G = gsC[ci]; C = cp; hInO1 = hO1c; qInO0 = qs;
                                stB = stBc; kScal = (kW && !stg); picked = true;
                            }
                        }
                    }
                }
            }
            if (!picked) { return false; }
        } else if (DD == 3) {
            bool picked = false;
            for (int32_t ci = 0; ci < 2; ++ci) {

                const int32_t cp = (ci == 0) ? 1000 : 1728;
                const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp * 4ull;
                const uint64_t a0 = hB + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;
                if (a0 + 32ull <= gO) { C = cp; G = (cp == 1728) ? 12 : 10; picked = true; break; }
            }
            if (!picked) { return false; }
        } else {
            const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)C * 4ull;
            const uint64_t a0 = hB + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;
            if (a0 + 32ull > gO) { return false; }
        }
    }
    static_assert(((DD == 2) ? 1024 : 1000) <= RadiusCsrUB<DD>::ccap, "v2013 csr cell count fits");
    const uint64_t histB = 40ull * (uint64_t)C * 4ull;
    const uint64_t phOff = 40ull * 8ull * 4ull;
    const uint64_t qhOff = phOff + histB;
    uint64_t o = hInO1 ? 0ull : (phOff + 2ull * histB);
    const uint64_t sxOff = o; o += planeXY;
    const uint64_t syOff = o; o += planeXY;
    const uint64_t szOff = o; if (DD == 3) { o += pSE; }
    const uint64_t sjOff = o; o += pSE;
    uint64_t o1 = hInO1 ? (phOff + 2ull * histB) : 0ull;
    const bool qxInO1 = (DD == 2) && (qInO0 < 1);
    const bool qyInO1 = (DD == 2) && (qInO0 < 2);
    const bool qjInO1 = (DD == 2) && (qInO0 < 3);
    const bool cnInO1 = (DD == 2) && (qInO0 < 4);
    const uint64_t qxOff = qxInO1 ? o1 : o; if (qxInO1) { o1 += qStep; } else { o += qStep; }
    const uint64_t qyOff = qyInO1 ? o1 : o; if (qyInO1) { o1 += qStep; } else { o += qStep; }
    const uint64_t qzOff = o; if (DD == 3) { o += qStep; }
    const uint64_t qjOff = qjInO1 ? o1 : o; if (qjInO1) { o1 += qStep; } else { o += qStep; }
    const uint64_t cnOff = cnInO1 ? o1 : o; if (cnInO1) { o1 += qStep; } else { o += qStep; }
    const uint64_t hoOff = o; if (haloG) { o += htB; }
    const uint64_t hcOff = o; if (haloG) { o += htB; }
    const uint64_t stOff = o; if (!kScal) { o += stB; }
#ifdef RADIUS_PROBE
    RadiusProbeHook(14, G);
    RadiusProbeHook(15, C);
#endif

    RadiusCsrUB<DD> u;
    const float INF = 3.402823466e38f;
    const float POISON = 1.0e30f;
    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);
    __gm__ uint8_t *b1 = reinterpret_cast<__gm__ uint8_t *>(a.o1);
    __gm__ uint8_t *bH = hInO1 ? b1 : b0;
    __gm__ half *hSX = reinterpret_cast<__gm__ half *>(b0 + sxOff);
    __gm__ half *hSY = reinterpret_cast<__gm__ half *>(b0 + syOff);



    __gm__ uint32_t *pXY = reinterpret_cast<__gm__ uint32_t *>(b0 + sxOff);
    __gm__ float *pSX = reinterpret_cast<__gm__ float *>(b0 + sxOff);
    __gm__ float *pSY = reinterpret_cast<__gm__ float *>(b0 + syOff);
    __gm__ float *pSZ = reinterpret_cast<__gm__ float *>(b0 + szOff);
    __gm__ float *pSJ = reinterpret_cast<__gm__ float *>(b0 + sjOff);
    __gm__ float *pQX = reinterpret_cast<__gm__ float *>((qxInO1 ? b1 : b0) + qxOff);
    __gm__ float *pQY = reinterpret_cast<__gm__ float *>((qyInO1 ? b1 : b0) + qyOff);
    __gm__ float *pQZ = reinterpret_cast<__gm__ float *>(b0 + qzOff);
    __gm__ float *pQJ = reinterpret_cast<__gm__ float *>((qjInO1 ? b1 : b0) + qjOff);
    __gm__ float *pCN = reinterpret_cast<__gm__ float *>((cnInO1 ? b1 : b0) + cnOff);
    GlobalTensor<float> gBB, gPH, gQH, gSX, gSY, gSZ, gSJ, gQX, gQY, gQZ, gQJ, gCN;
    gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH));
    gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + phOff));
    gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + qhOff));
    gSX.SetGlobalBuffer(pSX); gSY.SetGlobalBuffer(pSY); gSZ.SetGlobalBuffer(pSZ); gSJ.SetGlobalBuffer(pSJ);
    GlobalTensor<uint32_t> gXY;
    gXY.SetGlobalBuffer(pXY);
    gQX.SetGlobalBuffer(pQX); gQY.SetGlobalBuffer(pQY); gQZ.SetGlobalBuffer(pQZ); gQJ.SetGlobalBuffer(pQJ);
    gCN.SetGlobalBuffer(pCN);
    GlobalTensor<float> gHO, gHC;
    gHO.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + hoOff));
    gHC.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + hcOff));
    GlobalTensor<int64_t> gO0, gO1;
    gO0.SetGlobalBuffer(a.o0);
    gO1.SetGlobalBuffer(a.o1);
    GlobalTensor<int32_t> gST;
    gST.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(b0 + stOff));
    DataCopyPadExtParams<float> padF = {false, 0, 0, 0.0f};
    DataCopyPadExtParams<int32_t> padI = {false, 0, 0, 0};


    float mnx = INF, mny = INF, mnz = INF, mxx = -INF, mxy = -INF, mxz = -INF;
    for (int32_t b8 = 0; b8 < 8; ++b8) {
        int64_t st = p0 + ((((int64_t)npt * (int64_t)b8) / 8LL) & ~(int64_t)15);



        if (p1 - st < 16) { st = (n >= (int64_t)16) ? (n - (int64_t)16) : (int64_t)0; }
        if (st + 16 > n || st < 0) { continue; }
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, 16);
        for (int32_t t = 0; t < 16; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            if (vx < mnx) { mnx = vx; }
            if (vx > mxx) { mxx = vx; }
            if (vy < mny) { mny = vy; }
            if (vy > mxy) { mxy = vy; }
            if (DD == 3) {
                const float vz = u.raw.GetValue((uint32_t)(t * DD + 2));
                if (vz < mnz) { mnz = vz; }
                if (vz > mxz) { mxz = vz; }
            }
        }
    }
    u.raw.SetValue(0u, mnx); u.raw.SetValue(1u, mxx);
    u.raw.SetValue(2u, mny); u.raw.SetValue(3u, mxy);
    u.raw.SetValue(4u, mnz); u.raw.SetValue(5u, mxz);
    u.raw.SetValue(6u, 0.0f); u.raw.SetValue(7u, 0.0f);
    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gBB[(uint32_t)(a.bid * 8)], u.raw, {1u, 32u, 0u, 0u, 0u});
    PipeBarrier<PIPE_ALL>();
    syncAll();

    DataCopyPad(u.hrow, gBB, {1u, (uint32_t)(40u * 32u), 0u, 0u, 0u}, padF);
    PipeBarrier<PIPE_ALL>();
    float gmn[3]; float gmx[3];
    gmn[0] = INF; gmn[1] = INF; gmn[2] = INF;
    gmx[0] = -INF; gmx[1] = -INF; gmx[2] = -INF;
    for (int32_t r = 0; r < 40; ++r) {
        for (int32_t d = 0; d < DD; ++d) {
            const float lo = u.hrow.GetValue((uint32_t)(r * 8 + 2 * d));
            const float hi = u.hrow.GetValue((uint32_t)(r * 8 + 2 * d + 1));
            if (lo > hi) { continue; }
            if (lo < gmn[d]) { gmn[d] = lo; }
            if (hi > gmx[d]) { gmx[d] = hi; }
        }
    }
    if (DD == 2) { gmn[2] = 0.0f; gmx[2] = 0.0f; }

    float cs[3]; float iv[3]; int32_t gn[3];
    bool bad = false;
    for (int32_t d = 0; d < DD; ++d) {
        const float span = gmx[d] - gmn[d];
        float c = span / (float)G;
        if (!(c > a.r)) { c = a.r; }
        cs[d] = c;
        iv[d] = 1.0f / c;
        const float g = span * iv[d];
        int32_t gg = (int32_t)g;
        if ((float)gg < g) { ++gg; }
        if (gg > G) { gg = G; }
        if (gg < 1) { gg = 1; }
        gn[d] = gg;
        if (!(span > 0.0f) || gg <= 2) { bad = true; }
    }
    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }

    bool rSafe = true;
    for (int32_t d = 0; d < DD; ++d) { if (!(a.r <= 0.75f * cs[d])) { rSafe = false; } }
    PipeBarrier<PIPE_ALL>();
    syncAll();
    if (bad || !rSafe) { return false; }
    const int32_t gx = gn[0], gy = gn[1], gz = gn[2];
    const int32_t gxy = gx * gy;
    bool useHalo = haloG;
    int32_t gxa = 0, gyp = 0, gp = 0;
    if (useHalo) {
        gxa = (gx + 9) & ~7;
        gyp = gy + 2;
        gp = gxa * gyp;
        if (gp > HALO_GP) { useHalo = false; gxa = 0; gyp = 0; gp = 0; }
    }


    LocalTensor<int32_t> cidP = u.dd.template ReinterpretCast<int32_t>();
    const int32_t cidBase = useHalo ? ((gp + 7) & ~7) : 0;
    const bool cidCache = (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));
    LocalTensor<int32_t> cidTabI = u.row32[3 * RadiusCsrUB<DD>::pblk];
    LocalTensor<uint32_t> cidTab = cidTabI.template ReinterpretCast<uint32_t>();
    RadiusCsrGatherTab(DD, cidTabI, u.row32, (int32_t)RadiusCsrUB<DD>::pblk);



    const bool c4f = (DD == 2) && !FP16 && !kW;










    const bool myf = (c4f || ((DD == 3) || ((DD == 2) && FP16))) && (!useHalo) && (!kW);

#ifdef RADIUS_PROBE
    RadiusProbeHook(cidCache ? 8 : 9, 1);
#endif


    Duplicate(u.cAcc, 0.0f, (uint32_t)C);
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB<DD>::pblk ? rem : (int64_t)RadiusCsrUB<DD>::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        PipeBarrier<PIPE_V>();

        RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
        PipeBarrier<PIPE_ALL>();
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }
        }
    }
    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gPH[(uint32_t)(a.bid * C)], u.cAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});
    Duplicate(u.qAcc, 0.0f, (uint32_t)C);
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB<DD>::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB<DD>::pblk ? rem : (int64_t)RadiusCsrUB<DD>::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);


        PipeBarrier<PIPE_V>();
        RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
        PipeBarrier<PIPE_ALL>();
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t), cid); }
        }
    }
    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gQH[(uint32_t)(a.bid * C)], u.qAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});
    PipeBarrier<PIPE_ALL>();
    syncAll();






    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);
    if (shHist) {
        const int32_t cg = C >> 3;
        const int32_t c0 = ((cg * (int32_t)a.bid) / 40) << 3;
        const int32_t c1 = ((cg * ((int32_t)a.bid + 1)) / 40) << 3;
        const int32_t sLen = c1 - c0;
        if (sLen > 0) {
            const uint32_t sB = (uint32_t)(sLen * 4);
            const uint32_t gapB = (uint32_t)((C - sLen) * 4);

            DataCopyPad(u.hblk, gPH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);
            PipeBarrier<PIPE_ALL>();
            Duplicate(u.cAcc, 0.0f, (uint32_t)sLen);
            PipeBarrier<PIPE_V>();

            for (int32_t r = 0; r < 40; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((40 + r) * sLen)];
                LocalTensor<float> srcRow = u.hblk[(uint32_t)(r * sLen)];
                Adds(dstPre, u.cAcc, 0.0f, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
                Add(u.cAcc, u.cAcc, srcRow, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }

            Adds(u.hblk[(uint32_t)(40 * sLen)], u.cAcc, 0.0f, (uint32_t)sLen);
            PipeBarrier<PIPE_ALL>();
            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }
            PipeBarrier<PIPE_ALL>();

            DataCopyPad(u.hblk, gQH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);
            PipeBarrier<PIPE_ALL>();
            Duplicate(u.qAcc, 0.0f, (uint32_t)sLen);
            PipeBarrier<PIPE_V>();
            for (int32_t r = 0; r < 40; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((40 + r) * sLen)];
                LocalTensor<float> srcRow = u.hblk[(uint32_t)(r * sLen)];
                Adds(dstPre, u.qAcc, 0.0f, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
                Add(u.qAcc, u.qAcc, srcRow, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }
            Adds(u.hblk[(uint32_t)(40 * sLen)], u.qAcc, 0.0f, (uint32_t)sLen);
            PipeBarrier<PIPE_ALL>();
            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }
        }
        PipeBarrier<PIPE_ALL>();
        syncAll();
        DataCopyPad(u.cAcc, gPH[0u], {1u, (uint32_t)(C * 4), 0u, 0u, 0u}, padF);
        if (a.bid == 0) {
            Duplicate(u.hrow, 0.0f, (uint32_t)C);
        } else {
            DataCopyPad(u.hrow, gPH[(uint32_t)(a.bid * C)], {1u, (uint32_t)(C * 4), 0u, 0u, 0u}, padF);
        }
        PipeBarrier<PIPE_ALL>();
        RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);
        PipeBarrier<PIPE_ALL>();
        DataCopyPad(u.qAcc, gQH[0u], {1u, (uint32_t)(C * 4), 0u, 0u, 0u}, padF);
        if (a.bid == 0) {
            Duplicate(u.hrow, 0.0f, (uint32_t)C);
        } else {
            DataCopyPad(u.hrow, gQH[(uint32_t)(a.bid * C)], {1u, (uint32_t)(C * 4), 0u, 0u, 0u}, padF);
        }
        PipeBarrier<PIPE_ALL>();
        RadiusCsrPrefixVec<DD>(u, u.qAcc, u.hrow, u.qOff, u.qMy, u.qTot, C);
    } else {
        Duplicate(u.cAcc, 0.0f, (uint32_t)C);
        Duplicate(u.hrow, 0.0f, (uint32_t)C);
        PipeBarrier<PIPE_V>();
        const bool hStg8 = ((8 * C) <= (8 * 1024));
        const int32_t hRow = hStg8 ? 8 : 4;
        const int32_t hSub = hStg8 ? 1 : 2;
        for (int32_t b2 = 0; b2 < 40; b2 += 8) {
            for (int32_t h = 0; h < hSub; ++h) {
                const int32_t r0 = b2 + h * hRow;
                DataCopyPad(u.hblk, gPH[(uint32_t)(r0 * C)], {1u, (uint32_t)(hRow * C * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t r = 0; r < hRow; ++r) {
                    Add(u.cAcc, u.cAcc, u.hblk[(uint32_t)(r * C)], (uint32_t)C);
                    if (r0 + r < (int32_t)a.bid) { Add(u.hrow, u.hrow, u.hblk[(uint32_t)(r * C)], (uint32_t)C); }
                    PipeBarrier<PIPE_V>();
                }
            }
        }
        PipeBarrier<PIPE_ALL>();
        RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);

    if (useHalo) {
        const uint32_t gpA = (uint32_t)((gp + 7) & ~7);
        LocalTensor<int32_t> iA = u.dd.template ReinterpretCast<int32_t>();
        LocalTensor<int32_t> iP = u.tmp.template ReinterpretCast<int32_t>();
        for (int32_t j = 0; j < 8; ++j) { iA.SetValue((uint32_t)j, j * 4); }
        for (int32_t sp = 8; sp < (int32_t)gpA; sp <<= 1) {
            const int32_t rn = ((int32_t)gpA - sp) < sp ? ((int32_t)gpA - sp) : sp;
            Adds(iA[(uint32_t)sp], iA[0], (int32_t)(sp * 4), (uint32_t)rn);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_ALL>();
        for (int32_t pass = 0; pass < 2; ++pass) {
            Duplicate(u.ppx, 0.0f, gpA);
            PipeBarrier<PIPE_ALL>();
            for (int32_t y = 0; y < gy; ++y) {
                for (int32_t x = 0; x < gx; ++x) {
                    const uint32_t uc = (uint32_t)(y * gx + x);
                    u.ppx.SetValue((uint32_t)((y + 1) * gxa + x + 1),
                                   (pass == 0) ? u.cAcc.GetValue(uc) : u.hrow.GetValue(uc));
                }
            }
            PipeBarrier<PIPE_ALL>();
            Adds(iP, iA, (int32_t)-4, gpA);
            PipeBarrier<PIPE_V>();
            iP.SetValue(0u, (int32_t)0);
            PipeBarrier<PIPE_ALL>();
            Gather(u.ppz, u.ppx, iP.template ReinterpretCast<uint32_t>(), (uint32_t)0, gpA);
            PipeBarrier<PIPE_ALL>();
            Adds(iP, iA, (int32_t)4, gpA);
            PipeBarrier<PIPE_V>();
            iP.SetValue(gpA - 1u, (int32_t)((gpA - 1u) * 4u));
            PipeBarrier<PIPE_ALL>();
            Gather(u.ppj, u.ppx, iP.template ReinterpretCast<uint32_t>(), (uint32_t)0, gpA);
            PipeBarrier<PIPE_V>();
            Add(u.ppz, u.ppz, u.ppj, gpA);
            PipeBarrier<PIPE_V>();
            Add(u.ppz, u.ppz, u.ppx, gpA);
            PipeBarrier<PIPE_V>();
            Adds(u.ppj, u.ppz, 0.0f, gpA);
            PipeBarrier<PIPE_V>();
            Add(u.ppj[(uint32_t)gxa], u.ppj[(uint32_t)gxa], u.ppz[0], gpA - (uint32_t)gxa);
            PipeBarrier<PIPE_V>();
            Add(u.ppj[0], u.ppj[0], u.ppz[(uint32_t)gxa], gpA - (uint32_t)gxa);
            PipeBarrier<PIPE_ALL>();
            if (pass == 0) {
                int32_t acc = 0;
                for (int32_t p = 0; p < gp; ++p) {
                    u.spA.SetValue((uint32_t)p, (float)acc);
                    acc += (int32_t)(u.ppj.GetValue((uint32_t)p) + 0.5f);
                }
                u.spA.SetValue((uint32_t)gp, (float)acc);
                PipeBarrier<PIPE_ALL>();
                if (a.bid == 0) {
                    DataCopyPad(gHO, u.spA, {1u, (uint32_t)(gpA * 4u), 0u, 0u, 0u});
                    DataCopyPad(gHC, u.ppj, {1u, (uint32_t)(gpA * 4u), 0u, 0u, 0u});
                    PipeBarrier<PIPE_ALL>();
                }
            } else {
                for (int32_t p = 0; p < gp; ++p) {
                    u.spA.SetValue((uint32_t)p, u.spA.GetValue((uint32_t)p) + u.ppj.GetValue((uint32_t)p));
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
    }
        Duplicate(u.qAcc, 0.0f, (uint32_t)C);
        Duplicate(u.hrow, 0.0f, (uint32_t)C);
        PipeBarrier<PIPE_V>();
        for (int32_t b2 = 0; b2 < 40; b2 += 8) {
            for (int32_t h = 0; h < hSub; ++h) {
                const int32_t s0 = b2 + h * hRow;
                DataCopyPad(u.hblk, gQH[(uint32_t)(s0 * C)], {1u, (uint32_t)(hRow * C * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t r = 0; r < hRow; ++r) {
                    Add(u.qAcc, u.qAcc, u.hblk[(uint32_t)(r * C)], (uint32_t)C);
                    if (s0 + r < (int32_t)a.bid) { Add(u.hrow, u.hrow, u.hblk[(uint32_t)(r * C)], (uint32_t)C); }
                    PipeBarrier<PIPE_V>();
                }
            }
        }
        PipeBarrier<PIPE_ALL>();
        RadiusCsrPrefixVec<DD>(u, u.qAcc, u.hrow, u.qOff, u.qMy, u.qTot, C);
    }

    const int32_t neig = (DD == 2) ? 9 : 27;
    (void)neig;
    PipeBarrier<PIPE_ALL>();


    LocalTensor<int32_t> cAccI = u.cAcc.template ReinterpretCast<int32_t>();
    LocalTensor<int32_t> qAccI = u.qAcc.template ReinterpretCast<int32_t>();
    if (useHalo) {
        Duplicate(u.spB, 0.0f, (uint32_t)((gp + 7) & ~7));
        PipeBarrier<PIPE_ALL>();
    } else {
        if (myf) {
            Adds(cAccI, u.cMy, (int32_t)0, (uint32_t)C);
        } else {
            Duplicate(u.cAcc, 0.0f, (uint32_t)C);
        }
        PipeBarrier<PIPE_ALL>();
    }
    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB<DD>::pblk ? rem : (int64_t)RadiusCsrUB<DD>::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        if (!cidCache) {
            PipeBarrier<PIPE_V>();
            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + pb0 + t))
                : u.cidA.GetValue((uint32_t)t);
            const float fj = (float)(int32_t)(st + t);
            if (useHalo) {
                const int32_t ix = cid % gx;
                const int32_t iy = (cid / gx) % gy;
                const int32_t bse = (iy + 1) * gxa + ix + 1;
                for (int32_t dy = -1; dy <= 1; ++dy) {
                    for (int32_t dx = -1; dx <= 1; ++dx) {
                        const uint32_t hp = (uint32_t)(bse + dy * gxa + dx);
                        const int32_t sl2 = sS4.GetValue(hp);
                        sS4.SetValue(hp, sl2 + 1);
                        const int32_t d2 = (int32_t)u.spA.GetValue(hp) + sl2;
                        if (f16s) {
                            hSX[(uint32_t)d2] = RadiusHalfFromFloat<half>(vx);
                            hSY[(uint32_t)d2] = RadiusHalfFromFloat<half>(vy);
                        } else {
                            pSX[(uint32_t)d2] = vx;
                            pSY[(uint32_t)d2] = vy;
                        }
                        pSJ[(uint32_t)d2] = fj;
                    }
                }
                continue;
            }
            int32_t dst;
            if (myf) {
                dst = cAccI.GetValue((uint32_t)cid);
                cAccI.SetValue((uint32_t)cid, dst + 1);
            } else {
                const int32_t slot = (int32_t)u.cAcc.GetValue((uint32_t)cid);
                u.cAcc.SetValue((uint32_t)cid, (float)(slot + 1));
                dst = u.cMy.GetValue((uint32_t)cid) + slot;
            }
            if (f16s) {
                pXY[(uint32_t)dst] = (uint32_t)RadiusF32ToF16Bits(vx) |
                                     ((uint32_t)RadiusF32ToF16Bits(vy) << 16);
            } else {
                pSX[(uint32_t)dst] = vx;
                pSY[(uint32_t)dst] = vy;
            }
            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
            pSJ[(uint32_t)dst] = fj;
        }
    }
    if (myf) { Adds(qAccI, u.qMy, (int32_t)0, (uint32_t)C); }
    else { Duplicate(u.qAcc, 0.0f, (uint32_t)C); }
    PipeBarrier<PIPE_ALL>();
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB<DD>::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB<DD>::pblk ? rem : (int64_t)RadiusCsrUB<DD>::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
        if (!cidCache) {
            PipeBarrier<PIPE_V>();
            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t))
                : u.cidA.GetValue((uint32_t)t);
            int32_t dst;
            if (myf) {
                dst = qAccI.GetValue((uint32_t)cid);
                qAccI.SetValue((uint32_t)cid, dst + 1);
            } else {
                const int32_t slot = (int32_t)u.qAcc.GetValue((uint32_t)cid);
                u.qAcc.SetValue((uint32_t)cid, (float)(slot + 1));
                dst = u.qMy.GetValue((uint32_t)cid) + slot;
            }
            pQX[(uint32_t)dst] = vx;
            pQY[(uint32_t)dst] = vy;
            if (DD == 3) { pQZ[(uint32_t)dst] = vz; }
            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);
        }
    }
    PipeBarrier<PIPE_ALL>();
    syncAll();

    const int32_t S = (DD == 2) ? gxy : (gx * gy * gz);
    const int32_t Q0i = (int32_t)((int64_t)m * (int64_t)a.bid / (int64_t)a.bn);
    const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);
    int32_t cB = 0, cE = 0;
    {
        int32_t lo = 0, hi = S;
        while (lo < hi) {
            const int32_t mid = (lo + hi) >> 1;
            if (u.qOff.GetValue((uint32_t)(mid + 1)) > Q0i) { hi = mid; } else { lo = mid + 1; }
        }
        cB = lo;
        lo = 0; hi = S;
        while (lo < hi) {
            const int32_t mid = (lo + hi) >> 1;
            if (u.qOff.GetValue((uint32_t)mid) >= Q1i) { hi = mid; } else { lo = mid + 1; }
        }
        cE = lo;
    }
    if (useHalo) {
        const uint32_t hb = (uint32_t)(((gp + 7) & ~7) * 4);
        DataCopyPad(u.spA, gHO, {1u, hb, 0u, 0u, 0u}, padF);
        DataCopyPad(u.spB, gHC, {1u, hb, 0u, 0u, 0u}, padF);
        PipeBarrier<PIPE_ALL>();
    }

    bool     spTab = false;
    bool     spCal = false;
    int32_t  spNmax = 0;
    uint32_t spPbase = 4u;
    int32_t  spLeg96 = 0;
    int32_t sCell[27]; int32_t sCnt[27];

    int32_t pfC = -1;


    if (f16s) {
        for (int32_t j = 0; j < 8; ++j) { u.rmp.SetValue((uint32_t)j, (int32_t)(j * 8)); }
        PipeBarrier<PIPE_ALL>();
        for (int32_t sp = 8; sp < RadiusCsrUB<DD>::rampL; sp <<= 1) {
            Adds(u.rmp[(uint32_t)sp], u.rmp[0], (int32_t)(sp * 8), (uint32_t)sp);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_ALL>();
    }
    for (int32_t c = cB; c < cE; ++c) {
        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);
        const int32_t cHi = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));
        const int32_t qLo = (cLo > Q0i) ? cLo : Q0i;
        const int32_t qHi = (cHi < Q1i) ? cHi : Q1i;
        const int32_t qn  = qHi - qLo;
        if (qn <= 0) { continue; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(11, qn);
#endif
        const int32_t cx = c % gx, cy = (c / gx) % gy, cz = (DD == 3) ? (c / gxy) : 0;
        int32_t nsl = 0, used = 0, real = 0, hstart = 0;
        if (useHalo) {
            const uint32_t hp = (uint32_t)((cy + 1) * gxa + cx + 1);
            hstart = (int32_t)(u.spA.GetValue(hp) + 0.5f);
            real = (int32_t)(u.spB.GetValue(hp) + 0.5f);
            used = real;
#ifdef RADIUS_PROBE
            if (real > 0) { RadiusProbeHook(5, real); }
#endif
        } else {

        int32_t cd[6];
        RadiusCsrCut<DD>(u, padF, gQX, gQY, gQZ, gmn, cs, cx, cy, cz, a.r, qn, qLo, cd);
        for (int32_t dz = cd[4]; dz <= cd[5]; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = cd[2]; dy <= cd[3]; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                const int32_t xlo = (cx + cd[0] > 0) ? (cx + cd[0]) : 0;
                const int32_t xhi = (cx + cd[1] < gx) ? (cx + cd[1]) : (gx - 1);
                const int32_t cf0 = xlo + y0 * gx + z0 * gxy;
                int32_t rlen = 0, rnz = 0;
                for (int32_t x0 = xlo; x0 <= xhi; ++x0) {
                    const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));
                    if (c1 > 0) { rlen += c1; ++rnz; }
                }
                if (rnz <= 0) { continue; }
                sCell[nsl] = cf0;
                sCnt[nsl] = rlen;
                ++nsl;
                used += (rlen + 7) & ~7;
                real += rlen;
            }
        }
        }
#ifdef RADIUS_PROBE
        RadiusProbeHook(22, nsl);
        RadiusProbeHook(23, used >> 3);
#endif
        const int32_t al64 = (used + 63) & ~63;




        const int32_t halfP = (int32_t)RadiusCsrUB<DD>::pcap / 2;
        const bool    pfHit = (pfC == c);
        pfC = -1;
        if (real > 0 && al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {
            bool spOK = useHalo ? true : ((qn >= 2) && (real >= ((DD == 3) ? 16 : 64)) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));

            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);
            if ((!useHalo) && (spOK || qsWant)) {
                if (!spTab) {
                    spTab = true;
                    RadiusSortTabs(u.sramp, u.off8, (int32_t)RadiusCsrUB<DD>::nmax);
                    spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);
                    spCal = (spNmax > 0);
                }
                spOK = spCal && (al64 <= spNmax);
            }
            const bool qsArm = qsWant && spCal && (spLeg96 != 0);


#ifdef RADIUS_PROBE
            RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);
            if (qsArm) { RadiusProbeHook(6, (int32_t)used); }
#endif
            const uint32_t al = (uint32_t)al64;





            const bool dblOn = (!useHalo) && (!f16s) && (al64 <= halfP);
            if (!pfHit) {
            Duplicate(u.ppx, POISON, al);
            Duplicate(u.ppy, POISON, al);
            Duplicate(u.ppz, POISON, al);
            Duplicate(u.ppj, -1.0f, al);
            PipeBarrier<PIPE_ALL>();
            }
            LocalTensor<half> hPl = u.row32.template ReinterpretCast<half>();
            int32_t wr = 0;
            if (useHalo) {
                if (f16s) {
                    RadiusCsrPoolLoadH(u.ppx, hPl, b0 + sxOff, hstart, real);
                    RadiusCsrPoolLoadH(u.ppy, hPl, b0 + syOff, hstart, real);
                } else {
                DataCopyPad(u.ppx, gSX[(uint32_t)hstart], {1u, (uint32_t)(real * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.ppy, gSY[(uint32_t)hstart], {1u, (uint32_t)(real * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.ppj, gSJ[(uint32_t)hstart], {1u, (uint32_t)(real * 4), 0u, 0u, 0u}, padF);
            } else if (f16s) {









                const int32_t hcap2 = 4096;
                const int32_t CH = RadiusCsrUB<DD>::rampL;
                LocalTensor<uint32_t> p32 = u.row32.template ReinterpretCast<uint32_t>();
                LocalTensor<uint32_t> rE = u.rmp.template ReinterpretCast<uint32_t>();
                int32_t so[28]; int32_t dof[28];
                int32_t cst[28];
                for (int32_t s = 0; s < nsl; ++s) {
                    cst[s] = u.cOff.GetValue((uint32_t)sCell[s]);
                }
                int32_t s0 = 0, wrg = 0;
                while (s0 < nsl) {
                    int32_t s1 = s0, tot = 0;
                    while (s1 < nsl) {
                        const int32_t need = (sCnt[s1] + 7) & ~7;
                        if (s1 > s0 && (tot + need) > hcap2) { break; }
                        tot += need; ++s1;
                    }
                    {
                        int32_t acc = 0, w2 = wrg;
                        for (int32_t s = s0; s < s1; ++s) {
                            so[s - s0] = acc; dof[s - s0] = w2;
                            acc += (sCnt[s] + 7) & ~7;
                            w2  += (sCnt[s] + 7) & ~7;
                        }
                        wrg = w2;
                    }
                    for (int32_t s = s0; s < s1; ++s) {
                        DataCopy(p32[so[s - s0]], gXY[(uint32_t)cst[s]],
                                 (uint32_t)((sCnt[s] + 7) & ~7));
                    }
                    PipeBarrier<PIPE_ALL>();
                    for (int32_t s = s0; s < s1; ++s) {
                        const int32_t ccnt = sCnt[s];
                        const int32_t bulk = ccnt & ~7;
                        const int32_t sp0 = 2 * so[s - s0];
                        const int32_t dp0 = dof[s - s0];
                        for (int32_t t0 = 0; t0 < bulk; t0 += CH) {
                            const int32_t ch = ((bulk - t0) < CH) ? (bulk - t0) : CH;
                            Cast(u.ppz, hPl[sp0 + 2 * t0], RoundMode::CAST_NONE, (uint32_t)(2 * ch));
                            PipeBarrier<PIPE_V>();
                            Gather(u.ppx[dp0 + t0], u.ppz, rE, 0u, (uint32_t)ch);
                            Gather(u.ppy[dp0 + t0], u.ppz, rE, 4u, (uint32_t)ch);
                            PipeBarrier<PIPE_V>();
                        }
                        for (int32_t t = bulk; t < ccnt; ++t) {
                            const uint32_t wv = p32.GetValue((uint32_t)(so[s - s0] + t));
                            u.ppx.SetValue((uint32_t)(dp0 + t),
                                           RadiusHalf2Float((uint16_t)(wv & 0xFFFFu)));
                            u.ppy.SetValue((uint32_t)(dp0 + t),
                                           RadiusHalf2Float((uint16_t)(wv >> 16)));
                        }
                    }
                    PipeBarrier<PIPE_ALL>();
                    s0 = s1;
                }
                int32_t wrj = 0;
                for (int32_t s = 0; s < nsl; ++s) {
                    const int32_t ccnt = sCnt[s];
                    const int32_t cstart = cst[s];
                    DataCopyPad(u.ppj[wrj], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                    wrj += (ccnt + 7) & ~7;
                }
            } else {
            if (!pfHit) {
            for (int32_t s = 0; s < nsl; ++s) {
                const int32_t ccnt = sCnt[s];
                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);
                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                wr += (ccnt + 7) & ~7;
            }
            }
            }
            PipeBarrier<PIPE_ALL>();



            if (pfHit) {
                Adds(u.ppx, u.ppx[halfP], 0.0f, al);
                Adds(u.ppy, u.ppy[halfP], 0.0f, al);
                Adds(u.ppz, u.ppz[halfP], 0.0f, al);
                Adds(u.ppj, u.ppj[halfP], 0.0f, al);
                PipeBarrier<PIPE_V>();
            }
            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB<DD>::qblk ? (qn - qp) : RadiusCsrUB<DD>::qblk;
                const int32_t qbase = qLo + qp;
                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();










                if (qp == 0 && dblOn) {
                    pfC = -1;
                    const int32_t nc = c + 1;
                    if (nc < cE) {
                        const int32_t nLo = (int32_t)u.qOff.GetValue((uint32_t)nc);
                        const int32_t nHi = (int32_t)u.qOff.GetValue((uint32_t)(nc + 1));
                        const int32_t nql = (nLo > Q0i) ? nLo : Q0i;
                        const int32_t nqh = (nHi < Q1i) ? nHi : Q1i;
                        const int32_t nqn = nqh - nql;
                        if (nqn > 0) {
                            const int32_t nx = nc % gx, ny = (nc / gx) % gy, nz = (DD == 3) ? (nc / gxy) : 0;
                            int32_t pfc[27]; int32_t pfn[27];
                            int32_t pnsl = 0, pused = 0, preal = 0;
                            int32_t cd2[6];
                            RadiusCsrCut<DD>(u, padF, gQX, gQY, gQZ, gmn, cs, nx, ny, nz, a.r, nqn, nLo, cd2);
                            for (int32_t dz = cd2[4]; dz <= cd2[5]; ++dz) {
                                if (DD == 2 && dz != 0) { continue; }
                                const int32_t z0 = nz + dz;
                                if (z0 < 0 || z0 >= gz) { continue; }
                                for (int32_t dy = cd2[2]; dy <= cd2[3]; ++dy) {
                                    const int32_t y0 = ny + dy;
                                    if (y0 < 0 || y0 >= gy) { continue; }
                                    const int32_t xlo = (nx + cd2[0] > 0) ? (nx + cd2[0]) : 0;
                                    const int32_t xhi = (nx + cd2[1] < gx) ? (nx + cd2[1]) : (gx - 1);
                                    const int32_t cf0 = xlo + y0 * gx + z0 * gxy;
                                    int32_t rlen = 0, rnz = 0;
                                    for (int32_t x0 = xlo; x0 <= xhi; ++x0) {
                                        const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));
                                        if (c1 > 0) { rlen += c1; ++rnz; }
                                    }
                                    if (rnz <= 0) { continue; }
                                    pfc[pnsl] = cf0; pfn[pnsl] = rlen; ++pnsl;
                                    pused += (rlen + 7) & ~7;
                                    preal += rlen;
                                }
                            }
                            const int32_t pal = (pused + 63) & ~63;
                            const uint32_t slN = (uint32_t)halfP;
                            if (preal > 0 && pal <= halfP) {
                                Duplicate(u.ppx[slN], POISON, (uint32_t)pal);
                                Duplicate(u.ppy[slN], POISON, (uint32_t)pal);
                                Duplicate(u.ppz[slN], POISON, (uint32_t)pal);
                                Duplicate(u.ppj[slN], -1.0f, (uint32_t)pal);
                                PipeBarrier<PIPE_ALL>();
                                int32_t pwr = 0;
                                for (int32_t s = 0; s < pnsl; ++s) {
                                    const int32_t ccnt = pfn[s];
                                    const int32_t cstart = u.cOff.GetValue((uint32_t)pfc[s]);
                                    DataCopyPad(u.ppx[slN + (uint32_t)pwr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                                    DataCopyPad(u.ppy[slN + (uint32_t)pwr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                                    if (DD == 3) {
                                        DataCopyPad(u.ppz[slN + (uint32_t)pwr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                                    }
                                    DataCopyPad(u.ppj[slN + (uint32_t)pwr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                                    pwr += (ccnt + 7) & ~7;
                                }
                                pfC = nc;
                            }
                        }
                    }
                }








                const int32_t as = ((DD == 2) && FP16 && (al > 0u))
                                   ? (int32_t)((al + 255u) & ~255u)
                                   : ((al > 0u) ? (int32_t)al : 256);
                const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;
                int32_t TbB = laneB / (as > 0 ? as : 256);
                if (TbB > 16) { TbB = 16; }
                if (TbB < 1) { TbB = 1; }
                int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBo < 1) { rowBo = 1; }
                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;
                int32_t q = 0;
                while (q < qm) {
                    int32_t nb = qm - q;
                    if (nb > TbB) { nb = TbB; }
                    if (nb > rowBo) { nb = rowBo; }
                    if (nb < 1) { nb = 1; }
#ifdef RADIUS_PROBE
                    if (spOK) {
                        RadiusProbeHook(13, nb);
                        if (nb >= 8) { RadiusProbeHook(12, nb); }
                    }
#endif
                    const int32_t w = nb * as;
                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                        auto tgt = (d == 0) ? dB : tB;
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));
                            Adds(tgt[ts * as], src, -y, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tgt, tgt, tgt, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                    }
                    if (spOK && a.ignSame) {









                        if (a.r2 < 1.0e29f) {
                            int32_t pLane[16];
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                                const float qf = (float)qi2;
                                int32_t lo = 0, hi = real - 1, hit = -1;
                                while (lo <= hi) {
                                    const int32_t mid = (lo + hi) >> 1;
                                    const float pv = u.ppj.GetValue((uint32_t)mid);
                                    if (pv == qf) { hit = mid; break; }
                                    if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }
                                }
                                pLane[ts] = hit;
                            }
                            SetFlag<HardEvent::V_S>(0);
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); }
                            }
                            SetFlag<HardEvent::S_V>(0);
                            WaitFlag<HardEvent::S_V>(0);
                        } else {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                            Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tB, tB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Mins(tB, tB, 1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Adds(tB, tB, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Muls(tB, tB, -1.0e30f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Add(dB, dB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        }
                    }
                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    if (spOK) {
                        Duplicate(u.dd, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();
                        uint64_t nhv[16];
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                       true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]);
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
                        PipeBarrier<PIPE_ALL>();
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                            const int32_t nhx = (int32_t)nhv[tq];
                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                            const int32_t nc8 = (cnt + 7) & ~7;
                            if (nc8 > 0) {
                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                            }
                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
                    } else {
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    uint64_t nh = 0;
                    if (qsArm) {
                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 96u);
                        PipeBarrier<PIPE_V>();
                    }
                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                               true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    if (qsArm && (nhx > 0) && (nhx <= 96)) {
#ifdef RADIUS_PROBE
                        RadiusProbeHook(7, nhx);
#endif
                        const int32_t pad8 = (nhx + 7) & ~7;
                        cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                        const int32_t nc8 = (cnt + 7) & ~7;
                        LocalTensor<float> qkf = u.spB;
                        LocalTensor<int32_t> qpl = u.spB.template ReinterpretCast<int32_t>()[128];
                        Muls(qkf, u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad8);
                        PipeBarrier<PIPE_V>();
                        Duplicate(qkf[pad8], -1.0e30f, (uint32_t)(128 - pad8));
                        Cast(qpl, u.hits.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad8);
                        PipeBarrier<PIPE_V>();
                        Duplicate(qpl[pad8], (int32_t)-1, (uint32_t)(128 - pad8));
                        PipeBarrier<PIPE_V>();
                        const int32_t g0q = pad8 - nhx;
                        LocalTensor<float> qs3 = u.spA;
                        Sort32(qs3, qkf, qpl.template ReinterpretCast<uint32_t>(), 4);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<float> qm3 = u.spB[256];
                        uint16_t qcl[4] = {32u, 32u, 32u, 32u};
                        uint32_t qsn[4] = {0u, 0u, 0u, 0u};
                        MrgSortSrcList<float> qsl(qs3[0], qs3[64], qs3[128], qs3[192]);
                        MrgSort<float, false>(qm3, qsl, qcl, qsn, (uint16_t)15u, 1);
                        PipeBarrier<PIPE_V>();
                        Gather(rw, qm3.template ReinterpretCast<int32_t>(),
                               u.off8.template ReinterpretCast<uint32_t>(),
                               spPbase + (uint32_t)(8 * g0q), (uint32_t)nc8);
                        if ((nc8 > cnt) && (nhx > (int32_t)kk)) {
                            SetFlag<HardEvent::V_S>(0);
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t t = cnt; t < nc8; ++t) { rw.SetValue((uint32_t)t, (int32_t)-1); }
                        }
                    } else {
#ifdef RADIUS_PROBE
                    if (qsArm) { RadiusProbeHook(4, nhx); }
#endif
                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        if (cnt >= (int32_t)kk) {
                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                        } else {
                            int32_t p = cnt;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    }
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (!kW) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        if (kW && kScal) {
                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);
                        } else if (kW) {
                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                        } else {
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                    }
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                    q += nb;
                }
                PipeBarrier<PIPE_ALL>();
            }
        } else if (real > 0 && useHalo) {
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB<DD>::qblk ? (qn - qp) : RadiusCsrUB<DD>::qblk;
                const int32_t qbase = qLo + qp;
                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {
                    const float qx = u.qcb.GetValue((uint32_t)q);
                    const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB<DD>::qblk + q));
                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);
                    const int64_t slot = qi * kk;
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)kk8);
                    PipeBarrier<PIPE_ALL>();
                    int32_t cnt = 0;
                    for (int32_t t2 = 0; t2 < real && cnt < (int32_t)kk; ++t2) {
                        const uint32_t pp2 = (uint32_t)(hstart + t2);
                        const int32_t jj = (int32_t)pSJ[pp2];
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        const float dx = pSX[pp2] - qx, dy = pSY[pp2] - qy;
                        if (dx * dx + dy * dy <= a.r2) { u.row32.SetValue((uint32_t)cnt, jj); ++cnt; }
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (kW && kScal) {
                        RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);
                    } else if (kW) {
                        RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                        DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                    } else {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                }
                PipeBarrier<PIPE_ALL>();
            }
        } else if (real > 0) {
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB<DD>::qblk ? (qn - qp) : RadiusCsrUB<DD>::qblk;
                const int32_t qbase = qLo + qp;
                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {
                    const float qx = u.qcb.GetValue((uint32_t)q);
                    const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB<DD>::qblk + q));
                    const float qz = (DD == 3) ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB<DD>::qblk + q)) : 0.0f;
                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);
                    const int64_t slot = qi * kk;
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)kk8);
                    PipeBarrier<PIPE_ALL>();
                    int32_t cnt = 0;
                    for (int64_t j = 0; j < n && cnt < (int32_t)kk; ++j) {
                        if (a.ignSame && j == qi) { continue; }
                        float v0 = 0.0f, v1 = 0.0f, v2 = 0.0f;
                        RadiusLoadPoint<DD, FP16>(a.x, j, v0, v1, v2);
                        const float dx = v0 - qx, dy = v1 - qy;
                        float d2 = dx * dx + dy * dy;
                        if (DD == 3) { const float dz = v2 - qz; d2 += dz * dz; }
                        if (d2 <= a.r2) { u.row32.SetValue((uint32_t)cnt, (int32_t)j); ++cnt; }
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (kW && kScal) {
                        RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);
                    } else if (kW) {
                        RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                        DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                    } else {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                }
                PipeBarrier<PIPE_ALL>();
            }
        } else {
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB<DD>::qblk ? (qn - qp) : RadiusCsrUB<DD>::qblk;
                const int32_t qbase = qLo + qp;
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                int32_t rowBe = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBe < 1) { rowBe = 1; }
                for (int32_t t0 = 0; t0 < qm; t0 += rowBe) {
                    int32_t nb = qm - t0; if (nb > rowBe) { nb = rowBe; }
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    if (!kW) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t t = 0; t < nb; ++t) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(t0 + t));
                        if (kW && kScal) {
                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)t * kk8, kk);
                        } else if (kW) {
                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(t * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                        } else {
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                        pCN[(uint32_t)qi] = 0.0f;
                    }
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    syncAll();


    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    int32_t rowB = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
    if (rowB < 1) { rowB = 1; }
    if (rowB > 64) { rowB = 64; }

    if (kW && kScal) {

    } else if (kW) {
        rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }

        int32_t nwp = 1;
        {
            int32_t ga = rst, gb = 32;
            while (gb != 0) { const int32_t gt = ga % gb; ga = gb; gb = gt; }
            nwp = rst / (ga > 0 ? ga : 1);
        }
        int32_t pat[8]; pat[0] = 0; pat[1] = 0; pat[2] = 0; pat[3] = 0;
        pat[4] = 0; pat[5] = 0; pat[6] = 0; pat[7] = 0;
        for (int32_t p = 0; p < nwp * 32; ++p) {
            if ((p % rst) < (int32_t)kk) {
                pat[p >> 5] |= (int32_t)(1u << (uint32_t)(V352_LSB ? (p & 31) : (31 - (p & 31))));
            }
        }
        LocalTensor<int32_t> mw = u.msk.template ReinterpretCast<int32_t>();
        for (int32_t t = 0; t < ((rowB * rst + 31) >> 5); ++t) { mw.SetValue((uint32_t)t, pat[t % nwp]); }
        PipeBarrier<PIPE_ALL>();
        for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {
            int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],
                        {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u}, padI);
            PipeBarrier<PIPE_ALL>();
            uint64_t nh = 0;
            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,
                       u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(nb * rst), {1, 1, 0, 0}, nh);
            PipeBarrier<PIPE_V>();
            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,
                 (uint32_t)(nb * (int32_t)kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);
            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        PipeBarrier<PIPE_ALL>();
        syncAll();
    }


    const bool vecOut0 = (rowB * kk8 <= 2048);
    if (vecOut0) {
        LocalTensor<int32_t> rOff = u.ppj.template ReinterpretCast<int32_t>();
        for (int32_t s = 0; s < kk8; ++s) { u.ppx.SetValue((uint32_t)s, (float)s); }
        PipeBarrier<PIPE_ALL>();
        for (int32_t r2 = 1; r2 < rowB; ++r2) {
            Adds(u.ppx[(uint32_t)(r2 * kk8)], u.ppx[0u], 0.0f, (uint32_t)kk8);
        }
        for (int32_t r2 = 0; r2 < rowB; ++r2) {
            Duplicate(rOff[(uint32_t)(r2 * kk8)], (int32_t)(r2 * 4), (uint32_t)kk8);
        }
        const uint32_t rb8 = (uint32_t)((rowB + 7) & ~7);
        for (int32_t r2 = 0; r2 < (int32_t)rb8; ++r2) { u.raw.SetValue((uint32_t)r2, (float)r2); }
        PipeBarrier<PIPE_ALL>();
    }
    for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {
        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(3, (int32_t)nb);
#endif
        if (vecOut0) {
            const uint32_t totN = (uint32_t)(nb * kk8);
            LocalTensor<uint32_t> rOffU = u.ppj.template ReinterpretCast<uint32_t>();

            Gather(u.ppy, u.dd, rOffU, (uint32_t)(tb * 4), totN);

            const uint32_t nb8 = (uint32_t)((nb + 7) & ~7);
            Adds(u.ppz, u.raw, (float)(int32_t)(q0 + tb), nb8);
            PipeBarrier<PIPE_V>();
            Gather(u.tmp, u.ppz, rOffU, 0u, totN);
            PipeBarrier<PIPE_V>();

            Sub(u.ppy, u.ppx, u.ppy, totN);
            PipeBarrier<PIPE_V>();
            Adds(u.ppy, u.ppy, 1.0f, totN);
            PipeBarrier<PIPE_V>();
            Maxs(u.ppy, u.ppy, 0.0f, totN);
            PipeBarrier<PIPE_V>();
            Mins(u.ppy, u.ppy, 1.0f, totN);
            PipeBarrier<PIPE_V>();

            Adds(u.ppz, u.tmp, 1.0f, totN);
            PipeBarrier<PIPE_V>();
            Mul(u.ppy, u.ppy, u.ppz, totN);
            PipeBarrier<PIPE_V>();
            Sub(u.tmp, u.tmp, u.ppy, totN);
            PipeBarrier<PIPE_V>();
            Cast(u.row32, u.tmp, RoundMode::CAST_ROUND, totN);
            PipeBarrier<PIPE_V>();
        } else {
            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
            PipeBarrier<PIPE_V>();
            int32_t c2a[64]; int32_t cntAa[64];
            for (int32_t r2 = 0; r2 < nb; ++r2) {
                const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)(tb + r2)) + 0.5f);
                const int64_t qi = q0 + tb + r2;
                int32_t c2 = cnt; if (c2 > kk8) { c2 = kk8; }
                const int32_t cntA = (c2 + 7) & ~7;
                c2a[r2] = c2; cntAa[r2] = cntA;
                if (cntA > 0) { Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }
            }
            SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
            for (int32_t r2 = 0; r2 < nb; ++r2) {
                for (int32_t s = c2a[r2]; s < cntAa[r2]; ++s) {
                    u.row32.SetValue((uint32_t)(r2 * kk8 + s), (int32_t)-1);
                }
            }
            PipeBarrier<PIPE_ALL>();
        }
        if (kW && kScal) {
            for (int32_t r2 = 0; r2 < nb; ++r2) {
            RADIUS_ROWSCAL(a.o0, (q0 + tb + r2) * kk, u.row32, (int64_t)r2 * kk8, kk);
            }
        } else if (kW) {
            uint64_t nh = 0;
            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,
                       u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(nb * rst), {1, 1, 0, 0}, nh);
            PipeBarrier<PIPE_V>();
            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,
                 (uint32_t)(nb * (int32_t)kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);
            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});
        } else {
            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);
            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}

#ifdef RADIUS_CPU_SHIM
template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>(const RadiusCoreArgs &, RadiusCsrNoSync);
template bool RadiusGlobalCSR<2, true,  RadiusCsrNoSync>(const RadiusCoreArgs &, RadiusCsrNoSync);
template bool RadiusGlobalCSR<3, false, RadiusCsrNoSync>(const RadiusCoreArgs &, RadiusCsrNoSync);
template bool RadiusGlobalCSR<3, true,  RadiusCsrNoSync>(const RadiusCoreArgs &, RadiusCsrNoSync);
#endif
#endif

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
