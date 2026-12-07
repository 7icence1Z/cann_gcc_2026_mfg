"""Dump full problem.testcases array (READ-ONLY)."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
r = c.request('GET', f'/api/problems/{PID}')
tc = r['testcases']
print('n =', len(tc))
for i, e in enumerate(tc):
    print(f'--- [{i}] top keys: {sorted(e.keys())}')
    print(json.dumps(e, ensure_ascii=False, default=str, indent=1)[:1200])
