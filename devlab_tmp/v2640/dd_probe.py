# -*- coding: utf-8 -*-
"""D != 2,3 behaviour of the merged package (single-batch, k multiple of 8)."""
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

tmp = os.path.join(HERE, '_simroot_dd')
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

exe, sec = RS.build_exe(PKG, tag='_dd')
print('build %.2fs' % sec)
for d in (1, 2, 3, 4, 8):
    for dt in ('f32', 'f16'):
        _, c = RS.ab.case_of('dd-d%d-%s' % (d, dt), 4097, 40, d, 8, 6.0, dtype=dt, half=400)
        raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_d%d_%s.txt' % (d, dt)), 1)
        if raw is None:
            print('d=%d %s CRASH %s' % (d, dt, (err or '')[-120:]))
            continue
        ok, why, first = RS.cmp_gold(raw, c)
        toks = raw.split()
        print('d=%d %-3s %-4s %s' % (d, dt, 'PASS' if ok else 'FAIL', why))
