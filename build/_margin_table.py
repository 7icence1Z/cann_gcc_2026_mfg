# -*- coding: utf-8 -*-
"""八格的边际价值表：每 1% 提速 / 每 1 µs 提速值多少分。

score_c = 100 / (1 + ln(t_c/tbest_c)/ln1.5)
d(score)/d(ln t) = -100 / (ln1.5 * (1+x)^2),  x = ln(t/tbest)/ln1.5
⇒ 每「快 1%」得分 = |dscore/dln t| * 0.01
"""
import math

LN15 = 0.4054651
TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]
V648 = [8.670, 6.680, 67.969, 1301.435, 905.759, 413.536, 9.107, 7.690]


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


print("格   t(µs)      tbest    t/tb    分     每快1%(逐格分)  每1µs(逐格分)  每1µs(均分)")
rows = []
for i in range(8):
    t, tb = V648[i], TB[i]
    s = score(t, tb)
    x = math.log(t / tb) / LN15
    der = 100.0 / (LN15 * (1.0 + x) ** 2)      # 每单位 ln t 的分数变化
    per1pct = der * 0.01
    per1us = der / t
    rows.append((i + 1, t, tb, t / tb, s, per1pct, per1us, per1us / 8.0))
    print("c%-2d %9.3f  %7.3f  %6.2f  %6.2f      %6.3f          %7.4f       %7.4f" % (
        i + 1, t, tb, t / tb, s, per1pct, per1us, per1us / 8.0))

print()
print("=== 若把某格压到 tbest（100 分）能拿多少均分 ===")
for r in rows:
    print("c%-2d %9.3f -> %7.3f  ⇒ 逐格 +%6.2f ⇒ 均分 +%5.2f" % (
        r[0], r[1], r[2], 100.0 - r[4], (100.0 - r[4]) / 8.0))

print()
print("=== 每格「+1 均分」需要多少提速（绝对 µs 与倍数）===")
for r in rows:
    need_pct = 1.0 * 8.0 / r[5]          # 需要快多少 %
    newt = r[1] / (1.0 + need_pct / 100.0)
    print("c%-2d 需快 %6.2f%%  ⇒ %9.3f -> %9.3f µs（倍数 %.3f）" % (
        r[0], need_pct, r[1], newt, r[1] / newt))

print()
print("=== 每 10% 提速的均分收益（排序用）===")
for r in sorted(rows, key=lambda z: -z[5]):
    print("c%-2d  每 10%% 提速 ⇒ 均分 +%.3f" % (r[0], r[5] * 10 / 8.0))
