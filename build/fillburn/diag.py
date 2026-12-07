# -*- coding: utf-8 -*-
"""一次性诊断：网格臂到底进没进、nfull 是多少。

在 twin kernel 的网格臂 chunk 末尾（burn 那一行）直接 fprintf 出来。仅本地 sim 可编译。
用法: python -X utf8 -B build/fillburn/diag.py [case名]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'tmp')
os.makedirs(OUTD, exist_ok=True)
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1619-fillburn', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_diag.txt')

CASE = ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 'f32', False, True, 4)
if len(sys.argv) > 1:
    CASE = {'fullk8': ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 'f32', False, True, 4),
            'c4': ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
            'n4097k64': ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 'f32', False, False, 400)}
    CASE = [v for k, v in CASE.items() if k == sys.argv[1]][0] if sys.argv[1] in ('fullk8', 'c4', 'n4097k64') else CASE

PROBE = [
    ('cells-entry', '    const int64_t cells = 128;',
     '    fprintf(stderr, "ARM cells\\n");\n    const int64_t cells = 128;'),
    ('grid-entry', '__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,',
     'static long long g_grid_enter = 0;\n__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'),
    ('grid-chunkburn', '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);',
     '        fprintf(stderr, "GRID nfull=%lld remain=%lld\\n", (long long)nfull, (long long)remain);\n'
     '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);'),
    ('gate-burn', '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);',
     '        fprintf(stderr, "GATE nfull=%lld remain=%lld\\n", (long long)nfull, (long long)remain);\n'
     '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);'),
]
# 第三条命中的是 fp32 门控臂（文件里更靠前），第四条才是网格臂 —— 按文件顺序替换
FIRST = [('GATE fp32', '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);'),
         ('GATE fp16', '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);'),
         ('GRID', '        uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);')]


def main():
    txt = io.open(PKG, encoding='utf-8', newline='').read()
    for i, (nm, old) in enumerate(FIRST):
        assert txt.count(old) >= 1
        txt = txt.replace(old, '        fprintf(stderr, "%s nfull=%%lld remain=%%lld\\n",'
                               ' (long long)nfull, (long long)remain);\n%s' % (nm, old), 1)
    # 进臂打点
    txt = txt.replace('__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,',
                      '__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,', 1)
    kp = os.path.join(OUTD, 'k_diag.cpp')
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(txt)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = ['// diag', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             ab.SIM.extract_core(kp), drv]
    tu = os.path.join(OUTD, '_tu_diag.cpp')
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_diag.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    name, n_, m_, d, k, r, dt, ign, same, half = CASE
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n_, m_, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    o = os.path.join(OUTD, 'diag.%s.txt' % name)
    rr, ee = ab.run(exe, c, o, 1)
    print('case=%s  (bn=1, m=%d k=%d r=%s half=%d)' % (name, m_, k, r, half))
    print(ee)
    return 0 if rr is not None else 1


sys.exit(main())
