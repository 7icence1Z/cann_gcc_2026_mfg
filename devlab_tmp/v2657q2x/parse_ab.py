import io
import re

txt = io.open('devlab_tmp/ab2657.log', encoding='utf-8').read().splitlines()
rows = []
cur = None
for ln in txt:
    if ln.startswith('### '):
        p = ln[4:].split()
        cur = {'tag': p[0], 'unit': p[1], 'label': ln[4:], 'mm': None, 'median': None,
               'min': None, 'mean': None, 'max': None, 'rc': None, 'verify': None}
        rows.append(cur)
    elif ln.startswith('RUN') and cur is not None:
        m = re.search(r'rc=(\S+)', ln)
        cur['rc'] = m.group(1) if m else '?'
        m = re.search(r'verify=(\S+)', ln)
        cur['verify'] = m.group(1) if m else '?'
        m = re.search(r'mismatches=(\d+)/(\d+)', ln)
        cur['mm'] = (int(m.group(1)), int(m.group(2))) if m else None
    elif ln.startswith('TIMING') and cur is not None:
        for k in ('median', 'min', 'mean', 'max'):
            m = re.search(k + r'=([0-9.]+)', ln)
            if m:
                cur[k] = float(m.group(1))

print('=== PHASE1 correctness (mismatches) ===')
for r in rows:
    if r['median'] is None and r['mm'] is not None:
        pass
print('%-12s %-5s %-34s %-12s %s' % ('tag', 'unit', 'label', 'mismatches', 'verify/rc'))
for r in rows:
    if r['label'].startswith('p1v2657q2x') or r['label'].startswith('p1v2648wb'):
        pass
# phase split by presence of 'reps=3' (phase1) vs 'reps=5' (phase2)
p1 = [r for r in rows if 'reps=3' in r['label']]
p2 = [r for r in rows if 'reps=5' in r['label']]
for r in p1:
    print('%-12s %-4s mm=%-12s %s rc=%s' % (r['tag'], r['unit'],
                                            '%d/%d' % r['mm'] if r['mm'] else '?',
                                            r['verify'], r['rc']))

print()
print('=== PHASE2 interleaved A/B (reps=5, median us) ===')
order = []
data = {}
for r in p2:
    key = r['unit']
    data.setdefault(key, {'p1v2648wb': [], 'p1v2657q2x': []})
    data[key][r['tag']].append(r['median'])
for u in ('c6', 'c3', 'c4'):
    b = data[u]['p1v2648wb']
    n = data[u]['p1v2657q2x']
    print(u, 'base', b, 'new', n)
    if b and n and len(b) == len(n):
        for i in range(len(b)):
            d = (n[i] - b[i]) / b[i] * 100.0
            print('   rep%d base=%.2f new=%.2f  %+.2f%%' % (i + 1, b[i], n[i], d))
        mb = sorted(b)[len(b) // 2]
        mn = sorted(n)[len(n) // 2]
        print('   median-of-medians base=%.2f new=%.2f  %+.2f%%' % (mb, mn, (mn - mb) / mb * 100.0))
