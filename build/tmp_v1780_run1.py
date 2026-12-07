# -*- coding: utf-8 -*-
"""v1780 单用例探针跑批：只编 B 列（向量链），把内核 printf 抖到控制台。"""
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)

PKG = 'v1780-c4-xstrip-sort'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_cells')
ab.CASE = os.path.join(OUTD, '_case_dbg.txt')

with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
core = ab.SIM.extract_core(KERNEL)
parts = ['// dbg', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu_dbg.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile fail')

NAME, n, m, d, k, r, dt, ign, same, half = ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0,
                                            'f32', False, False, 400)
seed = (zlib.crc32(NAME.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(NAME, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
out = os.path.join(OUTD, 'dbg.out.txt')
ab.REF.dump_case(c, ab.CASE)
p = subprocess.run([exe, ab.CASE, out, '1', '1', '0', '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('rc =', p.returncode)
print('--- stdout ---')
print((p.stdout or '')[:8000])
print('--- stderr ---')
print((p.stderr or '')[:4000])
