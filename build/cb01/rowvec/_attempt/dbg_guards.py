# -*- coding: utf-8 -*-
"""一次性调试：打印 `bs` 四条所有权子项的真值（不进 NOTES，只是本地排查）。"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUT = os.path.join(ROOT, 'build', 'cb01', 'rowvec', '_attempt', 'cov')
ab.CASE = os.path.join(OUT, '_dbgcase.txt')

A = '&& (a.k >= 8) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
P = (A + '\n'
     '            { std::fprintf(stderr, "[DBG] g1=%d g2=%d g3=%d g4=%d a0=%ld b0=%ld a1=%ld b1=%ld'
     ' sbase=%ld nslot=%ld bs=%d sz=%d neg=%d diff=%ld\\n", (int)(a0 <= sbase), (int)(b0 >= sbase + nslot),'
     ' (int)(a1 <= sbase), (int)(b1 >= sbase + nslot), (long)a0, (long)b0, (long)a1, (long)b1,'
     ' (long)sbase, (long)nslot, (int)bs, (int)sizeof(b0), (int)(b0 < 0), (long)(b0 - (sbase + nslot))); }')

core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', 'v1231-idrow', 'op_kernel', 'radius.cpp'))
assert core.count(A) == 1
core = core.replace(A, P)
shim = io.open(ab.SHIM, encoding='utf-8').read()
drv = io.open(ab.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
tu = os.path.join(OUT, '_tu_dbg.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join([ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
                       'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]))
exe = os.path.join(OUT, '_dbg.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile fail')

for name, n, m, d, k, r, dt, ign, same, half in [
        ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 'f16', False, False, 400),
        ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 'f32', False, False, 400),
        ('n256-d2-k8', 256, 33, 2, 8, 6.0, 'f32', False, False, 400)]:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    raw, err = ab.run(exe, c, os.path.join(OUT, '_dbgout.txt'), 1)
    print('==', name)
    for ln in (err or '').split('\n'):
        if ln.startswith('[DBG]'):
            print('  ', ln)
