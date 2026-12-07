# -*- coding: utf-8 -*-
"""fast-small2: 横向汇总 402 炮的 µs 四格历史读数。
只读既有台账/缓存，输出到 build/fast-small2/。
"""
import io, json, os, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'fast-small2')
os.makedirs(OUT, exist_ok=True)

# ---------- 1. 脊柱 = shotlog.tsv ----------
spine = []
for ln, line in enumerate(io.open(os.path.join(ROOT, 'shotlog.tsv'), encoding='utf-8'), 1):
    if ln == 1 or not line.strip():
        continue
    f = line.rstrip('\n').split('\t')
    if len(f) < 3:
        continue
    spine.append({'line': ln, 'ts': f[0], 'var': f[1], 'sid': f[2],
                  'c1': f[3] if len(f) > 3 else '', 'c2': f[4] if len(f) > 4 else '',
                  'note': f[5] if len(f) > 5 else '', 'c38': f[6] if len(f) > 6 else ''})

by_sid = {}
for s in spine:
    by_sid.setdefault(s['sid'], []).append(s)
print('spine rows', len(spine), 'unique sid', len(by_sid))

# ---------- 2. 富集：所有 shots_full*.json + shots_cache.json ----------
rich = {}


def take(sid, t, st, prec, src):
    cur = rich.get(sid)
    n = sum(1 for x in (t or []) if x is not None)
    if cur is None or n > cur['n']:
        rich[sid] = {'t': t, 'st': st, 'prec': prec, 'n': n, 'src': src}


for name in ('shots_full.json', 'shots_full2.json', 'shots_full3.json', 'shots_full4.json'):
    p = os.path.join(ROOT, 'cellmix', name)
    if not os.path.exists(p):
        continue
    d = json.load(io.open(p, encoding='utf-8'))
    for e in d:
        take(e.get('sid'), e.get('t'), e.get('st'), e.get('prec'), name)

p = os.path.join(ROOT, 'shots_cache.json')
if os.path.exists(p):
    d = json.load(io.open(p, encoding='utf-8'))
    for sid, v in d.items():
        cs = v.get('cases') or []
        take(sid, [c.get('time_us') for c in cs], [c.get('status') for c in cs],
             [c.get('prec') for c in cs], 'shots_cache')

print('rich sids', len(rich))
cov = sum(1 for s in spine if s['sid'] in rich and rich[s['sid']]['n'] > 0)
print('spine rows with any rich data', cov, '/', len(spine))

# ---------- 3. tbest 时间序列 ----------
tb = json.load(io.open(os.path.join(ROOT, '..', 'data', 'hist', 'tbest.json'), encoding='utf-8'))
UU = 'b5e16059-73cf-494b-bfa6-17a87472d9ea'
snaps = []
for sn in tb['history'][UU]['snaps']:
    vals = []
    for c in sn['tc']:
        v = c.get('v')
        vals.append(float(v) if v is not None else None)
    snaps.append((sn['capturedAt'], vals))
snaps.sort()
print('tbest snaps', len(snaps),
      'first', dt.datetime.utcfromtimestamp(snaps[0][0] / 1000 + 8 * 3600).strftime('%m-%d %H:%M'),
      'last', dt.datetime.utcfromtimestamp(snaps[-1][0] / 1000 + 8 * 3600).strftime('%m-%d %H:%M'))
print('latest tbest', snaps[-1][1])


def tbest_at(ts):
    """ts = '2026-11-25 12:00:00' (+08:00) -> 最后一个 capturedAt <= ts 的快照"""
    t = dt.datetime.strptime(ts.strip(), '%Y-%m-%d %H:%M:%S')
    epoch = (t - dt.timedelta(hours=8)).timestamp() * 1000
    best = None
    for cap, vals in snaps:
        if cap <= epoch:
            best = (cap, vals)
        else:
            break
    return best


# ---------- 4. 汇总 ----------
rows = []
for s in spine:
    r = rich.get(s['sid'])
    if not r or r['n'] == 0:
        continue
    bb = tbest_at(s['ts'])
    if bb is None:
        tbv, age_h = None, None
    else:
        tbv = bb[1]
        age_h = (dt.datetime.strptime(s['ts'], '%Y-%m-%d %H:%M:%S') -
                 dt.datetime.utcfromtimestamp(bb[0] / 1000 + 8 * 3600)).total_seconds() / 3600.0
    rows.append({'ts': s['ts'], 'var': s['var'], 'sid': s['sid'], 'line': s['line'],
                 't': r['t'], 'st': r['st'], 'prec': r['prec'], 'src': r['src'],
                 'tbest': tbv, 'age_h': age_h})

print('joined rows', len(rows))
json.dump(rows, io.open(os.path.join(OUT, 'rows.json'), 'w', encoding='utf-8'),
          ensure_ascii=False)

# ---------- 5. 逐格极值（只认 Pass + prec>=0.999999） ----------
CELLS = [1, 2, 3, 4, 5, 6, 7, 8]
print('\n=== valid-shot counts per cell ===')
for c in CELLS:
    ok = [r for r in rows if r['t'][c - 1] is not None and r['st'][c - 1] == 'Pass'
          and (r['prec'][c - 1] or 0) >= 0.999999]
    print('c%d valid=%d' % (c, len(ok)))

for c in CELLS:
    ok = [r for r in rows if r['t'][c - 1] is not None and r['st'][c - 1] == 'Pass'
          and (r['prec'][c - 1] or 0) >= 0.999999]
    ok.sort(key=lambda r: r['t'][c - 1])
    print('\n--- c%d fastest 12 (valid) ---' % c)
    for r in ok[:12]:
        tb_ = (r['tbest'][c - 1] if r['tbest'] else None)
        ratio = (r['t'][c - 1] / tb_) if tb_ else float('nan')
        print('%-17s %-24s %9.3f us  tbest=%s  r=%5.2f  age=%5.1fh  %s'
              % (r['ts'][5:16], r['var'], r['t'][c - 1],
                 ('%.3f' % tb_) if tb_ else 'na', ratio, r['age_h'] or -1, r['sid'][:8]))
