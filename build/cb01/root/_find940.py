# -*- coding: utf-8 -*-
"""找 FACTS.md 里 v940-c2vec 的同口径逐格 µs（要 8 个数一套）。"""
import io, re

t = io.open('FACTS.md', encoding='utf-8', newline='').read()
L = t.split('\n')

# 所有提到 v940 且带一串 8 个浮点的行
pat = re.compile(r'(v940[^\n]{0,120}?\n?)')
num8 = re.compile(r'(\d{1,4}\.\d{2,3})[ /,、]+(\d{1,3}\.\d{2,3})[ /,、]+(\d{1,3}\.\d{2,3})[ /,、]+(\d{1,5}\.\d{2,3})[ /,、]+(\d{1,5}\.\d{2,3})[ /,、]+(\d{1,4}\.\d{2,3})[ /,、]+(\d{1,4}\.\d{2,3})[ /,、]+(\d{1,4}\.\d{2,3})')

hits = []
for i, l in enumerate(L, 1):
    if 'v940' in l and num8.search(l):
        hits.append((i, l))
print('== 行内含 v940 且含 8 连浮点：%d 条 ==' % len(hits))
for i, l in hits[:12]:
    print('%6d  %s' % (i, l[:230]))

print()
print('== 含 33.595 的行 ==')
for i, l in enumerate(L, 1):
    if '33.595' in l:
        print('%6d  %s' % (i, l[:230]))
