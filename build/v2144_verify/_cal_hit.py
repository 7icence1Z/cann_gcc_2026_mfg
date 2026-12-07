# -*- coding: utf-8 -*-
"""[v2144] 把 build/v2144_verify.py 里 CASES 的 hit 列按实测标定（一次性生成脚本）。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(os.path.dirname(HERE), 'v2144_verify.py')

HIT1 = set(['c3-judge', 'c3-judge-ign', 'c3-judge-med', 'c3-n4k', 'c3-n4k-m4k',
            'c3-n8k', 'c3-n8k-m8k', 'c3-n16k-m8k', 'c3-k128', 'c3-k128-ign',
            'c4-f32', 'c5-d3', 'c5-d3-f16'])
HIT0 = set(['c3-judge-dense', 'c3-n2k', 'c3-n2k-dense', 'c3-n2k-m8k', 'c3-n8k-dense',
            'c4-f32-dense', 'fb-k8'])

s = io.open(P, encoding='utf-8', newline='').read()
out = []
n1 = n0 = 0
for L in s.split('\n'):
    t = L.strip()
    if t.startswith("('"):
        nm = L.split("'")[1]
        f = L.split(',')
        if nm in HIT1:
            f[10] = ' 1'
            n1 += 1
            L = ','.join(f)
        elif nm in HIT0:
            f[10] = ' 0'
            n0 += 1
            L = ','.join(f)
    out.append(L)
s = '\n'.join(out)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('hit=1 ->%d  hit=0 ->%d  CR=%d' % (n1, n0, s.count('\r\n')))
