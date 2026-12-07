# -*- coding: utf-8 -*-
"""[v2307] 体积瘦身：只删整行 `//` 注释（保留 [v2302]/[v2303]/[v2304] 标记行），
删前后用「去注释+去空行」代码哈希证明可执行代码零变化。目标 kernel <= 355150 B。"""
import hashlib
import io
import sys

P = 'ops/radius/v2307-c4c6-combo/op_kernel/radius.cpp'
TARGET = 355150
raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw
lines = raw.split(b'\n')
print('before %d B / %d lines' % (len(raw), len(lines)))


def normcode(ls):
    out = []
    for L in ls:
        j = L.find(b'//')
        if j >= 0:
            L = L[:j]
        L = L.rstrip()
        if L.strip() == b'':
            continue
        out.append(L)
    return hashlib.sha256(b'\n'.join(out)).hexdigest()


h0 = normcode(lines)
KEEP = (b'[v2302]', b'[v2303]', b'[v2304]')

drop = set()
saved = 0
RANGES = [(5100, 5345), (4880, 5100), (4700, 4880), (5345, 5480), (4550, 4700)]
for a, b in RANGES:
    for i in range(a - 1, min(b - 1, len(lines))):
        if i in drop:
            continue
        S = lines[i].strip()
        if not S.startswith(b'//'):
            continue
        if any(k in lines[i] for k in KEEP):
            continue
        drop.add(i)
        saved += len(lines[i]) + 1
    print('  累积可删 %d B (range %d-%d)' % (saved, a, b))
    if len(raw) - saved <= TARGET:
        break

print('删除 %d 行 / %d B' % (len(drop), saved))
keep = [L for i, L in enumerate(lines) if i not in drop]
out = b'\n'.join(keep)
h1 = normcode(out.split(b'\n'))
print('codehash %s -> %s  %s' % (h0[:16], h1[:16], 'OK' if h0 == h1 else 'MISMATCH'))
if h0 != h1:
    sys.exit(1)
io.open(P, 'wb').write(out)
print('after %d B (kernel 目标 %d)' % (len(out), TARGET))
