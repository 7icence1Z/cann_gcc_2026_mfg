# -*- coding: utf-8 -*-
"""临时查看脚本：定位 `qy0/qy1.SetValue` 两处上下文（只读）。"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
p = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub', 'op_kernel', 'radius.cpp')
s = io.open(p, encoding='utf-8').read()
a = ('                    qy0.SetValue((uint32_t)q, yf[0]);\n'
     '                    qy1.SetValue((uint32_t)q, yf[1]);')
i = 0
while True:
    j = s.find(a, i)
    if j < 0:
        break
    ln = s[:j].count('\n') + 1
    print('--- line', ln)
    print(s[max(0, j - 500):j + 160])
    i = j + 1
