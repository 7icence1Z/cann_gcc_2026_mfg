# -*- coding: utf-8 -*-
"""c45w / o6diag.py —— 审 `O6`：它是「构件的价」还是「残差穿了这个构件的名字」？
不引入新假设；一律用 account.py 自己的数。"""
import sys, math
sys.path.insert(0, r'build/cb01/c45w')
import account as A

SLAB = A.SLAB; F = A.F; CORE = A.CORE
P_GEN = 0.036      # 律2′ 通用峰值 cycle/lane
P_GAT = 0.200      # lead 给的官方 Gather 峰值 cycle/lane
P_GAT2 = 1.78      # 本仓前案：L1277 GatherMask 实测 1.78 cycle/元素（qvs2 拆过）

print("="*104)
print("① `L1476` 逐字")
print("="*104)
print("  1473:  DataCopy(u.raw, gm[start*DD], bulk*DD);            // 连续搬：点主序 [x0,y0,z0,x1,...]")
print("  1476:  for (int d=0; d<DD; ++d)")
print("             Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk);")
print("  1477:  PipeBarrier<PIPE_ALL>();")
print("  ⇒ API = AscendC `Gather(dst, src0, src1, srcOffset, repeatTimes)`：")
print("     src0=u.raw（连续 slab）、src1=u.stride = **下标表**（u.stride{..., slab}，uint32，1024 项 SetValue 建，L1741-1743）")
print("     stride[i] = DD*i （点主序里第 i 个点的第 0 维扁平下标）; srcOffset = d ⇒ 取第 d 维。")
print("     repeatTimes = bulk（整块一次，不展开）。")
print("  ⇒ 功能：**AoS(点主序) → SoA(逐维平面)**，即 de-interleave。名字是对的：不是三平面合并、不是字节偏移重建、不是段对齐。")
print("  ⇒ 它是**每 lane 一次索引读**（随机访问），不是逐元素算术 ⇒ 单价天然远高于 0.036。")

print("\n"+"="*104)
print("② `O6` 这个数是怎么来的（它是不是残差？）")
print("="*104)
print("  account.py L102:  o.append(('O6 ...', nblk * D * g * SLAB))")
print("  account.py L45 :  def account(cell, m=None, n=None, g=1.19, ...)   ← **g 是默认参数**")
print("  account.py L54 :  nblk = ysl + gsl")
print("  ⇒ O6(cyc/查询) = nblk·D·SLAB·g / nq   —— 唯一的自由量是 g（单位 cyc/lane）。")
print("  ⇒ **g 没有任何独立读数**；它在 [A] 段是按「让合计等于实测」反解出来的。")
print("     同一段输出里 c4 隐含 g=1.207 / c5 隐含 g=0.509 —— 同一个指令、同一块硬件，差 2.4×。")
print("  ⇒ **O6 不是这个构件的价，它是残差乘了一个假定的单价。** 这正是 `wfloor 634.2` 那个错（残差穿构件名字）。")

print("\n"+"="*104)
print("③ 每格 O6 的 lane 数与三档单价（物理地板不依赖任何闭环）")
print("="*104)
res = {}
for c in ('c4','c5'):
    r = A.account(c)
    nq=r['nq']; D=r['D']
    lanes = r['nblk']*D*SLAB/nq
    o6 = sum(v for b,nm,v in r['lines'] if nm.startswith('O6'))/nq   # lines[] 是每核总量
    oother = sum(v for b,nm,v in r['lines'] if b=='O' and not nm.startswith('O6'))/nq
    buckets = {}
    for b,nm,v in r['lines']: buckets[b]=buckets.get(b,0.0)+v/nq
    res[c]=dict(r=r,nq=nq,D=D,lanes=lanes,o6=o6,oother=oother,buckets=buckets)
    print(f"  {c}: nblk = ysl {r['ysl']} + gsl {r['gsl']} = {r['nblk']}  D={D}  nq/核={nq:.1f}")
    print(f"     ⇒ Gather 次数/查询 = nblk·D/nq = {r['nblk']*D/nq:.3f}");
    print(f"     ⇒ **lane 数/查询 = {lanes:.1f}**")
    print(f"     模型中 O6 = {o6:.1f} cyc/查询（g=1.19）⇒ 等效 {o6/lanes:.3f} cyc/lane")
    for nm,pp in (('通用峰值 0.036', P_GEN), ('官方 Gather 0.200', P_GAT), ('本仓 GatherMask 实测 1.78', P_GAT2)):
        print(f"       按 {nm:26s}: O6 地板 = {lanes*pp:8.1f} cyc/查询"
              f"  ⇒ 模型是它的 {o6/(lanes*pp):5.1f}×")
    print(f"     **物理地板区间 = [{lanes*P_GEN:.0f}, {lanes*P_GAT2:.0f}] cyc/查询**"
          f"  ⇒ 模型 {o6:.0f} 超出 {o6/(lanes*P_GAT):.1f}×(对官方峰值) ~ {o6/(lanes*P_GEN):.1f}×(对通用峰值)")

print("\n"+"="*104)
print("④ 删掉 O6 后还差多少（`C+E+W+O_other` 全是算出来的，无自由量）")
print("="*104)
for c,x in res.items():
    b=x['buckets']; meas=x['r']['meas_q']; hard=x['oother']+b.get('C',0)+b.get('E',0)+b.get('W',0)
    print(f"  {c}: C {b.get('C',0):7.1f} + E {b.get('E',0):7.1f} + W {b.get('W',0):6.1f}"
          f" + O(除O6) {x['oother']:6.1f} = **{hard:8.1f}** vs 实测 {meas:8.1f}")
    print(f"     ⇒ 残差（无名字） = {meas-hard:8.1f} cyc/查询 = **{(meas-hard)/meas*100:.1f}%**")
    print(f"     O6 若取物理地板中值 {x['lanes']*P_GAT:.0f} ⇒ 合计 {hard+x['lanes']*P_GAT:.0f}"
          f" ⇒ 仍剩 {meas-hard-x['lanes']*P_GAT:.0f} ({(meas-hard-x['lanes']*P_GAT)/meas*100:.1f}%) 无账")

print("\n"+"="*104)
print("⑤ 结论")
print("="*104)
print("  (a) O6 = nblk·D·2048·g 里的 g 是自由量 ⇒ **1 874.7 (c5) 不是 L1476 的价，是残差**。")
print("  (b) L1476 的物理地板（不依赖闭环）= lane 数 × [0.036, 0.200] ⇒ 见 ③ 的两列。")
print("  (c) 把 O6 放到地板上，still 剩两位数的百分比没有账 ⇒ **残差不在 L1476 身上，在别处**。")
print("  (d) 因此 §11.7.5 里 c5「O6 占 50 %」「已在峰值」两处**作废**（后者还自相矛盾：0.509 vs 0.036 = 14×）。")
