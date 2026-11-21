# -*- coding: utf-8 -*-
"""单跑 E 列（v504-f2count）一个用例，直接看 o0/o1 头部，判断探针到底写没写。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f2ab

exE = f2ab.exe_for('E')
exA = f2ab.exe_for('A')
name, n, m, K, r = 'bnd-n2048-m33-k64', 2048, 33, 64, 6.0
nm, meta, c = f2ab.case_of(name, n, m, 2, K, r, seed=7)
re_, ee = f2ab.run(exE, c, os.path.join(f2ab.OUTD, 'x6.E.txt'))
ra, _ = f2ab.run(exA, c, os.path.join(f2ab.OUTD, 'x6.A.txt'))
for tag, raw in (('E', re_), ('A', ra)):
    t = raw.split()
    E = int(t[0])
    o0 = [int(x) for x in t[1:1 + E]]
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    print(tag, 'E=', E, 'o0[0:8]=', o0[:8], 'o1[0:8]=', o1[:8])
    print(tag, 'o0[64:72]=', o0[64:72], 'o1[64:72]=', o1[64:72])
print('--- stderr tail ---')
print('\n'.join([ln for ln in (ee or '').split('\n')[-12:]]))
