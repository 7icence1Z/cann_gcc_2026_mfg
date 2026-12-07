# -*- coding: utf-8 -*-
"""
c45w / account.py  ——  c4 / c5 cells 臂的干净成本账（四桶互斥，逐行可回溯到文件行号）

输入只有两类：
  A. 结构性计数 [MEASURED]  —— build/cb01/poolcount（本地插桩，逐次调用可数；bn=40，区间中点档）
  B. 单价       [MEASURED]  —— OPLAW 律1/律2'/律3 + FACTS 标量价（判题机）
不引用任何旧残差值（634.2 / 438+671 / 505~633 一律不出现）。

用法: python -X utf8 -B build/cb01/c45w/account.py
"""
import math

F      = 1800.0          # cycle/µs（340.8cyc ÷ 0.189µs；782 ÷ 0.434µs；1249/1.052e6÷840）
CYCS   = F * 1e6         # 1.8e9 cycle/s
CORE   = 40              # blockDim（判题机 µs 四格 = 40）
SLAB   = 2048            # u.slab（L1424）
LN15   = math.log(1.5)

P_UB   = 7.4             # UB 标量 GetValue/SetValue
P_GMR  = 73.0            # GM 标量读（RadiusLoadPoint）
P_GMW  = 0.53            # GM 标量存（判题机实测）
P_SELV = 44.0            # GatherMask 掩码 / V→S 回读（复用 callee-saved 槽）
P_BAR  = 1.0             # 律1：一道 PipeBarrier<PIPE_ALL>
BW     = 400e9           # B/s 大块 DMA（budget §4 实测）；cycle/B = 1.8e9/400e9
def p_dma(nb): return nb * (CYCS / BW)
def p_op(al):  return max(73.0, 0.036 * al)     # 律2′

MEAS  = {'c4': 584.988, 'c5': 266.638}          # µs，v940-c2vec 判题机
TBEST = {'c4':  85.356, 'c5':  67.390}
GRID  = {'c4': 1302.202, 'c5': 908.093}         # 同炮 A/B（v741-*），同一发里 cells=636.3/312.7
CELLS_AB = {'c4': 636.3, 'c5': 312.7}

S = {
 'c4': dict(D=2, fp16=False, k=64, n=20480, m=25757, nc=80,
            cells_per_core=2.0, group_calls=2.25, group_slabs=22.5,
            exact_calls=2.25, iters_per_q=1.0, al=655.0, nq_per_call=286.19,
            nit_per_iter=36.86),
 'c5': dict(D=3, fp16=True,  k=64, n=61440, m=5148,  nc=40,
            cells_per_core=1.0, group_calls=1.0,  group_slabs=30.0,
            exact_calls=2.0,  iters_per_q=2.0, al=1610.0, nq_per_call=128.7,
            nit_per_iter=18.92),
}

def account(cell, m=None, n=None, g=1.19, over=None, mode='count'):
    s = dict(S[cell]);  over = over or {}
    s.update(over)
    if m: s['m'] = m
    if n: s['n'] = n
    m, n, D, k = s['m'], s['n'], s['D'], s['k']
    nq  = m / float(CORE)
    ysl = s['cells_per_core'] * math.ceil(m / float(SLAB))
    gsl = s['group_calls'] * math.ceil(n / float(SLAB))
    nblk = ysl + gsl
    al  = s['al'];  po = p_op(al)
    eb  = 2 if s['fp16'] else 4
    nops_e = 2*D + (D-1)          # 5 (D=2) / 8 (D=3)
    nops_g = 4 + (D-1)*5          # 9 (D=2) / 14 (D=3)
    if mode == 'depth':           # 只付关键路径深度：D 条独立链可并行
        nops_e = D + 2            # 4 (D=2) / 5 (D=3)
        nops_g = D + 3            # 5 (D=2) / 6 (D=3)
    it  = s['iters_per_q'] * nq   # 每核 q 迭代总数（= Σnq over Exact）
    L = []
    def add(b, name, cyc): L.append((b, name, cyc))

    # ---------------- C 桶：建候选 ----------------
    c1  = ysl * (2*D * po)                                  # CompareScalar ×2D  L1498-1501
    c1 += ysl * (SLAB/64.0) * (2*D + 1) * P_UB              # 掩码 64 位字标量合并  L1509-1516
    c1 += ysl * po                                          # GatherMask 压实行号  L1519
    c1 += ysl * 3 * P_BAR                                   # L1502 / L1517 / Load 内
    c1 += nq * 2 * P_UB                                     # 逐格行号 SetValue + hits GetValue  L1521
    add('C', 'C1 RadiusCellRows 分类相  L1494-1522', c1)
    c2  = gsl * nops_g * po                                 # 盒距离  L1644-1653
    c2 += gsl * po                                          # Adds(u.work,u.serial)  L1654
    c2 += gsl * po                                          # CompareScalar  L1655
    c2 += gsl * (D+1) * po                                  # GatherMask ×(D+1)  L1659-1664
    c2 += gsl * (2*D+1) * 4 * P_UB                          # 池尾 8 对齐填充  L1672-1675
    c2 += gsl * (4 + (D-1)*4 + 3) * P_BAR                   # L1645..L1676
    add('C', 'C2 RadiusCellGroup 盒筛+压实  L1634-1681', c2)

    # ---------------- E 桶：精确复核（只含算术/比较/压实/UB 回读）----------------
    e  = it * nops_e * po                                   # Adds/Mul/Add  L1536-1541
    e += it * po                                            # CompareScalar  L1542
    e += it * po                                            # GatherMask  L1546
    e += it * P_SELV                                        # V→S 掩码回读
    e += it * (2 + D + 1) * P_UB                            # counts/rows/ys 读 + counts 写
    e += it * s['nit_per_iter'] * P_UB                      # 逐命中 ids.GetValue  L1604
    e += it * (4 + (D-1)*2 + 4) * P_BAR                     # L1538..L1612
    add('E', 'E  RadiusCellExact 距离+比较+压实  L1527-1613', e)

    # ---------------- W 桶：写回（GM 标量存）----------------
    w = nq * s['k'] * 2 * P_GMW                             # 命中槽 + 尾槽 == k；o0/o1 各一次
    add('W', 'W  逐槽 GM 标量存  L1606-1607 + L1684', w)

    # ---------------- O 桶：其余（互斥归口，逐项）----------------
    o = []
    o.append(('O1 32 点包围盒采样（每核 1 次，D 次 GM 读/点）  L1703-1712', 32*D*P_GMR))
    o.append(('O2 stride 表 1024 次 SetValue（每核 1 次）  L1741-1744', (SLAB//2)*P_UB))
    o.append(('O3 u.serial 头 8 + 8 轮倍长 Adds  L1745-1750', 8*P_UB + 8*po))
    o.append(('O4 Group 序言 RadiusLoadPoint+ys+counts（每查询 1 次）  L1623-1631', nq*(D*P_GMR + D*P_UB + P_UB)))
    o.append(('O5 点 DMA（每 slab 一次，含 y 扫描与 x 扫描）', nblk * p_dma(SLAB*D*eb)))
    o.append(('O6 解交错 Gather ×D/slab（RadiusCellLoad L1476）', nblk * D * g * SLAB))
    if s['fp16']:
        o.append(('O7 fp16→fp32 Cast（每 slab 3 条 op，L1468）', nblk * 3 * po))
    else:
        o.append(('O7 fp16→fp32 Cast', 0.0))
    o.append(('O8 Load 内屏障 + SetFlag/WaitFlag  L1467/L1469/L1477', nblk * 3 * P_BAR))
    o.append(('O9 循环控制（每迭代约 2 cycle 的标量分支）', (ysl*(2*D+1) + gsl*(nops_g+2*D+3) + it*3) * 2.0))
    for nm, v in o:
        add('O', nm, v)

    tot = sum(x[2] for x in L)
    return dict(cell=cell, m=m, n=n, D=D, k=k, nq=nq, al=al, po=po, g=g,
                ysl=ysl, gsl=gsl, nblk=nblk, lines=L, tot_core=tot,
                tot_q=tot/nq, meas_q=MEAS[cell]*F/nq,
                bucket={b: sum(x[2] for x in L if x[0]==b)/nq for b in 'CEWO'})

def show(r, detail=True):
    nq = r['nq']
    print(f"\n=== {r['cell']}  m={r['m']:.0f}  n={r['n']}  D={r['D']}  k={r['k']}  "
          f"nc={S[r['cell']]['nc']}  nq/核={nq:.1f}  al={r['al']:.0f}  op价={r['po']:.1f}  g={r['g']:.3f} ===")
    print(f"  y-slab/核={r['ysl']}  group-slab/核={r['gsl']}  块访问/核={r['nblk']}")
    print(f"  {'桶':<2} {'项':<62} {'cyc/核':>9} {'cyc/查询':>8} {'cyc/块访问':>10}")
    if detail:
        for b, name, c in r['lines']:
            print(f"  {b:<2} {name:<62} {c:>9.0f} {c/nq:>8.1f} {c/r['nblk']:>10.1f}")
    print("  " + "-"*94)
    for b in 'CEWO':
        c = sum(x[2] for x in r['lines'] if x[0]==b)
        print(f"  {b:<2} {'小计 ' + {'C':'建候选','E':'精确复核','W':'写回','O':'其余'}[b]:<59} "
              f"{c:>9.0f} {c/nq:>8.1f} {c/r['nblk']:>10.1f}   {c/r['tot_core']:>6.1%}")
    print(f"  合计 {'':<62} {r['tot_core']:>9.0f} {r['tot_q']:>8.1f} {r['tot_core']/r['nblk']:>10.1f}")
    err = (r['tot_q']-r['meas_q'])/r['meas_q']*100
    print(f"  实测 {MEAS[r['cell']]:.3f} µs ⇒ {r['meas_q']:.1f} cyc/查询 ⇒ 闭合误差 {err:+.1f}%")
    return err

def score(t,tb): return 100.0/(1.0+math.log(t/tb)/LN15)

if __name__ == '__main__':
    print("="*108)
    print("c45w 成本账  F=1800cyc/µs  40核  律2′ op=max(73,0.036·al)  UB=7.4  GMR=73  GMW=0.53  DMA@400GB/s")
    print("="*108)
    r4 = account('c4'); e4 = show(r4)
    r5 = account('c5'); e5 = show(r5)
    print("\n" + "="*108)
    print("[A] 同一 g 不能同时闭合两格 ⇒ 解出各自的隐含 g（唯一未定价项 = O6 解交错 Gather）")
    print("="*108)
    for r in (r4, r5):
        lanes = r['nblk'] * r['D'] * SLAB / r['nq']
        rest  = r['tot_q'] - (sum(x[2] for x in r['lines'] if x[1].startswith('O6')))/r['nq']
        g_imp = (r['meas_q'] - rest)/lanes
        print(f"  {r['cell']}: 已定价(除 O6) = {rest:>7.1f} cyc/查询 ; 实测 = {r['meas_q']:>7.1f} ; "
              f"O6 lane/查询 = {lanes:>6.0f} ⇒ 隐含 g = {g_imp:>6.3f} cyc/lane")
    print("  ⚠️ 两格隐含 g 相差 2 倍以上 ⇒ RadiusCellLoad 是同一个函数（L1459），同一份代码不会有两个单价")
    print("     ⇒ 唯一可能：① c5 的某条已定价项被高估；② c5 的 m > 5148；③ 1.19 本身就是上下文价")

    print("\n" + "="*108)
    print("[A2] 计价口径 × c5 的 Exact 次数 的敏感性（两处未定价的度）")
    print("="*108)
    print(f"  {'格':<4} {'口径':<8} {'Exact次/查询':>12} {'模型':>8} {'实测':>8} {'误差':>8}")
    for cell in ('c4','c5'):
        for mode in ('count','depth'):
            for it in ((1.0,2.0) if cell=='c5' else (1.0,)):
                rr = account(cell, mode=mode, over={'iters_per_q': it})
                er = (rr['tot_q']-rr['meas_q'])/rr['meas_q']*100
                print(f"  {cell:<4} {mode:<8} {it:>12.1f} {rr['tot_q']:>8.1f} {rr['meas_q']:>8.1f} {er:>+7.1f}%")

    print("\n" + "="*108)
    print("[B] c4 闭合误差 / 桶份额 vs m（n=20480；g=1.19；口径=count）")
    print("="*108)
    print(f"  {'m':>8} {'nq':>7} {'模型':>8} {'实测':>8} {'误差':>8}   {'C':>6} {'E':>6} {'W':>6} {'O':>6}")
    for mm in (1.0e4,1.5e4,2.0e4,2.4e4,2.5757e4,2.8e4,3.0e4,3.36e4,4.0e4,5.0e4,6.0e4):
        rr = account('c4', m=mm)
        err = (rr['tot_q']-rr['meas_q'])/rr['meas_q']*100
        b = rr['bucket']; t = rr['tot_q']
        print(f"  {mm:>8.0f} {rr['nq']:>7.1f} {rr['tot_q']:>8.1f} {rr['meas_q']:>8.1f} {err:>+7.1f}%   "
              f"{b['C']/t:>5.1%} {b['E']/t:>6.1%} {b['W']/t:>6.1%} {b['O']/t:>6.1%}")
    print("\n  c5 闭合误差 / 桶份额 vs m（n=61440；g=1.19 固定）")
    print(f"  {'m':>8} {'nq':>7} {'模型':>8} {'实测':>8} {'误差':>8}   {'C':>6} {'E':>6} {'W':>6} {'O':>6}")
    for mm in (2.0e3,3.0e3,4.0e3,5.148e3,6.0e3,7.0e3,8.0e3,1.0e4,1.4e4):
        rr = account('c5', m=mm)
        err = (rr['tot_q']-rr['meas_q'])/rr['meas_q']*100
        b = rr['bucket']; t = rr['tot_q']
        print(f"  {mm:>8.0f} {rr['nq']:>7.1f} {rr['tot_q']:>8.1f} {rr['meas_q']:>8.1f} {err:>+7.1f}%   "
              f"{b['C']/t:>5.1%} {b['E']/t:>6.1%} {b['W']/t:>6.1%} {b['O']/t:>6.1%}")

    print("\n" + "="*108)
    print("[C] m_c4 的三条独立约束（都不用 t∝m·n 的跨格外推）")
    print("="*108)
    for nm, bw in (('400 GB/s  budget §4 大块 DMA 实测',400e9),
                   ('342 GB/s  c6 tbest 隐含（律3表）',342e9),
                   ('309 GB/s  c4 tbest 自身（律3表）',309e9)):
        print(f"  ① 写端地板 [{nm}]: m ≤ {bw*TBEST['c4']*1e-6/(64*16):>8,.0f}")
    print(f"     反解 3.36e4 = 33,600  ⇒ 在 400 GB/s 下超界 {3.36e4/(400e9*TBEST['c4']*1e-6/1024)-1:+.1%}")
    lo,hi = 512.0, 65536.0
    f = lambda mm: account('c4', m=mm)['tot_q'] - account('c4', m=mm)['meas_q']
    for _ in range(200):
        mid=(lo+hi)/2
        if f(mid)>0: hi=mid
        else: lo=mid
    print(f"  ② 闭合方程（g=1.19 固定）：0% 闭合点 m = {lo:,.0f}（只能当区间端点，不是读数）")
    e10 = None
    for mm in range(6000, 60001, 50):
        er = (account('c4', m=mm)['tot_q'] - account('c4', m=mm)['meas_q']) / account('c4', m=mm)['meas_q']
        if -0.10 <= er <= 0.10:
            if e10 is None: e10 = mm
            e10b = mm
    print(f"     ±10% 带 = m ∈ [{e10:,.0f}, {e10b:,.0f}]")
    print(f"  ③ armWorth（L1815）：n·0.109125 − 1400 − 128n/m > 0 ⇒ c4 仅给 m > "
          f"{128*16384/(0.109125*16384-1400):,.0f}（弱下界）")
    print(f"  ④ grid 臂同 shape 反解：T_grid = nq·(c0 + ρ·n)，ρ 由 D=2 计数 11op/64lane 定 ⇒ 见 [D]")

    print("\n" + "="*108)
    print("[D] 每（查询,候选点）对单价 —— 判「要换族还是要优化」的唯一硬依据")
    print("="*108)
    for c in ('c4','c5'):
        s = S[c]; nq = s['m']/40.0; n = s['n']
        peaktot = (5 if c=='c4' else 8)/64.0
        print(f"  {c}: n={n:,}  nq/核={nq:.1f}  m={s['m']:,}")
        print(f"    我们  {MEAS[c]:>9.3f} µs = {MEAS[c]*F/nq:>7.1f} cyc/查询 = {MEAS[c]*F/nq/n:.5f} cyc/对  ({MEAS[c]/TBEST[c]:.2f}× tbest)")
        print(f"    同炮cells {CELLS_AB[c]:>6.1f} µs = {CELLS_AB[c]*F/nq:>7.1f} cyc/查询 = {CELLS_AB[c]*F/nq/n:.5f} cyc/对")
        print(f"    同炮grid  {GRID[c]:>6.1f} µs = {GRID[c]*F/nq:>7.1f} cyc/查询 = {GRID[c]*F/nq/n:.5f} cyc/对  grid/cells={GRID[c]/CELLS_AB[c]:.2f}×")
        print(f"    tbest {TBEST[c]:>9.3f} µs = {TBEST[c]*F/nq:>7.1f} cyc/查询 = {TBEST[c]*F/nq/n:.5f} cyc/对")
        print(f"    全扫理想（{5 if c=='c4' else 8} 条 op，64 lane/cyc）= {peaktot:.5f} cyc/对 ⇒ tbest 需剪枝 {TBEST[c]*F/nq/n/peaktot:.2f}×")
        print(f"    tbest 总预算只有 {TBEST[c]*F/nq:.1f} cyc/查询；我们 Exact 单次 {5 if c=='c4' else 8} 条 op 的地板 = "
              f"{(5 if c=='c4' else 8)*73} cyc ⇒ {'tbest 比我们单相地板还低' if TBEST[c]*F/nq < (5 if c=='c4' else 8)*73 else 'tbest 仍高于我们单相地板'}")

    print("\n" + "="*108)
    print("[E] 兑现路径：要把哪些项压到多少")
    print("="*108)
    for c, tgt30, tgt15 in (('c4',337.0,128.03),  ('c5',216.0,101.09)):
        r  = r4 if c=='c4' else r5
        nq = r['nq']; b = r['bucket']
        need30 = tgt30*F/nq; need15 = tgt15*F/nq
        e_arith = nq*0 + (2*(r['D'])+(r['D']-1))*0
        print(f"  {c}: 现 {MEAS[c]:.1f} µs = {r['meas_q']:.0f} cyc/查询")
        print(f"     兑现线 {tgt30:.2f} µs ⇒ {need30:.0f} cyc/查询（要省 {r['meas_q']-need30:.0f}）")
        print(f"     完全兑现 {tgt15:.2f} µs ⇒ {need15:.0f} cyc/查询（要省 {r['meas_q']-need15:.0f}）")
        print(f"     桶: C={b['C']:.0f} E={b['E']:.0f} W={b['W']:.0f} O={b['O']:.0f}")
        # 若干候选压缩
        nope = 2*r['D']+(r['D']-1)
        itpq = S[c]['iters_per_q']
        e_ops = nope*p_op(r['al'])*itpq
        for w in (1,4,8,16):
            e_new = (e_ops + p_op(r['al'])*itpq*2 + P_SELV*itpq)/w + \
                    (2+r['D']+1)*P_UB*itpq + S[c]['nit_per_iter']*itpq*P_UB
            tot = b['C'] + e_new + b['W'] + b['O']
            print(f"       查询铺 {w:>2} lane ⇒ E {b['E']:.0f}→{e_new:.0f}，总 {tot:.0f} cyc/查询 "
                  f"= {tot/F*nq:.1f} µs  ({'够' if tot<=need30 else '不够'}兑现)")
        for w in (4,8):
            e_new = (e_ops + p_op(r['al'])*itpq*2 + P_SELV*itpq)/w + \
                    (2+r['D']+1)*P_UB*itpq + S[c]['nit_per_iter']*itpq*P_UB/w
            tot = b['C'] + e_new + b['W'] + b['O']
            print(f"       + 逐命中回读也铺 {w} ⇒ E {e_new:.0f}，总 {tot:.0f} = {tot/F*nq:.1f} µs "
                  f"({'够' if tot<=need30 else '不够'}兑现 / {'够' if tot<=need15 else '不够'}完全兑现)")

    print("\n" + "="*108)
    print("[F] 四个退化档（结构判定，逐条给行号；数值只对 c4 现形状算）")
    print("="*108)
    r = r4; b = r['bucket']; nq = r['nq']
    hit_part = S['c4']['nit_per_iter']*P_UB                      # 逐命中回读
    tail_w   = S['c4']['k']*2*P_GMW                              # 每查询 k 槽写死
    print("  ① r=0 : L1693 `if (!(a.r > 0.0f)) return false;` ⇒ **cells 臂根本不进**，")
    print("     整格走 grid/标量臂 ⇒ 本账对 r=0 不适用（不是变慢，是换臂）。[VERIFIED L1693]")
    print(f"  ② 全未命中(h=0, r>0) : 每个 slab count=0 ⇒ 池 end=used+0、(used+7)&~7 仍=0 ⇒")
    print(f"     L1678 `if (used && ...)` 永远假，连 last slab 也不 flush ⇒ **一次 Exact 都不发生**。")
    print(f"     省掉整桶 E = {b['E']:.0f} cyc/查询；仍付 C={b['C']:.0f} + O={b['O']:.0f} + W={b['W']:.0f}")
    print(f"     ⇒ 估计 {(b['C']+b['O']+b['W']):.0f} cyc/查询 = {(b['C']+b['O']+b['W'])/F*nq:.0f} µs "
          f"（比命中档快 {r['meas_q']/(b['C']+b['O']+b['W']):.2f}×）。[VERIFIED L1672-1681]")
    print(f"  ③ K 填满(h>=k=64) : L1603 `for j<nh && count<a.k` 在 k 处截断 ⇒ 逐命中回读被截到 k；")
    print(f"     L1602 `if (count == a.k) continue` 跳过该查询后续所有 Exact（c4 每查询只 1 次 ⇒ 无收益）；")
    print(f"     L1555 快路门 `count==0 && nh>=k && k<=256` 首次可能为真 ⇒ 逐命中标量环换成")
    print(f"     Duplicate+3×Cast+PIPE_ALL+2×DataCopyPad。净变化 ≈ +{((64-36.86)*P_UB+ (5*73+3*74+1+2*P_BAR)):.0f} "
          f"−{tail_w:.0f}(尾槽)=(尾槽本来也写 0 次)... 见 REPORT。[VERIFIED L1555-1599]")
    print(f"  ④ ignore_same_index 开/关 : 只在 L1604-1606 的逐命中环里多一次 `id==i` 比较（~0 cycle，")
    print(f"     被 {P_UB:.1f} cycle 的标量读吞掉），快路里多一次 ≤8 次标量二分（L1569-1578）但")
    print(f"     L1555 在 c4/c5 上触发 **0/90 与 0/0** ⇒ 开与关在 cells 臂上**价差 ≈0**，")
    print(f"     唯一影响是 h 减 1（{S['c4']['nit_per_iter']:.2f}→{S['c4']['nit_per_iter']-1:.2f}），"
          f"即 {P_UB:.1f} cyc/查询。[VERIFIED L1604 / poolcount ⑨]")

    print("\n" + "="*108)
    print("[G] 预登记判据兑现表（score=100/(1+ln(t/tbest)/ln1.5)）")
    print("="*108)
    base = {'c4':17.40,'c5':22.77}
    for c in ('c4','c5'):
        tb, t0 = TBEST[c], MEAS[c]
        print(f"  {c}: 现 t={t0:.3f} µs  tbest={tb:.3f}  {t0/tb:.2f}×  score={score(t0,tb):.2f}（报告基数 {base[c]}）")
        for label, t in (('预登记兑现线', 337.0 if c=='c4' else 216.0),
                         ('降 30%', t0*0.70),
                         ('降 40%', t0*0.60),
                         ('完全兑现 = 1.5×tbest', tb*1.5),
                         ('2.0×', t0/2.0),
                         ('反证线', 590.0 if c=='c4' else 270.0)):
            print(f"     {label:<22} t={t:>8.3f}  t/tbest={t/tb:>5.2f}  score={score(t,tb):>6.2f}  Δ格={score(t,tb)-base[c]:>+6.2f}  Δ均分={((score(t,tb)-base[c])/8):>+5.2f}")
