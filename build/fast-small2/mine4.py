# -*- coding: utf-8 -*-
"""fast-small2 / mine4: 终版逐格极值表（带范围哨兵 + 状态修正）+ 陷阱清单。"""
import io, json, os, re, statistics as st
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'fast-small2')
rows = json.load(io.open(os.path.join(OUT, 'rows2.json'), encoding='utf-8'))

RANGE = [(6, 400), (5, 400), (30, 20000), (100, 200000), (100, 200000),
         (100, 20000), (6, 400), (5, 400)]
drop = 0
for r in rows:
    for c in range(8):
        if r['t'][c] is not None and not (RANGE[c][0] <= r['t'][c] <= RANGE[c][1]):
            r['t'][c] = None
            drop += 1
    # num8 行状态补全：无失败关键词 ⇒ Pass
    if r['fmt'] == 'num8':
        for c in range(8):
            if r['t'][c] is None:
                continue
            if r['st'][c] is None:
                r['st'][c] = 'Pass'
                r['prec'][c] = 1.0

LOG = []
def P(*a): LOG.append(' '.join(str(x) for x in a))

def ok(r, c):
    return (r['t'][c] is not None and r['st'][c] == 'Pass'
            and (r['prec'][c] or 0) >= 0.999)

allok = sorted([r for r in rows if all(ok(r, c) for c in range(8))], key=lambda r: r['ts'])
P('range-dropped cells', drop)
P('rows with all 8 valid', len(allok))

# ---- 逐格极值 ----
P('\n| 格 | 史上最快 | 时间 | 包 | sid | 该发 8 格全 Pass? | 11-24 后最快 | 包 | 11-25 v870 现值 |')
P('|---|---|---|---|---|---|---|---|---|')
recent = [r for r in rows if r['ts'] >= '2026-11-24']
for c in range(8):
    v = [(r['t'][c], r) for r in rows if ok(r, c)]
    v.sort(key=lambda x: x[0])
    best = v[0][1]
    npass = sum(1 for i in range(8) if ok(best, i))
    rv = [(r['t'][c], r) for r in recent if ok(r, c)]
    rv.sort(key=lambda x: x[0])
    rbest = ('%9.3f | %s | %s' % (rv[0][0], rv[0][1]['var'], rv[0][1]['ts'][5:16])) if rv else '  -  | - | -'
    v870 = next((r for r in rows if r['var'] == 'v870-slim-mech' and r['line'] > 380), None)
    cur = ('%9.3f' % v870['t'][c]) if (v870 and v870['t'][c]) else '-'
    P('| c%d | %9.3f | %s | %s | %s | %d/8 | %s | %s |'
      % (c + 1, v[0][0], best['ts'][5:16], best['var'], best['sid'][:8], npass, rbest, cur))

# ---- 11-24 之后逐日（同一窗口内可比） ----
P('\n### 11-24 起逐格逐发（µs 四格 + 全 8 格合法性）')
for r in rows:
    if r['ts'] < '2026-11-24':
        continue
    npass = sum(1 for i in range(8) if ok(r, i))
    cells = ' '.join(('%8.3f' % r['t'][c]) if r['t'][c] is not None else '    -   ' for c in range(8))
    P('%s %-22s %s  nP=%d' % (r['ts'][5:16], r['var'][:22], cells, npass))

# ---- 陷阱：单格 <0.75×邻近中位但整发非全 Pass（或该格非 Pass） ----
P('\n### 陷阱清单（快读数但该发/该格不是干净的 8/8 Pass）')
for c in range(8):
    vs = [(i, rows[i]) for i in range(len(rows)) if rows[i]['t'][c] is not None]
    vs = [(i, r) for i, r in vs if r['st'][c] in ('Pass', None) or (r['prec'][c] or 0) > 0.9]
    for k, (i, r) in enumerate(vs):
        lo, hi = max(0, k - 4), min(len(vs), k + 5)
        nb = [rows[j]['t'][c] for j, _ in vs[lo:hi] if j != i and ok(rows[j], c)]
        if len(nb) < 3:
            continue
        med = st.median(nb)
        if r['t'][c] < 0.75 * med and not ok(r, c):
            P('  c%d %s %-22s %9.3f med=%9.3f r=%.2f st=%s prec=%s  L%d'
              % (c + 1, r['ts'][5:16], r['var'][:22], r['t'][c], med,
                 r['t'][c] / med, r['st'][c], r['prec'][c], r['line']))

io.open(os.path.join(OUT, 'mine4.log'), 'w', encoding='utf-8').write('\n'.join(LOG))
print('ok')
