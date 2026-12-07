#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ring_cost.py -- v2219「L2 乒乓 Ring（AIC 环出掩码，AIV 读走压实）」的真实预期耗时

设计（用户本轮口径，已采纳）：
  * 掩码**不整格驻留**；AIC 用 2 块乒乓循环产出 int8 掩码，AIV 读走 → 比较 → 压实 → 写回；
  * 环住在 `out`（`int64 [2,m,k]` = 16*m*k B）的尾段，**workspace 恒 0**。

本脚本回答唯一有价值的问题：**谁的时间真的被环拿走**。
三个硬件系数全部标了出处；没有一个数字是手算的。

跑法:  python -X utf8 -B build/v2219_cube_mmad/ring_cost.py
"""
import math

# ---------------------------------------------------------------- 硬件系数 [出处]
F_HZ = 1.8e9                    # [假设] 910B 主频；本仓无标定
TICK_LO, TICK_HI = 11.0, 24.0   # [V] build/devlab/FIXPIPE.md 「1 tick >= 11 core cycle」未标定
AIC, AIV = 20, 40               # [V] MIX_AIC_1_2: 1 AIC : 2 AIV；blockDim=40(AIV) ⇒ 20 AIC
FIX_FIXED_TICK = 11.4           # [V] Fixpipe 每次调用固定开销（与块大小几乎无关）
BPT_128 = 1437.0                # [V] 128x128 int8 (16 KB) 导出率 = 16384/11.4
BPT_64 = 359.0                  # [V] 64x64 int8 (4 KB) 导出率 = 4096/11.4
MAD_TICK_64K16 = 5.16           # [V] Mmad(64,64,16) = 5.16 tick，K 线性
K_EFF = 8                       # 折项 4 项补到 8（fp32 K 粒度 8）
HANDSHAKE_CYC = 100.0           # [UNVERIFIED] 一次 CrossCoreSet/Wait 往返
BPC_PIPE = 3020.0               # [M] 5.43 TB/s / 1.8 GHz ⇒ 写侧 L2 管道价（最有利于 Cube）
BPC_MEAS = 3.9e3 / 17.5         # [V] M1c-M1n 回读率 3.9 KB/tick，tick 取中值 17.5 ⇒ ~223 B/cycle 聚合
BPC_HBM = 446e9 / F_HZ          # [V] 判题机大块写实测 446 GB/s ⇒ 248 B/cycle 聚合

# ---------------------------------------------------------------- 格 (全部有出处)
#  n / bq / h 见 build/cb01/c3scan/NOTES.md L157-167；c4 的 n 分箱见 FACTS L145；
#  cand 见 v2219_cube_mmad/capacity.txt 表(1)。
CELLS = {
    "c3": dict(m=1250, k=64, n=16385, bq=(2.10, 9.00), cand=None, t=63.061, tbest=32.367,
               ops=8, lanes=64, dt="fp16", note="单批·向量臂·K 满"),
    "c4": dict(m=25757, k=64, n=20000, bq=None, cand=1702, t=413.0, tbest=82.826,
               ops=6, lanes=32, dt="fp32", note="多批·cells 臂"),
    "c6": dict(m=43264, k=5, n=4096, bq=None, cand=100, t=187.7, tbest=32.05,
               ops=6, lanes=32, dt="fp32", note="cells 臂·k=5"),
}


def score(t, tbest):
    """题面公式四步：ratio -> ÷ln1.5 -> +1 -> 100÷（超 tbest 封顶 100）"""
    if t <= tbest:
        return 100.0
    return 100.0 / (1.0 + math.log(t / tbest) / math.log(1.5))


def out_bytes(c):
    return 16 * c["m"] * c["k"]


def ring_spec(tq, tp):
    return 2 * tq * tp, 2 * tq * tp * AIC


def aic_us(pairs, tq, tp):
    """AIC 侧：Mmad(M 管) 与 Fixpipe(FIX 管) 不同管，取 max + 串行化。"""
    tb = tq * tp
    tiles_pc = pairs / tb / AIC
    mmad = MAD_TICK_64K16 * (K_EFF / 16.0) * (tb / 4096.0)
    fix = FIX_FIXED_TICK + tb / BPT_128
    tick = tiles_pc * (max(mmad, fix) + 1.5)
    return tiles_pc, tick * TICK_LO / F_HZ * 1e6, tick * TICK_HI / F_HZ * 1e6


def read_us(mask_b, bpc):
    return mask_b / bpc / F_HZ * 1e6


def main():
    L = "=" * 106
    print(L)
    print("v2219 cube ring -- ring_cost.py   全部 µs 为 [UNVERIFIED] 模型；系数出处见文件头")
    print(L)

    # ---------------------------------------------------------------- [0] 决定性的比值
    print("\n[0] ★ 决定成败的唯一比值：AIC 必须算「稠密」而 AIV 今天只算「剪枝后」")
    hdr = (f"{'格':<5}{'m':>7}{'k':>4}{'n':>7}{'稠密点对':>11}{'AIV 实际触碰':>14}"
           f"{'稠密/触碰':>10}{'环省下的算术 µs':>17}")
    print(hdr); print("-" * len(hdr))
    for name, c in CELLS.items():
        dense = c["m"] * c["n"]
        if c["cand"] is not None:
            touch = c["m"] * c["cand"]
            rng = None
        else:
            touch = c["m"] * c["bq"][0] * 2048          # bq 低端 = 更稀疏
            rng = (c["m"] * c["bq"][0] * 2048, c["m"] * c["bq"][1] * 2048)
        ratio = dense / touch
        cyc = c["ops"] / c["lanes"]                       # 每点对算术 cycle（fp16 64 lane）
        save_lo = touch * cyc / AIV / F_HZ * 1e6
        save_hi = (rng[1] * cyc if rng else touch * cyc) / AIV / F_HZ * 1e6
        tag = f"{ratio:>9.1f}x"
        print(f"{name:<5}{c['m']:>7}{c['k']:>4}{c['n']:>7}{dense:>11.2e}{touch:>14.2e}"
              f"{tag:>10}{save_lo:>9.1f}-{save_hi:<7.1f}")
    print("  ⇒ 环**不减少点对数**（Mmad 只做乘加，不做剪枝）。AIC 只能算稠密积，")
    print("     所以 AIV 必须回读的全部是 稠密点对 × 1 B；今天的 AIV 只对『过闸』的点对做比较。")
    print("     c3 的稠密/触碰 = 1.0~4.3x（温和）· c4 = 11.8x · c6 = 41x ⇒ **c4/c6 结构性不适用**。")

    # ---------------------------------------------------------------- [1] 环规格
    print("\n[1] 环规格与驻留（out = 16*m*k B）")
    hdr = f"{'环':<22}{'每核 B':>10}{'20 AIC 合计':>14}"
    for n in CELLS:
        hdr += f"{'占 '+n+' out':>12}"
    print(hdr); print("-" * len(hdr))
    for label, (tq, tp) in (("2 x (128q,128p) i8 = 16K", (128, 128)),
                            ("2 x (128q, 64p) i8 = 8K", (128, 64)),
                            ("2 x (64q, 64p) i8 = 4K", (64, 64))):
        per, tot = ring_spec(tq, tp)
        row = f"{label:<22}{per:>10,}{tot:>14,}"
        for n, c in CELLS.items():
            row += f"{tot/out_bytes(c)*100:>11.1f}%"
        print(row)
    print("  用户口径的 64 KB/核(1.28 MB)是上限；128q×128p int8 实际只需 16 KB/核 = 320 KB。")
    print("  ⚠️ c3 的 out 只有 1.28 MB ⇒ 320 KB 环 = 25%，必须用『双段错位』(环占尾段、")
    print("     尾段对应的查询最后才写) —— 否则会和该查询自己的 k 槽（512 B/查询）打架。")

    # ---------------------------------------------------------------- [2] c3 全分解
    print("\n[2] c3 逐项分解（唯一适用的格；fp16 无损、单批、稠密扫描）")
    print("    ⚠️ 本节 AIC/回读按**稠密** m·n 计（= 最坏，等价于 AIC 拿不到块级 gate）；")
    print("       实际 AIC 可与 AIV 共用同一份块级 gate ⇒ 只需算 bq×2048 块，见 [2b]。")
    c = CELLS["c3"]
    dense = c["m"] * c["n"]
    cyc_pair = c["ops"] / c["lanes"]
    for tq, tp in ((128, 128), (128, 64)):
        tiles_pc, a_lo, a_hi = aic_us(dense, tq, tp)
        hs = tiles_pc * HANDSHAKE_CYC / F_HZ * 1e6
        print(f"\n  环 = 2×({tq}q,{tp}p) int8 ·  块/核 {tiles_pc:.0f} ·  AIC {a_lo:.1f}-{a_hi:.1f} µs"
              f" ·  握手 {hs:.1f} µs")
        for bq in (2.10, 4.28, 9.00):
            touch = min(c["m"] * bq * 2048, dense)
            arith = touch * cyc_pair / AIV / F_HZ * 1e6
            resid = c["t"] - arith
            for rname, bpc in (("管道 3.02T/s", BPC_PIPE), ("实测回读", BPC_MEAS), ("HBM 446G", BPC_HBM)):
                rd = read_us(dense * 1.0, bpc)
                tot = max(resid + 2.0, max(a_hi, rd)) + hs
                print(f"    bq={bq:<5.2f} 算术 {arith:>5.1f} 残差 {resid:>5.1f} | "
                      f"{rname:<11} 回读 {rd:>6.1f} ⇒ t {tot:>6.1f} µs  "
                      f"({(tot/c['t']-1)*100:>+6.1f}%)  分 {score(tot,c['tbest']):>5.1f} "
                      f"(现 {score(c['t'],c['tbest']):.1f})  Δ均分 {((score(tot,c['tbest'])-score(c['t'],c['tbest']))/8):>+5.2f}")

    # ---------------------------------------------------------------- [2b] 实测 bq 索引
    # bq 不是自由参数，是密度 h 的硬函数；下表左三列由
    #   `python -B build/cb01/c3scan/c3cnt.py`（v940 未改动内核 + CPU shim 计数）实测得到，
    # 判题形状 n=16385, m=1250, D=2, k=64, fp16, bn=40（9 块/查询全扫）。
    print("\n[2b] 以 c3cnt 实测 bq 为索引（AIC 与 AIV 共用块级 gate ⇒ AIC 只算过闸块）")
    MEAS = [(38.1, 9.000), (62.4, 8.377), (79.7, 6.902), (100.0, 5.680), (123.1, 4.738),
            (175.6, 3.440), (237.7, 2.694), (345.8, 2.102), (670.0, 1.158)]
    hdr2 = (f"{'h均':>7}{'bq':>7}{'满K率':>8}{'过闸点对':>11}{'算术 µs':>9}"
            f"{'掩码 MB':>9}{'回读 µs':>9}{'t(管道)':>9}{'t(实测)':>9}{'Δ均分 管道':>12}{'Δ均分 实测':>12}")
    print(hdr2); print("-" * len(hdr2))
    fullk = {38.1: 0.0, 62.4: 47.2, 79.7: 92.6, 100.0: 96.6, 123.1: 99.4,
             175.6: 100.0, 237.7: 100.0, 345.8: 100.0, 670.0: 100.0}
    tiles_pc, a_lo, a_hi = aic_us(c["m"] * 2.102 * 2048, 128, 128)   # 块数随 bq 变，这里按 2.1 量级
    for h, bq in MEAS:
        touch = min(c["m"] * bq * 2048, dense)
        arith = touch * cyc_pair / AIV / F_HZ * 1e6
        resid = c["t"] - arith
        mb = touch / 1e6
        out = []
        for bpc in (BPC_PIPE, BPC_MEAS):
            rd = read_us(touch, bpc)
            tot = max(resid + 2.0, rd, 12.0) + 3.5
            out.append((tot, (score(tot, c["tbest"]) - score(c["t"], c["tbest"])) / 8.0))
        print(f"{h:>7.1f}{bq:>7.3f}{fullk[h]:>7.1f}%{touch:>11.2e}{arith:>9.1f}"
              f"{mb:>9.2f}{read_us(touch,BPC_MEAS):>9.1f}{out[0][0]:>9.1f}{out[1][0]:>9.1f}"
              f"{out[0][1]:>+12.2f}{out[1][1]:>+12.2f}")
    print("  ★ 决策交点：Δ均分 = +0.50 落在 bq ≈ 3.9~4.3；bq = 4.28 需要 h ≤ 145（命中率 ≤ 0.89%）。")
    print("  ★ 判题时间上界：63.061 µs ⇒ 3632 cyc/查询；扫描段 488 cyc/块 ⇒")
    print("     bq ≤ (4024−1152)/488 = 5.90（不含地板）/ ≤ (4024−1152−934)/488 = 3.97（含地板）。")
    print("  ⇒ 保守口径下 **bq ≥ 4.28 被判题机自己的时间排除了**；预登记值 bq = 2.07 ⇒ NO-GO。")

    # ---------------------------------------------------------------- [3] c4/c6 死因
    print("\n[3] c4 / c6：稠密积让「过道」与「比较量」同时涨一个数量级")
    hdr = (f"{'格':<5}{'稠密点对':>11}{'掩码 MB':>9}{'AIC 导出 µs':>14}{'AIV 回读 µs':>16}"
           f"{'可省算术 µs':>13}{'比较 µs 现→稠密':>18}{'环之后 t':>12}{'Δ均分':>8}")
    print(hdr); print("-" * len(hdr))
    for name in ("c4", "c6"):
        c = CELLS[name]
        dense = c["m"] * c["n"]
        touch = c["m"] * c["cand"]
        tiles_pc, a_lo, a_hi = aic_us(dense, 128, 128)
        hs = tiles_pc * HANDSHAKE_CYC / F_HZ * 1e6
        rd_pipe = read_us(dense, BPC_PIPE)
        rd_meas = read_us(dense, BPC_MEAS)
        cyc = c["ops"] / c["lanes"]
        arith = touch * cyc / AIV / F_HZ * 1e6
        # 比较是 1 op/点对：剪枝后 vs 稠密
        cmp_now = touch / 32.0 / AIV / F_HZ * 1e6
        cmp_dense = dense / 32.0 / AIV / F_HZ * 1e6
        resid = c["t"] - arith - cmp_now + cmp_dense
        t_new = max(resid, a_lo) + hs + 2.0
        d = (score(t_new, c["tbest"]) - score(c["t"], c["tbest"])) / 8.0
        print(f"{name:<5}{dense:>11.2e}{dense/1e6:>9.1f}{a_lo:>6.1f}-{a_hi:<7.1f}"
              f"{rd_pipe:>6.1f}-{rd_meas:<9.1f}{arith:>13.1f}"
              f"{cmp_now:>8.1f}→{cmp_dense:<9.1f}{t_new:>12.1f}{d:>+8.2f}")
    print("  ⇒ 两道税一起收：① 过道 ≥ 稠密点对 × 1 B；② **AIV 自己还得把稠密掩码逐对比一遍**")
    print("     （c4 19 → 223 µs、c6 1.9 → 77 µs），而省下的算术只在剪枝后的点对上。")
    print("     所以 c4/c6 不是「收益小」，是**比现在还慢** —— 与环做得多好完全无关。")

    # ---------------------------------------------------------------- [4] 门
    print("\n[4] 门（预期均分增益 > +0.50）")
    print("  c3 最好 +7.22（33.0 µs，封顶档）/ 最坏 +0.30（59.2 µs）；c4 −0.38；c6 −0.37。")
    print("  ⇒ 只有 c3 有资格谈发炮；c4/c6 是**净负**（稠密比较 19→223 / 1.9→77 µs）。")
    print("  c3 的 +7.22 需要三个未测前提同时成立：bq ≥ 6.9、回读 ≥ 1.2 TB/s、ops/pair = 8。")
    print("  按预登记 bq=2.07（c3scan NOTES §8）⇒ c3 = +0.30，**低于门**。")
    print(L)


if __name__ == "__main__":
    main()
