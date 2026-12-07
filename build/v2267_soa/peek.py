# -*- coding: utf-8 -*-
"""按模式打印 v2265 kernel 片段（只读）。用法：python -B -X utf8 build/v2267_soa/peek.py PATTERN [ctx]"""
import io
import re
import sys

PKG = 'ops/radius/v2265-c5-postS-ign/op_kernel/radius.cpp'
pat = sys.argv[1]
ctx = int(sys.argv[2]) if len(sys.argv) > 2 else 3
t = io.open(PKG, encoding='utf-8', newline='').read().split('\n')
rx = re.compile(pat)
idx = [i for i, l in enumerate(t) if rx.search(l)]
print('matches =', len(idx))
last = -10 ** 9
for i in idx:
    lo, hi = max(0, i - ctx), min(len(t), i + ctx + 1)
    if lo <= last:
        lo = last + 1
    if lo >= hi:
        continue
    print('-' * 100)
    for k in range(lo, hi):
        print('%s%6d| %s' % ('>>' if k == i else '  ', k + 1, t[k][:200]))
    last = hi - 1
