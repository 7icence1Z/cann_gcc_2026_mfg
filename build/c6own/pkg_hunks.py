# -*- coding: utf-8 -*-
"""列出 v2471-c6ydma 相对 v2335-us4-fma 的 hunk（新文件行号 + 内容），供 NOTES 精确定位。"""
import difflib
import io
import os
import re

R = r'D:\cann_gcc_2026_mfg'
b = os.path.join(R, 'ops', 'radius', 'v2335-us4-fma', 'op_kernel', 'radius.cpp')
n = os.path.join(R, 'ops', 'radius', 'v2471-c6ydma', 'op_kernel', 'radius.cpp')
A = io.open(b, encoding='utf-8', newline='').read().split('\n')
B = io.open(n, encoding='utf-8', newline='').read().split('\n')
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
navail = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    print('== %s  旧 L%d-%d  ->  新 L%d-%d ==' % (tag, i1 + 1, i2, j1 + 1, j2))
    for ln in B[j1:j2]:
        print('  + %s' % ln)
    for ln in A[i1:i2]:
        print('  - %s' % ln)
print()
print('变更总行数: +%d / -%d' % (
    sum(j2 - j1 for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal'),
    sum(i2 - i1 for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal')))
print('工作区行:')
for i, ln in enumerate(io.open(os.path.join(R, 'ops', 'radius', 'v2471-c6ydma',
                                            'op_host', 'radius.cpp'), encoding='utf-8')):
    if 'currentWorkspace' in ln:
        print('  L%d: %s' % (i + 1, ln.strip()))
