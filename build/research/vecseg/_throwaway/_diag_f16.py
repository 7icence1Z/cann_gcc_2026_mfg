# -*- coding: utf-8 -*-
"""一次性诊断 4：f16 d=3 单批里第 7 个命中为什么只有参考认"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('xc', os.path.join(HERE, 'xcheck.py'))
X = importlib.util.module_from_spec(spec)
spec.loader.exec_module(X)
import numpy as np

for name, c, useref in X.case_list():
    if name != 's1-d3-f16-k64-ign1':
        continue
    n = int(c.x.shape[0])
    m = int(c.y.shape[0])
    k = int(c.k)
    single = X.REF._mk_case(c.x, c.y, c.r, n, [0, n], [0, m],
                            ignore_same=True, dtype=c.dtype)
    asc = X.qlists(X.REF.golden(single, 'full-attr-global-scan'), n, m)
    print('ref asc[0] =', asc[0])
    y = c.y[0]
    d2 = ((c.x - y[None, :].astype(np.float64)) ** 2).sum(axis=1)
    print('r =', c.r, 'r2 =', np.float32(c.r) * np.float32(c.r), 'k =', k)
    for j in (41,):
        print('j=41 x=', c.x[41].tolist(), 'd2(fp64)=', d2[41])
    cand = np.argsort(d2)[:12]
    print('最近的 12 个 j:', cand.tolist())
    print('对应 d2:', np.round(d2[cand], 6).tolist())
    print('asc[0] 里有没有 41:', 41 in asc[0])
