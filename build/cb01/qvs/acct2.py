# -*- coding: utf-8 -*-
# qvs 第二轮账户：每查询串行尾（op 价 + GM 读 + X）四格闭合、值、门槛
# 全部 [ARITH]：本机无 NPU。价格表来源见 REPORT2 §1。
import math
F = 1.803e9          # 判题机时钟（plana1 口径 1803 MHz）
LN15 = math.log(1.5)

# ---- 价格表（本轮反解，非实测）----
OPW   = 73.0   # 宽 op（al 448..512）单价；= 448*0.163
OPN   = 15.0   # 窄 op（32 lane）单价：rowOK 写路 4 条 op 的反解
UB    = 8.5    # UB 标量访问（GetValue/SetValue）
BAR   = 1.04   # PipeBarrier<PIPE_ALL> / <PIPE_V>
GMR   = 71.0   # GM 标量读（首读取 280 会出负残差，见 REPORT2 §1.3）
HIT   = 24.0   # 逐命中：2*UB(17) + 成对读(4.3) + 标量 ALU(~3)
F2F   = 20.0   # RadiusHalf2Float 一次

CASES = {
 #  name: (al, DD, fp16, nq, ops_chain, rowvec, hitlen, ubacc, nb, meas_body, t, tbest)
 'c1': dict(al=448, DD=3, f16=0, nq=4, chain=8, rowv=4, hit=0,  ub=12, gm=3, meas=1109, t=8.850, tb=5.130),
 'c7': dict(al=448, DD=3, f16=1, nq=4, chain=8, rowv=4, hit=0,  ub=12, gm=3, meas=1169, t=8.983, tb=5.197),
 'c2': dict(al=512, DD=2, f16=0, nq=1, chain=5, rowv=0, hit=32, ub=12, gm=2, meas=1533, t=7.240, tb=4.527),
 'c8': dict(al=448, DD=2, f16=1, nq=1, chain=5, rowv=0, hit=32, ub=12, gm=2, meas=1636, t=7.297, tb=4.660),
}
print('=== §1 四格机身逐项闭合（单价：宽op %.0f / 窄op %.0f / UB %.1f / 屏障 %.2f / GM读 %.0f / 命中 %.0f）==='
      % (OPW, OPN, UB, BAR, GMR, HIT))
for k, c in CASES.items():
    chain = c['chain']*OPW
    cmp_  = OPW                     # CompareScalar
    gm_   = OPW                     # GatherMask
    rowv  = c['rowv']*OPN
    hit   = c['hit']*HIT
    scal  = c['ub']*UB
    bar   = (3 if c['nq'] > 1 else 2)*BAR
    gm    = c['gm']*GMR
    f2f   = (c['gm']*F2F) if c['f16'] else 0.0
    cast  = 71.0 if (c['f16'] and c['DD'] == 2) else 0.0
    tot   = chain+cmp_+gm_+rowv+hit+scal+bar+gm+f2f+cast
    print('%s al=%d D=%d f16=%d ：链%.0f + Cmp%.0f + GMsk%.0f + 行写%.0f + 命中%.0f + 标量%.0f + 屏障%.1f + GM读%.0f + f16%.0f + Cast%.0f = %.0f  | 测 %.0f | 差 %+.1f%%'
          % (k, c['al'], c['DD'], c['f16'], chain, cmp_, gm_, rowv, hit, scal, bar, gm, f2f, cast, tot, c['meas'], 100*(tot-c['meas'])/c['meas']))

def score(t, tb):
    return 100.0/(1.0 + math.log(t/tb)/LN15)

print('\n=== §2 现值（tbest c1 5.130 / c2 4.527 / c7 5.197 / c8 4.660）===')
for k, c in CASES.items():
    print('%s t=%.3f ratio=%.4f score=%.2f' % (k, c['t'], c['t']/c['tb'], score(c['t'], c['tb'])))

# 门槛：单格 +4.0 分（= +0.5 均分）
print('\n=== §3 单格 +4.0 分需要砍多少 cycle/查询（机身口径）===')
for k, c in CASES.items():
    s0 = score(c['t'], c['tb'])
    target = s0 + 4.0
    # 100/target = 1 + ln r / ln1.5  =>  r = exp((100/target - 1)*ln1.5)
    r = math.exp((100.0/target - 1.0)*LN15)
    t_new = r*c['tb']
    dt = c['t'] - t_new
    cyc = dt*1e-6*F/c['nq']
    print('%s score %.2f -> %.2f ：Δt = %.3f µs ⇒ 每查询砍 %.0f cycle（机身 %.0f 的 %.0f%%）'
          % (k, s0, target, dt, cyc, c['meas'], 100*cyc/c['meas']))

# c1/c7 情景
print('\n=== §4 c1 情景（t0(B=20)=5.090 µs 含块税，prep=1.381 µs）===')
T0 = {20: 5.090}
def t_of(body, B, m):
    nq = math.ceil(m/B)
    return 3.466 + 0.0812*B + 1.381 + nq*body/F*1e6
def best_B(body, m):
    best = None
    for B in range(6, 41):
        t = t_of(body, B, m)
        if best is None or t < best[1]: best = (B, t)
    return best
for body, tag in [(1109,'现状'), (1109-213+30,'qyplane'), (1109-213+30-34,'+X 可删 34'),
                  (487,'+QT 理想(T=4 只摊 8 条链 op)'), (109.5,'lead 的 109.5')]:
    B, t = best_B(body, 75)
    s = score(t, 5.130)
    print('body=%7.1f (%s) ⇒ B*=%2d, t=%.3f µs, score=%.2f, 单格 %+.2f, 均分 %+.3f'
          % (body, tag, B, t, s, s-score(8.850,5.130), (s-score(8.850,5.130))/8))

print('\n=== §5 c2/c8：删逐命中链（rowOK 扩到 seg）===')
for k in ('c2','c8'):
    c = CASES[k]
    cut = c['hit']*HIT - 4*OPN
    body = c['meas'] - cut
    t = t_of(body, 20, 20)
    s0 = score(c['t'], c['tb']); s1 = score(t, c['tb'])
    print('%s 砍 %.0f cycle/查询 ⇒ body %.0f, t=%.3f (was %.3f), score %.2f -> %.2f, 单格 %+.2f, 均分 %+.3f'
          % (k, cut, body, t, c['t'], s0, s1, s1-s0, (s1-s0)/8))
print('\n=== §6 X 的构成与占比 ===')
for k, c in CASES.items():
    X = c['ub']*UB + (3 if c['nq']>1 else 2)*BAR + c['rowv']*OPN
    print('%s X=%.1f = 标量 %.1f + 屏障 %.1f + 行写窄op %.0f ⇒ 机身 %.0f%%'
          % (k, X, c['ub']*UB, (3 if c['nq']>1 else 2)*BAR, c['rowv']*OPN, 100*X/c['meas']))
