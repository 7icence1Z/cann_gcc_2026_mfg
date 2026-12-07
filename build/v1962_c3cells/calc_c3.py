# -*- coding: utf-8 -*-
# =====================================================================================
# v1962-c3-cells / c3 周期台账（calc_c3.py）
#
#   目的：把「c3 走 grid 臂 vs 走 cells 臂（nc=40 + RadiusCellExactFast）」的**结构差**
#         逐项列出来，并用**一个**可解释的自由参数把它换算成 µs 区间与均分区间。
#
#   ⚠️ 这份脚本**不是**性能证据。它做的是：
#     ① 把结构差（每核多少次「2048 点块访问」、多少次 V→S、多少次标量读写）**数清楚**；
#     ② 用**同一个形状内**的两个实测锚点把结构差换算成 µs；
#     ③ 给出**预登记反证判据** —— 判题读数落进哪个区间，就说明哪条前提错了。
#
#   ⚠️ 明确禁止的用法（本项目已经踩过，见 AGENTS.md §0.7 第 9 条 (c)(e)）：
#     **不许把别的 shape 上反解出来的「单价」搬到 c3 上做加总。** 本脚本只做比值，
#     且那个比值只依赖「每核块访问次数」，不依赖任何单价绝对值。
# =====================================================================================

import io
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'calc_c3.log')

# -------------------------------------------------------------------------------------
# 1. 输入：判题机实测常数（每条都写来源；引用前先复核）
# -------------------------------------------------------------------------------------
TBEST_C3 = 32.367      # c3 的 tbest（`python -B build/_read_shot.py` 当场打印，2026-11-28 15:04Z）
BASE_C3 = 71.374       # 我们现行 c3 读数（v1930 @ 21:00，sid 6b0ad07285ad；父包 v1942 = 同一路由 ⇒ 同一读数）
LIVE_C3 = 78.277       # 平台 latest（v1950-clean-combo，sid 6b0aed6c85adbbe0ba4f4a）同日读数，作交叉校验
T0_BLOCK = 0.363       # 判题机每块启动 ≈0.363 µs（t0(40)−t0(20)=7.267 ÷ 20，sid 6b08453f85adbbe088bde3）
T0_1 = 3.547           # t0(1)（v579-bd1probe）
PREP = 1.381           # 造表 / 点 DMA / 解交错（v940，pfl=0；FACTS §22.9）
BN = 40                # 判题 c3 的 blockDim（wide_axis 钳到 40）

# c3 形状（v1951-shape-ruler + v1936-mruler 真机解码）：D=2 / fp16 / !seg / n≈16384 /
#   m∈[512,1023] / k∈{8,16,24,32} / ignSame=0
N_C3 = 16384
M_C3 = 1023
K_C3 = 32

SLAB = 2048            # RadiusCellUB::slab / RadiusGridScan 的 NB
DD = 2

# -------------------------------------------------------------------------------------
# 2. 结构事实（每一条都能在源码里指到行；★ = 本包插桩实测过）
# -------------------------------------------------------------------------------------
NQ = -(-M_C3 // BN)              # 每核查询数（ceil）
NBLK = -(-N_C3 // SLAB)          # 每个查询要扫几个 2048 点块
VISITS_OLD = NQ * NBLK           # ★ 旧臂：每核「(查询, 块) 访问」次数
SLABS_NEW = -(-N_C3 // SLAB)     # ★ 新臂：每核只跑 1 格 ⇒ 每核全点扫描遍数 = ceil(n/2048)
#   两臂的 V→S（向量→标量回读）次数：
#     旧臂 `RadiusGridScan<2,true>`：每个 (查询,块) 一次计数回读 ⇒ NQ*NBLK 次
#     新臂 `RadiusCellExactFast`：**0 次**（`GatherMask` 的 `selv` 只作左值，见包内 L1748）
VS_OLD = VISITS_OLD
VS_NEW = 0

FLOOR = T0_BLOCK * BN + PREP     # ms 格地板（t0(40)+prep）
BODY_OLD = BASE_C3 - FLOOR       # 旧臂机身
assert FLOOR < BASE_C3

# 旧臂每核周期：由「每 (查询,块) 访问」次数的定义 + 实测机身反解出的**每访问价**
#   （唯一用到的单价，且它只在 c3 形状内成立；不往别的格搬）
PER_VISIT_US = BODY_OLD / VISITS_OLD

# -------------------------------------------------------------------------------------
# 3. 自由参数：新臂「每查询精确复核」相对旧臂「每查询整段扫描」的价
#    x = X_new / (PER_VISIT_US * NBLK)，即一条查询的精确复核 = 它自己那一轮全块扫描的几倍
#    x=0    ⇒ 精确复核免费（下界）
#    x=1    ⇒ 精确复核和「扫 8 个块」一样贵（很悲观：它只算 576 lane，不是 2048 lane）
#    x=0.25 ⇒ 中央假设（576 lane / 2048 lane，再加 1 次 GatherMask + 2 次小块落盘）
# -------------------------------------------------------------------------------------
X_GRID = [0.0, 0.10, 0.25, 0.50, 1.00]


def score(t, tbest=TBEST_C3):
    """四步公式（AGENTS.md §0.7 第 9 条 (b)：比值 → ÷ln1.5 → +1 → 100÷），封顶 100。"""
    if t <= 0:
        return 100.0
    r = t / tbest                      # ① 比值
    d = math.log(r) / math.log(1.5)    # ② ÷ ln1.5 = 0.405465
    if d <= 0.0:                       # t ≤ tbest ⇒ 1+d ≤ 1 ⇒ 分 ≥ 100 ⇒ 封顶
        return 100.0
    s = 100.0 / (1.0 + d)              # ③ +1  ④ 100÷
    return 100.0 if s >= 100.0 else s


def predict(x, base=BASE_C3):
    """给定 x 与基准读数，预测 c3 的 µs。只做「每核工作量」比值，不做单价加总。"""
    floor = FLOOR
    body = base - floor
    per_visit = body / VISITS_OLD
    scan_new = SLABS_NEW * per_visit             # 新臂每核全点扫描（8 遍）
    exact_new = NQ * x * per_visit * NBLK        # 新臂每核精确复核（NQ 条查询）
    return floor + scan_new + exact_new


def main():
    L = []
    w = L.append
    w('=' * 104)
    w('[v1962-c3-cells] c3 周期台账 —— grid 臂(旧) vs cells 臂 nc=40 + RadiusCellExactFast(新)')
    w('=' * 104)
    w('')
    w('① 输入（判题机实测，引用前复核）')
    w('   tbest(c3)          = %.3f µs   ← build/_read_shot.py 当场打印' % TBEST_C3)
    w('   我们现行 c3        = %.3f µs   ← v1930 sid 6b0ad07285ad（父包 v1942 同路由、同读数）' % BASE_C3)
    w('   平台 latest c3     = %.3f µs   ← v1950 同日读数，仅作窗口校验' % LIVE_C3)
    w('   每块启动 t0       = %.3f µs/块  × %d 块 = %.3f µs' % (T0_BLOCK, BN, T0_BLOCK * BN))
    w('   prep（造表/DMA）   = %.3f µs' % PREP)
    w('   ⇒ ms 格地板        = %.3f µs' % FLOOR)
    w('   ⇒ 旧臂机身         = %.3f µs' % BODY_OLD)
    w('')
    w('② 结构事实（★ = 本包 build/v1962_c3cells/test_v1962.py 插桩实测）')
    w('   形状               n=%d  m=%d  k=%d  D=%d  fp16  bn=%d' % (N_C3, M_C3, K_C3, DD, BN))
    w('   每核查询数 NQ      = ceil(m/40) = %d' % NQ)
    w('   每查询块数 NBLK    = ceil(n/2048) = %d' % NBLK)
    w('   ★ 旧臂每核「(查询,块) 访问」= NQ×NBLK = %d' % VISITS_OLD)
    w('   ★ 新臂每核「2048 点全量扫描」= ceil(n/2048) = %d   （40 核 × 恰 1 格 ⇒ 每核 1 遍）' % SLABS_NEW)
    w('   ⇒ 块访问次数比      = %d / %d = %.1f×' % (VISITS_OLD, SLABS_NEW, VISITS_OLD / SLABS_NEW))
    w('   ★ 旧臂每核「压实计数回读(V→S)」= %d —— 每个 (查询,块) 收尾都要读一次 `rsvdCnt`' % VS_OLD)
    w('   ★ 新臂每核「压实计数回读(V→S)」= %d —— `RadiusCellExactFast` 不需要读数，' % VS_NEW)
    w('      掩码直接交给 `GatherMask` 的 `selv`（只作左值、永不读，L1748）；')
    w('      剩下的标量读只有坐标装载（每查询 1+DD 次）与 `RadiusCellRows` 的掩码字扫描。')
    w('')
    w('   旧臂每访问价 = %.3f µs / %d = %.4f µs/访问' % (BODY_OLD, VISITS_OLD, PER_VISIT_US))
    w('   ⚠️ 这个价**只在 c3 形状内**成立。它是「机身 µs ÷ 访问次数」的反解，不是硬件常数；')
    w('      不许拿它去乘别的形状（AGENTS.md §0.7 第 9 条 (e)）。')
    w('')
    w('③ 唯一自由参数 x（= 一条查询的精确复核 / 它自己那一轮 8 块扫描的价）')
    w('   x=0    ⇒ 精确复核免费：下界（不可达，只作区间端点）')
    w('   x=0.25 ⇒ 中央假设：精确复核跑 576 lane（实测 used∈[416,616]）+ 1 次 GatherMask')
    w('            + 2 次小块 DataCopyPad，而旧臂那一轮是 8×2048 lane')
    w('   x=1.00 ⇒ 极端悲观：精确复核和整整 8 个块一样贵（与"它只算 1/4 lane"自相矛盾）')
    w('')
    w('=' * 104)
    w('④ 预测（µs 与分数；分数按 score=100/(1+ln(t/tbest)/ln1.5)，封顶 100）')
    w('=' * 104)
    w('  %-8s %-10s %-10s %-10s %-12s %-14s' % ('x', '扫描 µs', '复核 µs', '合计 µs', '倍数 t/tbest', 'c3 分'))
    w('  ' + '-' * 100)
    s_old = score(BASE_C3)
    rows = []
    for x in X_GRID:
        scan = SLABS_NEW * PER_VISIT_US
        ex = NQ * x * PER_VISIT_US * NBLK
        t = FLOOR + scan + ex
        s = score(t)
        rows.append((x, t, s))
        w('  %-8.2f %-10.2f %-10.2f %-10.2f %-12.3f %-14s' % (
            x, scan, ex, t, t / TBEST_C3, ('100.0（封顶）' if s >= 100.0 else '%.1f' % s)))
    w('')
    w('  现行（旧臂）: t = %.3f µs ⇒ t/tbest = %.3f ⇒ c3 分 = %.1f' % (
        BASE_C3, BASE_C3 / TBEST_C3, s_old))
    w('')
    w('  均分影响（8 格等权；只动 c3 一格 ⇒ 均分增量 = Δ分 / 8）：')
    for x, t, s in rows:
        w('    x=%-5.2f  c3 %5.1f → %5.1f   Δc3 = %+6.1f   ⇒ 均分 %+.2f' % (
            x, s_old, s, s - s_old, (s - s_old) / 8.0))
    w('')
    w('  ⇒ 预登记区间：c3 **%.0f ~ %.0f µs**（下界 x=0，上界 x=1），' % (rows[0][1], rows[-1][1]))
    w('     均分 **%+.2f ~ %+.2f**，中央（x=0.25，c3 = %.1f µs）≈ **%+.2f**。' % (
        (rows[-1][2] - s_old) / 8.0, (rows[0][2] - s_old) / 8.0,
        rows[2][1], (rows[2][2] - s_old) / 8.0))
    w('')
    w('  ⚠️ 中央假设 x=0.25 会让 c3 直接触顶（31.9 µs < tbest 32.367）—— 这是**上界式**结论，')
    w('     历史上 µs 四格从没跌破过 ~1.5×，所以对外只宣称 P3 那一端的 **+2.50**，把触顶当彩头。')
    w('')
    tl = predict(0.25, LIVE_C3)
    w('  交叉校验（换基准口径）：若按平台 latest 的 %.3f µs 当基准，地板相同 ⇒ 旧臂机身 %.3f µs' % (
        LIVE_C3, LIVE_C3 - FLOOR))
    w('     ⇒ x=0.25 时合计 = %.2f µs ⇒ c3 分 %.1f（相对 %.3f µs 的 %.1f，Δ = %+.1f，均分 %+.2f）。' % (
        tl, score(tl), LIVE_C3, score(LIVE_C3), score(tl) - score(LIVE_C3),
        (score(tl) - score(LIVE_C3)) / 8.0))
    w('')
    w('=' * 104)
    w('⑤ 预登记反证判据（判题读数一落地就按这张表判，不许事后改口径）')
    w('=' * 104)
    w('  P1  c3 < %.0f µs          ⇒ 机制兑现（甚至超过中央假设）⇒ 保留，并把 nc 档推广到 c6 之外' % rows[0][1])
    w('  P2  %.0f ≤ c3 < %.0f µs  ⇒ 与中央假设相符 ⇒ 保留' % (rows[0][1], rows[2][1]))
    w('  P3  %.0f ≤ c3 < %.0f µs  ⇒ 部分兑现（x 落在 0.5~1.0）⇒ 保留但记「精确复核比预估贵」' % (rows[2][1], rows[3][1]))
    w('  P4  %.0f ≤ c3 < %.0f µs  ⇒ 基本没赚（x>1）⇒ **回滚**（说明 cells 臂在 c3 上的固有开销 > 省下的扫描）' % (rows[3][1], BASE_C3 * 1.02))
    w('  P5  c3 ≥ %.0f µs        ⇒ 退化 ⇒ 立即回滚（新臂比旧臂慢，机制前提错）' % (BASE_C3 * 1.02))
    w('')
    w('  另外五格必须不动（同一发里一并核；任何一格动了都说明档位判据漏了）：')
    w('    c1 7.910 / c2 7.073 / c4 550.427 / c5 219.227 / c6 391.963 / c7 8.353 / c8 7.057')
    w('    （v1950 同日读数；µs 三格 ±0.05~0.18 µs，ms 三格 ±1%~2%）')
    w('      · c4 是 fp32 ⇒ RadiusC3CellsTier 的 `if constexpr (DD==2 && FP16)` 编译期取不到；')
    w('      · c5 是 D=3 ⇒ 同上；')
    w('      · c6 是 fp16 但点集普查 0 ⇒ FP16 模板参为 false ⇒ 同上（且 k=64 > 32，双保险）；')
    w('      · c1/c2/c7/c8 在 SMALL_US 档，cells 臂整块 `if constexpr (!SMALL_US)` 裁掉。')
    w('')
    w('⑥ 这份台账**不能**证明的东西（老实说）')
    w('  1) 全部 µs 都由「每 (查询,块) 访问次数」一个比值推出来 ⇒ 它证明的是**结构差**，')
    w('     不是硬件行为；x 的取值没有任何真机支撑，只能靠判题那一发回收。')
    w('  2) 局部门禁（_suite_* / test_v1962.py）跑的是 CPU 伪 UB 桩 ⇒ **零性能信息**。')
    w('  3) v725 的反例（cells 臂 nc=128 + 旧慢收尾 ⇒ c3 161.896 µs）说明**本臂在 c3 上曾经输 2.27×**；')
    w('     本包只改了两件事（nc 128→40、收尾慢→快），若判题落进 P4/P5，就是这两件事抵不过固有开销。')
    w('  4) 同一形状内 x 的物理含义是「精确复核 / 8 块扫描」，但两者的 lane 数差 3.6×、V→S 次数差 8×，')
    w('     所以 x 的合理范围很宽；本台账给的是**区间**，不是点估计。')
    w('')
    txt = '\n'.join(L) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    sys.stdout.write(txt)
    return 0


if __name__ == '__main__':
    sys.exit(main())
