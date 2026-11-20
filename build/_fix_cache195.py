# -*- coding: utf-8 -*-
"""修正 shots_cache.json 里 v195 那条的 note（缓存已有完整数据，note 却是旧占位行）。"""
import io
import json

K = '6afc886d6bd0f9be371079cb'
p = 'build/shots_cache.json'
d = json.load(open(p, encoding='utf-8'))
e = d[K]
c = e['cases']
assert c[0]['status'] == 'Pass' and abs(c[0]['prec'] - 1.0) < 1e-12
assert c[1]['status'] == 'Wrong Answer' and abs(c[1]['prec'] - 0.325) < 1e-12

ROW = '\t'.join([
    '2026-11-18 01:01:33',
    'v195-nearestk',
    K,
    'Pass prec=1 43.028us',
    'WA prec=0.325 11.500us',
    'Wrong Answer',
])
old = e.get('note', '')
print('旧 note:', repr(old))
e['note'] = ROW
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    json.dump(d, f, ensure_ascii=False, indent=1)
    f.write('\n')
b = open(p, 'rb').read()
assert b.count(b'\r\n') == 0
print('新 note:', ROW)
print('OK')
