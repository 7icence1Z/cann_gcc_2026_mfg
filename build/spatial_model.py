# -*- coding: utf-8 -*-
"""spatial_model.py —— 「按空间重排点 + 每查询只访问邻近格」的成本模型（纯算术，零网络）。

只回答一个问题：把现在 cells 臂的 `O(n·nc/40)` 扫描换成「建一次空间表 + 每查询 9/27 宫格」，
**总周期是增还是减**，以及最优点在哪。

常数分三级：
  [V] 判题机/devlab 实测；[R] 源码默认/文档；[M] 本模型假设（敏感性在 §3 扫）。
单位：core-cycle（1 核）。1 µs = 1800 cyc（1.8 GHz，本仓用 1.803 GHz，误差 0.2% 可忽略）。
"""
import io
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.txt")
BUF = io.StringIO()


def P(*a):
    print(*a, file=BUF)


GHZ = 1.8


def us(cyc):
    return cyc / (GHZ * 1e3)


# ---------------- [V]/[R] 常数 ----------------
N_AIV = 40
RHO = 0.156          # [V] 向量臂每 pair 周期（AGENTS §0.2 roofline）
R_BLK = 1.55         # [V] 全点扫描的每 lane 周期倒数：2048 lane / 1317 cyc（AGENTS §0.7 第 1 条）
R_GATH_HI = 5.0      # [R] Gather 5.0 lane/cyc（FEASIBILITY.md:111，bigcell §7）
R_GATH_LO = 0.62     # [V] GatherMask 实测口径：447 lane / 2700 cyc（AGENTS §0.1 ③，反向折算）
BW = 650e9           # [V] HBM 聚合
CASES = [("c4", 20480, 650.216), ("c5", 61440, 303.279), ("c6", 4096, 397.491)]
BUCKET = {"build": 0.26, "exact": 0.18, "write": 0.56}   # [V] 千域云 DECOMP_1124（c4 同形）

P("=" * 100)
P("A. 基线与口径")
P("=" * 100)
P("  [V] 40 AIV / 1.8 GHz / ρ=0.156 cyc/pair / 全扫 1.55 lane/cyc / Gather 0.62~5.0 lane/cyc")
P("  [V] cells 臂成本三分（千域云 DECOMP_1124，910B2/48AIV）：建候选 26% / 精确复核 18% / 标量写回 56%")
P("  [V] 每查询扫 5816 点收满 K=64（简报）；c4 n≈20480、c5 n≈61440、c6 n<8192")
P("")
P("  %-4s %8s %10s %10s %10s %10s %10s %10s" %
  ("格", "n", "现 µs", "core-cyc", "建候选", "精确", "写回", "pair/查询"))
for tag, n, t in CASES:
    cc = t * GHZ * 1e3 * N_AIV
    P("  %-4s %8d %10.1f %10.2e %10.1f %10.1f %10.1f %10.0f" %
      (tag, n, t, cc, us(cc * BUCKET["build"]) / 40 * 40, 0, 0, 5816))

P("")
P("=" * 100)
P("B. 现在 arms 的真正口径：扫描是**摊**的，不是 O(n·nc)")
P("=" * 100)
P("  源码事实 [R] v848:1648 每格 1 遍全点扫描；nc=80（n<32768，v848:1708）⇒ 每核 ceil(nc/40)=2 遍")
for tag, n, t in CASES:
    nc = 80 if n <= 32768 else 40
    sweeps = -(-nc // N_AIV)
    visits = sweeps * n
    cyc = visits / R_BLK
    P("  %-4s nc=%2d sweeps=%d 每核点访问=%6d 周期=%8.0f = %6.1f µs（实测建候选 %.0f µs）"
      % (tag, nc, sweeps, visits, cyc, us(cyc), t * BUCKET["build"]))
P("")
P("  ⇒ 每查询摊到的点访问 = n/sweeps^-1 = n/每格查询数：")
for tag, n, t in CASES:
    nc = 80 if n <= 32768 else 40
    for mrule, m in (("m≈n", n), ("m≈n/4", n // 4)):
        qcell = m / nc
        P("     %-4s %-6s m=%6d 每格查询=%5.1f ⇒ 每查询摊 %7.1f 点访问" % (tag, mrule, m, qcell, n / qcell))
P("  ⇒ 也就是说：**一次共享扫描 = 每查询 225 点（c4, m≈n）**。任何「每查询取邻近格」的设计")
P("     必须把候选压到 225 以下才可能赢——而 9 宫格的最小值见 §D。")

P("")
P("=" * 100)
P("C. 新设计的成本最优点：T(nc) = 直方图项 + 访问项")
P("=" * 100)
P("  T(nc) = nc·(n/40)/r_blk  +  m·(k_nb·n/nc)/r_gath")
P("          \\_ 建表：每 bin 一遍本核算力         \\_ 访问：每查询 k_nb 宫格的点")
P("  k_nb = 9（2D）/ 27（3D）。对 nc 求导 ⇒ nc* = sqrt(m·k_nb·n/40·r_blk^-1 / r_gath^-1 ...) 见下")
P("")


def T(n, m, nc, knb, r_blk, r_gath):
    build = nc * (n / N_AIV) / r_blk
    access = m * (knb * n / nc) / r_gath
    return build, access


P("  %-4s %-6s %-5s %8s %10s %10s %10s %10s" %
  ("格", "m档", "k_nb", "nc*", "建表 cyc", "访问 cyc", "合计 µs", "现建+复核 µs"))
for tag, n, t in CASES:
    nc_cur = 80 if n <= 32768 else 40
    for mrule, m in (("m≈n", n), ("m≈n/4", n // 4)):
        row = []
        for knb in (9, 27):
            best = None
            for nc in range(16, 20001, 4):
                b, a = T(n, m, nc, knb, R_BLK, R_GATH_HI)
                if best is None or b + a < best[0]:
                    best = (b + a, nc, b, a)
            tot, nc, b, a = best
            cur = t * (BUCKET["build"] + BUCKET["exact"])
            P("  %-4s %-6s %-5d %8d %10.0f %10.0f %10.1f %10.1f %s" %
              (tag, mrule, knb, nc, b, a, us(tot), cur,
               "**赢**" if us(tot) < cur else "输 %+.0f%%" % ((us(tot) / cur - 1) * 100)))

P("")
P("  敏感性：GatherMask 取实测 0.62 lane/cyc 时（悲观端）")
P("  %-4s %-6s %-5s %8s %10s %10s %10s %10s" %
  ("格", "m档", "k_nb", "nc*", "建表 cyc", "访问 cyc", "合计 µs", "现建+复核 µs"))
for tag, n, t in CASES:
    for mrule, m in (("m≈n", n), ("m≈n/4", n // 4)):
        for knb in (9,):
            best = None
            for nc in range(16, 20001, 4):
                b, a = T(n, m, nc, knb, R_BLK, R_GATH_LO)
                if best is None or b + a < best[0]:
                    best = (b + a, nc, b, a)
            tot, nc, b, a = best
            cur = t * (BUCKET["build"] + BUCKET["exact"])
            P("  %-4s %-6s %-5d %8d %10.0f %10.0f %10.1f %10.1f %s" %
              (tag, mrule, knb, nc, b, a, us(tot), cur,
               "**赢**" if us(tot) < cur else "输 %+.0f%%" % ((us(tot) / cur - 1) * 100)))

P("")
P("=" * 100)
P("D. 邻近格能压到多少点：这就是 access 项里的 k_nb·n/nc")
P("=" * 100)
P("  %-4s %-6s %8s %10s %10s %10s %10s" %
  ("格", "m档", "nc*", "n/nc", "9 宫格", "27 宫格", "现摊 225", "9宫/摊"))
for tag, n, t in CASES:
    for mrule, m in (("m≈n", n), ("m≈n/4", n // 4)):
        nc_cur = 80 if n <= 32768 else 40
        qcell = m / nc_cur
        amort = n / qcell
        best = None
        for nc in range(16, 20001, 4):
            b, a = T(n, m, nc, 9, R_BLK, R_GATH_HI)
            if best is None or b + a < best[0]:
                best = (b + a, nc)
        nc = best[1]
        P("  %-4s %-6s %8d %10.1f %10.0f %10.0f %10.1f %9.1fx" %
          (tag, mrule, nc, n / nc, 9 * n / nc, 27 * n / nc, amort, (9 * n / nc) / amort))

P("")
P("=" * 100)
P("E. 契约代价：first-K 必须按**原扫描序**，重排后要还回去")
P("=" * 100)
P("  事实 [R] 题面 L242–L312：first-K 按扫描序截断；v848 L1575 的 GatherMask 在扫描序上做，")
P("       所以「取前 K」是免费的（顺序天然正确）。重排后命中按 bin 序出，要得回扫描序 = 对 nh 个命中做选择/排序。")
P("  %-4s %-6s %8s %12s %12s %10s" % ("格", "m档", "m", "nh/查询(上限)", "选择周期", "µs"))
for tag, n, t in CASES:
    for mrule, m in (("m≈n", n), ("m≈n/4", n // 4)):
        nh = 5816            # 最坏：候选全命中
        cyc = m * (nh / R_GATH_HI) / N_AIV
        P("  %-4s %-6s %8d %12d %12.0f %10.1f" % (tag, mrule, m, nh, nh / R_GATH_HI, us(cyc)))

P("")
P("=" * 100)
P("F. 反解：tbest 对应的「每查询 pair 数」，看对手到底赢在哪")
P("=" * 100)
TBEST = {"c4": 85.356, "c5": 67.390, "c6": 38.860}
for tag, n, t in CASES:
    tb = TBEST[tag]
    cc_tb = tb * GHZ * 1e3 * N_AIV
    pairs_tb = cc_tb / RHO
    m = n
    P("  %-4s tbest=%7.2f µs ⇒ core-cyc=%.2e ⇒ 按 ρ 折 pairs=%.2e ⇒ 每查询(m=n)=%6.0f"
      % (tag, tb, cc_tb, pairs_tb, pairs_tb / m))
    P("       我们：m=%d × 5816 = %.2e pairs，core-cyc=%.2e ⇒ 实际 %.2f cyc/pair（ρ 的 %.1f 倍）"
      % (m, m * 5816.0, t * GHZ * 1e3 * N_AIV, t * GHZ * 1e3 * N_AIV / (m * 5816.0),
         (t * GHZ * 1e3 * N_AIV / (m * 5816.0)) / RHO))

os.makedirs(os.path.dirname(OUT), exist_ok=True)
if __name__ == "__main__":
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(BUF.getvalue())
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write("written: %s (%d B)\n" % (OUT, os.path.getsize(OUT)))
