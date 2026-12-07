# -*- coding: utf-8 -*-
import filecmp
import hashlib
import io
import os
import re

K = 'ops/radius/v551-segwide/op_kernel/radius.cpp'
N = 'ops/radius/v551-segwide/NOTES.md'
t = io.open(K, encoding='utf-8', newline='').read()
n = io.open(N, encoding='utf-8', newline='').read()
print('kernel md5', hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper(), os.path.getsize(K))
print('notes  bytes', os.path.getsize(N), 'lines', n.count('\n') + 1)
print('placeholders left:', re.findall(r'__[A-Za-z0-9_]+__', n.replace('__gm__', '')))
print('24hex sid-like:', re.findall(r'(?<![0-9a-fA-F])[0-9a-fA-F]{24}(?![0-9a-fA-F])', n))
print('UNVERIFIED count:', n.count('UNVERIFIED'))
print('has 未发:', '未发' in n)
a = 'ops/radius/v545-segvec2'
b = 'ops/radius/v551-segwide'
fa = sorted(os.listdir(a))
fb = sorted(os.listdir(b))
print('same top list:', fa == fb, '' if fa == fb else (fa, fb))
for root, ds, fs in os.walk(a):
    for f in fs:
        p = os.path.join(root, f)
        q = p.replace(a, b, 1)
        if not os.path.exists(q):
            print('MISSING', q)
        elif not filecmp.cmp(p, q, shallow=False):
            print('DIFF   ', q.replace(os.sep, '/'))
