# -*- coding: utf-8 -*-
"""打印 v2412 两个锚点行的精确 repr（核对缩进用），并做 hit 计数预检。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
src = io.open(os.path.join(BASE, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
L = src.split('\n')

for i in (5243, 5244, 5245, 5246, 5345, 5346, 5347, 5348):
    print('L%-5d %r' % (i, L[i - 1]))

cand = L[5243] + '\n' + L[5244] + '\n'
print('anchor repr :', repr(cand))
print('anchor hits :', src.count(cand))
tail = L[5245] + '\n' + L[5246] + '\n'
print('neighbor    :', repr(tail))
print('neighbor hit:', src.count(tail))
