import math

LN15 = math.log(1.5)
def sc(t, tb): return 100.0 / (1.0 + math.log(t / tb) / LN15)
def t0(B): return 3.466 + (0.0812 * B if B <= 20 else 0.0812 * 20 + 0.1486 * (B - 20))

TB   = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
MEAS = {'c1': 8.850, 'c2': 7.240, 'c7': 8.983, 'c8': 7.298}
M    = {'c1': 75, 'c2': 20, 'c7': 75, 'c8': 20}
PREP, N = 1.381, 448
DISINT = {'c1': 0.888, 'c2': 0.591, 'c7': 0.888, 'c8': 0.591}
CQ = {c: (MEAS[c] - 6.471 - DISINT[c]) / (-(-M[c] // 20)) for c in M}
CUR = {c: sc(MEAS[c], TB[c]) for c in M}

def T(c, B, prep=PREP, disint=None, cq=None):
    if disint is None: disint = DISINT[c]
    if cq is None: cq = CQ[c]
    return t0(B) + prep + disint + (-(-M[c] // B)) * cq

print('=' * 84)
print('A. 4 项模型逐格复核（每核：t0 + prep + disint 一次；每查询：cq × ceil(m/B)）')
for c in ('c1', 'c2', 'c7', 'c8'):
    print('  %-3s t0 5.090 + prep 1.381 + disint %.3f + %d x cq %.4f (%3.0f cyc) = %.3f  实测 %.3f  Δ %+.4f'
          % (c, DISINT[c], -(-M[c] // 20), CQ[c], CQ[c] * 1803, T(c, 20), MEAS[c], T(c, 20) - MEAS[c]))
print('  disint 独立定价：D=2 2x448x1.19 = %.0f cyc = %.4f µs（拟合 %.3f）'
      % (2 * 448 * 1.19, 2 * 448 * 1.19 / 1803, DISINT['c2']))
print('  每查询「解交错摊销」：c1 %.0f cyc (nq=4)、c2 %.0f cyc (nq=1) ⇒ FACTS L5711 的 0.222 µs/查询 = %.0f cyc ✓'
      % (DISINT['c1'] * 1803 / 4, DISINT['c2'] * 1803, DISINT['c1'] * 1803 / 4))

print('\n' + '=' * 84)
print('B. B* 公式校验：B* = sqrt(m*cq/beta), beta=0.0812')
for c in ('c1', 'c2', 'c7', 'c8'):
    print('  %s B* = sqrt(%d x %.4f / 0.0812) = %.1f' % (c, M[c], CQ[c], math.sqrt(M[c] * CQ[c] / 0.0812)))

print('\n' + '=' * 84)
print('C. Q-new-4：B = 10/13/16/其余，逐格 µs 与分（host 一行，零机制）')
print('%-4s %5s %7s %7s %8s %7s %9s' % ('格', 'B', 'T µs', 'Δ µs', '分', 'Δ分', 'R=ceil(m/B)'))
for c in ('c1', 'c2', 'c7', 'c8'):
    best = min(((T(c, B), B) for B in range(1, 21)))
    for B in (20, 16, 13, 10, 8, 7, 5, best[1]):
        t = T(c, B)
        print('%-4s %5d %7.3f %+7.3f %8.2f %+7.2f %9d%s'
              % (c, B, t, t - MEAS[c], sc(t, TB[c]), sc(t, TB[c]) - CUR[c], -(-M[c] // B),
                 '   <= 最优' if B == best[1] else ''))
    print()
gain = sum(max(sc(T(c, B), TB[c]) - CUR[c] for B in range(1, 21)) for c in ('c1', 'c2', 'c7', 'c8'))
print('  ⇒ 四格各取自身最优 B 的均分增量 = %+.3f' % (gain / 8))
print('  ⇒ 只动 c2/c8（cap = 8，c1/c7 保持 20）的均分增量 = %+.3f'
      % ((max(sc(T('c2', B), TB['c2']) for B in (7, 8, 10)) - CUR['c2']
          + max(sc(T('c8', B), TB['c8']) for B in (7, 8, 10)) - CUR['c8']) / 8))

print('\n' + '=' * 84)
print('D. Q-new-3：B<=7 的门到底卡在哪（c1，铁律 tbest 检验）')
print('  B=7: t0(7)+prep = %.3f + %.3f = %.3f   vs tbest %.3f' % (t0(7), PREP, t0(7) + PREP, TB['c1']))
print('  ⇒ 即使机身归零，B=7 也 %.3f µs 越界 ⇒ B=7 对 c1 不可行（与机身无关）' % (t0(7) + PREP - TB['c1']))
need = TB['c1'] - t0(7) - PREP
print('  ⇒ B=7 处留给 11 条查询的总预算 = %.3f µs ⇒ 每查询 %.4f µs = %.1f cyc' % (need, need / 11, need / 11 * 1803))
for B in (3, 5, 7, 10, 13):
    R = -(-75 // B)
    for p, tag in ((PREP, 'prep=1.381'), (0.583, 'prep=0.583')):
        al = TB['c1'] - t0(B) - p
        print('   B=%2d R=%2d %-11s 预算 %+.3f µs ⇒ cq<=%+.4f µs (%+.0f cyc) %s'
              % (B, R, tag, al, al / R, al / R * 1803, '' if al > 0 else '<== 负'))

print('\n  向量单元下界（c1, n=448, 8 op, k=32）:')
for tag, rate in (('官方峰值 1/64', 1 / 64), ('本仓紧凑循环 0.035', 0.035), ('我们有效价 0.156', 0.156)):
    cyc = 8 * N * rate
    print('    %-20s %5.1f cyc = %5.1f ns' % (tag, cyc, cyc / 1.803))
print('    目标 55 ns/查询 = %.1f cyc ; 我们实测 cq = %.0f cyc (%.0f ns)'
      % (0.055 * 1803, CQ['c1'] * 1803, CQ['c1'] * 1000))
print('    ⇒ 8 条 op 在「本仓紧凑循环」价下已 %.0f cyc > 99 cyc ⇒ 55 ns 在算术上就超了'
      % (8 * N * 0.035))

print('\n' + '=' * 84)
print('E. 三级台阶（姿势：prep→0.583 地板 / disint→0 / cq→紧凑循环 125cyc），逐格最优 B')
LAD = [('rung0 现状',                PREP, None,      None),
       ('rung1 cq→125cyc',           PREP, None,      125 / 1803),
       ('rung2 +prep→0.583',         0.583, None,     125 / 1803),
       ('rung3 +disint→0',           0.583, 0.0,      125 / 1803)]
for name, p, d0, q in LAD:
    tot = 0.0; out = []
    for c in ('c1', 'c2', 'c7', 'c8'):
        d = DISINT[c] if d0 is None else d0
        best = min(((t0(B) + p + d + (-(-M[c] // B)) * (CQ[c] if q is None else q), B)
                    for B in range(1, 21)))
        s2 = sc(best[0], TB[c]); tot += s2 - CUR[c]
        out.append('%s %.3f/B%d→%.1f' % (c, best[0], best[1], s2))
    print('  %-20s %s   均分 %+.2f' % (name, '  '.join(out), tot / 8))

print('\n' + '=' * 84)
print('F. Q-new-5：tbest 比值反解对手 B（Δcq = 同形两格 dtype 税，必须两对相等）')
d17, d28 = TB['c7'] - TB['c1'], TB['c8'] - TB['c2']
print('  c7-c1 = %.3f / c8-c2 = %.3f = %.4f' % (d17, d28, d28 / d17))
print('  %-4s %-4s %7s %9s %9s  %s' % ('R1', 'R2', 'R2/R1', 'Δcq(1v7)', 'Δcq(2v8)', '可行'))
for R1 in sorted({-(-75 // B) for B in range(1, 21)}):
    for R2 in sorted({-(-20 // B) for B in range(1, 21)}):
        if abs(R2 / R1 - d28 / d17) > 0.03: continue
        a1, a2 = d17 / R1 * 1803, d28 / R2 * 1803
        B1 = min(B for B in range(1, 21) if -(-75 // B) == R1)
        B2 = min(B for B in range(1, 21) if -(-20 // B) == R2)
        ok = []
        for P in (0.373, 0.583):
            q1 = (TB['c1'] - t0(B1) - P) / R1
            q2 = (TB['c2'] - t0(B2) - P) / R2
            ok.append('%s' % ('OK' if (q1 > 0 and q2 > 0 and q1 * 1803 >= 56 and q2 * 1803 >= 56) else 'X'))
        print('  %-4d %-4d %7.3f %9.1f %9.1f  P=0.373:%s P=0.583:%s  (B1=%d B2=%d)'
              % (R1, R2, R2 / R1, a1, a2, ok[0], ok[1], B1, B2))

print('\n  ⇒ 定解 B1=8(R=10), B2=1(R=20)；逐 P 反解：')
for P in (0.30, 0.359, 0.373, 0.40, 0.583, 0.703, 0.86):
    q1 = (TB['c1'] - t0(8) - P) / 10; q7 = (TB['c7'] - t0(8) - P) / 10
    q2 = (TB['c2'] - t0(1) - P) / 20; q8 = (TB['c8'] - t0(1) - P) / 20
    ok = all([q1 > 0, q2 > 0, q1 * 1803 >= 56, q2 * 1803 >= 56])
    print('    P=%.3f  cq: c1=%5.0f c7=%5.0f c2=%5.0f c8=%5.0f cyc  %s'
          % (P, q1 * 1803, q7 * 1803, q2 * 1803, q8 * 1803, 'OK' if ok else 'X（违反 56cyc 下界）'))
print('    ⇒ prep_opp+disint_opp 上界：c1/c7 <= %.3f µs、c2/c8 <= %.3f µs（按 cq>=56cyc）'
      % (TB['c1'] - t0(8) - 10 * 56 / 1803, TB['c2'] - t0(1) - 20 * 56 / 1803))
print('    ⇒ 我们的每核固定价 = prep %.3f + disint %.3f = %.3f µs' % (PREP, DISINT['c2'], PREP + DISINT['c2']))
print('    ⇒ 对手 c2 每核 <= %.3f ⇒ 约为我们的 1/%.1f，且 ≈ 我们的 y 预填 0.373'
      % (TB['c2'] - t0(1) - 20 * 56 / 1803, (PREP + DISINT['c2']) / (TB['c2'] - t0(1) - 20 * 56 / 1803)))

print('\n' + '=' * 84)
print('G. SetValue 单价三格交叉校准（造表 = ntab/2 次配对写）')
for nm, tab, o in (('c6 (NB=512)', 0.91, 256), ('µs 四格 (ntab=448)', 0.798, 224), ('c3 (NB=2048)', 3.64, 1024)):
    print('  %-20s %.3f µs / %4d 次 = %.3f ns/次' % (nm, tab, o, tab * 1000 / o))
print('  ⇒ 三格同值 3.556 ns/次；AGENTS §0.1 的 4.9~5.3 ns ⇒ 224 次 = %.3f µs（与 0.798 差 %+.0f%%）'
      % (224 * 5.1 / 1000, 100 * (224 * 5.1 / 1000 / 0.798 - 1)))
print('  ⇒ 单价 3.556 ns 反推 ntab：0.798 µs ⇒ ntab = %.0f（实测 448，差 %+.1f%%）'
      % (2 * 0.798 / 0.003556, 100 * (2 * 0.798 / 0.003556 / 448 - 1)))

print('\n' + '=' * 84)
print('H. 两种 prep 口径的自洽检验：把独立定价的 disint 减掉，残余 cq 必须 > 0')
print('  %-3s %-14s %7s %8s %9s %9s %s' % ('格', '口径', 'prep', '机身', 'disint', 'cq', '自洽'))
for c in ('c1', 'c2', 'c7', 'c8'):
    for tag, p in (('v940 1.381', 1.381), ('v624 1.597', 1.597)):
        body = MEAS[c] - 5.090 - p
        cq = (body - DISINT[c]) / (-(-M[c] // 20))
        print('  %-3s %-14s %7.3f %8.3f %9.3f %9.4f %s'
              % (c, tag, p, body, DISINT[c], cq, 'OK' if cq > 0 else '<== 负，口径崩'))
print('  ⇒ v624 口径下 c2 的 cq = %.4f < 0 ⇒ 机身比独立定价的解交错还小 ⇒ 该口径在 c2 上自相矛盾'
      % ((MEAS['c2'] - 5.090 - 1.597 - DISINT['c2']) / 1))
print('  ⇒ AGENTS §0.5-2 的「c2 B=8 更差」算术：用 prep=1.597、机身 %.3f 全当每查询价 ⇒ 复现' % (MEAS['c2'] - 5.090 - 1.597))
for B in (10, 8, 7):
    R = -(-20 // B)
    b624 = MEAS['c2'] - 5.090 - 1.597
    old = t0(B) + 1.597 + R * b624
    new = t0(B) + PREP + DISINT['c2'] + R * CQ['c2']
    print('    B=%2d R=%2d  旧口径(prep=1.597, 机身 %.3f 全当每查询) T=%.3f Δ=%+.3f  |  '
          '新口径(1.381 + 每核 0.591 + 每查询 %.3f) T=%.3f Δ=%+.3f'
          % (B, R, b624, old, old - MEAS['c2'], CQ['c2'], new, new - MEAS['c2']))
print('  ⇒ 旧口径复现 AGENTS §0.5-2 的「B=10 只 −0.21、B=8 +0.22 更差」（符号与幅度都对）')
print('  ⇒ 新口径在同一 B 上符号翻转：B=8 由 +%+.3f 变 %+.3f ⇒ 「v961-bd8 算术上应为负」的判决失效'
      % (t0(8) + 1.597 + 3 * (MEAS['c2'] - 5.090 - 1.597) - MEAS['c2'], T('c2', 8) - MEAS['c2']))
