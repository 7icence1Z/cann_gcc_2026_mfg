# -*- coding: utf-8 -*-
"""open-e 诊断的算术底稿（只读输入：用户给的 v870/tbest 表 + 本仓已发读数）。
运行：python -B build\\open-e\\quant.py
不联网、不调用判题平台。
"""
import math

TB = [5.130, 4.527, 32.367, 94.3, 67.7, 38.9, 5.197, 4.660]
OUR = [8.997, 7.430, 75.121, 600.0, 260.2, 382.4, 9.450, 7.683]
L15 = math.log(1.5)
CLK = 1.8e9          # 判断机主频假设（本仓一直用 1.8 GHz 折算 cycle）
BUB = 40             # AIV 块数（c3-c6 走满）


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)


def dscore(t, tb):
    """dS/dt 的绝对值（分/微秒）"""
    L = math.log(t / tb) / L15
    return 100.0 / (L15 * t * (1.0 + L) ** 2)


def table():
    rows = []
    for i in range(8):
        s = score(OUR[i], TB[i])
        d = dscore(OUR[i], TB[i])
        rows.append((i + 1, OUR[i], TB[i], OUR[i] / TB[i], s, d))
    mean = sum(r[4] for r in rows) / 8.0
    print("格  our_us  tbest  ratio   score   分/us")
    for r in rows:
        print("c%d %8.3f %7.3f %6.3f %7.2f %7.3f" % r)
    print("均分 = %.2f" % mean)
    print()


def c3_arith():
    """c3: 每核 pair 数 = m*n/40 = 614400（floorc3 REPORT 已算），一 pair 一 lane。"""
    pairs = 614400
    work_cyc = pairs * 0.156
    work_us = work_cyc / CLK * 1e6
    t = OUR[2]
    print("== c3 == 每核 %d pair, roofline %.0f cyc = %.1f us, 实测 %.1f us"
          % (pairs, work_cyc, work_us, t))
    print("   气泡占比 = %.0f%%  ⇒ c3 确实贴 roofline" % (100 * (1 - work_us / t)))


def c4_arith():
    """c4: m=26000,k=20 (v429 拟合), n 取区间中点 20480, nc=80 (v735 自适配 80)。"""
    m, k, n, nc = 26000, 20, 20480, 80
    per_core = m / BUB
    cand = n / nc
    tot_cyc = OUR[3] * CLK / 1e6
    cyc_q = tot_cyc / per_core
    work_q = cand * 1.09          # D=2 精确复核 6 条向量 op + 1 条 Compare = 7 lane-op * 0.156
    print("\n== c4 == m=%d k=%d n=%d nc=%d" % (m, k, n, nc))
    print("   每核查询 %.0f, 每查询候选 %.0f (n/nc)" % (per_core, cand))
    print("   实测 %.1f us = %.0f cyc/核 ⇒ 每查询 %.0f cyc" % (OUR[3], tot_cyc, cyc_q))
    print("   精确复核 lane 工作 %.0f cyc ⇒ 气泡 %.0f cyc/查询 (%.0f%%)"
          % (work_q, cyc_q - work_q, 100 * (cyc_q - work_q) / cyc_q))
    print("   全格气泡 = %.0f cyc/查询 * %.0f 查询 = %.0f cyc = %.1f us"
          % (cyc_q - work_q, per_core, (cyc_q - work_q) * per_core,
             (cyc_q - work_q) * per_core / CLK * 1e6))
    # v833 独立锚点：删掉精确复核整段 = -303.3 us
    print("   [v833 锚点] 复核整段 303.3 us；其中 lane 工作 %.0f us ⇒ 气泡 %.0f us (%.0f%%)"
          % (work_q * per_core / CLK * 1e6,
             303.3 - work_q * per_core / CLK * 1e6,
             100 * (1 - work_q * per_core / CLK * 1e6 / 303.3)))
    return (cyc_q - work_q) * per_core, per_core


def c5_arith():
    """c5: m=5.1e3 (v438), n 取区间中点 61440, nc=40 (大 n 档)。"""
    m, n, nc = 5100, 61440, 40
    per_core = m / BUB
    cand = n / nc
    tot_cyc = OUR[4] * CLK / 1e6
    cyc_q = tot_cyc / per_core
    work_q = cand * 1.09
    print("\n== c5 == m=%.0f n=%d nc=%d 每核 %.1f 查询, 候选 %.0f" % (m, n, nc, per_core, cand))
    print("   每查询 %.0f cyc, lane 工作 %.0f ⇒ 气泡 %.0f (%.0f%%), 全格 %.1f us"
          % (cyc_q, work_q, cyc_q - work_q, 100 * (cyc_q - work_q) / cyc_q,
             max(0.0, (cyc_q - work_q)) * per_core / CLK * 1e6))


def bubble_value(bub4, bub5, frac=0.5):
    """把 c4/c5 的气泡删掉 frac 后，两格分怎么变。"""
    print("\n== 收益（删掉 c4/c5 气泡的 %.0f%%）==" % (frac * 100))
    tot = 0.0
    for idx, bub in ((3, bub4), (4, bub5)):
        t0 = OUR[idx]
        t1 = t0 - bub / CLK * 1e6 * frac
        d = score(t1, TB[idx]) - score(t0, TB[idx])
        tot += d
        print("   c%d %.0f -> %.0f us, 分 %.2f -> %.2f (%+.2f)"
              % (idx + 1, t0, t1, score(t0, TB[idx]), score(t1, TB[idx]), d))
    print("   均分 %+.2f" % (tot / 8.0))


def blockdim_flat():
    """c2/c8 的 T(B)：用本项目自己的两个读数标定 floor(B=1)=3.547, floor(B=20)=5.090。"""
    w = (5.090 - 3.547) / 19.0      # 过 (B=1, 3.547) 与 (B=20, 5.090) 两点
    a = 3.547 - w                   # floor(B) = a + w*B
    prep = 1.597
    c2 = OUR[1]
    body = c2 - 5.090 - prep        # 1 条查询的体
    print("\n== blockDim 是否值得动（c2）==")
    print("   floor(B) = %.3f + %.4f*B ; prep = %.3f ; 每查询体 = %.3f us" % (a, w, prep, body))
    best = None
    for B in (4, 6, 8, 10, 12, 14, 16, 20, 24, 32, 40):
        t = a + w * B + prep + body * (20.0 / B)
        print("   B=%2d -> %.2f us" % (B, t))
        if best is None or t < best[1]:
            best = (B, t)
    print("   最优 B=%d = %.2f us，相对 B=20 只省 %.2f us ⇒ 这条线是平的"
          % (best[0], best[1], c2 - best[1]))


if __name__ == "__main__":
    table()
    c3_arith()
    b4, n4 = c4_arith()
    c5_arith()
    # c5 气泡（与 c5_arith 同口径）
    m5, n5, nc5 = 5100, 61440, 40
    per5 = m5 / BUB
    cyc5 = OUR[4] * CLK / 1e6 / per5
    b5 = max(0.0, cyc5 - (n5 / nc5) * 1.09) * per5
    bubble_value(b4, b5, 0.5)   # 两个参数都是"整格气泡总 cycle"
    blockdim_flat()
