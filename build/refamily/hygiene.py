# -*- coding: utf-8 -*-
# build/refamily/hygiene.py -- 交付物字节体检（CRLF / 控制字符 / 大小）
import io
import os

FILES = [
    'build/refamily/REPORT.md',
    'build/refamily/model.py',
    'build/refamily/model_out.txt',
    'build/refamily/probe_cube_fp32.py',
    'build/refamily/probe_cube_out.txt',
    'ops/radius/v994-nbpipe/NOTES.md',
    'ops/radius/v994-nbpipe/op_kernel/radius.cpp',
    'ops/radius/v994-nbpipe/op_host/radius.cpp',
    'ops/radius/v994-nbpipe/op_kernel/radius_tiling.h',
    'ops/radius/v994-nbpipe/op_kernel/tiling_key_radius.h',
]

bad = 0
for p in FILES:
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    crlf = b.count(b'\r\n')
    ok = (crlf == 0 and not ctrl)
    bad += 0 if ok else 1
    print('%-52s %7d B  crlf=%-3d ctrl=%-2d %s' % (p, len(b), crlf, len(ctrl),
                                                    'OK' if ok else 'BAD ' + str(ctrl[:4])))

k = 'ops/radius/v994-nbpipe/op_kernel/radius.cpp'
disk = os.path.getsize(k)
print('\nkernel source %d B  (< 390 KB limit: %s)' % (disk, disk < 390 * 1024))
print('files in v994-nbpipe = %d (4 upload + NOTES.md)' % sum(len(f) for _, _, f in os.walk('ops/radius/v994-nbpipe')))
print('RESULT:', 'HYGIENE OK' if bad == 0 else 'HYGIENE BAD (%d)' % bad)
