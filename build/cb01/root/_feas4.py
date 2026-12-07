# -*- coding: utf-8 -*-
"""FEASIBLE.md §5 最终版账：用【实测】逐格机身 + 已知可删项，不再用 73-cycle 地板价冒充机身。"""
import math
LN15 = 0.405465
def sc(t, tb):
    if t <= tb: return 100.0
    return min(100.0, max(0.0, 100.0/(1.0 + math.log(t/tb)/LN15)))
def t0(B): return 3.466 + 0.0812*B

PREP = 1.381      # µs, FACTS §22 实测（造表/点 DMA/解交错）
# 实测机身（_feas3.py 反解，µs/查询）
BODY = {'c1':0.9400,'c2':2.1500,'c7':0.9733,'c8':2.2070}
BOPT = {'c1':20,'c2':20,'c7':20,'c8':20}

print('== µs 四格：真实下界 = t0(B*) + PREP + 机身（三者都不可再假设为 0）==')
print('%-3s %8s %8s %8s %8s %8s' % ('格','现在µs','真实下界','现在分','下界分','Δ单格'))
tot_now = tot_lb = 0.0
for c in ('c1','c2','c7','c8'):
    tb = {'c1':5.130,'c2':4.527,'c7':5.197,'c8':4.660}[c]
    now = {'c1':8.850,'c2':7.240,'c7':8.983,'c8':7.297}[c]
    lb = t0(BOPT[c]) + PREP + BODY[c]
    tot_now += sc(now,tb); tot_lb += sc(lb,tb)
    print('%-3s %8.3f %8.3f %8.2f %8.2f %+8.2f' % (c,now,lb,sc(now,tb),sc(lb,tb),sc(lb,tb)-sc(now,tb)))
print('  ⇒ µs 四格下界本身还有 %.1f%% 是 t0（派发税），%.1f%% 是 PREP，%.1f%% 是机身'
      % (100*t0(20)/ (t0(20)+PREP+0.94), 100*PREP/(t0(20)+PREP+0.94), 100*0.94/(t0(20)+PREP+0.94)))

print('\n== ms 四格：取 I/O+op 地板（_feas.py 的 M* 模型），并给一个"现实"档 ==')
ms = [
 # 格    tb      now      floor  realistic(算法换族后保守)
 ('c3', 32.367,  69.754,  12.4,  45.0),
 ('c4', 85.356, 584.988, 249.8, 249.8),
 ('c5', 67.390, 266.638,  49.5, 100.0),
 ('c6', 38.860, 385.774,  63.4, 150.0),
]
for c,tb,now,fl,re in ms:
    print('%-3s 现在 %8.3f µs %6.2f 分 | 地板 %7.2f µs %6.2f 分 | 现实 %7.2f µs %6.2f 分'
          % (c,now,sc(now,tb),fl,sc(fl,tb),re,sc(re,tb)))

print('\n== 均分 ==')
n2 = sum(sc(v[1],v[0]) for v in [('','',0,0)][:0]) # noop
now_all = [('c1',5.130,8.850),('c2',4.527,7.240),('c3',32.367,69.754),('c4',85.356,584.988),
           ('c5',67.390,266.638),('c6',38.860,385.774),('c7',5.197,8.983),('c8',4.660,7.297)]
base = sum(sc(t,tb) for _,tb,t in now_all)/8
lbv  = {'c1':t0(20)+PREP+BODY['c1'],'c2':t0(20)+PREP+BODY['c2'],
        'c7':t0(20)+PREP+BODY['c7'],'c8':t0(20)+PREP+BODY['c8'],
        'c3':12.4,'c4':249.8,'c5':49.5,'c6':63.4}
fl = sum(sc(lbv[c],tb) for c,tb,_ in now_all)/8
re_v = dict(lbv); re_v.update({'c3':45.0,'c4':249.8,'c5':100.0,'c6':150.0})
rl = sum(sc(re_v[c],tb) for c,tb,_ in now_all)/8
print('基线 %.3f | 所有 8 格同时打到"真实下界" → %.3f (Δ %+.2f) | 保守现实 → %.3f (Δ %+.2f)'
      % (base, fl, fl-base, rl, rl-base))
