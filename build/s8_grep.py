# -*- coding: utf-8 -*-
"""s8 · 只读探针：在 `RadiusSmallDirect` 体内找所有以 4 / NBB / Tb / rem / asw 为界的假设。"""
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2354-ubal'
L = open('ops/radius/%s/op_kernel/radius.cpp' % PKG, encoding='utf-8').read().splitlines()
print('[%s] total lines=%d' % (PKG, len(L)))
for i in range(2300, 2951):
    l = L[i - 1]
    if re.search(r'\[4\]|<\s*4u?\b|<=?\s*4u?\b|NBB|\bTb\b|\bTbL\b|\brem\b|asw|yy0|yy1|yy2|selCnt', l):
        print(i, l[:160])
