"""Correlate overall status with #public cases passed (ranking rows)."""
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

tab = collections.Counter()
sabotage = collections.defaultdict(list)
for rw in rows:
    res = rw.get('result') or []
    pub = [e for e in res[:8]]
    npass = sum(1 for e in pub if e.get('testcase_status') == 'Pass')
    st = rw.get('status')
    tab[(npass, st)] += 1
    if npass == 8 and st != 'Pass':
        sabotage[st].append((rw.get('create_time'), rw.get('rank'), rw.get('score'), rw.get('submission_id')))

print('  npass  status')
for (n, st), cnt in sorted(tab.items(), key=lambda kv: (-kv[0][0], kv[0][1])):
    print(f'  {n:>5}  {st:<20} {cnt}')
print()
for st, lst in sabotage.items():
    lst.sort()
    print(f'== {st} with 8/8 public: n={len(lst)}  latest={lst[-1][0]} earliest={lst[0][0]}')
