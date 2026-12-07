# -*- coding: utf-8 -*-
# [v2541-c1forge] 生成站点①的主机自检 TU：直接剪贴 op_kernel/radius.cpp L6094-L6136 的原文。
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2541-c1forge')
OUT = os.path.join(ROOT, 'build', 'c1forge2541', 'site1_hostcheck.cpp')

L = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'),
            encoding='utf-8', newline='').read().split('\n')
BLK = '\n'.join(L[6093:6136])
assert BLK.strip().startswith('if ((((uint64_t)(uintptr_t)tiling) & 7u) != 0u) {'), BLK[:90]
assert BLK.rstrip().endswith('}'), BLK[-50:]

HDR = r'''// [v2541-c1forge] 站点①的**主机语法 + 位等价**自检（不是设备实测、不是性能证据）。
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
'''

FTR = r'''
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
'''

with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    f.write(HDR + BLK + FTR)
print('written', OUT, 'block lines =', BLK.count('\n') + 1)
