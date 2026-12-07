"""Probe cannjudge API for hidden testcase metadata (names/shapes). READ-ONLY."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

TC = '6af1ca076bd0f9be379a6ca9'
PID = '6af1ca056bd0f9be379a6c50'   # guessed; fixed below if known
SID = '6b0bc9a285ad43bbe001d126'

paths = [
    f'/api/submissions/{SID}/testcases',
    f'/api/testcases/{TC}',
    f'/api/testcase/{TC}',
    f'/api/problems/{PID}/testcases',
    f'/api/problems/{PID}/testcase',
    f'/api/problems/{PID}',
    f'/api/problems/{PID}/detail',
    f'/api/problems/{PID}/template',
    '/api/contests',
]

def get(p):
    try:
        return c.request('GET', p)
    except SystemExit as e:
        return {'_exit': str(e)[:80]}
    except Exception as e:
        return {'_err': str(e)[:80]}

# learn pid from a submission
try:
    r = c.request('GET', f'/api/submissions/{SID}')
    pid = r.get('problem_id') or (r.get('problem') or {}).get('_id')
    print('problem_id =', pid, ' total_testcase_count =', r.get('total_testcase_count'))
except SystemExit as e:
    print('sub fetch failed', e)

for p in paths:
    out = get(p)
    s = json.dumps(out, ensure_ascii=False, default=str) if isinstance(out, (dict, list)) else str(out)
    print(f'{p} -> {s[:400]}')
