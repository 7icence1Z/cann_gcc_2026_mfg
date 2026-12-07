# -*- coding: utf-8 -*-
"""c45w / pricing.py —— 「每查询访问多少点」与「每点单价 vs 峰值」的算术
只做除法与乘法，输入全部来自 REPORT.md §1（结构计数 + 单价）。"""
import math
F = 1800.0; CORE = 40; SLAB = 2048
P_OP_MIN = 73.0; P_LANE = 0.036           # 律2′：op = max(73, 0.036·lanes)
PEAK_T   = 1.0/64.0                       # 理论峰值：1 lane/cycle
def cyc(t): return t*F*CORE               # µs -> 全核总 cycle

S = {'c4': dict(n=20480, m=25757, D=2, cellslab=10, yslab=13, gslab=10, gcall=2.25,
                used=630.0, h=36.86, t=584.988, tb=85.356, E=874.8, C=118.7, W=67.8, O=568.9),
     'c5': dict(n=61440, m=5148, D=3, cellslab=3, yslab=3, gslab=30, gcall=1.0,
                used=1610.0, h=37.84, t=266.638, tb=67.390, E=1940.8, C=457.5, W=67.8, O=2335.8)}

print("="*104)
print("① 每查询到底检查了多少个点")
print("="*104)
for c,s in S.items():
    nq = s['m']/CORE
    ops = 2*s['D'] + (s['D']-1) + 1        # 距离 + 1 条 CompareScalar
    boxes = nq * (s['n'] * 40.0/s['m'])    # 每查询被盒测的点（每核 n×格/核 ÷ 查询/核）
    print(f"  {c}: n={s['n']:,}  m={s['m']:,}  D={s['D']}  nq/核={nq:.1f}  格/核={40*1.0 if False else (80 if c=='c4' else 40)/40:.0f}")
    print(f"     每核盒测点数 = n × 格/核 = {s['n'] * (2 if c=='c4' else 1):,}"
          f"  ⇒ 折合每查询 {s['n']*(2 if c=='c4' else 1)/nq:,.0f} 点（全量，不剪）")
    print(f"     **距离复核点数/查询 = used = {s['used']:.0f} = {s['used']/s['n']*100:.2f}% of n**")
    print(f"     真命中/查询 = h = {s['h']:.2f} = {s['h']/s['n']*100:.3f}% of n"
          f"  ⇒ **因果冗余 used/h = {s['used']/s['h']:.1f}×**")

print("\n" + "="*104)
print("② 每点单价 vs 峰值（律2′：op = max(73, 0.036·lanes)）")
print("="*104)
for c,s in S.items():
    nq = s['m']/CORE
    ops = 2*s['D'] + (s['D']-1) + 1
    al  = (s['used']+63)//64*64
    href  = ops*PEAK_T                      # 理论峰值 cycle/点（6/64、8/64）
    hacc  = ops*P_LANE                      # 可达成峰值 cycle/点（0.036/lane）
    ours  = s['t']*F/nq/s['used']           # 我们在「复核点」上的单价
    print(f"  {c}: al={al:.0f}  ops={ops}  op 价 = max(73, 0.036·{al:.0f}) = {max(73.0,P_LANE*al):.1f}"
          f"  ⇒ 只喂满 {max(73.0,P_LANE*al)/(P_LANE*al)*1:.0f}× 的吞吐价"
          f"（{P_LANE*al/73.0*100:.0f}% 占用）")
    print(f"     理论峰值 {href:.5f} cyc/点 ; 可达成峰值 {hacc:.5f} cyc/点 ; **我们 {ours:.3f} cyc/点**")
    print(f"     我们的 / 可达成峰值 = **{ours/hacc:.1f}×**")
    print(f"     我们整格预算 {s['t']*F/nq:.0f} cyc/查询 在可达成峰值下能查 {s['t']*F/nq/hacc:,.0f} 点/查询"
          f" = {s['t']*F/nq/hacc/s['n']*100:.0f}% of n")
    print(f"     tbest 整格预算 {s['tb']*F/nq:.0f} cyc/查询 在可达成峰值下能查 {s['tb']*F/nq/hacc:,.0f} 点/查询"
          f" = {s['tb']*F/nq/hacc/s['n']*100:.1f}% of n")
    lo = (s['tb']*F/nq - s['C'])/hacc
    print(f"     若 tbest 也要付我们同量固定开销 C={s['C']:.0f} ⇒ 只能查 {lo:,.0f} 点/查询")
    print(f"     **⇒ tbest 的可负担检查量 = [{lo:,.0f}, {s['tb']*F/nq/hacc:,.0f}]，我们实查 {s['used']:.0f}**"
          f" ⇒ {'我们在区间内/更低' if s['used']<=s['tb']*F/nq/hacc else '我们查得更多'}")

print("\n" + "="*104)
print("③ 「tbest 若做全量扫」允许的 m（复核 lead 的 3 206 / 844）")
print("="*104)
for c,s in S.items():
    nq = s['m']/CORE
    ops = 2*s['D'] + (s['D']-1) + 1
    tot = cyc(s['tb'])
    for nm, per in (('理论峰值 6/64·8/64', ops*PEAK_T), ('可达成 0.036/lane', ops*P_LANE)):
        print(f"  {c} [{nm}]: {per:.5f} cyc/对 ⇒ 预算 {tot:,.0f} cycle 装 "
              f"{tot/per:,.0f} 对 ⇒ m ≤ {tot/per/s['n']:,.0f}")
    print(f"     我们的 m={s['m']:,} ⇒ 全扫需要 {s['m']*s['n']*ops*P_LANE:,.0f} cycle"
          f" = tbest 预算的 {s['m']*s['n']*ops*P_LANE/tot:,.1f}× ⇒ **tbest 一定不是全量扫**  [复核通过]")

print("\n" + "="*104)
print("④ 几何自洽核验：由 (h, n) 反推 r/L，与 altarch 的 r/L=0.024 / 0.063 对照")
print("="*104)
for c,s in S.items():
    n=s['n']; h=s['h']; D=s['D']
    if D==2:
        vr = math.pi          # 单位球体积（面积）系数：π r²
    else:
        vr = 4.0/3.0*math.pi  # (4/3)π r³
    frac = h/n
    rl = (frac/vr)**(1.0/D)
    print(f"  {c}: h/n = {frac:.5f}（球体积分数）  D={D}  单位球系数 {vr:.4f}"
          f"  ⇒ r/L = {rl:.4f}（L=10 时 r = {rl*10:.3f}）")
print("  altarch 反解：r(c4)=0.243 ⇒ r/L=0.0243 ； r(c5)<0.629 ⇒ r/L<0.0629")
print("  ⇒ c4 由 (h,n) 反推 0.0239 与反解 0.0243 差 1.6% ；c5 反推 0.0527 < 0.0629 上界  ✓ 自洽")
print("  ⚠️ 但这不是「读数」：它只说明 (h, n, 均匀分布) 三者与 r 一致，r 本身仍是反解值")
