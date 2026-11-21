#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build/_score_thresh.py -- 每格「要涨多少分需要砍多少 µs」的门槛表（纯算术，零额度）

口径：
  score_c = 100 / (1 + ln(t_c / tbest_c) / ln 1.5)
  dscore/dt = -100 / (t * ln1.5 * (1 + ln(t/tbest)/ln1.5)^2)
  ⇒ 每格「砍 1 µs 换多少分」= |dscore/dt|
  ⇒ 「均值 +0.5」需要某格砍多少 µs（= 0.5*8 / |dscore/dt|，即单格补 4 分）

用法：python -X utf8 -B build/_score_thresh.py [t1 t2 ... t8]
      不给参数就用台账里最近一次的完整读数。
"""
from __future__ import annotations

import math
import sys

TBEST = [6.660, 4.673, 35.377, 103.879, 88.281, 58.321, 6.713, 5.013]
# v468 记录（8 格全部来自 v468-mixaiv/NOTES.md §8 的实测表，均分 23.494）
T_NOW = [18.163, 15.440, 71.334, 1342.673, 937.005, 457.719, 17.933, 19.157]
LN15 = math.log(1.5)


def score(t: float, tb: float) -> float:
    if t <= tb:
        return 100.0
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def dscore_dt(t: float, tb: float) -> float:
    """|dscore/dt|，单位 分/µs（t > tb 时）"""
    if t <= tb:
        return float("inf")
    k = 1.0 + math.log(t / tb) / LN15
    return 100.0 / (t * LN15 * k * k)


def cut_for_points(t: float, tb: float, pts: float) -> float:
    """精确解：要把该格分数提高 pts 分，t 需要砍掉多少 µs（二分，不用线性化）"""
    if t <= tb:
        return 0.0
    target = score(t, tb) + pts
    if target >= 100.0:
        return t - tb
    lo, hi = tb, t
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if score(mid, tb) > target:
            lo = mid
        else:
            hi = mid
    return t - 0.5 * (lo + hi)


def main() -> int:
    ts = [float(x) for x in sys.argv[1:]] if len(sys.argv) > 1 else list(T_NOW)
    if len(ts) != 8:
        print("need 8 numbers, got %d" % len(ts))
        return 2
    print("cell   t_us      tbest    t/tbest   score   |dscore/dt|   d_us for +4pt   d_us for +1pt")
    tot = 0.0
    rows = []
    for i, (t, tb) in enumerate(zip(ts, TBEST), 1):
        s = score(t, tb)
        d = dscore_dt(t, tb)
        d4 = cut_for_points(t, tb, 4.0)   # 精确解（均值 +0.5）
        d1 = cut_for_points(t, tb, 1.0)
        tot += s
        rows.append((i, t, tb, t / tb, s, d, d4, d1))
        print("c%-2d  %9.3f  %8.3f  %6.2fx  %6.2f   %10.4f      %8.2f µs      %7.2f µs"
              % (i, t, tb, t / tb, s, d, d4, d1))
    print("-" * 96)
    print("mean score = %.3f   (ceiling 95.05)" % (tot / 8.0))
    print()
    print("读法：`d_us for +4pt` = 该格**精确**砍掉这么多 µs，均分 +0.5（二分求解，不是线性化）。")
    print("      砍不动（>30% 的 t）的格子，只能靠换算法/换结构，靠调参没戏。")
    print()
    rows_sorted = sorted(rows, key=lambda r: -r[5] * r[1] * 0.10)
    print("按「同样砍 10% 时间哪个格子分涨最多」排序：")
    for i, t, tb, ratio, s, d, d4, d1 in rows_sorted:
        g = score(t * 0.9, tb) - s
        print("  c%-2d  砍 10%%(=%.1f µs) ⇒ 本格 +%.2f 分 ⇒ 均值 +%.3f" % (i, t * 0.10, g, g / 8.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
