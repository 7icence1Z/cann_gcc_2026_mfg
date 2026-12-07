# -*- coding: utf-8 -*-
"""用 v1460 的实测反解 c1/c7 的真实机身分解。
   已知：c1 v940 9.30 µs / v1460 10.937 µs；m=75、B=20（wide_axis 不满足 ⇒ cap=20）、
        n≈448 < NB=2048 ⇒ 1 块/查询；t0(20)=5.090、prep=1.381；f=1.803 GHz
   ⇒ 新增成本 = (10.937-9.30) µs × 1803 cycle/µs ÷ 3.75 查询/核 = 每查询新增 cycle
   与 Gather 的 1.19 cycle/元素 对照。
"""
F = 1803.0

def cyc(dus):      # µs -> cycle
    return dus * F

print('=' * 78)
print('A. c1 / c7 的每查询新增代价（v1460 相对 v940）')
print('=' * 78)
for name, base, new, m, B, nq_per_core in (
        ('c1', 9.30, 10.937, 75, 20, 75/20),
        ('c7', 9.81, 12.670, 75, 20, 75/20),
        ('c2', 7.59, 7.437, 20, 20, 20/20),
        ('c8', 8.31, 8.117, 20, 20, 20/20)):
    d = new - base
    tot = cyc(abs(d))
    per_q = tot / nq_per_core
    sign = '+' if d > 0 else '-'
    print('%-3s  Δ=%s%.3f µs  每核 %s%.0f cycle  每查询(%.2f 条/核) %s%.0f cycle'
          % (name, sign, abs(d), sign, tot, nq_per_core, sign, per_q))

print()
print('=' * 78)
print('B. 用 c1 的新增代价反解 Gather / GatherMask 的单价（nvu=448, DD=3）')
print('=' * 78)
nvu, DD = 448, 3
added = cyc(10.937 - 9.30) / (75/20)          # cycle per query, ADDED
print('实测新增 = %.0f cycle/查询（这包含 GatherMask 替代 Gather 的【净】差 + 装配开销）' % added)

# 候选模型 1：Gather = 1.19 cycle/元素
g119 = DD * nvu * 1.19
print('  若 Gather = 1.19 cycle/元素 ⇒ 3×448×1.19 = %.0f cycle —— 比【整条机身】还大' % g119)

# 反解 c1 的机身总额
bod_tot = cyc(9.30) - cyc(5.090 + 1.381)
print('  c1 整条机身实测 = (9.30 - 6.471) µs = %.0f cycle/核 = %.0f cycle/查询'
      % (bod_tot, bod_tot / (75/20)))

# GatherMask 的 DD^2 模型
gm_dd2 = DD*DD * nvu / 32.0
gm_dd1 = DD * nvu / 32.0
print('  GatherMask(DD² 模型) = 9×448/32 = %.1f cycle/查询' % gm_dd2)
print('  GatherMask(DD¹ 模型) = 3×448/32 = %.1f cycle/查询' % gm_dd1)
print('  ⇒ 两者都远小于实测新增 %.0f ⇒ 涨价不在 GatherMask 本体，在【装配/重建】' % added)

print()
print('=' * 78)
print('C. 结论：c1 机身 %.0f cycle/查询 的容量上限' % (bod_tot/(75/20)))
print('=' * 78)
per_q = bod_tot / (75/20)
print('  若 Gather(3×448) 真的占 1599 cycle ⇒ 比机身 %.0f 还大 %.1f 倍 ⇒ 1.19 这个价在本尺寸上不成立'
      % (per_q, 1599/per_q))
print('  ⇒ 上界：Gather 全部三路合计 ≤ %.0f cycle ⇒ 单价 ≤ %.3f cycle/元素（不是 1.19）'
      % (per_q, per_q / (DD*nvu)))
print('  ⇒ 与 1.19 相差 %.1f 倍' % (1.19 / (per_q/(DD*nvu))))
print()
print('  ⇒ redund 的 8 格 Gather 曝露表（c1 1600 / c7 3011 / c3 4874 …）全部按 1.19 计 ⇒ 系统性高估。')
print('  ⇒ 逐命中链 768 cycle/查询 占 c1 机身 %.0f%%（= 768/%.0f）'
      % (100*768/per_q, per_q))
