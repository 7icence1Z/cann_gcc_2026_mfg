# -*- coding: utf-8 -*-
"""Does the vector seg arm (n>=256) ignore probe/bhead?  Sparse bx=by=2, n=4097."""
import importlib.util
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
SRC = sys.argv[1]
PKG = sys.argv[2]

spec = importlib.util.spec_from_file_location('rs2202', SUITE)
RS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RS)

tmp = os.path.join(HERE, '_simroot_segvec')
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

exe, sec = RS.build_exe(PKG, tag='_segvec')
print('build %.2fs' % sec)

for dt in ('f32', 'f16'):
    for (n, bx, by, r, k) in ((4097, 2, 2, 0.126, 8), (4097, 2, 2, 0.1, 8),
                              (4097, 3, 3, 0.126, 32), (6145, 2, 3, 2.0, 8)):
        _, c = RS.ab.case_of('segvec-%s-%d-%d-%d-%d' % (dt, n, bx, by, k),
                             n, 40, 2, k, r, dtype=dt, bx=bx, by=by, half=400)
        g = RS.ab.REF.golden(c, RS.cell_name(c)).reshape(-1).tolist()
        outs = []
        for (probe, bhead) in ((0, 0), (1, 0), (0, 1), (1, 1)):
            raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_%s_%d%d_%d.txt' % (dt, probe, bhead, n)), 1,
                                 probe=probe, bhead=bhead)
            if raw is None:
                outs.append('p%d%d CRASH' % (probe, bhead))
                continue
            ok, why, _ = RS.cmp_gold(raw, c)
            outs.append('p%d%d %s' % (probe, bhead, 'PASS' if ok else 'FAIL'))
        print('%-4s n=%d bx=%d by=%d r=%.3f k=%d : %s' % (dt, n, bx, by, r, k, ' | '.join(outs)))
