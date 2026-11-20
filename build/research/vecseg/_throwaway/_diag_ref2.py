# -*- coding: utf-8 -*-
"""一次性诊断 2：为什么单批重标签后的 full 格与原件不同"""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np

spec = importlib.util.spec_from_file_location('r', os.path.join(ROOT, 'tools', 'radius_ref.py'))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

rng = np.random.default_rng(21)
n, m, d, k, r = 96, 5, 3, 1, 1.0
gx = (rng.integers(-8, 9, size=(n, d)) * 0.5).astype(np.float32)
gy = (rng.integers(-8, 9, size=(m, d)) * 0.5).astype(np.float32)
orig = R._mk_case(gx, gy, r, k, [0, 32, 64, 96], [0, 2, 3, 5], ignore_same=False, dtype='f32')
sing = R._mk_case(gx, gy, r, k, [0, 96], [0, 5], ignore_same=False, dtype='f32')
for nm, c in (('orig', orig), ('single', sing)):
    for cell in ('full-attr-global-scan', 'closed-attr-global-scan', 'suffix-attr-global-scan'):
        out = R.golden(c, cell)
        print('%-7s %-28s row1=%s' % (nm, cell, out[1].tolist()))
# 手算 query2 对 [0,96) 的真命中数
y = gy[2]
d2 = ((gx - y[None, :]) ** 2).sum(axis=1)
print('query2 y=', y.tolist(), ' d2<=1 的 j =', np.nonzero(d2 <= 1.0)[0].tolist())
print('  前 5 个 d2 =', np.sort(d2)[:5].tolist(), '对应 j =', np.argsort(d2)[:5].tolist())
