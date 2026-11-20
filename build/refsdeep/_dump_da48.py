# -*- coding: utf-8 -*-
"""Also dump docs_analysis.jsonl:48 (the only doc in the dataset that binds
'batch-local row1' to the word 'golden').  Writes build/refsdeep/dump/DA48_*.md
"""
import json, io, os

SRC = os.path.join('refs', '\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6', '\u7b97\u5b50\u5e93_JSONL', 'docs_analysis.jsonl')
OUT = os.path.join('build', 'refsdeep', 'dump')
os.makedirs(OUT, exist_ok=True)

rec = None
with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    for i, line in enumerate(f, 1):
        if i == 48:
            rec = json.loads(line)
            break
print('keys =', sorted(rec.keys()))
print('path =', rec.get('path'))
print('bytes =', rec.get('bytes'), 'lines =', rec.get('lines'))
content = (rec.get('content') or '').replace('\r\n', '\n').replace('\r', '\n')
dst = os.path.join(OUT, 'DA48_localj_analysis.md')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(content)
b = open(dst, 'rb').read()
assert b'\r\n' not in b and b'\r' not in b
n = b.count(b'\n') + (0 if b.endswith(b'\n') else 1)
print('wrote %s  %dB  %d lines' % (dst, len(b), n))
L = content.split('\n')
for i, s in enumerate(L):
    if any(k in s for k in ['row1', '\u6279\u5185', '\u5c40\u90e8\u7d22\u5f15', 'jg \\u003d', 'jg =', 'golden', '\u5168\u5c40']):
        print('%4d| %s' % (i + 1, s.rstrip()[:300]))
