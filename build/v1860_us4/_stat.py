# -*- coding: utf-8 -*-
"""一次性体检：本包关键文件的字节数 / md5 / CRLF（只读，不改任何文件）。"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKGS = ['v1860-c2direct', 'v1791-small-direct-gm']
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'NOTES.md']
for pkg in PKGS:
    print('==', pkg)
    for f in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', pkg, f)
        if not os.path.isfile(p):
            print('   %-32s (missing)' % f)
            continue
        b = open(p, 'rb').read()
        print('   %-32s %7d B  md5 %s  CRLF=%d' % (f, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
