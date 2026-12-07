"""Dump ranking (READ-ONLY). May expose per-testcase best times incl. hidden."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
r = c.request('GET', f'/api/problems/{PID}/ranking')
print('type', type(r))
s = json.dumps(r, ensure_ascii=False, default=str)
print('len', len(s))
print(s[:3000])
