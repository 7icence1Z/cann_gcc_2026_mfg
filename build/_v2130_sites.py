# -*- coding: utf-8 -*-
"""[v2130] 只读：列出 RadiusGlobalCSR 里拟删/拟改的每一处（带 3 行上下文）。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = 'D:/cann_gcc_2026_mfg/ops/radius/v2122-t32-clean-c3c4c5/op_kernel/radius.cpp'
lines = io.open(P, encoding='utf-8', newline='').read().split('\n')
toks = ['kScal', 'gST', 'qInO0', 'qxInO1', 'qyInO1', 'qjInO1', 'cnInO1', 'useHalo', 'o1']
lo, hi = 3776, 5176
seen = set()
for i in range(lo, hi):
    if any(re.search(r'\b' + t + r'\b', lines[i]) for t in toks):
        print('%5d: %s' % (i + 1, lines[i].rstrip()[:170]))
