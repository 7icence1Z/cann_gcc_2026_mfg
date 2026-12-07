# -*- coding: utf-8 -*-
"""build/c4pool 交付自检：字节/行数/md5/CRLF/控制字符/U+FFFD。只读输入，写 SELFCHECK.txt。"""
import hashlib
import os
import sys

D = os.path.dirname(os.path.abspath(__file__))
FILES = ['REPORT.md', 'GATE_v2502.txt', 'LANE_v2502.txt']

out = []
out.append('c4pool 交付自检  (python %s)' % sys.version.split()[0])
out.append('%-18s %10s %7s %-32s %5s %5s %4s' % ('file', 'bytes', 'lines', 'md5', 'crlf', 'ctrl', 'fffd'))
bad = 0
for name in FILES:
    p = os.path.join(D, name)
    if not os.path.exists(p):
        out.append('%-18s MISSING' % name)
        bad += 1
        continue
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    ctrl = sum(1 for c in t if ord(c) < 0x20 and c not in '\n\t')
    fffd = t.count('\ufffd')
    bom = b[:3] == b'\xef\xbb\xbf'
    if crlf or ctrl or fffd or bom:
        bad += 1
    out.append('%-18s %10d %7d %-32s %5d %5d %4d%s' % (
        name, len(b), t.count('\n'), hashlib.md5(b).hexdigest(), crlf, ctrl, fffd,
        '  BOM!' if bom else ''))
out.append('')
out.append('RESULT: %s' % ('OK' if bad == 0 else 'FAIL'))

txt = '\n'.join(out) + '\n'
open(os.path.join(D, 'SELFCHECK.txt'), 'w', encoding='utf-8', newline='\n').write(txt)
print(txt, end='')
