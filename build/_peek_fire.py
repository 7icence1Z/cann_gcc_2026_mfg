# -*- coding: utf-8 -*-
import io
p = 'build/overnight/FIRE_1119.md'
t = io.open(p, encoding='utf-8', newline='').read()
print(len(t.splitlines()), 'lines')
print('---TAIL---')
print(t[-3000:])
