# -*- coding: utf-8 -*-
"""用【实测机身】重算 blockDim 扫描。机身必须逐格反解，不许跨格借用。"""
import math
LN15 = 0.405465
def sc(t, tb):
    if t <= tb: return 100.0
    return min(100.0, max(0.0, 100.0/(1.0 + math.log(t/tb)/LN15)))
def t0(B): return 3.466 + 0.0812*B

# 逐格反解机身：body = (T_meas - t0(B_now)) / ceil(m/B_now)
CELLS = {
 #        tb     T_meas  B_now  m
 'c1': (5.130,   8.850,  20,   75),
 'c2': (4.527,   7.240,  20,   20),
 'c7': (5.197,   8.983,  20,   75),
 'c8': (4.660,   7.297,  20,   20),
}
print('== 逐格反解机身（µs/查询）==')
body = {}
for c,(tb,Tm,B,m) in CELLS.items():
    q = math.ceil(m/B)
    b = (Tm - t0(B))/q
    body[c] = b
    print('%-3s m=%-3d B=%-3d 查询/核=%-2d 机身=%.4f µs/查询 = %.0f cycle/查询'
          % (c,m,B,q,b,b*1.803e3))

print('\n== 逐格 blockDim 扫描（用该格自己的机身）==')
for c,(tb,Tm,B_now,m) in CELLS.items():
    rows=[]
    for B in (1,2,4,6,8,10,12,16,20,24,28,32,40):
        q = math.ceil(m/B)
        rows.append((B, t0(B)+q*body[c], q))
    best = min(rows, key=lambda r: r[1])
    print('\n%-3s 现 B=%d T=%.3f 分 %.2f' % (c,B_now,Tm,sc(Tm,tb)))
    for B,T,q in rows:
        mark = ' ← 最优' if B==best[0] else (' ← 现状' if B==B_now else '')
        print('   B=%-3d 查询/核=%-2d T=%7.3f µs 分 %6.2f%s' % (B,q,T,sc(T,tb),mark))
    print('   最优 B=%d ⇒ T=%.3f µs，比现状好 %.3f µs = 分 +%.2f'
          % (best[0],best[1],Tm-best[1],sc(best[1],tb)-sc(Tm,tb)))
