# -*- coding: utf-8 -*-
"""build/c4abs/score.py —— c4 预登记换算（四步法：比值 -> /0.405465 -> +1 -> 100/）。

基线：415.463 us <-> 单格 19.62（均分 = 单格/8）。反解 tbest_c4。
"""
import math

LN15 = math.log(1.5)
BASE_US = 415.463
BASE_SCORE = 19.62
TB = BASE_US / math.exp((100.0 / BASE_SCORE - 1.0) * LN15)


def sc(t):
    return 100.0 / (1.0 + math.log(t / TB) / LN15)


print('tbest_c4 = %.4f us  (由 415.463 <-> 19.62 反解)' % TB)
print('回代: %.4f' % sc(BASE_US))
print()
print('| T (us) | 比值 | 单格 | 均分(=单格/8) |')
print('|---|---|---|---|')
for t in (200, 230, 250, 260, 270, 280, 290, 300, 310, 320, 340, 365, 385, 400, 415.463):
    s = sc(t)
    print('| %.1f | %.3f | %.2f | %.2f |' % (t, t / TB, s, s / 8.0))
