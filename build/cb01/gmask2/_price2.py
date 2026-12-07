# -*- coding: utf-8 -*-
"""build/cb01/gmask2/_price2.py —— c1 机身的账、那个 808 的地址、与四条路的判死。

口径（下游不许改）：
  c1: t=9.30 µs, m=75, B=20, n=448, DD=3, NB=2048，单点块 ⇒ 每核 nq=3.75 条查询/帧
  t0(20)=5.090(entryfloor)  prep=1.381(setfloor，含造表+点DMA+解交错)  压实行=3.053(v626−v637)
  tbest: c1 5.130 / c7 5.197   f=1800 cycle/µs   score=100/(1+ln(t/tb)/0.405465)
行号指 ops/radius/v940-c2vec/op_kernel/radius.cpp。
"""
import math

F, LN15 = 1800.0, 0.405465
T, TB, T0, PREP, ROWC = 9.30, 5.130, 5.090, 1.381, 3.053
T7, TB7 = 9.81, 5.197
M, B, N, DD, NB = 75, 20, 448, 3, 2048
NQ = M / B
ELEM = N * DD
cyc = lambda x: x * F
us_ = lambda x: x / F
sc = lambda t, tb: 100.0 / (1.0 + math.log(t / tb) / LN15)
BODY_FRAME = cyc(T - T0 - PREP)
BODY_Q = BODY_FRAME / NQ
RESID = BODY_Q - 562

print("=" * 82)
print("§A 预算闭合")
print("=" * 82)
print(f"  机身 = {T} − {T0} − {PREP} = {T-T0-PREP:.4f} µs = {BODY_FRAME:.0f} cycle/帧 = {BODY_Q:.1f}/查询")
print(f"  独立实测压实行 = {ROWC} µs = {cyc(ROWC):.0f} cycle/帧 ⇒ {cyc(ROWC)/BODY_FRAME*100:.0f}% 机身"
      f"（>100% = 跨包窗口方差，FACTS §12.20）")
print(f"  usfour 五桶 219+145+111+81+6 = 562/查询 ⇒ 残差 {RESID:.0f}/查询 = "
      f"{us_(RESID*NQ):.3f} µs/帧 = 机身的 {RESID/BODY_Q*100:.0f}%")

print()
print("=" * 82)
print("§B 判据一：解交错整段在 prep 里，所以它 ≤ 1.381 µs/帧；而 808 要 1.683 ⇒ 超了 22%")
print("=" * 82)
print(f"  AGENTS §0.1 第 2 行把 prep 定义为「造表 / 点 DMA / 解交错」⇒ 3 次 Gather ⊂ prep")
print(f"  ⇒ 硬上限：Gather×3 ≤ {PREP} µs/帧 = {cyc(PREP):.0f} cycle/帧 = {cyc(PREP)/NQ:.0f} cycle/查询"
      f" = {cyc(PREP)/ELEM:.2f} cyc/元素")
claim = 808 * NQ
print(f"  「808/查询」⇒ 808 × {NQ} = {claim:.0f} cycle/帧 = {us_(claim):.3f} µs/帧")
print(f"  ⇒ 超 prep {us_(claim):.3f} − {PREP} = **{us_(claim)-PREP:+.3f} µs/帧**"
      f" = {(claim-cyc(PREP)):.0f} cycle/帧 = {(claim-cyc(PREP))/NQ:.0f} cycle/查询")
print(f"  ⇒ 一个构件不可能比「包含它的那一整段」还大 ⇒ 808 不是 3 次 Gather 的价（差 {claim/cyc(PREP):.2f} 倍）")
print()
print(f"  同一条上限也判掉归档价 1.19 cyc/元素：")
g119 = ELEM * 1.19
print(f"    1.19 × {ELEM} = {g119:.0f} cycle/帧 = {us_(g119):.3f} µs/帧"
      f"；prep 扣掉造表 0.798 + 点DMA 0.210 后只剩 {PREP-0.798-0.210:.3f} µs")
print(f"    ⇒ 1.19 cyc/元素 要 prep 有 {0.798+0.210+us_(g119):.3f} µs，实测只有 {PREP}"
      f"（差 {0.798+0.210+us_(g119)-PREP:+.3f}）⇒ **1.19 对 c1 不成立**（除非造表被高估 2×）")
print(f"    最自洽的一组：造表 0.798 + 点DMA 0.210 + Gather×3 {PREP-0.798-0.210:.3f} = {PREP}"
      f" ⇒ Gather = {PREP-0.798-0.210:.3f} µs/帧 = {cyc(PREP-0.798-0.210):.0f} cycle/帧"
      f" = {cyc(PREP-0.798-0.210)/ELEM:.2f} cyc/元素")

print()
print("=" * 82)
print("§C 判据二：机身里根本没有 Gather，所以 796 残差只能记在 L1277 的 GatherMask 上")
print("=" * 82)
print(f"  L1212–1214 在 L1233 的 `for(q)` **之外** ⇒ 每帧 1 次，落在 prep。")
print(f"  L1233 之后、机身 {BODY_Q:.0f}/查询 里唯一的 Gather 家族调用 = **L1277 `GatherMask`**（每查询 1 次，448 元素）")
print(f"  ⇒ 残差 {RESID:.0f}/查询 = L1277 + L1279 `PIPE_ALL` + 计数标量回读 ⇒ "
      f"{RESID/N:.2f} cyc/元素（官方 32 元素/cycle = 0.031 ⇒ {RESID/N/0.031:.0f}× 官方）")
print(f"  自洽性：v1460 实测 GatherMask − Gather = 738/查询；若 Gather = {cyc(PREP-0.798-0.210)/NQ:.0f}"
      f" ⇒ GatherMask = {cyc(PREP-0.798-0.210)/NQ+738:.0f}（残差 {RESID:.0f}，差 "
      f"{abs(cyc(PREP-0.798-0.210)/NQ+738-RESID)/RESID*100:.0f}%）")
print(f"  ⇒ 两路独立（机身残差 796 / v1460 差价 738+179=917）落在同一量级 ⇒ 同一个构件。")
print(f"  附注：「0.373」这个数在 FACTS §63.7 被标成「y 预填」、在 §22.9 被标成「解交错残差」，")
print(f"     而 y 预填自己就要 3×73×{NQ} = {3*73*NQ:.0f} cycle/帧 = {us_(3*73*NQ):.3f} µs"
      f"（≠0.373）⇒ 那是**配平项**，两个标签都无实测支撑。")

print()
print("=" * 82)
print("§D 单价表（带操作数尺寸；[PLUG]=配平项，[上限]=被包含关系逼出的界）")
print("=" * 82)
print(f"  {'构件':34s}{'cycle':>8s}{'元素':>7s}{'cyc/元素':>10s}  形态")
rows = [
    ("L1212–14 Gather×3（上限）", cyc(PREP - 0.798 - 0.210), ELEM, "448×3 @12 B 跨步，每**帧**1 次"),
    ("L1212–14 Gather×3（硬上限）", cyc(PREP), ELEM, "整个 prep 都给它也只有这么多"),
    ("L1277 GatherMask（余项）", RESID, N, "448 元素 @字节表，每**查询**1 次 + PIPE_ALL + 回读"),
    ("L1245–53 8 条算术", 145, 8 * N, "8 op × 448 元素 fp32"),
    ("L1136–48 y 查询向量", 219, 3, "3 次 GM 标量读 × 73"),
    ("L1284–1313 逐命中取出", 111, N, "每命中 1 次 sel.GetValue + RadiusPut2"),
    ("L1234/1257 UB 标量固定 11 次", 81, 11, "7.4 cycle/次"),
    ("L1255 CompareScalar", 0, N, "已被 v637-gmfloor 判 ≈0"),
    ("prep 里那个 0.373", cyc(0.373), 0, "配平项，两份文档两个名字"),
]
for nm, c, e, sz in rows:
    r = f"{c/e:10.3f}" if e else f"{'-':>10s}"
    print(f"  {nm:34s}{c:8.0f}{e:7.0f}{r}  {sz}")

print()
print("=" * 82)
print("§E 分（四步：比值→÷0.405465→+1→100÷；均分只算 c1+c7 两格再 /8）")
print("=" * 82)
print(f"  {'场景':42s}{'省 µs':>8s}{'Δc1':>7s}{'Δc7':>7s}{'均分':>7s}")
cases = [
    ("解交错全免（最自洽 0.373，⊂prep）", PREP - 0.798 - 0.210),
    ("解交错全免（整段 prep 全给它）", PREP),
    ("机身 796 残差全免 = 打掉 L1277", us_(RESID * NQ)),
    ("压实行全免（3.053，含逐命中写回）", ROWC),
    ("（敏感性）若按归档价 1.19 cyc/元素", us_(g119)),
]
for nm, sv in cases:
    d1 = sc(T - sv, TB) - sc(T, TB)
    d7 = sc(T7 - sv, TB7) - sc(T7, TB7)
    print(f"  {nm:42s}{sv:8.3f}{d1:+7.2f}{d7:+7.2f}{(d1+d7)/8:+7.2f}")

print()
print("=" * 82)
print("§F 32 B 槽（8 lane/点）换解交错：摊销方向反了")
print("=" * 82)
old, new = 8 * N, 2 * (8 * N) + (8 * N + 4 * N + 2 * N)
save = cyc(PREP - 0.798 - 0.210)
LP_MEAS = 9.0 * N / 145.0      # usfour: 9 op × 448 元素 = 145 cycle ⇒ 27.8 lane/cycle
print(f"  lane 工作量 旧 {old} → 新 {new} = {new/old:.2f}×（8 lane/点，从每帧一次变每查询一次）")
print(f"  本仓实测 lane 价 = 9×{N}/145 = {LP_MEAS:.1f} lane/cycle（官方 64）")
for nm, lp in (("官方 64 lane/cycle", 64.0), (f"本仓实测 {LP_MEAS:.1f} lane/cycle", LP_MEAS)):
    dq = (new - old) / lp
    net = dq * NQ - save
    print(f"  {nm:30s}: 每查询 {old/lp:5.0f}→{new/lp:5.0f}（{dq:+.0f}）"
          f" ⇒ 每帧净 {net:+.0f} cycle = {us_(net):+.3f} µs ({'赚' if net < 0 else '亏'})")
    print(f"  {'':30s}  盈亏平衡 nq* = {save/dq:.2f}，c1/c7 实际 nq = {NQ}"
          f" ⇒ {'过线' if NQ < save/dq else '不过线'}")
print(f"  ⚠ 未计 DataCopyPad 描述符钱 / 未计 32 B 槽 UB（8·{NB} float = {8*NB*4//1024} KB）")
print(f"  ⚠ 且 `DataCopyPad(blockLen=4, blockCount=n)` 按官方是**每块补到 32 B** ⇒ 每点 1 个真元素 + 7 个 dummy，")
print(f"     写 {N}×32 B = {N*32//1024} KB 而平面只有 {N*4//1024} KB ⇒ 越界 8×（v380-notab 的探针就是这么失败的）")
