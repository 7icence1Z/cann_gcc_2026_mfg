# -*- coding: utf-8 -*-
"""ceiling.py —— 用实测相邻对数反算 c4「行写回批量」的**天花板**（四步计分）。"""
import math

TB, L15, T0, BUD, B2 = 80.106, math.log(1.5), 416.983, 3957.0, 1317.0


def score(t):
    return 100.0 / (1.0 + math.log(t / TB) / L15)


def show(tag, pair, rows):
    s0 = score(T0)
    s1 = score(T0 * (1.0 - B2 * (float(pair) / rows) / BUD))
    print('%-34s 可合并 %4d/%4d = %.2f%%  ⇒ c4 %.1f µs  单格 %.2f→%.2f  均分 %+.4f'
          % (tag, pair, rows, 100.0 * pair / rows, T0 * (1.0 - B2 * (pair / float(rows)) / BUD),
             s0, s1, (s1 - s0) / 8.0))


show('判题压测形 (n15350 m7585 k32)', 97, 7585)
show('真形 (n24025 m7585 k64)', 99, 7585)
show('到达序相邻对（判题压测形）', 7, 7585)
show('假想：若每核 n=190 且**全连续**', 7585, 7585)
