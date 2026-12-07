# -*- coding: utf-8 -*-
"""从 refs/算子库_JSONL数据集 的 code_cann.jsonl 里抽出 4 支参赛队 08-7-radius 的 docs/design.md。
只读 refs；只写 build/cb01/extintel/。"""
import json, io, os, sys

SRC = r'refs\算子库_JSONL数据集\算子库_JSONL\code_cann.jsonl'
OUT = r'build\cb01\extintel\_rival_design'
os.makedirs(OUT, exist_ok=True)

hits = []
keys_seen = set()
n = 0
with io.open(SRC, 'r', encoding='utf-8', errors='replace') as f:
    for line in f:
        n += 1
        if '08-7-radius' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        keys_seen.update(d.keys())
        # find any field that carries a path + content
        s = json.dumps(d, ensure_ascii=False)
        for k, v in d.items():
            if isinstance(v, str) and '08-7-radius' in v and 'design.md' in v:
                hits.append((k, d.get('content') or d.get('text') or d.get('body'), v, d))
        if len(hits) > 40:
            break

print('lines scanned:', n)
print('keys seen:', sorted(keys_seen)[:20])
print('hits:', len(hits))
for k, content, path, d in hits[:10]:
    print('---', k, '|', path[:160], '| content len =', len(content or ''))
    print('    other keys:', {kk: (str(vv)[:60]) for kk, vv in d.items() if kk != k})
