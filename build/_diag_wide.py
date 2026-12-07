# -*- coding: utf-8 -*-
"""诊断: 四段 bbox 全部放宽成整组 bbox(构造上必为超集)。PASS => bbox 太紧; DIFF => 数据通路 bug。"""
import io, sys

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
mode = sys.argv[1] if len(sys.argv) > 1 else 'wide'

if mode == 'wide':
    OLD = "            Maxs(v, pl, blo[k][d], al);"
    NEW = "            Maxs(v, pl, mn[d], al);"
    OLD2 = "            Mins(v, v, bhi[k][d], al);"
    NEW2 = "            Mins(v, v, mx[d], al);"
else:
    OLD = "            Maxs(v, pl, mn[d], al);"
    NEW = "            Maxs(v, pl, blo[k][d], al);"
    OLD2 = "            Mins(v, v, mx[d], al);"
    NEW2 = "            Mins(v, v, bhi[k][d], al);"
assert s.count(OLD) == 1 and s.count(OLD2) == 1, (s.count(OLD), s.count(OLD2))
s = s.replace(OLD, NEW).replace(OLD2, NEW2)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('mode', mode, 'applied')
