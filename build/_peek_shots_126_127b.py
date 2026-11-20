# -*- coding: utf-8 -*-
"""打印缓存条目的全部字段（找真实发射时刻 / precision / time）。"""
import io
import json

d = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
for sid in ('6afee2f085ad43bbe051a569', '6afee49a85ad43bbe0554fe6'):
    r = d.get(sid) or {}
    print('===', sid, 'keys=', sorted(r.keys()))
    for k, v in r.items():
        s = json.dumps(v, ensure_ascii=False)
        print('  %-16s %s' % (k, s[:600]))
