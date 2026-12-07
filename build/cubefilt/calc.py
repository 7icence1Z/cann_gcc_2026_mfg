# -*- coding: utf-8 -*-
"""04 Radius: Cube GEMM 候选过滤器 可行性账（纯离线模型，非实测）"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

GHZ = 1.8
AIC, AIV = 20, 40
U = 2.0 ** -24

CASES = [  # name, n, m, D, cur_us, dtype
    ('c4', 15350, 7585, 2, 422.170, 'f32'),
    ('c5', 59050, 1515, 3, 196.005, 'f16'),
    ('c6', 1960, 15232, 2, 188.027, 'f32'),
    ('c3', 16540, 346, 2, 63.763, 'f16'),
]

MT, NT = 64, 256          # cube tile (>=64x64 才有 Fixpipe 带宽)
TILE = MT * NT
MMAD_NS = 149.0           # 64x64x16 / 64x256x16 = 262144 MAC，上届真机
FIX_LO, FIX_MID, FIX_HI = 51.0, 100.0, 143.0   # B/core-cycle，20 AIC
HBM_R = 650e9             # [V] GM 读
L2_BW = 3e12              # [U] 环驻 L2 时的读回带宽
CMP_LO, CMP_HI = 0.09, 0.20  # cycle/lane（44cyc/查询 实测 vs GatherMask 5 lane/cyc）
EXACT_CYC = 0.55          # cycle/candidate（6 op 链 + gather 摊）
WRITE_CYC_Q = 39.3        # cycle/查询，判题机实测（2 次标量 GM 存）
LAUNCH = 6.5              # t0(20)+prep
MIXTAX = 2.5

def us(cycles):
    return cycles / (GHZ * 1e3)   # cycle / (1.8e9/s) * 1e6 = µs

print('| case | P | Mmad 次 | cube µs | 导出 MB(4B) | fix µs lo/mid/hi |')
print('|---|---|---|---|---|---|')
rows = []
for nm, n, m, D, cur, dt in CASES:
    P = n * m
    calls = P / TILE
    cube = us(calls * MMAD_NS * 1e-9 * GHZ / AIC * 1e9 / GHZ * GHZ)  # ns -> us
    cube = calls * MMAD_NS * 1e-3 / AIC  # ns/call /20 -> us
    mb = P * 4 / 1e6
    def fix(bpc):
        return mb * 1e6 / (AIC * bpc * GHZ * 1e9) * 1e6
    rows.append((nm, n, m, D, cur, P, calls, cube, mb, fix(FIX_LO), fix(FIX_MID), fix(FIX_HI)))
    print(f'| {nm} | {P/1e6:.3f}e6 | {calls:.0f} | {cube:.1f} | {mb:.1f} | {fix(FIX_LO):.1f} / {fix(FIX_MID):.1f} / {fix(FIX_HI):.1f} |')

print()
print('| case | 现状 µs | S1 全乐观 | 比 | S2 中值 | 比 | S3 落HBM | 比 |')
print('|---|---|---|---|---|---|---|---|')
out = []
SCEN = [  # (fix B/core-cycle, read BW, cmp cycle/lane)
    (FIX_HI, L2_BW, CMP_LO),
    (FIX_MID, 1.5e12, 0.14),
    (FIX_LO, HBM_R, CMP_HI),
]
for nm, n, m, D, cur, P, calls, cube, mb, flo, fmid, fhi in rows:
    hits = m * 32
    band = 1.0 + (D / 2.0) * ((2 * D + 1) * U * 100 ** 2)   # C/r=100 ⇒ ρ≈1.003
    cand = min(hits * band, P)
    ex = us(cand * EXACT_CYC / AIV + cand * 2 * D * 0.2 / AIV)
    wr = us(m * WRITE_CYC_Q / AIV)
    div = 1.0                      # c3 受 out 环容量限制时要降到 blockDim=10
    if nm == 'c3':
        div = 0.5                  # 10 AIC / 20 AIV ⇒ 时间 ×2
    res = []
    for fbpc, rd, cmp in SCEN:
        fixus = mb * 1e6 / (AIC * fbpc * GHZ * 1e9) * 1e6
        rdus = mb * 1e6 / rd * 1e6
        cmpus = us(P * cmp / AIV)
        t = (cube + fixus + rdus + cmpus + ex + wr + LAUNCH) / div
        res.append(t)
    out.append((nm, cur, res))
    print(f'| {nm} | {cur:.0f} | {res[0]:.0f} | {cur/res[0]:.2f} | {res[1]:.0f} | {cur/res[1]:.2f} | '
          f'{res[2]:.0f} | {cur/res[2]:.2f} |')

print()
print('== ε / 放行率（保守式 4(2D+1)u(R/r)^2）==')
print('| R/r | eps/r^2 D2 | rho D2 | eps/r^2 D3 | rho D3 |')
for x in (1, 10, 25, 50, 63, 100, 300, 1000, 3000):
    e2 = 4 * 5 * U * x * x
    e3 = 4 * 7 * U * x * x
    print(f'| {x} | {e2:.2e} | {(1+e2)**1:.3f} | {e3:.2e} | {(1+e3)**1.5:.3f} |')

print()
print('== 判题密度反推 R/r（h=每查询命中数）==')
import math
for nm, n, m, D, cur in [(c[0], c[1], c[2], c[3], c[4]) for c in CASES]:
    VD = math.pi if D == 2 else 4.0 * math.pi / 3
    for h in (32, 30, 5):
        L = (n * VD / h) ** (1.0 / D)
        print(f'{nm}: h={h} -> L={L:.1f}, R/r~{L/2:.1f}', end='   ')
    print()

print()
print('== GM 环容量：out = M*K*16 B vs 20*16 KB ==')
for nm, n, m, D, cur in [(c[0], c[1], c[2], c[3], c[4]) for c in CASES]:
    ob = m * 32 * 16
    print(f'{nm}: out={ob/1e3:.0f} KB, 20x16KB=320 KB, 比={ob/320e3:.2f}, blockDim_max={int(ob/16384)}')

print()
print('== int8 导出（1 B/pair）敏感性 ==')
for nm, n, m, D, cur, P, calls, cube, mb, flo, fmid, fhi in rows:
    mb1 = mb / 4
    f1 = mb1 * 1e6 / (AIC * FIX_MID * GHZ * 1e9) * 1e6
    rd1 = mb1 * 1e6 / L2_BW * 1e6
    print(f'{nm}: 导出 {mb1:.1f} MB, fix {f1:.1f} µs, 读回(L2) {rd1:.1f} µs; 带 0.2-2.3% of P = '
          f'{P*0.002:.3g}-{P*0.023:.3g} 点')
