# -*- coding: utf-8 -*-
"""第 10 轮：把 `Exact` 的单价拆成「固定项 + 每 lane 项」，用它检验 round-9 的 `T=4` 投影。

round 9 的投影「摊宽到 4 倍 ⇒ 单价不变 ⇒ 4 倍」是一个**假设**。它的反面是
「单价 ∝ lane 数 ⇒ 摊宽不省」。两者可用两个已测点区分：
    c4：`al = 504`  ⇒ `Exact` 单价 227 cycle/op
    c5：`al = 1610` ⇒ `Exact` 单价 505 cycle/op
两式 ⇒ `price = c0 + c1·al`。

⚠️ **两点拟合两个参数 = 在这两点上必然精确、在两点之外零预测力。**
本文件只把它当**敏感性参数**用：给出 `c1 = 0` 与 `c1 = 拟合值` 两条端点，
说明 round 9 的 +3.09 是这两端之一，而不是预测。
"""
import math

F_CLK = 1803.0
DENSE = 0.156
T0 = 3.547
LN15 = math.log(1.5)
TB = {'c4': 85.356, 'c5': 67.390}
US = {'c4': 584.988, 'c5': 266.638}
B = {'c4': 40.0, 'c5': 40.0}
M = {'c4': 25757.0, 'c5': 5100.0}
AL = {'c4': 504.0, 'c5': 1610.0}
ROWSGROUP = {'c4': 46.5, 'c5': 233.0}
NOPS = 7.0


def sc(us, tb):
    if us <= tb:
        return 100.0
    return 100.0 / (1.0 + math.log(us / tb) / LN15)


o = []
P = o.append

body, exact, pop = {}, {}, {}
for c in ('c4', 'c5'):
    nq = M[c] / B[c]
    body[c] = (US[c] - T0) * F_CLK / nq
    exact[c] = body[c] - ROWSGROUP[c]
    pop[c] = exact[c] / NOPS

P('=' * 100)
P('[r10] `Exact` 单价 = 固定项 + 每 lane 项 —— 用它给 round-9 的 `T=4` 投影封边')
P('=' * 100)
P('')
P('-- 1. 两个已测点 --')
P('   %-4s %7s %9s %11s %11s %12s %12s' % ('格', 'al', '机身cyc/q', 'Rows+Group', 'Exact cyc/q', 'Exact cyc/op', '每 lane'))
for c in ('c4', 'c5'):
    P('   %-4s %7.0f %9.1f %11.1f %11.1f %12.1f %12.3f'
      % (c, AL[c], body[c], ROWSGROUP[c], exact[c], pop[c], pop[c] / AL[c]))
P('')
P('   ⇒ 每 lane 价：c4 `%.3f`、c5 `%.3f`（稠密律 `%.3f`）⇒ 随 `al` 变大而**下降**。'
  % (pop['c4'] / AL['c4'], pop['c5'] / AL['c5'], DENSE))
P('   ⇒ 这正是「固定项 + 每 lane 项」的签名：`al` 越大，固定项摊得越薄。')
P('')

# 两点解
c1 = (pop['c5'] - pop['c4']) / (AL['c5'] - AL['c4'])
c0 = pop['c4'] - c1 * AL['c4']
P('-- 2. 两点解 `price = c0 + c1·al` --')
P('   `c1 = (%.1f − %.1f)/(%.0f − %.0f) = %.4f cycle/lane`' % (pop['c5'], pop['c4'], AL['c5'], AL['c4'], c1))
P('   `c0 = %.1f − %.4f×%.0f = %.1f cycle/op`' % (pop['c4'], c1, AL['c4'], c0))
P('   回代：c4 `%.1f + %.4f×504 = %.1f`（实测 %.1f）；c5 `%.1f + %.4f×1610 = %.1f`（实测 %.1f）'
  % (c0, c1, c0 + c1 * 504, pop['c4'], c0, c1, c0 + c1 * 1610, pop['c5']))
P('')
P('   ⇒ 对照三条已知参照：')
P('     · `c0 = %.0f` ≈ 算子地板 73 的 %.2f 倍' % (c0, c0 / 73.0))
P('     · `c1 = %.4f` 是稠密律 0.156 的 **%.2f 倍**' % (c1, c1 / DENSE))
P('     · floor 律 `max(73, 0.036·al)` 在 `al=504` 给 73、在 `al=1610` 给 73')
P('       ⇒ **floor 律完全解释不了 227 与 505：它在两点都给 73，比值 1.00，而实测比值 %.3f。**'
  % (pop['c5'] / pop['c4']))
P('')
P('   ⚠️ **两个点、两个参数 ⇒ 精确拟合、外部零预测力。`c0` 与 `c1` 各自都可能只是混淆项**')
P('      （c4 与 c5 的 `n`、`nq`、`poolcount` 分布、双峰 `al` 全都不同）。')
P('      ⇒ 下面只把它当**敏感性参数**，不当测量值。')
P('')

P('-- 3. 用两端给 round-9 的 `T=4` 投影封边 --')
P('   `T` 摊宽后 `tpAl = T·al`，一条 op 同时服务 `T` 条查询 ⇒ 每查询人均价 `= (c0 + c1·T·al)/T`。')
P('   ⇒ 每查询总价 `= 7·(c0/T + c1·al)`。**`T → ∞` 时下界 `= 7·c1·al`，与 `c0` 无关。**')
P('')
P('   %-4s %6s %10s %12s %12s %10s %10s %10s' % ('格', 'c1', 'T_max', 'Exact/T', '机身', 'µs', '分', 'Δ均分'))
rows = []
for c in ('c4', 'c5'):
    tmax = min(4, int(4096 // AL[c]))
    for lab, cc1 in (('0（纯延迟）', 0.0), ('%.3f（拟合）' % c1, c1)):
        cc0 = pop[c] if cc1 == 0.0 else (pop[c] - cc1 * AL[c])
        ex = NOPS * (cc0 / tmax + cc1 * AL[c])
        bd = ex + ROWSGROUP[c]
        us = bd * (M[c] / B[c]) / F_CLK + T0
        s = sc(us, TB[c])
        cur = sc(US[c], TB[c])
        rows.append((c, lab, tmax, ex, bd, us, s, (s - cur) / 8.0))
        P('   %-4s %6s %10d %12.1f %12.1f %10.1f %10.2f %+10.2f'
          % (c, lab, tmax, ex, bd, us, s, (s - cur) / 8.0))
P('')
P('   ⇒ **同一个 `T=4`，均分增益在 `%+.2f` 与 `%+.2f` 之间（c4）。**'
  % (rows[0][7], rows[1][7]))
P('   ⇒ round 9 报的 `+3.09` 是 `c1 = 0` 那一端；它从没被检验过。')
P('')

P('-- 4. ★ `T` 的天花板（`T → ∞`）--')
P('   即使 `T` 无限大，每查询仍要付 `7·c1·al`。用拟合的 `c1`：')
P('   %-4s %12s %12s %12s %12s %10s' % ('格', '7·c1·al', 'Rows+Group', '机身下界', 'tbest 预算', '够不够'))
for c in ('c4', 'c5'):
    floor = NOPS * c1 * AL[c]
    bd = floor + ROWSGROUP[c]
    tbb = (TB[c] - T0) * F_CLK / (M[c] / B[c])
    P('   %-4s %12.1f %12.1f %12.1f %12.1f %10s'
      % (c, floor, ROWSGROUP[c], bd, tbb, '**不够**' if bd > tbb else '够'))
P('')
floor4 = NOPS * c1 * AL['c4'] + ROWSGROUP['c4']
us4 = floor4 * (M['c4'] / B['c4']) / F_CLK + T0
s4 = sc(us4, TB['c4'])
P('   ⇒ c4 的 `T` 天花板：机身 `%.0f` cycle/查询 ⇒ `%.1f µs` ⇒ `%.2f` 分 ⇒ 均分 `%+.2f`（封顶）。'
  % (floor4, us4, s4, (s4 - sc(US['c4'], TB['c4'])) / 8.0))
P('   ⇒ ⇒ **`T` 铺 lane 单独永远到不了 `tbest`：它的下界 `%.0f` 已经超过 `tbest` 预算 `%.0f`。**'
  % (floor4, (TB['c4'] - T0) * F_CLK / (M['c4'] / B['c4'])))
P('   ⇒ 要越过这个天花板，必须让 `c1` 本身下降（把每 lane 价从 %.3f 压向稠密 0.156）。' % c1)
P('')

P('-- 5. `c1` 的物理嫌疑：`GatherMask` --')
P('   ⚠️ 先说清 `c1` 是什么：它是在「7 条 op 各自都带一份每 lane 项」这个**均摊**写法下的系数。')
P('      总每 lane 成本 = `7 × c1 × al = 7 × %.3f × 504 = %.0f`（c4），占 `Exact` 的 `%.0f%%`。'
  % (c1, NOPS * c1 * AL['c4'], 100.0 * NOPS * c1 * AL['c4'] / exact['c4']))
P('      **同一笔钱可以是「7 条各 %.3f/lane」也可以是「1 条 %.3f/lane」——两点拟合分不出。**'
  % (c1, NOPS * c1))
P('   `Exact` 的 7 条 op 里，只有 `GatherMask` 是**压实**（把命中的 lane 收拢到前段），')
P('   它在语义上随 lane 数线性增长，且 `OPLAW.md` L158–159 记着「`GatherMask` 单价未定」。')
P('   ⇒ 若这 %.0f cycle 全部来自 `GatherMask`（每查询只用 1 次），则它的价 =' % (NOPS * c1 * AL['c4']))
P('     · `%.3f cycle/lane`（稠密律的 %.1f 倍）' % (NOPS * c1, NOPS * c1 / DENSE))
P('     · c4 `al=504` ⇒ **%.0f cycle**（`Exact` 的 %.0f%%）' % (NOPS * c1 * 504, 100.0 * NOPS * c1 * 504 / exact['c4']))
P('     · c5 `al=1610` ⇒ **%.0f cycle**' % (NOPS * c1 * 1610))
P('   ⇒ ⇒ **可检验的推论：若把 `GatherMask` 从 `Exact` 里换成「`CompareScalar` + 位扫」，')
P('      c4 机身应掉到约 `%.0f` cycle/查询（每 lane 价回到稠密律）。**'
  % (NOPS * (c0 + DENSE * 504) + ROWSGROUP['c4']))
P('   ⚠️ 但 `v653-bitscan` 已判「标量位扫描不快」（ms 三格全在噪声内）⇒ 换成位扫不指望提速，')
P('      它只能用来**验证 `c1` 的来源**。')

P('')
P('-- 5b. round 9 的 `+3.09` 还有第二个乐观来源 --')
P('   round 9 把**整个机身**除以 `T`，包括 `Rows+Group`（`%.0f` cycle/查询）。' % ROWSGROUP['c4'])
P('   但 `Rows`/`Group` 不在 `Exact` 里、不由 `T` 触达 ⇒ 它们不摊宽。')
P('   修正后 `c1 = 0` 端是 `%+.2f` 而不是 `+3.09`（差 `%.2f`）。' % (rows[0][7], 3.09 - rows[0][7]))
P('   ⇒ **round 9 的 `+3.09` 有两处独立偏高：多摊了 `Rows+Group`，且假设 `c1 = 0`。**')

P('')

P('-- 6. 结论 --')
P('   ① `Exact` 的单价随 `al` 上升而**每 lane 下降**（%.3f → %.3f）⇒ 存在固定项，`T` 摊宽至少部分有效。'
  % (pop['c4'] / AL['c4'], pop['c5'] / AL['c5']))
P('   ② 但同一组数据两点拟合出 `c0 = %.0f`、`c1 = %.3f` ⇒ `T=4` 的 c4 增益在 `%+.2f` 与 `%+.2f` 之间，'
  % (c0, c1, rows[1][7], rows[0][7]))
P('      **round 9 报的 `+3.09` 是未被检验的上端。**')
P('   ③ **`T` 有硬天花板 `%.1f µs`（c4，均分封顶 `%+.2f`）**，因为 `T → ∞` 仍要付 `7·c1·al`。'
  % (us4, (s4 - sc(US['c4'], TB['c4'])) / 8.0))
P('   ④ 越过天花板只能压 `c1`。首要嫌疑 `GatherMask`（7 条 op 里唯一随 lane 线性增长的压实操作）；')
P('      若那笔钱全压在它一条上，它的价就是 `%.2f cycle/lane`（稠密律的 %.1f 倍）。'
  % (NOPS * c1, NOPS * c1 / DENSE))
P('   ⑤ **一次 `T=4` 炮就能同时测出三条**：`c0`（掉多少）、`c1`（是否还有剩余）、以及天花板是否真实。')
P('')

P('-- 7. ★ `T_max` 里的那个「4」不是界 --')
P('   `AGENTS §0.7(9)(a)` 写 `T_max = min(4, 4096 // al)`。查 `v1370` 的源码：')
P('     · `#define QT4I_TMAX 4`（L70–71）—— 它是**默认配置值**，不是容量推导。')
P('     · L68 注释写明这个 4 的依据：「价格律 `T·al <= 2028` 的膝点（`5×448×0.036 = 80.6 > 73`）」。')
P('   ⇒ **那个 4 = `2028/448 = 4.5` 取整，而 `2028` 是 floor 律 `max(73, 0.036·al)` 的拐点。**')
P('   ⇒ 但本轮 §1–§2 已证 **floor 律完全描述不了 `Exact`**：它在 `al=504` 与 `al=1610` 都给 73，')
P('     而实测是 226 与 498，比值 1.00 vs 2.21。')
P('   ⇒ ⇒ **floor 律的拐点对 `Exact` 没有裁判权 ⇒ `Exact` 上的 `T` 上限只剩 UB 容量 `4096 // al`。**')
P('   %-4s %8s %14s %14s' % ('格', 'al', 'UB 界 4096//al', '已用的 min(4,·)'))
for c in ('c4', 'c5'):
    P('   %-4s %8.0f %14d %14d' % (c, AL[c], int(4096 // AL[c]), min(4, int(4096 // AL[c]))))
P('   ⇒ c4 从 4 放宽到 **8**；c5 高 `al` 峰仍是 **2**，但其 `al=552` 峰是 **7**。')
P('')
P('-- 8. `T` 扫描（两端世界，用真界 `4096 // al`）--')
for c in ('c4', 'c5'):
    tcap = int(4096 // AL[c])
    P('')
    P('   %s（al=%.0f，T 真界 = %d，tbest 预算 = %.0f cycle/查询）'
      % (c, AL[c], tcap, (TB[c] - T0) * F_CLK / (M[c] / B[c])))
    P('   %-6s %6s %12s %12s %10s %10s %10s'
      % ('T', '世界', 'Exact/T', '机身', 'µs', '分', 'Δ均分'))
    cur = sc(US[c], TB[c])
    for t in (1, 2, 4, 8):
        if t > tcap:
            continue
        for lab, cc1 in (('A: c1=0', 0.0), ('B: 拟合', c1)):
            cc0 = pop[c] if cc1 == 0.0 else (pop[c] - cc1 * AL[c])
            ex = NOPS * (cc0 / t + cc1 * AL[c])
            bd = ex + ROWSGROUP[c]
            us = bd * (M[c] / B[c]) / F_CLK + T0
            s = sc(us, TB[c])
            P('   %-6d %6s %12.1f %12.1f %10.1f %10.2f %+10.2f'
              % (t, lab, ex, bd, us, s, (s - cur) / 8.0))
    P('')
    # 达到 tbest 所需的 T
    tbb = (TB[c] - T0) * F_CLK / (M[c] / B[c])
    needA = NOPS * pop[c] / (tbb - ROWSGROUP[c])
    P('   ⇒ 世界 A 要打平 `tbest` 需 `T ≥ %.2f`；真界 `%d` ⇒ %s。'
      % (needA, tcap, '**够**' if needA <= tcap else '**差 %.0f%%**' % (100.0 * (needA / tcap - 1.0))))
    P('   ⇒ 世界 B 无论 `T` 多大都打不平（天花板 `%.0f` > 预算 `%.0f`）。'
      % (NOPS * c1 * AL[c] + ROWSGROUP[c], tbb))
P('')
P('-- 9. 结论升级 --')
P('   ① **两个世界的策略完全相反**：A ⇒ 把 `T` 推到 UB 界（c4 是 8，不是 4），c4 接近 `tbest`；')
P('      B ⇒ `T` 几乎不值钱，必须去压 `c1`（每 lane 价 / `GatherMask`）。')
P('   ② **`T=4` 一炮即可判定，判据干净**：c4 落进 `%+.2f ~ %+.2f` 之外 ⇒ 模型另有第三项。'
  % (rows[1][7], rows[0][7]))
P('   ③ 若落在世界 A，**必须紧接着扫 `T=8`**；若落在世界 B，`T` 这条路当轮就封，改攻 `c1`。')
P('   ④ `T_max = 4` 这个数在项目里被当作既定事实引用了多轮，**本轮的溯源说它是 `2028/448` 的产物，')
P('      而 `2028` 属于一条 `Exact` 不服从的价律。**')
P('')
P('-- 10. ★★ `T` 铺 lane 的前提在 `Exact` 里**已经天然成立**（读源码确认）--')
P('   `RadiusCellGroup` L1678 的调用：`RadiusCellExact<DD>(a,u,epoch,first,nq,used)`')
P('   ⇒ 它接收的是**整组的 `nq` 条查询** + **共享的候选表 `used`**。而 `Exact` 的内层：')
P('     · L1529 `const int al = (used+63)&~63;`  ⇒ **`al` 由共享候选表导出，不是逐查询的**')
P('     · L1531 `for (int q=0; q<nq; ++q)`       ⇒ **循环本来就是在跑整组查询**')
P('     · L1537 `Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al)`')
P('       ⇒ **唯一逐查询的东西是一个标量**；候选数据 `u.packed(d)` 全组共享')
P('   ⇒ ⇒ **`T` 铺 lane 只需要把 `q++` 改成 `q+=T`，把 `tpAl = T·al` 铺开、把那个标量铺成向量。**')
P('      不需要新的数据布局、不需要重排点、不需要改 `Rows`/`Group`。')
P('   摊宽覆盖（`D=2`，7 条 op）：')
P('     | op | 能否摊宽 | 理由 |')
P('     | `Adds(dx)` `Adds(dy)` | ✅ | 换成 `Sub(xTiled, ysTiled_t, tpAl)`，`ysTiled` 由 `T` 个标量铺出 |')
P('     | `Mul(dx²)` `Mul(dy²)` `Add(d²)` | ✅ | 纯 lane 运算，直接换 `tpAl` |')
P('     | `CompareScalar` | ✅ | 一条覆盖 `tpAl` 的掩码是连续位串 ⇒ 段 `t` 的掩码 = 基址 + `t·al/8` 字节的切片 |')
P('     | `GatherMask` | ❌ | 输出必须是**逐查询压实**的命中表 ⇒ 只能每查询一次 |')
P('   ⇒ **6 / 7 可摊宽**，比 round 9 估的多一条（`CompareScalar`），因为 `tpAl` 掩码是连续位串。')
P('   ⚠️ 两处仍然逐查询、不能被 `T` 摊掉的代价：')
P('     · `GatherMask`（1 条/查询）—— 若 `c1` 真来自它，这正是世界 B 的根因')
P('     · 写回 `p0 = &a.o0[i*a.k]`（L1557–1558）—— `T` 次而不是 1 次（第 8 轮的连续性墙，此处不受影响）')
P('   ⇒ **但两次 `PIPE_ALL`（L1548–1549）可以一组只付一次 ⇒ 每查询 `2/T`。**')
P('')
P('-- 11. 一条必须同时成立的附条件 --')
P('   `T` 组要求组内**至少 `T` 条查询**（`nq >= T`）。c4 的 `nq_cell = 322`（`nc=80`）⇒ 组内 `nq` 通常很大，')
P('   尾部不足 `T` 条时退回逐查询路径 ⇒ **尾税可忽略，且不存在 `v1290` 那种"门恒假"的风险**。')
P('   ⇒ 这一条恰好是 `v1370` 与 `v1290` 死掉的原因在 cells 臂上**不成立**。')



open('build/cb01/root/r10_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
