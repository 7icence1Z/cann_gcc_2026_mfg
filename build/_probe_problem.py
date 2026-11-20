# -*- coding: utf-8 -*-
"""Read-only probe: what does the problem-detail endpoint expose about the test cases?"""
import json
import sys

sys.path.insert(0, 'tools')
import cannjudge

PID = '6af1ca066bd0f9be379a6c84'  # radius

r = cannjudge.request('GET', f'/api/problems/{PID}')
if isinstance(r, dict) and 'data' in r:
    r = r['data']
print('top-level keys:', sorted(r.keys()) if isinstance(r, dict) else type(r))

blob = json.dumps(r, ensure_ascii=False)
print('json size:', len(blob))
for needle in ('npu_cases', 'cpu_cases', 'testcase', 'seed', '"range"', '"value"', 'inputs', 'io_spec'):
    print(f'  {needle!r:14} -> {blob.count(needle)}')

for key in ('npu_cases', 'cpu_cases', 'testcase', 'testcases', 'cases', 'io', 'io_json'):
    if isinstance(r, dict) and key in r:
        v = r[key]
        print(f'\n=== {key} ({type(v).__name__}, len={len(v) if hasattr(v, "__len__") else "?"}) ===')
        print(json.dumps(v, ensure_ascii=False)[:3000])
