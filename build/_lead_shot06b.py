# -*- coding: utf-8 -*-
"""修正列号后的读数结构分析：case2 是第 5 列（index 4）。"""
import re

rows = [l.split('\t') for l in open('build/shotlog.tsv', encoding='utf-8',
                                    newline='').read().split('\n') if l.strip()]
print('行数 =', len(rows) - 1)
print('\n--- 最后 6 行原文 ---')
for r in rows[-6:]:
    print(r)

prec = {}
for r in rows[1:]:
    var, c2 = r[1], r[4]
    m = re.search(r'prec=([0-9.]+)', c2)
    if not m:
        continue
    v = float(m.group(1))
    prec.setdefault(var, []).append((v, r[1], r[0]))

by_val = {}
for var, vs in prec.items():
    for v, _, _ in vs:
        by_val.setdefault(round(v, 12), []).append(var)

vals = sorted(by_val)
tot = sum(len(v) for v in by_val.values())
print('\n有 case2 读数的包数 =', len(prec), ' 读数总数 =', tot,
      ' 不同读数 =', len(vals))

print('\n重复组（同一数值 >=2 个包）:')
ndup = 0
for v in vals:
    vs = by_val[v]
    if len(vs) >= 2:
        ndup += 1
        print('  %-12r x%d  %s' % (v, len(vs), vs))
print('重复组个数 =', ndup)

print('\n全部读数（降序）:')
for v in sorted(vals, reverse=True):
    print('  %-12r x%-2d  %s' % (v, len(by_val[v]), by_val[v]))

print('\n读数 *160 的整数性（判分网格检验）:')
for v in sorted(vals, reverse=True):
    k = v * 160
    print('  %-12r *160 = %.6f %s' % (v, k, 'OK' if abs(k - round(k)) < 1e-6 else '<-- 非整数'))
