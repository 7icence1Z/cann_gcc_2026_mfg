# -*- coding: utf-8 -*-
"""只读：把第 24 炮（v249，TLE）的每用例状态原样打出来，判断到底哪几个用例真跑了。"""
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as J  # noqa: E402

SID = '6afd14c385ad43bbe0221561'
r = J.request('GET', '/api/submissions/%s' % SID)
print('status =', r.get('status'))
res = r.get('result') or []
print('%-3s %-28s %-18s %10s %10s %6s' % ('#', 'testcase_id', 'status', 'time_us', 'best_us', 'prec'))
for i, c in enumerate(res, 1):
    print('%-3d %-28s %-18s %10s %10s %6s' % (
        i, c.get('testcase_id'), c.get('testcase_status'),
        c.get('time'), c.get('best_time'), c.get('precision_ratio')))
