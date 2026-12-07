# -*- coding: utf-8 -*-
"""交付前自检：CRLF / BOM / 裸控制字符 / 体积。"""
import io
import os
import sys

FILES = [
    'build/V2326_WRITEBACK_EVIDENCE.md',
    'build/v2319_c6stage.py',
]

bad = 0
for f in FILES:
    raw = open(f, 'rb').read()
    crlf = raw.count(b'\r\n')
    bom = 1 if raw.startswith(b'\xef\xbb\xbf') else 0
    txt = raw.decode('utf-8')
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    print('%-42s %8d B  CRLF=%-3d BOM=%d 裸控制符=%d'
          % (os.path.basename(f), len(raw), crlf, bom, len(ctrl)))
    if crlf or bom or ctrl:
        bad += 1
print('RESULT:', 'OK' if bad == 0 else 'FAIL')
sys.exit(1 if bad else 0)
