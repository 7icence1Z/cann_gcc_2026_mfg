# -*- coding: utf-8 -*-
"""[v2130] 只读：从 v2122 -> v2125 的 difflib 差异里，只打印"us4 相关"的 hunk。"""
import io
import difflib
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')


def load(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


A = load('D:/cann_gcc_2026_mfg/ops/radius/v2122-t32-clean-c3c4c5/op_kernel/radius.cpp')
B = load('D:/cann_gcc_2026_mfg/ops/radius/v2125-us4-c8unlock-div32/op_kernel/radius.cpp')
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
KEY = ['& 31u', '& 63u', 'RadiusDivT', 'ze & 3LL', 'ze & 7LL', 'qa', 'spin']
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    body = '\n'.join(B[j1:j2]) + '\n' + '\n'.join(A[i1:i2])
    if not any(k in body for k in KEY):
        continue
    n += 1
    print('=== %s  A[%d:%d] (%dL)  B[%d:%d] (%dL)' % (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
    for l in A[i1:i2]:
        print('  - %s' % l.rstrip()[:200])
    for l in B[j1:j2]:
        print('  + %s' % l.rstrip()[:200])
print('### hunks =', n)
