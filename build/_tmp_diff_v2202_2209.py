# -*- coding: utf-8 -*-
import difflib
import io
import os

PAR = os.path.join('ops', 'radius', 'v2202-c5-cidfold', 'op_kernel', 'radius.cpp')
PKG = os.path.join('ops', 'radius', 'v2209-us4-pubmin2', 'op_kernel', 'radius.cpp')
a = io.open(PAR, encoding='utf-8').read().split('\n')
b = io.open(PKG, encoding='utf-8').read().split('\n')
out = []
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for t, i1, i2, j1, j2 in sm.get_opcodes():
    if t == 'equal':
        continue
    out.append('==== %s  旧 L%d..%d (%d) -> 新 L%d..%d (%d)' %
               (t, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
    for ln in a[i1:i2]:
        out.append('  - ' + ln)
    for ln in b[j1:j2]:
        out.append('  + ' + ln)
io.open('build/_tmp_diff_2209.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('hunks =', len([1 for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']))
