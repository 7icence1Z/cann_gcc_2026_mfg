# -*- coding: utf-8 -*-
"""独立校验 v09 的 float32 -> float16 网格舍入（RNE）是否与 numpy 的 np.float16 一致。
只测规格化范围（1e-4 ~ 6e4），与 kernel 里实际出现的量级一致。
"""
import subprocess
from pathlib import Path
import numpy as np

src = r'''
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
'''
Path('build/roundhalf_test.cpp').write_text(src, encoding='utf-8')
exe = 'build/roundhalf_test.exe'
r = subprocess.run(['g++', '-O2', '-std=c++17', '-o', exe, 'build/roundhalf_test.cpp'],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr

rng = np.random.default_rng(20261116)
vals = rng.uniform(1e-4, 6e4, 4000).astype(np.float32)
vals = np.concatenate([vals, -vals, rng.uniform(0, 40, 2000).astype(np.float32)])
inp = ''.join(f'{float(v).hex()}\n' for v in vals)
r = subprocess.run([exe], input=inp, capture_output=True, text=True)
got = np.array([float.fromhex(t) for t in r.stdout.split()], dtype=np.float32)
want = vals.astype(np.float16).astype(np.float32)
bad = int((got != want).sum())
print(f'样本 {vals.size}，不一致 {bad}')
if bad:
    idx = np.nonzero(got != want)[0][:5]
    for i in idx:
        print('  ', vals[i], '->', got[i], 'want', want[i])
