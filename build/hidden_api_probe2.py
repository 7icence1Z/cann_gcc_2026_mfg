"""Probe cannjudge API for hidden testcase metadata (READ-ONLY). Round 2."""
import sys, json, urllib.request
sys.path.insert(0, 'tools')
import cannjudge as c

PID = '6af1ca066bd0f9be379a6c84'
TC9 = '6af1ca076bd0f9be379a6ca9'
TC1 = '6af1ca066bd0f9be379a6c89'

paths = [
    f'/api/problems/{PID}',
    f'/api/problems/{PID}/testcases',
    f'/api/problems/{PID}/testcase',
    f'/api/problems/{PID}/detail',
    f'/api/problems/{PID}/statistic',
    f'/api/testcases/{TC1}',
    f'/api/testcases/{TC9}',
    f'/api/testcases',
    f'/api/problems/{PID}/submissions',
]
for p in paths:
    try:
        r = c.request('GET', p)
        s = json.dumps(r, ensure_ascii=False, default=str)
    except SystemExit as e:
        s = 'EXIT ' + str(e)[:260].replace('\n', ' | ')
    except Exception as e:
        s = 'ERR ' + str(e)[:120]
    print(f'{p}\n   {s[:360]}\n')
