# -*- coding: utf-8 -*-
"""c6 的 n 到底是多少 —— 两条独立读数对 n 的判别力（只读，不改任何既有文件）。

背景：lead 提出「c6 的 n 也许只有 ~512」（因为 c6planw 的自建 fixture 数出
1.00 次块访问）。本脚本把三条候选证据逐条算成「在 n=512 与 n=8192 下各应读出什么」，
看它们能不能分开两个模型。

证据 A：n 尺子（v786-nruler4k / v643-nruler3，双发复现）
    烧法（宿主）：tiling->spin = (n-1)>>12
    内核（radius.cpp L2053-2061）：if (spin) 烧 spin*30000 次串行 64 位乘加
    1 档 = 72.9 µs（budget §56 记 v619 的口径，同一台仪器）
    ⇒ 这个 Δ 是 n 的确定性函数，与内核读了多少点无关。

证据 B：v381-nb512（NB 一刀切 2048->512），c6 592.768 -> 469.0 µs（-20.9%）
    内核 L949-950 决定 NB；L1140+ 区域 al = ((valid+63)/64)*64，valid = min(n-nbase, NB)
    ⇒ 若 n <= 512，两种 NB 给出同一个 valid 与同一个 al ⇒ 增益必须为 0。

证据 C：v659/v663（NB 2048->4096 门）c6 不动
    v663 源码注释 L996 逐字：「c6 的 k<64 ∧ D=2 ∧ !fp16 → 512 分支在前、逐字不动」
    ⇒ 那两发里 c6 的 NB 根本没变 ⇒ 对 n 零信息。
"""
import math

L15 = math.log(1.5)
F = 1.803e9 / 1e6          # GHz -> cycle/µs
M = 52028
CORES = 40
QPER = M / CORES           # 每核查询数
USB = 0.7215               # µs per (cycle/query)，见 NOTES §6 换算常数
T_MEAS = 385.774
TB = 38.860


def sc(t):
    return 100.0 / (1.0 + math.log(t / TB) / L15)


def spin_ticks(n):
    return (n - 1) >> 12


def al_of(n, nb):
    return ((min(n, nb) + 63) // 64) * 64


print("c6: m=%d, 每核 %.1f 查询, 40 核" % (M, QPER))
print("换算常数 %.4f us per (cycle/query)（由 385.774/534.8 反解）" % USB)
print()
print("== 证据 A：n 尺子（spin=(n-1)>>12，1 档 = 72.9 µs）==")
print("  n      spin档    预期 Δµs    c6 实测 Δµs=72.1 => 匹配?")
for n in (512, 1024, 2048, 4096, 4097, 8192):
    tk = spin_ticks(n)
    pred = tk * 72.9
    ok = "YES" if abs(pred - 72.1) < 1.0 else "NO"
    print("  %-6d %-9d %-10.1f %s" % (n, tk, pred, ok))
print("  ⇒ n=512 预测 Δ=0.0 µs，与实测 72.1 不符；n in [4097,8192] 才给 72.9。")
print()
print("== 证据 B：v381（NB 2048->512）的 Δ 大小 ==")
print("  n       al(2048)  al(512)  Δlane    Δmask(48字,1c)  预期 Δcycle/查询")
for n in (512, 1024, 2048, 4096, 8192):
    a1, a2 = al_of(n, 2048), al_of(n, 512)
    dl = 6 * (a1 - a2)            # 6 条向量 op
    dm = 48 * (1 if a1 > a2 else 0)
    tot = 0.0134 * dl + dm
    tag = ""
    if dl == 0:
        tag = "  <== 增益必须为 0"
    elif abs(tot - 171.6) <= 10:
        tag = "  <== 与实测 171.6 吻合"
    print("  %-6d %-9d %-9d %-8d %-15d %8.1f%s" % (n, a1, a2, dl, dm, tot, tag))
print("  实测 Δ = (592.768-469.0)us * %.4f cycle/us / %.1f 查询 = %.1f cycle/查询"
      % (F, QPER, 123.768 * F / QPER))
print()
print("== 证据 C：v659/v663 对 n 的信息量 ==")
print("  v663 注释 L996：c6 的 `k<64 ∧ D=2 ∧ !fp16 -> 512` 分支在前、逐字不动")
print("  ⇒ c6 的 NB 全程 512 ⇒ 「c6 不动」= 预期，对 n 零信息。")
print()
print("== 若按 lead 的假设 n≈512，qvs 的 16 块/查询缺口会有多大 ==")
print("  c6planw 计数：7.15 向量 op / 块，1 块 = 7.15 条；73 cycle/op（律2′ 串行价）")
for nblk in (1, 2, 8, 16):
    print("   %2d 块/查询 => %6.1f op => %7.1f cycle/查询（实测机身 534.8）"
          % (nblk, 7.15 * nblk, 7.15 * nblk * 73.0))
print("  ⇒ 16 块给 8350 cycle，是实测 534.8 的 15.6 倍 ⇒ 全扫模型不成立（与 n 无关）。")
print()
print("== 结论 ==   A 与 B 都要求 n >= 2048 且 A 直接读 1 档 ⇒ n in [4097,8192]。")
print("   c6planw 的「1.00 块访问」在 n=512 与 n=8192 下都成立 ⇒ 判别力为零。")
print("   判别实验 = 同一支计数插到 n=8192 的 fixture：早退预测 ~1 块，全扫预测 16 块。")
print()
print("== 判分对照（两端各算一遍）==")
for cyc in (534.8, 195, 100, 86, 53.9):
    t = cyc * USB
    print("   %6.1f cycle/查询 => %7.2f µs => 分 %6.2f => 均分 +%.2f"
          % (cyc, t, sc(t), (sc(t) - sc(T_MEAS)) / 8))
print("   实测 %.3f µs => 分 %.2f" % (T_MEAS, sc(T_MEAS)))
