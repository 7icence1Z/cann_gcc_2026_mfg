"""Dump problem object keys/fields (READ-ONLY)."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
r = c.request('GET', f'/api/problems/{PID}')
print('KEYS:', sorted(r.keys()))
for k, v in r.items():
    if k == 'desc':
        continue
    s = json.dumps(v, ensure_ascii=False, default=str)
    print(f'  {k} = {s[:300]}')
