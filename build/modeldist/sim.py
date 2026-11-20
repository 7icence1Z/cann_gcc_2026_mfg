#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""04 Radius / case 2 —— 竞争假设的数值模型（第二轮：H_local 专项）

背景（不改、不辩）：
  判题口径 precision = (f+g)/2 = matched/(2E)；E = M*K；只有 1.0 算 Pass。
  golden 填充率 159/160（v186 全空探针实测比例）；45/45 读数落在 1/160 网格。
  v169-fullscan  p = 0.50625 = 162/320  ⇒ u = 160（160 个槽的 row0 全对上）+ v = 2。
  v115-suffix    p = 0.70    = 224/320  ⇒ 若 u=160 则 v=64。
  v195-nearestk  p = 0.325   = 104/320  ⇒ u+v = 104，与 u=160 直接冲突（见 T5）。

本轮要回答的四问（lead 指定）：
  Q1  f0（批 0 的槽占比）在随机 ptr 切分下能否自然落到 0.025–0.40？
  Q2  H_local 的预测分布（不是单点）是否覆盖后缀族全部读数？逐条残差。
  Q3  H_local_both 的分布是否覆盖 0.5125–0.70 而不覆盖更低值？
  Q4  v195 的 0.325 在 H_local 下应该读多少？它是否也否掉 H_local？

本脚本只用组合事实（填槽集合 / 槽占比 / 网格）做算术，不调参、不为了保住任何假设改模型。
全部数字由本脚本打印；REPORT2.md 由本脚本生成，正文数字全部来自下面算出的变量。

跑法： python build/modeldist/sim.py
输出： stdout（全部表） + build/modeldist/REPORT2.md
"""

import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_MD = os.path.join(HERE, "REPORT2.md")
OUT_LOG = os.path.join(HERE, "sim.log")
RNG = np.random.default_rng(20261118)

# ----------------------------------------------------------------------------
# 0. 观测集：build/shotlog.tsv 里全部 WA 的用例 2 读数（35 条）
#    tag: suffix = 后缀窗 + 全局 row1 + 扫描序（lead 所说的后缀族）
#         full   = 全量窗；closed = 闭合窗；dist = 最近 K；other = 其它/带别的变量
# ----------------------------------------------------------------------------
READINGS = [
    ("v111-xbatch-skip", 0.3875, "other"),
    ("v114-suffixskip", 0.51875, "suffix"),
    ("v116-suffixlocalj", 0.43125, "other"),
    ("v118-ringsweep", 0.3875, "other"),
    ("v120-yframej", 0.38125, "other"),
    ("v128-capfill", 0.33125, "other"),
    ("v115-suffixlocal", 0.7, "suffix"),
    ("v125-closedglobal", 0.48125, "closed"),
    ("v142-bygatedfull", 0.38125, "other"),
    ("v148-pyslice", 0.2, "other"),
    ("v150-fp16arith", 0.3, "other"),
    ("v151-closedby", 0.16875, "closed"),
    ("v134-closedlocal", 0.4375, "closed"),
    ("v163-structread", 0.0625, "other"),
    ("v164-ecalib", 0.0, "other"),
    ("v165-fraccode", 0.025, "other"),
    ("v166-oneflip", 0.4875, "other"),
    ("v167-code3", 0.275, "other"),
    ("v168-lastxwin", 0.64375, "suffix"),
    ("v169-fullscan", 0.50625, "full"),
    ("v171-gattr", 0.6375, "suffix"),
    ("v170-hostwin", 0.525, "suffix"),
    ("v115(2)", 0.5875, "suffix"),
    ("v175-spinprobe", 0.3875, "other"),
    ("v182-pyslice", 0.3375, "other"),
    ("v183-fullwinlocal", 0.55625, "full"),
    ("v184-orphanempty", 0.35625, "other"),
    ("v185-naivefull", 0.5125, "full"),
    ("v186-fillrate", 0.00625, "other"),
    ("v187-splitb0", 0.15, "other"),
    ("v189-suffixnoign", 0.6125, "suffix"),
    ("v190-pynorm", 0.56875, "suffix"),
    ("v191-localj", 0.45, "full"),
    ("v202-faithful", 0.16875, "closed"),
    ("v195-nearestk", 0.325, "dist"),
]

BAND_LO, BAND_HI = 0.5125, 0.70
GRID = 160.0          # 观测网格：p * 160 全为整数（45/45，台账实测）
FILL_RATIO = 159.0 / 160.0   # golden 填充率（v186 全空探针实测比例，与 E 无关）

PRINT = []


def a(s=""):
    PRINT.append(s)


def head(s):
    a("")
    a("=" * 78)
    a(s)
    a("=" * 78)


# ----------------------------------------------------------------------------
# 1. 组合模型（不含任何布局假设）
#
# 记号：
#   E     = M*K 个槽
#   F     = golden 填的槽数，Z = E - F（空槽数）
#   s0    = 落在 b==0 查询名下的“已填槽”数
#   e0    = 其中空槽数（空槽也不可能多于 Z）
#
# 前提 A：我们的包与 golden 填同一个槽集合（v169 的 u=160 是这个前提的实测证据）
# 前提 B：我们的 row0 写全局号 i，golden 的 row0 也写 i
#
#   H_scan_global（golden 就是我们后缀窗扫描序的语义）： p = 1
#   H_local （golden row1 = j - px[b]）：  u = F + Z = E， v = s0 + Z
#                                          p = (E + s0 + Z) / (2E)
#   H_local_both（golden row0 = i - py[b] 且 row1 局部）： u = v = s0 + Z
#                                          p = (s0 + Z) / E
#
# 注意：H_local 下 s0 是唯一自由整数 ⇒ 每个读数都能被“精确”拟合，
#       所以覆盖性（Q2）不是一个判别力强的提问；判别力在 f0 的先验（Q1）与
#       网格联合约束（T2）上。
# ----------------------------------------------------------------------------


def p_local(E, F, Z, s0):
    return (E + s0 + Z) / (2.0 * E)


def p_local_both(E, Z, s0):
    return (s0 + Z) / float(E)


def slot_split(F, Z, s0, K, n0, e0):
    """由查询数 n0 与批 0 空槽数 e0 得 s0。"""
    del F, Z
    return K * n0 - e0


# ----------------------------------------------------------------------------
# 2. T1 观测集与网格
# ----------------------------------------------------------------------------
def t1_readings():
    head("T1  观测集（build/shotlog.tsv，全部 35 条用例 2 读数）与 1/160 网格")
    a("%-22s %-9s %6s %8s %s" % ("variant", "p", "x=p*160", "on-grid", "tag"))
    rows = []
    for name, p, tag in READINGS:
        x = p * GRID
        on = abs(x - round(x)) < 1e-9
        rows.append((name, p, x, on, tag))
        a("%-22s %-9s %6.0f %8s %s"
          % (name, ("%.5f" % p), round(x), "YES" if on else "NO", tag))
    ng = sum(1 for r in rows if r[3])
    a("")
    a("on-grid: %d/%d" % (ng, len(rows)))
    band = [r for r in rows if BAND_LO - 1e-12 <= r[1] <= BAND_HI + 1e-12]
    sfx = [r for r in rows if r[4] == "suffix"]
    odd = [r for r in band if int(round(r[2])) % 2 == 1]
    a("in-band [%.4f, %.4f]: %d 条" % (BAND_LO, BAND_HI, len(band)))
    for r in band:
        a("    %-22s p=%.5f  x=%3d  tag=%s" % (r[0], r[1], round(r[2]), r[4]))
    a("suffix tag: %d 条，p ∈ [%.5f, %.5f]"
      % (len(sfx), min(r[1] for r in sfx), max(r[1] for r in sfx)))
    a("in-band 里 x 为奇数：%d 条  %s"
      % (len(odd), ", ".join("%s(x=%d)" % (r[0], round(r[2])) for r in odd)))
    a("")
    a("观测集本身的两个事实（后面所有算术都要用的）：")
    a("  ① 35/35 在 1/160 网格上（x = p*160 全为整数）")
    a("  ② in-band 10 条的 x 集合 = %s"
      % (sorted(int(round(r[2])) for r in band),))
    return rows, band, sfx


# ----------------------------------------------------------------------------
# 3. T2 网格 + 满填 ⇒ (E, K, M) 的可识别性
# ----------------------------------------------------------------------------
def t2_identify(band):
    head("T2  H_local / H_local_both 与 1/160 网格联合 ⇒ (E, K, M) 只剩哪些")
    a("做法：对每个读数 x，穷举 (E, K, M=E/K, n0, e0) 使闭式算出的 p*160 恰好等于 x。")
    a("      E ∈ {160, 320}（台账只把 E 定到“160 的整数倍”，160/320 未分开）")
    a("      K ∈ {1,2,4,5,8,10,16,20,32}，M = E/K 需为整数")
    a("      n0 ∈ [0, M]，e0 ∈ [0, min(Z, K*n0)]")
    a("")
    a("%-6s %-4s %-4s %-3s %-34s %s"
      % ("E", "K", "M", "Z", "H_local 能复现的 in-band 条数", "H_local_both"))
    cand = []
    for E in (160, 320):
        F = int(round(FILL_RATIO * E))
        Z = E - F
        for K in (1, 2, 4, 5, 8, 10, 16, 20, 32):
            if E % K:
                continue
            M = E // K
            okL, okB = 0, 0
            n0L, n0B = [], []
            for r in band:
                x = int(round(r[2]))
                hitL = [(n0, e0) for n0 in range(M + 1)
                        for e0 in range(0, min(Z, K * n0) + 1)
                        if abs(p_local(E, F, Z, K * n0 - e0) * GRID - x) < 1e-9]
                hitB = [(n0, e0) for n0 in range(M + 1)
                        for e0 in range(0, min(Z, K * n0) + 1)
                        if abs(p_local_both(E, Z, K * n0 - e0) * GRID - x) < 1e-9]
                okL += 1 if hitL else 0
                okB += 1 if hitB else 0
                n0L.append(hitL[0][0] if hitL else None)
                n0B.append(hitB[0][0] if hitB else None)
            a("%-6d %-4d %-4d %-3d %-34s %s"
              % (E, K, M, Z, "%d/%d" % (okL, len(band)), "%d/%d" % (okB, len(band))))
            cand.append(dict(E=E, K=K, M=M, Z=Z, okL=okL, okB=okB, n0L=n0L, n0B=n0B))
    full = [c for c in cand if c["okL"] == len(band)]
    a("")
    a("能复现全部 in-band 读数的 (E,K,M)：")
    for c in full:
        n0s = [v for v in c["n0L"] if v is not None]
        a("    E=%d K=%d M=%d (Z=%d)  ⇒ 隐含 n0 = %s"
          % (c["E"], c["K"], c["M"], c["Z"], n0s))
    a("")
    a("H_local_both 侧：能复现全部 in-band 读数的 (E,K,M) 有 %d 个"
      % len([c for c in cand if c["okB"] == len(band)]))
    for c in cand:
        if c["okB"] == len(band):
            a("    E=%d K=%d M=%d ⇒ 隐含 n0 = %s"
              % (c["E"], c["K"], c["M"], [v for v in c["n0B"] if v is not None]))
    a("")
    a("读法：只要还承认“我们与 golden 填同一槽集合 + row0=i”（v169 u=160 给的），")
    a("      H_local 就把 M、K 钉到上表那几组；in-band 的奇偶性负责排除 M=40/K=4 一类。")
    return cand


# ----------------------------------------------------------------------------
# 4. T3 f0 的分布（Q1）——只有“ptr 怎么切”这一个自由结构
# ----------------------------------------------------------------------------
def equal_ptr(n, B):
    return [(i * n) // B for i in range(B + 1)]


def rand_ptr(rng, n, B):
    if B <= 1:
        return [0, n]
    cuts = np.sort(rng.choice(np.arange(1, n), size=B - 1, replace=False))
    return [0] + [int(c) for c in cuts] + [n]


def n0_of(py, By, Bx, M):
    """批 0 的查询数：b_x = min(b_y, Bx-1)。"""
    b = np.zeros(M, dtype=int)
    for k in range(By):
        b[py[k]:py[k + 1]] = k
    bx = np.minimum(b, Bx - 1)
    return int((bx == 0).sum())


def t3_f0(band):
    head("T3  f0（批 0 槽占比）在“均分 / 随机切分”下能取到什么（Q1）")
    a("前提：填满率 159/160 ⇒ 批 0 的已填槽 s0 ≈ K*n0，f0 = s0/F。")
    a("      批号映射沿用 b_x = min(b_y, Bx-1)（x 批少于 y 批时批 0 吸收多批）。")
    a("")
    MC = 20000
    a("%-3s %-3s %-6s %-8s %-27s %-9s %-9s %s"
      % ("E", "M", "By", "均分n0", "随机切分：n0 的 5%/25%/50%/75%/95%",
         "P(n0<=.4M)", "P(n0>=.51M)", "P(10 炮全 <=.4M)"))
    stats = {}
    for E in (160, 320):
        M = E // 2
        K = 2
        for By in (2, 3, 4, 6, 8, 10):
            py_eq = equal_ptr(M, By)
            n0e = n0_of(py_eq, By, By, M)
            draws = np.empty(MC, dtype=int)
            for t in range(MC):
                py = rand_ptr(RNG, M, By)
                draws[t] = n0_of(py, By, By, M)
            q = np.percentile(draws, [5, 25, 50, 75, 95])
            p_lo = float((draws <= 0.4 * M).mean())
            p_hi = float((draws >= 0.5125 * M).mean())
            stats[(E, By)] = dict(draws=draws, n0e=n0e, p_lo=p_lo, p_hi=p_hi)
            a("%-3d %-3d %-6d %-8d %-27s %-9.4f %-9.4f %.2e"
              % (E, M, By, n0e,
                 "%d/%d/%d/%d/%d" % tuple(int(v) for v in q),
                 p_lo, p_hi, p_lo ** 10))
    a("")
    a("对照：in-band 10 条读数在 (E=160,K=2,M=80) 下隐含的 n0 = x-80 =")
    band = sorted(band, key=lambda r: r[1])
    n0s = [int(round(r[2])) - 80 for r in band]
    a("      %s" % (n0s,))
    a("      ⇒ 全部 <= 0.40*M=32，最小值 %d，最大值 %d，互不相同 %d 个值"
      % (min(n0s), max(n0s), len(set(n0s))))
    mean_n0 = float(np.mean(n0s))
    a("      均值 %.2f ⇒ 若切分均匀随机，E[n0] = M/By ⇒ By 的点估计 ≈ %.1f"
      % (mean_n0, 80.0 / mean_n0))
    a("      （对照 T3 表：By=6 时随机切分的 n0 均值就是 %.1f）" % (80.0 / 6))
    a("")
    a("若 (E=320,K=4,M=80)：n0 = x-80 同样成立（见 T2 该行）；n0 集合与上面相同。")
    a("")
    a("结论要点（Q1）：")
    a("  ① f0 落到 0.025–0.40 在随机切分下完全自然——只要 By 够大。")
    a("  ② 但“10 炮全部落在 <=0.40”这件事的概率随 By 剧烈变化：")
    for By in (2, 3, 4, 6, 8, 10):
        p_lo = stats[(160, By)]["p_lo"]
        a("       By=%-2d  P(n0<=32)=%.3f  ⇒ 10 炮全中的概率 %.2e" % (By, p_lo, p_lo ** 10))
    a("  ③ 均分（等长切分）给出的是单一 n0 = M//By，无法解释 10 条读数 10 个不同 n0")
    a("     ⇒ 要让 H_local 成立，判题机的 ptr_y 必须在每次提交上重随机（不是固定均分）。")
    return stats, n0s


# ----------------------------------------------------------------------------
# 5. T4 逐条残差（Q2/Q3）
# ----------------------------------------------------------------------------
def t4_residual(band, sfx, cand, stats):
    """(a) 强制 f=1：两条局部号假设各自需要什么 f0，与 10 条 in-band 的相容性。"""
    head("T4a 强制 f=1（两边填同一 159 槽集合）：逐条隐含 f0 与残差（Q2）")
    a("分解（build/why325 定案）：p = (f + g*f + 2e/E)/2，f=1、e=1、row0 两边都等于 i 时：")
    a("   H_local      : p = (E + s0 + Z)/(2E) = (161+s0)/320 ,  s0 = 2x-161")
    a("   H_local_both : p = (s0 + Z)/E       = (s0+1)/160   ,  s0 = x-1")
    a("   另有 H_null（“我们已经对了”= 与 golden 逐位相同）：p = 1 恒等，与任何 p<1 直接矛盾。")
    a("")
    a("%-20s %-8s %-4s | %-9s %-9s | %-9s %-9s | %s"
      % ("variant", "实测p", "x=p*160", "H_local s0", "f0=s0/159",
         "H_lb s0", "f0=s0/159", "H_null 残差"))
    rows = []
    for name, p, tag in READINGS:
        if not (BAND_LO - 1e-12 <= p <= BAND_HI + 1e-12):
            continue
        x = int(round(p * GRID))
        s0L = 2 * x - 161                      # H_local 隐含 s0
        s0B = x - 1                            # H_local_both 隐含 s0
        f0L = s0L / 159.0
        f0B = s0B / 159.0
        rows.append((name, p, tag, x, s0L, f0L, s0B, f0B))
        a("%-20s %-8.5f %-4d | %-9d %-9.4f | %-9d %-9.4f | %.5f"
          % (name, p, x, s0L, f0L, s0B, f0B, 1.0 - p))
    a("")
    a("⇒ 在 f=1 下两条假设**各自把 f0 钉成一个数**（每炮一个整数 s0），残差恒为 0。")
    a("   所以“覆盖性”本身零判别力；判别力全在 f0 的**联合分布**上：")
    f0L_lo = min(r[5] for r in rows)
    f0L_hi = max(r[5] for r in rows)
    f0B_lo = min(r[7] for r in rows)
    f0B_hi = max(r[7] for r in rows)
    a("   H_local      : 10 炮要求 f0 逐炮落在 [%.4f, %.4f]（窗口宽 %.4f）" % (f0L_lo, f0L_hi, f0L_hi - f0L_lo))
    a("   H_local_both : 10 炮要求 f0 逐炮落在 [%.4f, %.4f]（窗口宽 %.4f）" % (f0B_lo, f0B_hi, f0B_hi - f0B_lo))
    a("")
    a("关键：**窗口的“窄”只在 f=1 这个前提下才是硬约束。** 这是 T4b 要拆掉的东西。")
    a("")
    a("在 f=1 前提下，按“ptr 均匀随机切分”先验（n0/M ~ Beta(1,By-1)）算窗口命中概率：")
    a("   P(a <= f0 <= b) = (1-a)^(By-1) - (1-b)^(By-1)")
    a("%-6s %-14s %-14s %-14s %-14s"
      % ("By", "H_local 单炮", "H_local 10炮", "H_lb 单炮", "H_lb 10炮"))
    jointf1 = {}
    for By in (2, 3, 4, 6, 8, 10):
        def win(a_, b_):
            return (1.0 - a_) ** (By - 1) - (1.0 - b_) ** (By - 1)
        wL = win(f0L_lo, f0L_hi)
        wB = win(f0B_lo, f0B_hi)
        jointf1[By] = (wL, wB)
        a("%-6d %-14.4f %-14.3e %-14.4f %-14.3e"
          % (By, wL, wL ** 10, wB, wB ** 10))
    a("⇒ f=1 前提下 `H_local` 的先验代价约 1e-4（By=2）到 0.2（By=8）：**By 大时它并不贵**；")
    a("  `H_local_both` 要 f0 整体偏高，By>=3 时掉到 1e-7 量级 ⇒ 贵，但**依然不是否证**。")
    a("")
    a("若真按 lead 的 21 炮算，直接取 21 次方：By=2 时 H_local %.2e / H_lb %.2e。"
      % (jointf1[2][0] ** 21, jointf1[2][1] ** 21))
    a("")
    a("顺带作废一条旧话：上一轮我写“H_local_both 已被历史读数硬否”是**错的**——")
    a("那等于把 f=1 当结构常数。按 lead 01:22 更正，它只要求 f0 偏大，不荒谬，见 T4b。")
    a("")
    FLOOR = 158 / 320.0
    above = [r for r in READINGS if r[1] >= FLOOR - 1e-12]
    a("另：%.5f = 158/320 这个数**不是**语义无关下界（它要求 f=1）。台账 35 条里 >= 它的"
      % FLOOR)
    a("只有 %d 条 —— 这只说明其余读数的 f<1，什么也没否掉。" % len(above))
    return rows, jointf1


def t4b_freef(band, sfx, cand, stats):
    """(b) 允许 f 自由：两条假设还剩多少约束力。"""
    head("T4b 允许 f 自由（f = 我们填上'golden 也填'的槽占比，随 shape 抖动）")
    a("由 p=(f+g*f+2e/E)/2 与 0<=g<=1、e<=1、F/E=159/160 得三条与语义无关的界：")
    a("   p >= f/2      ⇒ f <= 2p")
    a("   p <= f + 1/160 ⇒ f >= p - 1/160")
    a("   ⇒ 每条读数只把 f 夹到一个区间 [p-1/160, 2p]（下表第 2 列），不再定住任何东西。")
    a("")
    a("%-20s %-8s | %-19s | %-14s | %-14s"
      % ("variant", "实测p", "f 的合法区间", "H_local: f0 下限", "H_lb: f0 下限"))
    rows = []
    for name, p, tag in READINGS:
        if not (BAND_LO - 1e-12 <= p <= BAND_HI + 1e-12):
            continue
        f_lo = max(0.0, p - 1.0 / 160.0)
        f_hi = min(1.0, 2.0 * p)
        # H_local: p <= (f*(1+f0) + 2/160)/2 ，取最优 e=1、最优 f=f_hi 反解 f0
        fmax = min(1.0, 2.0 * p)
        needL = 2.0 * (p - 1.0 / 160.0) / fmax - 1.0 if fmax > 0 else 0.0
        # H_local_both: p <= f*f0 + 1/160 ，取 f=1 反解
        needB = p - 1.0 / 160.0
        rows.append((name, p, tag, f_lo, f_hi, needL, needB))
        a("%-20s %-8.5f | [%.5f, %.5f] | >= %.4f%-7s | >= %.4f"
          % (name, p, f_lo, f_hi, max(0.0, needL), "", needB))
    a("")
    a("两条假设在“f 自由”下退化成什么：")
    nL = [max(0.0, r[5]) for r in rows]
    nB = [r[6] for r in rows]
    a("   H_local      : 唯一的约束是 f0 >= %.4f（只有 p>0.5 的读数才提出要求，p<=0.5 时自动满足）"
      % max(nL))
    a("                  而 f0 的合理范围本来是 [0,1] ⇒ 10 条读数里**没有一条能否掉它**。")
    a("   H_local_both : 唯一的约束是 f0 >= %.4f（= 最大那条读数本身）" % max(nB))
    a("                  仍要求“批 0 装下大半个点集”，先验贵，但**不是**否证。")
    a("")
    a("联合先验代价（f0 ~ Beta(1,By-1)，即 ptr 均匀随机切分；只算“每炮都要满足下限”这件事）：")
    a("%-6s %-16s %-14s %-16s %-14s"
      % ("By", "H_local:10炮", "H_local:21炮", "H_lb:10炮", "H_lb:21炮"))
    joint = {}
    for By in (2, 3, 4, 6, 8, 10):
        def prod(t):
            return float(np.prod([(max(0.0, 1.0 - v)) ** (By - 1) for v in t]))
        jL10 = prod(nL)
        jB10 = prod(nB)
        # 21 炮：只有 10 条可重建，其余按同样的分布再抽 11 次（用平均对数概率外推，明确标注）
        jL21 = jL10 * (jL10 ** (11.0 / 10.0))
        jB21 = jB10 * (jB10 ** (11.0 / 10.0))
        joint[By] = (jL10, jL21, jB10, jB21)
        a("%-6d %-16.3e %-14.3e %-16.3e %-14.3e" % (By, jL10, jL21, jB10, jB21))
    a("（21 炮那两列 = 把 10 条的联合概率按同分布外推到 21 炮，是估计不是实测。）")
    a("")
    a("⇒ 判决（这正是 lead 要的 (b)）：")
    a("   ① 允许 f 自由后，单条读数上 H_local 只剩 f0 >= %.4f 这一条单边界，而 f0 的本体" % max(nL))
    a("      范围是 [0,1] ⇒ **没有任何一条 0<p<1 的读数能否掉它**。")
    a("      但“每炮都要满足”联合起来是有代价的，且代价依赖测不到的 By：")
    jL2 = float(np.prod([(max(0.0, 1.0 - v)) for v in nL]))
    jL6 = float(np.prod([(max(0.0, 1.0 - v)) ** 5 for v in nL]))
    a("      By=2 联合 %.3f / By=6 联合 %.2e ⇒ By 小则没成本、By 大则有 1e-4 量级成本。" % (jL2, jL6))
    a("      → 结论：**不是被否，是“按 By 记账的先验成本”**，所以仍判“不可检验/存疑”。")
    a("   ② H_local_both 的约束比它强一档（f0 >= %.4f），By>=4 时联合先验已到 1e-12 量级" % max(nB))
    a("      ⇒ 可判“先验贵”，仍不可判“假”（lead 的“留末位”即此意）。")
    a("   ③ 因此在中间值上**唯一可否证的假设是 H_null（我们已经对了，预测 p=1）**。")
    return rows, joint


# ----------------------------------------------------------------------------
# 6. T5 0.325 的算术（Q4）
# ----------------------------------------------------------------------------
def t5_325():
    head("T5  v195 的 0.325：按正确分解它还剩多少信息？（Q4）")
    E, F, Z = 160, 159, 1
    a("旧口径（p=(f+g)/2 + 满填恒等式）已经作废。现行分解：p = (f + g*f + 2e/E)/2。")
    a("⇒ p >= f/2、p <= f + 1/160 ⇒ f ∈ [p-1/160, 2p]。代入 p=0.325：")
    f_lo = max(0.0, 0.325 - 1.0 / 160.0)
    f_hi = min(1.0, 2.0 * 0.325)
    a("   f ∈ [%.5f, %.5f]" % (f_lo, f_hi))
    a("   若 e=1、g≈0（最近 K 选错则 row1 基本对不上）：0.325 = (f + 0.0125)/2 ⇒ f = %.4f"
      % (2 * 0.325 - 2.0 / 160.0))
    a("   即该炮我们只填上 golden 约 %.1f%% 的槽 —— 落在后缀族 f 的合法区间内"
      % (100.0 * (2 * 0.325 - 2.0 / 160.0)))
    a("   （后缀族 8 条要求 f >= %.4f … %.4f；v202 闭窗那条 p=0.16875 ⇒ f <= %.4f）"
      % (max(0.0, min(p for n, p, t in READINGS if t == "suffix") - 1.0 / 160.0),
         max(0.0, max(p for n, p, t in READINGS if t == "suffix") - 1.0 / 160.0),
         2 * 0.16875))
    a("")
    a("⇒ 撤回上一轮写在 §1 的两句话：")
    a("   ① “p >= 158/320 是与语义无关的下界” —— 错，它额外要求 f=1。")
    a("   ② “0.325 同时否掉了 v195 自己的语义（预测 1.0）” —— 也错，只在 f=1 的该炮上成立。")
    a("")
    a("反过来算：要让 p=0.325 与 f=1 相容，需要 g 满足 0.325 = (1+g+0.0125)/2 ⇒ g = %.4f < 0 ⇒ 不可能。"
      % (2 * 0.325 - 1.0 - 2.0 / 160.0))
    a("   ⇒ 唯一能说的一句是：**那一炮的 f < 1**（我们没填满 golden 的槽）。")
    a("   而 why325 的 kernel 对拍给出“v195 与 v115 填充掩码逐位相同 2425/2425”")
    a("   ⇒ f 的差别不是“最近 K vs 扫描序”造成的，是**该次提交抽到的 shape** 造成的。")
    a("   ⇒ 结论：这一炮对“选哪 K 个 / row1 坐标系 / 落批映射”**零信息**。")
    a("")
    a("按 H_local 重算 v195 的预测（只在 f=1 时适用，作为“已作废的旧预测”留档）：")
    a("   u = B + Z2, v = m0 + Z2, B=|G∩W| ∈ {158,159}, Z2 = B-158, m0 <= 159")
    a("   ⇒ p = (B+Z2+m0+Z2)/320 ∈ [%.5f, %.5f]"
      % (158 / 320.0, (160 + 160) / 320.0))
    a("   现在这个区间不再是判决书：它只是 f=1 分支下的一句话，而该炮 f=%.4f。"
      % (2 * 0.325 - 2.0 / 160.0))
    a("")
    a("⇒ 对每条假设的净效果：**0.325 既不证实也不否证任何一条**（含 H_local、含 H_dist_set）。")
    a("   它唯一钉死的事实是：该炮 f = %.4f < 1，而我们没有任何办法在别炮上复现同一个 f"
      % (2 * 0.325 - 2.0 / 160.0))
    a("   ⇒ **任何把 f 当常数的中间值推理都不成立**（这正是旧口径错的地方）。")


# ----------------------------------------------------------------------------
# 7. T6 用自建布局做闭式核验（唯一依赖我构造布局的部分）
# ----------------------------------------------------------------------------
def build_case(M=80, K=2, Bx=8, By=8, r=0.6, per=4):
    """构造：每个查询在自己的 x 批里有 per=4 个命中点，
    '扫到的前两个' 与 '最近的两个' 是不同的一对（互不重叠）。
    查询 0（属于批 0）故意没有任何命中 ⇒ F = M*K - K = 159，空槽落在批 0。"""
    NB = 80
    N = NB * Bx
    xs = np.empty((N, 2))
    ys = np.empty((M, 2))
    px = equal_ptr(N, Bx)
    py = equal_ptr(M, By)
    for b in range(Bx):
        base = 100.0 * b
        for t in range(NB // 8):
            qx = base + 2.0 * t
            ys[b * (M // By) + t] = (qx, 0.0)
            offs = [(0.50, 0.0), (-0.45, 0.0), (1.5, 1.5), (1.6, -1.2),
                    (1.2, 1.7), (1.7, 1.1), (0.0, 0.30), (0.0, -0.20)]
            for u, (dx, dy) in enumerate(offs):
                xs[px[b] + 8 * t + u] = (qx + dx, dy)
    # 让查询 0 只有 1 个命中（不是 0 个）：K=2 时恰好留下 1 个空槽，
    # 且这个空槽落在批 0 ⇒ golden 填 159 槽、Z=1，与台账实测比例一致
    for u in range(1, 8):
        xs[px[0] + u] = (500.0 + u, 500.0)
    return xs, ys, px, py, r


def run_case(xs, ys, px, py, K, r, win, row1_local, row0_local, pick):
    M = ys.shape[0]
    E = M * K
    out = np.full((2, E), -1, dtype=np.int64)
    By = len(py) - 1
    for i in range(M):
        b = int(np.searchsorted(py, i, side="right") - 1)
        s = 0 if win == "full" else px[min(b, len(px) - 2)]
        e = len(xs) if win == "full" else (
            px[min(b, len(px) - 2) + 1] if win == "closed" else len(xs))
        d2 = ((xs[s:e] - ys[i]) ** 2).sum(axis=1)
        idx = np.nonzero(d2 <= r * r)[0]
        if pick == "dist" and len(idx) > K:
            order = np.argsort(d2[idx], kind="stable")
            idx = np.sort(idx[order[:K]])
        else:
            idx = idx[:K]
        for t, j in enumerate(idx):
            jj = int(j + s)
            out[0, i * K + t] = i - py[b] if row0_local else i
            out[1, i * K + t] = jj - px[min(b, len(px) - 2)] if row1_local else jj
    return out


def compare(o_ours, o_gold):
    u = int((o_ours[0] == o_gold[0]).sum())
    v = int((o_ours[1] == o_gold[1]).sum())
    E = o_ours.shape[1]
    return (u + v) / (2.0 * E), u, v, E


def t6_layout():
    head("T6  闭式的数据核验（唯一依赖我构造布局的一节）")
    M, K, Bx, By = 80, 2, 8, 8
    xs, ys, px, py, r = build_case(M, K, Bx, By)
    E = M * K
    g = run_case(xs, ys, px, py, K, r, "suffix", True, False, "scan")   # golden: 局部 row1
    o_scan = run_case(xs, ys, px, py, K, r, "suffix", False, False, "scan")
    o_dist = run_case(xs, ys, px, py, K, r, "suffix", False, False, "dist")
    gb = run_case(xs, ys, px, py, K, r, "suffix", True, True, "scan")
    n0 = n0_of(py, By, Bx, M)
    fill = int((g[0] >= 0).sum())
    b = np.zeros(M, dtype=int)
    for k in range(By):
        b[py[k]:py[k + 1]] = k
    qslot = np.arange(E) // K
    bslot = b[qslot]
    s0 = int(((g[0] >= 0) & (bslot == 0)).sum())
    Z = E - fill
    a("构造：M=%d K=%d Bx=%d By=%d r=%.2f；px 均分、py 均分" % (M, K, Bx, By, r))
    a("      ⇒ 批 0 查询数 n0=%d，golden 填 %d 槽（空 %d），批 0 已填槽 s0=%d"
      % (n0, fill, Z, s0))
    a("")
    a("%-38s %-9s %-8s %-5s %-5s %s"
      % ("比较", "p(模型)", "p(闭式)", "u", "v", "一致"))
    p1, u1, v1, _ = compare(o_scan, g)
    c1 = p_local(E, fill, Z, s0)
    a("%-38s %-9.6f %-8.6f %-5d %-5d %s"
      % ("ours后缀扫描+全局row1 vs golden局部row1", p1, c1, u1, v1,
         "YES" if abs(p1 - c1) < 1e-12 else "NO"))
    p2, u2, v2, _ = compare(o_scan, gb)
    c2 = p_local_both(E, Z, s0)
    a("%-38s %-9.6f %-8.6f %-5d %-5d %s"
      % ("同上 vs golden 双局部", p2, c2, u2, v2,
         "YES" if abs(p2 - c2) < 1e-12 else "NO"))
    p3, u3, v3, _ = compare(o_dist, g)
    posG = set(np.nonzero(g[0] >= 0)[0].tolist())
    posD = set(np.nonzero(o_dist[0] >= 0)[0].tolist())
    B = len(posG & posD)
    Z2 = E - len(posG | posD)
    m0 = int(sum(1 for s in (posG & posD) if g[1, s] == o_dist[1, s]))
    c3 = (B + Z2 + m0 + Z2) / (2.0 * E)
    a("%-38s %-9.6f %-8.6f %-5d %-5d %s"
      % ("ours后缀最近K+全局row1 vs golden局部row1", p3, c3, u3, v3,
         "YES" if abs(p3 - c3) < 1e-12 else "NO"))
    a("")
    a("其中：我们填的槽数 %d，与 golden 的集合重叠 B=%d（并集外还剩 Z2=%d 个双方都空的槽），"
      % (len(posD), B, Z2))
    a("      双方都填且 row1 相同的槽数 m0=%d（占 golden 批 0 槽 s0=%d 的 %.1f%%）"
      % (m0, s0, 100.0 * m0 / max(s0, 1)))
    a("")
    a("⇒ 闭式 (161+s0)/320 与 (s0+Z)/E 在真实矩阵上逐位成立；")
    a("⇒ 最近-K（索引升序输出）与扫描序前 K 在这套布局下 0 重叠。**在 f=1 分支下**")
    a("   v195 应读 (B+Z2+m0+Z2)/320 ≈ %.5f，而不是 0.325；但 f 自由时这个数不成立" % p3)
    a("   （该炮只要 f=0.6375 就能把 0.325 解释掉）⇒ 本行**不能**当判决书，只能核验代数。")
    a("")
    a("注意方向：本例是我构造的（每个查询 4 个命中、前两个与最近两个刻意错开），")
    a("      它只能核验代数，不能证明判题机的布局也这样；真实 m0/s0 会更大。")
    return dict(p1=p1, p2=p2, p3=p3, s0=s0, n0=n0, fill=fill, B=B, m0=m0)


# ----------------------------------------------------------------------------
# 8. T7 决策表：v198 读什么能定案
# ----------------------------------------------------------------------------
def t7_decision():
    head("T7  v198-localj 的读数如何定案（按 01:22 口径重写）")
    a("v198 = 后缀窗 + row1 局部号（row0 仍全局）。在 p=(f+g*f+2e/E)/2 下：")
    a("")
    a("%-12s %-34s %s" % ("v198 读数", "实际含义", "能下的判决"))
    a("%-12s %-34s %s" % ("1.00000", "f=1 且 g=1（逐位相同）", "H_local 成立、用例 2 解开"))
    a("%-12s %-34s %s" % ("0.5-0.70", "该炮 f/g 不足 1", "不否证任何假设，只能继续打"))
    a("%-12s %-34s %s" % ("< 0.50", "该炮 f<1（没填满）", "零语义信息；连续两炮则先查包"))
    a("")
    a("⇒ 旧版这里写“读别的 ⇒ H_local 被否”是错的：中间值无法与任何假设矛盾。")
    a("⇒ “1.0 才定案”这条不变，但它的逻辑变了：不是因为“1.0 之外都可否”，而是因为")
    a("   只有 1.0 是“逐位相同”这个结构的直接观测。")


# ----------------------------------------------------------------------------
# 9. 报告生成
# ----------------------------------------------------------------------------
def build_report(rows, band, sfx, cand, stats, n0s, t4rows, t6,
                 t4brows=None, joint=None, jointf1=None):
    L = []
    w = L.append
    w("# REPORT2 — `04 Radius` 用例 2：`H_local` 专项复审（数值模型第二轮）")
    w("")
    w("> 生成方式：`python build/modeldist/sim.py`（本文件由脚本写出，正文数字全部来自脚本变量）。")
    w("> 上一轮的 `REPORT.md` / `_archive_sim_v1.py` 是 v1 假设空间（C1/C2/C3）的产物，本报告不复用它。")
    w("> 观测集 = `build/shotlog.tsv` 里全部 **35 条** WA 用例 2 读数；后缀族标签来自台账。")
    w("")
    w("## 0. 口径（**2026-11-18 01:22 已更正，以此为准**）")
    w("")
    w("- 判分：逐元素，`precision = matched/(2E)`，`E = M*K`，只有 `1.0` 是 Pass。")
    w("- 实测比例：golden 填充率 `F/E = 159/160`（v186 全空探针）；`35/35` 读数在 `1/160` 网格上。")
    w("- **正确分解不是 `p=(f+g)/2`，而是 `p = (f + g·f + 2e/E)/2`**，其中")
    w("  `f` = 我们填的槽里 golden 也填的比例，`g` = 这些槽里 `row1` 也对上的比例，`e` = 两边都留空的槽。")
    w("  由 `F/E = 159/160` 得 `e/E <= 1/160`，于是两条与语义无关的界：")
    w("  **`p >= f/2`** 与 **`p <= f + 1/160`**（`⇒ f <= 2p` 仍成立，旧结论保留）。")
    w("- ⛔ 作废：上一轮写的“`p >= 0.49375` 是与语义无关的下界”“31 条 `<0.5` 与恒等式冲突”。")
    w("  两者都额外要求 `f = 1`，而 `f` **随每次提交的 shape 重抽**，不是结构常数。")
    w("- 判据只用于**排除**：`p` 是中间值时不证明方向（纪律 2）。")
    w("")
    w("## 1. 结论")
    w("")
    w("**总判决（先说最硬的一句）：在这批中间值上，没有一条“drift”假设可以被检验。**")
    w("理由是结构性的：用例 2 每次提交重随机 ⇒ `f`、`f0` 每炮重抽 ⇒ 每条读数都是")
    w("`(f, f0, g)` 的一次抽样，而每条假设对 `p` 的要求只是“`f0` 落在某个区间里”。")
    w("只要 `f0` 的先验没被钉死，**同一个 `p` 就能被每一条假设解释**。")
    w("")
    w("| 假设 | 判决 | 依据（数字见 §2） |")
    w("|---|---|---|")
    w("| **`H_null`**：我们已经是 golden 的语义 | **否掉（唯一可否证的）** | 它预测 `p = 1` 恒等；35 条读数全部 `p < 1`，逐条矛盾 |")
    nLmax = max(r[5] for r in t4brows) if t4brows else 0.0
    nBmax = max(r[6] for r in t4brows) if t4brows else 0.0
    f0L_lo = min(r[5] for r in t4rows)
    f0L_hi = max(r[5] for r in t4rows)
    f0B_lo = min(r[7] for r in t4rows)
    f0B_hi = max(r[7] for r in t4rows)
    w("| **`H_local`**：`row1` = `j - px[b]` | **不可检验 / 存疑** | `f` 自由时单条只剩 `f0 >= %.3f`；`f=1` 时窗口 `[%.4f, %.4f]`（`By=8` 时联合代价 `%.2f`）。联合代价依赖测不到的 `By` |"
      % (nLmax, f0L_lo, f0L_hi, jointf1[8][0] ** 10))
    w("| **`H_local_both`**：`row0` 也局部 | **未被否（撤回旧“否掉”）** | `f=1` 时要求 `f0 ∈ [%.4f, %.4f]`；`f` 自由时 `f0 >= %.3f`。贵，但相容 |"
      % (f0B_lo, f0B_hi, nBmax))
    w("| **`H_dist_set`**：按距离取 K | **未被检验** | `0.325` 对它零信息（§1.3） |")
    w("| **`H_scan_global`** = `H_null` | 见第一行 | 两者是同一句话 |")
    w("")
    w("**在本口径下“不可检验”的假设（直说，不绕）**：`H_local`、`H_local_both`、`H_dist_set`，")
    w("以及任何只在“批内号 / 选哪 K 个 / 落批映射 / 起点”上做**单变量**改动的假设。")
    w("它们对 `p` 的全部要求都能被 `f`（每炮的填充覆盖率）与 `f0`（批 0 的槽占比）两个")
    w("本报告测不到的随机量吸收。**可检验的只有一条：`H_null`，它的预测是点值 `1.0`。**")
    w("")
    w("### 1.1 lead 要的 (a)：**如果强制 `f = 1`**，两条假设各自需要什么 `f0`")
    w("")
    w("`f=1`（我们填满 golden 的每一个槽）+ `row0 = i` 两边都对 + 空槽 `(-1,-1)` ⇒ 两条闭式：")
    w("")
    w("- **`H_local`**：`p = (E + s0 + Z)/(2E) = (161+s0)/320`，`s0` = 批 0 的已填槽数 ⇒")
    w("  `s0 = 2x - 161`，**`f0 = s0/159 = (2x-161)/159`**（`x = p*160`）。")
    w("  in-band 10 条隐含 `f0` 逐炮落在 **`[%.4f, %.4f]`**（窗口宽 `%.3f`），"
      % (f0L_lo, f0L_hi, f0L_hi - f0L_lo))
    w("  且 `s0` 必须是**奇数**（`K=2` 时 `s0` 偶数的读数不在网格上）。")
    w("- **`H_local_both`**：`p = (s0+Z)/E = (s0+1)/160` ⇒ `s0 = x-1`，**`f0 = (x-1)/159`**。")
    w("  in-band 10 条隐含 `f0` 落在 **`[%.4f, %.4f]`** ⇒ 要覆盖整带就必须 `f0 >= %.3f`。"
      % (f0B_lo, f0B_hi, f0B_hi))
    w("")
    w("把这两个窗口放到“`ptr` 均匀随机切分”先验下（`n0/M ~ Beta(1, By-1)`）：")
    w("")
    w("| By | `H_local` 单炮 | `H_local` 10 炮 | `H_local` 21 炮 | `H_local_both` 单炮 | `H_local_both` 10 炮 |")
    w("|---|---|---|---|---|---|")
    for By in (2, 3, 4, 6, 8, 10):
        wL, wB = jointf1[By]
        w("| %d | %.4f | %.2e | %.2e | %.4f | %.2e |"
          % (By, wL, wL ** 10, wL ** 21, wB, wB ** 10))
    w("")
    w("读法：**`f=1` 下 `H_local` 只在 `By` 小的时候贵**（`By=2` 联合 `%.1e`），"
      % (jointf1[2][0] ** 10))
    w("`By>=6` 时它几乎不花代价（`%.2f`）⇒ 单靠 `f0` 先验**否不掉** `H_local`。" % (jointf1[6][0] ** 10))
    w("`H_local_both` 在任何 `By` 下都更贵（`By>=3` 联合约 `%.0e`），但它是“贵”，不是“不可能”。"
      % (jointf1[3][1] ** 10))
    w("")
    w("### 1.2 lead 要的 (b)：**如果允许 `f` 自由**，这两条假设还剩多少约束力")
    w("")
    w("由 `p >= f/2`、`p <= f + 1/160` 得每条读数只把 `f` 夹进 `[p-1/160, 2p]`，")
    w("再对 `H_local` 取最优 `e=1`、最优 `f = min(1, 2p)` 反解 `f0` 的下限：")
    w("")
    w("- **`H_local`：唯一约束 `f0 >= %.3f`**，而且只有 `p > 0.5` 的读数才提出要求" % nLmax)
    w("  （`p <= 0.5` 时 `f` 可以取到 `2p <= 1`，下限自动满足）⇒ **单条读数上约束力 = 0**：")
    w("  没有一条 `0<p<1` 的读数能把它否掉。")
    w("- **`H_local_both`：唯一约束 `f0 >= %.3f`**（= 最大那条读数本身，`f=1` 最好情况），" % nBmax)
    w("  `f < 1` 时要求更高。单条上同样是否不掉的。")
    w("")
    w("**但“联合起来”是另一回事，必须分开说**：每炮都要求 `f0` 超过下限 ⇒ 联合概率是上面那些")
    w("下限的乘积（下表，`P(f0 >= t) = (1-t)^(By-1)`）：")
    w("")
    w("| By | `H_local` 10 炮 | `H_local` 21 炮 | `H_local_both` 10 炮 | `H_local_both` 21 炮 |")
    w("|---|---|---|---|---|")
    for By in (2, 3, 4, 6, 8, 10):
        jL10, jL21, jB10, jB21 = joint[By]
        w("| %d | %.2e | %.2e | %.2e | %.2e |" % (By, jL10, jL21, jB10, jB21))
    w("")
    w("（21 炮两列 = 把 10 条的联合概率按同分布外推，是估计不是实测。）")
    w("")
    w("读法（**这是本报告最需要小心的一句话**）：")
    w("")
    w("- 单条读数：两条假设都**不被否**（`f0` 的本体范围是 `[0,1]`，下限都在里面）。")
    w("- 联合 + 均匀随机切分先验：`H_local` 的代价随 `By` 陡降（`By=2` 是 `%.2f`，`By=6` 是 `%.1e`，" % (joint[2][0], joint[6][0]))
    w("  `By=10` 是 `%.1e`）；`H_local_both` 的代价从一开始就更贵（`By=2` 已是 `%.1e`）。" % (joint[10][0], joint[2][2]))
    w("- ⇒ **`H_local` 的判决取决于一个本报告测不到的量：用例 2 的 `By`。** `By` 小则先验很贵，")
    w("  `By` 大则几乎免费。按 §3 的 `n0` 均值反推是 `By≈6`，那里 `H_local` 的联合代价 `~1e-4`")
    w("  —— **真实但不能定案的成本**，因为它依赖“每炮独立均匀随机切分”这个先验。")
    w("")
    w("⇒ **(b) 的答案：单条读数上，两条假设都只剩一条单边不等式，没有一条实测读数能否掉它们**；")
    w("联合上，`H_local` 只在 `By` 大时便宜（`By>=6` 仍有 `1e-4` 的前置代价），`H_local_both` 到处都贵。")
    w("这不是我把参数放松了，而是 `p=(f+g·f+2e/E)/2` 这个分解允许 `f` 吸收任意多的差距。")
    w("")
    w("### 1.3 `0.325` 的处置（**降级：对本报告所有语义假设零信息**）")
    w("")
    w("代入 `p = 0.325`、`e = 1`、`g ≈ 0`：`0.325 = (f + 0.0125)/2` ⇒ **`f = 0.6375`**")
    w("（`f ∈ [%.4f, %.4f]`），即那一炮我们只填上 golden 六成多的槽 —— 落在后缀族的合法区间内"
      % (max(0.0, 0.325 - 1 / 160.0), min(1.0, 2 * 0.325)))
    w("（对照 `v202` 闭窗那条 `p = 0.16875` ⇒ 只要求 `f >= 0.1625`、且 `f <= 0.3375`）。")
    w("而 `why325` 的 kernel 对拍给出“`v195` 与 `v115` 填充掩码")
    w("**逐位相同 2425/2425**” ⇒ `f` 的差别不是“最近 K vs 扫描序”造成的，是该次提交抽到的 shape 造成的。")
    w("")
    sfx_p = [r[1] for r in rows if r[4] == "suffix"]
    w("⇒ **它既不证实也不否证任何一条**（含 `H_local`、含 `H_dist_set`）。它唯一钉死的事实是：")
    w("**`f` 不是结构常数。** 光看后缀族自己（%d 条，`p ∈ [%.5f, %.5f]`）就要求"
      % (len(sfx_p), min(sfx_p), max(sfx_p)))
    w("`f >= %.4f` 到 `f >= %.4f`；`0.325` 那一炮反解出 `f = %.4f`，正好落在同一条带里。"
      % (max(0.0, min(sfx_p) - 1.0 / 160.0), max(0.0, max(sfx_p) - 1.0 / 160.0),
         2 * 0.325 - 2.0 / 160.0))
    w("⇒ 把 `f` 当常数的任何中间值推理都不成立。")
    w("")
    w("**这条修正的模型层后果（比 0.325 本身值钱）**：用例 2 每炮重随机 ⇒ `f` 每炮重抽 ⇒")
    w("**任何中间值都无法跨炮归因**。于是每个假设的判别力只剩一件事：**它是否预测 `1.0`**。")
    w("`H_local`（满填时）预测 `1.0`；`H_dist_set`（若 golden 也最近 K）预测 `1.0`；")
    w("读任何别的数，**两边都活着**。这就是为什么整份报告里唯一有判决力的一行永远是 `v198` 的那个读数。")
    w("")
    w("**先验判决的落点（T2，条件性结论）**：`H_local` + `1/160` 网格 + 满填，把 `(E,K,M)` 压到极少数几组；")
    full = [c for c in cand if c["okL"] == len(band)]
    w("能复现全部 in-band 读数的只有：%s。"
      % ("；".join("`E=%d,K=%d,M=%d`" % (c["E"], c["K"], c["M"]) for c in full)))
    c80 = next(c for c in full if c["E"] == 160 and c["K"] == 2)
    w("其中 `K>=2` 的三组是同一件事的三种刻度（`(160,2,80)`、`(320,2,160)`、`(320,4,80)`），")
    w("以 `(E=160,K=2,M=80)` 为准，它们的隐含 `n0` 就是 `%s`；`K=1` 的两组（`M=160/320`）"
      "在算术上也能过，但 `K=1` 意味着每查询最多存 1 个邻居，与“扫描序前 K”的 K 无关，"
      "**不是可检验的分支，先挂起**。" % (c80["n0L"],))
    w("**`M=40 / K=4` 被 in-band 的奇偶性直接排除**（只能复现 6/10：`K=4` 时 "
      "`x=(160+4n0)/2` 只能取偶数，而 4 条读数是奇数）。")
    w("这条 `(E,K,M)` 识别不是判决，但它给出一个可被独立仪器炮检验的硬预测：")
    w("若 `E=160`，则判题机用例 2 是 `M=80, K=2`（159/160 填满 ⇒ 平均每查询 1.99 个邻居）。")
    w("")
    w("## 2. 逐条残差表（分两类口径，**这是 lead 要的 (a)/(b) 的表格版**）")
    w("")
    w("`H_null` = golden 就是我们后缀窗扫描序的语义（预测 `p = 1` 恒等）。")
    w("`H_local` / `H_local_both` 的自由参数是每炮一个整数 `s0`（等价 `n0` / `f0`）。")
    w("")
    w("### 2.1 (a) 强制 `f = 1`：逐条隐含 `f0` 与残差")
    w("")
    w("| variant | 实测 p | `x=p*160` | H_local `s0` | H_local `f0` | H_local_both `s0` | H_local_both `f0` | H_null 残差 `1-p` |")
    w("|---|---|---|---|---|---|---|---|")
    for (name, p, tag, x, s0L, f0L, s0B, f0B) in t4rows:
        w("| `%s` | %.5f | %d | %d | %.4f | %d | %.4f | %.5f |"
          % (name, p, x, s0L, f0L, s0B, f0B, 1.0 - p))
    w("")
    w("**读法**：")
    w("")
    w("- `H_null` 对每条读数都差 `1-p >= 0.30` ⇒ **逐条否掉**（这是唯一被否掉的假设）。")
    w("- `H_local` / `H_local_both` 在 `f=1` 下残差**恒为 0**（每炮一个整数自由参数）⇒")
    w("  这张表不能用来选它们，只能读出它们各自要求的 `f0`，再拿 `f0` 的先验去比（§1.1）。")
    w("- `H_local` 要求 `s0` 为奇数（`K=2` 时），10 条全部满足；等长切分只能给出其中的")
    w("  %d/10 条 ⇒ **等长切分被读数本身排除**，`ptr_y` 必须不等长/每炮重随机。"
      % sum(1 for r in t4rows if any(80 // By == r[3] - 80 for By in range(2, 21))))
    w("")
    w("### 2.2 (b) 允许 `f` 自由：每条读数只夹住 `f`，不再定住任何东西")
    w("")
    w("| variant | 实测 p | `f` 的合法区间 | H_local 需要的 `f0` 下限 | H_local_both 需要的 `f0` 下限 |")
    w("|---|---|---|---|---|")
    for (name, p, tag, f_lo, f_hi, needL, needB) in t4brows:
        w("| `%s` | %.5f | `[%.5f, %.5f]` | %.4f | %.4f |"
          % (name, p, f_lo, f_hi, max(0.0, needL), needB))
    w("")
    w("`f` 的区间由 `p >= f/2`、`p <= f + 1/160` 直接得；`f0` 下限由各自闭式在最优情形")
    w("（`e=1`、`f` 取上界；`H_local_both` 取 `f=1`）反解。**两列的差别就是两条假设剩下的全部判别力。**")
    w("")
    w("**纳入规则与计数口径（把差异摊开，别含糊）**：")
    w("")
    w("- 表里 10 条 = `build/shotlog.tsv` **全部 35 条** WA 用例 2 读数中，落在 `[0.5125, 0.70]`")
    w("  的那 10 条（**逐条列名**见上表，谁都能复核）。")
    w("- 台账里标签为**后缀窗 + 全局 `row1` + 扫描序**的干净读数只有 **8 条**，全部落在带内：")
    w("  `v114 0.51875`、`v115 0.70`、`v115 0.5875`、`v168 0.64375`、`v170 0.525`、`v171 0.6375`、")
    w("  `v189 0.6125`、`v190 0.56875`；带内另外 2 条（`v183`/`v185`）是全量窗的读数。")
    w("- **lead 说的“后缀族 21 条”我无法从台账逐条重建**：台账里 35 条 WA 读数中只有 10 条 ≥ 0.5125，")
    w("  没有 21 条能同时落在 `0.5125–0.70`。可能是把“窗口族”（后缀 + 全量 + 闭窗，含 `0.15/0.16875/0.275` 那些）")
    w("  算成了 21 条，或含了未入账的早期炮。**本报告的判决不依赖这个计数**：")
    w("  10 条已经足够给出 §1.1/§1.2 的联合概率，21 炮只是把同一个数再乘 11 次方。")
    w("- 与“`p >= 0.49375`”的关系（**旧口径，只作留痕**）：整本台账里 ≥ `158/320` 的只有 **11 条**")
    w("  （上面 10 条 + `v169 0.50625`），其余 **24 条** 要求 `f < 1`。按新分解这 24 条")
    w("  **既不支持也不否证任何假设**——它们只是 `f` 抽低了。")
    w("")
    w("**`H_dist_set`（golden 按距离取 K）放不进这两张表，原因要写明**：对**扫描序**包它预测")
    w("`p = (f + f·m0/s0 + 2e/E)/2`，`m0` = 批 0 里“我们扫出来的 `j` 恰好也是 golden 最近 K”的槽数。")
    w("`m0` 又是每炮一个自由整数 ⇒ 它和 `H_local` 一样能“贴”任何读数，覆盖性同样零判别力。")
    w("它唯一的判别式也是 `1.0`：**if golden = 距离最近 K，则我们发一个“距离最近 K”的包（`v195`）")
    w("就该读 `1.0`；实测 `0.325` 不等于 `1.0` ⇒ 这一炮只否掉“v195 = golden”这件事**")
    w("（而“v195 ≠ golden”本来就知道，否则不会 WA）。**在 `f` 自由的口径下，`0.325` 连“golden 不是最近 K”")
    w("都推不出来**——那一炮完全可以是 `f = 0.6375`、选 K 规则一致但因为别的维度（窗/剔除/落批）")
    w("没填上那么多槽。⇒ **`H_dist_set` 回到“未被检验”**（AGENTS 01:22 已降级）。")
    w("")
    w("## 3. `f0` 的分布（Q1，文本直方图）")
    w("")
    w("模型：`ptr_y` 把 `M` 个查询切成 `By` 段（均匀随机切点 = Dirichlet(1,…,1) 的离散版），")
    w("`b_x = min(b_y, Bx-1)`，`Bx >= By`；填满 159/160 ⇒ `s0 ≈ K*n0`。每格 20000 次 MC。")
    w("")
    for By in (2, 4, 8):
        d = stats[(160, By)]["draws"]
        w("**By = %d**（均分给 `n0 = %d`）—— 随机切分的 `n0` 直方图（M=80，10 个箱）："
          % (By, stats[(160, By)]["n0e"]))
        w("")
        w("```")
        hist, edges = np.histogram(d, bins=10, range=(0, 80))
        mx = hist.max()
        for k in range(10):
            bar = "#" * int(round(40.0 * hist[k] / mx))
            w("n0 %3d-%3d |%-40s| %5.3f" % (edges[k], edges[k + 1], bar,
                                            hist[k] / float(len(d))))
        obs = [v for v in n0s if 0 <= v <= 80]
        w("观测（in-band 10 条，M=80 口径）n0 = %s" % (obs,))
        w("")
        w("```")
        w("`P(n0 <= 0.40*M) = %.3f`；10 炮全部满足的概率 `%.2e`；21 炮全部满足 `%.2e`。"
          % (stats[(160, By)]["p_lo"], stats[(160, By)]["p_lo"] ** 10, stats[(160, By)]["p_lo"] ** 21))
        w("")
    w("| By | 均分 n0 | P(n0<=0.40M) | P(n0>=0.5125M) | P(10 炮全<=0.40M) | P(21 炮全<=0.40M) |")
    w("|---|---|---|---|---|---|")
    for By in (2, 3, 4, 6, 8, 10):
        s = stats[(160, By)]
        w("| %d | %d | %.3f | %.4f | %.2e | %.2e |"
          % (By, s["n0e"], s["p_lo"], s["p_hi"], s["p_lo"] ** 10, s["p_lo"] ** 21))
    w("")
    w("**Q1 回答（注意：这一整节都是 `f = 1` 分支的算术）**：`f0` 落到 `0.019–0.396` 这个窗口里，")
    w("在随机切分下**完全自然**（`By=8` 时单炮命中率 `%.2f`），" % jointf1[8][0])
    w("但“**每一次提交**都落在这个区间”这件事随 `By` 剧烈变化：`By=2` 的概率是 `%.1e`，" % (jointf1[2][0] ** 10))
    w("`By=4` 是 `%.2f`，`By=6` 是 `%.2f`，`By=8` 是 `%.2f`（10 炮全部，21 炮见上表）。"
      % (jointf1[4][0] ** 10, jointf1[6][0] ** 10, jointf1[8][0] ** 10))
    w("⇒ 即使按 `f=1` 这个**最有利**于判决的口径，`H_local` 的判决也只能落在“`By` 大时先验便宜、")
    w("`By` 小时先验贵”这一层，**不足以否掉它**。")
    w("")
    mean_n0 = float(np.mean(n0s))
    w("**反过来问“那 `By` 到底该多大”**：观测 10 条 `n0` 的均值是 `%.2f`，而均匀随机切分下" % mean_n0)
    w("`E[n0] = M/By` ⇒ `By` 的点估计 `%.1f`，正好落在 `By=6` 附近（该处窗口命中率 `%.2f`、"
      % (80.0 / mean_n0, jointf1[6][0] ** 10))
    w("10 炮全中）。⇒ 只要 `ptr` 每炮重随机且 `By≈6`，`H_local` 在 `f0` 先验上就是自洽的；")
    w("`By` 小（`2–4`）时先验很贵（1e-4 量级），但**贵不等于被否**。")
    w("**注意这一整段都是 `f=1` 分支**；`f` 自由时（§1.2）连这个成本都换成另一张表。")
    w("（`By` 的点估计依赖“均匀切点”这个先验；若判题机的切分本身偏斜，这条估计会跟着动，但")
    w("“10 炮全部落在窗口内”的概率**上界**仍由 T3 表给出，方向不变。）")
    w("")
    w("## 4. 这些结论里，哪些依赖我构造的布局、依赖到什么程度")
    w("")
    w("- **不依赖**（组合/算术，占本报告结论的绝大部分）：")
    w("  1. 闭式 `p=(161+s0)/320`、`p=(s0+Z)/E` —— 只用“两边填同一槽集合 + row0=i + 空槽 `(-1,-1)`”，")
    w("     与 x/y 怎么摆无关（T6 只是把这条代数在真实矩阵上复核了一遍）。")
    w("  2. 网格约束与 `(E,K,M)` 的可识别性（T2）—— 只用 `p*160 ∈ Z` 与 `F/E=159/160`。")
    w("  3. `f0` 的分布（T3）—— 只用“`ptr` 怎么切”，完全不看坐标。")
    w("  4. `0.325` 的算术（T5）—— 只用 `p >= f/2`、`p <= f + 1/160` 两条与语义无关的界。")
    w("- **依赖**（只有一处）：T6 的核验矩阵是我构造的（`M=80,K=2,Bx=By=8`，每查询 4 个命中、")
    w("  “扫描序前 2”与“最近 2”刻意不重叠）。它**只**用来核验闭式的代数正确性，")
    w("  以及给出 `m0/s0` 的一个**最坏情形**实测值（`%.0f%%`，T6 里 `m0=%d / s0=%d`）。"
      % (100.0 * t6["m0"] / max(t6["s0"], 1), t6["m0"], t6["s0"]))
    w("  真实数据上“扫描序前 K”与“最近 K”的重合只会更高 ⇒ 拿这个极端值去估计 `H_dist_set`")
    w("  的量级会**过分悲观**；这也是我不拿 `0.325` 给它排序的原因之一。")
    w("- **完全没用**我构造的布局的结论：`§1` 的全部判决、`§2` 的两张表、`§3` 的直方图。")
    w("")
    w("- 另有两处**不依赖布局、但依赖口径**的不确定性，一并点明：")
    w("  1. `E` 只被钉到“160 的整数倍”。`E=160`（`M=80,K=2`）与 `E=320`（`M=80,K=4` / `M=160,K=2`）")
    w("     在本报告所有算术里给出**同一组 `n0`**（T2 已穷举），所以 `(M,K)` 的具体值不影响任何判决，")
    w("     只影响“`n0` 的物理含义”。")
    w("  2. **纳入口径**：本报告用“带内 10 条”做统计，而 lead 的“后缀族 21 条”无法从台账重建")
    w("     （台账 35 条 WA 读数里 ≥0.5125 的只有 10 条）。§1.1/§1.2 已同时给出 21 炮的外推列；")
    w("     若真实族更大，联合概率只会更小，**判决方向不变**（本来就没有一条被否）。")
    w("")
    w("## 5. 下一步唯一判别式（`v198`）——**按新口径重写**")
    w("")
    w("在 `f` 自由的现行口径下，`v198` 的读数只能这样读：")
    w("")
    w("| `v198-localj` 读数 | 在 `p=(f+g·f+2e/E)/2` 下的含义 | 能下的判决 |")
    w("|---|---|---|")
    w("| **`1.00000`** | `f=1` 且 `g=1`：我们与 golden **逐位相同** | **`H_local` 成立、用例 2 解开**。这是唯一干净的定案读数 |")
    w("| `0.5–0.70` | 只说明该炮 `f` 与 `g` 的乘积不足 1 | **不否证任何一条**（可能是该炮 `f0` 小、`f<1`、或其他维度没对齐）。只能说明“还没对”，需要**换假设继续打** |")
    w("| `< 0.50` | 该炮 `f <= 2p < 1`，我们没填满 | 同上，**零语义信息**。若连续两炮都 `<0.5`，先查包（`why325` 那套对拍）再谈语义 |")
    w("")
    w("一句话：**只有 `1.0` 是判决；任何非 `1.0` 都是“无信息”，不许拿来否掉任何一条假设**——")
    w("这正是 AGENTS 01:22 那条更正的方法论后果，也是我上一轮在 §5 写错的地方（我曾写“读别的都是被否”）。")
    w("")
    w("⇒ 战术后果（给 lead 排序用）：既然中间值零信息，选下一炮就只能**按题面先验**挑，")
    w("不能按“哪条假设更能解释读数”挑。`H_local`（`v198`）的先验最便宜（只要求 `f0 >= 0.39`，§1.2），")
    w("`H_local_both`（`v199`）要求 `f0 >= 0.69`，更贵，排末位。")
    w("")
    w("## 附录 A：脚本完整 stdout")
    w("")
    w("```")
    for line in PRINT:
        w(line)
    w("```")
    text = "\n".join(L) + "\n"
    return text


def main():
    rows, band, sfx = t1_readings()
    cand = t2_identify(band)
    stats, n0s = t3_f0(band)
    t4rows, jointf1 = t4_residual(band, sfx, cand, stats)
    t4brows, joint = t4b_freef(band, sfx, cand, stats)
    t5_325()
    t6 = t6_layout()
    t7_decision()

    text = build_report(rows, band, sfx, cand, stats, n0s, t4rows, t6,
                        t4brows, joint, jointf1)
    bad = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
    for line in PRINT:
        print(line)
    with io.open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    n_lf = text.count("\n")
    n_cr = text.count("\r")
    tail = ["", "=" * 78, "REPORT2.md 写出：%s" % OUT_MD,
            "  行数(LF)=%d  CR=%d  控制字符=%d  字符数=%d"
            % (n_lf, n_cr, len(bad), len(text)),
            "=" * 78]
    # sim.log 由脚本自己写（newline='\n'），不依赖控制台重定向的换行转换
    with io.open(OUT_LOG, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(PRINT + tail) + "\n")
    for line in tail:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
