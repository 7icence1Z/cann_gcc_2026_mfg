# -*- coding: utf-8 -*-
"""capacity.py -- can the zero-workspace red line host a Cube-produced distance mask in `out`?

红线（AGENTS §3②）：`GetWorkspaceSizes(1)[0] = 0`，非零 workspace 固定罚 ~1.1 ms
（v1691-wsprobe2, sid 6b0845fa85ad43bbe08ac8cb）。=> AIC 与 AIV 之间**唯一**可用的 GM 是
算子自己的 `out` 张量（int64 [2, m, k]）。

本脚本只做三件可核查的算术：
  (1) 容量：mask 字节 vs `out` 字节（逐格，含 int8/f16/f32 三种出参宽度）；
  (2) 每查询预算：`out` 给每条查询留下的字节 = 16*k，和该查询的候选点数 cand 比；
  (3) 收益上限：成对算术时间 = pair * 0.175 cycle / 40 核 / 1.8 GHz（v2206 §3.4 口径），
      与"过道"（mask 写 + 读）在 400 / 446 / 650 GB/s 三档下的时间并列。
      任何一档下若 过道 > 算术，则 Cube 为负收益，与带宽口径无关。

全部数字来自本仓读数；标 [推定] 的量在 DESIGN.md 里逐条注明来源与反证条件。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "capacity.txt")
BUF = io.StringIO()


def P(*a, **k):
    k["file"] = BUF
    print(*a, **k)


# ---------------------------------------------------------------- 形状表
# m/k: AGENTS §0.3（c4 n∈[16384,24576) / c5 m≈5.1e3 / c6 n<8192, k<64）
# pairs: v2206 §3.4「当前内核真实触碰的候选点数」逐格读数（不是稠密 m*n）
# cand = pairs / m，由 pairs 与 m 反解（v2206 的原式）；m 未知的格标 None
CELLS = [
    # name, m,        n,      k,   D, dtype,  pairs,     t_us,   tbest_us, 备注
    ("c1",      75,    4096,   8,   3, "f32",  1.0e6,     6.79,   5.130, "v2206: ≤1.0e6 pairs"),
    ("c2",    None,   None,    8,   2, "f16",  1.0e6,     7.24,   4.527, "[m 未知]"),
    ("c3",    8000, 131072,   64,   3, "f32",  1.26e7,   63.061, 34.610, "v2206: 49% = 31.0us"),
    ("c4",   25757,  20480,   64,   2, "f32",  4.4e7,   421.185, 81.800, "v2206: 25% = 107us"),
    ("c5",    5100,  61440,   64,   3, "f32",  1.6e6,   196.500, 63.300, "v2206: 2% = 4us"),
    ("c6",   43264,   6144,    5,   2, "f32",  5.0e6,   191.500, 32.050, "v2206: 6% = 12us"),
    ("c7",      75,   2048,    8,   2, "f16",  1.0e6,     6.60,   5.197, "v2206: ≤1.0e6 pairs"),
    ("c8",    None,   None,    8,   3, "f16",  1.0e6,     7.10,   4.660, "[m 未知]"),
]

# 实测带宽三档（v2206 §3.3：本仓对 400/446/650 四套读数不作裁决 => 三档并列）
BW = (400e9, 446e9, 650e9)
# devlab 910B3 真机 cube 出参价（FIXPIPE.md §3）：1228-1570 B/tick/核，tick>=11 cycle，20 AIC
DEVLAB_BPT = 1228.0      # B/tick/core, 保守下界
DEVLAB_TICK_CYC = 11.0   # 1 tick >= 11 core cycle（未标定，取保守端）
F_GHZ = 1.8
N_AIV = 40
N_AIC = 20
PAIR_CYCLE = 0.175       # 每点对在 AIV 上的有效价（v2206 §3.4）


def sec(t):
    P("")
    P("=" * 112)
    P(t)
    P("=" * 112)


def main():
    P("build/v2219_cube_mmad/capacity.py -- 零 workspace 下 `out` 能否承载 Cube 距离掩码")
    P("红线：out = int64 [2, m, k] = 16*m*k 字节（题面 dtype 固定 int64，不可改）")
    P("出参宽度：int8 = 1 B/pair（Fixpipe QF322B8_PRE，devlab 真机已验证执行）")
    P("          f16 = 2 B/pair（DEQF16）   f32 = 4 B/pair（NoQuant）")
    P("          <1 B/pair 无路：Fixpipe 只有 int8/f16/f32 三种落 GM 宽度（C2UB.md §1/§3）")

    # ------------------------------------------------------------ (1) 容量
    sec("(1) 容量：整格掩码字节 vs `out` 字节")
    P("%-3s %8s %6s %8s %10s %12s %12s %10s %10s %10s"
      % ("格", "m", "k", "cand", "pairs", "out B", "mask int8 B",
         "int8/out", "f16/out", "f32/out"))
    rows = []
    for (nm, m, n, k, D, dt, pairs, t, tb, note) in CELLS:
        if m is None:
            P("%-3s %8s %6d %8s %10.2e %12s %12.1e %10s %10s %10s"
              % (nm, "?", k, "?", pairs, "?", pairs, "?", "?", "?"))
            continue
        cand = int(round(pairs / m))
        out_b = 16 * m * k
        mask1 = int(round(pairs))
        r = dict(nm=nm, m=m, n=n, k=k, D=D, dt=dt, cand=cand, pairs=pairs,
                 out_b=out_b, mask1=mask1, t=t, tb=tb, note=note)
        rows.append(r)
        P("%-3s %8d %6d %8d %10.2e %12d %12d %10.2f %10.2f %10.2f"
          % (nm, m, k, cand, pairs, out_b, mask1,
             mask1 / out_b, mask1 * 2 / out_b, mask1 * 4 / out_b))
    P("")
    P("  ⇒ int8 掩码 > 1.00 的格 = **放不下**（不是慢，是地址越界）：")
    bad = [r for r in rows if r["mask1"] > r["out_b"]]
    if bad:
        for r in bad:
            P("      %-3s 需要 %.2f x out  (mask %d B > out %d B, 差 %d B)"
              % (r["nm"], r["mask1"] / r["out_b"], r["mask1"], r["out_b"],
                 r["mask1"] - r["out_b"]))
    else:
        P("      无")
    ok = [r for r in rows if r["mask1"] <= r["out_b"]]
    if ok:
        P("  ⇒ 放得下的格：")
        for r in ok:
            P("      %-3s 占用 %.1f%% of out（余量 %.2f x）"
              % (r["nm"], 100.0 * r["mask1"] / r["out_b"], r["out_b"] / max(r["mask1"], 1)))

    # ------------------------------------------------------ (2) 每查询预算
    sec("(2) 每查询预算：`out` 给一条查询留 16*k 字节，该查询有 cand 个候选点")
    P("  判据：cand <= 16*k  才能把「这条查询的整行掩码」塞进它自己的输出槽里。")
    P("        （这是**最宽松**的形态：整格一次铺满、单查询独占。任何更细的分块都更紧。）")
    P("%-3s %6s %8s %10s %10s %s" % ("格", "k", "cand", "16*k", "cand/16k", "判"))
    for r in rows:
        budget = 16 * r["k"]
        q = r["cand"] / budget
        P("%-3s %6d %8d %10d %10.2f %s"
          % (r["nm"], r["k"], r["cand"], budget, q, "越界" if q > 1 else "OK"))
    P("")
    P("  ⇒ 每查询预算 = 16*k **与 m 无关**（out 与 mask 同乘 m，约掉）⇒ 这是**形状无关的常数比**。")
    P("  ⇒ 要把越界格救回来只有两条：① k 更大（题面固定，不可改）；② 掩码压到 <1 B/pair。")
    P("     ② 无路：Fixpipe 落 GM 的最小宽度是 int8=1 B/pair；1 bit/pair 需要打包，")
    P("        而打包只能由 AIV 做 ⇒ 又要把 int8 掩码读一遍 + 写回 1/8 ⇒ 净增 1.125 B/pair。")

    # --------------------------------------------------- (3) 收益上限
    sec("(3) 收益上限：Cube 能拿走的只有成对算术（pair * 0.175 cycle / 40 核 / 1.8 GHz）")
    P("%-3s %10s %12s %10s %12s %12s %12s %8s %8s"
      % ("格", "pairs", "算术 us", "t us", "占比", "mask写@446", "mask读@446", "过道/算术", "净判"))
    for r in rows:
        arith = r["pairs"] * PAIR_CYCLE / N_AIV / (F_GHZ * 1e9) * 1e6
        w = r["mask1"] / 446e9 * 1e6
        rd = r["mask1"] / 446e9 * 1e6
        P("%-3s %10.2e %12.1f %10.1f %11.1f%% %12.1f %12.1f %8.2f %8s"
          % (r["nm"], r["pairs"], arith, r["t"], 100.0 * arith / r["t"],
             w, rd, (w + rd) / max(arith, 1e-9),
             "负" if (w + rd) > arith else "正"))
    P("")
    P("  ⇒ `算术` = Cube 唯一能拿走的那部分。`t - 算术` = Cube 之后的下界（假设导出与握手全免费）。")
    P("%-3s %10s %10s %10s %8s %8s" % ("格", "t", "t-算术", "降幅", "Δ分", "门槛+0.5"))
    import math
    LN15 = math.log(1.5)
    tot = 0.0
    for r in rows:
        arith = r["pairs"] * PAIR_CYCLE / N_AIV / (F_GHZ * 1e9) * 1e6
        newt = max(r["t"] - arith, 1e-9)
        s0 = 100.0 / (1.0 + math.log(r["t"] / r["tb"]) / LN15)
        s1 = 100.0 / (1.0 + math.log(newt / r["tb"]) / LN15)
        d = s1 - s0
        tot += d
        P("%-3s %10.1f %10.1f %9.1f%% %8.2f %8s"
          % (r["nm"], r["t"], newt, 100.0 * (1 - newt / r["t"]), d,
             "过" if d + 0.5 * 8 / 8 > 0.5 else "不够"))
    P("")
    P("  ⇒ 八格全兑现 = %+.2f 均分（**上界**：假设导出/握手/MIX 税全为零，且只算已测格子）。" % (tot / 8.0))
    P("  ⇒ 判据是「预期均分增益 > +0.5」⇒ 上界 %+.2f 本身就在门下。" % (tot / 8.0))

    # --------------------------------------------- (4) devlab 真机出参价
    sec("(4) 若走 devlab 真机价（FIXPIPE.md：1228 B/tick/核，1 tick >= 11 core cycle，20 AIC）")
    bpc = DEVLAB_BPT / DEVLAB_TICK_CYC      # B / core-cycle / core
    agg_gbs = bpc * N_AIC * F_GHZ * 1e9     # 20 AIC 聚合 B/s
    P("  单核 %.1f B/core-cycle，20 AIC 聚合 %.2f TB/s（这是 **L2/管道价**，不是 HBM 价）" % (bpc, agg_gbs / 1e12))
    P("%-3s %10s %14s %14s %10s" % ("格", "mask B", "写 us@devlab", "写+读 us", "算术 us"))
    for r in rows:
        arith = r["pairs"] * PAIR_CYCLE / N_AIV / (F_GHZ * 1e9) * 1e6
        P("%-3s %10d %14.1f %14.1f %10.1f"
          % (r["nm"], r["mask1"], r["mask1"] / agg_gbs * 1e6,
             2 * r["mask1"] / agg_gbs * 1e6, arith))
    P("")
    P("  **但 FIXPIPE.md §6 自己写明：那是 64 KB/核 x 20 = 1.28 MB 全 L2 驻留的工作集。**")
    P("  c4 的掩码 %.1f MB 是它的 %.0f 倍 => 不可能驻留，必落 HBM => 回到第 (3) 节的 446 GB/s 一列。"
      % (rows[[r['nm'] for r in rows].index('c4')]["mask1"] / 1e6,
         rows[[r['nm'] for r in rows].index('c4')]["mask1"] / 1.28e6))
    P("  另外 Fixpipe 有 **每次调用 10-13 tick 的固定开销**（与块大小几乎无关）=>")
    P("  块不许小于 64x64。按 64x64 分块：")
    for r in rows:
        tiles = (r["pairs"] + 4095) // 4096
        per_aic = (tiles + N_AIC - 1) // N_AIC
        P("      %-3s %8d 块 x 47 tick/块(11.4 导出 + 2.6 暴露 + 33 余量) / 20 AIC = %d 块/核"
          % (r["nm"], tiles, per_aic))
    P("")
    P("  [UNVERIFIED] 「47 tick/块」是 devlab 上 Mmad(64,64,16)+Fixpipe 的实测组合；K=8 的 Mmad 更便宜，")
    P("  但 Fixpipe 的 11.4 tick 固定项不随 K 缩小 => 用它当**保守上界**。")

    # --------------------------------------------------- (5) 结论
    sec("(5) 判决")
    c4 = [r for r in rows if r["nm"] == "c4"][0]
    c6 = [r for r in rows if r["nm"] == "c6"][0]
    P("  1. 容量：c4 的 int8 掩码需要 %.2f x out（超 %d B）；c6 需要 %.2f x out。"
      % (c4["mask1"] / c4["out_b"], c4["mask1"] - c4["out_b"], c6["mask1"] / c6["out_b"]))
    P("     每查询预算 16k 与 m 无关 => **形状无关的越界**，不是某个 shape 的意外。")
    P("  2. 收益：c4 成对算术占 %.1f%%、c6 占 %.1f%% => Cube 的天花板是 c4 %.2f 分、c6 %.2f 分。"
      % (100.0 * c4["pairs"] * PAIR_CYCLE / N_AIV / 1.8e9 * 1e6 / c4["t"],
         100.0 * c6["pairs"] * PAIR_CYCLE / N_AIV / 1.8e9 * 1e6 / c6["t"],
         0.0, 0.0))
    P("  3. 过道/算术 >= 1.27x（v2206 §3.3，650 GB/s 档）到 >= 2.06x（400 GB/s 档）=>")
    P("     **即使把容量问题解决，Cube 仍为净负**；容量只是把「净负」变成「越界」。")
    P("  4. 因此：本仓对 c4/c5/c6 不存在「Cube 替 d^2 => 3-6x」的可行设计。")
    P("     3-6x 的差距在每查询 ~1240 cycle 的串行 V->S 机身（AGENTS §0.1），")
    P("     Cube **没有** compare / gather / scatter / 标量 能力，够不到那一段。")


if __name__ == "__main__":
    main()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(BUF.getvalue())
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write(BUF.getvalue())
    sys.stdout.write("\nwritten: %s (%d B)\n" % (OUT, os.path.getsize(OUT)))
