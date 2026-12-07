# -*- coding: utf-8 -*-
"""cells 臂查询组宽 nq 的最优值：Group 的 O(n) 扫描每调一次付一次 ⇒ 每查询 ∝ 1/nq；
而候选池 used 随盒面积缩 ⇒ Exact 每查询 ∝ nq（下界 = 单点邻域 ≈ 552）。
实测锚点（c5, 266.638 us, B=40, m=5376 ⇒ 134.4 查询/核 ⇒ 3578 cycle/查询）：
    Group   = 243 cycle/查询（nq=512 时，Group=233 台账 + 残差）
    Exact   = 1610 × 0.156 cycle/lane × 10 op = 2512
"""
F = 1.803e9
GROUPS12 = 243.0          # c5：nq=512 时 Group 摊到每查询的 cycle
USED512  = 1610.0         # 实测加权 al
USEDMIN  = 552.0          # 实测小峰 = 单点邻域饱和值（不是 0！）
OPS, LANE = 10, 0.156
MEAS_C5  = 3578.0         # c5 实测 cycle/查询
MEAS_C4  = 1628.0         # c4 实测 body cycle/查询（round 11）
GROUPS4  = 46.5           # c4：nq=512 时 Group 摊到每查询
USED512_4, USEDMIN_4 = 504.0, 160.0   # c4 小峰未测，取「单点邻域」合理下限 160

def cost(nq, g512, u512, umin, ops=OPS, lane=LANE):
    u = max(umin, u512 * nq / 512.0)
    return g512 * 512.0 / nq + u * ops * lane

print('== c5（used 饱和值 552 是实测的）==')
print('%4s %8s %8s %8s %7s %9s' % ('nq', 'Group', 'used', 'Exact', '合计', '相对 512'))
best = None
for nq in (512, 384, 256, 192, 128, 96, 64):
    g = GROUPS12*512/nq; u = max(USEDMIN, USED512*nq/512.0); e = u*OPS*LANE
    t = g+e
    print('%4d %8.0f %8.0f %8.0f %7.0f %8.2fx' % (nq, g, u, e, t, MEAS_C5/t))
    if best is None or t < best[1]: best = (nq, t)
print('  ⇒ 最优 nq=%d（%0.f cycle/查询，%0.2fx）' % (best[0], best[1], MEAS_C5/best[1]))

print('\n== c4（小峰未测 ⇒ 只给区间）==')
for nq in (512, 256, 192, 128, 64):
    g = GROUPS4*512/nq; u = max(USEDMIN_4, USED512_4*nq/512.0); e = u*OPS*LANE
    print('%4d 合计 %6.0f  %5.2fx' % (nq, g+e, MEAS_C4/(g+e)))

print('\n== 均分账（nq=256，保守口径）==')
import math
LN15 = 0.405465
def sc(t, tb): return 100.0 if t <= tb else min(100.0, max(0.0, 100.0/(1.0+math.log(t/tb)/LN15)))
TB  = [5.130,4.527,32.367,85.356,67.390,38.860,5.197,4.660]
NOW = [8.850,7.240,69.754,584.988,266.638,385.774,8.983,7.297]
for nq in (256, 192, 128):
    f5 = MEAS_C5/cost(nq, GROUPS12, USED512, USEDMIN)
    f4 = MEAS_C4/cost(nq, GROUPS4, USED512_4, USEDMIN_4)
    after = list(NOW); after[3] /= f4; after[4] /= f5
    d_mean = (sum(sc(a,t) for a,t in zip(after,TB)) - sum(sc(a,t) for a,t in zip(NOW,TB)))/8.0
    print('  nq=%-3d  c4 %7.1f→%7.1f (%5.2fx) c5 %7.1f→%7.1f (%5.2fx) ⇒ 均分 +%.2f'
          % (nq, NOW[3], after[3], f4, NOW[4], after[4], f5, d_mean))
print('\n⚠️ 模型假设：used ∝ nq（盒面积 ∝ nq）且 Group 每查询 ∝ 1/nq。两条都是推断，')
print('   预登记反证：若实测 c5 只动 <3%，则 used 不随 nq 缩（饱和值高于 552）⇒ 本路关闭。')
