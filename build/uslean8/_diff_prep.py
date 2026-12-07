# -*- coding: utf-8 -*-
"""逐行 diff 父包 vs 本包 kernel，确认只有唯一变量那两处。"""
import io
import difflib

a = io.open('ops/radius/v2335-us4-fma/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
b = io.open('ops/radius/v2475-us4prep/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
n_add = n_del = n_hunk = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    n_hunk += 1
    n_del += i2 - i1
    n_add += j2 - j1
    print('--- hunk %d: %s  parent L%d-L%d -> cand L%d-L%d' % (n_hunk, tag, i1 + 1, i2, j1 + 1, j2))
    for ln in a[i1:i2]:
        print('   - ' + ln[:110])
    for ln in b[j1:j2]:
        print('   + ' + ln[:110])
print('SUMMARY hunks=%d del=%d add=%d' % (n_hunk, n_del, n_add))
