# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

a = '它们把"向量臂每块成本"夹在 `0.22–0.68 × （64 点复核）` 之间：'
b = '两者把"向量臂+门读 / 64 次复核"夹在 `0.23–1.46` 之间：'
print('A', s.count(a))
s = s.replace(a, b)

c = '见 §7.5。'
print('C', s.count(c))
s = s.replace(c, '见 §7.9。')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
