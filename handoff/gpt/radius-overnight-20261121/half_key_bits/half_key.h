#pragma once
#include <stdint.h>

// Binary32 raw value. No conversion, floating multiply or target-specific API.
// On false, outputs are not consumed. Input r2 is baseline's stored rounded r².
inline bool radius_half_exponent(uint32_t bits, int32_t &e) {
    const uint32_t u = (bits >> 23) & 255u;
    if ((bits >> 31) || u == 0u || u == 255u) { return false; }
    const int32_t v = (int32_t)((u + 1u) >> 1) - 63;
    if (v > 63) { return false; }
    e = v;
    return true;
}

// Exact floor(x / 2^e), restricted to |x / 2^e| <= 2^20, e from above.
// In particular, negative nonzero subnormal values floor to -1; -0 floors to 0.
inline bool radius_half_key(uint32_t bits, int32_t e, int32_t &key) {
    if (e < -63 || e > 63) { return false; }
    const bool neg = (bits >> 31) != 0u;
    const uint32_t u = (bits >> 23) & 255u;
    const uint32_t f = bits & 0x007fffffu;
    if (u == 255u) { return false; }
    const int32_t p = (int32_t)u - 127 - e;
    if (u == 0u || p < 0) { key = neg && (u != 0u || f != 0u) ? -1 : 0; return true; }
    if (p > 20 || (p == 20 && f != 0u)) { return false; }
    const uint32_t m = f | 0x00800000u;
    const uint32_t discard = 23u - (uint32_t)p; // [3,23], no undefined shifts.
    const uint32_t integral = m >> discard;
    const bool fract = (m & ((1u << discard) - 1u)) != 0u;
    key = neg ? -(int32_t)integral - (int32_t)fract : (int32_t)integral;
    return true;
}

inline int32_t radius_full_cell(int32_t key) {
    // This helper is only for bounded keys above. C++ division truncates.
    return key >= 0 ? key / 2 : -((1 - key) / 2);
}
