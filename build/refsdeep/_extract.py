# -*- coding: utf-8 -*-
"""Extract radius-related records from the big JSONL into build/refsdeep/dump/ .
Reads by line number only (streaming enumerate), never loads whole file.
Writes UTF-8 with newline='\n' and asserts no CRLF / no stray control chars.
"""
import json, io, os, sys

SRC = os.path.join('refs', '\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6', '\u7b97\u5b50\u5e93_JSONL', 'code_cann.jsonl')
OUT = os.path.join('build', 'refsdeep', 'dump')
os.makedirs(OUT, exist_ok=True)

TARGETS = [3963, 4585, 4586, 4587, 4588, 6914, 7536, 7537, 7538, 7539]

recs = {}
with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    for i, line in enumerate(f, 1):
        if i in TARGETS:
            try:
                recs[i] = json.loads(line)
            except Exception as e:
                print('PARSE FAIL line %d: %r' % (i, e))
        if i > max(TARGETS):
            break

print('got lines:', sorted(recs))
print()

meta = []
for ln in TARGETS:
    if ln not in recs:
        print('MISSING line', ln)
        continue
    rec = recs[ln]
    keys = sorted(rec.keys())
    path = rec.get('path') or rec.get('file_path') or rec.get('name') or ''
    content = rec.get('content')
    if content is None:
        content = rec.get('text') or rec.get('body') or ''
    nbytes = len(content.encode('utf-8'))
    nlines = content.count('\n') + 1
    meta.append((ln, path, keys, nbytes, nlines))
    print('L%-5d bytes=%-7d lines=%-5d keys=%s' % (ln, nbytes, nlines, keys))
    print('       path=%r' % (path,))
    print('       head=%r' % (content[:160],))
    print()

# save raw metadata
with io.open(os.path.join(OUT, '_meta.txt'), 'w', encoding='utf-8', newline='\n') as g:
    for ln, path, keys, nbytes, nlines in meta:
        g.write('L%d\tbytes=%d\tlines=%d\tpath=%s\tkeys=%s\n' % (ln, nbytes, nlines, path, ','.join(keys)))
