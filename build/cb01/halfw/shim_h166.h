// =====================================================================================
// shim_h166.h —— v1606（half 原生 d2 链）专用桩**续写段**
//
// ⚠️ 这不是独立头文件：它必须被**拼在** build/research/2dtile/shim2dt.h 的正文**之后**，
//    因为它在 `namespace AscendC` 里用到了冻结桩的 `half` / `LocalTensor` / `ShimHalfToFloat`
//    / `ShimMaskBit` / `CMPMODE`。拼接由 build/cb01/halfw/suite_v1606.py 完成。
//    （冻结区纪律：shim2dt.h 一个字节都不许改，所以新语义一律走这个续写段。）
//
// 为什么需要三段新语义：
//   ① **half 的 `operator+` / `operator*`**：冻结桩的 `Adds/Muls/Add/Sub/Mul` 都是 `template<T>`
//      逐元素实现，对 `half` 会掉进"没有这个运算符"⇒ 必须有。语义按真机 fp16：
//      **一次运算 = 精确结果 + 一次 RNE 舍入到 half**（= numpy float16 的算术），
//      所以本桩与 build/cb01/halfw/v1606_pre.py 的 numpy 预演是同一套舍入，两条独立实现对拍。
//   ② **half 版 `CompareScalar`**：冻结桩只有 `const LocalTensor<float>&` 那一版。
//      掩码位序沿用 `ShimMaskBit`（LSB-first，v653-bitscan 真机确认）⇒ 与 float 版逐位同约定。
//   ③ **三个计数器**：half 臂是**新增**分支，七门全绿的"绿"不证明它跑过（AGENTS §9 ⑳ 两个实例）。
//      这里的 `g_h16_cmp` 只在 half 版 `CompareScalar` 里 ++ ⇒ **它 > 0 就等于"half 原生臂真的执行了"**；
//      `g_h16_add/g_h16_mul` 只被 half 的 `operator+/*` ++，而整个内核里**只有** half 原生 d2 链
//      会做 half 算术 ⇒ 两者也是"机制真的跑过、跑了多少 lane-op"的证人。
//      计数器在进程退出时打到 stderr（不用 PRINTF、不改输出文件）；suite 每个用例**一次进程** ⇒ 每例独立。
// =====================================================================================
namespace AscendC {

static long long g_h16_add = 0;     // half 加法 lane 次数（含 Adds / Add）
static long long g_h16_mul = 0;     // half 乘法 lane 次数（含 Mul）
static long long g_h16_cmp = 0;     // half 版 CompareScalar 调用次数（= half 原生臂执行的 (查询,块) 对数）
static long long g_h16_lane = 0;    // half 版 CompareScalar 累计 calCount（= Σal，用来核对 128 对齐）

// 真机 fp16 的 f32 → f16：精确值 + 单次 RNE（含次正规、inf、nan、±0）
inline uint16_t ShimH16FromFloat(float f) {
    union { float f; uint32_t u; } cv;
    cv.f = f;
    const uint32_t u = cv.u;
    const uint16_t s = (uint16_t)((u >> 16) & 0x8000u);
    const uint32_t eu = (u >> 23) & 0xFFu;
    const uint32_t m  = u & 0x7FFFFFu;
    if (eu == 0xFFu) { return (uint16_t)(s | 0x7C00u | (m ? 0x200u : 0u)); }   // inf / nan
    const int32_t e = (int32_t)eu - 127;
    if (eu == 0u) { return s; }                        // f32 的 0/次正规（|f| < 2^-126）⇒ half 的 ±0
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }    // 溢出 ⇒ inf
    if (e >= -14) {                                    // half 正规区：13 位尾数 + RNE
        const uint32_t keep = m >> 13;
        const uint32_t rest = m & 0x1FFFu;
        uint16_t bits = (uint16_t)(s | ((uint32_t)(e + 15) << 10) | keep);
        if (rest > 0x1000u || (rest == 0x1000u && (keep & 1u))) { bits = (uint16_t)(bits + 1u); }
        return bits;                                   // 进位到 0x7C00 = inf，正是 RNE 的正确结果
    }
    if (e < -30) { return s; }                         // 远小于 half 次正规 LSB/2 ⇒ ±0
    {   // half 次正规区：以 2^-24 为单位做 RNE
        const uint32_t mm = m | 0x800000u;             // 24 位有效数
        const uint32_t shift = (uint32_t)(-e - 1);
        const uint32_t drop = (1u << shift);
        uint32_t q = mm >> shift;
        const uint32_t rem = mm & (drop - 1u);
        const uint32_t hlf = drop >> 1;
        if (rem > hlf || (rem == hlf && (q & 1u))) { ++q; }
        return (uint16_t)(s | q);
    }
}

inline half ShimH16Round(float f) { half r; r.bits = ShimH16FromFloat(f); return r; }

// ① half 算术（真机 fp16：精确运算 + 单次 RNE）
inline half operator+(half a, half b) {
    ++g_h16_add;
    return ShimH16Round(ShimHalfToFloat(a.bits) + ShimHalfToFloat(b.bits));
}
inline half operator*(half a, half b) {
    ++g_h16_mul;
    return ShimH16Round(ShimHalfToFloat(a.bits) * ShimHalfToFloat(b.bits));
}

// ② half 版 CompareScalar（掩码位序与 float 版逐位同约定：ShimMaskBit = LSB-first）
inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<half> &src, half scalar,
                          CMPMODE m, uint32_t calCount) {
    ++g_n_vec; ++g_h16_cmp; g_h16_lane += (long long)calCount;
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    const float sc = ShimHalfToFloat(scalar.bits);
    for (uint32_t i = 0; i < calCount; ++i) {
        const float a = ShimHalfToFloat(src.p[i].bits);     // fp16 → fp32 无损（官方 Cast.html 同口径）
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  sc); break;
            case CMPMODE::LE: r = (a <= sc); break;
            case CMPMODE::GT: r = (a >  sc); break;
            case CMPMODE::GE: r = (a >= sc); break;
            case CMPMODE::EQ: r = (a == sc); break;
            case CMPMODE::NE: r = (a != sc); break;
            default:          r = false;     break;
        }
        if (r) { w32[i >> 5] |= (1u << ShimMaskBit(i)); }
    }
}

// ③ 进程退出时把计数打到 stderr（suite 抓走；不影响输出文件、不进真机）
struct ShimH16Dump {
    ~ShimH16Dump() {
        fprintf(stderr, "[H16] add=%lld mul=%lld cmp=%lld lane=%lld\n",
                g_h16_add, g_h16_mul, g_h16_cmp, g_h16_lane);
    }
};
static ShimH16Dump g_h16_dump;

}   // namespace AscendC
