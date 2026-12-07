# -*- coding: utf-8 -*-
"""v1031-netdel 逐格对账（同刻 tbest，逐格 µs 比，不比分数漂移）。"""
import math, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

L15 = math.log(1.5)
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]

SHOTS = {
    'v940-c2vec (banked #7)': [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297],
    'v1031-netdel          ': [10.797, 7.263, 191.404, 593.142, 265.675, 625.252, 10.957, 7.743],
}


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)


print('%-24s %s' % ('', ' '.join('%9s' % ('c%d' % (i + 1)) for i in range(8))))
for name, us in SHOTS.items():
    sc = [score(u, tb) for u, tb in zip(us, TB)]
    print('%-24s %s  | mean %6.3f' % (name, ' '.join('%9.3f' % s for s in sc), sum(sc) / 8))

base = SHOTS['v940-c2vec (banked #7)']
new = SHOTS['v1031-netdel          ']
print()
print('%-4s %10s %10s %10s %9s %9s %9s' % ('cell', 'v940 us', 'v1031 us', 'delta us', 'delta %', 'tb', 't/tb'))
tot = 0.0
for i in range(8):
    b, n, tb = base[i], new[i], TB[i]
    d = n - b
    pct = 100.0 * d / b
    sc_b, sc_n = score(b, tb), score(n, tb)
    tot += sc_n - sc_b
    print('c%-3d %10.3f %10.3f %+10.3f %+8.2f%% %9.3f %9.3f   score %6.3f -> %6.3f  (%+6.3f)'
          % (i + 1, b, n, d, pct, tb, n / tb, sc_b, sc_n, sc_n - sc_b))
print()
print('mean(v940) = %.3f   mean(v1031) = %.3f   net %+0.3f'
      % (sum(score(b, tb) for b, tb in zip(base, TB)) / 8,
         sum(score(n, tb) for n, tb in zip(new, TB)) / 8, tot / 8))
print()
print('--- 哪几格真的进了 RadiusGridScan（TAB/S2/S3 的宿主）---')
print('c2 走 RadiusRunSegVecF32 L1774 => TAB/S2/S3 一次都不执行 => 唯一干净对照')
for i, tag in [(0, 'c1 RadiusGridScan<,false>'), (1, 'c2 RadiusRunSegVecF32  <-- 对照'),
               (2, 'c3 RadiusGridScan<,true>  fp16'), (3, 'c4 RadiusGridScan<,false>'),
               (4, 'c5 RadiusGridScan<,true>  fp16'), (5, 'c6 RadiusGridScan<,false> NB=512'),
               (6, 'c7 RadiusGridScan<,true>  fp16'), (7, 'c8 RadiusGridScan<,true>  fp16')]:
    print('  c%d  %-34s Δ %+8.2f%%' % (i + 1, tag, 100.0 * (new[i] - base[i]) / base[i]))
