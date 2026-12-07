# -*- coding: utf-8 -*-
"""open-e2 小格 1.5× 判定的算术底稿。只读，不联网、不发平台。
运行：python -B build\\open-e2\\quant.py
"""
import math

TB = [5.130, 4.527, 32.367, 94.3, 67.7, 38.9, 5.197, 4.660]
OUR = [8.997, 7.430, 75.121, 600.0, 260.2, 382.4, 9.450, 7.683]
SMALL = [0, 1, 6, 7]           # c1 c2 c7 c8
L15 = math.log(1.5)
CLK = 1.8e9
N = 447                        # 由 ntab/2 = 224 反解 + fixture 名双重印证 [UNVERIFIED]
M = {0: 75, 1: 20, 6: 75, 7: 20}
DEG = {0: 3, 1: 2, 6: 3, 7: 2}
OPS = {2: 6, 3: 9}             # D=2: 2sub+2mul+1add+cmp ; D=3: 3sub+3mul+2add+cmp
TGT = {i: OUR[i] / 1.5 for i in SMALL}


def S(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)


def floorfit():
    a20, a48, a1 = 5.090, 9.250, 3.547
    w1 = (a20 - a1) / 19.0
    print("== 地板三点 ==")
    print("  (B=1,%.3f) (B=20,%.3f) (B=48,%.3f)  [v579 / v623 / v578 判题读数]" % (a1, a20, a48))
    print("  过 (1,20) 的线 : %.3f + %.5f*B   ⇒ B=20 处块相关项 %.3f" % (a1 - w1, w1, w1 * 19))
    print("  过 (1,48) 的线 : %.3f + %.5f*B   ⇒ 对 B=20 高估 %.3f"
          % (a1 - (a48 - a1) / 47.0, (a48 - a1) / 47.0, a1 + (a48 - a1) / 47.0 * 19 - a20))
    # lead 的两点线
    wl = (a20 - 4.92) / (20 - 14)
    print("  铅的两点线 ((14,4.92),(20,5.090)): %.3f + %.5f*B  ⇒ 块相关项 %.3f"
          % (5.090 - wl * 20, wl, wl * 20))
    # 4.92 怎么来的：T(14) 是整格时间，减 prep 与 body 时漏了 20/14
    body = OUR[1] - 5.090 - 1.597
    t14 = (3.547 - w1) + w1 * 14 + 1.597 + body * (20.0 / 14.0)
    print("  (14,4.92) 的来源还原：T(14)=%.3f(=floor+prep+body*20/14)" % t14)
    print("    %0.3f - 1.597 - 0.743 = %.3f  ← 漏乘 20/14 ⇒ 真实反解 %.3f"
          % (t14, t14 - 1.597 - 0.743, t14 - 1.597 - body * (20.0 / 14.0)))
    return a1 - w1, w1


def lane(P=20):
    """P = 实际在跑的 AIV 块数（20 或 40，判题机口径未定 ⇒ 给带）"""
    print("\n== 纯 lane 工作（roofline 0.156 cycle/lane）与 B 无关 ==")
    for i in SMALL:
        tot = M[i] * N * OPS[DEG[i]] * 0.156
        print("  c%d: %d q x %d pt x %d op = %d lane-op = %.0f cycle = %.2f us @P=%d"
              % (i + 1, M[i], N, OPS[DEG[i]], M[i] * N * OPS[DEG[i]], tot, tot / CLK * 1e6, P))
    return {i: M[i] * N * OPS[DEG[i]] * 0.156 / CLK * 1e6 for i in SMALL}


def bounds(a, w, noexcept=0.49):
    """T(B) 下界 = floor(B) + lane/P + 一次 GM 往返。
    LUD 口径未定：MIX 下 blockDim 计 AIC ⇒ 20 个 blockDim 可能 = 20 或 40 个 AIV 块
    ⇒ lane 项相差 2x ⇒ 两条带都算，判定只要有一条带跨过 1.5x 就写"边界内"。"""
    print("\n== 每格绝对下界 min_B T(B)（prep 只剩一次点 DMA %.2f，尾=0，任何格子都逃不掉）==" % noexcept)
    best = {}
    for mult, tag in ((1.0, "P=B (20 AIV)"), (2.0, "P=2B (40 AIV)")):
        print("\n  -- %s --" % tag)
        bb = {i: (1e9, 0) for i in SMALL}
        print("  B   floor   c1      c2      c7      c8")
        for B in range(2, 25, 2):
            f = a + w * B
            row = "  %2d  %5.2f " % (B, f)
            for i in SMALL:
                tot = M[i] * N * OPS[DEG[i]] * 0.156
                t = f + tot / (mult * B) / CLK * 1e6 + noexcept
                row += " %6.2f" % t
                if t < bb[i][0]:
                    bb[i] = (t, B)
            print(row)
        best[tag] = bb
    print("\n  格  现读数  1.5x目标  下界带(P=B .. P=2B)      上界倍数带   判定")
    for i in SMALL:
        lo = best["P=2B (40 AIV)"][i]
        hi = best["P=B (20 AIV)"][i]
        verdict = ("否（差 %.2f us）" % (hi[0] - TGT[i])) if hi[0] > TGT[i] else \
                  ("物理边界内（差 %.2f~%.2f）" % (lo[0] - TGT[i], TGT[i] - lo[0]))
        print("  c%d %8.3f %8.3f   %6.2f@B%-2d .. %6.2f@B%-2d  %5.2f-%.2fx   %s"
              % (i + 1, OUR[i], TGT[i], lo[0], lo[1], hi[0], hi[1], OUR[i] / hi[0], OUR[i] / lo[0], verdict))
    return best


def table_gain(cells=(0, 6, 7), us=0.80):
    print("\n== 删表（-%.2f us，只对走 grid 臂的格子）==" % us)
    tot = 0.0
    for i in cells:
        t1 = OUR[i] - us
        d = S(t1, TB[i]) - S(OUR[i], TB[i])
        tot += d
        print("  c%d %.3f -> %.3f : 分 %.2f -> %.2f (%+.2f)" % (i + 1, OUR[i], t1, S(OUR[i], TB[i]), S(t1, TB[i]), d))
    print("  四格全付(1.11us)版本 = +%.2f 均分 ; 实际(c2 不付) = +%.2f 均分" % (0.0, tot / 8.0))
    # 若 c2 也付（铅的口径）
    t2 = OUR[1] - us
    print("  若 c2 也付：c2 %+.2f ⇒ 均分 %+.2f"
          % (S(t2, TB[1]) - S(OUR[1], TB[1]), (tot + S(t2, TB[1]) - S(OUR[1], TB[1])) / 8.0))


def lead_check():
    print("\n== 铅的 '+0.65 均分' 复算（按 1.11 us 四格同减）==")
    tot = 0.0
    for i in SMALL:
        t1 = OUR[i] - 1.107
        d = S(t1, TB[i]) - S(OUR[i], TB[i])
        tot += d
        print("  c%d %.3f -> %.3f : %+.2f" % (i + 1, OUR[i], t1, d))
    print("  ⇒ 均分 +%.2f（铅写 +0.65 ⇒ 低报 %.1fx）" % (tot / 8.0, (tot / 8.0) / 0.65))


if __name__ == "__main__":
    a, w = floorfit()
    lane()
    bounds(a, w)
    table_gain()
    lead_check()
