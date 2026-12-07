# -*- coding: utf-8 -*-
"""v1630-fullseg 的账：全部数字现算，不抄。用法 python -X utf8 -B build/cb01/roadb/_calc.py"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

T = 385.774           # v940 c6 实测 µs（判题机读数）
TB = 38.860           # 同日 tbest c6 µs
FREQ = 1.803e9
M = 52028
BD = 40
LN15 = math.log(1.5)


def score(t, tb=TB):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def steps(t, tb=TB):
    r = t / tb
    l = math.log(r)
    q = l / LN15
    return r, l, q, 1.0 + q, 100.0 / (1.0 + q)


print('ln1.5 = %.6f' % LN15)
s0 = score(T)
print('基线: t=%.3f µs  t/tb=%.4f  ln=%.4f  /0.405465=%.4f  +1=%.4f  score=%.2f'
      % ((T,) + steps(T)[:4] + (s0,)))

per_core = T * 1e-6 * FREQ      # 40 核并行 ⇒ 每核独占全程
print('每核预算 = %.0f cycle（%.1f 查询/核）⇒ 每查询 %.2f cycle'
      % (per_core, M / BD, per_core / (M / BD)))
print('每(查询,块)价 33.4 = %.2f（若 16 块/查询）' % (per_core / (M / BD) / 16))

# ---- 1) 40 / 1317 两个"单价的量"到底是什么 ----
print('\n== 1) 40 与 1317 的 reconcilliation ==')
print('  16 块 × 6 遍 × 512 lane / 64 lane-per-cycle（**硬件峰值**）= %.0f cycle/查询'
      % (16 * 6 * 512 / 64))
print('  同上但按本仓实测有效价 0.036 cycle/lane              = %.0f cycle/查询'
      % (16 * 6 * 512 * 0.036))
print('  ⇒ 实测机身 534.75 < 768 ⇒ **「16 块全扫」在硬件峰值下已经不成立**（差 %.2f×）'
      % (768 / 534.75))
print('  1317 cycle/次若成立: 16×%.1f 次 ×1317 = %.2f Mcycle/核 ⇒ t = %.0f µs = 实测的 %.1f×'
      % (M / BD, 16 * (M / BD) * 1317 / 1e6, 16 * (M / BD) * 1317 / FREQ * 1e6,
         16 * (M / BD) * 1317 / per_core))
print('  v663 双发（c5 906→800 µs，NB 2048→4096）反解: 106 µs×1.803e9 / 2016 次块访问 = %.1f cycle/次'
      % (106e-6 * FREQ / 2016))

# ---- 2) 自洽三行模型 ⇒ 块数/查询 ----
print('\n== 2) 三行模型反解「块数/查询」（价只用本仓有真机出处的数）==')
P_UB = 7.4            # UB 标量读，radius.cpp L1560 v867 注释（真机）
for p_op, tag in ((0.0156, '硬件峰值 1/64'), (0.036, '本仓实测有效价')):
    per_block = 6 * 512 * p_op + 16 * P_UB + 4 * P_UB
    print('  p_op=%.4f (%s): 每块 = 6×512×p + 16×7.4 + 4×7.4 = %.1f ⇒ 块数/查询 = %.2f'
          % (p_op, tag, per_block, 534.75 / per_block))
print('  ⇒ 块数/查询 ∈ [2.1, 2.7]；而 ⌈n/512⌉ = 9..16（n∈[4097,8192)）⇒ **块循环必提前退（remain→0）**')

# ---- 3) 本包的两条分支（只算 sel 读 16×7.4；GatherMask 无实测单价，单列"上界"）----
print('\n== 3) v1630-fullseg 前后（c6）==')
SEL = 16 * P_UB                     # 16 次 sel 标量读 = 118.4
GM = 85.0                            # [UNVERIFIED] GatherMask 32 lane 段 + 2 道 PIPE_ALL 的粗估
BAR = 2 * 1.04
for tag, cut in (('下限（只删 sel 读）', SEL),
                 ('上界（sel 读 + GatherMask + 2 屏障）', SEL + GM + BAR)):
    body = 534.75 - cut
    t = T * body / 534.75
    sc = score(t)
    r, l, q, p1, sc2 = steps(t)
    print('  %-34s 删 %6.1f ⇒ 机身 %.2f ⇒ t=%.2f µs  (%.4f → ln %.4f → %.4f → %.4f → %.2f 分)'
          % (tag, cut, body, t, r, l, q, p1, sc2))
    print('      c6 分 %.2f → %.2f = %+.2f 单格 ⇒ 均分 %+.3f' % (s0, sc, sc - s0, (sc - s0) / 8.0))
print('  稀疏支（掩码段永不满 32 位 ⇒ 快通道 0 次）: t 不变 ⇒ %.2f 分 ⇒ 均分 +0.000' % s0)

# ---- 4) 反向：要把 c6 拉到某分需要多少 cycle/查询 ----
print('\n== 4) 反查（四步各算一遍）==')
for tgt in (300.0, 250.0, 200.0, 150.0):
    r, l, q, p1, sc2 = steps(tgt)
    print('  t=%.0f µs ⇒ %.4f → ln %.4f → %.4f → %.4f → %.2f 分（%+.2f 单格, %+.3f 均分）'
          % (tgt, r, l, q, p1, sc2, sc2 - s0, (sc2 - s0) / 8.0))
