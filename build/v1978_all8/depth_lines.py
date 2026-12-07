# -*- coding: utf-8 -*-
"""逐行打印 brace 深度（含 #ifdef 标记），用于定位少/多一个大括号"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
p = sys.argv[1]
a = int(sys.argv[2])
b = int(sys.argv[3])
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
DQ = chr(34)
SQ = chr(39)
d = 0
inblk = False
for i, l in enumerate(L, 1):
    j = 0
    n = len(l)
    code = []
    while j < n:
        if inblk:
            k = l.find('*/', j)
            if k < 0:
                j = n
                break
            inblk = False
            j = k + 2
            continue
        c = l[j]
        if c == '/' and j + 1 < n and l[j + 1] == '/':
            break
        if c == '/' and j + 1 < n and l[j + 1] == '*':
            inblk = True
            j += 2
            continue
        if c == DQ or c == SQ:
            q = c
            j += 1
            while j < n and l[j] != q:
                if l[j] == chr(92):
                    j += 1
                j += 1
            j += 1
            continue
        code.append(c)
        j += 1
    cs = ''.join(code)
    dd = cs.count('{') - cs.count('}')
    if a <= i <= b:
        print('%5d %+d -> %d | %s' % (i, dd, d + dd, l[:90]))
    d += dd
