# -*- coding: utf-8 -*-
"""把【实测 m】代进 FEASIBLE.md 的可行性律，重算每格的物理地板与判决。"""
import math
LN15, F, BW = 0.405465, 1.803e9, 392e9
def sc(t, tb):
    if t <= tb: return 100.0
    return min(100.0, max(0.0, 100.0/(1.0 + math.log(t/tb)/LN15)))

TB = {'c1':5.130,'c2':4.527,'c3':32.367,'c4':85.356,'c5':67.390,'c6':38.860,'c7':5.197,'c8':4.660}
NOW= {'c1':8.850,'c2':7.240,'c3':69.754,'c4':584.988,'c5':266.638,'c6':385.774,'c7':8.983,'c8':7.297}
# 实测 m（_mk1611/_mk1612 两发之差反解；Q = m>>9 ⇒ m 取区间中点）
MQ = {'c3':3, 'c4':43, 'c5':10, 'c6':84}
M  = {c: Q*512 + 255.5 for c, Q in MQ.items()}
K  = {'c3':64, 'c4':64, 'c5':64, 'c6':16}          # ⚠ c3/c6 的 k 仍是推断
B  = {'c3':40, 'c4':40, 'c5':40, 'c6':40}

print('== 用实测 m 重算物理地板（n_op=7, 峰值带宽）==')
print('%-3s %9s %8s %10s %10s %10s %9s' % ('格','m实测','tbest','输出项µs','向量项µs','T_floor','倍数'))
for c in ('c3','c4','c5','c6'):
    out = M[c]*K[c]*16/BW*1e6
    vec = (M[c]/B[c])*(7*73)/F*1e6
    fl  = out + vec
    print('%-3s %9.0f %8.3f %10.2f %10.2f %10.2f %8.2fx'
          % (c, M[c], TB[c], out, vec, fl, fl/TB[c]))
    print('     ⇒ 现在 %.3f µs 是地板的 %.2f× ⇒ 单格分 %.2f → 地板分 %.2f'
          % (NOW[c], NOW[c]/fl, sc(NOW[c],TB[c]), sc(fl,TB[c])))

print('\n== 判决 ==')
for c in ('c3','c4','c5','c6'):
    out = M[c]*K[c]*16/BW*1e6
    vec = (M[c]/B[c])*(7*73)/F*1e6
    fl = out+vec
    ok = fl <= TB[c]
    print('%-3s T_floor=%7.2f vs tbest=%7.3f ⇒ %s%s'
          % (c, fl, TB[c], '可达' if ok else '【物理不可行】', '' if ok else '  %.2fx 高于 tbest' % (fl/TB[c])))

print('\n== 若 c3/c6 的 k 猜错，敏感度（k 只影响输出项）==')
for c in ('c3','c6'):
    for k in (4,8,16,32,64):
        out = M[c]*k*16/BW*1e6
        vec = (M[c]/40)*(7*73)/F*1e6
        print('  %s k=%-3d T_floor=%8.2f (%8.2f× tbest) 地板分 %6.2f'
              % (c,k,out+vec,(out+vec)/TB[c],sc(out+vec,TB[c])))

print('\n== 均分影响：c4/c6 若只能到地板，目标该怎么定 ==')
tot=0.0
for c in TB:
    if c in MQ:
        out = M[c]*K[c]*16/BW*1e6; vec=(M[c]/40)*(7*73)/F*1e6
        tgt = max(TB[c], out+vec)
    else:
        tgt = NOW[c]
    tot += sc(tgt, TB[c])
print('  基线 %.3f ｜ c3/c4/c5/c6 全部打到各自地板、µs 四格不动 ⇒ %.3f'
      % (sum(sc(NOW[c],TB[c]) for c in TB)/8, tot/8))
