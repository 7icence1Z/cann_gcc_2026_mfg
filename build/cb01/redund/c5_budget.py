#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""c5 机身账本（纯算术）。对应 build/cb01/redund/C5_BUDGET.md。
只做一件事：把 c5 的 3 771 cycle/查询 拆成
  「必要」（读一遍全 n 的带宽 + 扫一遍全 n 的粗筛 + 每组必要配对）
与「形式冗余」（Gather 解交错的单价溢价 + 精确复核 128 倍重复），
并给出几个口径下的地板与分数。

单价真源（引用前先核）：
  Gather          = 1.19 cycle/元素      FACTS §17.1 / §49.1（三个独立来源）
  交织 DataCopy    = 1317 cycle / 8192 B  = 0.1608 cycle/B   （2048 fp32 lane 一块）
  紧凑循环向量 op  = 0.035 cycle/lane     FACTS §17.1 实测
  峰值            = 0.0156 cycle/lane     FACTS §17.1 峰值 = 1/64
  score(t)        = 100/(1+ln(t/tbest)/ln1.5)
用法: python -X utf8 -B build/cb01/redund/c5_budget.py
"""
import math

# ---- 形状（v534-nruler 分箱 + v438 每查询块数）----
N        = 61440          # c5 点数（v534: n in [57344,65536)）
M        = 5100           # c5 查询数（v438: m ~ 5.1e3）
BN       = 40             # blockDim
K        = 64
DD       = 3
FP16     = True
SLAB     = 2048           # RadiusCellUB::slab
PACKET   = 2048           # RadiusCellUB::packet
SLABS    = (N + SLAB - 1) // SLAB          # 30 = 点扫描次数/格
Q        = M / BN                          # 127.5 查询/核（nc=40=bn ⇒ 1 格/核）
BYTES_PT = DD * (2 if FP16 else 4)         # 6 B/点（fp16 D=3）
SLAB_BYTES = SLAB * BYTES_PT               # 12288 B

# ---- 单价 ----
GATHER  = 1.19
BUS     = 1317.0 / 8192.0                  # 0.1608 cycle/B
PTIGHT  = 0.035
PPEAK   = 0.0156
H       = 34.0                             # 每个 r 球内的点数（= 实测反解，见下）

# ---- 实测锚 ----
T_OURS  = 266.638          # µs（v940-c2vec 判题 c5）
TBEST   = 67.390           # µs
GHZ     = 1.8
BODY    = 3771.0           # cycle/查询（lead 口径）
T_BEST_CYC = TBEST * GHZ * 1000            # 121302
OPP_Q   = T_BEST_CYC / Q                   # 951.4 cycle/查询

def score(t_us, tbest=TBEST):
    return 100.0 / (1.0 + math.log(t_us / tbest) / math.log(1.5))

def us(cyc_per_q):
    return cyc_per_q * Q / (GHZ * 1000.0)

def dscore(t_us):
    return score(t_us) - score(T_OURS)

print("=" * 78)
print("0. 形状与实测锚")
print("=" * 78)
print("  slabs/cell      = %d      slab bytes = %d B (fp16 D=3, 2048 点)" % (SLABS, SLAB_BYTES))
print("  Q (查询/格)      = %.1f" % Q)
print("  我们 c5          = %.3f µs = %.0f cycle = **%.0f cycle/查询**"
      % (T_OURS, T_OURS * GHZ * 1000, T_OURS * GHZ * 1000 / Q))
print("  tbest           = %.3f µs = %.0f cycle = **%.0f cycle/查询**"
      % (TBEST, T_BEST_CYC, OPP_Q))
print("  我们 / tbest     = %.3f×   score %.2f -> 天花板 100" % (T_OURS / TBEST, score(T_OURS)))

print()
print("=" * 78)
print("1. 现状 3 771 的逐项（单价统一用紧凑循环 0.035/lane，Gather 用它自己的 1.19）")
print("=" * 78)
S_NOW   = 7532.0                       # 每 slab 的点装载（实测口径）
gath_per_slab = DD * SLAB * GATHER     # 3 x 2048 x 1.19 = 7314
dma_per_slab  = SLAB_BYTES * BUS       # 12288 x 0.1608 = 1976（理论；实测被 7532 吸收）
box_ops_per_slab = 8 * SLAB            # Maxs,Mins,Sub,Mul[,Mul,Add] x 3 维 ≈ 8 条/2048 lane
comp_per_slab    = 4 * SLAB            # 4 次 GatherMask
gath_q = gath_per_slab * SLABS / Q
items = []
# ⚠️ 装载价 7 532/slab 是**实测增量**，DMA 已含在里面（被 Gather 掩盖）。
#    Gather 单项 7 314 已占 97% ⇒ DMA 的**暴露**价 ≤ 218/slab。别把 1 976 线性价再相加（那是重复计数）。
items.append(("点装载 30 slab x 7 532（其中 Gather %.0f = %.0f%%）" % (gath_q, 100 * gath_q / (S_NOW * SLABS / Q)),
              S_NOW * SLABS / Q, "loop"))
items.append(("粗筛盒距（8 op x 2048 lane x 30 slab）", box_ops_per_slab * SLABS / Q * PTIGHT, "lane"))
items.append(("候选压实（4 x GatherMask x 2048 x 30）", comp_per_slab * SLABS / Q * PTIGHT, "lane"))
items.append(("查询分格 RadiusCellRows（2.5 slab x 7 532）", (M / SLAB) * S_NOW / Q, "loop"))
cand_per_q = H * Q                     # 每组候选总数 / 查询数 ⇒ 每查询要复核的候选 lane
exact = cand_per_q * 9 * 0.040         # 实测反解 0.040 cycle/lane（= 紧凑价 1.14 倍）
items.append(("精确复核（%.0f 候选-lane x 9 op x 0.040）" % cand_per_q, exact, "lane"))
tot = 0.0
for name, v, kind in items:
    tot += v
    print("  %-46s %8.0f  %5.1f%%" % (name, v, 100 * v / BODY))
print("  %-46s %8.0f  %5.1f%%" % ("合计（模型）", tot, 100 * tot / BODY))
print("  %-46s %8.0f  %5.1f%%" % ("实测（lead 口径）", BODY, 100.0))
print("  ⇒ 残差 %+.0f cycle (%.1f%%)" % (tot - BODY, 100 * (tot - BODY) / BODY))

print()
print("=" * 78)
print("2. 两条独立路线验证「候选数 = 每球点数 x 每组查询数」（h 的自洽）")
print("=" * 78)
print("  路线①（实测反解）: Exact 1 566 / (9 op x 0.040) = %.0f 候选-lane/查询" % (1566 / (9 * 0.040)))
print("  路线②（结构）    : 2.00 packet x packet 2048 = 4096 候选-lane/查询")
print("  路线③（h x Q）    : H=%.0f x Q=%.1f = %.0f" % (H, Q, H * Q))
print("  ⇒ 三条一致 ⇒ 候选集 = 组 bbox 内全部点 = 每球点的直和（bbox 松量 ≈ 0）")

print()
print("=" * 78)
print("3. 「必要」地板 vs 我们的 3 771")
print("=" * 78)
need = []
need.append(("读一遍全 n 的带宽（每核 368 640 B）", SLABS * dma_per_slab / Q))
need.append(("扫一遍全 n 的粗筛", box_ops_per_slab * SLABS / Q * PTIGHT))
need.append(("候选压实", comp_per_slab * SLABS / Q * PTIGHT))
need.append(("必要配对（每查询 H=34 对 x 9 op）", H * 9 * PTIGHT))
need.append(("查询分格", (M / SLAB) * S_NOW / Q))
ntot = sum(v for _, v in need)
for name, v in need:
    print("  %-46s %8.0f" % (name, v))
print("  %-46s %8.0f  = %.1f%% of 3 771" % ("必要合计", ntot, 100 * ntot / BODY))
print("  ⇒ 对手 951 = %.2f x 必要地板；我们 3 771 = %.2f x 必要地板"
      % (OPP_Q / ntot, BODY / ntot))
print("  ⇒ 形式冗余 = %.0f cycle/查询（%.0f%% 的机身）= Gather %.0f (%.0f%%) + 复核重复 %.0f (%.0f%%)"
      % (BODY - ntot, 100 * (BODY - ntot) / BODY,
         gath_per_slab * SLABS / Q, 100 * gath_per_slab * SLABS / Q / BODY,
         exact - H * 9 * PTIGHT, 100 * (exact - H * 9 * PTIGHT) / BODY))

print()
print("=" * 78)
print("4. 为什么不能靠调 G（每组查询数）：我们已在内部最优")
print("=" * 78)
def total_q(S, G, p=0.040, h=H, overhead=349.0):
    return SLABS * S / G + 9 * h * G * p + overhead
for S, tag in ((S_NOW, "现状 S=7 532"), (SLABS / Q * 0 + 0, "")):
    if not tag:
        continue
    best = min(((total_q(S, G), G) for G in range(8, 400)))
    print("  %s: G* = %.0f  => 每查询 %.0f cycle（实测 %.0f）" % (tag, best[1], best[0], BODY))
print("  ⇒ G* ≈ %.0f 而 Q = %.1f ⇒ 每格只够一个组 ⇒ **我们已在最优，G 不是旋钮**"
      % (math.sqrt(SLABS * S_NOW / (9 * H * 0.040)), Q))

print()
print("=" * 78)
print("5. 三个口径的地板与分数（c5 单格）")
print("=" * 78)
def scenario(S, p, tag, G=None, overhead=349.0):
    g = G or math.sqrt(SLABS * S / (9 * H * p))
    g = min(g, Q)
    q = total_q(S, g, p, H, overhead)
    t = us(q)
    print("  %-34s G=%-5.0f 每查询 %6.0f  %7.1f µs  %5.2f×tb  score %5.2f  Δ%+6.2f 分  Δ%+5.2f 均分"
          % (tag, g, q, t, t / TBEST, score(t), dscore(t), dscore(t) / 8))
    return t
scenario(S_NOW, 0.040, "现状（G 已最优）")
scenario(7314 * 0.5 + 218, 0.040, "E1: GatherMask 半价", G=None)
scenario(7314 * 0.30, 0.040, "E1: GatherMask 三成价")
scenario(SLAB_BYTES * BUS, 0.040, "去 Gather、只付总线")
scenario(SLAB_BYTES * BUS, PTIGHT, "去 Gather + 复核回到紧凑价") 
scenario(SLAB_BYTES * BUS, PPEAK,  "去 Gather + 复核到峰值价")
scenario(SLAB_BYTES * 0.052, PPEAK, "对手模型：0.052 cycle/B + 峰值")
scenario(S_NOW, PPEAK, "只把复核打到峰值（不动 Gather）")
print()
print("  DMA 价的括号（唯一决定性未知量）：暴露价 <=218 ~ 线性价 1 976 / slab ⇒ S ∈ [218, 1976]")
print("  参考：对手 951 cycle/查询 需要 (S,p) 满足 %d*S/G + 9*%.0f*G*p + 349 = 951" % (SLABS, H))
for G in (64, 96, 128):
    S1 = (951 - 349) / 2 * G / SLABS
    pp = (951 - 349) / 2 / (9 * H * G)
    print("     G=%-4d ⇒ 若 S=%.0f/块（%.3f cycle/B）则需 p=%.4f cycle/lane" %
          (G, S1, S1 / SLAB_BYTES, pp))

print()
print("=" * 78)
print("6. 反证数值（写进 C5_BUDGET §7）")
print("=" * 78)
print("  单格需 +0.5 均分 ⇒ Δ分 +4.00 ⇒ 需 score >= %.2f ⇒ t <= %.1f µs ⇒ 每查询 <= %.0f cycle"
      % (score(T_OURS) + 4.0, TBEST * 1.5 ** ((100 / (score(T_OURS) + 4.0)) - 1),
         TBEST * 1.5 ** ((100 / (score(T_OURS) + 4.0)) - 1) * GHZ * 1000 / Q))
