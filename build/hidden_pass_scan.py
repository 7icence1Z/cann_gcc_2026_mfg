"""Analyze Pass rows: timestamps + score, to test 'stale 8-case Pass' hypothesis."""
import sys, json, collections
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
rows, page = [], 1
while True:
    r = c.request('GET', f'/api/problems/{PID}/ranking?page={page}&size=100')
    rows += r.get('rows') or []
    if page >= (r.get('pages') or 1):
        break
    page += 1

by_status = collections.defaultdict(list)
for rw in rows:
    by_status[rw.get('status')].append((rw.get('create_time'), rw.get('rank'), rw.get('score'),
                                        rw.get('submission_id')))
for st, lst in by_status.items():
    lst.sort()
    print(f'== {st}: n={len(lst)}')
    print('   earliest:', lst[0])
    print('   latest  :', lst[-1])
p = sorted(by_status.get('Pass', []))
print('\nPASS rows (create_time, rank, score, sid):')
for t in p:
    print('  ', t[0], 'rank', t[1], 'score', t[2], t[3])
