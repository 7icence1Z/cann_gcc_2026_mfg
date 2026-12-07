# -*- coding: utf-8 -*-
"""c45w / c45budget.py —— c4/c5 对 tbest 预算的逐段对账。
与 account.py 的区别：`RadiusCellRows` 的 slab 数**按每核查询数**算（account.py 用总 m/SLAB，错了 13~26×）。
价律：UB 标量 7.4 / GM 标量读 73.0 / GM 标量存 0.53 / V→S 44.0 / 屏障 1.0（律1）
      向量 op = max(73, 0.036·al)（律2′，交点 2027.8）  DMA = 0.0045 cyc/B（400 GB/s）
"""
import math
F     = 1803.0            # cycle/µs（lead 口径；旧文 1800 与它差 0.17%，比值不受影响）
CORE  = 40
SLAB  = 2048
P_UB, P_GMR, P_GMW, P_SELV, P_BAR = 7.4, 73.0, 0.53, 44.0, 1.0
CYCB  = F*1e6/400e9       # cyc per byte
def po(al): return max(73.0, 0.036*al)           # 律2′
def dma(nb): return nb*CYCB
CROSS = 73.0/0.036

TBEST = {'c4': 85.356, 'c5': 67.390}
MEAS  = {'c4': 584.988, 'c5': 266.638}
S = {
 'c4': dict(D=2, fp16=False, k=64, n=20480, m=25757, nc=80, cells=2.0, gsl=22.5,
            exact=2.25, itq=1.0, al=640.0,  nq_call=286.19, nit=36.86, rho=0.0291),
 'c5': dict(D=3, fp16=True,  k=64, n=61440, m=5100,  nc=40, cells=1.0, gsl=30.0,
            exact=2.0,  itq=2.0, al=1610.0, nq_call=128.7,  nit=18.92, rho=0.0498),
}

def seg(cell):
    s = S[cell]; D,al,rho = s['D'], s['al'], s['rho']
    m = s['m']; nq = m/CORE; p = po(al)
    nq_cell = nq/s['cells']
    qslab = s['cells']*math.ceil(nq_cell/SLAB)          # ← 每核查询 slab 数（修正项）
    o = {}
    # ---- C1 RadiusCellRows（对象=查询，slab=2048 条查询）----
    c1  = qslab*(2*D*p)                                 # L1498-1501 CompareScalar ×2D
    c1 += qslab*(SLAB/64.0)*(2*D+1)*P_UB                # L1509-1516 掩码 64 位字合并
    c1 += qslab*p                                       # L1519 GatherMask
    c1 += qslab*3*P_BAR                                 # L1502/1517/1520
    c1 += (rho*SLAB*qslab)*2*P_UB                       # L1521 逐盒筛存活 2 次 UB
    o['C1'] = c1/nq
    # ---- C2 RadiusCellGroup（对象=点，slab=2048 点）----
    nops_g = 4+(D-1)*5
    c2  = s['gsl']*(nops_g*p + p + p + (D+1)*p)          # L1644-1664
    c2 += s['gsl']*(2*D+1)*4*P_UB                        # L1672-1675 池尾填充
    c2 += s['gsl']*(4+(D-1)*4+3)*P_BAR
    o['C2'] = c2/nq
    # ---- E RadiusCellExact（对象=查询×候选池）----
    it = nq*s['itq']
    nops_e = 3*D                                         # 2D 减+乘, D-1 加, +1 比较 ⇒ 3D
    e  = it*(nops_e*p + p + P_SELV)                      # 算术 + GatherMask + V→S
    e += it*((2+D+1)*P_UB + s['nit']*P_UB + (4+(D-1)*2+4)*P_BAR)
    o['E'] = e/nq
    # ---- W 写回 ----
    o['W'] = s['k']*2*P_GMW
    # ---- O 其它（不含解交错）----
    oo  = (32*D*P_GMR)                                  # O1 bbox 采样（每核一次）
    oo += (SLAB//2)*P_UB                                # O2 stride 表 1024 SetValue
    oo += 8*P_UB+8*p                                    # O3 serial 头
    oo += nq*(D*P_GMR+D*P_UB+P_UB)                      # O4 Group 序言
    eb = 2 if s['fp16'] else 4
    oo += s['gsl']*dma(SLAB*D*eb)                        # O5 点 DMA
    oo += s['gsl']*3*p if s['fp16'] else 0.0             # O7 fp16→fp32 Cast
    oo += (qslab+s['gsl'])*3*P_BAR                       # O8 Load 内屏障
    o['O_other'] = oo/nq
    tot = sum(o.values())
    meas = MEAS[cell]*F*CORE/m
    o['resid'] = meas - tot
    return dict(s=s, o=o, tot=tot, meas=meas, nq=nq, it=it, qslab=qslab,
                lanes_gsl=s['gsl']*SLAB*D/nq, lanes_nblk=(qslab+s['gsl'])*SLAB*D/nq,
                tb=TBEST[cell]*F*CORE/m)

print("="*100); print("① 预算（lead 口径 F=1803, 40 核）"); print("="*100)
for c in ('c4','c5'):
    s=S[c]; r=seg(c)
    print(f"  {c}: tbest {TBEST[c]:7.3f} µs ×40×1803 = {TBEST[c]*F*CORE:12,.0f} core-cycle"
          f"  | m={s['m']:>6,} ⇒ **tbest 预算 {r['tb']:8.2f} cyc/查询**")
    print(f"       我们 {MEAS[c]:7.3f} µs ⇒ **{r['meas']:8.2f} cyc/查询**  ⇒ 比值 {r['meas']/r['tb']:.3f}×")
    sc = 630*(3*s['D'])/(128 if s['fp16'] else 64)
    print(f"       扫描 {sc:6.2f} cyc/查询（630 点 × {3*s['D']} op / {128 if s['fp16'] else 64} lane）"
          f" = 预算的 {sc/r['tb']*100:.1f}%  ← m 无关")

print("\n"+"="*100); print("② 逐段对账（每查询 cycle；括号=占我们实测的 %）"); print("="*100)
hdr = f"  {'段':10s}" + "".join(f"{c:>16s}" for c in ('c4','c5'))
print(hdr)
r4,r5 = seg('c4'), seg('c5')
for k in ('C1','C2','E','W','O_other','resid'):
    row = f"  {k:10s}"
    for r in (r4,r5):
        row += f"{r['o'][k]:9.1f}({r['o'][k]/r['meas']*100:3.0f}%)"
    print(row)
print(f"  {'合计':10s}" + "".join(f"{r['meas']:12.1f}(100%)" for r in (r4,r5)))
print(f"  {'模型-实测':10s}" + "".join(f"{(r['tot']-r['meas'])/r['meas']*100:11.2f}%" for r in (r4,r5)))
print("  ※ resid 是残差（= 实测 − 已算），不是任何构件的价。")

print("\n"+"="*100); print("③ 残差若全归 O6（解交错 Gather L1476）：隐含 g 与物理区间"); print("="*100)
for c,r in (('c4',r4),('c5',r5)):
    d=r['o']['resid']; L=r['lanes_gsl']
    print(f"  {c}: 残差 {d:7.1f} cyc/查询；lane 数（只按点 slab）= {L:7.1f} ⇒ 隐含 g = {d/L:5.3f} cyc/lane")
    print(f"      物理区间 @[0.036, 0.200, 1.78] cyc/lane = "
          f"[{L*0.036:6.1f}, {L*0.200:6.1f}, {L*1.78:7.1f}] cyc/查询")
    print(f"      ⇒ 残差是官方 Gather 峰值的 {d/(L*0.200):.2f}×、本仓 GatherMask 实测的 {d/(L*1.78):.2f}×")
    print(f"      ⇒ **残差 {d:.0f} vs tbest 整预算 {r['tb']:.1f} ⇒ {d/r['tb']*100:.0f}%** "
          f"{'⛔ 超过 tbest 整格预算 ⇒ 不可能全是 O6' if d>r['tb'] else '⚠️ 接近 tbest 整格预算'}")

print("\n"+"="*100); print("④ Q3：6.854× vs 3.96× 差在哪 —— al 的算子地板超价"); print("="*100)
for c,r in (('c4',r4),('c5',r5)):
    s=S[c]; al=s['al']; p=po(al)
    print(f"  {c}: al={al:6.0f}  ⇒ 律2′ 单价 {p:5.1f} / 理想 {0.036*al:5.1f}"
          f"  ⇒ **超价 {p/(0.036*al):4.2f}×**（al<{CROSS:.0f} ⇒ 吃 73 地板）")
    print(f"      E 的向量部分 = {3*s['D']} op × {p:.1f} × {s['itq']:.1f} 次 flush = "
          f"{3*s['D']*p*s['itq']:7.1f} cyc/查询 = E 的 {3*s['D']*p*s['itq']/r['o']['E']*100:.0f}%"
          f"，= tbest 整预算的 {3*s['D']*p*s['itq']/r['tb']:.2f}×")
print(f"  ⇒ c4 的超价 {po(640)/(0.036*640):.2f}× 远大于 c5 的 {po(1610)/(0.036*1610):.2f}×"
      f" ⇒ 这个缺口是 c5 没有的。")

print("\n"+"="*100); print("⑤ Q2：c4 的 m —— 源码可给的界"); print("="*100)
n=20480
lo_arm = 128*n/(0.109125*n-1400)          # L1815-1818 armWorth>0
print(f"  nc = (m>32768?40:80) = 80 [L1701 + 读 nc=80]  ⇒ **m ≤ 32768**")
print(f"  armWorth>0 [L1815-1818, n={n:,}] ⇒ m > {lo_arm:,.0f}")
print(f"  blockDim=min(AIV,m)=40 ⇒ m ≥ 40")
print(f"  ⇒ **m_c4 ∈ ({lo_arm:,.0f}, 32768]** —— 6.9× 宽，推不出点值 ⇒ `[UNVERIFIED]`")
print(f"\n  {'m':>8s}{'tbest预算':>12s}{'我们':>10s}{'比值':>8s}{'扫描%':>8s}{'E/查询':>10s}{'E/tbest':>9s}")
for m in (6000,10000,12880,20000,25757,32768):
    tb=TBEST['c4']*F*CORE/m; ours=MEAS['c4']*F*CORE/m
    e=3*2*po(640)*2.25
    print(f"  {m:>8,}{tb:12.1f}{ours:10.1f}{ours/tb:8.2f}{630*6/64/tb*100:8.1f}{e:10.1f}{e/tb:9.2f}")
print("  ⇒ 比值 6.854× 与 m 无关；**E/tbest 随 m 变 ⇒ m 未定前不许说 E 超预算几倍**。")

print("\n"+"="*100); print("⑥ Q4：O6 能不能是「必须付」"); print("="*100)
r=r5; L=r['lanes_gsl']
print(f"  c5: tbest 整预算 {r['tb']:.1f} cyc/查询。tbest 也必须做：扫描 {630*9/128:.1f} + 精确复核 + 压实 + 写回 {r['o']['W']:.1f}。")
print(f"  ⇒ 留给解交错的**至多** {r['tb']-630*9/128-r['o']['E']-r['o']['W']:.1f} —— "
      f"而我们的 E 单独就是 tbest 整预算的 {r['o']['E']/r['tb']:.2f}×")
print(f"  ⇒ 若 O6 取官方 Gather 峰值 0.200 cyc/lane：**{L*0.200:.0f} cyc/查询 = 我们的 {L*0.200/r['meas']*100:.1f}%**")
print(f"  ⇒ 残差 {r['o']['resid']:.0f} 里，**≤{L*0.200:.0f} 可以是 O6（必须付），"
      f"≥{r['o']['resid']-L*0.200:.0f} 一定是我们的实现价或无主**")
print(f"  ⇒ 无主比例 = {(r['o']['resid']-L*0.200)/r['meas']*100:.1f}% of 机身")
print("\n  已判真机读数（AGENTS §0.7.1）：NB 2048→4096 在 c5 是 **906→800 µs（−11.7%）**，"
      "\n  只因 v663 的门 (qs1-qs0)*k>1000 没命中 c5 而被回滚 ⇒ **这是 c5 唯一一条已被判题机证实的大杠杆。**")
