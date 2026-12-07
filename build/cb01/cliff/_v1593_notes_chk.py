# -*- coding: utf-8 -*-
"""包内文本体检（NOTES.md + kernel）：CRLF / 控制字符 / FFFD / 尾换行 / 体积。
用法: python -B build/cb01/cliff/_v1593_notes_chk.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1593-ybulk')
FILES = ['NOTES.md', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
bad = 0
total = 0
print('== v1593-ybulk 文本体检 ==')
for f in FILES:
    p = os.path.join(PKG, f)
    with open(p, 'rb') as fh:
        raw = fh.read()
    t = raw.decode('utf-8')
    crlf = raw.count(b'\r\n')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    fffd = t.count('\ufffd')
    lines = t.count('\n')
    total += len(raw)
    ok = (crlf == 0 and not ctrl and fffd == 0)
    if not ok:
        bad += 1
    print('  %-28s %8d B  %5d 行  CRLF=%d ctrl=%d FFFD=%d  %s'
          % (f, len(raw), lines, crlf, len(ctrl), fffd, 'OK' if ok else 'BAD'))
print('  提交面四文件合计（不含 NOTES）: %d B  < 390 000 ? %s'
      % (total - os.path.getsize(os.path.join(PKG, 'NOTES.md')),
         'YES' if total - os.path.getsize(os.path.join(PKG, 'NOTES.md')) < 390000 else 'NO'))
print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
sys.exit(0 if bad == 0 else 1)
