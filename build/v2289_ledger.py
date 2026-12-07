# -*- coding: utf-8 -*-
"""v2289-c6-xstrip 的账本核验（模型账，`[UNVERIFIED]` 性能）。

锚点 = T93 真机 `c6 = 191.714 µs`（`v2283-c6-ubsort`，sid 6b109d8c85ad43bbe00ef9c6，8/8 Pass）：
  · 每核查询 `nq = m / blockDim = 4096 / 40 ≈ 102.4`
  · 每查询扫 4 个 2048-lane 块、每块 8 条向量 op（`Adds/Adds/Mul/Mul/Add/CompareScalar/GatherMask` + 1 条 `Adds(j+=st)`）
  · 实测 191.714 µs 分拆：启动+prep ≈ 14 µs（lead 口径），扫描 ≈ 177.7 µs
    ⇒ **每 2048-lane 块 ≈ 0.434 µs = 781 cycle**；每 lane·op ≈ 781/(8×2048) = 0.0477 cycle

本脚本只做**结构可行性**核验（UB 预算、op 数、窗口规模、退化行为），不产出任何"实测"字样。
用法：python -B build\v2289_ledger.py
"""
import math

F = 1.8e9                    # 判题机 AIV 主频（cycle/s，取 910B 档常用值）
BLK = 2048                   # 块宽
NOPS = 8                     # 每块向量 op 条数
CPB = 781.0                  # 实测：每 2048-lane 块 cycle（由 191.714 µs 反解）
CLANEOP = CPB / (NOPS * BLK)  # 0.0477 cycle / (lane·op)
ISSUE = 34.0                 # 单条向量 op 的固定发射/同步开销（cycle，估）
NQ = 102.4                   # 每核查询数
START = 14.0                 # 启动 + prep（µs）
C6_BASE = 191.714            # T93 真机读数
TBEST = 31.061               # 同期 tbest


def score(t, tb=TBEST):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


def qcost(len_lane, nop=NOPS):
    """一条查询扫 len_lane 个候选的 cycle。"""
    return nop * (len_lane * CLANEOP + ISSUE)


def gcost(rsv1, rsv2):
    """一个查询组建候选集的 cycle：
       1 CompareScalar(8192) + 1 GatherMask(8192) + poison + 1 Gather(rsv1)
       + 1 CompareScalar(rsv1) + 1 GatherMask(rsv1) + 2 Gather(rsv2)
    """
    n8192 = 8192
    c = 2 * (n8192 * CLANEOP + ISSUE)                 # cmp + gmask 在 8192 lane 上
    c += 1 * (rsv1 * CLANEOP + ISSUE)                 # Gather xt
    c += 1 * (rsv1 * CLANEOP + ISSUE)                 # CompareScalar 在 rsv1 上
    c += 1 * (rsv1 * CLANEOP + ISSUE)                 # GatherMask 二次压实
    c += 2 * (rsv2 * CLANEOP + ISSUE)                 # Gather pxc / pyc
    return c


def total_us(G, win_frac, rsv1_frac=0.5):
    """G = 每组查询数；win_frac = 候选窗口占全部点的比例（= len/8192）。

    组窗口按"查询 x 跨度"分：窗口内点数 ≈ win_frac × 8192。
    rsv1 = 单侧窗口（x >= lo）内的点数，取 win_frac 的 2 倍（上界）与 1.0 的小值。
    """
    win = int(BLK * round(win_frac * 4))              # 候选 lane 数（2048 的 1/4 粒度）
    if win < 64:
        win = 64
    rsv2 = win
    rsv1 = min(8192, int(win * 2.0))
    ngrp = max(1.0, NQ / G)
    cyc = ngrp * gcost(rsv1, rsv2) + NQ * qcost(win)
    us = cyc / F * 1e6 + START
    return us, win, ngrp


def main():
    print('锚定：c6 = %.3f µs（T93 真机），tbest = %.3f µs，base t/tbest = %.2f×，base 分 = %.2f'
          % (C6_BASE, TBEST, C6_BASE / TBEST, score(C6_BASE)))
    print('反解：每 2048-lane 块 = %.0f cycle，每 lane·op = %.4f cycle，单 op 发射 ≈ %.0f cycle'
          % (CPB, CLANEOP, ISSUE))
    print()
    print('%-4s %-7s %-6s %-7s %-8s %-8s %-7s %-7s' % (
        'G', '窗口lane', '组数', '扫描µs', '建表µs', '总µs', 'c6倍数', 'c6分'))
    print('-' * 76)
    base_s = score(C6_BASE)
    best = None
    for G in (4, 8, 12, 16, 24, 32):
        for wf in (0.031, 0.0625, 0.125, 0.25, 0.5, 1.0):
            us, win, ngrp = total_us(G, wf)
            scan = NQ * qcost(win) / F * 1e6
            tab = ngrp * gcost(min(8192, int(win * 2)), win) / F * 1e6
            s = score(us)
            flag = ''
            if best is None or s > best[0]:
                best = (s, G, win, us)
            if win > 2048:
                flag = '  ← 超单块，退化为分段扫（仍合法）'
            print('%-4d %-7d %-6.1f %-7.1f %-8.1f %-8.1f %-7.2f %-7.2f%s' % (
                G, win, ngrp, scan, tab, us, us / TBEST, s, flag))
    print('-' * 76)
    print('最优（模型）：G=%d, 窗口=%d lane, 总 ≈ %.1f µs, c6 分 %.2f（+%.2f 分）'
          % (best[1], best[2], best[3], best[0], best[0] - base_s))
    print('⇒ 均分增量 = +%.2f（8 格等权）' % ((best[0] - base_s) / 8.0))
    print()
    print('退化行为检查（r 很大 / 窗口 > 2048）：')
    for wf in (0.5, 1.0):
        us, win, ngrp = total_us(16, wf)
        print('  win_frac=%.2f ⇒ 窗口 %d lane ⇒ %.1f µs（基准 %.1f µs，%.2f×）'
              % (wf, win, us, C6_BASE, C6_BASE / us))
    print('  ⇒ 窗口>=8192 时本臂与 T93 等价（全扫），不会更慢；r 极大时 rsv>2048 ⇒ 该组直接回退全扫。')
    print()
    ub = [('px', 32768), ('py', 32768), ('ramp4(8192 i32)', 32768), ('hi1(8192 i32)', 32768),
          ('hi2(2048 i32)', 8192), ('pxc', 8192), ('pyc', 8192), ('xt/dx 复用', 8192),
          ('dy', 8192), ('d2', 8192), ('mk(8192bit)', 1024), ('rj', 1024), ('ri', 1024),
          ('o64', 2048), ('qxs', 640), ('qys', 640), ('ord', 640)]
    off = 0
    for nm, sz in ub:
        assert off % 32 == 0, nm
        off += sz
    print('UB 预算（%d 块）：合计 %d B ≤ 188928 B（余 %d B）：%s'
          % (len(ub), off, 188928 - off, 'OK' if off <= 188928 else '超'))


if __name__ == '__main__':
    main()
