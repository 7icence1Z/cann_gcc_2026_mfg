# -*- coding: utf-8 -*-
"""诊断 6：判据究竟以谁为真 —— c.xbuf（内核实际读的 GM 字节）与 c.x（golden 用的数组）是否一致."""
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

name, n, m, k = 'c6-k12-n8192-ru6', 8192, 4320, 12
c = ab.case_of(name, n, m, 2, k, 6.0, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
               nohit=False, same=False, bx=1, by=1, half=400)[1]
print('case 字段:', [a for a in dir(c) if not a.startswith('_')])
xb = np.frombuffer(c.xbuf, dtype=np.float32)
print('xbuf floats=%d  c.x shape=%s' % (xb.size, getattr(c.x, 'shape', None)))
cx = np.asarray(c.x, dtype=np.float32).reshape(-1)
nn = min(xb.size, cx.size)
same = (xb[:nn] == cx[:nn])
print('逐位相同 = %d / %d ；不同 = %d' % (int(same.sum()), nn, int(nn - same.sum())))
bad = np.where(~same)[0][:40]
print('前若干不同下标 = %s' % bad)
print('xbuf 在这些位置的值 = %s' % xb[bad[:12]])
print('c.x  在这些位置的值 = %s' % cx[bad[:12]])
if bad.size:
    print('这些位置的 xbuf 是否全 0 = %s' % bool((xb[bad] == 0).all()))
    print('对应点号（/2）= %s' % (bad[:12] // 2))
