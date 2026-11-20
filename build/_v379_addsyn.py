# -*- coding: utf-8 -*-
"""把 v379-c3pack 加进 _syn_new.py 的 PKGS。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_syn_new.py'
t = io.open(P, encoding='utf-8').read()
a = "    ('v379-slim',       r'D:\\cann_gcc_2026_mfg\\ops\\radius\\v379-slim\\op_kernel\\radius.cpp'),"
assert t.count(a) == 1, t.count(a)
b = a + "\n    ('v379-c3pack',     r'D:\\cann_gcc_2026_mfg\\ops\\radius\\v379-c3pack\\op_kernel\\radius.cpp'),"
t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('added')
