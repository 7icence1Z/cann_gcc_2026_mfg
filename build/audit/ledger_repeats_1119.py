# -*- coding: utf-8 -*-
"""Repeated packages in the ledger (variant = f[1]) + case2 grid check."""
import io, re, collections

ls = io.open('build/shotlog.tsv', encoding='utf-8', newline='').read().rstrip('\n').split('\n')
rows = []
for line in ls[1:]:
    f = line.split('\t')
    assert len(f) == 6, f
    m = re.search(r'prec=([0-9.]+)', f[4])
    p2 = float(m.group(1)) if m else None
    m = re.search(r'prec=([0-9.]+)', f[3])
    p1 = float(m.group(1)) if m else None
    rows.append((f[0], f[1], f[2], f[3], f[4], p1, p2))

by = collections.defaultdict(list)
for t, pkg, sid, c1, c2, p1, p2 in rows:
    by[pkg].append((t, sid, p2, c2))

print('total rows: %d   distinct packages: %d' % (len(rows), len(by)))
print('\n=== packages fired more than once ===')
any_dup = False
for pkg, lst in sorted(by.items()):
    if len(lst) > 1:
        any_dup = True
        print('\n%s  (x%d)' % (pkg, len(lst)))
        for t, sid, p2, c2 in lst:
            print('   %s  %s  %s' % (t[:16], sid[:10], c2[:40]))
if not any_dup:
    print('(none: every package was fired exactly once)')

print('\n=== case2 precision x320 (exact multiples?) ===')
bad = 0
for t, pkg, sid, c1, c2, p1, p2 in rows:
    if p2 is None:
        continue
    x = p2 * 320
    if abs(x - round(x)) > 1e-6:
        bad += 1
        print('  OFF-GRID %-26s %.12g' % (pkg, p2))
print('off-grid count:', bad)

print('\n=== case1 precisions that are not exactly 1.0 (WA rows) ===')
for t, pkg, sid, c1, c2, p1, p2 in rows:
    if p1 is not None and p1 != 1.0:
        print('  %-16s %-26s p1=%.10g  x4800=%.4f' % (t[:16], pkg, p1, p1 * 4800))
