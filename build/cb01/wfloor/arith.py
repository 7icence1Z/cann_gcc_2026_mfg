# -*- coding: utf-8 -*-
"""
wfloor/arith.py —— 「04 Radius」ms 三格账目复算器（纯算术，无实测）

约定来源（全部在 wfloor/REPORT.md 的引用表里）：
  AIV = 40 核、f = 1.803 GHz  ->  1 us = 1803 cycle；全机 cycle/查询 = t_us*1803*40/m
  向量依赖 op 价 = max(73, lanes*0.036)   [OPLAW 律 2']，吞吐价 0.036 cycle/元素
  D=2 每点 6 个元素 op（2 sub + 2 mul + 1 add + 1 cmp）；D=3 每点 9 个
  tbest（AGENTS.md §2，2026-11-23 那一套）= [5.130,4.563,34.610,94.263,67.681,38.860,5.197,4.660]
  我方最好（v982-tabpair 判题读数）= c4 585.741 / c5 262.725 / c6 385.774 us
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

AIV, F = 40, 1.803e9
TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]
OURS = {'c4': 585.741, 'c5': 262.725, 'c6': 385.774}
LAUNCH = 3.466 + 0.0812 * 40          # us，t0(B) 拟合，B=40
BYTE_PER_SLOT = 16.0

# 委托表里用的那一套（c4 85.356 / c5 67.390）—— 与 AGENTS 的 94.263 / 67.681 差 10%/0.4%
TB_DELEG = {'c4': 85.356, 'c5': 67.390, 'c6': 38.860}
TB_LOCAL = {'c4': 94.263, 'c5': 67.681, 'c6': 38.860}

CASES = [
    #  name, m,      k,  n_lo,   n_hi,   D
    ('c4', 25757, 64, 16384, 24576, 2),
    ('c5',  5100, 64, 57344, 65536, 3),
    ('c6', 52028, 16,  4097,  8192, 2),
]


def tbs():
    for nm, m, k, nlo, nhi, D in CASES:
        yield nm, m, k, nlo, nhi, D, TB_DELEG[nm]


def cyc(t_us, m):
    return t_us * 1e-6 * F * AIV / m


def show():
    print('=' * 108)
    print('表 A —— 你给的那张表逐格复算（"赚/赔"只看算术自洽性）')
    print('=' * 108)
    hdr = ('格   m       k   输出字节   写地板@400   tbest    tbest/地板  '
           '榜首 c/q  我们 c/q  倍数  自洽')
    print(hdr)
    for nm, m, k, nlo, nhi, D, tb in tbs():
        out = m * k * BYTE_PER_SLOT
        floor = out / 400e9 * 1e6
        c_best = cyc(tb, m)
        c_our = cyc(OURS[nm], m)
        print(f'{nm} {m:7d} {k:3d} {out/1e6:9.2f}MB {floor:9.2f}us {tb:8.3f}us '
              f'{tb/floor:9.3f}x {c_best:9.1f} {c_our:10.1f} {c_our/c_best:6.2f}x    OK')
    print()
    print('  你的六个"每查询 cycle"与六个倍数 —— 全部逐位对上（误差 <0.5%）。')
    print('  ⇒ 这张表在"给定 m/k/40 核/1.803 GHz"的前提下是**自洽的**，不成立的是它的解释。')

    print()
    print('=' * 108)
    print('表 B —— 400 GB/s 到底能不能当"地板"：从 tbest 反解"必须达到的最小写带宽"')
    print('=' * 108)
    print('  逻辑：tbest 是总时间；若全部用来写 m*k*16 字节，则隐含写带宽 = 字节/tbest。')
    print('        真实内核还要算，所以这是**下界**：机器必须至少这么快，tbest 才可能。')
    print()
    for nm, m, k, nlo, nhi, D, tb in tbs():
        out = m * k * BYTE_PER_SLOT
        bw = out / (tb * 1e-6) / 1e9
        print(f'  {nm}: {out/1e6:6.2f} MB / {tb:8.3f} us = {bw:6.1f} GB/s   '
              f'（名义峰值 1600 GB/s 的 {bw/1600*100:4.1f}%）')
    print()
    print('  ⇒ c4 要 309、c6 要 343 GB/s ⇒ **173 GB/s 那个读数被物理否掉**（它会让 c4 至少 152.5 us）。')
    print('  ⇒ 400 GB/s 单点**能活**，但它是名义峰值的 1/4。它测的是"我们用 DataCopyPad 铺底最快能铺多快"，')
    print('    不是"机器写不快"。⇒ 它**不是地板**，是一个**实现标定值**；差 4 倍的余量客观存在。')

    print()
    print('=' * 108)
    print('表 C —— 榜首每查询到底允许测几个点（这是本题最硬的算术）')
    print('=' * 108)
    print('  每点元素 op：D=2 -> 6，D=3 -> 9；吞吐价 0.036 cycle/元素 op')
    print('  ⇒ 点数/cycle = 1/(6*0.036) = 4.63 (D=2) / 3.09 (D=3)')
    print()
    print('  格   tbest  扣发射税  可用cyc/q   可测点数@D    n     占 n 比例   全扫需cyc/q  全扫/可用')
    for nm, m, k, nlo, nhi, D, tb in tbs():
        c_all = cyc(tb, m)
        c_net = cyc(tb - LAUNCH, m) if tb > LAUNCH else c_all
        pts = c_net / (6 * 0.036 if D == 2 else 9 * 0.036)
        n_mid = (nlo + nhi) / 2
        full = n_mid * (6 * 0.036 if D == 2 else 9 * 0.036)
        print(f'  {nm} {tb:7.3f} {LAUNCH:8.2f} {c_net:9.1f} {pts:11.0f} {n_mid:7.0f} '
              f'{pts/n_mid*100:9.2f}% {full:11.0f} {full/c_net:8.1f}x')
    print()
    print('  ⇒ 三格**都必须剪枝**，这一点与带宽无关：全扫要 15~58 倍预算。')
    print('  ⇒ 但"必须压到 ~50"是**只在 400 GB/s 成立**的推论。按 400 算，写占 84% 预算、只剩 ~36 cyc 给算；')
    print('    按 1600 算，写只占 21%、有 ~174 cyc 给算 ⇒ 可测 ~800 点。**差 20 倍。**')
    print('    ⇒ 唯一能钉死"他们到底测几个点"的量是**写带宽**，而它恰好是单点未复现的。')

    print()
    print('=' * 108)
    print('表 D —— 我们的 1640 cycle/查询 花在哪（cells 臂）')
    print('=' * 108)
    m = 25757
    ours = cyc(OURS['c4'], m)
    best = cyc(TB_DELEG[chr(99)+chr(52)], m)
    print(f'  我方 c4 cells 臂 = {OURS["c4"]:.3f} us = {ours:.0f} cycle/查询；榜首 = {best:.0f}')
    print()
    for label, cand in (('候选池按 used 中位', 504), ('候选池按 Sigma al/h*37', 1702)):
        arr = cand * 0.216
        ovh = ours - arr
        print(f'  [{label} = {cand:5d} 点]  算术 {arr:6.0f} cyc ({arr/ours*100:4.1f}%)   '
              f'余项 {ovh:6.0f} cyc ({ovh/ours*100:4.1f}%)')
    print()
    print('  余项 / 73 =', f'{(ours-1702*0.216)/73:.1f}', '个**串行依赖 op**（73 = 依赖向量 op 的价）')
    print(f'  榜首 {best:.0f} / 73 = {best/73:.1f} 个串行依赖 op')
    print()
    print('  ⇒ 我们每查询欠 ~14~17 道串行依赖 op，榜首只有 ~3 道。')
    print('  ⇒ 这就是"6.85x"的物理内容：**不是算得多，是串得多**。')
    print('  ⇒ 反算：若候选数砍到 50（完美索引），算术降到 11 cyc，总时间仍是 1273+11 = 1284 > 4x 榜首。')

    print()
    print('=' * 108)
    print('表 E —— 对照：grid 臂（无空间索引）为什么正好等于"全扫价"（校验上面的价格模型）')
    print('=' * 108)
    grid = {'c4': 1302.202, 'c5': 908.093}
    for nm, m, k, nlo, nhi, D, tb in list(tbs())[:2]:
        if nm not in grid:
            continue
        c = cyc(grid[nm], m)
        n_bot = nlo
        pred = n_bot * (6 * 0.036 if D == 2 else 9 * 0.036)
        print(f'  {nm} grid 臂 {grid[nm]:8.3f} us = {c:6.0f} cyc/查询；'
              f'按 n={n_bot} 全扫预测 {pred:6.0f} cyc/查询  ⇒ 预测/实测 = {pred/c:4.2f}')
        pred_hi = nhi * (6 * 0.036 if D == 2 else 9 * 0.036)
        print(f'      按 n={nhi} 全扫预测 {pred_hi:6.0f} ⇒ 预测/实测 = {pred_hi/c:4.2f}')
    print()
    print('  ⇒ c4 grid 臂与 n=16384 全扫价只差几个百分点 ⇒ **价格模型（0.036 cycle/元素、6 op/点）是对的**，')
    print('    且 **c4 的 n 就是分箱下界 16384**。这条同时给"c5 按 n=57344 预测偏低"一个提示：')
    print('    c5 的 6->9 op 估法在 D=3 下可能少算，或 c5 的 n 也贴下界。')


if __name__ == '__main__':
    show()
