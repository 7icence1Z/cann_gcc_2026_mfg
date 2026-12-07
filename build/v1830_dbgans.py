# -*- coding: utf-8 -*-
# 临时：跑 dump 版并把"答案通道"解出来
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

_sp = importlib.util.spec_from_file_location('v1830_ab', os.path.join(HERE, 'v1830_ab.py'))
ab = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ab)

N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
M = int(sys.argv[2]) if len(sys.argv) > 2 else 20
K = int(sys.argv[3]) if len(sys.argv) > 3 else 4
bn = int(sys.argv[4]) if len(sys.argv) > 4 else 1

ab.make_drv2()
exe = ab.compose('ans', ab.PKG, False, True)
_nm, case = ab.AB.case_of('ans', N, M, 2, K, 2.0, ign=False, seed=7, half=8)
ro, eo = ab.AB.run(exe, case, os.path.join(ab.OUTD, '_ans.txt'), bn=bn)
A = ro.decode().split()
E = int(A[0])
ia, ida = A[1:1 + E], A[1 + E:1 + 2 * E]
print('E=%d  ⇒ 槽数=%d  queries=%d kk=%d' % (E, E // K, E // K, K))
vals = [int(v) for v in ida]
print('dump 值（逐查询 kk 个，空槽 -1）:')
for q in range(min(M, E // K)):
    print('  q=%-3d %s' % (q, ' '.join('%-5d' % v for v in vals[q * K:(q + 1) * K])))
