// 自动生成：build/research/halfdecode/decode65536.py
#include <cstdint>
#include <cstdio>
#include <cstring>

static inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// ---- OLD：v325-multiplex 原样（含 while 循环） ----
static float HalfOld(uint16_t h) {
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

// ---- NEW：v327 采用版（次正规走 int->float * 2^-24，符号按位 OR 回去） ----
static float HalfNew(uint16_t h) {
    const uint32_t u = static_cast<uint32_t>(h);
    const uint32_t s = (u & 0x8000u) << 16;
    const uint32_t e = (u >> 10) & 0x1Fu;
    const uint32_t m = u & 0x3FFu;
    if (e == 0u) {
        union { float f; uint32_t u; } cv;
        cv.f = static_cast<float>(m) * 5.9604644775390625e-08f;   // m * 2^-24
        cv.u |= s;                                                 // 挂回符号位（m=0 ⇒ ±0）
        return cv.f;
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// ---- ALT：备选无分支版（幅值乘 ±1.0f） ----
static float HalfAlt(uint16_t h) {
    const uint32_t u = static_cast<uint32_t>(h);
    const uint32_t s = (u & 0x8000u) << 16;
    const uint32_t e = (u >> 10) & 0x1Fu;
    const uint32_t m = u & 0x3FFu;
    if (e == 0u) {
        const float mag = static_cast<float>(m) * 5.9604644775390625e-08f;  // m * 2^-24
        return mag * RadiusBitsToFloat(s | 0x3F800000u);                    // * (s ? -1 : +1)
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

static uint32_t Bits(float f) {
    uint32_t u;
    memcpy(&u, &f, 4);
    return u;
}

int main() {
    for (uint32_t h = 0; h < 65536u; ++h) {
        printf("%04x %08x %08x %08x\n", h, Bits(HalfOld((uint16_t)h)),
               Bits(HalfNew((uint16_t)h)), Bits(HalfAlt((uint16_t)h)));
    }
    return 0;
}
