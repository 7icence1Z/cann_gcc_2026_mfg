# -*- coding: utf-8 -*-
# §5 表格重算：以实测 (body=1109 -> t=8.850 µs) 为锚，只算差分，避免模型绝对误差
import math
LN15 = math.log(1.5)
F = 1.803e9
def score(t, tb): return 100.0/(1.0 + math.log(t/tb)/LN15)

TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
T0  = {'c1': 8.850, 'c2': 7.240, 'c7': 8.983, 'c8': 7.297}
BODY= {'c1': 1109, 'c2': 1533, 'c7': 1169, 'c8': 1636}
NQ  = {'c1': 4, 'c2': 1, 'c7': 4, 'c8': 1}

def t_anchor(cell, body):
    return T0[cell] - NQ[cell]*(BODY[cell]-body)/F*1e6

print('=== 锚定差分（B 不变，B=20/20/20/20）===')
rows = [('现状', 1109), ('qyplane −183', 926), ('qyplane+X可删 −217', 892), ('X 全删 −165', 944),
        ('+QT 理想', 487), ('lead 109.5', 109.5)]
for tag, body in rows:
    t = t_anchor('c1', body); s = score(t, TB['c1'])
    print('c1 body=%7.1f t=%.4f score=%.2f 单格%+.2f 均分%+.3f  (%s)'
          % (body, t, s, s-score(8.850,5.130), (s-score(8.850,5.130))/8, tag))

print('\n=== B 重标定（t0=3.466+0.0812B, prep=1.381, 校准量 = 8.850-模型(20,1109) ）===')
def model(body, B, m=75):
    nq = math.ceil(m/B)
    return 3.466 + 0.0812*B + 1.381 + nq*body/F*1e6
calib = 8.850 - model(1109, 20)
for body in (1109, 926, 892, 487, 109.5):
    best = min(((B, model(body,B)) for B in range(6,41)), key=lambda x: x[1])
    t = best[1] + calib; s = score(t, TB['c1'])
    print('body=%7.1f B*=%2d t=%.3f(校准后) score=%.2f 单格%+.2f 均分%+.3f'
          % (body, best[0], t, s, s-score(8.850,5.130), (s-score(8.850,5.130))/8))
print('calib=%.4f µs' % calib)

print('\n=== c2/c8 rowOK 扩 seg（砍 708，B 不变）===')
for cell, cut in (('c2',708), ('c8',708)):
    body = BODY[cell]-cut; t = t_anchor(cell, body)
    s0 = score(T0[cell], TB[cell]); s1 = score(t, TB[cell])
    print('%s body %d->%d t %.3f->%.3f score %.2f->%.2f 单格%+.2f 均分%+.3f'
          % (cell, BODY[cell], body, T0[cell], t, s0, s1, s1-s0, (s1-s0)/8))

print('\n=== 门槛复算 ===')
for cell in ('c1','c2','c7','c8'):
    s0 = score(T0[cell], TB[cell]); tg = s0+4.0
    r = math.exp((100.0/tg - 1.0)*LN15); t_new = r*TB[cell]
    print('%s %.2f->%.2f Δt=%.3f µs 每查询%.0f cycle（机身%.0f 的 %.0f%%）'
          % (cell, s0, tg, T0[cell]-t_new, (T0[cell]-t_new)*1e-6*F/NQ[cell], BODY[cell],
             100*(T0[cell]-t_new)*1e-6*F/NQ[cell]/BODY[cell]))
