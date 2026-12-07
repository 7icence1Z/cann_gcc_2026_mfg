# -*- coding: utf-8 -*-
"""诊断 7：把 LOADX / P1X / POOLX 三段与真点集对齐，定位 32 条零车道是在哪一步产生的."""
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
X = np.asarray(c.x[:, 0], dtype=np.float32).astype(np.float64)

txt = open(os.path.join(HERE, 'out_dbg.txt'), encoding='utf-8', errors='replace').read()


def get(tag):
    m0 = re.search(tag + r'(.*)', txt)
    return None if m0 is None else np.array([float(v) for v in m0.group(1).split()])


lx = get('LOADX')
lj = get('LOADJ')
p1x = get('P1X')
p1j = get('P1J')
px = get('POOLX')
pj = get('POOLJ')
print('段长: LOADX=%s P1X=%s POOLX=%s' % (None if lx is None else lx.size,
                                           None if p1x is None else p1x.size,
                                           None if px is None else px.size))
if lx is not None:
    print('LOADX 与真 x 逐位一致率 = %.6f  零车道数 = %d  位置=%s' % (
        (lx == X[:lx.size]).mean(), int((lx == 0).sum()), np.where(lx == 0)[0][:40]))
    if lj is not None:
        print('LOADJ 是否 4*i = %s' % bool((lj == 4 * np.arange(lj.size)).all()))
if p1x is not None:
    print('P1X 零车道数 = %d 位置=%s 首元素=%s' % (
        int((p1x == 0).sum()), np.where(p1x == 0)[0][:40], p1x[:4]))
    nz = np.where(p1x > 1e29)[0]
    print('P1X 哨兵车道数 = %d 位置=%s' % (nz.size, nz[:20]))
    if p1j is not None:
        print('P1J 前 8 = %s' % p1j[:8])
if px is not None and pj is not None:
    ok = (np.abs(px[px < 1e29] - X[pj[pj >= 0][:px[px < 1e29].size]]) < 1e-6)
    print('POOL 与真值一致率 = %.6f' % ok.mean())
