# -*- coding: utf-8 -*-
"""复核台账里所有用例 2 读数是否都在 1/160 网格上（这是全套定量推理的地基）。"""
import io
import re
from fractions import Fraction

L = [l for l in io.open('build/shotlog.tsv', encoding='utf-8', newline='').read().split('\n')
     if l and not l.startswith('#')]
print('台账用例 2 数据行: %d' % len(L))

off = []
ons = []
for l in L:
    c = l.split('\t')
    if len(c) < 6:
        continue
    m = re.search(r'prec=([0-9.]+)', c[4])
    if not m:
        continue
    v = m.group(1)
    p = float(v)
    x160 = p * 160
    exact = abs(x160 - round(x160)) < 1e-6
    (ons if exact else off).append((p, c[0], c[1]))
    if not exact:
        # 打印作为分数的最简形式，看分母
        fr = Fraction(p).limit_denominator(20000)
        print('  OFF-GRID %-22s %-10s p=%-22r = %s (x160=%.6f)' % (c[1], c[0], p, fr, x160))

print('\n在 1/160 网格上: %d' % len(ons))
print('不在网格上   : %d' % len(off))

# 分母分布：p 作为最简分数的分母
from collections import Counter
c = Counter(Fraction(p).limit_denominator(20000).denominator for p, _, _ in ons + off)
print('\n最简分母分布 (前 12):')
for d, n in c.most_common(12):
    print('  分母 %-6d %d 条' % (d, n))

# 用 Fraction 精确判断 1/160 网格：p 必须等于 k/160
bad = []
for p, t, v in ons + off:
    if p == 1.0:
        continue
    k = round(p * 160)
    if abs(Fraction(k, 160) - Fraction(p).limit_denominator(100000)) > 1e-9:
        bad.append((p, v, t))
print('\n[严格 Fraction 判定] 不是 k/160 的: %d 条' % len(bad))
for b in bad[:10]:
    print('  ', b)

# 用例 1 是否也在网格上（应不在，两个用例分母不同）
print('\n[用例 1 自检] 非 1.0 用例 1 读数:')
for l in L:
    c = l.split('\t')
    if len(c) < 6:
        continue
    m = re.search(r'prec=([0-9.]+)', c[3])
    if not m:
        continue
    p = float(m.group(1))
    if p != 1.0:
        print('  %-20s %-10s p=%-22r x160=%.5f x4800=%.5f' % (c[1], c[0], p, p * 160, p * 4800))
