# -*- coding: utf-8 -*-
"""体检：NOTES.md 与 4 个上传文件的换行/控制字符/体积。"""
import os

R = r'D:\cann_gcc_2026_mfg'
pkg = os.path.join(R, 'ops', 'radius', 'v2471-c6ydma')
FILES = ['NOTES.md', 'op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
for rel in FILES:
    b = open(os.path.join(pkg, rel), 'rb').read()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-34s %8d B  CRLF=%d  BOM=%s  ctrl=%d  行=%d' % (
        rel, len(b), b.count(b'\r\n'), b[:3] == b'\xef\xbb\xbf', len(ctrl), t.count('\n')))
print()
print('UNVERIFIED 出现次数 =', open(os.path.join(pkg, 'NOTES.md'), encoding='utf-8').read().count('UNVERIFIED'))
