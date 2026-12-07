# -*- coding: utf-8 -*-
"""交付物自检：字节/行数/md5/CRLF/控制字符/U+FFFD。只读，不改任何文件。"""
import hashlib
import io
import pathlib
import sys

FILES = [
    'build/mscensus/REPORT.md',
    'build/mscensus/lanecensus.py',
    'ops/radius/v2558-mscensus/NOTES.md',
]

bad = 0
for rel in FILES:
    p = pathlib.Path(rel)
    if not p.exists():
        print('MISSING %s' % rel)
        bad += 1
        continue
    b = p.read_bytes()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    fffd = t.count('\ufffd')
    print('%-40s bytes=%-8d lines=%-5d md5=%s CRLF=%d ctrl=%d U+FFFD=%d'
          % (rel, len(b), t.count('\n'), hashlib.md5(b).hexdigest(), crlf, len(ctrl), fffd))
    if crlf or ctrl or fffd:
        bad += 1

# 台账口径：正文里不许出现无出处的旧单价 280
rep = pathlib.Path('build/mscensus/REPORT.md').read_text(encoding='utf-8')
for tok in ['280 cycle', '8.5 cycle', '15 cycle']:
    if tok in rep:
        print('WARN 出现旧单价字样: %s' % tok)

print('SELFCHECK %s' % ('OK' if bad == 0 else 'FAIL(%d)' % bad))
sys.exit(0 if bad == 0 else 1)
