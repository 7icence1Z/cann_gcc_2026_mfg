# -*- coding: utf-8 -*-
"""一次性诊断 3：在 xcheck 自己的用例对象上打印各列"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('xc', os.path.join(HERE, 'xcheck.py'))
X = importlib.util.module_from_spec(spec)
spec.loader.exec_module(X)

target = sys.argv[1] if len(sys.argv) > 1 else 'mid-d3-f32-k1'
for name, c in X.case_list():
    if name != target:
        continue
    n = int(c.x.shape[0])
    m = int(c.y.shape[0])
    k = int(c.k)
    bx = int(len(c.ptr_x) - 1)
    by = int(len(c.ptr_y) - 1)
    print('case', name, 'n=%d m=%d k=%d bx=%d by=%d' % (n, m, k, bx, by))
    single = X.REF._mk_case(c.x, c.y, c.r, k, [0, n], [0, m],
                            ignore_same=bool(c.ignore_same), dtype=c.dtype)
    asc = X.qlists(X.REF.golden(single, 'full-attr-global-scan'), k, m)
    clo = X.qlists(X.REF.golden(c, 'closed-attr-global-scan'), k, m)
    print('asc =', asc)
    print('clo =', clo)
    print('wins=', X.windows(c, bx, by))
    for mode in (0, 1, 2, 3, 5):
        o, err = X.run(c, mode, 'dbg')
        print('mode %d ->' % mode, X.qlists(o, k, m))
