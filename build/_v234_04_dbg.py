# -*- coding: utf-8 -*-
"""比较 case04（bx=2, by=3）上 v218 / v234 两颗 kernel 的实际输出与两个语义格。

用法： python build/_v234_04_dbg.py <kernel.cpp> [tag]
"""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import radius_ref as R  # noqa: E402

spec = importlib.util.spec_from_file_location('cd', os.path.join(ROOT, 'tools', 'cell_diff.py'))
CD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CD)

KERNEL = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    ROOT, 'ops', 'radius', 'v234-localslot', 'op_kernel', 'radius.cpp')
TAG = sys.argv[2] if len(sys.argv) > 2 else 'v234'

KW = CD.PLAN[4]
case = R.gen_case(seed=9004, **KW)
px = np.asarray(case.ptr_x)
py = np.asarray(case.ptr_y)
k = int(case.k)
m, n = int(py[-1]), int(px[-1])

cp = os.path.join(ROOT, 'build', '_v234_dbg_case04.txt')
op = os.path.join(ROOT, 'build', '_v234_dbg_out04_%s.txt' % TAG)
R.dump_case(case, cp)
okb = CD.build_once(KERNEL, cp)
okr = CD.run_case(cp, op, 1)
got = R.load_out(op)
print('kernel=%s build=%r run=%r  md5=%s' % (os.path.basename(os.path.dirname(
    os.path.dirname(KERNEL))), okb, okr, CD.md5(KERNEL) if hasattr(CD, 'md5') else '?'))
print('case04 bx=2 by=3  ptr_x=%r ptr_y=%r' % (px.tolist(), py.tolist()))
print('  kernel 非空槽 = %d / %d' % (int((got[0] >= 0).sum()), m * k))
for c in R.MATRIX:
    if c['name'] in ('wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scan-localslot'):
        w = R.golden(case, c)
        print('  %-36s 非空槽=%-3d 与 kernel 差 %d' % (
            c['name'], int((w[0] >= 0).sum()), int((got != w).sum())))
print('  kernel row1 槽 0..11 = %r' % (got[1, :12].tolist(),))
for c in R.MATRIX:
    if c['name'] in ('wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scan-localslot'):
        w = R.golden(case, c)
        print('  %-36s row1 槽 0..11 = %r' % (c['name'][:36], w[1, :12].tolist()))
