# -*- coding: utf-8 -*-
"""[v2302] 瘦身：只删整行 `//` 注释（不碰任何代码行），删前后用「去注释+去空行」哈希证明代码零变化。"""
import hashlib
import io
import re
import sys

P = 'ops/radius/v2302-flat-idx-dynnb/op_kernel/radius.cpp'
raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw, 'CRLF!'
assert raw[:3] != b'\xef\xbb\xbf', 'BOM!'
lines = raw.split(b'\n')
print('before %d B, %d lines' % (len(raw), len(lines)))


def normcode(ls):
    out = []
    for L in ls:
        s = L
        j = s.find(b'//')
        if j >= 0:
            s = s[:j]
        s = s.rstrip()
        if s.strip() == b'':
            continue
        out.append(s)
    return hashlib.sha256(b'\n'.join(out)).hexdigest()


h0 = normcode(lines)

# 逗号分隔的闭开区间（1-based 展示，内部按 0-based 切片）
RANGES = [(5631, 6126), (6117, 6147)]
drop = set()
for a, b in RANGES:
    for i in range(a - 1, b - 1):
        if lines[i].strip().startswith(b'//'):
            drop.add(i)
print('将删除整行注释 %d 行 / %d B'
      % (len(drop), sum(len(lines[i]) + 1 for i in drop)))

keep = [L for i, L in enumerate(lines) if i not in drop]
out = b'\n'.join(keep)
h1 = normcode(out.split(b'\n'))
print('code-hash before =', h0[:16])
print('code-hash after  =', h1[:16])
if h0 != h1:
    print('!!! 代码变了，拒绝写入')
    sys.exit(1)
with io.open(P, 'wb') as f:
    f.write(out)
print('after  %d B  (节省 %d B)' % (len(out), len(raw) - len(out)))
