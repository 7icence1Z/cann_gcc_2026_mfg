# -*- coding: utf-8 -*-
"""从 build/shots_cache.json 取指定 sid 的真实发射时刻与逐用例读数（只读）。"""
import io
import json

d = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
for sid in ('6afee2f085ad43bbe051a569', '6afee49a85ad43bbe0554fe6'):
    r = d.get(sid)
    if r is None:
        print(sid, 'NOT IN CACHE')
        continue
    print('===', sid)
    for k in ('time', 'create_time', 'status', 'variant'):
        if k in r:
            print('  %-12s %s' % (k, r[k]))
    res = r.get('result') or r.get('cases') or []
    for i, c in enumerate(res, 1):
        if isinstance(c, dict):
            print('  case%-2d %-10s prec=%s time=%s' % (
                i, c.get('testcase_status') or c.get('status'),
                c.get('precision_ratio'), c.get('time')))
