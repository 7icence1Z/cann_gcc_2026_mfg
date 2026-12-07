# -*- coding: utf-8 -*-
"""Adversarial multi-batch ordering probe (hand-built, 12 points).

Batch b owns x[4b:4b+4] and y[4b:4b+4].  Query y[4] (batch 1) is placed so
that it has exactly one hit in batch 0 (x[1]) and one in batch 2 (x[9]),
and none in its own batch.  Judge golden `wrap` scans
    [px[1], n) = x[4..11] then [0, px[1]) = x[0..3]
=> row1 must be [9, 1, -1...].  The bhead path scans B=[4..7], A=[0..3],
C=[8..11] => [1, 9, ...].  One element order difference is enough.
"""
import contextlib
import importlib.util
import io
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

tmp = os.path.join(HERE, '_simroot_order')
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


def mk(dtype):
    n = 12
    x = np.full((n, 2), 1000.0, dtype=np.float32)
    y = np.full((n, 2), -1000.0, dtype=np.float32)
    # batch 1 query at origin
    y[4] = (50.0, 50.0)
    # one hit in batch 0, one in batch 2
    x[1] = (50.5, 50.0)
    x[9] = (50.0, 50.5)
    # keep every other point far away from the query
    for i in range(n):
        if i not in (1, 9):
            x[i] = (1000.0 + i, 1000.0)
    px = [0, 4, 8, 12]
    py = [0, 4, 8, 12]
    return RS.ab.REF._mk_case(x, y, 1.0, 8, px, py, ignore_same=False, dtype=dtype)


exe, sec = RS.build_exe(PKG, tag='_order')
print('build %.2fs' % sec)
for dt in ('f32', 'f16'):
    c = mk(dt)
    for (probe, bhead) in ((0, 0), (1, 0), (0, 1), (1, 1)):
        raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_%s_%d%d.txt' % (dt, probe, bhead)), 1,
                             probe=probe, bhead=bhead)
        if raw is None:
            print(dt, probe, bhead, 'CRASH', (err or '')[-200:])
            continue
        ok, why, first = RS.cmp_gold(raw, c)
        toks = [int(t) for t in raw.split()[1:]]
        g = RS.ab.REF.golden(c, RS.cell_name(c)).reshape(-1).tolist()
        print('%s probe=%d bhead=%d  %-4s  kernel q4: %s  golden q4: %s  %s' % (
            dt, probe, bhead, 'PASS' if ok else 'FAIL',
            toks[96 + 32:96 + 40], g[96 + 32:96 + 40], why))
