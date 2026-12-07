# -*- coding: utf-8 -*-
"""v2221 → v2265 kernel diff 概览：c3 路径（CSR<2,true>）有没有被后面的 c5 改动碰到。"""
import difflib
import io

A = r'ops\radius\v2221-s4pack-c4dma\op_kernel\radius.cpp'
B = r'ops\radius\v2265-c5-postS-ign\op_kernel\radius.cpp'
a = io.open(A, encoding='utf-8', newline='').read().split('\n')
b = io.open(B, encoding='utf-8', newline='').read().split('\n')
print('v2221 %d 行 / v2265 %d 行' % (len(a), len(b)))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
print('%-8s %-16s %-16s' % ('op', 'a[i1:i2]', 'b[j1:j2]'))
tot_add = tot_del = 0
for tag, i1, i2, j1, j2 in ops:
    tot_add += j2 - j1
    tot_del += i2 - i1
    print('%-8s L%d..%d (%d)   L%d..%d (%d)' % (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
print('合计 +%d / -%d' % (tot_add, tot_del))

# c3 关键符号在 v2265 里的行号
k = b
def find(pat, name, lim=8):
    hits = [i + 1 for i, l in enumerate(k) if pat in l]
    print('  %-34s %s' % (name, hits[:lim]))
print('== v2265 关键行 ==')
find('bool RadiusGlobalCSR(', 'RadiusGlobalCSR 定义')
find('cAcc', 'cAcc')
find('qsArm', 'qsArm')
find('spOK', 'spOK')
find('RadiusSortPoolG(', 'RadiusSortPoolG 调用')
find('RadiusCsrUB', 'RadiusCsrUB')
find('__syncthreads', 'sync?')
find('SyncAll(', 'SyncAll')
find('shHist', 'shHist')
