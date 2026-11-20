# -*- coding: utf-8 -*-
"""Ledger table: package, case1(pass/prec/us), case2(prec/us), grid analysis."""
import io, re, collections

ls = io.open('build/shotlog.tsv', encoding='utf-8', newline='').read().rstrip('\n').split('\n')
hdr = ls[0].split('\t')
print('HEADER:', hdr, '\n')


def parse(cell):
    """return (status, prec_or_None, us_or_None)"""
    st = '-'
    for s in ('Pass', 'WA', 'TLE', 'Skipped', 'RE'):
        if cell.startswith(s):
            st = s
            break
    m = re.search(r'prec=([0-9.]+)', cell)
    prec = float(m.group(1)) if m else None
    m = re.search(r'([0-9.]+)\s*us', cell)
    us = float(m.group(1)) if m else None
    return st, prec, us


rows = []
for line in ls[1:]:
    f = line.split('\t')
    st1, p1, u1 = parse(f[3])
    st2, p2, u2 = parse(f[4])
    rows.append((f[0][5:], f[2], st1, p1, u1, st2, p2, u2))

print('%-16s %-26s %-8s %-12s %-8s %-10s %s' % ('time', 'package', 'c1', 'p1', 'c2', 'p2', 'us2'))
for r in rows[-40:]:
    print('%-16s %-26s %-8s %-12s %-8s %-10s %s' % (
        r[0][:16], r[1][:26], r[2],
        ('%.6g' % r[3]) if r[3] is not None else '-', r[5],
        ('%.6g' % r[6]) if r[6] is not None else '-',
        ('%.3f' % r[7]) if r[7] is not None else '-'))

print('\n=== case2 precision histogram (exact) ===')
c = collections.Counter(r[6] for r in rows if r[6] is not None)
for v, n in sorted(c.items()):
    print('%-14s x%d   %s' % ('%.6g' % v, n, ' x320=%.4f' % (v * 320)))

print('\n=== rows where case2 precision is a multiple of 1/320 ===')
for r in rows:
    if r[6] is None:
        continue
    x = r[6] * 320
    if abs(x - round(x)) < 1e-9:
        continue
    print('  non-320-grid: %-26s %.10g  x320=%.6f' % (r[1], r[6], x))
