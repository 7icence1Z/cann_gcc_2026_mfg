# -*- coding: utf-8 -*-
"""诊断 8：分段核对 (x,j) 配对的相干性 —— level0 是否相干、level1 是否相干."""
import importlib.util
import os
import re
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

name, n, m, k = 'c6-k12-n8192-ru6', 8192, 4320, 12
c = ab.case_of(name, n, m, 2, k, 6.0, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
               nohit=False, same=False, bx=1, by=1, half=400)[1]
X = np.asarray(c.x[:, 0], dtype=np.float32)

txt = open(os.path.join(HERE, 'out_dbg.txt'), encoding='utf-8', errors='replace').read()


def gi(tag):
    return np.array([float(v) for v in re.search(tag + r'(.*)', txt).group(1).split()])


p1x, p1j = gi('P1X'), gi('P1J').astype(np.int64)
px, pj = gi('POOLX'), gi('POOLJ').astype(np.int64)

for tag, xs, js in (('level0', p1x, p1j), ('level1', px, pj)):
    ok = 0
    bad = []
    for i in range(js.size):
        if xs[i] > 1e29:
            continue
        if 0 <= js[i] < n and abs(float(xs[i]) - float(X[js[i]])) < 1e-6:
            ok += 1
        else:
            bad.append(i)
    print('%s: 配对相干 %d / 检查 %d，坏位 %d 个（前 20：%s）' % (
        tag, ok, int((xs < 1e29).sum()), len(bad), bad[:20]))
    for i in bad[:6]:
        print('   i=%d x=%.4f j=%d  X[j]=%.4f' % (i, xs[i], js[i], X[js[i]]))

jb = p1j[(p1x < 1e29)]
print('level0 的 j 集合是否 = {0..8191} 的置换: 唯一数=%d 覆盖=%s' % (
    np.unique(jb).size, bool(np.unique(jb).size == n)))
print('level0 前 8 个 (x,j): %s' % [(round(float(p1x[i]), 2), int(p1j[i])) for i in range(8)])
lo = 2440
print('level0 LT 段 [0,%d) 的 j 是否按升序: %s' % (lo, bool((np.diff(p1j[:lo]) > 0).all())))
print('level0 GE 段 [%d,8192) 的 j 是否按升序: %s' % (lo, bool((np.diff(p1j[lo:8192]) > 0).all())))
