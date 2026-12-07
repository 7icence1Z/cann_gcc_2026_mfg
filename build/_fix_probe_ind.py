# -*- coding: utf-8 -*-
import io, ast
P = 'build/c5arm_probe.py'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')
i = next(k for k, t in enumerate(L) if '[CNT] ' in t)
line = L.pop(i)
target = "            print('')"
j = next(k for k, t in enumerate(L) if k > i and t == target)
L.insert(j, line)
s = '\n'.join(L)
ast.parse(s)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('syntax OK; [CNT] moved to line', j + 1)
