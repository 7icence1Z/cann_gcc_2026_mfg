# -*- coding: utf-8 -*-
"""brace-depth probe: 找出「顶层声明却不在深度 0」的位置（= 前面少了一个 }）"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

DQ = chr(34)
SQ = chr(39)


def scan(p):
    L = io.open(p, encoding='utf-8', newline='').read().split('\n')
    d = 0
    res = []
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
        if re.match(r'^(template|__aicore__|struct|class)', l):
            res.append((i, d, l[:70]))
        d += cs.count('{') - cs.count('}')
    return d, res


for p in sys.argv[1:]:
    d, res = scan(p)
    print('%s  final_depth=%d' % (p, d))
    for i, dd, t in res:
        if dd != 0:
            print('   depth=%d  L%d | %s' % (dd, i, t))
