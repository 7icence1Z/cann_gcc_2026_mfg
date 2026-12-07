# -*- coding: utf-8 -*-
import io
P = 'D:/cann_gcc_2026_mfg/ops/radius/v2114-c6-csr-true/NOTES.md'
t = io.open(P, encoding='utf-8').read()
t = t.replace('110 行改动', '117 行改动').replace('110 行差分', '117 行差分')
io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(t)
print('110 left:', t.count('110 行'))