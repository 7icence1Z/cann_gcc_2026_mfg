# -*- coding: utf-8 -*-
# =====================================================================
# [v1997 私有诊断 2] 逐级打印一条查询的 payload 链路：
#   off1i(候选字节偏移) -> cid(取出的 payload) -> cidc(压实后) -> sf(排序键) -> mdstI(排序结果) -> ob1(取回)
# 只在 qi == q0 的第一块（hp==0 / rof==0）打印，其余不动。
# 用法: python -B build/v1997_sort32/dbg1997.py
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
PKG = 'v1997-c6-sort32-anyk'
GXX = r'C:\mingw64\bin\g++.exe'
BN = 40

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF
SIM = ab.SIM

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

DBG = r'''
#define V1997_DUMP(TAG, P, N) do { \
    fprintf(stderr, "[DBG] %-6s", TAG); \
    for (int _i = 0; _i < (N); ++_i) { fprintf(stderr, " %d", (int)(P).GetValue((uint32_t)_i)); } \
    fprintf(stderr, "\n"); } while (0)
#define V1997_DUMPF(TAG, P, N) do { \
    fprintf(stderr, "[DBG] %-6s", TAG); \
    for (int _i = 0; _i < (N); ++_i) { fprintf(stderr, " %.0f", (P).GetValue((uint32_t)_i)); } \
    fprintf(stderr, "\n"); } while (0)
'''

a1 = """                Gather(cid, idP, off1u, 0u, (uint32_t)V1997_LANES);"""
b1 = a1 + """
                if (qi == q0 && base == 0) {
                    fprintf(stderr, "[DBG] ---- query qi=%d  qx=%.3f qy=%.3f  s0=%d l0=%d s1=%d l1=%d s2=%d l2=%d ltot=%d\\n",
                            (int)qi, qx, qy, s0, l0, s1, l1, s2, l2, ltot);
                    V1997_DUMP("off1i", off1i, 12);
                    V1997_DUMP("cid", cid, 12);
                    fprintf(stderr, "[DBG] idP[0..11] =");
                    for (int _i = 0; _i < 12; ++_i) { fprintf(stderr, " %d", (int)idP.GetValue((uint32_t)_i)); }
                    fprintf(stderr, "\\n");
                }"""

a2 = """            const int32_t h = hn;"""
b2 = a2 + """
            if (qi == q0) {
                fprintf(stderr, "[DBG] hp=%d hn=%d cidc[0..15] =", hp, hn);
                for (int _i = 0; _i < 16; ++_i) { fprintf(stderr, " %d", (int)cidc.GetValue((uint32_t)_i)); }
                fprintf(stderr, "\\n");
            }"""

a3 = """            // 取前 kk 个 payload（8 B 步长，高 4 B = 下标）"""
b3 = a3 + """
            if (qi == q0) {
                fprintf(stderr, "[DBG] pbase=%u  sf[0..15] =", pbase);
                for (int _i = 0; _i < 16; ++_i) { fprintf(stderr, " %.0f", sf.GetValue((uint32_t)_i)); }
                fprintf(stderr, "\\n[DBG] mdst=  ");
                for (int _i = 0; _i < 16; ++_i) { fprintf(stderr, " %d", (int)mdstI.GetValue((uint32_t)_i)); }
                fprintf(stderr, "\\n");
            }"""

a4 = """            Gather(ob1, mdstI, off8u, pbase, (uint32_t)kki);"""
b4 = a4 + """
            if (qi == q0) {
                fprintf(stderr, "[DBG] ob1=   ");
                for (int _i = 0; _i < 12; ++_i) { fprintf(stderr, " %d", (int)ob1.GetValue((uint32_t)_i)); }
                fprintf(stderr, "\\n[DBG] off8u= ");
                for (int _i = 0; _i < 12; ++_i) { fprintf(stderr, " %u", (unsigned)off8u.GetValue((uint32_t)_i)); }
                fprintf(stderr, "\\n");
            }"""

for old, new in ((a1, b1), (a2, b2), (a3, b3), (a4, b4)):
    assert ksrc.count(old) == 1, old[:40]
    ksrc = ksrc.replace(old, new)

kpath = os.path.join(OUTD, '_k_dbg.cpp')
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

with io.open(os.path.join(OUTD, 'shim1997.h'), encoding='utf-8') as f:
    shim = f.read()

tu = os.path.join(OUTD, '_tu_dbg.cpp')
parts = [SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n', DBG,
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{os.path.join(OUTD, "drv1997.cpp").replace(chr(92), "/")}"\n']
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))

exe = os.path.join(OUTD, '_dbg1997.exe')
cmd = [GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu,
       '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
       '-I', os.path.join(ROOT, 'tools'),
       '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
       '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')]
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout)
    print(p.stderr[:8000])
    raise SystemExit('编译失败')
print('COMPILE OK')

n, m, k, r = 8192, 3200, 7, 9.22
rng = np.random.default_rng((zlib.crc32(b'seedA') & 0xFFFF) + 17)
gx = ab.cloud(rng, n, 2)
gy = ab.cloud(rng, m, 2)
c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
cpath = os.path.join(OUTD, '_c_dbg.txt')
REF.dump_case(c, cpath)
opath = os.path.join(OUTD, '_o_dbg.txt')
p = subprocess.run([exe, cpath, opath, str(BN), '0', 'A', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print(p.stderr[:6000])
got = REF.load_out(opath)
exp = REF.golden(c, {'excl': 'attr'})
print('diff=%d rc=%d' % (int((got != exp).sum()), p.returncode))
