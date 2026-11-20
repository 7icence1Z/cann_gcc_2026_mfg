# -*- coding: utf-8 -*-
import io, re

rows = [l.rstrip('\n') for l in io.open('build/shotlog.tsv', encoding='utf-8', newline='') if l.strip()]
body = rows[1:]
us = []
for r in body:
    f = r.split('\t')
    m = re.search(r'Pass prec=1 ([0-9.]+)us', f[3])
    us.append((f[0], f[1], float(m.group(1)) if m else None, f[3][:40]))

print('last 19 (11-19 batch):')
for t, v, u, c in us[-19:]:
    print(' ', t, v, u)
vals = [u for _, _, u, _ in us[-19:] if u]
print('last19 us min/max', min(vals), max(vals))
print()
print('non-Pass rows:')
for t, v, u, c in us:
    if u is None:
        print(' ', t, v, '|', c)
print()
# tail consecutive Pass
k = 0
for t, v, u, c in reversed(us):
    if u is None:
        break
    k += 1
print('tail consecutive case1 Pass =', k)
