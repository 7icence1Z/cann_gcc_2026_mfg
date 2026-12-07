# -*- coding: utf-8 -*-
""" [v2070] 诊断：A/B 两个 bin 逐槽比，报告 o0 / o1 的差异分布。"""
import sys
import numpy as np

name = sys.argv[1]
n = int(sys.argv[2]); m = int(sys.argv[3]); k = int(sys.argv[4])
A = np.fromfile('build/v2070_gate/_out/_%s_A.bin' % name, dtype='<i8')
B = np.fromfile('build/v2070_gate/_out/_%s_B.bin' % name, dtype='<i8')
print('len', A.size, B.size, 'expect', m * k * 2)
A = A.reshape(2, m, k)
B = B.reshape(2, m, k)
d0 = (A[0] != B[0])
d1 = (A[1] != B[1])
print('o0 差异槽 %d / %d ，涉及查询 %d' % (d0.sum(), m * k, d0.any(axis=1).sum()))
print('o1 差异槽 %d / %d ，涉及查询 %d' % (d1.sum(), m * k, d1.any(axis=1).sum()))
q = np.nonzero(d1.any(axis=1))[0]
print('o1 首个出错查询 %r' % q[:10])
for qi in q[:5]:
    print('  q=%d A=%r' % (qi, A[1, qi, :8].tolist()))
    print('  q=%d B=%r' % (qi, B[1, qi, :8].tolist()))
    print('    A cnt=%d B cnt=%d  A0=%d B0=%d'
          % ((A[1, qi, :] != -1).sum(), (B[1, qi, :] != -1).sum(), A[0, qi, 0], B[0, qi, 0]))
q0 = np.nonzero(d0.any(axis=1))[0]
print('o0 首个出错查询 %r' % q0[:10])
for qi in q0[:3]:
    print('  q=%d A0[0]=%d B0[0]=%d  A1[:4]=%r B1[:4]=%r'
          % (qi, A[0, qi, 0], B[0, qi, 0], A[1, qi, :4].tolist(), B[1, qi, :4].tolist()))
