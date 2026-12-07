# -*- coding: utf-8 -*-
"""us4 x-sort 的完整算术账（c1/c7 单批 D=3 m=75 K=32）。

    python -B build/us4_xsort/cost_model.py

结论：本脚本证明 **x 轴排序 / 分桶 / 块级重排 三族都不可能让 c1/c7 净省 >= 0.6 us**。
所有单价都写出来源；本机无 NPU，一切为 [MODEL]，不是实测。
"""
import math

GHZ = 1.9                      # 1 cycle = 0.526 ns（与 FACTS §63.36 的 73 cycle = 0.038 us 自洽）
def ns(cyc):  return cyc / GHZ
def us(cyc):  return ns(cyc) / 1000.0

# ---------- 判题机锚点（lead 台账 T37 + AGENTS §0.5-2） ----------
T0_20, SLOPE = 5.090, 0.0812   # t0(B) = 5.090 - 0.0812*(20-B)；B=1 时正好 3.547（与 t0(1) 锚点闭合）
def t0(B):  return T0_20 - SLOPE * (20 - B)
PREP = 1.020                   # v2135 prep（造表 + 点 DMA + 解交错）
M    = 75
BETA = {'c1': 0.2253, 'c7': 0.2828}          # 每查询机身（反解自 6.930 / 7.157）
CUR  = {'c1': 6.930,  'c7': 7.157}
TBEST= {'c1': 5.130,  'c7': 5.197}

# ---------- 形状（源码核实） ----------
N    = 421        # 判题 n（AGENTS/任务书口径）；扫描长度按 64 对齐
AL   = 448        # (n+63)&~63 = 448：距离链 / CompareScalar / GatherMask 的真实 lane 数
NVU  = 448        # GatherMask 的 nvu = (n+7)&~7
KK   = 32         # K
NQ   = 4          # 每核查询数 ceil(75/19)
OPF  = 73         # 价格律地板 max(73, 0.036*lanes)；tl = 4*448 = 1792 lane ⇒ 0.036*1792 = 64.5 < 73
UBW  = 15.5       # 掩码字扫描价（AGENTS §0.7-5 / c6gate 校准）
GATHER_OFF, GATHER_MEAS = 5.0, 0.42   # 官方 5 元素/cycle；本机实测 2.4 cycle/lane ⇒ 折成 0.4167 元素/cycle
SORT32_TP = 2.0   # 官方 Sort32/MrgSort = 2 元素/cycle（FACTS §63.36-4）

print("=" * 78)
print("§1 host 给的 blockDim（c1/c7  m=75）")
cap = min(20, (M + 1) // 2)
nq0 = (M + cap - 1) // cap
bstar = (M + nq0 - 1) // nq0
print(f"  cap=min(20,ceil(75/2))={cap}  nq0=ceil(75/cap)={nq0}  bstar=ceil(75/nq0)={bstar}"
      f"  ⇒ B={min(cap,bstar)}")
print(f"  t0(19)={t0(19):.3f}  每核查询 {NQ}")

print("=" * 78)
print("§2 现状闭合（必须逐格复现台账）")
for c in ('c1', 'c7'):
    t = t0(19) + PREP + NQ * BETA[c]
    print(f"  {c}: 5.009 + {PREP:.3f} + {NQ}x{BETA[c]:.4f} = {t:.3f}  (台账 {CUR[c]:.3f})")

print("=" * 78)
print("§3 B 扫描（机身不变）")
for c in ('c1', 'c7'):
    rows = []
    for B in range(8, 21):
        rows.append((t0(B) + PREP + math.ceil(M / B) * BETA[c], B))
    rows.sort()
    print(f"  {c}: host B=19 -> {t0(19)+PREP+NQ*BETA[c]:.3f} ; 模型最优 B={rows[0][1]} -> {rows[0][0]:.3f}"
          f"  (收益 {rows[0][0] - (t0(19)+PREP+NQ*BETA[c]):+.3f})")

print("=" * 78)
print("§4 要 5.60 / 5.30 需要多小的机身（prep=1.020 不变，B 自由）")
for c in ('c1', 'c7'):
    for target in (5.60, 5.30):
        best = None
        for B in range(1, 41):
            need = (target - t0(B) - PREP) / math.ceil(M / B)      # 允许的每查询机身
            if best is None or need > best[0]:
                best = (need, B)
        print(f"  {c} -> {target:.2f} us: 需 beta <= {best[0]:.4f} (B={best[1]})"
              f"  = 现值的 1/{BETA[c]/best[0]:.2f}")
    # B=19 的硬约束
    print(f"  {c} 在 B=19 时留给 prep+body 的总预算 = {5.60 - t0(19):.3f} us < prep {PREP:.3f}"
          f" ⇒ B=19 下任何机身优化都到不了 5.60")

print("=" * 78)
print("§5 现有机身的可寻址上限（窗口能把哪些项压掉）")
AS_ = (AL + 255) // 256 * 256           # L2416: as = ceil256(al) = 512
WORDS = AS_ // 32                       # 每查询掩码字 = 16
MASK = us(NQ * WORDS * UBW)
for c in ('c1', 'c7'):
    body = NQ * BETA[c]
    print(f"  {c}: body/核 = {body:.3f} us ; nvu={N} al={AL} as={AS_} ⇒ tl = {NQ}*{AS_} = {NQ*AS_} lane"
          f" ⇒ 0.036*{NQ*AS_} = {0.036*NQ*AS_:.1f} < 73 ⇒ 全部落在 73 地板")
    print(f"      机身 op 数 = 29 条/批 ⇒ {29*OPF} cyc = {us(29*OPF):.3f} us/批"
          f"（**不随 lane 缩小 ⇒ 窗口对算术的收益恒 0**）")
    print(f"      掩码字扫描 = {NQ} x {WORDS} 字 x {UBW} = {MASK:.3f} us/核 (唯一随窗口缩的一项)")

print("=" * 78)
print("§6 方案 A（点级 x 排序）：成本地板 vs 毛收益天花板")
SORT_OPS = 6          # RadiusSort512 的实测配方：Sort32(rep) + 5 x MrgSort4（各自跟一道 PIPE_V）
GATH_OPS = 2          # py / pz 各一次置换 Gather（x 由 Sort32 直接输出）—— 但见 §7 的 API 死结
BSEARCH  = 2 * math.ceil(math.log2(AL)) * 7.4            # 两次二分 x 9 步 x 7.4
HITSORT  = (1 * OPF) + (1 * OPF) + (1 * OPF)             # Muls(-1) + Sort32(rep<=3) + MrgSort4（键自带 payload）
C_EXTRA  = us(BSEARCH) + us(HITSORT)
S = us(SORT_OPS * OPF) + us(GATH_OPS * AL / GATHER_OFF)   # 官方 5 元素/cycle
S_real = us(SORT_OPS * OPF) + 2 * us(AL * 2.4)            # 置换 Gather 按本机 12 B 跨步实测价
print(f"  二分定位: 2 x {math.ceil(math.log2(AL))} 步 x 7.4 = {BSEARCH:.0f} cyc = {us(BSEARCH):.4f} us/查询")
print(f"  命中按 j 重排: Muls + Sort32(<=3 组) + MrgSort4 = 3 x 73 = {HITSORT} cyc = {us(HITSORT):.4f} us/查询")
print(f"  c_extra = {C_EXTRA:.4f} us/查询 ⇒ 4c = {4*C_EXTRA:.3f} us/核")
print(f"  prep 税（最乐观，官方吞吐 5 元素/cycle）: 排序 {us(SORT_OPS*OPF):.3f} + 2 Gather {us(GATH_OPS*AL/GATHER_OFF):.3f}"
      f" = {S:.3f} us")
print(f"  prep 税（按本机 Gather 实测 2.4 c/lane）: {S_real:.3f} us")
COST_LO, COST_HI = S + 4 * C_EXTRA, S_real + 4 * C_EXTRA
print(f"  ⇒ 追加成本地板 {COST_LO:.3f} us/格 ; 现实 {COST_HI:.3f} us/格")

CEIL = {'c1': 0.666, 'c7': 0.453}     # 把掩码扫描整块删成 0 能省的上限（build/us4_5us §3.4 / §4.2）
print(f"\n  {'w':>5} {'c1毛收益':>9} {'c1净额':>8} {'c7毛收益':>9} {'c7净额':>8}   (净额 > 0 才叫变快)")
for w in (0.0, 0.10, 0.20, 0.36, 0.50, 0.66, 0.80, 1.00):
    g1, g7 = (1 - w) * CEIL['c1'], (1 - w) * CEIL['c7']
    print(f"  {w:5.2f} {g1:9.3f} {g1-COST_LO:+8.3f} {g7:9.3f} {g7-COST_LO:+8.3f}")

print(f"\n  更严的口径：天花板只算掩码字扫描 {MASK:.3f}（c1）/ 0.453（c7），其余 op 窗口压不掉")
for w in (0.0, 0.10, 0.20, 0.36, 0.50, 0.66):
    print(f"  w={w:4.2f}: c1 {(1-w)*MASK - COST_LO:+.3f} us ;  "
          f"即便把追加成本砍到只做命中重排(4 x {us(HITSORT):.3f} = {4*us(HITSORT):.3f}) 仍 "
          f"{(1-w)*MASK - 4*us(HITSORT):+.3f} us")

print("=" * 78)
print("§7 唯一可实现的最便宜成员：块级排序 + Gatherb（16 点/块，27 块 <= 32 键 ⇒ 免 merge、index 随行）")
BLK = 16                                       # 16 点/块 = 27 块 <= 32 键 ⇒ 1 条 Sort32 带 index，不用 merge
BLK_OPS = 3                                    # Sort32(27 键) + 2 条造 Gatherb 偏移表的 op
GB_OPS = 4                                     # x/y/z/j 四次 Gatherb（j 必须一起搬，否则拿不到原序号）
COST_BLK = us(BLK_OPS*OPF) + us(GB_OPS*AL/21.0) + 4*(C_EXTRA)
g = 0.66
print(f"  排序 {us(BLK_OPS*OPF):.3f} + 4 Gatherb {us(GB_OPS*AL/21.0):.3f} + 4c {4*C_EXTRA:.3f}"
      f" = {COST_BLK:.3f} us/格")
print(f"  w={g}: 毛收益 {(1-g)*CEIL['c1']:.3f} ⇒ 净额 {(1-g)*CEIL['c1']-COST_BLK:+.3f} us (c1)")
print("  ⚠️ 点级 A 连这一步都做不到：MrgSort 是**纯值归并**（全仓 9 种调用形态，最多的那种在 128 个包里，无一带 index）")
print("     ⇒ 跨 32 块的置换在 merge 阶段丢失，py/pz/j 无法重排 ⇒ 方案 A 在 API 面上不可实现。")

print("=" * 78)
print("§8 方案 B：1D 分桶")
scal = N * 7.4
print(f"  标量建桶（每点一次 UB 标量读+写，最少 2 次访问）: {N} x 2 x 7.4 = {2*scal:.0f} cyc"
      f" = {us(2*scal):.3f} us/核（而且**没有 scatter**，写不进桶）")
for G in (8, 16, 32):
    cost = G * (math.ceil(AL/32) * UBW + OPF)
    print(f"  向量法（每桶一次 CompareScalar+GatherMask，G={G:2d}）: {G} x ({math.ceil(AL/32)}x{UBW}+{OPF})"
          f" = {cost:.0f} cyc = {us(cost):.3f} us/核")

print("=" * 78)
print("§9 无排序降 B + 机身微重构（方案 B 的第二支）")
for c in ('c1', 'c7'):
    d = (t0(15) + PREP + math.ceil(M/15)*BETA[c]) - CUR[c]
    print(f"  {c}: B 19->15 ⇒ {d:+.3f} us（us4_5us §6.1 的 −0.100/−0.042 同口径）")
print("  机身微重构（已闭：算术链/屏障/魔数/V->S）上限 0.05 us ⇒ 合计 <= 0.15 us << 0.6")

print("=" * 78)
print("§10 判据")
print("  预登记门槛：c1/c7 各净省 >= 0.6 us。")
print(f"  即便 w=0（窗口宽度为 0，物理上必错）且 Gather 免费：净额 {0.666-COST_LO:+.3f} us（c1 = 反而慢 0.40）"
      f" / {0.453-COST_LO:+.3f} us（c7）")
print("  ⇒ 否决。不建 ops/radius/v2173-us4-xsort。")
