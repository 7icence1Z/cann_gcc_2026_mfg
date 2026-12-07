# -*- coding: utf-8 -*-
"""Run the stock 34-case semantic gate on a package that lives outside ops/radius."""
import contextlib
import importlib.util
import io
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

tmp = os.path.join(HERE, '_simroot_gate34')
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

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    RS.main(['rs', PKG])
txt = buf.getvalue()
fails = [ln for ln in txt.split('\n') if (' FAIL' in ln or ' CRASH' in ln)]
tail = [ln for ln in txt.split('\n') if 'RESULT:' in ln or '用例 ' in ln]
print('\n'.join(fails[:20]))
print('\n'.join(tail[-3:]))
