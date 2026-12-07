# -*- coding: utf-8 -*-
"""v2160_vecbudget —— 用**三个真机读数**反解 c4/c5 的成本结构，并给 spOK 臂的逐批向量指令清单定价。

三个读数（真机 msprof / 判题机，全部 [REAL]）：
  A  True-CSR proxy : fp16 D=3 K=32 n=61440 m=512  40 blk  总 176.1 us (vec 141.0 / scalar 39.3 / mte2 6.9)
  B  判题 c5        : n in [57344,65536) m ~= 3840         总 194.2 us     (tbest 67.4)
  C  判题 c4        : n in [16384,24576) m ~= 25757        总 419.4 us     (tbest 82.8)

模型：T_cycles = 2*A*(n/40) + Bc*(m/40) + F
  A  = 每个点**每趟**（Stage2 / Stage4 各一趟）的周期
  Bc = 每条查询的周期
  F  = 每核固定（Stage3 直方图+前缀、RadiusSortTabs/Calib、4 次 syncAll、Stage1 bbox 尾）
A、F 由 B-A 差解出；Bc 由同族两点的 m 差解出。

用法：python -B build/v2160_vecbudget.py
"""
import sys

CLK = 1.8e9          # 910B3 AIV ~1.8 GHz（140us 量级下 1.6/1.8/2.0 只改常数，不改排序）
NS = 1e9 / CLK       # 每 cycle 的 ns

# ---- 三个真机点 ----
PROXY = dict(name='proxy(真机 msprof)', DD=3, n=61440, m=512,   us=176.1, tbest=None)
C5    = dict(name='判题 c5',            DD=3, n=61440, m=3840,  us=194.2, tbest=67.4)
C4    = dict(name='判题 c4',            DD=2, n=20480, m=25757, us=419.4, tbest=82.8)


def cyc(us):
    return us * CLK / 1e6


def us_of(c):
    return c * 1e6 / CLK


def solve_d3():
    """同族两点（proxy 与 c5）⇒ Bc；再得 m 无关部分。"""
    dp = (C5['m'] - PROXY['m']) / 40.0
    dt = cyc(C5['us'] - PROXY['us'])
    Bc = dt / dp
    fixed3 = cyc(PROXY['us']) - Bc * (PROXY['m'] / 40.0)
    return Bc, fixed3


def report():
    print('=' * 104)
    print('一、三个真机点')
    print('=' * 104)
    print('  %-22s DD n      m     us      cycles    n/40   m/40' % 'point')
    for p in (PROXY, C5, C4):
        print('  %-22s %d  %-6d %-6d %-7.1f %-9.0f %-6d %-6.1f'
              % (p['name'], p['DD'], p['n'], p['m'], p['us'], cyc(p['us']), p['n'] // 40, p['m'] / 40.0))

    Bc3, fixed3 = solve_d3()
    print()
    print('=' * 104)
    print('二、反解（同族 D=3 两点做差）')
    print('=' * 104)
    print('  Δm = %d 查询 ⇒ Δt = %.1f us = %.0f cycles ⇒ **Bc(D3) = %.0f cycles/查询 = %.0f ns**'
          % (C5['m'] - PROXY['m'], C5['us'] - PROXY['us'],
             cyc(C5['us'] - PROXY['us']), Bc3, Bc3 * NS))
    print('  每核 m 无关部分 = %.0f cycles = **%.1f us**  (占 proxy 的 %.1f%%, 占 c5 的 %.1f%%)'
          % (fixed3, us_of(fixed3), 100.0 * fixed3 / cyc(PROXY['us']), 100.0 * fixed3 / cyc(C5['us'])))
    print()
    print('  把 m 无关部分拆成 A（**每点两趟合计**）与 F（每核固定）：')
    for F in (20000, 40000, 60000):
        A = (fixed3 - F) / (PROXY['n'] / 40.0)
        print('    F=%5d cycles (%5.1f us) ⇒ A = %6.1f cycles/点(两趟)   ⇒ 每趟 %.1f'
              % (F, us_of(F), A, A / 2))
    A_pt = (fixed3 - 40000) / (PROXY['n'] / 40.0)
    print('  ⇒ 取 F=40k（Stage3+calib+tabs+syncAll 的量级）⇒ **A = %.0f cycles/点（两趟）= %.1f/趟**'
          % (A_pt, A_pt / 2))
    print()
    print('  交叉验算（手算每点的串行标量账）：')
    print('    Stage2 = 3x平面GetValue + cAcc Get/Set + cidP Set            = 6 x 7.4 = 44.4')
    print('    Stage4 = cidP Get + cAccI Get/Set + 4 次散写 GM(pSX/pSY/pSZ/pSJ) ~ 4.5 x 7.4 = 33.3')
    print('    ⇒ 手算 **%.1f** vs 反解 **%.0f** ⇒ 倍率 %.2f' % (44.4 + 33.3, A_pt, A_pt / 77.7))
    print('    ⇒ 隐含「数据相关地址的 UB 标量 RMW / 散写 GM」单价 = %.1f cycle（不是 7.4）'
          % (A_pt / ((44.4 + 33.3) / 7.4)))
    print('      原因：`cAcc.GetValue(cid)` / `cAcc.SetValue(cid)` 的地址由**数据**决定 ⇒')
    print('      UB 读-改-写无法流水、且随机 bank ⇒ 与顺序访问 7.4 不是一个价。')

    # ---- 两个格子的成本结构 ----
    print()
    print('=' * 104)
    print('三、成本结构（A=%.0f/点(两趟), Bc(D3)=%.0f/查询, F=40k）' % (A_pt, Bc3))
    print('=' * 104)
    P3, P4 = PROXY['n'] / 40.0, C4['n'] / 40.0
    pt3 = A_pt * P3
    pt4 = A_pt * P4
    # c4 的 Bc 由总量反解
    Bc4 = (cyc(C4['us']) - pt4 - 40000) / (C4['m'] / 40.0)
    rows = [
        ('c5', cyc(C5['us']), pt3, (C5['m'] / 40.0) * Bc3, 40000),
        ('c4', cyc(C4['us']), pt4, (C4['m'] / 40.0) * Bc4, 40000),
        ('proxy', cyc(PROXY['us']), pt3, (PROXY['m'] / 40.0) * Bc3, 40000),
    ]
    print('  %-7s %-10s %-22s %-22s %-16s %s' % ('格', '总 cycles', 'Stage2+4 逐点两趟', '查询臂', '固定 F', '查询臂 cycle/查询'))
    for nm, tot, pt, q, F in rows:
        print('  %-7s %-10.0f %-22s %-22s %-16.0f'
              % (nm, tot, '%.0f (%.0f%%, %.1f us)' % (pt, 100 * pt / tot, us_of(pt)),
                 '%.0f (%.0f%%, %.1f us)' % (q, 100 * q / tot, us_of(q)),
                 F), end='')
        print('  %s' % ('%.0f' % (q / (C5['m'] / 40.0 if nm == 'c5' else (C4['m'] / 40.0 if nm == 'c4' else PROXY['m'] / 40.0)))))
    print()
    print('  ⇒ **c4 与 c5 的瓶颈方向相反**：')
    print('     c4 : 查询臂 %.0f%% (%.0f cycle/查询)  <-- 逐批向量指令条数 × 73-cycle floor' % (100 * rows[1][3] / rows[1][1], Bc4))
    print('     c5 : 逐点两趟 %.0f%% (%.1f us)        <-- O(n/40) 标量散列，与 m 无关' % (100 * rows[0][2] / rows[0][1], us_of(pt3)))

    # ---- spOK 臂逐批指令清单（c4: nb=16, al=256, w=4096, kk8=32）----
    print()
    print('=' * 104)
    print('四、c4 spOK 臂**每批**（nb=16 查询, al=256, w=4096）的向量指令清单（v2136 行号）')
    print('=' * 104)
    DD, nb, al, kk8 = 2, 16, 256, 32
    w = nb * al
    inv = [
        ('L4841 Adds(tgt[ts*as], src, -y, al)',  DD * nb,          '逐查询标量广播减 ⇒ 可用 1 条 Gather 广播代替'),
        ('L4844 Mul(tgt,tgt,tgt,w)',             DD,               '距离平方'),
        ('L4846 Add(dB,dB,tgt,w)',               DD - 1,           '维间累加'),
        ('L4848-4862 ignSame 块 (Adds/Mul/Mins/Adds/Muls/Add)',  nb + 5, 'c4 特有；同样可用广播减折叠'),
        ('L4865 CompareScalar(msk,dB,r2,w)',     1,                '掩码'),
        ('L4867 Duplicate(row32,-1,nb*kk8)',     1,                ''),
        ('L4873 Duplicate(dd,-1,w)',             1,                ''),
        ('L4877 GatherMask(ddI[tq*as],...,al)',  nb,               '逐查询压实'),
        ('L4891 Cast(rw, dd[tq*as], nc8)',       nb,               '命中数转下标'),
        ('L4897-4901 逐 tq 收尾',                 nb * 2,           ''),
        ('L4911 GatherMask(hits, ppj, msk)',     1,                ''),
    ]
    tot_ops = sum(o for _, o, _ in inv)
    print('  %-56s %-7s %s' % ('site', 'ops', 'note'))
    for s, o, n in inv:
        print('  %-56s %-7d %s' % (s, o, n))
    print('  %-56s %-7d' % ('合计', tot_ops))
    print()
    print('  每批 %d 条向量指令 / %d 查询 = **%.1f 条/查询**；反解 Bc(c4) = %.0f cycle/查询' % (tot_ops, nb, tot_ops / float(nb), Bc4))
    per_op = Bc4 / (tot_ops / float(nb))
    print('  ⇒ 隐含每条向量指令 %.0f cycle = %.1f ns（73 floor + 依赖链）⇒ **c4 的钱在「指令条数」而不是 lane 数**'
          % (per_op, per_op * NS))
    print('  每批 %.0f cycles；每核 %d 批 ⇒ 查询臂 %.0f cycles = %.0f us'
          % (tot_ops * per_op, int(C4['m'] / 40.0 / nb), tot_ops * per_op * int(C4['m'] / 40.0 / nb),
             us_of(tot_ops * per_op * int(C4['m'] / 40.0 / nb))))
    print()
    print('  按「条数 × %.0f cycle」定价（c4 查询臂 = %.0f us，占总 %.0f%%）：' % (per_op, us_of(C4['m'] / 40.0 * Bc4), 100 * (C4['m'] / 40.0 * Bc4) / cyc(C4['us'])))
    print('  %-56s %-6s %-10s %s' % ('site', 'ops', 'us(全核)', 'note'))
    for s, o, n in inv:
        print('  %-56s %-6d %-10.1f %s' % (s, o, us_of(C4['m'] / 40.0 * per_op * o / float(nb)),
                                          us_of(C4['m'] / 40.0 * per_op * o / float(nb)) / 1.0 if False else n))
    print()
    print('  可砍项（唯一一个 ≥20% 的）：')
    print('    ① L4841 的 %d 条 + L4848 块的 %d 条 = **%d 条逐查询标量广播 Adds**。' % (DD * nb, nb, DD * nb + nb))
    print('       c4 的 `as` 恒 = 256（poolsim 证明：al64∈{128,192,256} ⇒ as≡256）')
    print('       ⇒ 广播下标表 `IT[j] = j >> 8` **与 shape 无关，可整核只建一次**；')
    print('       之后每批只需 `Gather(ybr, qcbY, IT, 0, w)` + `Sub` = 2 条/维（代替 16 条/维）')
    print('       净变化：-48 + (2 Gather + 2 Sub) = **-44 条/批（-%.0f%%）**' % (100.0 * 44 / tot_ops))
    print('       ⇒ c4 乐观 %.0f us = 419.4 x (1 - %.2f x %.2f) = **%.0f us**'
          % (C4['us'], 44.0 / tot_ops, (C4['m'] / 40.0 * Bc4) / cyc(C4['us']),
             C4['us'] * (1 - (44.0 / tot_ops) * ((C4['m'] / 40.0 * Bc4) / cyc(C4['us'])))))
    print('       均分：419.4 -> %.0f us ⇒ t/tbest %.2f -> %.2f ⇒ 单格 %.1f -> %.1f ⇒ 均分 +%.2f'
          % (C4['us'] * (1 - (44.0 / tot_ops) * ((C4['m'] / 40.0 * Bc4) / cyc(C4['us']))),
             C4['us'] / C4['tbest'],
             (C4['us'] * (1 - (44.0 / tot_ops) * ((C4['m'] / 40.0 * Bc4) / cyc(C4['us'])))) / C4['tbest'],
             100.0 / (1 + __import__('math').log(C4['us'] / C4['tbest']) / __import__('math').log(1.5)),
             100.0 / (1 + __import__('math').log((C4['us'] * (1 - (44.0 / tot_ops) * ((C4['m'] / 40.0 * Bc4) / cyc(C4['us'])))) / C4['tbest']) / __import__('math').log(1.5)),
             (100.0 / (1 + __import__('math').log((C4['us'] * (1 - (44.0 / tot_ops) * ((C4['m'] / 40.0 * Bc4) / cyc(C4['us'])))) / C4['tbest']) / __import__('math').log(1.5))
              - 100.0 / (1 + __import__('math').log(C4['us'] / C4['tbest']) / __import__('math').log(1.5))) / 8))
    print('    ② L4877/L4891 的 %d 条 GatherMask+Cast 已由 v2091 QBT 批化，只能靠压 al 降' % (2 * nb))


if __name__ == '__main__':
    report()
