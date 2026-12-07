# -*- coding: utf-8 -*-
"""v1370-us4qt 在当前冻结 host 下的逐格账。
   关键：host 冻结 ⇒ B 仍是 20（c1/c7）+ 20（c2/c8）；
        L3548：al=448 ⇒ 2028/448=4.5 ⇒ T=4；al=1024 ⇒ 2028/1024=1.98 ⇒ T=2。
   QT 把可打包的 op 除以 T；CompareScalar/GatherMask 每查询一个掩码、不可打包（qvs 的反证）。
"""
import math
LN15 = 0.405465
F = 1803.0
PREP = 1.381
T0 = lambda B: 3.466 + 0.0812 * B
def score(t, tb): return 100.0 / (1.0 + math.log(t / tb) / LN15)

TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
# 格, m, B, t_meas, body实测, T, 可打包比例(其余是每查询掩码/压实，不可摊)
# 可打包比例：c1/c7 的 14 条 op 里有 7 条可打包（CompareScalar+GatherMask 7 条不可）
CASES = [
    ('c1', 75, 20,  9.30, 1360, 4, 0.50),
    ('c2', 20, 20,  7.59, 2018, 2, 0.50),
    ('c7', 75, 20,  9.81, 1605, 4, 0.50),
    ('c8', 20, 20,  8.31, 3316, 2, 0.50),
]

print('=' * 96)
print('%-4s %6s %8s %5s %8s %9s %8s %7s %8s %8s' %
      ('格','tbest','body旧','T','可摊%','body新','新µs','比值','新分','Δ分'))
print('=' * 96)
sub = 0.0
for name, m, B, t, body, T, frac in CASES:
    packable = body * frac
    fixed = body - packable
    body_new = fixed + packable / T
    t_new = T0(B) + PREP + (m / B) * body_new / F
    s_old = score(t, TB[name])
    s_new = score(t_new, TB[name])
    d = s_new - s_old
    sub += d
    print('%-4s %6.3f %8.0f %5d %7.0f%% %9.0f %8.3f %7.3f %8.2f %+8.2f'
          % (name, TB[name], body, T, frac*100, body_new, t_new, t_new/TB[name], s_new, d))

print('-' * 96)
print('四格 Δ小计 %+0.2f  ⇒ 均分 %+0.3f' % (sub, sub / 8))

print()
print('=' * 96)
print('灵敏度：可打包比例 frac 从 0.30 扫到 0.90（frac 越低越保守）')
print('=' * 96)
print('%-6s %-42s %8s %9s' % ('frac', '逐格 Δ分 (c1/c2/c7/c8)', '小计', '均分'))
for frac in (0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90):
    ds = []
    for name, m, B, t, body, T, _ in CASES:
        packable = body * frac
        body_new = (body - packable) + packable / T
        t_new = T0(B) + PREP + (m / B) * body_new / F
        ds.append(score(t_new, TB[name]) - score(t, TB[name]))
    print('%-6.2f %-42s %+8.2f %+9.3f'
          % (frac, ' / '.join('%+.2f' % d for d in ds), sum(ds), sum(ds)/8))

print()
print('=' * 96)
print('qvs 的悲观反解（c1 body ≥ 487）与 L3104（c7 → 8.133 µs）对照本表')
print('=' * 96)
for name, body_new, tb in (('c1', 487, 5.130), ('c7', 575, 5.197)):
    m, B = 75, 20
    t_new = T0(B) + PREP + (m/B) * body_new / F
    print('%-4s body %4d ⇒ t=%.3f µs (%.3f×) 分 %.2f' % (name, body_new, t_new, t_new/tb, score(t_new, tb)))
print()
print('L3104 直接给：c7 T=4 ⇒ 8.133 µs ⇒ %.2f 分' % score(8.133, 5.197))
print('L3102 直接给：c1 T=4 ⇒ 8.000 µs ⇒ %.2f 分' % score(8.000, 5.130))
print()
print('=' * 96)
print('若 c2/c8 能上 B=5, T=4（L5453 的模型读数 6.022 / 6.079）—— 需要 【新包】改 host')
print('=' * 96)
for name, tb, tmod, t_cur in (('c2', 4.527, 6.022, 7.59), ('c8', 4.660, 6.079, 8.31)):
    print('%-4s t=%.3f µs ⇒ %.3f× ⇒ 分 %.2f （当前 %.2f，Δ %+.2f）'
          % (name, tmod, tmod/tb, score(tmod, tb), score(t_cur, tb), score(tmod, tb) - score(t_cur, tb)))
