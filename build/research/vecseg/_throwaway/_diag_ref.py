# -*- coding: utf-8 -*-
"""一次性诊断：R 列的各格到底给什么（不是交付物）"""
import importlib.util
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np

spec = importlib.util.spec_from_file_location('r', os.path.join(ROOT, 'tools', 'radius_ref.py'))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

rng = np.random.default_rng(22)
n, m, d, k, r = 64, 6, 2, 3, 1.0
gx = (rng.integers(-8, 9, size=(n, d)) * 0.5).astype(np.float32)
gy = (rng.integers(-8, 9, size=(m, d)) * 0.5).astype(np.float32)
c = R._mk_case(gx, gy, r, k, [0, 16, 32, 64], [0, 2, 4, 6], ignore_same=False, dtype='f32')

cells = ['closed-attr-global-scan', 'full-attr-global-scan', 'wrap-nextstart-global-scan',
         'wrap-attr-global-scan-beyondclamp', 'suffix-attr-global-scan']
for nm in cells:
    out = R.golden(c, nm)
    print('%-36s row0=%s' % (nm, out[0].tolist()))
    print('%-36s row1=%s' % ('', out[1].tolist()))

single = R._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
for nm in ('full-attr-global-scan', 'wrap-attr-global-scan-beyondclamp', 'closed-attr-global-scan'):
    out = R.golden(single, nm)
    print('single %-28s row1=%s' % (nm, out[1].tolist()))
