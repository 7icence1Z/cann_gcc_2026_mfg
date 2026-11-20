# -*- coding: utf-8 -*-
"""抽 code_cann.jsonl:3963 的 docs/202608/radius_task_doc.md，打印关键规格行。"""
import json, os, io

SRC = 'refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl'
OUT = 'build/radius_taskdoc'
os.makedirs(OUT, exist_ok=True)

rec = None
with io.open(SRC, encoding='utf-8') as f:
    for k, line in enumerate(f, 1):
        if k == 3963:
            rec = json.loads(line)
            break
assert rec is not None
print('keys =', sorted(rec.keys()))
path = rec.get('path') or rec.get('file_path') or rec.get('name')
content = rec.get('content') or rec.get('text') or rec.get('body') or ''
print('path =', path, '| bytes =', len(content.encode('utf-8')), '| lines =', content.count('\n') + 1)

dst = os.path.join(OUT, 'radius_task_doc.md')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(content)
b = open(dst, 'rb').read()
print('written %s  %dB crlf=%d' % (dst, len(b), b.count(b'\r\n')))

L = content.split('\n')
print('\n================ 全文行号索引（只印非空行前 90 字符）================')
for i, s in enumerate(L[:200], 1):
    s = s.rstrip()
    if s:
        print('%4d| %s' % (i, s[:90]))
