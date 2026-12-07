# -*- coding: utf-8 -*-
# [scost] 只读：从 build/shots_cache.json 抽出 c3/c4/c5/c6 的 precision / time 历史
import json, collections, sys

d = json.load(open('build/shots_cache.json', encoding='utf-8'))

rows = []
for sid, v in d.items():
    cases = v.get('cases') or []
    t = [None]*8
    p = [None]*8
    for i in range(min(8, len(cases))):
        c = cases[i]
        p[i] = c.get('prec')
        t[i] = c.get('time_us')
    rows.append((v.get('fetched',''), sid, v.get('variant',''), v.get('status',''), p, t))

rows.sort()

def frac(x):
    # 把 precision 写成最简分数
    if x is None: return '--'
    from fractions import Fraction
    f = Fraction(x).limit_denominator(2000000)
    return f"{x:.6g}={f.numerator}/{f.denominator}"

print("=== 全表：c3..c6 的 precision（只列有非 1.0 precision 的行）===")
for fet, sid, var, st, p, t in rows:
    sub = [(i+1, p[i]) for i in (2,3,4,5) if p[i] not in (None, 0.0, 1.0)]
    if sub:
        print(f"{fet[:19]} {sid} {var:26s} {st:14s} " + "  ".join(f"c{i}={frac(x)} t={t[i-1]}" for i,x in sub))

print()
print("=== c4 (idx3) 所有非 Skipped 读数 ===")
for fet, sid, var, st, p, t in rows:
    if p[3] not in (None, 0.0):
        print(f"{fet[:19]} {sid} {var:28s} {st:14s} c4 prec={frac(p[3])} t={t[3]}")

print()
print("=== c5 / c6 / c3 时间序列（Pass 行）===")
for fet, sid, var, st, p, t in rows:
    if st == 'Pass' and t[3] and t[3] > 100:
        print(f"{fet[:19]} {sid} {var:28s} c3={t[2]} c4={t[3]} c5={t[4]} c6={t[5]}")
