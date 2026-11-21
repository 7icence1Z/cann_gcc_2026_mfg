# -*- coding: utf-8 -*-
"""定位「计数探针写不进 GM」的最小实验：X 列 = _dbg_radius.cpp（探针循环里额外两条直写 GM 哨兵）。"""
import os
import sys
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f2ab

f2ab.KERN['X'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dbg_radius.cpp')
f2ab.PKG['X'] = ('', False, [])
f2ab.EXE.clear()
exX = f2ab.exe_for('X')

# 用最小可进臂形状：n=300 m=8 K=64 r=20（前一步已证这一档探针在旧版上确实写出了数）
name, meta, c = f2ab.case_of('dbg-n300-m8-k64', 300, 8, 2, 64, 20.0, seed=7)
outX = os.path.join(f2ab.OUTD, 'dbg.X.txt')
outB = os.path.join(f2ab.OUTD, 'dbg.B.txt')
exB = f2ab.exe_for('B')
rx, ex_ = f2ab.run(exX, c, outX)
rb, eb = f2ab.run(exB, c, outB)
print('rc X', rx, '| rc B', rb)
print('STAT X', eb and '', ex_ and ex_.strip().replace('\n', ' | '))
print('STAT B', eb.strip().replace('\n', ' | '))
if rx:
    t = rx.split()
    E = int(t[0])
    o0 = [int(x) for x in t[1:1 + E]]
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    print('o0[0:6] ', o0[:6])
    print('o1[0:6] ', o1[:6])
    print('o0[3]   ', o0[3], '  o1[2]', o1[2], '  （-777000-q / -777500-q ⇒ 探针循环可达）')
    print('o0[K+3] ', o0[64 + 3])
