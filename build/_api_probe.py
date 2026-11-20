# -*- coding: utf-8 -*-
"""只读核对：把判题 API 对一次提交返回的**全部字段**打出来，看有没有"首个错误槽 / 实际值 / 期望值"这类信息。

不提交、不改包、不消耗任何提交次数。
"""
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as J  # noqa: E402

SID = '6afd0fca85ad43bbe017014e'   # 第 22 炮 v246-equalbatch
PID = '6af1ca066bd0f9be379a6c84'


def show(tag, obj, depth=0, maxdepth=6):
    print('\n===== %s =====' % tag)
    print(json.dumps(obj, ensure_ascii=False, indent=1)[:8000])


r = J.request('GET', '/api/submissions/%s' % SID)
show('GET /api/submissions/%s' % SID, r)

# 递归找可疑字段名
KEYS = ('err', 'diff', 'msg', 'message', 'detail', 'slot', 'index', 'expect', 'actual',
        'output', 'log', 'stdout', 'stderr', 'reason', 'info', 'desc')


def walk(o, path=''):
    if isinstance(o, dict):
        for k, v in o.items():
            kl = str(k).lower()
            if any(s in kl for s in KEYS) and not isinstance(v, (dict, list)):
                print('  可疑字段 %s = %r' % (path + '/' + str(k), v))
            walk(v, path + '/' + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o[:8]):
            walk(v, path + '[%d]' % i)


walk(r)
