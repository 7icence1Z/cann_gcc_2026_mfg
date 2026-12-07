# -*- coding: utf-8 -*-
"""µs 四格的「消灭逐命中链」上界账 —— 用 v1460 实测反解出的机身，逐格算到分。
   公式：t(B) = t0(B) + prep + (m/B)·body/1.803e3   （µs，body 单位 cycle/查询）
   分数：100/(1+ln(t/tbest)/ln1.5)
"""
import math

LN15 = 0.405465
F = 1803.0
PREP = 1.381
T0 = lambda B: 3.466 + 0.0812 * B

def t_of(B, m, body_cyc):
    return T0(B) + PREP + (m / B) * body_cyc / F

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)

# 今天的 tbest
TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}

# 每格：m、B、当前实测 µs、从实测反解的机身（cycle/查询）
#   body = (t_meas - t0(B) - prep) * F / (m/B)
CASES = [
    # 格,   m,  B,  t_meas,  DD,  fp16
    ('c1', 75, 20,  9.30, 3, False),
    ('c2', 20, 20,  7.59, 2, False),
    ('c7', 75, 20,  9.81, 3, True),
    ('c8', 20, 20,  8.31, 2, True),
]

PHIT = 768.0          # 逐命中链 cycle/查询（o0 半 + o1 半，32 槽 × 24）
REPL = 292.0          # 向量替代 4 op × 73

print('=' * 92)
print('%-4s %6s %6s %9s %10s %9s %8s %8s' % ('格', 'tbest', 't_meas', '机身cyc/查', '比值', '分', 'm/B', '机身µs'))
print('=' * 92)
tot0 = 0.0
rows = []
for name, m, B, t, DD, f16 in CASES:
    body = (t - T0(B) - PREP) * F / (m / B)
    s = score(t, TB[name])
    tot0 += s
    rows.append((name, m, B, t, body, s))
    print('%-4s %6.3f %6.3f %10.0f %10.3f %9.2f %8.2f %8.3f'
          % (name, TB[name], t, body, t / TB[name], s, m / B, (m / B) * body / F))

print('-' * 92)
print('当前四格小计 %.2f  （均分贡献 %.3f）' % (tot0, tot0 / 8))

print()
print('=' * 92)
print('情形 A：逐命中链 768 → 292（只做 u0 时取折半 768→530）')
print('=' * 92)
for label, new_phit in (('u0+u1 全做', REPL), ('只做 u0（折半）', (768 + 292) / 2)):
    print()
    print('--- %s ---' % label)
    print('%-4s %10s %9s %9s %8s %9s %8s' % ('格', '新机身', '新 µs', '比值', '新分', 'Δ分', 'B*'))
    sub = 0.0
    for name, m, B, t, body, s_old in rows:
        nb = body - PHIT + new_phit
        # 扫 B 找最优
        best = None
        for Bc in range(4, 41):
            tc = t_of(Bc, m, nb)
            if best is None or tc < best[1]:
                best = (Bc, tc)
        Bs, ts = best
        s_new = score(ts, TB[name])
        d = s_new - s_old
        sub += d
        print('%-4s %10.0f %9.3f %9.3f %8.2f %+9.2f %8d' % (name, nb, ts, ts / TB[name], s_new, d, Bs))
    print('四格 Δ小计 %+0.2f  ⇒ 均分 %+0.3f' % (sub, sub / 8))

print()
print('=' * 92)
print('情形 B：机身再压一半（假设存在第二条同等量级的机制）')
print('=' * 92)
sub = 0.0
for name, m, B, t, body, s_old in rows:
    nb = body * 0.5
    best = min(((Bc, t_of(Bc, m, nb)) for Bc in range(4, 41)), key=lambda x: x[1])
    Bs, ts = best
    s_new = score(ts, TB[name])
    sub += s_new - s_old
    print('%-4s 机身 %5.0f → %5.0f  B*=%2d  t=%.3f (%.3f×)  分 %.2f → %.2f  %+0.2f'
          % (name, body, nb, Bs, ts, ts / TB[name], s_old, s_new, s_new - s_old))
print('四格 Δ小计 %+0.2f ⇒ 均分 %+0.3f' % (sub, sub / 8))

print()
print('=' * 92)
print('情形 C：地板检查 —— 机身取 0 时每格最好能到几分')
print('=' * 92)
sub = 0.0
for name, m, B, t, body, s_old in rows:
    best = min(((Bc, t_of(Bc, m, 0.0)) for Bc in range(1, 41)), key=lambda x: x[1])
    Bs, ts = best
    s_new = score(ts, TB[name])
    print('%-4s 地板 t=%.3f (%.3f×)  B*=%2d  分上限 %.2f （当前 %.2f，余量 %+0.2f）'
          % (name, ts, ts / TB[name], Bs, s_new, s_old, s_new - s_old))
