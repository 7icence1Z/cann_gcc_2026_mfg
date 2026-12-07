# -*- coding: utf-8 -*-
"""Plan A 报账器：机身(cycle/查询) x blockDim -> µs -> 单格分。纯算术，无实测。

模型（与 build/cb01/root/_bd_coupled.py 同源，但把 c2/c8 的口径修好）：
    t(B) = t0(B) + prep + ceil(m/B) * body / GHZ / 1000      [µs]
    t0(B) = 3.466 + 0.0812*(B-1)                              [µs, v579/v578 两点拟合]
    GHZ   = 1.803                                             [cycle/ns]
    score = 100/(1+ln(t/tbest)/ln1.5)

为什么重写 root/_bd_coupled.py 的 c2 行：
    它写 run(20, 13032, 1.381, 4.527) => t = 5.009+1.381+13032/1803 = 13.70 µs，
    与实测 7.240 差 6.5 µs。13032 是"整格时间 x 1.803"（=7.23 µs 的全格 cycle），
    不是"每查询机身"。正确的反解（B=20、每核 1 条查询）：
        body = (7.240 - t0(20) - prep) * 1803
    所以本脚本按"实测反解"给出四格的 body 锚点，再让用户扫。
"""
import math

GHZ = 1.803
LB = math.log(1.5)
T0A, T0B = 3.466, 0.0812


def t0(B):
    return T0A + T0B * (B - 1)


def score(t, tb):
    r = t / tb
    return 100.0 / (1.0 + math.log(r) / LB)


def t_of(m, body, prep, B):
    return t0(B) + prep + math.ceil(m / B) * body / GHZ / 1000.0


CELLS = [
    # name, m, tbest, 实测 µs
    ('c1', 75, 5.130, 8.850),
    ('c2', 20, 4.527, 7.240),
    ('c7', 75, 5.197, 8.983),
    ('c8', 20, 4.660, 7.297),
]
PREP = 1.381          # v940 口径（pfl=0）
PREP_OPT = 0.790      # 上界假设（us4 的乐观行）

print('=' * 78)
print('§A  实测反解的机身锚点（prep = %.3f µs, B = 20）' % PREP)
print('=' * 78)
print('%-4s %-6s %-4s %-8s %-10s %-10s %-10s' % ('格', 'm', 'nq', '实测µs', 't0+prep', '机身µs', '机身cycle'))
ANCHOR = {}
for nm, m, tb, t in CELLS:
    fixed = t0(20) + PREP
    nq = math.ceil(m / 20)
    body = (t - fixed) * GHZ * 1000.0 / nq
    ANCHOR[nm] = body
    print('%-4s %-6d %-4d %-8.3f %-10.3f %-10.3f %-10.0f   ratio=%.3fx score=%.2f'
          % (nm, m, nq, t, fixed, t - fixed, body, t / tb, score(t, tb)))

print()
print('=' * 78)
print('§B  机身 x blockDim：µs 与单格分（prep=%.3f 实/%.3f 乐观，两栏并排）' % (PREP, PREP_OPT))
print('    c1: m=75, tbest=5.130, 实测反解机身 %.0f cycle' % ANCHOR['c1'])
print('    c2: m=20, tbest=4.527, 实测反解机身 %.0f cycle' % ANCHOR['c2'])
print('=' * 78)
BS = (20, 16, 12, 10, 8, 6, 5, 4)
BODIES = (1072, 1240, 720, 500, 300, 150)

for nm, m, tb in (('c1', 75, 5.130), ('c2', 20, 4.527)):
    print()
    print('-- %s (m=%d, tbest=%.3f) --' % (nm, m, tb))
    for prep, tag in ((PREP, 'prep=1.381'), (PREP_OPT, 'prep=0.790')):
        print('   %s        %s' % (tag, '  '.join('B=%-2d' % B for B in BS)))
        for body in BODIES:
            us = [t_of(m, body, prep, B) for B in BS]
            sc = [score(u, tb) for u in us]
            best = int(max(range(len(us)), key=lambda i: sc[i]))
            print('   机身%-6d µs  %s   best=B%-2d %.3fµs %.1f分'
                  % (body, '  '.join('%.3f' % u for u in us), BS[best], us[best], sc[best]))
            print('   机身%-6d 分  %s'
                  % (body, '  '.join('%5.1f' % s for s in sc)))

print()
print('=' * 78)
print('§C  四格报账（两端各算一遍再相减，不乘局部斜率）')
print('=' * 78)


def report(label, bodies, prep, B=20):
    tot_new = tot_old = 0.0
    rows = []
    for nm, m, tb, told in CELLS:
        body = bodies[nm]
        tnew = t_of(m, body, prep, B)
        s_old, s_new = score(told, tb), score(tnew, tb)
        tot_old += s_old
        tot_new += s_new
        rows.append((nm, told, tnew, tb, told / tb, tnew / tb, s_old, s_new, s_new - s_old))
    print()
    print('[%s]  prep=%.3f  B=%d' % (label, prep, B))
    print('%-3s %-8s %-8s %-7s %-8s %-8s %-7s %-7s %-7s'
          % ('格', '现在µs', '预期µs', 'tbest', '比现值', '比预期', '现分', '预期分', 'Δ分'))
    for r in rows:
        print('%-3s %-8.3f %-8.3f %-7.3f %-8.3f %-8.3f %-7.2f %-7.2f %+7.2f' % r)
    print('  四格合计: %.2f -> %.2f  ⇒ Δ总分 %+.2f ⇒ Δ均分 %+.3f'
          % (tot_old, tot_new, tot_new - tot_old, (tot_new - tot_old) / 8.0))
    return tot_old, tot_new


A = ANCHOR
report('现状基线（机身=实测反解，必须逐格复现实测）', A, PREP)
report('Plan A 乐观（h>=k 快路：机身-25%~-30%）',
       {'c1': 800, 'c7': 850, 'c2': 1030, 'c8': 1120}, PREP)
report('Plan A 悲观（h<k：7 条填充全落临界路径）',
       {'c1': 1150, 'c7': 1210, 'c2': 1580, 'c8': 1680}, PREP)
report('Plan A 上界（机身归零，物理不可达）',
       {'c1': 0, 'c7': 0, 'c2': 0, 'c8': 0}, PREP)
report('简报口径：机身 150 + B=10', {'c1': 150, 'c7': 150, 'c2': 150, 'c8': 150}, PREP, B=10)
report('简报口径再叠 prep=0.790 + B=6', {'c1': 150, 'c7': 150, 'c2': 200, 'c8': 200}, PREP_OPT, B=6)
report('Plan A+QT4 三层叠（c1/c7 B=20；c2/c8 B=5）',
       {'c1': 183, 'c7': 183, 'c2': 183, 'c8': 183}, PREP, B=20)
print('  注：c2/c8 那一行 B=20 时每核只 1 条查询，QT 不成立；B=5 时的正确读数见 §E 末行。')

print()
print('=' * 78)
print('§D  c1 机身的四段分解（cycle/查询；单价：依赖 op 73 = max(73, lanes*0.036) 的 op-count 侧）')
print('=' * 78)
segs = [
    ('d2 算术链 D=3：关键路径 6 条依赖 op', 6 * 73, 'Plan A 不动算术'),
    ('CompareScalar 掩码', 73, 'Plan A 不动'),
    ('GatherMask 压实 + 计数 drain + PIPE_ALL', 16, 'Plan A 删 drain、保压实'),
    ('逐命中标量取出 32 hit x ~18 cycle（含 sel2 双读）', 576, 'Plan A 全删'),
    ('qct/qfl/qy 标量搬 5 x 8.5', 43, 'Plan A 不动（另包）'),
    ('RadiusPut2 逐命中标量 GM 存', 0, 'bs/burst 已吃掉（wOK 真）'),
    ('尾槽 (-1,-1) 补写', 0, 'bs 真 ⇒ 不跑'),
]
tot = sum(x[1] for x in segs)
for nm, cyc, note in segs:
    print('  %-50s %5d cycle %5.1f%%  %s' % (nm, cyc, 100.0 * cyc / tot, note))
print('  %-50s %5d cycle' % ('合计', tot))
print('  实测反解机身 = %.0f cycle（残差 %+d = %.1f%%，落进未建模的每查询固定项）'
      % (ANCHOR['c1'], ANCHOR['c1'] - tot, 100.0 * (ANCHOR['c1'] - tot) / ANCHOR['c1']))
plan_a_opt = 6 * 73 + 73 + 16 + 43 + 3 * 73 + 26          # h>=k：o0=Duplicate、hi 复用
plan_a_pes = 6 * 73 + 73 + 16 + 43 + 7 * 73 + 26 + 92     # h<k：7 条填充全落临界
print('  Plan A 后（乐观 h>=k，填充 3 op）  = %d cycle  ⇒ 机身 %.0f->%d (%+.0f%%)'
      % (plan_a_opt, ANCHOR['c1'], plan_a_opt, 100.0 * (plan_a_opt - ANCHOR['c1']) / ANCHOR['c1']))
print('  Plan A 后（悲观 h<k，填充 7 op+2 屏障）= %d cycle  ⇒ 机身 %.0f->%d (%+.0f%%)'
      % (plan_a_pes, ANCHOR['c1'], plan_a_pes, 100.0 * (plan_a_pes - ANCHOR['c1']) / ANCHOR['c1']))

print()
print('=' * 78)
print('§E  QT（查询铺进 lane）可行性：al = ceil(nvu/64)*64，n=448 ⇒ al = %d' % (math.ceil(448 / 64) * 64))
print('    交接点 al = 2028 ⇒ T <= floor(2028/%d) = %d；收益 = 1 - 1/T（仅 op-count 侧）'
      % (448, 2028 // 448))
print('=' * 78)
for nm, m, tb, t in CELLS:
    nq = math.ceil(m / 20)
    print('  %-3s B=20 每核 %d 条查询 ⇒ QT=%d 可铺满（T <= %d）；每核查询数不足时 QT 拿不到收益'
          % (nm, nq, min(nq, 2), min(nq, 2)))
T = 4
chain_t = 6 * 73 + 73
fill_t = 3 * 73
gather_t = 26
per_q = chain_t / T + fill_t / T + 16 + gather_t
print('  QT=4 时每查询：链 %d/4=%.0f + 填充 %d/4=%.0f + 压实 16 + 扩展 %d = %.0f cycle'
      % (chain_t, chain_t / T, fill_t, fill_t / T, gather_t, per_q))
for nm, m, tb, t in CELLS[:2] + CELLS[2:]:
    pass
print()
print('  c1/c7 (m=75, B=20, 4 条/核) QT=4 单趟: t = 6.390 + %.0f/1803 = %.3f µs'
      % (per_q * 4, 6.390 + per_q * 4 / 1803))
print('  c2/c8 (m=20, B=20, 1 条/核) 无查询可铺 ⇒ QT 不可用；需先把 B 降到 5 才凑出 4 条/核：')
for B in (5, 4, 10):
    tt = t0(B) + PREP + per_q * math.ceil(20 / B) / 1803
    print('        B=%-2d 每核 %d 条 ⇒ t = %.3f µs (%.3fx, %.1f 分)'
          % (B, math.ceil(20 / B), tt, tt / 4.527, score(tt, 4.527)))
