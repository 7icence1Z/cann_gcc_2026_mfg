"""Are OUR submissions present in the ranking? Compare user_id/contest/group."""
import sys, json, collections
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
OURS = ['6aff081c85ad43bbe0a0eea5', '6b13a44a85ad43bbe0aeb58a', '6b0bc9a285ad43bbe001d126']
subs = {}
for sid in OURS:
    r = c.request('GET', f'/api/submissions/{sid}')
    subs[sid] = r
    print(sid, 'status', r.get('status'), 'valid', r.get('valid'), 'public_only', r.get('public_only'),
          'user', (r.get('user') or {}).get('nickname') if isinstance(r.get('user'), dict) else r.get('user'),
          'user_id', r.get('user_id'), 'contest', str(r.get('contest'))[:24],
          'group', str(r.get('group'))[:40], 'create', r.get('create_time'))

rows, page = [], 1
while True:
    rr = c.request('GET', f'/api/problems/{PID}/ranking?page={page}&size=100')
    rows += rr.get('rows') or []
    if page >= (rr.get('pages') or 1):
        break
    page += 1
uids = set(str(rw.get('user_id')) for rw in rows)
sids = set(str(rw.get('submission_id')) for rw in rows)
for sid, r in subs.items():
    print('in ranking? sid', sid in sids, '| uid', r.get('user_id'), str(r.get('user_id')) in uids)
print('n rows', len(rows), 'n distinct users', len(uids))
print('sample user_id format:', list(uids)[:3])
