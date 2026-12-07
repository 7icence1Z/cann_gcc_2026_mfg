# -*- coding: utf-8 -*-
"""[v1032] 诊断：临时包加 stderr 打印，验证 ① 新臂真的进了 ② 没有走 fallback
③ Σnq == m（格间划分不重不漏）④ 每格行数/段用量。跑完删 scratch。"""
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1032-cellgroup')
PKG = 'v1032dbgx-scratch'
DST = os.path.join(ROOT, 'ops', 'radius', PKG)
CASE = sys.argv[1] if len(sys.argv) > 1 else 'cells-c4like-k64'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 40

CASES = {
    'cells-c4like-k64': (20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
    'cells-c4like-d3-k32': (20000, 6000, 3, 32, 6.0, 'f32', False, False, 400),
    'cells-c5like-f16-k64': (61440, 5100, 3, 64, 6.0, 'f16', False, False, 400),
    'cells-c5like-f16-d2': (61440, 5100, 2, 32, 6.0, 'f16', False, False, 400),
    'cells-ign-k16': (20000, 20000, 2, 16, 6.0, 'f32', True, True, 400),
}

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
K = os.path.join(DST, 'op_kernel', 'radius.cpp')
txt = io.open(K, encoding='utf-8', newline='').read()


def put(anchor, extra):
    global txt
    assert txt.count(anchor) == 1, (anchor[:50], txt.count(anchor))
    txt = txt.replace(anchor, anchor + extra, 1)


put('    if (nOwn>=2 && a.m<=8192) {\n',
    '        fprintf(stderr,"NEW nOwn=%d m=%lld n=%lld\\n", nOwn, (long long)a.m, (long long)a.n);\n')
put('            if (at + (int)count > (c+1)*cap) { return false; }',
    '')
txt = txt.replace('            if (at + (int)count > (c+1)*cap) { return false; }',
                  '            if (at + (int)count > (c+1)*cap) { fprintf(stderr,"OVF st=%d c=%d at=%d cnt=%d cap=%d\\n",'
                  ' st, c, at, (int)count, cap); return false; }', 1)
put('        if (ok) { PipeBarrier<PIPE_ALL>(); return true; }\n',
    '')
txt = txt.replace('        if (ok) { PipeBarrier<PIPE_ALL>(); return true; }',
                  '        fprintf(stderr,"OKORNOT ok=%d\\n", ok ? 1 : 0);\n'
                  '        if (ok) { PipeBarrier<PIPE_ALL>(); return true; }', 1)
put('                for (int first=c*cap; first<endc; first+=512) {\n',
    '                    fprintf(stderr,"CELL c=%d st=%d n=%d seg=%d\\n", c, c*cap, cbase[c], cap);\n')
put('    float lo[3]={}, hi[3]={};\n',
    '    fprintf(stderr,"GRP first=%d nq=%d\\n", first, nq);\n')
txt = txt.replace('#include "radius_tiling.h"', '#include <cstdio>\n#include "radius_tiling.h"', 1)
print('  [marker] NEW=%d OVF=%d OKORNOT=%d CELL=%d GRP=%d'
      % (txt.count('NEW nOwn='), txt.count('OVF st='), txt.count('OKORNOT'), txt.count('CELL c=%d'), txt.count('GRP first=')))
for i, l in enumerate(txt.split('\n')):
    if 'NEW nOwn' in l or 'OVF st=' in l or 'OKORNOT' in l or 'CELL c=%d' in l or 'GRP first=' in l or 'RowsMany<' in l:
        print('    L%-5d %s' % (i + 1, l.strip()[:120]))
io.open(K, 'w', encoding='utf-8', newline='\n').write(txt)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg1032')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')
with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
core = ab.SIM.extract_core(K)
parts = ['// dbg', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu2.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg2.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile fail')

n, m, d, k, r, dt, ign, same, half = CASES[CASE]
seed = (zlib.crc32(CASE.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(CASE, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
raw, err = ab.run(exe, c, os.path.join(OUTD, 'out2.txt'), BN)
lines = [l for l in err.split('\n') if l.strip()]
io.open(os.path.join(HERE, '_dbg_stderr.txt'), 'w', encoding='utf-8', newline='\n').write(err)
print('算例 %s  m=%d n=%d D=%d k=%d dtype=%s bn=%d' % (CASE, m, n, d, k, dt, BN))
print('  raw非空=%s  stderr 行数=%d' % (raw is not None, len(lines)))
for i, l in enumerate(lines[:12]):
    print('    %02d| %s' % (i, l[:110]))
for kw in ('OVF', 'OKORNOT', 'CELL', 'NEW', 'DONE'):
    hit = [l for l in lines if kw in l]
    print('  %-8s 出现 %d 次  %s' % (kw, len(hit), hit[0][:90] if hit else ''))
cell = [l for l in lines if 'CELL c=' in l]
grp = [l for l in lines if l.startswith('GRP')]
print('  GRP 调用 = %d   Σnq = %d  (期望 = m = %d)'
      % (len(grp), sum(int(l.split('nq=')[1]) for l in grp), m))
if cell:
    cap = int(cell[0].split('seg=')[1])
    seg = [int(l.split('seg=')[0].split('n=')[1]) for l in cell]
    print('  cap=%d  格数=%d  最大格行数=%d  满段格数=%d  空格数=%d'
          % (cap, len(cell), max(seg), sum(1 for v in seg if v == cap), sum(1 for v in seg if v == 0)))
    print('  前 6 格: %s   末 3 格: %s' % (cell[:6], cell[-3:]))
shutil.rmtree(DST)
print('scratch 已删:', not os.path.isdir(DST))
