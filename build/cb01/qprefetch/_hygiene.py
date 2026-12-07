# -*- coding: utf-8 -*-
"""[qprefetch] 只读体检：体积 / md5 / CRLF / 控制字符（AGENTS §7.1b/1c 纪律）。"""
import hashlib
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')

FILES = [
    'ops/radius/v1350-qprefetch/op_kernel/radius.cpp',
    'ops/radius/v1350-qprefetch/op_host/radius.cpp',
    'ops/radius/v1350-qprefetch/op_kernel/radius_tiling.h',
    'ops/radius/v1350-qprefetch/op_kernel/tiling_key_radius.h',
    'ops/radius/v1220-cellqy/op_kernel/radius.cpp',
    'ops/radius/v940-c2vec/op_kernel/radius.cpp',
    'ops/radius/v1340-usprep/op_kernel/radius.cpp',
]

for p in FILES:
    b = pathlib.Path(p).read_bytes()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('{:<52} {:>7} B  md5={}  CRLF={}  ctrl={}  lines={}'.format(
        p, len(b), hashlib.md5(b).hexdigest().upper(),
        b.count(b'\r\n'), len(ctrl), t.count('\n')))
