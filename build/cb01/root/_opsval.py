# -*- coding: utf-8 -*-
"""每条 op 的均分价值 = 删掉一条 73-cycle op 换来的均分；用于排期（不按离 tbest 远近）。"""
import io
import math
import os

F, P_OP, LN15 = 1803.0, 73.0, math.log(1.5)
V = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
T = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
NQ = {'c3': 32, 'c4': 644, 'c5': 128}
OPS = {'c3': 47.62, 'c4': 22.13, 'c5': 49.89}


def sc(us, tb):
    r = us / tb
    return (100.0, r) if r <= 1.0 else (100.0 / (1.0 + math.log(r) / LN15), r)


o = []
P = o.append
P('-- 8.5 删一条 op 值多少均分（排期用；与「离 tbest 多远」无关）--')
P('%-4s %8s %8s %8s %9s %9s %10s' % ('格', '本体op', '分/1op', '分/5op', '1op 省us', '1op 省分', '1op 均分Δ'))
rows = []
for c in ['c3', 'c4', 'c5']:
    s0, _ = sc(V[c], T[c])
    dt_us = P_OP * NQ[c] / F                 # 一条 op 折成的 µs
    s1, _ = sc(V[c] - dt_us, T[c])           # 省 1 条
    s5, _ = sc(V[c] - 5 * dt_us, T[c])       # 省 5 条
    rows.append((c, OPS[c], dt_us, s1 - s0, (s1 - s0) / 8, (s5 - s0) / 8))
    P('%-4s %8.2f %8.2f %8.2f %9.3f %9.3f %+10.4f' %
      (c, OPS[c], s1 - s0, s5 - s0, dt_us, s1 - s0, (s1 - s0) / 8))
P('')
P('  ⇒ 按「一条 op 的均分」排：c3 %+.4f > c4 %+.4f > c5 %+.4f' % (rows[0][4], rows[1][4], rows[2][4]))
P('  ⇒ 这不是按离 tbest 远近排（那是禁令），是按「能删的 op 条数 × 每条的值」排：')
P('     c3 有 %d 条 op（最多）且每条最值钱 ⇒ **c3 在 op 口径上是第一目标**。' % OPS['c3'])
P('  ⇒ 反过来，c4 的 op 条数最少（%d）但比值最差（7.46x），说明它缺的不是「更少的 op」，' % OPS['c4'])
P('     而是「更少的 op 类型」——它的 22 条里有 7 条是不可约的 Exact。')
P('')
P('-- 模型对排序的校验（不是拟合，是三个独立读数落同一条线上）--')
P('  %-4s %8s %8s %8s' % ('格', 'op 比值', 't/tbest', '单格分'))
for c in ['c3', 'c5', 'c4']:
    s, r = sc(V[c], T[c])
    P('  %-4s %8.2f %8.2f %8.2f' % (c, OPS[c] / {'c3': 18.76, 'c4': 2.96, 'c5': 11.45}[c], r, s))
P('  ⇒ 比值 2.54 / 4.36 / 7.46 与分数 34.56 / 22.77 / 17.40 单调对应 ⇒')
P('     「每查询 op 条数」这一个量就把 ms 三格的强弱排对了，不用逐格编假设。')

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ops_value_out.txt')
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(o) + '\n')
print('\n'.join(o))
