# -*- coding: utf-8 -*-
"""c3 split：把 `v2464-c3split`（= `v2335-us4-fma` + 只在 `RADIUS_SPLIT_PROBE` 下编入的计数）
在本地 TU 里跑判题拓扑 `bn=40`，数出「每查询实际扫了几个点块」的分布与每查询标量 op 数。

只读 `ops/radius/v2464-c3split`，不碰任何既有包；不建 GM scratch（hook 写静态数组）。
用法: python -B -X utf8 build/uslean2/c3split_probe.py [--only=名字子串] [--bn=40]
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2464-c3split'
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_c3split')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# ===== 探针 TU 内的 hook：128 槽，count + sum + max =====
PROBE = r'''
#include <cstdio>
static long long g_ph[128];
static long long g_phw[128];
static long long g_phmax[128];
static inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 128) { return; }
    g_ph[id] += 1;
    g_phw[id] += (long long)v;
    if ((long long)v > g_phmax[id]) { g_phmax[id] = (long long)v; }
}
struct PhDump {
    ~PhDump() {
        std::fprintf(stderr, "PH ");
        for (int i = 0; i < 128; ++i) {
            if (g_ph[i]) { std::fprintf(stderr, "%d:c%lld/s%lld/m%lld ", i, g_ph[i], g_phw[i], g_phmax[i]); }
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
        '// 自动生成（build/uslean2/c3split_probe.py） %s RADIUS_SPLIT_PROBE' % PKG,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', PROBE,
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_SPLIT_PROBE 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    os.makedirs(OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % PKG)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-DRADIUS_SPLIT_PROBE',
                        '-o', exe, tu], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '')[-3000:] + (p.stderr or '')[-6000:])
        raise SystemExit('编译失败')
    return exe


# 判题形状（n 有 v534 分箱；m(c3)=346 由 lead 的 v2337 尺；k=32 出自题面 L279 默认值）
CASES = [
    # name          n      m    D  k    r    dtype  half
    ('c3',       16540,  346,  2, 32, 1.00, 'f16',  400),
    ('c3dense',  16540,  346,  2, 32, 2.00, 'f16',  400),
    ('c3k64',    16540,  346,  2, 64, 1.00, 'f16',  400),
    ('c4',       20480, 7585,  2, 64, 1.00, 'f32',  400),
    ('c5',       61440, 5100,  3, 64, 1.00, 'f16',  400),
    ('c6',        1960, 1000,  2, 32, 1.00, 'f32',  400),
]


def main(argv):
    only = None
    bn = 40
    for a in argv[1:]:
        if a.startswith('--only='):
            only = a.split('=', 1)[1]
        elif a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
    exe = compose()
    print('  编译 OK:', exe)
    for nm, n, m, d, k, r, dt, hf in CASES:
        if only and only not in nm:
            continue
        seed = (zlib.crc32(('c3split-' + nm).encode()) & 0xFFFF) + 7
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=hf)
        outp = os.path.join(OUTD, 'out_%s.bin' % nm)
        raw, err = ab.run(exe, c, outp, bn)
        ph = {}
        ctr = ''
        for ln in (err or '').split('\n'):
            if ln.startswith('PH '):
                for tok in ln.strip().split()[1:]:
                    i, rest = tok.split(':')
                    cc = rest.split('/')
                    ph[int(i)] = (int(cc[0][1:]), int(cc[1][1:]), int(cc[2][1:]))
            elif ln.startswith('ST3'):
                ctr = ln.strip()
        yield nm, (n, m, d, k, r, dt), bn, raw is not None, ph, ctr


if __name__ == '__main__':
    for nm, shape, bn, ok, ph, ctr in main(sys.argv):
        print('\n=== %s  n=%d m=%d D=%d k=%d r=%.2f %s  bn=%d  run=%s' %
              ((nm,) + shape + (bn, 'OK' if ok else 'CRASH')))
        print('  ' + ctr)
        print('  PH: ' + ' '.join('%d:c%d/s%d/m%d' % (i, ph[i][0], ph[i][1], ph[i][2])
                                  for i in sorted(ph)))
