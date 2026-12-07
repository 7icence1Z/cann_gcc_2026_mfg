# -*- coding: utf-8 -*-
"""v1991 交付卫生自检：编码/控制字符/CRLF + 包内 4 文件体积。"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FILES = [
    'ops/radius/v1991-c5-nc80/NOTES.md',
    'ops/radius/v1991-c5-nc80/op_host/radius.cpp',
    'ops/radius/v1991-c5-nc80/op_kernel/radius.cpp',
    'ops/radius/v1991-c5-nc80/op_kernel/radius_tiling.h',
    'ops/radius/v1991-c5-nc80/op_kernel/tiling_key_radius.h',
    'build/v1991_metric/tb3count.py',
]
bad = 0
for rel in FILES:
    b = open(os.path.join(ROOT, rel), 'rb').read()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    crlf = b.count(b'\r\n')
    print('%-52s %8d B  crlf=%d  ctrl=%d' % (rel, len(b), crlf, len(ctrl)))
    if crlf or ctrl:
        bad += 1
sub = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
       'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
tot = sum(os.path.getsize(os.path.join(ROOT, 'ops/radius/v1991-c5-nc80', f)) for f in sub)
print('4 文件合计 = %d B（上限 390 KB = 399360 B）⇒ %s' % (tot, 'OK' if tot < 399360 else '超限'))
print('RESULT:', 'HYGIENE OK' if bad == 0 and tot < 399360 else 'FAIL')
