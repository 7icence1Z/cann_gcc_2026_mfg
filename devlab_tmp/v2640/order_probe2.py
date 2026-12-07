# -*- coding: utf-8 -*-
"""Ordering exhaustive probe on hand-built 12-point batches.

For a query in batch 1 (m=12, bx=by=3, k=8), place hits at chosen x indices
and compare kernel output against judge golden `wrap` (rotation from px[b])
for probe=0 (plain two-pass) and probe=1 (v313 heuristic).
"""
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

tmp = os.path.join(HERE, '_simroot_order2')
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


def mk(hits, k, dtype):
    n = 12
    x = np.full((n, 2), 1000.0, dtype=np.float32)
    y = np.full((n, 2), -1000.0, dtype=np.float32)
    y[4] = (50.0, 50.0)
    for i in hits:
        x[i] = (50.0, 50.0)
    return RS.ab.REF._mk_case(x, y, 1.0, k, [0, 4, 8, 12], [0, 4, 8, 12],
                             ignore_same=False, dtype=dtype)


PATS = [
    ('only-b0-3', [1, 2, 3], 8),
    ('only-b0-5', [0, 1, 2, 3, 0], 8),   # duplicate index is harmless
    ('own5+b0-5', [4, 5, 6, 7, 0, 1], 8),
    ('own2+b0-2+b2-2', [4, 5, 1, 2, 9, 10], 8),
    ('b0-2+b2-2', [1, 2, 9, 10], 8),
    ('own4k4+b2', [4, 5, 6, 7, 9], 4),
    ('own2+b2-3', [4, 5, 9, 10, 11], 8),
    ('b0-3+b2-3-k4', [1, 2, 3, 9, 10, 11], 4),
]

exe, sec = RS.build_exe(PKG, tag='_order2')
print('build %.2fs' % sec)
for dt in ('f32', 'f16'):
    for name, hits, k in PATS:
        if dt == 'f32' and k == 4:
            pass
        c = mk(hits, k, dt)
        g = RS.ab.REF.golden(c, RS.cell_name(c)).reshape(-1).tolist()
        row = ['%-18s k=%d' % (name, k)]
        for probe in (0, 1):
            raw, err = RS.ab.run(exe, c, os.path.join(outd, 'o_%s_%s_%d.txt' % (dt, name, probe)),
                                 1, probe=probe, bhead=0)
            if raw is None:
                row.append('p%d CRASH' % probe)
                continue
            ok, why, _ = RS.cmp_gold(raw, c)
            toks = [int(t) for t in raw.split()[1:]]
            row.append('p%d %s %s' % (probe, 'PASS' if ok else 'FAIL',
                                      toks[96 + 32:96 + 32 + k]))
        print('%-4s %s | gold %s' % (dt, '  '.join(row), g[96 + 32:96 + 32 + k]))
