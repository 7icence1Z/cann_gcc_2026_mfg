# -*- coding: utf-8 -*-
"""b38: 静态分区表 (Σnq == m) + 四步法分数换算。只读，不写任何包。"""
import sys, math
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

LN15 = math.log(1.5)          # 0.405465

def score(t, tbest):
    r = t / tbest
    ln = math.log(r)
    d = ln / LN15
    den = 1.0 + d
    return r, ln, d, den, 100.0 / den

def part(m, bn):
    rows = []
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        rows.append((bid, q0, q1, q1 - q0))
    return rows

def show(m, bn, tag):
    rows = part(m, bn)
    tot = sum(r[3] for r in rows)
    nq_set = sorted(set(r[3] for r in rows))
    print('---- %s : m=%d  bn=%d ----' % (tag, m, bn))
    # 压缩打印：同 nq 的连续块合并成区间
    i = 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and rows[j + 1][3] == rows[i][3]:
            j += 1
        a, b = rows[i][0], rows[j][0]
        print('  bid %-7s q0=%-3d q1=%-3d nq=%d   (%d 块)'
              % (('%d..%d' % (a, b)) if a != b else str(a), rows[i][1], rows[j][2], rows[i][3], j - i + 1))
        i = j + 1
    print('  nq 取值集合 = %s ; 每核最大 nq = %d ; Σnq = %d ; m = %d ; %s'
          % (nq_set, max(r[3] for r in rows), tot, m, 'Σnq == m  OK' if tot == m else 'Σnq != m  FAIL'))
    # 无缝性：前一块 q1 == 后一块 q0
    seam = all(rows[k][2] == rows[k + 1][1] for k in range(len(rows) - 1))
    print('  无缝（前块 q1 == 后块 q0）: %s ; 首块 q0 = %d ; 末块 q1 = %d'
          % ('OK' if seam else 'FAIL', rows[0][1], rows[-1][2]))
    return tot == m and seam

print('=' * 78)
print('A. 静态分区表（q0 = m*bid/bn, q1 = m*(bid+1)/bn，整数除法，kernel L6020-6021）')
print('=' * 78)
ok = True
ok &= show(75, 19, 'c1 现状（cap=20 -> nq0=4 -> B*=19）')
ok &= show(75, 38, 'c1 提议（cap=38/40 -> nq0=2 -> B*=38）')
ok &= show(77, 20, 'c7 现状（cap=20 -> nq0=4 -> B*=20）')
ok &= show(77, 39, 'c7 提议（cap=40 -> nq0=2 -> B*=39）')
print()
print('全部 Σnq==m 且无缝 : %s' % ('OK' if ok else 'FAIL'))

print()
print('=' * 78)
print('B. 四步法：比值 -> /0.405465 -> +1 -> 100/')
print('=' * 78)
cells = [
    ('c1', 6.890, 5.130),
    ('c7', 7.057, 5.197),
]
cand = {
    'c1': [('lead 模型: 机身 1.410->0.705, 发射 +19*0.0283', 6.890 - 0.705 + 19 * 0.0283),
           ('修正后: 发射 +19*0.363 (20->40 实测段)', 6.890 - 0.705 + 19 * 0.363),
           ('实测比外推 (v1702 c1 8.850->22.660)', 6.890 * (1.0 + (22.660 / 8.850 - 1.0) * 19 / 20))],
    'c7': [('lead 模型: 机身 1.410->0.705, 发射 +19*0.0283', 7.057 - 0.705 + 19 * 0.0283),
           ('修正后: 发射 +19*0.363 (20->40 实测段)', 7.057 - 0.705 + 19 * 0.363),
           ('实测比外推 (v1702 c7 8.983->17.640)', 7.057 * (1.0 + (17.640 / 8.983 - 1.0) * 19 / 20))],
}
for name, tb, tbest in cells:
    r, ln, d, den, sc = score(tb, tbest)
    print()
    print('%s  基线 t = %.3f us,  tbest = %.3f us' % (name, tb, tbest))
    print('    比值 = %.3f/%.3f = %.5f ; ln = %.5f ; /0.405465 = %+.5f ; +1 = %.5f ; 100/ = %.3f 分'
          % (tb, tbest, r, ln, d, den, sc))
    for tag, t in cand[name]:
        r, ln, d, den, sc2 = score(t, tbest)
        print('    候选[%s] t = %.3f' % (tag, t))
        print('      比值 = %.5f ; ln = %.5f ; /0.405465 = %+.5f ; +1 = %.5f ; 100/ = %.3f 分 ; Δ单格 = %+.3f'
              % (r, ln, d, den, sc2, sc2 - sc))

print()
print('=' * 78)
print('C. 均分影响（8 格等权）')
print('=' * 78)
tot_lead = 0.0
tot_fix = 0.0
tot_emp = 0.0
for name, tb, tbest in cells:
    s0 = score(tb, tbest)[4]
    tl = cand[name][0][1]
    tf = cand[name][1][1]
    te = cand[name][2][1]
    tot_lead += score(tl, tbest)[4] - s0
    tot_fix += score(tf, tbest)[4] - s0
    tot_emp += score(te, tbest)[4] - s0
print('lead 模型    : 单格合计 %+.3f 分 -> 均分 %+.4f' % (tot_lead, tot_lead / 8))
print('修正后(实测段): 单格合计 %+.3f 分 -> 均分 %+.4f' % (tot_fix, tot_fix / 8))
print('实测比外推    : 单格合计 %+.3f 分 -> 均分 %+.4f' % (tot_emp, tot_emp / 8))

print()
print('=' * 78)
print('D. 每块发射价：两段实测 vs 任务给的线性外推')
print('=' * 78)
print('  t0(1)=3.547  t0(20)=5.090  t0(40)=12.357  (判题机三点, AGENTS 0.5-2)')
print('  1->20  段斜率 = (5.090-3.547)/19   = %.4f us/块' % ((5.090 - 3.547) / 19))
print('  20->40 段斜率 = (12.357-5.090)/20  = %.4f us/块' % ((12.357 - 5.090) / 20))
print('  任务给的 0.0283 来自 v2498(3.350,B=1) -> v2511(3.860,B=19): (3.860-3.350)/18 = %.4f' % ((3.860 - 3.350) / 18))
print('  19 块新增在 20->40 段上的价 = 19*%.4f = %.3f us' % ((12.357 - 5.090) / 20, 19 * (12.357 - 5.090) / 20))
print('  用 0.0283 外推的价                = 19*0.0283 = %.3f us' % (19 * 0.0283))
print('  机身减半收益                      = 1.410 - 0.705 = %.3f us' % (1.410 - 0.705))
print('  => 净 = %.3f - %.3f = %+.3f us' % (0.705, 19 * (12.357 - 5.090) / 20, 0.705 - 19 * (12.357 - 5.090) / 20))

print()
print('=' * 78)
print('E. m=75 的 B 阶梯（L222/L225 的 cap 字面量 -> L239 nq0 -> L240 B* -> L245 block_dim）')
print('=' * 78)
halfm = (75 + 1) // 2
seen = {}
for lit in range(10, 41):
    cap = lit if halfm >= lit else halfm
    nq0 = (75 + cap - 1) // cap
    bs = (75 + nq0 - 1) // nq0
    cap2 = bs if (0 < bs < cap) else cap
    bn = min(40, 75, cap2)
    seen.setdefault(bn, []).append(lit)
for bn in sorted(seen):
    lits = seen[bn]
    print('  cap 字面量 %-9s -> bn=%-3d 每核 nq = ceil(75/%d) = %d'
          % (('%d..%d' % (lits[0], lits[-1])) if len(lits) > 1 else str(lits[0]), bn, bn, (75 + bn - 1) // bn))
print('  => m=75 的可达 bn 只有 %s（不是连续可调；"抬到 38" 正好是最大那一级）' % sorted(seen))

print()
print('=' * 78)
print('F. 用 v1702 判定机逐格读数插值到 bn=38（cap sweep，v940 host：bn == cap 无 bstar）')
print('=' * 78)
tab = [(20, 8.850, 8.983, 7.240, 7.297), (21, 9.360, 9.890, 7.453, 8.183),
       (24, 10.183, 10.517, 8.417, 9.830), (32, 17.680, 13.910, 12.467, 12.653),
       (40, 22.660, 17.640, 14.507, 17.004)]
print('  bn    c1      c7      c2      c8')
for r in tab:
    print('  %-4d  %-7.3f %-7.3f %-7.3f %-7.3f' % r)
c1_38 = 17.680 + (38 - 32) * (22.660 - 17.680) / (40 - 32)
c7_38 = 13.910 + (38 - 32) * (17.640 - 13.910) / (40 - 32)
print('  线性插值 bn=38: c1 %.3f (+%.3f vs bn=20 的 8.850) ; c7 %.3f (+%.3f vs 8.983)'
      % (c1_38, c1_38 - 8.850, c7_38, c7_38 - 8.983))
print('  折算到本仓基线的净额（扣掉机身减半 0.705）:')
print('    c1: %.3f + (%.3f - %.3f) - 0.705 = %.3f us' % (6.890, c1_38, 8.850, 6.890 + (c1_38 - 8.850) - 0.705))
print('    c7: %.3f + (%.3f - %.3f) - 0.705 = %.3f us' % (7.057, c7_38, 8.983, 7.057 + (c7_38 - 8.983) - 0.705))
r, ln, d, den, s1 = score(6.890 + (c1_38 - 8.850) - 0.705, 5.130)
r, ln, d, den, s7 = score(7.057 + (c7_38 - 8.983) - 0.705, 5.197)
print('    c1 分 %.3f (基线 57.888) ; c7 分 %.3f (基线 56.995) ; 均分 %+.3f'
      % (s1, s7, ((s1 - 57.888) + (s7 - 56.995)) / 8))
print()
print('G. 本仓 c1 五段账（LEDGER_1205.md L504，v2474 同窗口）: 3.860 地板 + 1.977 入口 + 1.410 机身 = 7.247')
print('   => 机身只占本格的 %.1f%%；"减半机身" 的理论上限 = 0.705 us = 本格的 %.1f%%'
      % (100 * 1.410 / 7.247, 100 * 0.705 / 7.247))
