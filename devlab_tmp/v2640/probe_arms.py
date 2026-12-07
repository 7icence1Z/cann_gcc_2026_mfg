# -*- coding: utf-8 -*-
"""Arm-entry probe for the merged package (adapted from build/v2609_armprobe.py).

Counts entries of CSR / GridScan / Tile4 / cells / UbDirect and reports suite csrok.
Purpose: check whether v2609's r<=0.75h guard blocks the CSR arm for c5-shaped inputs
(n=60000, m=5120, D=3, fp16, half=400 => r=40 is judge 0.1, r=800 is judge 2.0).
"""
import importlib.util
import os
import shutil
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')

SRC, PKG = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location('rs2202', SUITE)
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

tmp = os.path.join(HERE, '_simroot_arm')
dst = os.path.join(tmp, 'ops', 'radius', PKG)
if os.path.isdir(tmp):
    shutil.rmtree(tmp)
shutil.copytree(SRC, dst)
OUTD = os.path.join(tmp, '_out')
os.makedirs(OUTD, exist_ok=True)
rs.ROOT = tmp
rs.OUTD = OUTD
rs.ab.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DECL = ('static long long g_arm_csr = 0, g_arm_grid = 0, g_arm_t4 = 0, g_arm_cells = 0, g_arm_ubd = 0;\n'
        'static void __attribute__((destructor)) g_arm_rep(void) {\n'
        '    fprintf(stderr, "ARM csr=%lld grid=%lld t4=%lld cells=%lld ubd=%lld\\n",\n'
        '            g_arm_csr, g_arm_grid, g_arm_t4, g_arm_cells, g_arm_ubd);\n'
        '}\n')

INJ = [
    ('    if (a.seg || a.bn != 40) { return false; }\n'
     '    if (a.bid < 0 || a.bid >= 40) { return false; }', 'csr'),
    ('    // ===== [v431 · 本包唯一变量] NB 按形状派发（cfg = c6 专用）', 'grid'),
    ('    if constexpr (DD != 2) {\n        return false;   // D=3 一格不碰', 't4'),
    ('    const int64_t slots=a.m*a.k;', 'cells'),
    ('    if constexpr (DD != 2 || FP16) { return false; } else {', 'ubd'),
]

rs.INJ[0:0] = [('struct RadiusCoreArgs {', DECL + 'struct RadiusCoreArgs {')]
rs.INJ.extend([(old, '__atomic_fetch_add(&g_arm_%s, 1, __ATOMIC_RELAXED);\n%s' % (nm, old))
               for old, nm in INJ])
exe, cdt = rs.build_exe(PKG, '_v2640arm')
print('[armprobe] %s compile OK %.2f s' % (PKG, cdt))

CASES = [
    ('c5-n60k-r010',  60000, 5120, 3, 64,   0.1, 'f16', 400),
    ('c5-n60k-r0126', 60000, 5120, 3, 64,   0.126, 'f16', 400),
    ('c5-n60k-r200',  60000, 5120, 3, 64,   2.0, 'f16', 400),
    ('c5-n60k-sparse', 60000, 5120, 3, 64,   6.0, 'f16', 400),
    ('c4-n20k-r015',  20480, 7585, 2, 64,   0.1, 'f32', 400),
    ('c4-n20k-r010',  20480, 7585, 2, 64,   2.0, 'f32', 400),
    ('c3-n16k-r2',    16384, 1500, 2, 64,   2.0, 'f16', 400),
    ('c3-n16k-r20',   16384, 1500, 2, 64,  20.0, 'f16', 400),
]

print('%-18s b%-2s %-5s %-34s %s' % ('case', '', '', 'arms', 'csrok'))
bad = 0
for name, n, m, d, k, r, dt, half in CASES:
    case = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=half)
    c = case[1]
    out = os.path.join(OUTD, '%s_%s.txt' % (PKG, name))
    raw, err = ab.run(exe, c, out, 40)
    if raw is None:
        print('%-18s CRASH %s' % (name, (err or '')[-160:]))
        bad += 1
        continue
    ok, msg, det = rs.cmp_gold(raw, c)
    st = rs.parse_all(err)
    arm = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('ARM '):
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    arm[kv[0]] = int(kv[1])
    desc = ' '.join('%s=%d' % (kk, arm.get(kk, 0)) for kk in ('csr', 'grid', 't4', 'cells', 'ubd'))
    print('%-18s b40 %-5s %-34s csrok=%d' % (name, 'PASS' if ok else 'FAIL', desc, st.get('csrok', -1)))
    if not ok:
        bad += 1
        print('   ', det[:300])
print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
