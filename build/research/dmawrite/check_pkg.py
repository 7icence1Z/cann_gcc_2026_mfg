#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v329 交付前体检：字节数 / CRLF / 控制字符 / md5。"""
import hashlib
import io
import os

FILES = [
    'ops/radius/v329-dmawrite/op_kernel/radius.cpp',
    'ops/radius/v329-dmawrite/op_kernel/radius_tiling.h',
    'ops/radius/v329-dmawrite/op_kernel/tiling_key_radius.h',
    'ops/radius/v329-dmawrite/op_host/radius.cpp',
    'ops/radius/v329-dmawrite/NOTES.md',
    'ops/radius/v329-dmawrite/README.md',
    'refs/v329-dmawrite/EVIDENCE.md',
    'build/research/dmawrite/sim.cpp',
    'build/research/dmawrite/eqv_main.inc',
    'build/research/dmawrite/run_sim.py',
    'build/research/dmawrite/apply_kernel.py',
]
tot = 0
bad = 0
for f in FILES:
    b = open(f, 'rb').read()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    lone_cr = b.count(b'\r') - crlf
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    tot += len(b)
    flag = ''
    if crlf or lone_cr or ctrl or (b[:3] == b'\xef\xbb\xbf'):
        flag = '  <<< BAD'
        bad += 1
    print('%7d B  crlf=%d cr=%d ctrl=%d  %s  md5=%s%s' % (
        len(b), crlf, lone_cr, len(ctrl), hashlib.md5(b).hexdigest()[:12], f, flag))
    if ctrl:
        print('    ctrl chars:', ctrl[:8])
print('-' * 72)
print('合计 %d B / %d 个文件；异常 %d 个' % (tot, len(FILES), bad))
up = sum(len(open(f, 'rb').read()) for f in FILES[:4])
print('上传面 4 个文件合计 %d B（悬崖 390 KB）' % up)
