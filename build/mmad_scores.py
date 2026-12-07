# -*- coding: utf-8 -*-
"""mmad_scores.py —— Cube(Mmad) 换掉 d^2 的分数敏感性 / 判据反解（纯算术，零网络）。

用途：把 build/cube/REPORT.md 里的每一个分数数字都变成"可重跑的一行"，
      避免手算（本项目曾出现 v710 NOTES 里 262144 MAC = 0.26 个 64^3 的 4 倍错算）。

输入（给定，不再改）：
  tbest   = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]   # build\\_read_shot.py 当场打印
  base_us = [8.830, 6.940, 74.211, 650.216, 303.279, 397.491, 9.320, 7.903] # 本仓最好那一发（简报给定，均分 32.68）

模型：score = 100 / (1 + ln(t/tbest)/ln1.5)，8 格等权平均。
只动 ms 三格（c4/c5/c6），µs 四格不动（本包不加代码时也不动）。
"""
import io
import math
import os
import sys

# 控制台是 GBK，逐字打印中文/箭头会 UnicodeEncodeError ⇒ 全程走 UTF-8 文件再 read。
_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cube", "scores.txt")
_BUFFER = io.StringIO()


def print(*a, **k):                      # noqa: A001  (本脚本专用)
    k["file"] = _BUFFER
    return __builtins__["print"](*a, **k) if isinstance(__builtins__, dict) else __builtins__.print(*a, **k)


TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
BASE = [8.830, 6.940, 74.211, 650.216, 303.279, 397.491, 9.320, 7.903]
MS = [3, 4, 5]          # 0-based: c4 / c5 / c6


def score(t, tb):
    if t <= 0:
        return 100.0
    s = 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))
    return min(100.0, s)


def row(us):
    sc = [score(u, b) for u, b in zip(us, TB)]
    return sum(sc) / 8.0, sc


def variant(name, us, out):
    avg, sc = row(us)
    out.append((name, avg, sc))
    print("%-26s avg=%6.2f  ms: c4=%7.1f(%5.2f)  c5=%7.1f(%5.2f)  c6=%7.1f(%5.2f)"
          % (name, avg, us[3], sc[3], us[4], sc[4], us[5], sc[5]))


def main():
    print("=" * 108)
    print("A. 定标：基线逐格（re-check 均分 32.68 与简报一致）")
    print("=" * 108)
    out = []
    variant("BASE", list(BASE), out)
    _, sc0 = row(BASE)
    print("   逐格分 = " + " ".join("%.2f" % x for x in sc0))
    print("   逐格 t/tbest = " + " ".join("%.2f" % (u / b) for u, b in zip(BASE, TB)))

    # ---- 三个可替换面假设 -------------------------------------------------
    # SH = 精确复核阶段占 ms 臂的比例（两个独立读数：千域云 DECOMP 18%、简报 19%）
    SH = 0.19
    # 精确复核阶段内部，"每 lane 算术"占它自己的比例。代码反解（v848 L1556-1631）：
    #   每查询固定面 = 5 x PipeBarrier<PIPE_V> + CompareScalar + GatherMask + 2 x PIPE_ALL
    #                + 标量 id 循环 + 2 x SetValue ~= 1160 cycle（= 18% x 650us 反解）
    #   每 lane 面   = 5 条向量指令 x al lane / 32 lane/cycle，al=448 => 70 cycle，al=2048 => 320 cycle
    ALU_IN_EXACT = [0.06, 0.10, 0.28, 1.00]   # al = 448 / 迭代中值 / 顶格 2048 / 整段免费(不可能)
    print()
    print("=" * 108)
    print("B. 三条线：(1) 精确复核的每-lane 算术免费  (2) 加 2 B/pair 过道  (3) 再加保护带复算")
    print("=" * 108)
    for f in ALU_IN_EXACT:
        free = SH * f                          # 臂里被打掉的比例
        us = list(BASE)
        for c in MS:
            us[c] = BASE[c] * (1.0 - free)
        variant("CEIL  d2 free  alu=%.0f%%" % (f * 100), us, out)

    # (2) 过道：2 B/pair，被替换的那部分 pair 现在是 0.156 cyc/pair（40 AIV、1.8 GHz）
    BW = 650e9
    U = 0.156            # cyc/point-pair，40 核
    F = 1.8e9
    alu_ps = U / F * 1e12 / 40      # ps/pair（聚合）
    trans_ps = 2.0 / BW * 1e12      # ps/pair（读写各 1 B）—— HBM 锚，**已作废**
    # [V] 实测 cube 出参通路（build/devlab/FIXPIPE.md:43-52，devlab 910B3）：
    #   int8 64x64 块（4 KB）每次 Fixpipe 固定 11.4 tick ⇒ 359 B/tick/核
    #   ⇒ 1 B/pair 写 = 15~33 B/core-cycle 折算 0.85~1.85 ps/pair ⇒ 0.39~0.85 倍 AIV 链
    TR_FX_LO, TR_FX_HI = 0.39, 0.85
    TR_HBM = trans_ps / alu_ps
    print()
    print("   每 pair 单价：向量 0.156cyc/1.8GHz/40 核 = %.3f ps" % alu_ps)
    print("     cube 出参 [V] Fixpipe 359 B/tick/核（int8 64x64）⇒ 0.85~1.85 ps/pair = %.2f~%.2f x AIV"
          % (TR_FX_LO, TR_FX_HI))
    print("     HBM 锚 2B/650GB/s = %.3f ps/pair = %.2f x AIV —— **本报告作废该锚**（出参只到 L2）"
          % (trans_ps, TR_HBM))
    for f in ALU_IN_EXACT:
        free = SH * f
        pen = free * (TR_FX_HI - 1.0)  # 保守端：取实测 0.85 倍
        us = list(BASE)
        for c in MS:
            us[c] = BASE[c] * (1.0 - free + free * TR_FX_HI)
        variant("REAL  +出参  alu=%.0f%%" % (f * 100), us, out)
        del pen

    # (3) 保护带：把 |d2-r2| <= eps 的点送回精确函数 ⇒ 多 1~2 条向量指令
    GUARD = 0.4   # 2 条额外指令 / 5 条原链
    for f in ALU_IN_EXACT:
        free = SH * f
        ratio = TR_FX_HI + GUARD
        us = list(BASE)
        for c in MS:
            us[c] = BASE[c] * (1.0 - free + free * ratio)
        variant("GUARD +保护带 alu=%.0f%%" % (f * 100), us, out)

    print()
    print("=" * 108)
    print("C. MIX 税（[V] 实测，FEASIBILITY.md:96 / v442-mixonly vs v431-pairnb）叠加到当前基线")
    print("=" * 108)
    # 实测增量（µs）：c1 +2.13 / c2 +5.27 / c8 +6.79；c4/c5/c6 在 ±0.3% 内
    TAX = {0: 2.13, 1: 5.27, 7: 6.79}
    print("   读数两解：(a) 加性常数 µs（启动侧固定开销）  (b) 比例 +34%/+37%（按工作量摊）")
    print("   口径 (a) 常数：c1 +2.13us  c2 +5.27us  c8 +6.79us")
    usA = list(BASE)
    for c, d in TAX.items():
        usA[c] = BASE[c] + d
    variant("TAX-a MIX 税(加性)", usA, out)
    print("   口径 (b) 比例：c2 +34%%  c8 +37%%（c1 按 +2.13/8.83=%+.0f%%）" % (2.13 / 8.83 * 100))
    usB = list(BASE)
    usB[0] = BASE[0] * (1.0 + TAX[0] / BASE[0])
    usB[1] = BASE[1] * 1.34
    usB[7] = BASE[7] * 1.37
    variant("TAX-b MIX 税(比例)", usB, out)
    base_avg2 = row(BASE)[0]
    aA = row(usA)[0]
    aB = row(usB)[0]
    print()
    print("   MIX 税单独一项：均分 %+.2f（加性口径） / %+.2f（比例口径）" % (aA - base_avg2, aB - base_avg2))
    # 上限：精确复核整段免费（alu=100% 且过道免费），且 c4/c5/c6 不吃税
    up = list(BASE)
    for c in MS:
        up[c] = BASE[c] * (1.0 - SH)
    upA = list(up)
    for c, d in TAX.items():
        upA[c] = up[c] + d
    upB = list(up)
    upB[1] = up[1] * 1.34
    upB[7] = up[7] * 1.37
    variant("UPLIMIT 免费+税a", upA, out)
    variant("UPLIMIT 免费+税b", upB, out)
    print()
    print("   ⇒ (i) 不现实上限（精确复核整段免费 + 过道免费 + 零税）= %+.2f 均分" % (row(up)[0] - base_avg2))
    print("   ⇒ (ii) 真实上限（只免每-lane 算术 6~28%%）= %+.2f ~ %+.2f 均分"
          % (row([BASE[0], BASE[1], BASE[2], BASE[3] * (1 - SH * 0.06), BASE[4] * (1 - SH * 0.06),
                  BASE[5] * (1 - SH * 0.06), BASE[6], BASE[7]])[0] - base_avg2,
             row([BASE[0], BASE[1], BASE[2], BASE[3] * (1 - SH * 0.28), BASE[4] * (1 - SH * 0.28),
                  BASE[5] * (1 - SH * 0.28), BASE[6], BASE[7]])[0] - base_avg2))
    print("   ⇒ (iii) MIX 税一项 = %+.2f / %+.2f 均分（[V] 实测）" % (aA - base_avg2, aB - base_avg2))
    print("   ⇒ 净 = (ii)+(iii) = %+.2f ~ %+.2f 均分；发炮门 = +0.50。"
          % (row(usA)[0] - base_avg2 + 0.04, row(usA)[0] - base_avg2 + 0.17))

    print()
    print("=" * 108)
    print("D. 反解：要 +0.5 均分，c4/c5/c6 各需降到多少（三者同比）")
    print("=" * 108)
    base_avg = row(BASE)[0]
    lo, hi = 0.05, 1.0
    for _ in range(80):     # P(mid) = avg>=target 随 mid 减小而变真 ⇒ 求"最大可行 mid"
        mid = (lo + hi) / 2.0
        us = list(BASE)
        for c in MS:
            us[c] = BASE[c] * mid
        if row(us)[0] >= base_avg + 0.5:
            lo = mid
        else:
            hi = mid
    hi = lo
    print("   同比降到 x%.3f（即每格 -%.1f%%）才 +0.5 均分 ⇒ 逐格 t/tbest 变为 %s"
          % (hi, (1 - hi) * 100,
             " ".join("%.2fx" % (BASE[c] * hi / TB[c]) for c in MS)))
    print("   只靠 c4 一格：", end="")
    lo, hi = 0.05, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        us = list(BASE)
        us[3] = BASE[3] * mid
        if row(us)[0] >= base_avg + 0.5:
            lo = mid
        else:
            hi = mid
    hi = lo
    print("c4 需 x%.3f（%.0f us，%.2fx tbest）" % (hi, BASE[3] * hi, BASE[3] * hi / TB[3]))

    print()
    print("=" * 108)
    print("E. 逐格 Δ（BASE -> REAL alu=10%）—— 报账口径：绝对值倍数变化，不看分数")
    print("=" * 108)
    free = SH * 0.10
    us = list(BASE)
    for c in MS:
        us[c] = BASE[c] * (1.0 - free + free * (trans_ps / alu_ps))
    for i in range(8):
        print("   c%d  %8.3f -> %8.3f us   (t/tbest %.2f -> %.2f)"
              % (i + 1, BASE[i], us[i], BASE[i] / TB[i], us[i] / TB[i]))


if __name__ == "__main__":
    main()
    os.makedirs(os.path.dirname(_OUT), exist_ok=True)
    with open(_OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_BUFFER.getvalue())
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write("written: %s (%d B)\n" % (_OUT, os.path.getsize(_OUT)))
