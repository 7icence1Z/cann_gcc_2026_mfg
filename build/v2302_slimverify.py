# -*- coding: utf-8 -*-
"""[v2302] 瘦身后回归：证明"只删注释"——去注释+去空行后的代码哈希必须与瘦身前逐字相同。"""
import hashlib
import io

P = 'ops/radius/v2302-flat-idx-dynnb/op_kernel/radius.cpp'
raw = io.open(P, 'rb').read()
lines = raw.split(b'\n')
out = []
for L in lines:
    j = L.find(b'//')
    if j >= 0:
        L = L[:j]
    L = L.rstrip()
    if L.strip() == b'':
        continue
    out.append(L)
h = hashlib.sha256(b'\n'.join(out)).hexdigest()
print('size    =', len(raw))
print('codehash=', h[:16])
print('EXPECT  = 12fbff931b46d92f   =>', 'OK' if h[:16] == '12fbff931b46d92f' else 'MISMATCH!')
