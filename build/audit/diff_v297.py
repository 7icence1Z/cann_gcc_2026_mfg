# -*- coding: utf-8 -*-
"""v296 -> v297 kernel diff + hygiene check."""
import io, difflib, hashlib, sys

def rd(p):
    return io.open(p, 'r', encoding='utf-8', newline='').read()

a = rd('ops/radius/v296-ptrxtail/op_kernel/radius.cpp')
bp = 'ops/radius/v297-row0localx/op_kernel/radius.cpp'
b = rd(bp)
print('v297 bytes=%d md5=%s CR=%d' % (len(b.encode('utf-8')), hashlib.md5(b.encode('utf-8')).hexdigest(), b.count('\r')))
print('pytrue left =', b.count('pytrue'))
print('write sites  =', b.count('o0[slot + cnt] = probe ? (i - xb) : i;'))
print('probe refs   =', b.count('probe'))
d = list(difflib.unified_diff(a.split('\n'), b.split('\n'), 'v296', 'v297', lineterm='', n=0))
print('--- diff %d lines ---' % len(d))
for l in d:
    print(l[:160])
ctrl = [c for c in b if ord(c) < 0x20 and c not in '\n\t']
print('control chars:', ctrl)
