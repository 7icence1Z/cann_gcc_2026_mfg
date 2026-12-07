# -*- coding: utf-8 -*-
import difflib, io, sys
A = io.open('ops/radius/v2104-combo-c3c6-csr/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
B = io.open('ops/radius/v2106-csr-runmerge-firstk/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    n += (j2 - j1)
    print('### %s  old %d-%d -> new %d-%d  (%+d/%+d lines)' % (tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
    for k in range(j1, j2):
        print('%5d| %s' % (k + 1, B[k]))
print('### total added/changed lines =', n)
