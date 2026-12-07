// ===== build/halfgate/shim_half.h =====
// 半精度算术扩展（新目录、新文件；`build/research/2dtile/shim2dt.h` 一个字节没动）。
// 用途：让本地门禁能编译/校验"候选筛查全程 fp16"的变体。冻结基座把 `half` 定义成
//   `struct half { uint16_t bits; };` 且明写"不做任何 half 算术" ⇒ 外面只能加**自由函数**：
//   本文件补 `operator+ - * > < ==` 与 IEEE-754 binary16 的 round-to-nearest-even 转换。
//
// 语义口径（必须与真机 `__fp16` 一致，否则门禁的 golden 一侧就是错的）：
//   ① `__fp16` 在 C++ 里的算术是"提升到 float 算、结果赋回时舍入一次"⇒ 本文件的每个 operator
//      都是 h2f → float 运算 → f2h(RNE)，一个运算恰好一次舍入；
//   ② h2f 复用基座的 `ShimHalfToFloat`（精确扩张，含次正规；FPGATE_FLUSH=1 时按 0，那是基座自己的
//      "最坏猜想"开关，本文件不覆盖它）；
//   ③ f2h 手写 RNE，含次正规/溢出到 inf/NaN 传播。
//   ④ 比较一律在 float 域做（精确，不引入舍入），与真机 `__fp16` 比较的提升语义相同。
//
// 被 `run_suite_half.py` 内联进 TU 时 `HALFGATE_SPLICED` 已定义 ⇒ 跳过对基座的 include。
#ifndef HALFGATE_SPLICED
#include "../research/2dtile/shim2dt.h"
#endif

namespace AscendC {   // 基座正文结束时会关掉自己的命名空间；本追加段必须重新进入，否则 ADL 找不到这些 operator

// float -> binary16，round-to-nearest-even。NaN -> qNaN（保留符号），上溢 -> inf，下溢 -> ±0。
static inline uint16_t HalfgateF2H(float f) {
    union { uint32_t u; float f; } cv;
    cv.f = f;
    const uint32_t u = cv.u;
    const uint16_t s = (uint16_t)((u >> 16) & 0x8000u);
    const uint32_t ef = (u >> 23) & 0xFFu;
    const uint32_t m = u & 0x7FFFFFu;
    if (ef == 0xFFu) {                                  // inf / nan
        if (m) { return (uint16_t)(s | 0x7E00u); }      // 静默化 NaN
        return (uint16_t)(s | 0x7C00u);
    }
    const int32_t e = (int32_t)ef - 127;
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }     // 上溢
    if (e < -24) { return (uint16_t)(s); }              // 远小于最小次正规 ⇒ ±0
    if (e < -14) {                                      // binary16 次正规
        const uint32_t shift = (uint32_t)(-e - 14) + 13u;
        const uint32_t mant = m | 0x800000u;
        uint32_t h16 = mant >> shift;
        const uint32_t rem = mant & ((1u << shift) - 1u);
        const uint32_t halfway = 1u << (shift - 1u);
        if (rem > halfway || (rem == halfway && (h16 & 1u))) { ++h16; }
        return (uint16_t)(s | (uint16_t)h16);
    }
    uint32_t h16 = ((uint32_t)(e + 15) << 10) | (m >> 13);
    const uint32_t rem = m & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (h16 & 1u))) { ++h16; }   // 进位可溢出到指数，正确
    return (uint16_t)(s | (uint16_t)h16);
}

static inline float HalfgateH2F(half a) { return ShimHalfToFloat(a.bits); }
static inline half  HalfgateF2Hv(float f) { half r; r.bits = HalfgateF2H(f); return r; }

inline half operator+(half a, half b) { return HalfgateF2Hv(HalfgateH2F(a) + HalfgateH2F(b)); }
inline half operator-(half a, half b) { return HalfgateF2Hv(HalfgateH2F(a) - HalfgateH2F(b)); }
inline half operator*(half a, half b) { return HalfgateF2Hv(HalfgateH2F(a) * HalfgateH2F(b)); }
inline bool operator>(half a, half b) { return HalfgateH2F(a) > HalfgateH2F(b); }
inline bool operator<(half a, half b) { return HalfgateH2F(a) < HalfgateH2F(b); }
inline bool operator==(half a, half b) { return HalfgateH2F(a) == HalfgateH2F(b); }

} // namespace AscendC
