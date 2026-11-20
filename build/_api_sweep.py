# -*- coding: utf-8 -*-
"""只读核对：判题平台到底能不能给出「首个错误槽 / 实际值 / 期望值 / 用例输入」。

评审要求"向平台要一个可以复现的失败样例"。本脚本把已知与推测的端点全试一遍，只记录状态码与顶层键，
不提交、不改包、不消耗提交次数。
"""
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as J  # noqa: E402

SID = '6afd0fca85ad43bbe017014e'      # 第 22 炮
PID = '6af1ca066bd0f9be379a6c84'      # radius
TID = '6af1ca076bd0f9be379a6c8d'      # 用例 2 的 testcase_id

ENDPOINTS = [
    ('GET', '/api/submissions/%s' % SID),
    ('GET', '/api/submissions/%s/testcases' % SID),
    ('GET', '/api/submissions/%s/result' % SID),
    ('GET', '/api/submissions/%s/detail' % SID),
    ('GET', '/api/submissions/%s/case/%s' % (SID, TID)),
    ('GET', '/api/testcases/%s' % TID),
    ('GET', '/api/testcases/%s/io' % TID),
    ('GET', '/api/testcases/%s/input' % TID),
    ('GET', '/api/testcases/%s/output' % TID),
    ('GET', '/api/problems/%s/testcases' % PID),
    ('GET', '/api/problems/%s/testcase/%s' % (PID, TID)),
    ('GET', '/api/problems/%s' % PID),
]

out = []
for method, path in ENDPOINTS:
    try:
        r = J.request(method, path)
        if isinstance(r, dict):
            keys = sorted(r.keys())[:14]
            out.append((path, 'OK', 'keys=%s' % keys))
        else:
            out.append((path, 'OK', type(r).__name__))
    except SystemExit:
        out.append((path, 'ERROR', 'SystemExit'))
    except Exception as e:  # noqa: BLE001
        out.append((path, 'EXC', '%s: %s' % (type(e).__name__, str(e)[:120])))

print('%-58s %-6s %s' % ('endpoint', 'status', 'note'))
for p, s, n in out:
    print('%-58s %-6s %s' % (p, s, n))

# /api/submissions/<sid> 里到底有没有"槽级"信息：把 result[] 的键全列出来
r = J.request('GET', '/api/submissions/%s' % SID)
res = r.get('result') or []
if res:
    print('\nresult[0] 的键 =', sorted(res[0].keys()))
    print('result[1] 的键 =', sorted(res[1].keys()))
