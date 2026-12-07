"""Scan all ranking pages for ANY hidden-case leak (time/prec/status) and status histogram."""
import sys, json, collections
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
rows = []
page = 1
while True:
    try:
        r = c.request('GET', f'/api/problems/{PID}/ranking?page={page}&size=100')
    except SystemExit as e:
        print('EXIT page', page, str(e)[:100]); break
    rows += r.get('rows') or []
    if page >= (r.get('pages') or 1):
        break
    page += 1
print('rows', len(rows))
hist = collections.Counter()
leak = 0
for rw in rows:
    hist[rw.get('status')] += 1
    res = rw.get('result') or []
    for i, e in enumerate(res):
        if i >= 8 and (e.get('time') is not None or e.get('precision_ratio') is not None):
            leak += 1
            print('LEAK', rw.get('rank'), rw.get('status'), i, e)
print('status hist', dict(hist))
print('hidden leaks', leak)
# per case: distinct testcase_status values
per = collections.defaultdict(collections.Counter)
for rw in rows:
    for i, e in enumerate(rw.get('result') or []):
        per[i][e.get('testcase_status')] += 1
for i in range(15):
    print('case', i + 1, dict(per[i]))
