# -*- coding: utf-8 -*-
"""Parse an interleaved A/B log: pairs of consecutive runs per unit.

Usage: python -B devlab_tmp/parse_ab.py <log> <baseline-tag>
"""
import io
import re
import statistics
import sys

path = sys.argv[1]
base_tag = sys.argv[2]
txt = io.open(path, encoding='utf-8', errors='replace').read().splitlines()
rows = []
cur = None
for ln in txt:
    if ln.startswith('### ') and ' reps=' in ln:
        p = ln[4:].split()
        cur = {'tag': p[0], 'unit': p[1], 'mm': None, 'median': None, 'min': None}
        rows.append(cur)
    elif ln.startswith('RUN') and cur is not None:
        m = re.search(r'mismatches=(\d+)/(\d+)', ln)
        cur['mm'] = (int(m.group(1)), int(m.group(2))) if m else None
    elif ln.startswith('TIMING') and cur is not None:
        for k in ('median', 'min'):
            m = re.search(k + r'=([0-9.]+)', ln)
            if m:
                cur[k] = float(m.group(1))

ok = [r for r in rows if r['median'] is not None]
bad = [r for r in rows if r['median'] is None]
print('runs=%d parsed=%d incomplete=%d' % (len(rows), len(ok), len(bad)))
for r in bad:
    print('  INCOMPLETE', r['tag'], r['unit'], r['mm'])
mm_bad = [r for r in ok if r['mm'] is None or r['mm'][0] != 0]
print('mismatch!=0 or unreadable: %d' % len(mm_bad))
for r in mm_bad:
    print('  BADMM', r['tag'], r['unit'], r['mm'])

byunit = {}
i = 0
while i + 1 < len(ok):
    a, b = ok[i], ok[i + 1]
    if a['unit'] != b['unit'] or a['tag'] == b['tag']:
        i += 1
        continue
    base = a if a['tag'] == base_tag else b
    new = b if base is a else a
    if base is not a and base['tag'] != base_tag:
        i += 1
        continue
    byunit.setdefault(a['unit'], []).append(
        (base['median'], new['median'], base['min'], new['min'], base['mm'], new['mm']))
    i += 2

for u in sorted(byunit, key=lambda x: (len(x), x)):
    pairs = byunit[u]
    print('=== %s  (%d pairs, reps=7 each) ===' % (u, len(pairs)))
    ds = []
    for k, (bm, nm, bn, nn, bmm, nmm) in enumerate(pairs):
        d = (nm - bm) / bm * 100.0
        ds.append(d)
        print('  pair%d base_med=%.2f new_med=%.2f  %+.2f%%   | base_min=%.2f new_min=%.2f %+.2f%%  mm %s/%s'
              % (k + 1, bm, nm, d, bn, nn, (nn - bn) / bn * 100.0, bmm, nmm))
    bmed = statistics.median([p[0] for p in pairs])
    nmed = statistics.median([p[1] for p in pairs])
    print('  median-of-medians: base=%.2f new=%.2f  %+.2f%%'
          % (bmed, nmed, (nmed - bmed) / bmed * 100.0))
    print('  per-pair delta: median=%+.2f%% mean=%+.2f%% min=%+.2f%% max=%+.2f%%  negatives=%d/%d'
          % (statistics.median(ds), statistics.fmean(ds), min(ds), max(ds),
             sum(1 for d in ds if d < 0), len(ds)))
    dm = [(p[3] - p[2]) / p[2] * 100.0 for p in pairs]
    print('  per-pair delta(min-of-7): median=%+.2f%% mean=%+.2f%% negatives=%d/%d'
          % (statistics.median(dm), statistics.fmean(dm), sum(1 for d in dm if d < 0), len(dm)))
    print()
