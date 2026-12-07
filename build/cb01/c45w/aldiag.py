# -*- coding: utf-8 -*-
"""c45w / aldiag.py —— 判死「al = 640 vs 2 176」
只做算术；形状输入全部标出处。"""
F=1800.0; CORE=40; P0=73.0; PL=0.036; CROSS=P0/PL   # 2027.8
def al64(x): return ((int(x)+63)//64)*64

print("="*100)
print("① 源码里四个同名 `al`（都在 ops/radius/v940-c2vec/op_kernel/radius.cpp）")
print("="*100)
rows=[("L1164","RadiusGridScan / RadiusVecGateScan*（grid 臂）","((valid+63)/64)*64","valid = 本查询块有效点数，≤ NB","≤ 2048/4096"),
      ("L1496","RadiusCellRows（分类相，本次 cells 臂）","(len+63)&~63","len = 本 slab 点数","**2048**（满块）"),
      ("L1529","**RadiusCellExact（距离相）**","(used+63)&~63","used = 候选池点数","c4 **640** / c5 **1664**"),
      ("L1636","RadiusCellGroup（盒筛相）","(len+63)&~63","len = 本 slab 点数","**2048**（满块）")]
for a,b,c,d,e in rows:
    print(f"  {a:7s} {b:44s} {c:18s} {d:30s} ⇒ {e}")

print("\n"+"="*100)
print("② `al` 的两个量级（只对 L1529 = `RadiusCellExact` 的 al；poolcount 读数换算）")
print("="*100)
# poolcount NOTES 九量②：c4 used min448/med504/max1320/mean630.13；c5 mean1581 双峰552/2160
S={'c4':dict(n=20480,m=25757,D=2,used_min=448,used_med=504,used_mean=630.13,used_max=1320,bim=None),
   'c5':dict(n=61440,m=5148,D=3,used_min=None,used_med=None,used_mean=1581.0,used_max=2160,bim=(552,2160))}
for c,s in S.items():
    lo=s['used_min'] or s['bim'][0]; hi=s['used_max']
    print(f"  {c}: used ∈ [{lo}, {hi}]  ⇒  al = ceil64(used) ∈ [{al64(lo)}, {al64(hi)}]"
          f"  ⇒ **al/64 ∈ [{al64(lo)//64}, {al64(hi)//64}]**")
    print(f"      均值 al = ceil64({s['used_mean']:.2f}) = {al64(s['used_mean'])}"
          f"  ⇒ op 价 = max(73, .036×{al64(s['used_mean'])}) = **{max(P0,PL*al64(s['used_mean'])):.1f}**"
          f"  ⇒ 每 lane {max(P0,PL*al64(s['used_mean']))/al64(s['used_mean']):.5f} = "
          f"{max(P0,PL*al64(s['used_mean']))/al64(s['used_mean'])/PL*100:.0f}% 峰值")
    print(f"      峰值 al (max) = {al64(hi)}"
          f"  ⇒ op 价 = max(73, .036×{al64(hi)}) = **{max(P0,PL*al64(hi)):.1f}**"
          f"  ⇒ {max(P0,PL*al64(hi))/al64(hi)/PL*100:.0f}% 峰值"
          f"  {'≥' if al64(hi)>=CROSS else '<'} 交点 {CROSS:.0f}")
print("  ⚠️ AGENTS 说 `al/64 max = 34` ⇒ 34×64 = 2 176 —— **这正是 c5 在 L1529 上的 MAX**，不是均值")
print(f"     c4 在 L1529 上的 max = {al64(1320)} ⇒ al/64 = {al64(1320)//64} ⇒ **c4 结构上永远够不到 {CROSS:.0f}**")

print("\n"+"="*100)
print("③ c4 的 al 是「结构性」锁死，不是可调参数")
print("="*100)
print(f"  al = ceil64(used)，而 used 的上界由 flush 阈值 u.packet = 2048 与 池增长率决定：")
for c,s in S.items():
    g=s['n']*0.0291 if c=='c4' else s['n']*0.0498
    print(f"  {c}: 池到 flush 时的量 ≈ ρ_box·n = {g:.0f}（c4 ρ_box=2.91%,c5 4.98%）"
          f" ⇒ al ≈ {al64(g)} ; 实测 max al = {al64(s['used_max'])}")
print(f"  ⇒ c4 的 al 由「一格的候选池」决定 = 640 量级；**要把它抬到 {CROSS:.0f} 只能靠把多条查询并进同一条 op**")

print("\n"+"="*100)
print("④ query-tile 的真实倍率 = 2028 / al（只对 lane 正比的 op 成立）")
print("="*100)
CAP=4096   # u.packed(d) capacity = packet+slab = 4096 float（L1424/L1431）
for c,s in S.items():
    for nm,al in (('均值', al64(s['used_mean'])), ('最大值', al64(s['used_max']))):
        gain=CROSS/al
        wcap=CAP//al; wmax=min(4,wcap)
        print(f"  {c} al={al}({nm}): 理论倍率 2028/{al} = **{gain:.2f}×**  "
              f"UB 容量 w ≤ 4096//{al} = {wcap} ⇒ T_max = min(4,·) = **{wmax}**")
        for w in (1,2,4,6,8):
            if w>wcap and w>4: continue
            ae=w*al; op=max(P0,PL*ae); per=op/w
            print(f"       w={w}: al_eff={ae:5d} op={op:6.1f} 每查询每op={per:5.1f}"
                  f" 倍率={73.0/per:5.2f}× {'（超 UB 容量）' if ae>CAP else ''}")

print("\n"+"="*100)
print("⑤ 整条查询能省多少（c4，四桶账为基）")
print("="*100)
B={'c4':dict(t=584.988,cyc=1635.3,C=118.7,E=874.8,W=67.8,O=568.9,dist=438.0,gm=73.0,selv=44.0,rd=272.8),
   'c5':dict(t=266.638,cyc=3729.2,C=457.5,E=1940.8,W=67.8,O=2335.8,dist=1314.0,gm=146.0,selv=88.0,rd=280.0)}
for c,b in B.items():
    al=al64(S[c]['used_mean']); ops=6 if c=='c4' else 18
    g=CROSS/al
    lane=b['dist']+b['gm']+b['selv']
    new_lane=b['dist']/g + b['gm']/g + b['selv']*0.25
    save1=lane-new_lane
    print(f"  {c}: al={al} 倍率上限 {g:.2f}×")
    print(f"     lane 正比项 = dist {b['dist']:.0f} + GatherMask {b['gm']:.0f} + selv {b['selv']:.0f} = **{lane:.0f}**"
          f" = 整条的 {lane/b['cyc']*100:.1f}%")
    print(f"     铺满后 = {new_lane:.0f} ⇒ 省 {save1:.0f} cyc = {save1/b['cyc']*100:.1f}%")
    print(f"     逐命中回读 {b['rd']:.0f} 若随查询铺开(×1/{min(4,CAP//al)}) ⇒ 再省 "
          f"{b['rd']*(1-1/min(4,CAP//al)):.0f}")
    tot=save1+b['rd']*(1-1/min(4,CAP//al))
    newc=b['cyc']-tot; newt=b['t']-tot*128.7/1800 if c=='c5' else b['t']-tot/643.9*1800**0/1
    nq=S[c]['m']/CORE; newus=newc/F*nq
    print(f"     **合计省 {tot:.0f} cyc = {tot/b['cyc']*100:.1f}% ⇒ {newus:.0f} µs**（现 {b['t']:.1f}）")

print("\n"+"="*100)
print("⑥ 若 c5 的 al 真是 2 176（已过交点）⇒ 12× 必须在别处，逐项找")
print("="*100)
b=B['c5']; al=al64(2160); ops9=9
per_call=b['E']/2
print(f"  c5 每次 Exact：E/2 = {per_call:.1f} cyc/查询")
print(f"  若 al=2176（=峰值价 {PL*al:.1f}/op）：距离 9 op = {9*PL*al:.1f}"
      f" + GatherMask {PL*al:.1f} + 2 屏障 2.1 + selv 44 + 回读 {18.92*7.4:.0f}"
      f" = **{9*PL*al+PL*al+2.1+44+18.92*7.4:.0f}** vs 实测 {per_call:.1f}"
      f" ⇒ 差 {per_call-(9*PL*al+PL*al+2.1+44+18.92*7.4):+.0f} ({(per_call/(9*PL*al+PL*al+2.1+44+18.92*7.4)-1)*100:+.1f}%)")
print(f"  ⇒ **al=2176 与实测 E 自洽**（距离相已达峰值）⇒ c5 的钱不在距离相，而在：")
print(f"     O6 Gather {b['O']*0.803:.0f}（占实测 {b['O']*0.803/b['cyc']*100:.0f}%）+ 2 次 flush 结构 + 回读 {b['rd']:.0f} + C {b['C']:.0f}")
print(f"  若 al=1664（均值）：距离 9 op = {9*73:.0f}，每 lane {73/1664/PL*100:.0f}% 峰值 ⇒ 只差 1.22× ⇒ **c5 的 query-tile 只值 1.22×，不值得单独立项**")
