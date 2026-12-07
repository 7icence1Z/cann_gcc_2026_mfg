# -*- coding: utf-8 -*-
"""fast-small2 / mine3: 逐日逐格 + 阶跃（真机制）检测 + 陷阱标记。"""
import io, json, os, re, statistics as st
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'fast-small2')
rows = json.load(io.open(os.path.join(OUT, 'rows2.json'), encoding='utf-8'))
LOG = []
def P(*a): LOG.append(' '.join(str(x) for x in a))

def ok(r, c):
    return (r['t'][c] is not None and r['st'][c] == 'Pass'
            and (r['prec'][c] or 0) >= 0.999)

# ---------- 逐日 ----------
P('### 逐日逐格：min(valid) / 该日中线  [var@min]')
day = defaultdict(list)
for r in rows:
    day[r['ts'][:10]].append(r)
for d in sorted(day):
    rs = day[d]
    parts = []
    for c in range(8):
        v = [(r['t'][c], r['var']) for r in rs if ok(r, c)]
        if v:
            mn = min(v)
            med = st.median([x[0] for x in v])
            parts.append('c%d %8.3f/%8.3f %-14s' % (c + 1, mn[0], med, mn[1][:14]))
        else:
            parts.append('c%d %8s/%8s' % (c + 1, '-', '-'))
    P('%s (%2d发) %s' % (d, len(rs), ' | '.join(parts)))

# ---------- 阶跃：与"前一个有效读数"比 ----------
P('\n### 单格阶跃（相对前一个有效读数；只列改善 ≥15% 的）')
for c in range(8):
    vs = [(r['ts'], r['var'], r['t'][c], r['sid']) for r in rows if ok(r, c)]
    vs.sort()
    steps = []
    for k in range(1, len(vs)):
        a, b = vs[k - 1], vs[k]
        if a[2] <= 0:
            continue
        d = b[2] / a[2] - 1
        if d <= -0.15:
            steps.append((d, b, a))
    steps.sort()
    P('\n-- c%d 改善段 %d 条（top 12）' % (c + 1, len(steps)))
    for d, b, a in steps[:12]:
        P('   %s %-24s %9.3f  <- %s %9.3f  (%+.1f%%)'
          % (b[0][5:16], b[1], b[2], a[0][5:16], a[2], d * 100))

# ---------- 陷阱：单格很快但整发不 Pass ----------
P('\n### 陷阱候选：某格比邻近中位快 ≥20%，但该发不是 8/8 Pass 或该格 prec<1')
for c in range(8):
    vs = [(i, rows[i]) for i in range(len(rows)) if ok(rows[i], c)]
    for k, (i, r) in enumerate(vs):
        lo, hi = max(0, k - 5), min(len(vs), k + 6)
        nb = [rows[j]['t'][c] for j, _ in vs[lo:hi] if j != i]
        if len(nb) < 4:
            continue
        med = st.median(nb)
        if r['t'][c] < 0.8 * med:
            n_ok = sum(1 for x in range(8) if ok(r, x))
            P('   c%d %s %-24s %9.3f med=%9.3f r=%.2f  nPass=%d/8  L%d'
              % (c + 1, r['ts'][5:16], r['var'][:24], r['t'][c], med,
                 r['t'][c] / med, n_ok, r['line']))

# ---------- 四格同日最好 ----------
P('\n### 四格同日合计（只算 c1 c2 c7 c8 都有效的发）')
best = []
for r in rows:
    if all(ok(r, c) for c in (0, 1, 6, 7)):
        best.append((r['t'][0] + r['t'][1] + r['t'][6] + r['t'][7], r))
best.sort(key=lambda x: x[0])
for s, r in best[:15]:
    P('   %s %-24s sum=%8.3f  c1 %7.3f c2 %7.3f c7 %7.3f c8 %7.3f  L%d'
      % (r['ts'][5:16], r['var'][:24], s, r['t'][0], r['t'][1], r['t'][6], r['t'][7], r['line']))

io.open(os.path.join(OUT, 'mine3.log'), 'w', encoding='utf-8').write('\n'.join(LOG))
print('ok')
