# -*- coding: utf-8 -*-
"""qvs: per-query serial-tail accounting, closure, and value table.
Prices tagged; output pasted into REPORT.md §1/§2/§3.
"""
import math
CLK = 1.8e9                       # brief convention: cycle/query = t*1.8e9*B/m
LN15 = math.log(1.5)

LAUNCH_B1 = 3.466e-6              # brief model intercept (v579 B=1 3.547 measured)
PREP      = 1.590e-6             # v624 -v623 = 6.687-5.090
def launch(B): return (3.466 + 0.0812 * (B - 1)) * 1e-6

C_UB, C_GMR, P_BAR = 8.5, 280.0, 1.04
P_LANE = 0.048                   # [REAL-INV] c7-c1 delta = 64 cyc on a 1344-lane Cast
P_GM   = 0.24                    # [REAL 0.34@256; lower end needed by c3 closure]
P_HIT  = 20.0                    # per-hit scalar chain (v773 0.8 cy/op x ~25 op)
C_MW   = 15.0                    # mask-word scan (FACTS §22)
C_BLC  = 250.0                   # block load: DataCopy + Gather x D + head SetValue + PIPE_ALL
C_DMA  = 55.0                    # one DataCopyPad 256 B incl. SetFlag/WaitFlag

# name, m, B, D, fp16, arm, blocks/query, al, hits, k, seg
CASES = [
 ("c1",   75, 20, 3, 0, "grid",  1.00,  448, 32, 32, 0),
 ("c2",   20, 20, 2, 0, "grid",  1.00,  512, 32, 32, 0),
 ("c3", 1250, 40, 2, 1, "grid",  2.07, 2048, 64, 64, 0),
 ("c4",25757, 40, 3, 0, "cells", 0.00,    0, 37, 64, 0),
 ("c5", 5148, 40, 3, 1, "cells", 0.00,    0, 37, 64, 0),
 ("c6",52028, 40, 2, 0, "grids", 0.61,  512, 12, 32, 1),
 ("c7",   75, 20, 3, 1, "grid",  1.00,  448, 32, 32, 0),
 ("c8",   20, 20, 2, 1, "grid",  1.00,  512, 32, 32, 0),
]
TS = dict(c1=8.850,c2=7.240,c3=69.754,c4=584.988,c5=266.638,c6=385.774,c7=8.983,c8=7.297)
TB = dict(c1=5.130,c2=4.527,c3=32.367,c4=85.356,c5=67.390,c6=38.860,c7=5.197,c8=4.660)
CELLS_F = dict(c4=(1400.,1600.), c5=(2100.,3100.))

def score(ratio): return 100.0/(1.0+math.log(ratio)/LN15)

def cells_items(kk, D, al, h):
    """RadiusCellExact per-query fixed items (file:line anchors in REPORT §1)."""
    it = {}
    it["counts/rows GetValue + ys SetValue x3 (L1560-79)"] = 3*C_UB + 2*C_UB + 3*C_UB
    it["D x (Adds/Mul/Add) al=256, 40+0.156*al (L1575-79)"] = D*3*(40+0.156*al)
    it["失配量 PipeBarrier<PIPE_V> x%d" % (D*3+1)] = (D*3+1)*P_BAR
    it["CompareScalar al (L1546)"] = 40+0.156*al
    it["GatherMask al=256 压实 (v858/v859 88)"] = 88.0
    it["Duplicate + 3 Cast 整行 kk=64 (L1583-88)"] = 4*(40+0.156*kk)
    it["2 x DataCopyPad 512 B + MTE3_V (L1590-93)"] = 2*C_DMA
    it["逐命中 2 标量 GM 存 @0.53 (v860 实测)"] = h*2*0.53
    it["ids.GetValue + 二分 <=8 (L1569)"] = 43.0
    return it

def grid_block_items(al, D, fp16, seg, h, k, nslot_ok):
    it = {}
    it["标量读 qfl/qy0/qy1(+qy2) (L1234-37)"] = (2+(1 if D==3 else 0))*C_UB
    nvec = 9 if D==3 else 6
    it["向量 d2+CompareScalar %d 条 al=%d (L1245-55)" % (nvec, al)] = nvec*al*P_LANE
    if fp16: it["fp16 Cast 解交错 al*D (L1212)"] = al*D*P_LANE
    it["PipeBarrier<PIPE_V> x2 (L1256,1275)"] = 2*P_BAR
    it["标量读 qct (L1257)"] = C_UB
    if seg:
        it["掩码字扫描 al/32 次 @15 (L1320-24)"] = (al//32)*C_MW
        it["非空段 GatherMask(32)+PIPE_ALL+读回 (L1328-30)"] = 0.0
    else:
        it["GatherMask 压实 al (L1277)"] = al*P_GM
    it["PipeBarrier<PIPE_ALL> V->S (L1279)"] = P_BAR
    it["标量写 qct (L1349)"] = C_UB
    return it

print("%-4s %8s %8s %9s %9s %9s" % ("case","t us","cyc/q","fixed/q","body","gap%"))
res = {}
for (nm,m,B,D,fp,arm,bq,al,h,k,seg) in CASES:
    q = m/float(B)
    fixed = (launch(B)+PREP)*CLK
    meas  = TS[nm]*1e-6*CLK*B/m
    body  = meas - fixed/q
    rows  = {}
    if arm == "cells":
        lo,hi = CELLS_F[nm]
        rows["F 实测(nd 导数)中值"] = 0.5*(lo+hi)
        acc = cells_items(k,D,256,h)
        s_acc = sum(acc.values())
        rows["F 内可加账(逐项)"] = s_acc
        rows["F 内未归因 = 窄向量固定税"] = rows["F 实测(nd 导数)中值"]-s_acc
        rows["格子摊薄(S 建候选 + CX 精确复核)/查询"] = body - rows["F 实测(nd 导数)中值"]
    else:
        it = grid_block_items(al,D,fp,seg,h,k,True)
        if seg:
            snz = max(1,int(round(h/3.0)))
            it["非空段 GatherMask(32)+PIPE_ALL+读回 (L1328-30)"] = snz*(32*P_GM+2*P_BAR+C_UB)
        rows = {kk2: v*bq for kk2,v in it.items()}
        nq = min(512.0, q)
        rows["块载入摊薄 (每 chunk,block 一次 / nq)"] = C_BLC*bq/max(1.0,nq)
        rows["逐命中标量链 %d 命中 @%g (L1286-1313)" % (h,P_HIT)] = h*P_HIT
        tail = max(0,k-h)
        if tail:
            unit = 2*0.53 if (512*k) > 4096 else 2*1.0
            rows["尾槽 %d x2 (L1360-68)" % tail] = tail*unit*min(1.0,bq)
    s = sum(rows.values()); gap = (s-body)/body*100
    res[nm]=(meas,fixed/q,body,rows,s,gap)
    print("%-4s %8.3f %9.1f %9.1f %9.1f %+8.1f%%  %s" %
          (nm,TS[nm],meas,fixed/q,body,gap,"OK" if abs(gap)<=15 else "FAIL"))
    for kk2 in rows:
        print("        %-52s %7.1f" % (kk2, rows[kk2]))

print("\n==== 关键判决 1：固定项 vs tbest 整条机身 ====")
for nm in ("c1","c2","c7","c8"):
    B=dict(c1=20,c2=20,c7=20,c8=20)[nm]
    tb = TB[nm]*1e-6*CLK*B/ [75,20,75,20][("c1","c2","c7","c8").index(nm)]
    fx = res[nm][1]
    print("  %s tbest 整条机身 %6.1f cyc/q ; 我们固定项 %6.1f cyc/q ; 比值 %.2f  => %s"
          % (nm,tb,fx,tb/fx,"固定项已超预算" if tb<fx else "还有空间"))

print("\n==== 关键判决 2：机制 M（逐命中链 -> 整行向量+DMA）逐格价值 ====")
tot=0.0
for nm in ("c1","c2","c3","c6","c7","c8"):
    meas,fx,body,rows,s,gap = res[nm]
    d = -rows.get("逐命中标量链 %d 命中 @%g (L1286-1313)" % ([32,32,64,12,32,32][("c1","c2","c3","c6","c7","c8").index(nm)],P_HIT),0.0)
    add = 4*C_UB + 2*P_BAR + 4*(40+0.15) + 2*C_DMA   # poison 4 UB + 2 Cast + 2 Duplicate + 2 DMA
    net = d + add
    t2 = TS[nm]*(meas+net)/meas
    ds = score(t2/TB[nm]) - score(TS[nm]/TB[nm])
    tot += ds
    print("  %s 净 %+7.1f cyc/q (删 %6.1f, 加 %5.1f)  t %.3f -> %.3f us  t/tb %.2f -> %.2f  分 %+5.2f  均分 %+5.2f"
          % (nm,net,d,add,TS[nm],t2,TS[nm]/TB[nm],t2/TB[nm],ds,ds/8))
print("  八格合计均分增益 = %+0.2f  (c4/c5 不覆盖)" % (tot/8))
print("  只算 c1+c7（唯一确定合法的两格）= %+0.2f" % ((score(8.850*(4248-640)/4248/5.130)-score(8.850/5.130)
      + score(8.983*(4312-640)/4312/5.197)-score(8.983/5.197))/8))
