# -*- coding: utf-8 -*-
"""v379 第七轮瘦身：最后 42 B。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

a = ('                //   src0 = ixs（[v379] 起表值 4e）⇒ sel[r] = 第 r 个命中的**字节偏移**（升序）；\n'
     '                //   块内下标 = sel[r] >> 2。')
b = '                //   src0 = ixs（[v379] 起值 4e）⇒ sel[r] = 第 r 个命中的字节偏移；下标 = sel[r] >> 2。'
assert t.count(a) == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(t.replace(a, b))
print('patched')
