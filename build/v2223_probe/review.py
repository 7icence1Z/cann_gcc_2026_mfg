# -*- coding: utf-8 -*-
"""最终 diff 审阅：打印 v2220 -> v2223 的完整改动块（只有一处）。"""
import difflib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack', 'op_kernel', 'radius.cpp')
B = os.path.join(ROOT, 'ops', 'radius', 'v2223-c4c5-break', 'op_kernel', 'radius.cpp')
a = io.open(A, encoding='utf-8', newline='').read().split('\n')
b = io.open(B, encoding='utf-8', newline='').read().split('\n')
n = 0
for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
    if tag == 'equal':
        continue
    n += 1
    print('### hunk %d  [%s]  base L%d-%d  ->  new L%d-%d' % (n, tag, i1 + 1, i2, j1 + 1, j2))
    for k in range(max(0, i1 - 2), min(len(a), i2 + 2)):
        print('  -%5d %s' % (k + 1, a[k][:150]))
    print('  ' + '-' * 70)
    for k in range(max(0, j1 - 2), min(len(b), j2 + 2)):
        print('  +%5d %s' % (k + 1, b[k][:150]))
    print()
print('hunktotal=%d  base_lines=%d new_lines=%d' % (n, len(a), len(b)))
