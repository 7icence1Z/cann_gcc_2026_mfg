# -*- coding: utf-8 -*-
"""① 打印 /api/problems/<pid> 的尾部（testcases 之后还有什么）；
   ② 探 /api/testcases/<id>（用例元信息，若暴露形状/参数则是决定性的）。"""
import io
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj  # noqa: E402

PID = '6af1ca066bd0f9be379a6c84'
CASE2 = '6af1ca076bd0f9be379a6c8d'
out = []
try:
    r = cj.request('GET', '/api/problems/%s' % PID)
    rest = json.dumps({k: v for k, v in r.items()
                       if k in ('testcases', 'theory_questions', 'theory_selection_rules',
                                'ranking_testcase_count', 'total_testcase_count', 'iterations',
                                'score_mode', 'judge_baseline_verified')}, ensure_ascii=False)
    out.append('=== problems 尾部字段 ===')
    out.append(rest[:3000])
except SystemExit as e:
    out.append('problems FAIL %s' % str(e)[:100])

for p in ['/api/testcases/%s' % CASE2, '/api/testcase/%s' % CASE2]:
    try:
        r = cj.request('GET', p)
        out.append('OK   %s  %s' % (p, json.dumps(r, ensure_ascii=False)[:2500]))
    except SystemExit as e:
        out.append('FAIL %s  %s' % (p, str(e)[:60].replace('\n', ' ')))
    except Exception as e:  # noqa: BLE001
        out.append('FAIL %s  %s' % (p, type(e).__name__))

txt = '\n'.join(out)
io.open(r'D:\cann_gcc_2026_mfg\build\_api_probe2.txt', 'w', encoding='utf-8', newline='\n').write(txt)
print(txt[:5000])
