# -*- coding: utf-8 -*-
"""诊断二: 机制整体关闭(Exact4 立刻 return false), 只验 cbase=0 重定向有没有伤到原路。
   mode=off  -> 关闭机制   mode=on -> 恢复"""
import io, sys

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
mode = sys.argv[1]

# 先把 bbox 恢复成窄盒
if s.count('Maxs(v, pl, mn[d], al);') == 1:
    s = s.replace('Maxs(v, pl, mn[d], al);', 'Maxs(v, pl, blo[k][d], al);')
    s = s.replace('Mins(v, v, mx[d], al);', 'Mins(v, v, bhi[k][d], al);')
    print('bbox -> narrow')

G_ON = "    if (DD != 3 || nq < 12 || used < 256 || used > u.slab) { return false; }"
G_OFF = "    if (true) { return false; }   // DIAG: 机制整体关闭"
if mode == 'off':
    assert s.count(G_ON) == 1
    s = s.replace(G_ON, G_OFF)
else:
    assert s.count(G_OFF) == 1
    s = s.replace(G_OFF, G_ON)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('mode', mode)
