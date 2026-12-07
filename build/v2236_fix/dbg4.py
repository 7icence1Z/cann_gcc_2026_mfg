# -*- coding: utf-8 -*-
"""诊断 4：把内核倒出的池（POOLX/POOLJ）与按点集算出的期望池逐位比对，定位丢点机制."""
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
mx = re.search(r'POOLX(.*)', txt)
mj = re.search(r'POOLJ(.*)', txt)
px = np.array([float(v) for v in mx.group(1).split()], dtype=np.float64)
pj = np.array([int(v) for v in mj.group(1).split()], dtype=np.int64)
print('倒出池长 %d' % len(px))

st = (n >> 3) if n > 16 else 1
xs0 = min(X[st * t] for t in range(8))
xs1 = max(X[st * t] for t in range(8))
xs0 = np.float32(xs0); xs1 = np.float32(xs1)
c1 = np.float32(np.float32(0.5) * np.float32(xs0 + xs1))
c2 = np.float32(np.float32(0.5) * np.float32(xs0 + c1))
c3 = np.float32(np.float32(0.5) * np.float32(c1 + xs1))

poison = np.where(px > 1e29)[0]
print('池内毒车道数 = %d 位置=%s' % (len(poison), poison[:40]))
seen = np.zeros(n, dtype=np.int32)
for j in pj:
    if 0 <= j < n:
        seen[j] += 1
print('缺失的点 j（前 40）= %s' % np.where(seen == 0)[0][:40])
print('重复的点数 = %d （前 20：%s）' % (int((seen > 1).sum()), np.where(seen > 1)[0][:20]))
print('缺失点数 = %d' % int((seen == 0).sum()))
for j in np.where(seen == 0)[0][:16]:
    print('  缺 j=%d x=%.4f 属于桶 %d' % (
        j, X[j], 0 if X[j] < c2 else (1 if X[j] < c1 else (2 if X[j] < c3 else 3))))
