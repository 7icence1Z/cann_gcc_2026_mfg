# -*- coding: utf-8 -*-
"""[v831 探针脚本 · 只读] 从 build/shots_cache.json 抽出 c6 列，按时间排序，
   用于判定「c6 到底走 grid 臂还是标量 RadiusScanQuery」。
   只读；不写任何既有文件。"""
import io
import json

d = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
rows = []
for sid, v in d.items():
    cases = v.get('cases') or []
    if len(cases) < 6:
        continue
    c6 = cases[5]
    rows.append((v.get('fetched', ''), v.get('variant', '?'), sid[:8],
                 c6.get('time_us'), c6.get('status'), c6.get('prec')))
rows.sort()
out = []
for r in rows:
    t = r[3]
    out.append('%-20s %-26s %s c6=%s %s prec=%s' % (
        r[0][:19], r[1][:26], r[2], ('%9.3f' % t) if t else '     None', r[4], r[5]))
io.open('build/cloud24_mk831_c6col.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
print('rows', len(rows))
print('\n'.join(out[-60:]))
