# -*- coding: utf-8 -*-
# =====================================================================
# [v1850-c4bin] c4 子格分箱 —— **扫描序契约墙**的价目表（纯算术，无读数）
#
# 唯一要回答的问题：把「每查询扫自己那子格」做得**保序**（first-K 按扫描序）之后，
# 每查询的 permute 还会不会从 1170 lane 塌下去？
#
# 全部单价取自 lead 的 c4 闭环账（逐项对上实测 1797 cycle/查询，残差 -3.6%）：
#   GatherMask 858.8 lane -> 654 cycle   (0.56 cycle/lane，calCount = used = 1170)
#   Gather 解交错 311.9 lane -> 371      (1.19 cycle/lane，每组合摊)
#   Group 228.0 lane -> 271 / Rows 81.5 -> 97 / GM 标量 1.0 -> 73
#   向量算术 8.8 op -> 184               (20.9 cycle/op @ al = 1216 = 19 unit)
#   UB 标量 27.1 次 -> 201               (7.4 cycle/次，逐命中)
# 不引入任何本机外的新价格律。
#
# 用法：python -X utf8 -B build/v1850_c4bin/order_wall.py
# =====================================================================
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

# ---- lead 的闭环账（c4，每查询）----
USED = 1170          # 组候选集（Group 压实后），每查询整段扫一遍
AL = (USED + 63) // 64 * 64   # 1216
C_GMASK_USED = 654.0          # 一次 calCount=used 的 GatherMask
C_GATHER = 371.0
C_GROUP = 271.0
C_ROWS = 97.0
C_ARITH = 184.0               # 8.8 op @20.9
C_UBS = 201.0                 # 逐命中标量读
C_GMS = 73.0
BASE = C_GMASK_USED + C_GATHER + C_GROUP + C_ROWS + C_ARITH + C_UBS + C_GMS

UNIT_PER_OP = AL / 64.0       # 19 unit/op
CYC_PER_UNIT = 20.9 / UNIT_PER_OP      # ~1.10 cycle/unit（同 al 的实价）
HITS = 37                     # 判题 c4 命中数（h=37 / k=64）
SUBCELL = 256                 # 子格数（16x16，lead 指定）
CELL_PTS = 256                # 一个 cell 的点数（n/nc = 20480/80）


def op_units(lanes):
    return max(1, (int(lanes) + 63) // 64)


def arith(nops, lanes):
    """nops 条向量算术 over `lanes`：按同 al 的实价 + 每 op 的下限 20.9。"""
    return nops * max(20.9, CYC_PER_UNIT * op_units(lanes))


def gmask(lanes):
    return C_GMASK_USED * float(lanes) / USED


def log(L, s=''):
    print(s)
    L.append(s)


def main():
    L = []
    log(L, '=' * 104)
    log(L, '[v1850-c4bin] 子格分箱 × 扫描序契约：三条实现路径的每查询价 （基线 %.0f cycle/查询）' % BASE)
    log(L, '=' * 104)
    log(L, '基础量：used=%d（al=%d，%d unit/op，%.2f cycle/unit）  cell 点数=%d  子格=%d  命中 h=%d'
        % (USED, AL, UNIT_PER_OP, CYC_PER_UNIT, CELL_PTS, SUBCELL, HITS))
    log(L, '理想候选数 = pi*r^2*rho ≈ 82（c4: r≈6.4, rho=0.5）⇒ used/hit-ideal = %.1fx' % (USED / 82.0))

    log(L, '')
    log(L, '路径 0 —— 现状（v1791）：每查询在**全局下标升序**的 packed[] 上整段扫')
    log(L, '   算术 %.0f | GatherMask %.0f | Group %.0f | Rows %.0f | Gather %.0f | UB标量 %.0f | GM %.0f  ⇒ %.0f'
        % (C_ARITH, C_GMASK_USED, C_GROUP, C_ROWS, C_GATHER, C_UBS, C_GMS, BASE))

    # 路径 P：保序子格（预计算子格 ID 不行 ⇒ 必须对 used 做一次 box 距离 + CompareScalar + GatherMask）
    p_box = arith(6, USED)               # Maxs,Mins,Sub,Mul,Add,CompareScalar（DD=2）
    p_sel = gmask(USED)                  # 把子格成员压出来（保序：GatherMask 保数组序 = 保下标序）
    p_small = arith(5, 128) + gmask(82)  # 小阵列上重跑精确链 + 小压实
    P = BASE - C_ARITH + p_box + p_sel + p_small
    log(L, '')
    log(L, '路径 P —— 保序子格（GatherMask 保数组序 ⇒ 命中天然升序，不需要排序网络）')
    log(L, '   子格 box 距离 6 op over %d lane = %.0f' % (AL, p_box))
    log(L, '   子格成员压实 1 次 GatherMask over used = %.0f' % p_sel)
    log(L, '   小阵列精确链 5 op + 小压实 = %.0f' % p_small)
    log(L, '   省掉：原精确 d2 链（%d lane 上的 %.0f）⇒ **只能省这一项**' % (AL, C_ARITH))
    log(L, '   ⇒ 新 %.0f cycle/查询 = %.2fx 现状（%+.0f）' % (P, P / BASE, P - BASE))

    # 路径 Q：破序子格（空间重排 packed ⇒ 每查询只扫 3x3 = 9 个子格）+ 归并回升序
    q_win = arith(7, 9 * (CELL_PTS / SUBCELL))     # 9 个子格 ≈ 9 点 ⇒ al=64
    q_merge = HITS * 7.4 + 15.5 * 64 + 4 * 7.4     # 位图 scatter 37 次 + 位扫描 + 4 个位图字
    Q = BASE - C_GMASK_USED - C_ARITH + q_win + q_merge
    log(L, '')
    log(L, '路径 Q —— 破序子格（把 packed 按子格重排，每查询只扫自己 3x3 那 9 个子格）')
    log(L, '   重排本身：每组一次稳定计数排序 over used（摊到 278 查询/组，可忽略）')
    log(L, '   窗口扫描 7 op over %d lane = %.0f' % (9 * (CELL_PTS / SUBCELL), q_win))
    log(L, '   归并回升序（9 段升序 -> 1 段升序，h=%d）：位图 scatter %.0f + 位扫描 %.0f ≈ %.0f'
        % (HITS, HITS * 7.4, 15.5 * 64, q_merge))
    log(L, '   省掉：GatherMask %.0f + 算术 %.0f ⇒ 但归并吃掉 %.0f' % (C_GMASK_USED, C_ARITH, q_merge))
    log(L, '   ⇒ 新 %.0f cycle/查询 = %.2fx 现状（%+.0f）' % (Q, Q / BASE, Q - BASE))

    # 路径 Q'：子格宽 >= 2r ⇒ reach=0，只扫 1 个子格（升序天然成立，无需归并）
    log(L, '')
    import math
    side = math.sqrt(CELL_PTS / 0.5)      # cell 侧边
    CELLR = side + 2 * 6.4                # 组 bbox（cell + r 光环）
    w16 = CELLR / 16.0
    reach16 = int(-(-6.4 // w16))
    log(L, '路径 Q′ —— reach=0（子格宽 >= 2r ⇒ 球完全落在自己子格内，单段升序，无需归并）')
    log(L, '   前提检验：cell 侧边 = sqrt(%d/0.5) = %.1f ⇒ 组 bbox ≈ %.1f，r ≈ 6.4，2r = 12.8'
        % (CELL_PTS, side, CELLR))
    log(L, '             16x16 子格宽 = %.2f ≪ 2r ⇒ reach = ceil(6.4/%.2f) = %d 格 ⇒ 每查询要扫 %d 个相邻子格'
        % (w16, w16, reach16, (2 * reach16 + 1) ** 2))
    log(L, '   ⇒ **reach=0 在任何 16x16 子格划分下都不成立**（子格宽比 2r 小 %.1fx）' % (12.8 / w16))
    n_for_reach0 = int(CELLR / 12.8) ** 2
    log(L, '   要使 reach=0：子格宽 >= 2r = 12.8 ⇒ 每组只有 %.0f 个子格 ⇒ 每子格 %.0f 点 ≈ 与 used 同量级 ⇒ **无收益**'
        % (n_for_reach0, float(CELL_PTS) / max(1, n_for_reach0)))

    # ---- 贯通判据 ----
    log(L, '')
    log(L, '贯通判据（只问一件事：把选择做成保序，最省要多少钱）')
    log(L, '   · 保序选择的唯一手段 = 在升序数组上打掩码（GatherMask）⇒ **必然按 used 计价一次** = %.0f cycle' % C_GMASK_USED)
    log(L, '     —— 而现状的全部 permute 恰恰就是这一次 (%.0f)；子格化不可能比它更省。' % C_GMASK_USED)
    log(L, '   · 子格化能省下的只有「原精确 d2 链」= %.0f cycle/查询，上限就是它。' % C_ARITH)
    log(L, '   · 路径 P 要加 %.0f（box 距离 + 多一次 used 压实 + 小压实）⇒ 超预算 %.1fx'
        % (p_box + p_sel + p_small, (p_box + p_sel + p_small) / C_ARITH))
    log(L, '   · 路径 Q 要加 %.0f（窗口 + 归并）而只省 %.0f ⇒ 超预算 %.1fx'
        % (q_win + q_merge, C_GMASK_USED + C_ARITH, (q_win + q_merge) / (C_GMASK_USED + C_ARITH)))
    log(L, '   · 极限让步：把「选择」当**完全免费**（只剩 box 距离 %.0f + 小阵列 %.0f = %.0f），仍超预算 %.1fx'
        % (p_box, p_small, p_box + p_small, (p_box + p_small) / C_ARITH))
    log(L, '   ⇒ 要让 P 打平，选择 + 小阵列必须 <= 0 cycle —— 连"免费"都不够，'
        '**这是算术上关闭，不是实现难度**')
    log(L, '')
    log(L, '剩余唯一杠杆 = `used` 本身（灵敏度：每砍 1%% 只省 %.1f cycle/查询）：'
        % ((C_GMASK_USED + C_ARITH) / 100.0))
    log(L, '   要省 341 cycle（20%%）需 used −40%% ⇒ nc ≈ 130；而 nc 翻倍会让 Group+Gather 从 %.0f 涨到 %.0f'
        % (C_GROUP + C_GATHER, 2 * (C_GROUP + C_GATHER)))
    log(L, '   ⇒ 这个旋钮已经被实测扫过（nc=40 比 nc=80 慢 %0.1f µs，判题读数 714 vs 655）⇒ 洞已填平。'
        % (714.0 - 655.0))
    log(L, '')
    log(L, '⇒ 结论：c4 的每查询价 = 一次 O(used) 的「选择」+ 一次 O(used) 的算术 + 逐命中标量；')
    log(L, '   `used` 是唯一杠杆，而它由 nc 的「组扫描摊销 vs 候选数」交点钉在 80（实测 40/80 两头都更差）。')
    log(L, '   子格分箱不能降 `used`：`used` 不是"每查询扫描窗"，是组压实后的候选数组，')
    log(L, '   而压实必须保持全局下标序 —— 这就是契约墙。')

    os.makedirs(HERE, exist_ok=True)
    with io.open(os.path.join(HERE, 'order_wall.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
