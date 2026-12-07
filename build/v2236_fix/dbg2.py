# -*- coding: utf-8 -*-
"""诊断：新臂 vs golden 的逐查询差异形态（只在本地判读，不进包）。"""
import importlib.util
import os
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
OUTD = os.path.join(ROOT, 'build', 'v2202_suite', '_out')

name = sys.argv[1] if len(sys.argv) > 1 else 'c6-k12-n8192-ru6'
tag = sys.argv[2] if len(sys.argv) > 2 else '_v36s'
n, m, d, k, r = (int(sys.argv[3]), int(sys.argv[4]), 2, int(sys.argv[5]), float(sys.argv[6])) \
    if len(sys.argv) > 6 else (8192, 4320, 12, 6.0)

c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
               nohit=False, same=False, bx=1, by=1, half=400)[1]
g = ab.REF.golden(c, rs.cell_name(c))            # (2, M*K)
raw = open(os.path.join(OUTD, 'F36_%s_%s_b1.txt' % (tag.strip('_'), name)),
           encoding='utf-8').read()
toks = raw.split()
E = int(toks[0])
got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)

g0 = g[:, :].reshape(2, m, k)
a0 = got.reshape(2, m, k)
bad = np.any(a0 != g0, axis=0)                    # (m, k)
print('错槽 %d / %d' % (int(bad.sum()), m * k))

gcnt = (g0[0] >= 0).sum(1)                        # 每查询 golden 命中数
acnt = (a0[0] >= 0).sum(1)
same_cnt = (gcnt == acnt)
print('命中数不等查询数 = %d / %d' % (int((~same_cnt).sum()), m))
print('  arm 少 (miss) = %d, arm 多 = %d' % (int((acnt < gcnt).sum()), int((acnt > gcnt).sum())))

miss_q = np.where(acnt < gcnt)[0]
ranks, jbad, xgap = [], [], []
for q in miss_q[:400]:
    ih = np.where(g0[0, q] >= 0)[0]
    for s in ih:
        j = int(g0[0, q, s])
        if a0[0, q, s] != j or a0[1, q, s] != g0[1, q, s]:
            ranks.append(int(np.where(ih == s)[0][0]))
            jbad.append(j)
            xgap.append(float(c.x[j, 0]) - float(np.float32(c.y[q, 0])))
if jbad:
    jb = np.array(jbad)
    xg = np.array(xgap)
    print('错点 j: min=%d max=%d  p5=%d p50=%d p95=%d' % (
        jb.min(), jb.max(), np.percentile(jb, 5), np.percentile(jb, 50), np.percentile(jb, 95)))
    print('错点 golden 槽位 rank: min=%d max=%d p50=%d' % (
        min(ranks), max(ranks), int(np.percentile(ranks, 50))))
    print('(x_j - qx) 范围: [%.3f, %.3f]  |dx|<=r 内占比 %.3f' % (
        xg.min(), xg.max(), float((np.abs(xg) <= r).mean())))
    print('x_j 的 min/max = %.3f / %.3f ；全点 x 的 min/max = %.3f / %.3f' % (
        c.x[jb, 0].min(), c.x[jb, 0].max(), c.x[:, 0].min(), c.x[:, 0].max()))
print('n=%d m=%d k=%d r=%g' % (n, m, k, r))
