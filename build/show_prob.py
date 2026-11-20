# -*- coding: utf-8 -*-
import io
import json

d = json.load(io.open(r'data/prob_6af1ca066bd0f9be379a6c84.json', encoding='utf-8'))
print('KEYS:', list(d.keys()))
for k, v in d.items():
    if k in ('content', 'statement', 'description'):
        continue
    s = json.dumps(v, ensure_ascii=False)
    print('---', k, '---')
    print(s[:1200])
