# -*- coding: utf-8 -*-
"""抽出 code_cann.jsonl 里所有含 08-7-radius 的条目（design.md / *.cpp / *.h），
按 <team>__<file> 落盘到 build/cb01/extintel/_rival_design/。只读 refs。"""
import json, io, os, re, hashlib

SRC = r'refs\算子库_JSONL数据集\算子库_JSONL\code_cann.jsonl'
OUT = r'build\cb01\extintel\_rival_design'
os.makedirs(OUT, exist_ok=True)

seen = {}
with io.open(SRC, 'r', encoding='utf-8', errors='replace') as f:
    for line in f:
        if '08-7-radius' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        p = d.get('path') or ''
        if '08-7-radius' not in p:
            continue
        m = re.search(r'08-7-radius/([^/]+)/(.+)$', p)
        if not m:
            continue
        team, rel = m.group(1), m.group(2)
        content = d.get('content') or ''
        h = hashlib.md5(content.encode('utf-8')).hexdigest()[:8]
        key = (team, rel)
        if key in seen and seen[key][1] == h:
            continue
        seen[key] = (d.get('lines'), h)
        name = (team + '__' + rel.replace('/', '__'))
        with io.open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as g:
            g.write(content)
        print('%-70s lines=%-6s md5=%s bytes=%s' % (name, d.get('lines'), h, len(content)))

print('total unique:', len(seen))
