# -*- coding: utf-8 -*-
"""v1690-wsprobe 的预登记算术：把「若 workspace 真按 +920~1020 µs 计费」翻译成逐格分数。

四步（AGENTS §0.7(b)）：比值 → ÷ln1.5 → +1 → 100÷。
tbest 真源 = ALLROADS.md §0 那一套（唯一在本文档里自带的一组）。
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')
LN15 = 0.405465
TB = {'c1': 5.130, 'c2': 4.527, 'c3': 32.367, 'c4': 85.356,
      'c5': 67.390, 'c6': 38.860, 'c7': 5.197, 'c8': 4.660}
BASE = {'c1': 8.850, 'c2': 7.240, 'c3': 69.754, 'c4': 584.988,
        'c5': 266.638, 'c6': 385.774, 'c7': 8.983, 'c8': 7.297}
WS = {'c1': 0, 'c2': 0, 'c3': 0, 'c4': 0, 'c5': 0, 'c6': 0, 'c7': 4 << 20, 'c8': 256 << 10}


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


print('格  ws(B)      基线µs   t/tbest  基线分 | 假设A:新µs→新分   | 假设B:新µs→新分(Δ)')
for c in ['c1', 'c2', 'c7', 'c8']:
    b = BASE[c]
    s0 = score(b, TB[c])
    dA = 3.0 if c in ('c7', 'c8') else 0.0
    dB = 920.0 if c == 'c7' else (1020.0 if c == 'c8' else 0.0)
    sA = score(b + dA, TB[c])
    sB = score(b + dB, TB[c])
    print('%-3s %-9s %8.3f  %6.2f×  %6.2f  | %9.3f → %6.2f | %10.3f → %6.2f (%+.2f)'
          % (c, WS[c], b, b / TB[c], s0, b + dA, sA, b + dB, sB, sB - s0))

s_now = sum(score(BASE[c], TB[c]) for c in TB) / 8.0
s_B = sum(score(BASE[c] + (920.0 if c == 'c7' else 1020.0 if c == 'c8' else 0.0), TB[c])
          for c in TB) / 8.0
s_A = sum(score(BASE[c] + (3.0 if c in ('c7', 'c8') else 0.0), TB[c]) for c in TB) / 8.0
print('\n均分（按上面这套 tbest 现算）: 基线 %.3f → 假设A %.3f → 假设B %.3f' % (s_now, s_A, s_B))
print('最坏情形代价 = %.2f 分' % (s_B - s_now))
print('\n[对照] ALLROADS §0 的分数列是 c1 40.3 / c2 45.2 / c7 40.0 / c8 44.6；'
      '用本文这套 tbest 现算得 %s（说明它的分数列与 tbest 列不是同一组，'
      '本文一律用现算值，不抄它的分数列）'
      % ['%.1f' % score(BASE[c], TB[c]) for c in ('c1', 'c2', 'c7', 'c8')])
