# -*- coding: utf-8 -*-
import io
import re
import sys

p = sys.argv[1] if len(sys.argv) > 1 else 'build/v1997_sort32/arm.inc'
t = io.open(p, encoding='utf-8', newline='').read()
d = 0
for i, l in enumerate(t.split('\n'), 1):
    s = re.sub(r'//.*$', '', l)
    s = re.sub(r'"(\\.|[^"\\])*"', '""', s)
    dd = s.count('(') - s.count(')')
    if dd:
        d += dd
        print('%4d d=%+2d cum=%+2d %s' % (i, dd, d, l[:120]))
print('FINAL', d)
