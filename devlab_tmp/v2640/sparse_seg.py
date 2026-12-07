# -*- coding: utf-8 -*-
"""Sparse multi-batch probe on the staged v2640 package.

The 34-case gate uses r=6.0 (dense), so every seg query fills K inside its own
batch and bhead / probe ordering is invisible. Judge hidden cases are sparse
(10-20% hit rate). This probe reuses the same driver + `wrap-attr-global-scan`
golden, only lowering r and adding bx>1 / by>bx shapes.

Usage: python -X utf8 -B devlab_tmp/v2640/sparse_seg.py <srcdir> <pkg>
"""
import contextlib
import importlib.util
import io
import os
import re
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

tmp = os.path.join(HERE, '_simroot_sparse')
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

# name, n, m, d, k, r, dtype, ign, same, half, bx, by, bns
CASES = [
    # dense controls (must PASS)
    ('ctl-f16-bx2by2-r6', 4097, 40, 2, 8, 6.0, 'f16', 0, False, 400, 2, 2, (1,)),
    ('ctl-f32-bx2by2-r6', 4097, 40, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, (1,)),
    # sparse: bhead path (fp16), query batch 1 must wrap/rotate correctly
    ('sp-f16-bx2by2-r01', 4097, 40, 2, 8, 0.1, 'f16', 0, False, 400, 2, 2, (1,)),
    ('sp-f16-bx3by3-r01', 6145, 60, 2, 8, 0.1, 'f16', 0, False, 400, 3, 3, (1,)),
    ('sp-f16-k64-bx2by2-r01', 4097, 40, 2, 64, 0.1, 'f16', 0, False, 400, 2, 2, (1,)),
    ('sp-f32-k64-bx2by2-r01', 4097, 40, 2, 64, 0.1, 'f32', 0, False, 400, 2, 2, (1,)),
    ('sp-d3-bx2by2-r01', 4097, 40, 3, 8, 0.1, 'f32', 0, False, 400, 2, 2, (1,)),
    # probe path (fp32, k<64, n<10000)
    ('sp-f32-bx2by2-r01', 4097, 40, 2, 8, 0.1, 'f32', 0, False, 400, 2, 2, (1,)),
    ('sp-f32-bx2by2-r02', 4097, 40, 2, 8, 0.2, 'f32', 0, False, 400, 2, 2, (1,)),
    # by > bx (beyondclamp)
    ('sp-f16-by3bx2-r01', 4097, 60, 2, 8, 0.1, 'f16', 0, False, 400, 2, 3, (1,)),
    ('sp-f32-by3bx2-r01', 4097, 60, 2, 8, 0.1, 'f32', 0, False, 400, 2, 3, (1,)),
    # empty batch in the middle (ptr_x[1] == ptr_x[2])
    ('sp-f16-bx2by2-r01-ign', 4097, 40, 2, 8, 0.1, 'f16', 1, False, 400, 2, 2, (1,)),
    # order-sensitive: total hits ~13 (>k=8), hits in every batch
    ('ord-f16-bx3by3-r15', 6145, 60, 2, 8, 1.5, 'f16', 0, False, 400, 3, 3, (1,)),
    ('ord-f16-bx3by3-r20', 6145, 60, 2, 8, 2.0, 'f16', 0, False, 400, 3, 3, (1,)),
    ('ord-f32-bx3by3-r15', 6145, 60, 2, 8, 1.5, 'f32', 0, False, 400, 3, 3, (1,)),
    ('ord-d3-bx3by3-r15', 6145, 60, 3, 8, 1.5, 'f32', 0, False, 400, 3, 3, (1,)),
    ('ord-f16-k64-bx3by3-r20', 6145, 60, 2, 64, 2.0, 'f16', 0, False, 400, 3, 3, (1,)),
]
RS.CASES = CASES

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    RS.main(['rs', PKG])
txt = buf.getvalue()
print(txt)
ok = 'RESULT: PASS' in txt
print('SPARSE-SEG RESULT:', 'PASS' if ok else 'FAIL')
