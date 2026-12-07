# -*- coding: utf-8 -*-
"""_pre.py —— 预登记算账：cycle/查询 -> µs -> 单格分 -> 均分（两端各算一遍再相减）。"""
import io
import math

LN15 = 0.4054651081
GHZ = 1.803e3          # MHz == cycle/µs
TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
BASE = {'c1': 8.850, 'c2': 7.240, 'c7': 8.983, 'c8': 7.297}
QPC = {'c1': 3.75, 'c2': 1.0, 'c7': 3.75, 'c8': 1.0}   # 每核查询数（c1 m=75/B=20；c2/c8 m=20/B=20）


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def table(cyc_per_q, label):
    rows = []
    tot_d = 0.0
    for c in ('c1', 'c2', 'c7', 'c8'):
        us = cyc_per_q * QPC[c] / GHZ
        t2 = BASE[c] - us
        s1, s2 = score(BASE[c], TB[c]), score(t2, TB[c])
        tot_d += s2 - s1
        rows.append('%s  t %.3f -> %.3f  (%+.3f µs)  单格 %6.3f -> %6.3f  %+.3f'
                    % (c, BASE[c], t2, t2 - BASE[c], s1, s2, s2 - s1))
    rows.append('Σ 单格增量 = %+.3f  ⇒  均分增量 = %+.4f' % (tot_d, tot_d / 8.0))
    return '%s\n%s' % (label, '\n'.join('  ' + r for r in rows))


out = []
out.append('== 每查询省 cycle -> 均分（两端各算一遍）==')
# ① 本包实际实现：只做 u0。u0 的 SetValue 7.4 × 32 命中 = 236.8；新增 2 条向量 op = 146
out.append(table(7.4 * 32 - 2 * 73, '① 本包（u0 整行向量写）: 省 7.4×32 − 2×73 = %.1f cycle/查询' % (7.4 * 32 - 2 * 73)))
# ② lead 给的上界：整条逐命中链 768 − 292 = 476
out.append(table(476.0, '② lead 上界（u0+u1 都向量化且只付 292）: 省 476 cycle/查询'))
# ③ 若 u1 也做（5 op = 365，省 7.4×32）
out.append(table(7.4 * 32 - 5 * 73, '③ u1 也向量化（5 op）: 省 7.4×32 − 5×73 = %.1f cycle/查询' % (7.4 * 32 - 5 * 73)))
# ④ 打平点
out.append('打平点：u0-only 需 nw >= %.1f；u1-included 需 nw >= %.1f（kk=32 时后者永远不可能）'
           % (2 * 73 / 7.4, 5 * 73 / 7.4))
io.open(r'build\cb01\perhit\_pre.txt', 'w', encoding='utf-8', newline=chr(10)).write('\n'.join(out))
print('ok')
