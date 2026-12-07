# -*- coding: utf-8 -*-
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
for p in ['v1930-us4-novs', 'v1943-us4-bd8']:
    for f in FILES:
        b = io.open(os.path.join(ROOT, 'ops', 'radius', p, f), 'rb').read()
        print('%-16s %-32s %7d %s crlf=%d' % (p, f, len(b),
                                              hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n')))


def cs(m, bn):
    return [((m * i) // bn, (m * (i + 1)) // bn) for i in range(bn)]


print()
for m in (20, 40, 64, 75, 128, 256, 511):
    for bn in (8, 20):
        s = [b - a for a, b in cs(m, bn) if a < b]
        print('m=%-4d bn=%-2d cores=%-2d nq=%d..%d  sum=%d  nq*k(32)=%d  nq*k(64)=%d'
              % (m, bn, len(s), min(s), max(s), sum(s), max(s) * 32, max(s) * 64))
