# -*- coding: utf-8 -*-
"""cellmix: 把 shotlog.tsv（只有 c1/c2 + c8 的 µs）与 shots_cache.json（全 8 格 µs）拼成完整台账。
只读既有文件；输出写 build/cellmix/。"""
import io, json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SL = os.path.join(ROOT, 'build', 'shotlog.tsv')
CA = os.path.join(ROOT, 'build', 'shots_cache.json')
OUT = os.path.join(ROOT, 'build', 'cellmix')

cache_raw = io.open(CA, encoding='utf-8', newline='').read()
cache = json.loads(cache_raw)
# sid -> 在 shots_cache.json 里的行号（1-based）
cache_line = {}
for i, ln in enumerate(cache_raw.split('\n'), 1):
    m = re.search(r'"([0-9a-f]{24})"\s*:\s*\{', ln)
    if m:
        cache_line[m.group(1)] = i

sl_lines = io.open(SL, encoding='utf-8', newline='').read().rstrip('\n').split('\n')
rows = []
for i, ln in enumerate(sl_lines, 1):
    if i == 1 or not ln.strip():
        continue
    f = ln.split('\t')
    ts, var, sid, c1, c2, note, c38 = f[0], f[1], f[2], f[3], f[4], f[5], f[6]
    cases = cache.get(sid, {}).get('cases', [])
    t = [c.get('time_us') for c in cases] + [None] * (8 - len(cases))
    st = [c.get('status') for c in cases] + ['?'] * (8 - len(cases))
    prec = [c.get('prec') for c in cases] + [None] * (8 - len(cases))
    npass = sum(1 for s in st[:8] if s == 'Pass')
    rows.append(dict(line=i, ts=ts, var=var, sid=sid, c1=c1, c2=c2, note=note, c38=c38,
                     t=[float(x) if x else None for x in t], st=st, prec=prec,
                     npass=npass, allpass=(npass == 8), cacheline=cache_line.get(sid)))

with io.open(os.path.join(OUT, 'shots_full.tsv'), 'w', encoding='utf-8', newline='\n') as fo:
    fo.write('shot_no\tshotlog_line\tcache_line\ttime\tvariant\tsid\t8of8\tpasscnt\t'
             'c1\tc2\tc3\tc4\tc5\tc6\tc7\tc8\tnote\n')
    for k, r in enumerate(rows, 1):
        fo.write('%d\t%d\t%s\t%s\t%s\t%s\t%s\t%d\t%s\t%s\n' % (
            k, r['line'], r['cacheline'], r['ts'], r['var'], r['sid'],
            'Y' if r['allpass'] else 'N', r['npass'],
            '\t'.join('' if x is None else '%.3f' % x for x in r['t']), r['note']))

print('rows =', len(rows), ' allpass =', sum(1 for r in rows if r['allpass']))

# 逐格 top3
names = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
print('\n=== per-cell top5 (只算 time_us 非空) ===')
for ci, nm in enumerate(names):
    cand = [(r['t'][ci], r) for r in rows if r['t'][ci] is not None]
    cand.sort(key=lambda x: x[0])
    print('--- %s ---' % nm)
    for v, r in cand[:5]:
        print('  %10.3f  %-26s %s  %s  pass%d/8  line%d' % (v, r['var'], r['ts'], 'Y' if r['allpass'] else 'N', r['npass'], r['line']))

json.dump([{k: (v if k != 't' else v) for k, v in r.items()} for r in rows],
          io.open(os.path.join(OUT, 'shots_full.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
