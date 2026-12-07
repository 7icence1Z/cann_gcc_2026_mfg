# -*- coding: utf-8 -*-
"""Δ 预测：四步算分（比值 -> ÷ln1.5 -> +1 -> 100÷），两端各算一遍再相减。"""
import math

LN15 = math.log(1.5)
TB = [5.130, 4.450, 30.554, 77.606, 58.199, 30.931, 5.197, 4.507]
BASE = [6.59, 6.674, 63.44, 426.9, 199.5, 187.3, 7.03, 7.024]   # 窗口归一 v2561-nettab
NAME = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
CAP = [-0.263, 0.0, 0.0, 0.0, 0.0, 0.0, -0.083, 0.0]            # v2556 判题实测 cap 效应


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def table(scale, tag):
    print('=' * 96)
    print('%s    (cap 效应 × %.2f)' % (tag, scale))
    print('%-4s %9s %9s %8s %8s %8s %7s %7s' % ('cell', 't_base', 't_pred', 't/tb', 's_base', 's_pred', 'd_cell', 'd_mean'))
    tot_b = 0.0
    tot_p = 0.0
    rows = []
    for i in range(8):
        tb = BASE[i]
        tp = tb + CAP[i] * scale
        sb, sp = sc(tb, TB[i]), sc(tp, TB[i])
        tot_b += sb
        tot_p += sp
        rows.append((NAME[i], tb, tp, tp / TB[i], sb, sp, sp - sb, (sp - sb) / 8.0))
        print('%-4s %9.3f %9.3f %8.4f %8.2f %8.2f %+7.2f %+7.3f' % rows[-1])
    print('mean_base = %.4f   mean_pred = %.4f   Δ均分 = %+.4f' % (tot_b / 8, tot_p / 8, (tot_p - tot_b) / 8))
    return rows, tot_b / 8, tot_p / 8


r0, m0, m1 = table(1.0, 'A. cap 全额兑现（主预测）')
r1, _, m2 = table(0.5, 'B. cap 只兑现一半（下界）')
r2, _, m3 = table(0.0, 'C. cap 零兑现（= v2561 基线，关线情形）')
print('=' * 96)
print('A %.4f  B %.4f  C %.4f' % (m1, m2, m3))

print('\n---- 窗口计 c2 三种漂移下的归一化判据（读数为本机 6.674 的无漂移假设）----')
for drift in (0.0, 0.03, -0.03):
    print('c2 漂移 %+5.1f%%  归一因子 k = 1/%.4f = %.4f  => 成 界线 c1 ≤ %.3f / c7 ≤ %.3f / c8 ≤ %.3f' % (
        drift * 100, 1 + drift, 1.0 / (1 + drift),
        6.46 * (1 + drift), 6.93 * (1 + drift), 7.15 * (1 + drift)))

print('\n---- 逐格 Δ 换算成"倍数降低"----')
for i in range(8):
    print('%s  t/tbest %.4f -> %.4f   (降低 %.2f%%)' % (
        NAME[i], BASE[i] / TB[i], (BASE[i] + CAP[i]) / TB[i], 100.0 * CAP[i] / BASE[i]))
