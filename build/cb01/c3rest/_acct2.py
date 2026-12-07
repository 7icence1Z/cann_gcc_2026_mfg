# -*- coding: utf-8 -*-
"""c3rest 第二轮：把五条新事实代进第一轮的账，重报两条线索的均分。
用法: python -B build/cb01/c3rest/_acct2.py > build/cb01/c3rest/_acct2.txt
所有单价出处写在注释里；本脚本只做算术与两端算分。
"""
import math

F = 1.803e9
B = 40
T = 69.754
TB = 32.367
M = 1252.0
BODY = T * 1e-6 * F * B / M          # 4018.1 cycle/查询
QPC = M / B                          # 31.3 查询/核
BQ = 2585.0 / M                      # 2.065 对/查询
BLK = 3.20                           # 块迭代/核（c3scan §7）
AL = 2048

# ---- 新价目（第二轮）------------------------------------------------
P_GM = 73.0      # GM 标量读 71~75（FACTS §48.1；280 作废）
P_UB = 7.4       # UB 标量读（radius.cpp L1560 v867 注释：64 × 7.4 ≈ 474/查询）
P_BAR = 1.04     # 屏障（v836）

def score(t):
    return 100.0 / (1.0 + math.log(t / TB) / math.log(1.5))

S0 = score(T)
def rep(tag, dbody, note=""):
    b = BODY + dbody
    t = T * b / BODY
    s = score(t)
    print("  %-40s Δ体 %+6.0f → 体 %5.0f → t %7.2f µs → 单格 %5.2f → 均分 %+5.3f  %s"
          % (tag, dbody, b, t, s, (s - S0) / 8, note))
    return (s - S0) / 8

print("=" * 104)
print("0. 基线")
print("  体 %.1f cycle/查询  每核 %.2f 查询  bq %.3f  块迭代/核 %.2f  基线分 %.2f" % (BODY, QPC, BQ, BLK, S0))
print("  新价目: GM标量 %.0f  UB标量 %.1f  屏障 %.2f  |  向量 op = 73 + 0.036×al（al=2048 ⇒ %.1f）" % (P_GM, P_UB, P_BAR, 73 + 0.036*AL))
print("  第一轮的价目: GM 100~280 / UB 8.5 / max(73, 0.0156·al)=73")

print("=" * 104)
print("1. 线索一 = 每查询 2 次 GM 半字读（L1137-1149，DD=2，来源=grid 臂）")
gm2 = 2 * P_GM
ub2 = 2 * P_UB          # qy_d.SetValue ×2
print("  现状: 2 读 × %.0f = %.0f  + 2 UB 写 × %.1f = %.1f  ⇒ 串行块 %.1f cycle/查询（%.1f%% 体）"
      % (P_GM, gm2, P_UB, ub2, gm2 + ub2, 100*(gm2+ub2)/BODY))
for dma in (150, 300, 600):   # DataCopyPad 每次固定开销（未测，见 [UNVERIFIED]）
    per_q = 2 * dma / QPC
    cast = 2 * (73 + 0.036 * 31) / QPC
    save = gm2 + ub2 - per_q - cast
    print("  qyplane 替换: 每 chunk 2 次 DMA(%3d cyc) ÷ %.1f 查询 = %5.1f + Cast %.1f ⇒ 省 %5.1f cycle/查询"
          % (dma, QPC, per_q, cast, save))
d_l1_lo = -(gm2 + ub2 - 2 * 600 / QPC - 2 * (73 + 0.036*31)/QPC)
d_l1_hi = -(gm2 + ub2 - 2 * 150 / QPC - 2 * (73 + 0.036*31)/QPC)
print("  ⇒ Δ体 区间 [%+.0f, %+.0f]" % (d_l1_lo, d_l1_hi))
v1a = rep("线索一 下界（DMA 600）", d_l1_lo)
v1b = rep("线索一 上界（DMA 150）", d_l1_hi)
v1c = rep("线索一 理论上界（DMA 全免）", -(gm2 + ub2))
print("  第一轮我曾报 +0.29（序言 322→40）；新价目下同一件事变小，因为 280→73 把分子打了 3.8 折")

print("=" * 104)
print("2. 线索二 = 块载入双缓冲（每块 1 613 cyc，其中只有 DMA ≈380 能被向量工作遮住）")
print("   依据: BARRIER_INVENTORY L139「raw 双缓冲 ≤1%」+ 该行分解（3 Gather ≈1 230 是向量管道，遮不住）")
dma_blk = 380 * BLK / QPC
whole_blk = 1613 * BLK / QPC
print("   可遮部分: 380 × %.2f / %.1f = %.0f cycle/查询；整块 %.0f" % (BLK, QPC, dma_blk, whole_blk))
v2a = rep("线索二 现实（只遮 DMA）", -dma_blk)
v2b = rep("线索二 乐观（整块全遮，不可能）", -whole_blk)

print("=" * 104)
print("3. 合计")
print("  线索一 %+.3f ~ %+.3f 均分；线索二 %+.3f ~ %+.3f 均分" % (v1a, v1b, v2a, v2b))
rep("两条线索同时兑现（各自上界）", d_l1_hi - dma_blk)
rep("两条线索同时兑现（各自乐观）", -(gm2 + ub2) - whole_blk)
print("  门槛: 单项 ≥+0.3、合计 >+0.5 才建包")

print("=" * 104)
print("4. 新价律对 c3 的结构性后果（本轮最重要的推论）")
ops_q = 6 * BQ
print("  c3 每查询 %.2f 条依赖 op（6 op × bq %.3f）；每查询要过 %.0f 个点（bq × NB 2048）"
      % (ops_q, BQ, BQ * AL))
print("  第一轮闭合带要求扫描 ≈866~1 238（中心 ~1 001@665/pair, 1 370@482/pair 之外还有 665 那档）")
print()
print("  (a) 加法式 73 + 0.036·al —— **在 al=448 上就已自证破产**：")
for al in (448, 512, 2048):
    print("      al=%5d ⇒ op 价 %6.1f × 14 条(c1) = %6.0f  vs c1 实测体 1 109 %s"
          % (al, 73 + 0.036*al, (73+0.036*al)*14,
             "≤ ok" if (73+0.036*al)*14 <= 1109 else "⇒ 超了，矛盾（还没算 165 的标量）"))
print("      ⇒ 0.036 与 73 **不是同一种货币**：73 是依赖链时延，0.036 是紧凑循环稳态速率（§17.1/§23 的 0.035），相加重复计一次。")
print()
print("  (b) max 式 max(73, 0.036·al) —— 这就是 §48.3 那个 2 028 交叉点的真身：")
for al in (448, 1024, 2048, 4096):
    lane = 0.036 * al
    print("      al=%5d ⇒ 时延 73 vs lane %6.1f ⇒ op 价 %6.1f（%s）"
          % (al, lane, max(73, lane), "时延受限" if lane < 73 else "吞吐受限"))
scan_c3 = ops_q * max(73, 0.036 * AL)
print("      c3: op 价 %.3f ⇒ 扫描 %.1f cycle/查询（第一轮反解带 = bq × [482,665] = [%.0f, %.0f]）"
      % (max(73, 0.036*AL), scan_c3, BQ*482, BQ*665))
print("      ⇒ 闭式 913 贴在反解带下沿 %.0f 下方 %.0f%%（反解带本身是把残差整体摊给扫描的粗估），两个独立算法同量级。"
      % (BQ*482, 100*(1 - scan_c3/(BQ*482))))
print()
print("  (c) 闭式地板（把 bq = 点数/al 代进去，al 就消掉了）：")
for al in (512, 1024, 2048, 4096):
    lat_term = BQ * AL * 73.0 / al          # bq×6×73 折算到 al
    thr_term = BQ * AL * 6 * 0.036          # 与 al 无关
    print("      al=%5d ⇒ max(%.0f 时延项, %.0f 吞吐项) = %.0f" % (al, lat_term, thr_term, max(lat_term, thr_term)))
print("      ⇒ 扫描(al) = max(1 852 000/al, %.0f) **在 al 上单调不增、地板 %.0f 与 al 无关**"
      % (BQ*AL*6*0.036, BQ*AL*6*0.036))
print("      若真能跑 64 lane/cycle（0.0156），吞吐项只有 %.0f，地板会降到 %.0f——但 c3 实测扫描 ~913"
      % (BQ*AL*6*0.0156, BQ*AL*6*0.0156))
print("      两种口径在 al=2048 上重合于 904~913 ⇒ **本机无法分辨**；这就是 AGENTS §0.7(9a) 说的「2028 是计价交点，不是容量」")
print("      c3 的 al=2048 距交叉点 2 028 只差 1% ⇒ 时延项 904 已压到与吞吐项相等；")
print("      再往上（4096）实测 +8.7%，但那是 UB 压力下的坏读数（AGENTS §0.7 第 1 条：一律 4096 会让 c7 +885% ⇒ 退回标量链）")
print("      ⇒ 结论：**al 这一族在 c3 上没有剩余空间**，但理由是「已到交点 + 4096 读数不可用」，不是「单调性证明」")

print("=" * 104)
print("5. L 路并发在 c3 上值多少（两种口径各算一遍；容量侧 c3 放得下 L=2）")
lat_q = ops_q * 73.0
lane_q_036 = ops_q * 0.036 * AL
lane_q_156 = ops_q * 0.0156 * AL
print("  每查询 时延 %.0f / lane(0.036) %.0f / lane(0.0156) %.0f" % (lat_q, lane_q_036, lane_q_156))
for name, lane_q, floor_scan in (("0.036 口径（实测稳态速率）", lane_q_036, scan_c3),
                                 ("0.0156 口径（64 lane/cycle 峰值）", lane_q_156, scan_c3)):
    print("  %s：吞吐项每查询 %.0f，现扫描 %.0f" % (name, lane_q, floor_scan))
    for L in (1, 2):
        cost = max(L * lane_q, lat_q) / L
        print("     L=%d ⇒ max(%d×%.0f, %.0f)/%d = %.0f ⇒ 扫描 %.0f（%+.0f）⇒ 体 %.0f ⇒ 均分 %+.3f"
              % (L, L, lane_q, lat_q, L, cost, cost, cost - scan_c3, BODY + (cost - scan_c3),
                 (score(T*(BODY + (cost-scan_c3))/BODY) - S0)/8))
print("  ⇒ **同一个 L=2，两种口径差出 +0.5 均分**；而实测扫描 913 恰是两口径在交点上的同一个数 ⇒")
print("    c3 的 L 路值是**本机判不了的单点赌注**，只能由平台判（L=2 的 UB 增量 = d2/掩码各 8 KB = 16 KB，放得下）")
print("  ⇒ c1 没有这个歧义：al=448 时 lane(0.036)=16.1 < 73，离交点 4.5 倍 ⇒ L≤4 稳赚（§48.3 的 +4 均分）")
print("=" * 104)
