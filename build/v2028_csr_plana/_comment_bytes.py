# -*- coding: utf-8 -*-
"""统计 v2028 新增注释的字节占用，便于按需瘦身（不改文件）。"""
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
p = os.path.join(ROOT, 'ops', 'radius', 'v2028-csr-plana', 'op_kernel', 'radius.cpp')
s = io.open(p, 'r', encoding='utf-8', newline='').read()
lines = s.split('\n')
tot = 0
cur = 0
runs = []
for i, ln in enumerate(lines):
    is_new = ('v2028' in ln)
    if is_new:
        cur += len(ln.encode('utf-8')) + 1
    else:
        if cur:
            runs.append((i, cur))
            tot += cur
            cur = 0
if cur:
    runs.append((len(lines), cur))
    tot += cur
for end, nb in runs:
    print('end line %5d  %6d B' % (end, nb))
print('marked(v2028) comment bytes total = %d' % tot)

# 纯注释行总字节（含历史）
cb = 0
for ln in lines:
    t = ln.strip()
    if t.startswith('//'):
        cb += len(ln.encode('utf-8')) + 1
print('all //-line bytes = %d  (file %d B)' % (cb, len(s.encode('utf-8'))))
