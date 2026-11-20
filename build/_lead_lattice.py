# -*- coding: utf-8 -*-
"""校验用例 2 的判分分母：所有读数是否都落在 1/D 网格上，D 到底是多少。"""
import io
import re
from fractions import Fraction

rows = []
with io.open('build/shotlog.tsv', encoding='utf-8', newline='') as f:
    for ln in f:
        if ln.count('\t') < 3:
            continue
        c = ln.rstrip('\n').split('\t')
        m = re.search(r'prec=([0-9.]+)', c[4]) if len(c) > 4 else None
        if not m:
            continue
        rows.append((c[0].strip(), c[1].strip(), float(m.group(1))))

print('用例 2 读数条数 = %d' % len(rows))

CANDS = [160, 320, 480, 640, 960, 1280, 2400, 4800]


def fits(p, D):
    v = p * D
    return abs(v - round(v)) <= 1e-6 * D + 1e-9


for D in CANDS:
    bad = [r for r in rows if not fits(r[2], D)]
    print('D=%-5d  不合网格条数 %2d / %d' % (D, len(bad), len(rows)))

print('\n--- 每条读数能同时满足的最小 D ---')
hist = {}
for t, pkg, p in rows:
    ok = [D for D in CANDS if fits(p, D)]
    key = ok[0] if ok else None
    hist.setdefault(key, []).append((t, pkg, p))
for k in sorted(hist, key=lambda x: (x is None, x)):
    v = hist[k]
    print('最小 D=%s : %d 条' % (k, len(v)))
    if k is None or k > 320:
        for t, pkg, p in v[:12]:
            print('    %s  %-22s p=%.8f  p*320=%.4f' % (t, pkg, p, p * 320))

print('\n--- 假设 D=320 时 matched 是否整、以及 u 的下界(u>=matched/2) ---')
seen = set()
for t, pkg, p in rows:
    if pkg in seen:
        continue
    seen.add(pkg)
    if abs(p * 320 - round(p * 320)) < 1e-6 * 320:
        mt = round(p * 320)
        print('  %-24s p=%-10.6f matched=%-4d  u>=%d' % (pkg, p, mt, (mt + 1) // 2))
