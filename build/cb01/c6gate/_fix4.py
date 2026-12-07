import io, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()

old = s[s.index("def parse(err):"):s.index("def run(exe, case, tag, bn):")]
new = '''def parse(err):
    ch, rok, core, ent = [], [], [], []
    for ln in (err or '').split('\\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        body = ln[len(PFX):].strip()
        head = body.split(' ', 1)[0]
        kv = {}
        for it in body.split():
            if '=' in it:
                k, v = it.split('=', 1)
                kv[k] = int(v)
        (ch if head == 'chunk' else rok if head == 'rok' else
         core if head == 'core' else ent).append(kv)
    return dict(chunk=ch, rok=rok, core=core, enter=ent)


def _dedup(rows):
    seen, out = set(), []
    for x in rows:
        key = (x['qs0'], x['qs1'], x['qb'], x['nq'])
        if key in seen:
            continue
        seen.add(key)
        out.append(x)
    return out


'''

s = s.replace(old, new)

old2 = s[s.index("def dedup(ch):"):s.index("KEYS = (")]
s = s.replace(old2, "")

old3 = s[s.index("def stats(raw, d, m):"):s.index("# ================================================================ 用例矩阵")]
new3 = '''def stats(raw, d, m):
    ch = _dedup(d['chunk'])
    rk = _dedup(d['rok'])
    per = {}
    for x in ch:
        per[(x['qs0'], x['qs1'])] = per.get((x['qs0'], x['qs1']), 0) + x['nq']
    bad = [k for k, v in per.items() if v != k[1] - k[0]]
    tot = {k: 0 for k in KEYS}
    for c in d['core']:
        for k in KEYS:
            tot[k] += c.get(k, 0)
    hits = tot['seg'] + tot['head'] + tot['tail'] + tot['nhx'] + tot['oldpair'] + tot['olds'] + \\
        tot['ignp'] + tot['igns'] + tot['m4slots']
    return dict(nchunk=len(ch), ncore=len(per), qsum=sum(x['nq'] for x in ch), badcore=bad,
                neval=len(rk), nrem0=sum(1 for x in ch if x['rem'] == 0),
                nbs=sum(1 for x in ch if x['bs']), bscov=sum(x['nq'] for x in ch if x['bs']),
                nrok=sum(1 for x in rk if x['rok']), rokcov=sum(x['nq'] for x in rk if x['rok']),
                nsg=sum(1 for x in ch if x['sg']), bssg=sum(1 for x in ch if x['bs'] and x['sg']),
                ntab=ch[0]['ntab'] if ch else -1, k=ch[0]['k'] if ch else -1,
                sg=ch[0]['sg'] if ch else -1, nb=ch[0]['nb'] if ch else -1,
                chunk_nq=ch, rok_rows=rk, per=per, raw=raw, tot=tot, hits=hits,
                ok=len(per) - len(bad), ncorelines=len(d['core']),
                nenter=len(d['enter']))


'''
s = s.replace(old3, new3)

# 报表表头加一列"已求值 chunk / rem=0"
s = s.replace("""    log('   %-10s %-11s %-5s %6s %6s %7s %7s %8s %8s %7s %8s %8s %8s %s'
        % ('fixture', 'density', 'var', 'chunk', 'bs真', 'sg真', 'bs∧sg', 'rowOK真',
           'rowOK覆盖', '覆率A', 'm4查询', 'm4槽', '命中数', 'Σnq==m / 核ok'))""",
"""    log('   %-10s %-11s %-5s %6s %6s %7s %7s %7s %7s %8s %7s %8s %8s %8s %s'
        % ('fixture', 'density', 'var', 'chunk', 'rem0', 'bs真', 'sg真', 'bs∧sg', '求值',
           'rowOK真', 'rowOK覆盖', '覆率A', 'm4查询', 'm4槽', 'Σnq==m / 核ok'))""")
s = s.replace("""                log('   %-10s %-11s %-5s %6d %6d %7d %7d %8d %8d %6.1f%% %8d %8d %8d %s'
                    % (lbl, kk, w, st['nchunk'], st['nbs'], st['nsg'], st['bssg'], st['nrok'],
                       st['rokcov'], 100.0 * st['rokcov'] / m, st['tot']['m4q'],
                       st['tot']['m4slots'], st['hits'],""",
"""                log('   %-10s %-11s %-5s %6d %6d %7d %7d %7d %7d %8d %6.1f%% %8d %8d %s'
                    % (lbl, kk, w, st['nchunk'], st['nrem0'], st['nbs'], st['nsg'], st['bssg'],
                       st['neval'], st['nrok'], st['rokcov'],
                       100.0 * st['rokcov'] / m if st['neval'] else 0.0, st['tot']['m4q'],
                       st['tot']['m4slots'],""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
