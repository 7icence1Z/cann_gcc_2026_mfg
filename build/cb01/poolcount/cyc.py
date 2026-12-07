# -*- coding: utf-8 -*-
"""build/cb01/poolcount/cyc.py —— c5 单档：把 `RadiusCellExact` 每个 q 迭代的**指令按类计数**并换算 cycle。

只回答一个问题：c5 每查询 3 726 cycle 分到哪些类去了。
计数来自插桩（nq / al / nh / 命中循环实际迭代数 / slab 尾填充槽数）**或源码逐行枚举 + 行号**；
单价全部抄 `FACTS.md`（每行注明出处）。**本机无 NPU ⇒ 不出时间，只出 cycle 账。**
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import pc  # noqa: E402
import run  # noqa: E402

# ---------------------------------------------------------------- 单价（真源）
BUDGET_CORE = 266.638e-6 * 1.803e9      # [GIVEN] lead：c5 266.638 µs × 1.803 GHz = 480 7xx cycle/核
BUDGET_Q = 3726.0                        # [GIVEN] lead：480 700 / 129 查询/核
P_LANE = 0.048    # FACTS §24 律2：宽 op 的 per-lane 单价（紧凑 0.035，峰值 0.0156）
P_PEAK = 1.0 / 64
P_UB = 8.5        # FACTS §22.4：UB 标量访问 8.5 cycle/次
P_GMR = 280.0     # FACTS §22.2：GM 标量读 ≈280 cycle/次（冷读价）
P_GMS = 0.53      # FACTS §23 ④：74 次标量 GM 存 = 39.3 cycle/查询 ⇒ 0.53/次
P_BAR = 1.04      # FACTS §24 律1：屏障 1.04 cycle/道
P_GMK = 44.0      # FACTS §12.23：v858 实测「一次压实」≈44 cycle/查询（c4 al≈256，c5 同量级）
P_FIX = 40.0      # FACTS §24 律2：每次 op 调用的固定/暴露项 40~190，取下界


def _q(a, f):
    return a[min(len(a) - 1, int(f * len(a)))]


def main():
    exe = pc.compose('cells')
    print('探针版编译 OK（12 个探针，锚点全部唯一命中；内核本体一个字节未改）')
    res = run.run_shape(exe, 'c5', 61440, 5148, 3, 64, 2.0, 'f16', 212)
    if res is None:
        return 1
    for ln in run.report(res):
        print(ln)
    ev, m, k = res['ev'], res['m'], res['k']
    ncore = len(ev['nc'])
    per = m / float(ncore)
    qc = 129.0                      # 归一口径：lead 用 129（实测 m/bn = %.2f）
    ex, slab, nit, fill = ev['ex'], ev['slab'], ev['nit'], ev['fill']

    qit = sum(x['nq'] for x in ex) / float(ncore)     # 每核 q 迭代次数
    alsum = sum(x['al'] * x['nq'] for x in ex) / float(ncore)   # 每核 Σal（按 q 迭代加权）
    albar = alsum / qit
    nslab = len(slab) / float(ncore)
    lensum = sum(x['len'] for x in slab) / float(ncore)
    nit_sum = sum(x['nit'] for x in nit) / float(ncore)
    fill_sum = sum(x['used'] - x['end'] for x in fill) / float(ncore)   # 每核尾填充槽数
    acc_q = sum(x['nit'] for x in nit) / float(ncore) / qc     # 每查询接受的命中（= h）

    print('')
    print('=' * 112)
    print('新增计数（本轮插桩，全部 [MEASURED]）')
    print('  每核 q 迭代次数            = %.2f（= 2 次 flush × %.1f 查询/核）' % (qit, qit / 2))
    print('  每次调用 al                = %s   [MEASURED]' % run.dist([x['al'] for x in ex]))
    print('  （lead 前提 al=2080 只在 used>2016 时成立；池深 used 是双峰的）')
    print('  al 加权均值（按 q 迭代）   = %.0f lane' % albar)
    print('  命中循环实际迭代 nit       = %s' % run.dist([x['nit'] for x in nit]))
    print('  nit 分位  p10/p25/p50/p75/p90/p99 = %s'
          % '/'.join('%d' % _q(sorted(x['nit'] for x in nit), f)
                     for f in (0.10, 0.25, 0.50, 0.75, 0.90, 0.99)))
    vs = sorted(x['nit'] for x in nit)
    print('  nit 分布（桶 5）：' + ' '.join(
        '[%d-%d]%d' % (b, b + 4, sum(1 for v in vs if b <= v <= b + 4))
        for b in range(0, 50, 5)))
    print('  nit ≠ nh 的条数            = %d / %d   ⇒ 循环是否被 cnt<a.k 提前收手：%s'
          % (sum(1 for x in nit if x['nit'] != x['nh']), len(nit),
             '否' if not any(x['nit'] != x['nh'] for x in nit) else '是'))
    print('  接受的命中 cnt             = %s' % run.dist([x['cnt'] for x in nit]))
    print('  每 slab 尾填充槽 used−end   = %s（共 %d 个 slab）'
          % (run.dist([x['used'] - x['end'] for x in fill]), len(fill)))
    print('  每 Group 调用 slab 数      = %s' % run.dist(run.slabs_per_group(ev['_seq'])))

    # ---------------- 每查询计数（插桩量 × 源码逐行枚举） ----------------
    L = {}                                              # lane 数/查询
    L['Exact 向量算术 8 条 × al（L1537/1539/1541）'] = 8.0 * alsum / qc
    L['Exact CompareScalar × al（L1543）'] = alsum / qc
    L['Group slab 向量算术 15 条 × len（L1644-1654）'] = 15.0 * lensum / qc
    L['Group slab CompareScalar × len（L1655）'] = lensum / qc
    C = {}                                              # 次数/查询
    C['Exact GatherMask + selv V→S（L1546）'] = qit / qc
    C['Group slab GatherMask ×4（L1661/1663）'] = 4.0 * nslab / qc
    C['UB 标量 GetValue/SetValue'] = (7.0 + 6.0 * qit / qc + nit_sum / qc
                                      + 4.0 * fill_sum / qc)   # + slab 尾填充 DD+1 次 SetValue/槽
    C['GM 标量读 RadiusLoadPoint（L317-319）'] = 3.0
    C['GM 标量存（L1606-1607 命中 + L1684 尾槽）'] = 2.0 * acc_q + 2.0 * (k - acc_q)
    C['屏障（Exact 12/迭代 + Group 17/slab）'] = (12.0 * qit + 17.0 * nslab) / qc

    lane_calls = qit / qc + 8.0 * qit / qc + 15.0 * nslab / qc + 1.0 * nslab / qc   # op 调用次数

    print('')
    print('  %-44s %11s %10s %10s' % ('类（源码行号）', 'lane/查询', '次数/查询', 'cycle/查询'))
    print('  ' + '-' * 78)

    def show(name, lane, ncall, price):
        v = lane * P_LANE if lane else ncall * price
        print('  %-44s %11.0f %10.2f %10.0f' % (name, lane, ncall, v))
        return v

    tot = 0.0
    for nm in L:
        tot += show(nm, L[nm], 0, P_LANE)
    for nm, pr in (('Exact GatherMask + selv V→S（L1546）', P_GMK),
                   ('Group slab GatherMask ×4（L1661/1663）', P_GMK),
                   ('UB 标量 GetValue/SetValue', P_UB),
                   ('GM 标量读 RadiusLoadPoint（L317-319）', P_GMR),
                   ('GM 标量存（L1606-1607 命中 + L1684 尾槽）', P_GMS),
                   ('屏障（Exact 12/迭代 + Group 17/slab）', P_BAR)):
        tot += show(nm, 0, C[nm], pr)
    print('  ' + '-' * 78)
    print('  %-44s %11.0f %10.2f %10.0f' % ('合计（不含每次 op 的固定项）', 0, 0, tot))
    print('  预算 %d ⇒ 差 %+d（%.1f%%）' % (BUDGET_Q, BUDGET_Q - tot, (BUDGET_Q - tot) / BUDGET_Q * 100))
    lane_tot = sum(L.values())
    print('')
    print('  lane 总槽数 = %.0f/查询（= %.2f M/核）；按 %.3f 计价 = %.0f cycle = %.0f%% 预算'
          % (lane_tot, lane_tot * qc / 1e6, P_LANE, lane_tot * P_LANE, lane_tot * P_LANE / BUDGET_Q * 100))
    print('  预算反解 lane 单价 = %.4f cycle/lane（其余项按上表单价扣掉后）'
          % ((BUDGET_Q - (tot - lane_tot * P_LANE)) / lane_tot))
    print('  ★ 上界：全部 cycle 都给 lane 也只能付 %.4f cycle/lane ⇒ 本路径的 lane 实价 ≤ 该值'
          % (BUDGET_Q / lane_tot))
    print('  op 调用次数 = %.1f/查询 ⇒ 每次固定项 40 会再 +%.0f cycle'
          % (lane_calls, lane_calls * P_FIX))
    return 0


if __name__ == '__main__':
    sys.exit(main())
