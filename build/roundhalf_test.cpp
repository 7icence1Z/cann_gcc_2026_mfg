
#include <cstdio>
#include <cstdint>
union FC { float f; uint32_t u; };
static inline uint32_t f2b(float f) { FC c; c.f = f; return c.u; }
static inline float b2f(uint32_t u) { FC c; c.u = u; return c.f; }
static inline float RoundHalf(float v) {
    uint32_t b = f2b(v);
    uint32_t sign = b & 0x80000000u;
    int32_t exp = (int32_t)((b >> 23) & 0xFFu);
    uint32_t man = b & 0x7FFFFFu;
    if (exp == 0xFF) { return v; }
    if (exp == 0) { return b2f(sign); }
    uint32_t keep = man >> 13;
    uint32_t rest = man & 0x1FFFu;
    if (rest > 0x1000u || (rest == 0x1000u && (keep & 1u) != 0u)) {
        ++keep;
        if (keep == 0x400u) { keep = 0u; ++exp; }
    }
    if (exp >= 0xFF) { return b2f(sign | 0x7F800000u); }
    if (exp <= 113) { return b2f(sign); }
    return b2f(sign | ((uint32_t)exp << 23) | (keep << 13));
}
int main() {
    float v;
    while (scanf("%a", &v) == 1) { printf("%a\n", RoundHalf(v)); }
    return 0;
}
