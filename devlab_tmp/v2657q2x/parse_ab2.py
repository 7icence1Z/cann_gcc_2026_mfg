import io
import re
import statistics

txt = io.open('devlab_tmp/ab2657b.log', encoding='utf-8').read().splitlines()
rows = []
cur = None
pairno = None
log = []
for ln in txt:
    if ln.startswith('--- '):
        log.append(ln)
    elif ln.startswith('### '):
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

# group into pairs of consecutive rows (same unit)
byunit = {}
i = 0
while i < len(rows):
    a = rows[i]
    b = rows[i + 1]
    assert a['unit'] == b['unit'], (a, b)
    u = a['unit']
    base = a if a['tag'] == 'p1v2648wb' else b
    new = b if base is a else a
    byunit.setdefault(u, []).append((base['median'], new['median'], base['min'], new['min'],
                                     base['mm'], new['mm']))
    i += 2

for u in ('c6', 'c4', 'c3'):
    pairs = byunit[u]
    print('=== %s  (%d pairs, reps=7 each) ===' % (u, len(pairs)))
    ds = []
    for k, (bm, nm, bn, nn, bmm, nmm) in enumerate(pairs):
        d = (nm - bm) / bm * 100.0
        ds.append(d)
        print('  pair%d base_med=%.2f new_med=%.2f  %+.2f%%   | base_min=%.2f new_min=%.2f %+.2f%%  mm %s/%s'
              % (k + 1, bm, nm, d, bn, nn, (nn - bn) / bn * 100.0, bmm, nmm))
    print('  median-of-medians: base=%.2f new=%.2f  %+.2f%%'
          % (statistics.median([p[0] for p in pairs]), statistics.median([p[1] for p in pairs]),
             (statistics.median([p[1] for p in pairs]) - statistics.median([p[0] for p in pairs]))
             / statistics.median([p[0] for p in pairs]) * 100.0))
    print('  per-pair delta: median=%+.2f%% mean=%+.2f%% min=%+.2f%% max=%+.2f%%  negatives=%d/%d'
          % (statistics.median(ds), statistics.fmean(ds), min(ds), max(ds),
             sum(1 for d in ds if d < 0), len(ds)))
    dm = [(p[3] - p[2]) / p[2] * 100.0 for p in pairs]
    print('  per-pair delta(min-of-7): median=%+.2f%% mean=%+.2f%% negatives=%d/%d'
          % (statistics.median(dm), statistics.fmean(dm), sum(1 for d in dm if d < 0), len(dm)))
    print()
