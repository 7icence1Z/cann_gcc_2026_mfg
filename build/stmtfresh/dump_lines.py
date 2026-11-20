# -*- coding: utf-8 -*-
"""Print byte-exact raw content of selected lines of data/statements.md.

Line-number convention: raw-LF (newline='') -> split on b'\n'. This is the
same convention grep / read tool use. Line 242 == '## 04 点云计算：Radius'.
"""
import io
import sys

P = 'data/statements.md'
TARGETS = [242, 243, 245, 247, 249, 251, 252, 253, 254, 255, 256, 257, 258,
           259, 261, 263, 265, 266, 267, 268, 269, 271, 273, 275, 277, 278,
           279, 281, 291, 293, 295, 297, 299, 300, 301, 302, 304, 306, 308,
           310, 311, 312]

raw = io.open(P, 'rb').read()
lines = raw.split(b'\n')
print('total raw-LF lines =', len(lines))
for n in TARGETS:
    if n - 1 < len(lines):
        print('%d\t%s' % (n, repr(lines[n - 1])))
    else:
        print('%d\t<out of range>' % n)

# sanity: which convention?
print('---')
for i, ln in enumerate(lines, 1):
    if b'04' in ln and b'Radius' in ln:
        print('Radius header found at raw-LF line', i, repr(ln))
sys.stdout.flush()
