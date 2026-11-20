# -*- coding: utf-8 -*-
"""Scratch: validate the constructed discriminating cases against the frozen ref."""
import io
import os
import sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R

CELLS = [('closed', 'closed-attrlocal-global-scan'),
         ('suffix', 'suffix-attrlocal-global-scan'),
         ('wrap',   'wrap-attrlocal-global-scan'),
         ('full',   'full-attrlocal-global-scan')]


def show(name, case):
    outs = {n: R.golden(case, c) for n, c in CELLS}
    print('=== %s  N=%d M=%d K=%d r=%s ign=%d' % (name, case.x.shape[0], case.y.shape[0],
                                                  case.k, float(case.r), case.ignore_same))
    for n, _ in CELLS:
        o = outs[n]
        print('  %-6s row0=%s' % (n, o[0].tolist()))
        print('  %-6s row1=%s' % ('', o[1].tolist()))
    print('  pairwise differing ELEMENTS:')
    names = [n for n, _ in CELLS]
    for a in range(4):
        row = []
        for b in range(4):
            d = int(np.count_nonzero(outs[names[a]] != outs[names[b]]))
            row.append(d)
        print('    %-6s %s' % (names[a], row))
    dist = len({outs[n].tobytes() for n, _ in CELLS})
    print('  distinct classes = %d' % dist)
    return outs


A = R.CASE(x=np.array([[10, 0], [11, 0], [40, 0], [41, 0], [60, 0], [61, 0], [12, 0], [90, 0]], np.float32),
           y=np.array([[500, 0], [11, 0], [11.5, 0], [500, 0]], np.float32),
           r=2.0, k=8, ptr_x=np.array([0, 2, 4, 6, 8]), ptr_y=np.array([0, 1, 2, 3, 4]),
           ignore_same=False, dtype='f32')

B = R.CASE(x=np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [50, 0]], np.float32),
           y=np.array([[-100, 0], [2, 0], [-100, 0]], np.float32),
           r=2.5, k=8, ptr_x=np.array([0, 2, 4, 6]), ptr_y=np.array([0, 1, 2, 3]),
           ignore_same=False, dtype='f32')

show('CASE-A (four-way)', A)
show('CASE-B (closed non-empty)', B)
show('CASE-B ign=1', B._replace(ignore_same=True))
for k in (1, 2, 4, 8, 32):
    show('CASE-A k=%d' % k, A._replace(k=k))
    show('CASE-B k=%d' % k, B._replace(k=k))
