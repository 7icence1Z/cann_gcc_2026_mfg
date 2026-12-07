# -*- coding: utf-8 -*-
"""诊断 5：检查倒出的池与真点集是否一致，并统计「x<c2 却落在 of[1] 之后」的点数."""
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
Y = np.asarray(c.x[:, 1], dtype=np.float32)

txt = open(os.path.join(HERE, 'out_dbg.txt'), encoding='utf-8', errors='replace').read()
px = np.array([float(v) for v in re.search(r'POOLX(.*)', txt).group(1).split()])
pj = np.array([int(v) for v in re.search(r'POOLJ(.*)', txt).group(1).split()], dtype=np.int64)

real = px < 1e29
print('真实车道 %d' % real.sum())
eq = (np.abs(px[real] - X[pj[real]].astype(np.float64)) < 1e-6).mean()
print('池 x 与 X[j] 一致率 = %.6f' % eq)
for i, off in enumerate([0, 1312, 2448, 3656]):
    pass
st = (n >> 3) if n > 16 else 1
xs0 = min(np.float32(X[st * t]) for t in range(8))
xs1 = max(np.float32(X[st * t]) for t in range(8))
c1 = np.float32(np.float32(0.5) * np.float32(xs0 + xs1))
c2 = np.float32(np.float32(0.5) * np.float32(xs0 + c1))
c3 = np.float32(np.float32(0.5) * np.float32(xs1 + c1))
print('c2=%.6f c1=%.6f c3=%.6f' % (c2, c1, c3))
nlt = int((X < c2).sum())
print('真集中 x<c2 的点数 = %d' % nlt)
# 池里各桶边界（内核自己的）
OF = [0, 1312, 2448, 3656, 8200]
for bi in range(4):
    lo, hi = OF[bi], OF[bi + 1]
    seg = slice(lo, hi)
    xv = px[seg]
    rv = xv[xv < 1e29]
    print('桶%d [%d,%d) 真实 %d 毒 %d  x范围 %.2f..%.2f' % (
        bi, lo, hi, rv.size, xv.size - rv.size, rv.min() if rv.size else 9e9, rv.max() if rv.size else -9e9))
mis = 0
for bi in range(4):
    lo, hi = OF[bi], OF[bi + 1]
    for i in range(lo, hi):
        if px[i] < 1e29:
            b = 0 if px[i] < c2 else (1 if px[i] < c1 else (2 if px[i] < c3 else 3))
            if b != bi:
                mis += 1
print('桶归属与切点不一致的车道数 = %d' % mis)
pos = {int(j): i for i, j in enumerate(pj) if px[i] < 1e29}
lowpos = [pos[j] for j in range(n) if j in pos and X[j] < c2]
lowpos = np.array(sorted(lowpos))
print('x<c2 的点在池中的位置：min=%d max=%d，>=%d 的个数=%d' % (
    lowpos.min(), lowpos.max(), 1312, int((lowpos >= 1312).sum())))
print('  这些越界点 j（前 20）=%s' % [int(pj[p]) for p in lowpos[lowpos >= 1312][:20]])
print('  它们的 x =%s' % ['%.2f' % px[p] for p in lowpos[lowpos >= 1312][:20]])
