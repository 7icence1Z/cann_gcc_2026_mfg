# -*- coding: utf-8 -*-
"""Empty-x-batch / by>bx clamp cases for the seg vector arm (n>=256)."""
import importlib.util
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
SRC = sys.argv[1]
PKG = sys.argv[2]

spec = importlib.util.spec_from_file_location('rs2202', SUITE)
RS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RS)

tmp = os.path.join(HERE, '_simroot_empty')
dst = os.path.join(tmp, 'ops', 'radius', PKG)
if os.path.isdir(tmp):
    shutil.rmtree(tmp)
shutil.copytree(SRC, dst)
outd = os.path.join(tmp, '_out')
os.makedirs(outd, exist_ok=True)
RS.ROOT = tmp
RS.OUTD = outd
RS.ab.OUTD = outd
RS.ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())

CASES = [
    # name, n, m, bx, by, px, py
    ('empty-b0-bx2', 4097, 40, 2, 2, [0, 0, 4097], [0, 20, 40]),
    ('empty-b1-bx3', 4097, 60, 3, 3, [0, 0, 2048, 4097], [0, 20, 40, 60]),
    ('empty-b2-bx3', 4097, 60, 3, 3, [0, 2048, 2048, 4097], [0, 20, 40, 60]),
    ('empty-b1-bx2-rot', 4097, 40, 2, 2, [0, 2048, 4097], [0, 20, 40]),
    ('by4-bx2-clamp', 4097, 80, 2, 4, [0, 2048, 4097], [0, 20, 40, 60, 80]),
    ('by3-bx1-clamp', 4097, 60, 1, 3, [0, 4097], [0, 20, 40, 60]),
]

exe, sec = RS.build_exe(PKG, tag='_empty')
print('build %.2fs' % sec)
for dt in ('f32', 'f16'):
    for name, n, m, bx, by, px, py in CASES:
        _, c = RS.ab.case_of(name, n, m, 2, 8, 0.126, dtype=dt, bx=1, by=1, half=400)
        c = c._replace(ptr_x=px, ptr_y=py)
        raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_%s_%s.txt' % (dt, name)), 1)
        if raw is None:
            print('%-18s %-3s CRASH %s' % (name, dt, (err or '')[-100:]))
            continue
        ok, why, first = RS.cmp_gold(raw, c)
        print('%-18s %-3s %-4s %s' % (name, dt, 'PASS' if ok else 'FAIL', why))
