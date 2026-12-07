# -*- coding: utf-8 -*-
"""csrgap2 交叉校验：把 v2335 真核在 `-DRADIUS_PROBE` 下编进本地 TU，
用核内既有探针直接数出「每查询邻域池点数」（hook 11 = 每格 qn / 23 = used/8 / 22 = nsl）。
不修改任何已有包：只在 build/ 下拼一个新 TU。"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v2335-us4-fma'
N, M, KK, R, HALF = 20480, 7585, 64, 0.126, 400
BN = 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_csrgap2')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')

PROBE = r'''
#include <cstdio>
static long long g_ph[64];
static long long g_phw[64];
static long long g_phmax[64];
static int g_lastqn = 0;
static inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 64) { return; }
    g_ph[id] += 1;
    if (id == 11) { g_lastqn = v; g_phw[11] += v; }
    if (id == 23) { g_phw[23] += (long long)v * 8 * (long long)g_lastqn; }
    if (id >= 0) { if (v > g_phmax[id]) { g_phmax[id] = v; } }
}
struct PhDump {
    ~PhDump() {
        std::fprintf(stderr, "PH11_sum=%lld PH11_cnt=%lld PH23_lanes8=%lld",
                     g_phw[11], g_ph[11], g_phw[23]);
        for (int i = 0; i < 40; ++i) {
            if (g_ph[i]) { std::fprintf(stderr, " [%d]=%lld/%lld", i, g_ph[i], g_phmax[i]); }
        }
        std::fprintf(stderr, "\n");
    }
} g_phd;
'''


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    parts = [
        '// 自动生成（build/csrgap2_probe.py） %s bn=%d RADIUS_PROBE' % (PKG, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', PROBE,
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % PKG)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-DRADIUS_PROBE',
                        '-o', exe, tu], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '')[-4000:] + (p.stderr or '')[-4000:])
        raise SystemExit('编译失败')
    print('  编译 OK:', exe)
    return exe


exe = compose()
seed = (zlib.crc32(b'csrgap2-c4like') & 0xFFFF) + 7
_nm, c = ab.case_of('csrgap2-c4like', N, M, 2, KK, R, ign=False, dtype='f32',
                    seed=seed, same=False, half=HALF)
outp = os.path.join(OUTD, 'out.bin')
raw, err = ab.run(exe, c, outp, BN)
print('  run:', 'CRASH' if raw is None else 'OK', ' bn=%d' % BN)
for ln in (err or '').split('\n'):
    if ln.startswith('PH'):
        print('  ' + ln.strip())
if raw is None:
    print('  stderr:', err[-500:])
    sys.exit(1)
