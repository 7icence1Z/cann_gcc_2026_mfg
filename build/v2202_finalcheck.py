# -*- coding: utf-8 -*-
"""v2202 终检：新包 5 个文件的字节/换行/控制字符，父包与源包 md5 未被改动。"""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2202-c5-cidfold')
FILES = [
    ('op_host/radius.cpp', '3a9117f4cbec71b55c9dc38203abcd38'),
    ('op_kernel/radius.cpp', '9aa1f389486ca725695c75c85960a07e'),
    ('op_kernel/radius_tiling.h', '1036a15004028cf2b3069319c56a7618'),
    ('op_kernel/tiling_key_radius.h', 'afada4ae46bf3485043760dd0bd40bde'),
]
total = 0
for rel, want in FILES:
    p = os.path.join(PKG, rel)
    b = open(p, 'rb').read()
    total += len(b)
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r')
    ctrl = [c for c in b if c < 0x20 and c not in (0x0A, 0x09)]
    md5 = hashlib.md5(b).hexdigest()
    print('%-32s %7d B  md5=%s  %s  CRLF=%d CR=%d ctrl=%d  lines=%d'
          % (rel, len(b), md5, 'OK' if md5 == want else 'DIFF!', crlf, cr, len(ctrl), b.count(b'\n')))
print('4 文件合计 %d B / 390000（余 %d）' % (total, 390000 - total))

nb = open(os.path.join(PKG, 'NOTES.md'), 'rb').read()
ctrl = [c for c in nb if c < 0x20 and c not in (0x0A, 0x09)]
print('NOTES.md %d B  CRLF=%d CR=%d ctrl=%d lines=%d'
      % (len(nb), nb.count(b'\r\n'), nb.count(b'\r'), len(ctrl), nb.count(b'\n')))

print('包内文件：')
for dirpath, dirnames, filenames in os.walk(PKG):
    for f in sorted(filenames):
        print('   ', os.path.relpath(os.path.join(dirpath, f), PKG))

for other in ['v2192-ms-tail3del/op_kernel/radius.cpp',
              'v2174-add-i32-cid/op_kernel/radius.cpp',
              'v2136-c2-thin-unlock/op_kernel/radius.cpp']:
    p = os.path.join(ROOT, 'ops', 'radius', other)
    print('%-46s md5=%s' % (other, hashlib.md5(open(p, 'rb').read()).hexdigest()))
