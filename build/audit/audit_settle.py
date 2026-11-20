# -*- coding: utf-8 -*-
"""Audit SETTLE_1119 claims against build/shotlog.tsv."""
import io, re, collections

rows = [l.rstrip('\n') for l in io.open('build/shotlog.tsv', encoding='utf-8', newline='') if l.strip()]
hdr, body = rows[0], rows[1:]
print('rows', len(body))

c1 = collections.Counter()
prec = []
maxt = []
for r in body:
    f = r.split('\t')
    # time, variant, sid, case1, case2, note
    case1 = f[3]
    case2 = f[4]
    tag = 'Pass' if case1.startswith('Pass') else ('TLE' if 'TLE' in r else case1.split()[0] if case1.strip() else 'EMPTY')
    c1[tag] += 1
    m = re.search(r'prec=([0-9.eE-]+)', case2)
    if m:
        p = float(m.group(1))
        prec.append((p, f[0], f[1]))
    m2 = re.search(r'Pass prec=1 ([0-9.]+)us', case1)
    if m2:
        maxt.append(float(m2.group(1)))

print('case1 kinds:', dict(c1))
print('n with case2 prec =', len(prec))
prec.sort(reverse=True)
print('top5 case2:', prec[:5])
print('case1 us min/max:', min(maxt), max(maxt), 'n', len(maxt))
print('2p of top:', [(round(2*p, 5), t, v) for p, t, v in prec[:3]])
