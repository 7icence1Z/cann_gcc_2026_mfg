# -*- coding: utf-8 -*-
# build/entrystall/score.py —— 四步法记分 + 预登记表（只读，不改任何包）
# 用法: python -X utf8 -B build/entrystall/score.py
import math

L15 = math.log(1.5)


def sc(t, tb):
    """四步: 比值 -> ln -> /ln1.5 -> +1 -> 100/"""
    r = float(t) / float(tb)
    return 100.0 / (1.0 + math.log(r) / L15)


TB = dict(c1=5.130, c2=4.450, c3=30.554, c4=80.106,
          c5=58.754, c6=30.931, c7=5.197, c8=4.587)
OUR = dict(c1=6.890, c2=7.097, c3=61.149, c4=416.168,
           c5=196.011, c6=180.897, c7=7.057, c8=6.817)

print("== 基准（build/LEDGER_1205.md §9）==")
base = {}
for c in OUR:
    base[c] = sc(OUR[c], TB[c])
    print("  %-3s ours=%8.3f tbest=%7.3f ratio=%.3fx score=%6.2f" %
          (c, OUR[c], TB[c], OUR[c] / TB[c], base[c]))
print("  mean = %.3f" % (sum(base.values()) / 8.0))

print()
print("== 场景表：c1（base %.3f）==" % OUR['c1'])
for tag, d in [("任务前提 19x0.114 = -2.170", 2.170),
               ("实测上限 910B2 0.32 x1.55 = -0.500", 0.500),
               ("实测上限 910B2 原值 = -0.320", 0.320),
               ("只省 12 次 UB 读(89cy) = -0.049", 0.049),
               ("延后 2 字段(15cy) = -0.008", 0.008)]:
    t = OUR['c1'] - d
    s = sc(t, TB['c1'])
    print("  %-40s c1=%.3f 单格=%6.2f Δ单格=%+6.2f Δ均分=%+5.2f" %
          (tag, t, s, s - base['c1'], (s - base['c1']) / 8.0))

print()
print("== 场景表：c3（base %.3f）==" % OUR['c3'])
for tag, d in [("任务前提 40x0.4 = -16.0", 16.0),
               ("任务原文 -8.0", 8.0),
               ("实测上限 0.32 x1.55 = -0.50", 0.50),
               ("40 块同线读再翻倍 = -1.0", 1.0)]:
    t = OUR['c3'] - d
    s = sc(t, TB['c3'])
    print("  %-40s c3=%.3f 单格=%6.2f Δ单格=%+6.2f Δ均分=%+5.2f" %
          (tag, t, s, s - base['c3'], (s - base['c3']) / 8.0))

print()
print("== 反解：任务原文的 79.6 / 73.0 / 44.1 / +2.72 / +1.89 对应哪个 t ==")
for s in (79.6, 73.0, 44.1):
    tb = TB['c3'] if s == 44.1 else TB['c1']
    t = tb * math.exp((100.0 / s - 1.0) * L15)
    print("  score=%5.1f  <-> t=%.3f (tb=%.3f)" % (s, t, tb))
print("  单格 79.6/57.2 的均分增量 = %+.3f（原文 +2.72）" % ((79.6 - 57.2) / 8.0))
print("  单格 73.0/57.2 的均分增量 = %+.3f（原文 +1.89）" % ((73.0 - 57.2) / 8.0))
print("  单格 44.1/37.4 的均分增量 = %+.3f（原文 +0.84）" % ((44.1 - 37.4) / 8.0))

print()
print("== 205 cycle 构成 ==")
F = 0.76 + 0.104 * 19          # 910B2 空核 B=19
print("  910B2 空核 t0(19) = 0.76+0.104*19 = %.3f us = %.0f cycle @1.8GHz" % (F, F * 1800))
R1 = 0.32
print("  R1(tiling 48B + MTE2_S + 12 GetValue) = %.3f us = %.0f cycle" % (R1, R1 * 1800))
print("  其中 12 次 UB 读 = 12*7.4 = %.1f cycle = %.3f us" % (12 * 7.4, 12 * 7.4 / 1800))
print("  其中 MTE2 GM 往返 = %.1f cycle = %.3f us" % (R1 * 1800 - 89, R1 - 89 / 1800.0))
print("  19 块摊派 = %.3f us/块 = %.0f cycle/块（一次性 0.32 不是每块 0.114）" %
      (R1 / 19, R1 / 19 * 1800))
