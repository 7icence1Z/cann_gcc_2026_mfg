# -*- coding: utf-8 -*-
# [v1994 临时诊断] 在 RadiusUbDirect 的**每一道 fail-closed 闸**后打计数器，
#   一次运行就能读出"它到底卡在哪道门"。用完即弃，不进 NOTES 的正式证据。
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1994-all8-c8-c6tb4'
GXX = r'C:\mingw64\bin\g++.exe'
spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab); REF = ab.REF
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

# 阶梯：每道闸后 +1（探针只在本 TU 里记账）
LAD = [
    ('if (DD != 2) { return false; }', 'L1_dd'),
    ('if (FP16) { return false; }', 'L2_fp16'),
    ('if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }', 'L3_xal'),
    ('if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||\n        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }', 'L4_oal'),
    ('if (a.seg || a.bx != 1 || a.by != 1) { return false; }', 'L5_seg'),
    ('if (a.ignSame) { return false; }', 'L6_ign'),
    ('if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }', 'L7_r'),
    ('if (n < 512 || n > 8192) { return false; }', 'L8_n'),
    ('if (kk <= 0 || kk > 32) { return false; }', 'L9_k'),
    ('if (a0 == 0 && b0 == 0) { return true; }', 'L10_seam'),
    ('if ((kk & 7) == 0) { return false; }', 'L11_k8'),
    ('if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }', 'L12_bn'),
    ('if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }', 'L13_work'),
    ('if (q1 <= q0) { return true; }', 'L14_empty'),
]
for i, (old, tag) in enumerate(LAD):
    assert ksrc.count(old) == 1, (tag, ksrc.count(old))
    ksrc = ksrc.replace(old, old + '\n    g_gl[%d] += 1;' % (i + 1))
ksrc = ksrc.replace('    if (DD != 2) { return false; }', '    g_gl[0] += 1;\n    if (DD != 2) { return false; }', 1)
# nq 之后（进臂成功）
ksrc = ksrc.replace('if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;',
                    'if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;\n    g_gl[15] += 1;', 1)
# 批量单元 / 命中
ksrc = ksrc.replace('for (int64_t qb = 0; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];',
                    'for (int64_t qb = 0; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];\n            g_gl[16] += 1;', 1)
ksrc = ksrc.replace('fastMask |= (bmask << (uint32_t)qb);',
                    'fastMask |= (bmask << (uint32_t)qb);\n            g_gl[17] += (long long)__builtin_popcount(bmask);', 1)
ksrc = ksrc.replace('if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n            const int64_t qi = qg + qq;',
                    'if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n            const int64_t qi = qg + qq;\n            g_gl[18] += 1;', 1)

kpath = os.path.join(OUTD, '_k_%s_gate.cpp' % PKG)
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)
DUMP = r'''
struct GLDump { ~GLDump() {
    static const char *nm[19] = {"enter","L1_dd","L2_fp16","L3_xal","L4_oal","L5_seg","L6_ign","L7_r","L8_n",
        "L9_k","L10_seam","L11_k8","L12_bn","L13_work","L14_empty","INARM","BATCH","HIT","ONE"};
    fprintf(stderr, "[GL]");
    for (int i = 0; i < 19; ++i) { fprintf(stderr, " %s=%lld", nm[i], g_gl[i]); }
    fprintf(stderr, " gmsk=%lld vec=%lld\n", (long long)g_n_gmsk, (long long)g_n_vec);
} }; static GLDump g_gld;
'''
drv = os.path.join(DRV_DIR, 'drv1978.cpp')
tu = os.path.join(OUTD, '_tu_%s_gate.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_gl[19];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n', f'#include "{drv.replace(chr(92), "/")}"\n', DUMP]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_gate_%s.exe' % PKG)
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu, '-I', os.path.join(DRV_DIR, 'inc'),
                    '-I', os.path.join(ROOT, 'tools'), '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout, p.stderr); sys.exit(1)
print('COMPILE OK')
CASES = [('g-k7-m333', 4097, 333, 2, 7, 0.50),
         ('g-k15-m500', 5000, 500, 2, 15, 0.45)]
for (name, n, m, d, k, r) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    _, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=seed, same=False, half=10)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name); opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', '0', 'A', '0'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    got = REF.load_out(opath); exp = REF.golden(c, {'excl': 'attr'})
    print('  %-10s diff=%d rc=%d' % (name, int((got != exp).sum()), p.returncode))
    for ln in p.stderr.splitlines():
        if ln.startswith('[GL]'):
            print('     ' + ln.strip())
