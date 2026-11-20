# -*- coding: utf-8 -*-
"""Extract arbitrary jsonl lines by number to build/refsdeep/dump/ (UTF-8 LF).
usage: python _pick.py code_cann 3967 3001 ...
"""
import json, io, os, sys

DS = os.path.join('refs', '\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6', '\u7b97\u5b50\u5e93_JSONL')
OUT = os.path.join('build', 'refsdeep', 'dump')
os.makedirs(OUT, exist_ok=True)
which = sys.argv[1]
lines = [int(x) for x in sys.argv[2:]]
SRC = os.path.join(DS, which + '.jsonl')

recs = {}
with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    for i, line in enumerate(f, 1):
        if i in lines:
            recs[i] = json.loads(line)
        if i > max(lines):
            break

for ln in lines:
    rec = recs[ln]
    content = (rec.get('content') or '').replace('\r\n', '\n').replace('\r', '\n')
    path = rec.get('path') or ''
    base = os.path.basename(path.replace('\\', '/')) or 'rec'
    dst = os.path.join(OUT, '%s_%d_%s' % (which, ln, base))
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
        g.write(content)
    b = open(dst, 'rb').read()
    assert b'\r\n' not in b and b'\r' not in b
    print('%d\t%s\t%d bytes\t%d lines\t%s' % (ln, dst, len(b), b.count(b'\n') + 1, path))
