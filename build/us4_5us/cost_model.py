# -*- coding: utf-8 -*-
"""
us4 5.8us 可达性成本模型（只读源码/既有审计，不含任何实测）

锚点：
  t0(1)=3.547, t0(20)=5.090  =>  t0(B)=3.547+0.0812105*(B-1)   [MODEL，B<=20]
  prep(D=3)=1.020 = 0.888 三路解交错 + 0.132 点DMA/造表          [v2135 §0-4 的薄路口径]
  prep(D=2)=0.810 = 0.680 两路解交错 + 0.130 点DMA/造表          [MODEL，v2132 的 0.68 + 0.13]
  v2136 判题：c1/c2/c7/c8 = 6.93 / 7.18 / 7.16 / 7.01
  c1/c7: m=75, B=19；c2/c8: 两个口径
     A) m=28（host 注释 L218）=> B=14, nq=2
     B) m=160（devlab fixture）=> B=20, nq=8
  掩码扫描：15.5 cycle/32bit 字（AGENTS §0.7-5 的上界价）
  峰值向量：64 lane/cycle（FACTS §17.1），1.8 GHz
"""
import math

T0_1, T0_20 = 3.547, 5.090
SLOPE = (T0_20 - T0_1) / 19.0
FREQ = 1800.0  # MHz
C_MASK_WORD = 15.5

CELLS = [
    # name, m, prep, measured
    ("c1", 75, 1.020, 6.93),
    ("c2(A)", 28, 0.810, 7.18),
    ("c7", 75, 1.020, 7.16),
    ("c8(A)", 28, 0.810, 7.01),
    ("c2(B)", 160, 0.810, 7.18),
    ("c8(B)", 160, 0.810, 7.01),
]


def t0(B):
    return T0_1 + SLOPE * (B - 1)


def host_B(m):
    cap = min(20, (m + 1) // 2)
    nq0 = math.ceil(m / cap)
    return math.ceil(m / nq0)


info = {}
print("== t0(B) ==")
print("  ".join(f"B={b}:{t0(b):.3f}" for b in (1, 4, 8, 12, 13, 14, 15, 16, 18, 19, 20)))
print()

print("== beta 反解 ==")
for name, m, prep, meas in CELLS:
    B = host_B(m)
    nq = math.ceil(m / B)
    beta = (meas - t0(B) - prep) / nq
    info[name] = (m, prep, meas, B, nq, beta)
    print(f"{name:6s} m={m:3d} hostB={B:2d} nq={nq:2d} prep={prep:.3f} "
          f"beta=({meas}-{t0(B):.3f}-{prep:.3f})/{nq}={beta:.4f}")
print()

print("== B* 与最优 B ==")
for name, (m, prep, meas, B, nq, beta) in info.items():
    bs = math.sqrt(beta * m / SLOPE)
    best = min(range(4, 21), key=lambda b: t0(b) + prep + math.ceil(m / b) * beta)
    bt = t0(best) + prep + math.ceil(m / best) * beta
    print(f"{name:6s} B*={bs:5.2f} hostB={B:2d} 最优B={best:2d} 预测{bt:.3f} (实测{meas:.3f}, 省{meas-bt:.3f})")
print()

print("== 5.8 预算表 ==")
for name, (m, prep, meas, B0, nq0, beta) in info.items():
    print(f"-- {name} (m={m}, prep={prep:.3f}, beta={beta:.4f})")
    print("   B   t0+prep   预算    nq   要求beta   倍数")
    for b in (20, 19, 18, 16, 15, 14, 13, 12, 8, 4):
        if b > 40:
            continue
        nq = math.ceil(m / b)
        base = t0(b) + prep
        budget = 5.8 - base
        req = budget / nq
        ratio = beta / req if req > 0 else float("inf")
        print(f"  {b:2d}  {base:6.3f}  {budget:6.3f}  {nq:3d}  {req:9.4f}  {ratio:5.1f}x")
    print()

print("== 单奇迹上界（每个格子取“该事件 + 最优 B”；均 >=5.8）==")
print("prep=0：连点 DMA/造表都不要；deint=0：只免解交错、保留 0.132；mask=0：在最优 B 上扣掉整块掩码扫描")
for name, (m, prep, meas, B0, nq0, beta) in info.items():
    def best_total(p):
        return min((t0(b) + p + math.ceil(m / b) * beta, b) for b in range(4, 21))

    z_prep = best_total(0.0)
    z_deint = best_total(0.132 if prep > 0.5 else 0.130)
    best = min(range(4, 21), key=lambda b: t0(b) + prep + math.ceil(m / b) * beta)
    mask_per_q = (C_MASK_WORD * (421.0 / 32.0)) / FREQ
    z_mask = t0(best) + prep + math.ceil(m / best) * (beta - mask_per_q)
    print(f"{name:6s} prep=0 -> {z_prep[0]:.3f} (B={z_prep[1]:2d}) | "
          f"deint=0 -> {z_deint[0]:.3f} (B={z_deint[1]:2d}) | "
          f"mask=0 -> {z_mask:.3f} (B={best:2d})")
print()

print("== 掩码总量（每核，n=421，与 B 无关）==")
for name, (m, prep, meas, B0, nq0, beta) in info.items():
    words = nq0 * (421.0 / 32.0)
    print(f"{name:6s} words={words:6.1f} 总价={words*C_MASK_WORD/FREQ:.3f}us "
          f"每查询={words*C_MASK_WORD/FREQ/nq0:.4f}us 占beta {words*C_MASK_WORD/FREQ/nq0/beta*100:5.1f}%")
print()

print("== c1 向量 lane（D=3，一批 4 查询）==")
lanes = 3 * 4 * 448 + 5 * 2048 + 2048 + (4 * 448 + 4 * 421) + 4 * 32 * 2
print(f"lanes={lanes} @64/cycle = {lanes/64/FREQ:.3f}us")
