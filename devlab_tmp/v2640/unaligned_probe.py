# -*- coding: utf-8 -*-
"""Unaligned ptr_x endpoints (head != 0) on the seg vector arm."""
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

tmp = os.path.join(HERE, '_simroot_unalign')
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
    ('un-1001-bx2', 4097, 40, [0, 1001, 4097], [0, 20, 40], 8, 0.126),
    ('un-775-bx2', 4097, 40, [0, 775, 4097], [0, 20, 40], 8, 0.126),
    ('un-3way', 4097, 60, [0, 999, 2501, 4097], [0, 20, 40, 60], 8, 1.5),
    ('un-3way-k64', 4097, 60, [0, 999, 2501, 4097], [0, 20, 40, 60], 64, 0.1),
    ('un-by3bx2', 4097, 60, [0, 1001, 4097], [0, 20, 40, 60], 8, 0.126),
]

exe, sec = RS.build_exe(PKG, tag='_unalign')
print('build %.2fs' % sec)
for dt in ('f32', 'f16'):
    for name, n, m, px, py, k, r in CASES:
        _, c = RS.ab.case_of(name, n, m, 2, k, r, dtype=dt, bx=1, by=1, half=400)
        c = c._replace(ptr_x=px, ptr_y=py)
        raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_%s_%s.txt' % (dt, name)), 1)
        if raw is None:
            print('%-12s %-3s CRASH %s' % (name, dt, (err or '')[-100:]))
            continue
        ok, why, first = RS.cmp_gold(raw, c)
        print('%-12s %-3s %-4s %s' % (name, dt, 'PASS' if ok else 'FAIL', why))
