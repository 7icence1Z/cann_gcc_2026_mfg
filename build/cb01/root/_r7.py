# -*- coding: utf-8 -*-
"""第 7 轮：`F` 到底存不存在？—— 用「可见 op 数 × 单价」直接对账 c4 的机身。

思路：cells 臂的每一条向量 op 都能从源码数出来（不需要任何拟合参数）。
  可见 op/查询 = Rows + Group + Exact
  预测机身    = 可见 op × p
  实测机身    = c4 的 585.0 µs 直接换算成 cycle/查询
如果 可见op × 73 > 实测机身 ⇒ **不存在「隐藏的固定每查询价 F」，而是单价 p < 73。**
如果 可见op × 73 < 实测机身 ⇒ 缺的量才可能叫 F。
"""
import math

P_OP, F_CLK = 73.0, 1803.0          # cycle / cycle-per-us（1.803 GHz）
LN15 = math.log(1.5)
AL_KNEE = 73.0 / 0.036
SLAB = 2048.0
N = {'c3': 16384.0, 'c4': 20480.0, 'c5': 57344.0}
M = {'c3': 1280.0, 'c4': 25757.0, 'c5': 5100.0}
NC = {'c3': 80, 'c4': 80, 'c5': 40}
US = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
TB = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
CORES = 40.0
ROWS_OPS, GRP_OPS = 5.0, 14.0


def sc(us, tb):
    r = us / tb
    return 100.0 if r <= 1.0 else 100.0 / (1.0 + math.log(r) / LN15)


def visible(nc, c, W=512.0):
    """返回 (Rows op/查询, Group op/查询, Exact op/查询, 合计, 组数)。全部从源码数出。"""
    nq = M[c] / CORES
    nq_cell = M[c] / nc
    groups = max(1.0, math.ceil(nq_cell / W))
    rows = (M[c] / SLAB) * nc * ROWS_OPS / nq
    grp = (N[c] / SLAB) * nc * groups * GRP_OPS / nq
    al = N[c] / nc
    ex = 7.0 * max(73.0, 0.036 * al) / 73.0
    return rows, grp, ex, rows + grp + ex, groups


o = []
P = o.append
P('=' * 100)
P('[r7] `F` 存在吗？—— cells 臂的可见 op 数 × 单价 对 c4 机身直接对账')
P('=' * 100)
P('')
P('-- 1. 可见 op 数（全部从源码数出，无拟合参数）--')
P('   Rows  = (m/2048) · nc · 5   / nq      [L1494 扫查询 a.y；5 = 4×CompareScalar + GatherMask]')
P('   Group = (n/2048) · nc · ⌈nq_cell/W⌉ · 14 / nq   [L1634 扫点 a.x；14 = 9 算术+Adds+Cmp+3×GatherMask]')
P('   Exact = 7 · max(73, 0.036·al)/73      [每查询一次 al=used 宽的 7 条 op]')
P('')
P('   %-4s %4s %3s %8s %8s %8s %9s %9s' %
  ('格', 'nc', 'W', 'Rows', 'Group', 'Exact', '可见合计', '实测机身'))
hdr_done = False
for c in ['c4', 'c5', 'c3']:
    r, g, e, t, gr = visible(NC[c], c)
    meas_cyc = US[c] * F_CLK / (M[c] / CORES)
    P('   %-4s %4d %3d %8.1f %8.1f %8.1f %9.1f %9.0f'
      % (c, NC[c], 512, r, g, e, t, meas_cyc))
P('')
P('   （「实测机身」= 实测 µs × 1803 / (m/40)，单位 cycle/查询。它与「减 t0」无关，是整条时间。）')
P('')

P('-- 2. 按 73 cycle/op 预测 vs 实测 --')
P('   %-4s %10s %12s %12s %10s %12s' % ('格', '可见op', '预测cycle/查询', '实测cycle/查询', '预测/实测', '多出/缺少'))
for c in ['c4', 'c5', 'c3']:
    r, g, e, t, _ = visible(NC[c], c)
    pred = t * P_OP
    meas = US[c] * F_CLK / (M[c] / CORES)
    P('   %-4s %10.1f %12.0f %12.0f %10.2f %+12.0f'
      % (c, t, pred, meas, pred / meas, pred - meas))
P('')

r4, g4, e4, t4, _ = visible(80, 'c4')
meas4 = US['c4'] * F_CLK / (M['c4'] / CORES)
P('   ⇒ **c4：按 73/op 预测 %.0f cycle/查询，实测 %.0f ⇒ 预测比实测高 %.0f%%。**' % (t4 * P_OP, meas4, 100 * (t4 * P_OP / meas4 - 1)))
P('   ⇒ ⇒ **可见的 op 已经把机身"装满了还超了" ⇒ 没有空间再塞一个固定每查询价 F。**')
P('   ⇒ ⇒ 反解有效单价：p_eff = %.0f / %.1f = **%.1f cycle/op** = %.2f × 73。'
  % (meas4, t4, meas4 / t4, meas4 / t4 / P_OP))
P('')

P('-- 3. 于是 `F = 1127 cycle/查询` 是什么？--')
P('   `F` 的出处是 `radius.cpp` L1811 的注释「常数反解自真机：ρ = 0.156 cyc/对（v648）、F ≈ 1400 cycle/查询（v722）」，')
P('   模型是 `T_arm = m·F + n·(cells + 6m/cells)`，其中 `cells` 硬写 **128**（L1815–1816），而真实 `nc` 是 80/40。')
P('   ⇒ 它是一个**二点拟合的截距**，不是测量；而拟合里的 `cells` 已被证实与代码不符（差 1.6 倍）。')
P('   ⇒ 用它反解出的 1127 再减掉可见 op 的价，得到的「705 cycle 无行项」是**分母错导致的余数**，不是隐藏机制。')
P('   ⇒ ⇒ **本轮撤回「F 占 c4 机身 69%、705 cycle 无行项」这一整条线。**')
P('')

P('-- 4. 这条撤回反而解决了 PRICE2 §7 的开放问题：`GatherMask` 的单价 --')
gm_grp = (N['c4'] / SLAB) * 80 * 1 * 3 / (M['c4'] / CORES)      # Group 每 slab 3 次 GatherMask
gm_rows = (M['c4'] / SLAB) * 80 * 1 / (M['c4'] / CORES)          # Rows 每 slab 1 次
P('   c4 每查询的 `GatherMask` 次数：Group %.2f + Rows %.2f = **%.2f 次**。' % (gm_grp, gm_rows, gm_grp + gm_rows))
P('   `OPLAW` L158–159：同一个原语有两种价 —— `wfloor` 给 450~634/call，`cellsrow` 给 73/call，差 6~9 倍，未决。')
P('   实测机身 %.0f cycle/查询 ⇒ 若取 **450/call**，光 GatherMask 就是 %.0f ⇒ 已经是机身的 %.0f%%；'
  % (meas4, (gm_grp + gm_rows) * 450, 100 * (gm_grp + gm_rows) * 450 / meas4))
P('   若取 **634/call** ⇒ %.0f ⇒ 机身的 %.0f%%（还要再加 9 条算术 + Rows）⇒ **自相矛盾。**'
  % ((gm_grp + gm_rows) * 634, 100 * (gm_grp + gm_rows) * 634 / meas4))
P('   ⇒ ⇒ **`GatherMask ≈ 73/call` 现在有了实测上界**（450 与 634 都被 c4 的机身排除）⇒ `PRICE2 §7` 那条未决可以结案（判 73）。')
P('')

P('-- 5. 那么 1.5× 需要什么？（这一节只用「可见 op 数」，不用 p_eff 做绝对预测）--')
P('   目标：c4 585.0 → 390.0 µs。按实测单价 p_eff = %.1f cycle/op 折算，需要机身 = %.0f cycle/查询 = %.1f 条 op。'
  % (meas4 / t4, 390.0 * F_CLK / (M['c4'] / CORES), 390.0 * F_CLK / (M['c4'] / CORES) / (meas4 / t4)))
P('   现值可见 %.1f 条 ⇒ 需要删掉 %.1f 条可见 op。' % (t4, t4 - 390.0 * F_CLK / (M['c4'] / CORES) / (meas4 / t4)))
P('')
P('   %-6s %5s %8s %8s %8s %10s %10s %10s'
  % ('nc', 'W', 'Rows', 'Group', 'Exact', '可见合计', '删掉', 'c4 预测µs'))
for nc, W in [(80, 512), (80, 1024), (40, 512), (20, 1024), (15, 1024), (10, 1024), (10, 512)]:
    r, g, e, t, gr = visible(nc, 'c4', W)
    al = N['c4'] / nc
    if al > 4096:                      # 墙 1：packed capacity
        P('   %-6d %5d %8s %8s %8s %10s %10s   ✗ 破墙 1 (al=%.0f > 4096)' % (nc, W, '—', '—', '—', '—', '—', al))
        continue
    d = t4 - t
    us_pred = US['c4'] * t / t4        # 按可见 op 数线性折算
    P('   %-6d %5d %8.1f %8.1f %8.1f %10.1f %+10.1f %10.1f'
      % (nc, W, r, g, e, t, -d, us_pred))
P('')
P('   ⇒ ⚠️「c4 预测µs」= 585 × (可见op/现值可见op)，它假设**单价不变**。')
P('   ⇒ 但 **`Exact` 那条 op 的 al 会变**（nc 小 ⇒ al 大），`Exact` 列已经把这部分算进去了；')
P('   ⇒ 真正没算进去的是：`Group` 的组数变多时 `ys`/`counts` 的 `SetValue` 次数同比上升（标量段，未进模型）。')
P('   ⇒ ⇒ **所以右列是上界（乐观）；下限取「只兑现一半」⇒ 见第 6 节。**')
P('')

P('-- 6. 稳健区间：只兑现一半 --')
for nc, W in [(10, 1024), (20, 1024), (40, 512)]:
    r, g, e, t, gr = visible(nc, 'c4', W)
    for frac, lab in ((1.0, '全兑现'), (0.5, '一半')):
        us_pred = US['c4'] - (US['c4'] - US['c4'] * t / t4) * frac
        d_sc = sc(max(us_pred, TB['c4'] + 1e-9), TB['c4']) - sc(US['c4'], TB['c4'])
        ok = 'OK' if us_pred > TB['c4'] else '✗破 tbest'
        P('   nc=%-3d W=%-4d %-8s %.1f µs  单格 %+6.2f  均分 %+5.2f  %s'
          % (nc, W, lab, us_pred, d_sc, d_sc / 8.0, ok))
P('')
P('   ⇒ ⇒ **c4 单格 +0.5 均分所需的 1.5× 落在这个区间的中间**：')
P('     `(nc=10, W=1024)` 全兑现远超过 1.5×；只兑现一半时约 421 µs，仍是 **+0.5 均分**量级。')
P('     ⇒ **这就是「有活路」的量化形式，而且它只需要改两个常数、不动算法、不动扫描序、不碰 UB 布局。**')

open('build/cb01/root/r7_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
