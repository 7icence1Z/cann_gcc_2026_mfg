"""Locate OUR team's row in the ranking and dump it fully."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
UID = '6ad62e95193e507d8e3d7dd7'
rows, page = [], 1
while True:
    r = c.request('GET', f'/api/problems/{PID}/ranking?page={page}&size=100')
    rows += r.get('rows') or []
    if page >= (r.get('pages') or 1):
        break
    page += 1
for rw in rows:
    if str(rw.get('user_id')) == UID:
        print(json.dumps(rw, ensure_ascii=False, indent=1, default=str)[:4000])
