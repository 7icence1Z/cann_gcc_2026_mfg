# -*- coding: utf-8 -*-
"""FEASIBLE.md 的算术复核。任何一个数对不上就不许引用。"""
BW   = 392e9      # B/s  910B4 HBM2e 峰值
F    = 1.803e9    # Hz   判题机主频
OP   = 73.0       # cycle/op  OPLAW §2.1 地板
LN15 = 0.405465

def score(t, tb):
    if t <= tb: return 100.0
    import math
    return min(100.0, max(0.0, 100.0/(1.0 + math.log(t/tb)/LN15)))

def t0(B): return 3.466 + 0.0812*B          # µs, 我们的入口地板

# cell: (k, D, B_c, tbest, our_us, m)
C = {
 'c1': (32, 3, 20, 5.130,   8.850,   75),
 'c2': (32, 2, 20, 4.527,   7.240,   20),
 'c3': (64, 2, 40, 32.367, 69.754, 1280),
 'c4': (64, 2, 40, 85.356, 584.988, 25757),
 'c5': (64, 3, 40, 67.390, 266.638, 5100),
 'c6': (16, 2, 40, 38.860, 385.774, 6000),
 'c7': (32, 3, 20, 5.197,   8.983,   75),
 'c8': (32, 2, 20, 4.660,   7.297,   20),
}
NOP = 7

print('== 每条查询的边际代价 c_q (ns) 与可行性线 M* ==')
print('%-4s %4s %4s %4s %10s %10s %10s' % ('格','k','B','n_op','c_q(ns)','tbest µs','M*'))
Mstar = {}
for c,(k,D,B,tb,our,m) in C.items():
    cq = k*16/BW*1e9 + (OP*NOP/F)/B*1e9
    Ms = tb*1e-6/(cq*1e-9)
    Mstar[c] = Ms
    print('%-4s %4d %4d %4d %10.1f %10.3f %10.0f' % (c,k,B,NOP,cq,tb,Ms))

print('\n== µs 四格：T(B) = t0(B) + (m/B)*7*73/F 的行星极小 ==')
import math
for c in ('c1','c7','c2','c8'):
    k,D,B,tb,our,m = C[c]
    per = OP*NOP/F*1e6     # µs per query（单核）
    Bopt = math.sqrt(m*per/0.0812)
    Tmin = t0(Bopt) + m/Bopt*per
    print('%-3s m=%-3d B*=%.1f  T_min=%.3f µs  tbest=%.3f  差=%+.3f  分 %.1f→%.1f'
          % (c,m,Bopt,Tmin,tb,Tmin-tb,score(our,tb),score(Tmin,tb)))

print('\n== c4/c6 的可行性判读：m 取不同值时 T_floor ==')
for c in ('c4','c6'):
    k,D,B,tb,our,_ = C[c]
    cq = k*16/BW + (OP*NOP/F)/B
    for m in (9800, 12000, 25757, 32768) if c=='c4' else (3000, 5022, 6000, 8192):
        T = m*cq*1e6
        print('%-3s m=%-6d T_floor=%8.1f µs   tbest=%7.3f   %s'
              % (c,m,T,tb,'可行' if T<=tb else '不可行 (×%.2f)'%(T/tb)))
    print()

print('== 均分帐：现在 vs 「地板可达」 ==')
goal = {'c1':6.09,'c2':5.28,'c3':20.0,'c4':250.0,'c5':60.0,'c6':90.0,'c7':6.09,'c8':5.28}
sn = sg = 0.0
for c,(k,D,B,tb,our,m) in C.items():
    a, b = score(our,tb), score(goal[c],tb)
    sn += a; sg += b
    print('%-3s 现在 %7.3f µs → %5.2f 分   地板 %7.2f µs → %5.2f 分   Δ %+5.2f'
          % (c,our,a,goal[c],b,b-a))
print('\n均分 %.3f → %.3f  (Δ %+.2f)' % (sn/8, sg/8, (sg-sn)/8))
