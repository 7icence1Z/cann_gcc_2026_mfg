# -*- coding: utf-8 -*-
import io
import sys

P = 'ops/radius/v2583-c3beat/op_kernel/radius.cpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')
rng = []
for a in sys.argv[1:]:
    s, e = a.split('-')
    rng.append((int(s), int(e)))
for s, e in rng:
    for i in range(s, e + 1):
        print('%d\t%r' % (i, L[i - 1]))
