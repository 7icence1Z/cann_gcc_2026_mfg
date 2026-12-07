# -*- coding: utf-8 -*-
"""fast-small2 / mine2: 402 炮逐格 µs 汇总 + 窗口归一化。输出到 build/fast-small2/。"""
import io, json, os, re, statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'fast-small2')
os.makedirs(OUT, exist_ok=True)
LOG = []


def P(*a):
    LOG.append(' '.join(str(x) for x in a))


NUM8 = re.compile(r'^\s*([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.]+)\s*/\s*'
                  r'([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.]+)\s*$')
PAIR = re.compile(r'(\d+\.\d+)\s*us')
PATC = re.compile(r'^(Pass|WA|Wrong Answer|RE|Runtime Error|TLE|Skipped|SKIP|待读)')


def parse_row(f):
    """返回 dict: ts,var,sid,t[8],st[8],prec[8],fmt"""
    rec = {'ts': f[0].strip(), 'var': f[1].strip(), 'sid': f[2].strip(),
           't': [None] * 8, 'st': [None] * 8, 'prec': [None] * 8, 'fmt': None}
    rest = f[3:]
    joined = '\t'.join(rest)
    m = NUM8.match(rest[0] if rest else '')
    if m:
        rec['fmt'] = 'num8'
        rec['t'] = [float(x) for x in m.groups()]
        # 状态从后文找 8/8 Pass 之类
        tail = '\t'.join(rest[1:])
        if re.search(r'8/8\s*Pass', tail):
            rec['st'] = ['Pass'] * 8
        else:
            for i in range(8):
                stt = 'RE' if re.search(r'c%d[^\n]{0,12}(Runtime Error|RE)' % (i + 1), tail) else None
                if stt:
                    rec['st'][i] = stt
                elif re.search(r'c%d' % (i + 1), tail):
                    rec['st'][i] = 'Pass'
        return rec
    # 老格式：case1 / case2 / note / cases3to8
    rec['fmt'] = 'legacy'
    for i in (0, 1):
        if i < len(rest):
            cell = rest[i]
            mm = PATC.match(cell.strip())
            rec['st'][i] = mm.group(1) if mm else None
            pm = re.search(r'prec=([\d.]+)', cell)
            rec['prec'][i] = float(pm.group(1)) if pm else (1.0 if rec['st'][i] == 'Pass' else None)
            tm = PAIR.search(cell)
            rec['t'][i] = float(tm.group(1)) if tm else None
    tail = rest[-1] if rest else ''
    if len(rest) >= 3:
        note = rest[-2]
        rec['note'] = note.strip()
    else:
        rec['note'] = ''
    # 3-7=PPPPP 8=P@12.3us  /  8=W0.99@12.3us
    seg = re.search(r'3-7=([A-Za-z]+)', tail)
    if seg:
        s = seg.group(1)
        for j, ch in enumerate(s[:5]):
            rec['st'][2 + j] = {'P': 'Pass', 'S': 'Skipped', 'R': 'RE', 'W': 'WA',
                                'T': 'TLE', 'K': 'Skipped'}.get(ch, None)
            if ch in ('P', 'R', 'W', 'T', 'K'):
                rec['prec'][2 + j] = 1.0 if ch == 'P' else None
    m8 = re.search(r'8=([A-Za-z])([\d.]+)@([\d.]+)\s*us', tail)
    if m8:
        rec['prec'][7] = float(m8.group(2)) if m8.group(1) != 'P' else 1.0
        rec['st'][7] = {'P': 'Pass', 'W': 'WA', 'R': 'RE', 'S': 'Skipped'}.get(m8.group(1))
        rec['t'][7] = float(m8.group(3))
    else:
        m8b = re.search(r'8=([A-Za-z])', tail)
        if m8b:
            rec['st'][7] = {'P': 'Pass', 'W': 'WA', 'R': 'RE', 'S': 'Skipped'}.get(m8b.group(1))
    return rec


rows = []
for ln, line in enumerate(io.open(os.path.join(ROOT, 'shotlog.tsv'), encoding='utf-8'), 1):
    if ln == 1 or not line.strip():
        continue
    f = line.rstrip('\n').split('\t')
    if len(f) < 3:
        continue
    r = parse_row(f)
    r['line'] = ln
    rows.append(r)

P('rows', len(rows))
from collections import Counter
P('fmt', Counter(r['fmt'] for r in rows))

# 富集：旧数据缺的格，用 cellmix/shots_cache 补（按 sid）
rich = {}
for name in ('shots_full3.json',):
    d = json.load(io.open(os.path.join(ROOT, 'cellmix', name), encoding='utf-8'))
    for e in d:
        rich[e['sid']] = e
d = json.load(io.open(os.path.join(ROOT, 'shots_cache.json'), encoding='utf-8'))
for sid, v in d.items():
    if sid not in rich:
        cs = v.get('cases') or []
        rich[sid] = {'t': [c.get('time_us') for c in cs],
                     'st': [c.get('status') for c in cs],
                     'prec': [c.get('prec') for c in cs]}
filled = 0
for r in rows:
    e = rich.get(r['sid'])
    if not e:
        continue
    for i in range(8):
        if r['t'][i] is None and i < len(e['t'] or []) and e['t'][i] is not None:
            r['t'][i] = e['t'][i]
            r['st'][i] = (e['st'] or [None] * 8)[i]
            r['prec'][i] = (e['prec'] or [None] * 8)[i]
            filled += 1
P('cells filled from cache', filled)

# 覆盖
for c in range(8):
    n_t = sum(1 for r in rows if r['t'][c] is not None)
    n_ok = sum(1 for r in rows if r['t'][c] is not None and r['st'][c] == 'Pass'
               and (r['prec'][c] or 0) >= 0.999)
    P('c%d  t=%d  valid(Pass,prec=1)=%d' % (c + 1, n_t, n_ok))

json.dump(rows, io.open(os.path.join(OUT, 'rows2.json'), 'w', encoding='utf-8'),
          ensure_ascii=False)


# ---------- 窗口归一化：滚动中位（±W 个有效读数） ----------
def valid(c):
    out = []
    for i, r in enumerate(rows):
        if r['t'][c] is not None and r['st'][c] == 'Pass' and (r['prec'][c] or 0) >= 0.999:
            out.append((i, r['t'][c]))
    return out


W = 10
for c in range(8):
    v = valid(c)
    idx = {i: k for k, (i, _) in enumerate(v)}
    refs = []
    for k, (i, t) in enumerate(v):
        lo, hi = max(0, k - W), min(len(v), k + W + 1)
        nb = [x for j, x in v[lo:hi] if j != i]
        med = st.median(nb) if len(nb) >= 6 else None
        refs.append({'line': rows[i]['line'], 'ts': rows[i]['ts'], 'var': rows[i]['var'],
                     'sid': rows[i]['sid'], 't': t,
                     'med': med, 'ratio': (t / med) if med else None,
                     'nb': len(nb)})
    json.dump(refs, io.open(os.path.join(OUT, 'cell%d.json' % (c + 1)), 'w', encoding='utf-8'),
              ensure_ascii=False)
    rr = [x for x in refs if x['ratio']]
    rr.sort(key=lambda x: x['ratio'])
    P('\n=== c%d  窗口归一化 fastest 15（ratio = t / 邻近%d发中位）===' % (c + 1, 2 * W))
    for x in rr[:15]:
        P('  %s %-26s %9.3f us  med=%9.3f  r=%.3f  L%d %s'
          % (x['ts'][5:16], x['var'], x['t'], x['med'], x['ratio'], x['line'], x['sid'][:8]))
    if len(rr) >= 3:
        worst = sorted(rr, key=lambda x: -x['ratio'])[:3]
        P('  -- worst: ' + '; '.join('%s %.3f' % (w['var'], w['ratio']) for w in worst))

io.open(os.path.join(OUT, 'mine2.log'), 'w', encoding='utf-8').write('\n'.join(LOG))
print('done, see build/fast-small2/mine2.log')
