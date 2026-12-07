// [v2541-c1forge] 站点①的**主机语法 + 位等价**自检（不是设备实测、不是性能证据）。
// 直接剪贴 op_kernel/radius.cpp L6094-L6136 的原文，只把 `__gm__` 定义成空宏。
#include <cstdint>
#include <cstring>
#include <cstdio>
#define __gm__

struct RadiusTilingData {
    uint32_t n, m, d, k, bx, by, isFp16, ignoreSame;
    float r2, r;
    uint32_t spin, qblk;
};

static void fetch(uint8_t *tiling, RadiusTilingData &o) {
    uint32_t tvN, tvM, tvD, tvK, tvBx, tvBy, tvFp16, tvIgn, tvSpin, tvQblk;
    float tvR2, tvR;
        if ((((uint64_t)(uintptr_t)tiling) & 7u) != 0u) {
            const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);
            tvN    = tg[0];
            tvM    = tg[1];
            tvD    = tg[2];
            tvK    = tg[3];
            tvBx   = tg[4];
            tvBy   = tg[5];
            tvFp16 = tg[6];
            tvIgn  = tg[7];
            union { uint32_t u; float f; } cvR2;
            cvR2.u = tg[8];
            tvR2   = cvR2.f;
            union { uint32_t u; float f; } cvR;
            cvR.u  = tg[9];
            tvR    = cvR.f;
            tvSpin = tg[10];
            tvQblk = tg[11];
        } else {
            const __gm__ int64_t *tg8 = reinterpret_cast<__gm__ int64_t *>(tiling);
            const uint64_t w0 = (uint64_t)tg8[0];   // 槽 0(n) | 槽 1(m)
            const uint64_t w1 = (uint64_t)tg8[1];   // 槽 2(d) | 槽 3(k)
            const uint64_t w2 = (uint64_t)tg8[2];   // 槽 4(bx) | 槽 5(by)
            const uint64_t w3 = (uint64_t)tg8[3];   // 槽 6(isFp16) | 槽 7(ignoreSame)
            const uint64_t w4 = (uint64_t)tg8[4];   // 槽 8(r2) | 槽 9(r)
            const uint64_t w5 = (uint64_t)tg8[5];   // 槽 10(spin) | 槽 11(qblk)
            tvN    = (uint32_t)(w0 & 0xFFFFFFFFULL);
            tvM    = (uint32_t)((w0 >> 32) & 0xFFFFFFFFULL);
            tvD    = (uint32_t)(w1 & 0xFFFFFFFFULL);
            tvK    = (uint32_t)((w1 >> 32) & 0xFFFFFFFFULL);
            tvBx   = (uint32_t)(w2 & 0xFFFFFFFFULL);
            tvBy   = (uint32_t)((w2 >> 32) & 0xFFFFFFFFULL);
            tvFp16 = (uint32_t)(w3 & 0xFFFFFFFFULL);
            tvIgn  = (uint32_t)((w3 >> 32) & 0xFFFFFFFFULL);
            union { uint32_t u; float f; } cvR2;
            cvR2.u = (uint32_t)(w4 & 0xFFFFFFFFULL);
            tvR2   = cvR2.f;
            union { uint32_t u; float f; } cvR;
            cvR.u  = (uint32_t)((w4 >> 32) & 0xFFFFFFFFULL);
            tvR    = cvR.f;
            tvSpin = (uint32_t)(w5 & 0xFFFFFFFFULL);
            tvQblk = (uint32_t)((w5 >> 32) & 0xFFFFFFFFULL);
        }
    o.n = tvN; o.m = tvM; o.d = tvD; o.k = tvK; o.bx = tvBx; o.by = tvBy;
    o.isFp16 = tvFp16; o.ignoreSame = tvIgn; o.r2 = tvR2; o.r = tvR;
    o.spin = tvSpin; o.qblk = tvQblk;
}

int main() {
    alignas(64) uint8_t buf[128];
    int n8 = 0, n4 = 0;
    for (int it = 0; it < 20000; ++it) {
        RadiusTilingData ref;
        memset(&ref, 0, sizeof(ref));
        ref.n = (uint32_t)(it * 2654435761u);
        ref.m = (uint32_t)(it * 40503u + 7u);
        ref.d = 2u + (uint32_t)(it % 2u);
        ref.k = (uint32_t)(it % 65u) + 1u;
        ref.bx = (uint32_t)(it % 5u);
        ref.by = (uint32_t)(it % 3u);
        ref.isFp16 = (uint32_t)(it % 2u);
        ref.ignoreSame = (uint32_t)((it >> 1) % 2u);
        {   // r2 / r 取**任意位型**（含 +-0 / denormal / inf / NaN 的位型），只要求逐位相同
            uint32_t r2b = (uint32_t)(it * 2246822519u);
            uint32_t rb = (uint32_t)(it * 3266489917u + 11u);
            memcpy(&ref.r2, &r2b, 4);
            memcpy(&ref.r, &rb, 4);
        }
        ref.spin = (uint32_t)(it % 7u);
        ref.qblk = (uint32_t)(it % 9u);
        for (int off = 0; off <= 4; off += 4) {
            memset(buf, 0x5A, sizeof(buf));
            memcpy(buf + off, &ref, sizeof(ref));
            RadiusTilingData got;
            memset(&got, 0, sizeof(got));
            fetch(buf + off, got);
            if (memcmp(&got, &ref, sizeof(ref)) != 0) {
                printf("FAIL it=%d off=%d 十二个槽位没有逐位相同\n", it, off);
                return 1;
            }
            if (off == 0) { ++n8; } else { ++n4; }
        }
    }
    if (((uint64_t)(uintptr_t)(buf + 0) & 7u) != 0u) {
        printf("FAIL 基准不是 8 B 对齐\n");
        return 1;
    }
    if (((uint64_t)(uintptr_t)(buf + 4) & 7u) != 4u) {
        printf("FAIL 非对齐基准不是 4 mod 8\n");
        return 1;
    }
    printf("OK %d 次 8 B 路 + %d 次 4 B 路，十二槽位全部逐位相同\n", n8, n4);
    return 0;
}
