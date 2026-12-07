# -*- coding: utf-8 -*-
"""两件事：(A) 修正每查询 cycle 的摊销；(B) 检验「t0+prep 是地板」这句话。"""
import math
F, CORES = 1.803e9, 40
L1 = math.log(1.5)
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
V  = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
NM = ['c1','c2','c3','c4','c5','c6','c7','c8']
def sc(t, tb):
    r = t/tb
    return 100.0 if r <= 1 else min(100.0, 100.0/(1.0 + math.log(r)/L1))

print('='*78)
print('(A) ms 三格：每查询 cycle（按 m 总数摊销，不是按每核）')
print('='*78)
M = {'c6': 52028.0, 'c5': 5100.0}
for k in ['c6','c5']:
    i = NM.index(k)
    ours = V[i]*1e-6*F*CORES/M[k]
    best = TB[i]*1e-6*F*CORES/M[k]
    print('  %s  m=%-7.0f  我们 %7.2f cyc/查询   对手 %7.2f cyc/查询   我们/对手 = %.2f×'
          % (k, M[k], ours, best, ours/best))
i = NM.index('c6')
ours6 = V[i]*1e-6*F*CORES/M['c6']; best6 = TB[i]*1e-6*F*CORES/M['c6']
print('  ⇒ c6 的 tbest 预算 = %.1f cyc/查询，其中要装下 16 个命中的写回 ⇒ %.2f cyc/命中'
      % (best6, best6/16))

print()
print('='*78)
print('(B) 🔴 「t0(20)+prep = 6.471 µs 是地板」是否成立？')
print('='*78)
FLOOR = 6.471
print('  %-4s %10s %12s %12s %s' % ('格','tbest','我们的地板','tbest vs 地板','判决'))
for i in (0,1,6,7):
    ok = 'tbest ≥ 地板 ⇒ 地板可能真' if TB[i] >= FLOOR else '🔴 tbest < 地板 ⇒ **地板是假的**'
    print('  %-4s %10.3f %12.3f %12.3f  %s' % (NM[i], TB[i], FLOOR, TB[i]-FLOOR, ok))

print()
print('  ⇒ c2 的 tbest %.3f 比「我们进内核的函数入口」t0(20)=5.090 还快 %.3f µs'
      % (TB[1], 5.090-TB[1]))
print('  ⇒ 对手的整条机身（含 prep）必须 ≤ %.3f µs，而我们的 prep 一项就要 1.381 µs'
      % (TB[1]-5.090))

print()
print('='*78)
print('(C) 因此重算 µs 四格 1.5× 的价值（我之前判它「物理不可能」）')
print('='*78)
tot = 0.0
for i in (0,1,6,7):
    t15 = V[i]/1.5
    s0 = sc(V[i], TB[i]); s1 = sc(t15, TB[i])
    tot += (s1-s0)/8
    print('  %-3s %7.3f → %7.3f µs（tbest %6.3f）  分 %5.2f → %6.2f  ⇒ 均分 %+.3f'
          % (NM[i], V[i], t15, TB[i], s0, s1, (s1-s0)/8))
print('  ⇒ µs 四格同时 1.5× 合计 **%+.2f 均分**（此前我按假地板判成"不可能"）' % tot)

print()
print('='*78)
print('(D) 八格「到 tbest」与「到 1.5×」对照')
print('='*78)
print('  %-4s %10s %10s %12s %12s' % ('格','现值','tbest','→tbest 均分','→1.5× 均分'))
for i in range(8):
    s0 = sc(V[i], TB[i])
    gb = (100.0-s0)/8
    g15 = (sc(V[i]/1.5, TB[i])-s0)/8 if V[i]/1.5 > TB[i] else (100.0-s0)/8
    print('  %-4s %10.3f %10.3f %+12.3f %+12.3f' % (NM[i], V[i], TB[i], gb, g15))
