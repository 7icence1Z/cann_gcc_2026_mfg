# -*- coding: utf-8 -*-
# GN=32/23/16/8 raw totals (40 cores), bn=40, m=7585
R = {
 32: dict(vec=71274, pall=9377, pv=51010, s32=1167, mrg=3721, mpairs=659584, dup=7871, cells=1058, real=214111, cmp=1064),
 23: dict(vec=62030, pall=6921, pv=45224, s32=675,  mrg=3238, mpairs=617600, dup=5905, cells=568,  real=219034, cmp=1062),
 16: dict(vec=59494, pall=7057, pv=45555-100, s32=413, mrg=3323, mpairs=854720, dup=6340, cells=293, real=227317, cmp=1831),
 8:  dict(vec=74155, pall=17406, pv=69452, s32=58,  mrg=154,  mpairs=33792,  dup=9459, cells=103, real=294413, cmp=7345),
}
R[16]['pv'] = 45455
NC, M = 40, 7585
FRAME_CYC, GHZ = 571461, 1.365
OP, BAR = 73.0, 1.04
b = R[32]
print('frame = %d cycle @ %.3f GHz = %.3f us ; vec op price 73 cycle (al<=2028) ; barrier 1.04' % (FRAME_CYC, GHZ, FRAME_CYC/GHZ/1000))
print()
print('%-4s %-9s %-9s %-9s %-9s %-8s %-8s %-8s %-8s' % ('GN','vec/核','vec周期','vec us','Δus','ΔPIPEALL','Δpv','Δs32','Δmrg'))
for gn in (32,23,16,8):
    d = R[gn]; vp = d['vec']/NC
    print('%-4d %-9.1f %-9.0f %-9.2f' % (gn, vp, vp*OP, vp*OP/GHZ/1000), end='')
    if gn==32: print()
    else:
        dv=(d['vec']-b['vec'])/NC*OP/GHZ/1000
        print(' %-9.2f %-9d %-8d %-8d %-8d' % (dv, d['pall']-b['pall'], d['pv']-b['pv'], d['s32']-b['s32'], d['mrg']-b['mrg']))
print()
print('TOTAL Δ (vec@73 + (ALL+V)@1.04 + (Sort32+MrgSort)@73) —— 仅对存活档 23/16：')
for gn in (23,16):
    d=R[gn]
    dvec=(d['vec']-b['vec'])/NC*OP
    dbar=((d['pall']+d['pv'])-(b['pall']+b['pv']))/NC*BAR
    dsrt=((d['s32']+d['mrg'])-(b['s32']+b['mrg']))/NC*OP
    tot=dvec+dbar+dsrt
    print('  GN=%-2d  Δvec=%8.0f  Δbar=%6.0f  Δsort=%7.0f  合计=%8.0f cycle = %6.2f us = %5.2f%% of frame'
          % (gn, dvec, dbar, dsrt, tot, tot/GHZ/1000, -tot/FRAME_CYC*100))
    print('        → c4 418.653 us ⇒ %.1f us (预期[UNVERIFIED])' % (418.653 + tot/GHZ/1000))
print()
# 两段分解 vec = a*m + b*cells
bb=(R[32]['vec']-R[16]['vec'])/(R[32]['cells']-R[16]['cells'])
a=(R[32]['vec']-bb*R[32]['cells'])/M
print('分解 vec = %.3f*m + %.3f*cells   (拟合自 GN=32 & GN=16)' % (a,bb))
for gn in (32,23,16):
    d=R[gn]; pred=a*M+bb*d['cells']
    print('  GN=%-2d 预测 %8.0f  实测 %8d  误差 %+6.1f%%  (每查询 %.2f op, 每格 %.2f op, 每查询摊格 %.2f)'
          % (gn, pred, d['vec'], (d['vec']-pred)/pred*100, d['vec']/M, bb, bb*d['cells']/M))
print()
# 族上限: cells -> 0
ceil_vec = a*M
save = (b['vec']-ceil_vec)/NC*OP
print('族上限 (cells→0, 即无限粗化): vec→%.0f, 每核省 %.0f op, 每核省 %.0f cycle = %.1f us = %.2f%% of frame'
      % (ceil_vec, (b['vec']-ceil_vec)/NC, save, save/GHZ/1000, save/FRAME_CYC*100))
print('  4x 已吃到的比例 = %.0f%% (vec 口径)' % (100*(b['vec']-R[16]['vec'])/(b['vec']-ceil_vec)))
print('预登记命中线 40 us ⇒ 需每核省 %.0f cycle = %.0f op = vec 的 %.0f%% (族上限 %.0f cycle = 预登记线的 %.0f%%)'
      % (40*GHZ*1000, 40*GHZ*1000/OP, 40*GHZ*1000/OP/(b['vec']/NC)*100, save, save/(40*GHZ*1000)*100))
print()
print('op 价律自检: al=%d ⇒ max(73, 0.036*al) = %.1f (仍在 73 平段)' % (960, max(73, 0.036*960)))
print('al64 上界: GN=32 %d / GN=23 %d / GN=16 %d / GN=8 %d   (nmax=1024, pcap=4096)' % (320, 512, 960, 1088))
print()
print('per-query op: %s' % ' '.join('GN=%d:%.2f' % (gn, R[gn]['vec']/M) for gn in (32,23,16)))
print('per-cell  op: %s' % ' '.join('GN=%d:%.2f' % (gn, R[gn]['vec']/R[gn]['cells']) for gn in (32,23,16)))
print('mpairs/次 mrg : %s' % ' '.join('GN=%d:%.0f' % (gn, R[gn]['mpairs']/R[gn]['mrg']) for gn in (32,23,16)))
print('al64均/real均 : %s' % ' '.join('GN=%d:%.0f/%.0f' % (gn, R[gn]['real']/R[gn]['cells'], R[gn]['real']/R[gn]['cells']) for gn in (32,23,16)))
