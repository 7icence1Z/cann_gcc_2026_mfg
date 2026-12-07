# -*- coding: utf-8 -*-
"""c4roof 的账：复算 build/c4roof_REPORT.md 里出现的每一个数（纯算术，不编译、不联网、不发炮）。"""
import math

T0 = 12.357          # [判题机实测] t0(40)，sid 6b08453f85ad43bbe088bde3
TC4 = 425.983        # [判题机实测] v2373 sid 6b11c14f85ad43bbe023f0db
TB4 = 80.106         # [判题机实测] tbest(c4)
TC5 = 198.954
TB5 = 60.555
M4, M5 = 7585.0, 1515.0
BD = 40.0
H = 37.0             # h=37/k=64，AGENTS §4(d-2)
N4 = 24025.0
L1 = math.log(1.5)


def score(t, tb=TB4):
    return 100.0 / (1.0 + math.log(t / tb) / L1)


def main():
    body = TC4 - T0
    cyc = body * 1800.0
    q = M4 / BD
    per_q = cyc / q
    print("== c4 主账")
    print(" 机身 µs            %.3f" % body)
    print(" 机身 cycle/核      %.0f" % cyc)
    print(" 查询/核            %.3f" % q)
    print(" cycle/查询         %.1f   (按 190 取整 = %.1f)" % (per_q, cyc / 190.0))
    print(" cycle/命中         %.1f" % (per_q / H))
    cycb = (TB4 - T0) * 1800.0
    print(" tbest cycle/核     %.0f  ⇒ %.0f cycle/查询, %.1f cycle/命中" % (cycb, cycb / q, cycb / q / H))
    print(" 机身差             %.2f×" % (cyc / cycb))
    print(" 计分比 t/tbest     %.4f×  ⇒ 单格分 %.3f" % (TC4 / TB4, score(TC4)))

    print("== §2 层表（c4）")
    rows = [
        ("1 bbox", 10.8 * 0.156),
        ("2 直方图(÷40)", 66.4 * 0.156),
        ("3 归约+4前缀", 335.1 * 0.156),
        ("4 重排向量", 10.8 * 0.156),
        ("5 点侧 GM 存 8.0×73", 8.0 * 73),
        ("6 查询侧 GM 存 3.0×73", 3.0 * 73),
        ("7 pCN 1.0×73", 1.0 * 73),
        ("8 阶段5 lane 1589.1×0.156", 1589.1 * 0.156),
        ("9 写回 598.3×0.156", 598.3 * 0.156),
        ("10 屏障 13.4×1.04", 13.4 * 1.04),
    ]
    s = 0.0
    for k, v in rows:
        s += v
        print("  %-28s %8.1f" % (k, v))
    print("  可计价小计                 %8.1f  (%.2f%%)" % (s, 100 * s / per_q))
    print("  残差                       %8.1f  (%.2f%%)" % (per_q - s, 100 * (per_q - s) / per_q))
    print("  合计                       %8.1f" % (per_q if abs(s + (per_q - s) - per_q) < 1e-9 else 0))
    print("  残差/1348 次 UB 标量       %.2f cycle/次" % ((per_q - s) / 1348.0))
    print("  1240 后余                  %.0f ⇒ 每次 UB %.2f" % (per_q - s - 1240, (per_q - s - 1240) / 1348.0))

    print("== §3 三个可疑项的兑现")
    for name, c in [("S1 V→S 摊到每格(189→24)", 1240 * (1 - 24 / 189.0)),
                    ("S1' V→S 归零(上界)", 1240.0),
                    ("S2 UB 标量减半", (per_q - s) / 2.0),
                    ("S3 点侧 584 搬 UB", 584.0)]:
        t = T0 + (per_q - c) * q / 1800.0
        print("  %-24s 省 %7.0f ⇒ t=%7.1f µs  单格 %6.2f (+%.2f)  均分 +%.3f"
              % (name, c, t, score(t), score(t) - score(TC4), (score(t) - score(TC4)) / 8))

    print("== §4 roofline（全扫 5 op × n）")
    need = 5 * N4
    for nm, p in [("峰值 0.0156", 0.0156), ("紧凑 0.0355", 0.0355), ("有效 0.156", 0.156)]:
        v = need * p
        print("  %-12s %9.0f cycle/查询  ÷643 = %6.2f×   643 下可摸点数 %7.0f (%.1f%% of n)"
              % (nm, v, v / 643.1, 643.1 / (5 * p), 100 * 643.1 / (5 * p) / N4))

    print("== §5 候选（297 µs 判据）")
    need_q = (297.0 - T0) * 1800.0 / q
    print("  297 µs ⇒ %.0f cycle/查询（现状 %.0f，需 −%.1f%%）" % (need_q, per_q, 100 * (1 - need_q / per_q)))
    print("  1 cycle/查询 = %.5f µs" % (q / 1800.0))
    for name, c in [("#1 V→S 每格", 1240 * (1 - 24 / 189.0)),
                    ("#2 残差机制", 1680.0),
                    ("#3 UB 半减", (per_q - s) / 2.0),
                    ("#4 点侧搬 UB", 584.0),
                    ("#5 写回", 93.3)]:
        t = T0 + (per_q - c) * q / 1800.0
        print("  %-14s 省 %7.0f ⇒ %7.1f µs  单格 %6.2f (+%.2f) 均分 +%.3f  ≤297:%s"
              % (name, c, t, score(t), score(t) - score(TC4), (score(t) - score(TC4)) / 8, t <= 297.0))
    t = T0 + (per_q - 2341) * q / 1800.0
    print("  #1+#3+#4 合计 省 2341 ⇒ %.1f µs 单格 %.2f 均分 +%.3f" % (t, score(t), (score(t) - score(TC4)) / 8))

    print("== armWorth 与路由阈值")
    aw = N4 * (0.156 - 6.0 / 128.0) - 1400.0 - N4 * 128.0 / M4
    print("  armWorth(c4) = %.1f" % aw)
    print("  翻转阈值 m > %.0f" % (128.0 / (0.156 - 6.0 / 128.0 - 1400.0 / N4)))

    print("== c5 同臂并排")
    q5 = M5 / BD
    c5q = (TC5 - T0) * 1800.0 / q5
    c5b = (TB5 - T0) * 1800.0 / q5
    print("  查询/核 %.3f  cycle/查询 %.0f  cycle/命中 %.1f  tbest %.0f / %.1f  机身差 %.2f×  单格分 %.2f"
          % (q5, c5q, c5q / H, c5b, c5b / H, c5q / c5b, score(TC5, TB5)))


if __name__ == "__main__":
    main()
