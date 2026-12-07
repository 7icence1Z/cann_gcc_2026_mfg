# -*- coding: utf-8 -*-
"""本目录交付物字节体检：CRLF=0 / 裸 CR=0 / BOM=False / U+FFFD=0 / 控制字符=0。"""
import pathlib
import sys

bad = 0
for p in sorted(pathlib.Path('build/c3ops').glob('*')):
    if p.suffix not in ('.md', '.py'):
        continue
    b = p.read_bytes()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    bom = b.startswith(b'\xef\xbb\xbf')
    t = b.decode('utf-8')
    fffd = t.count('\ufffd')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    ok = (crlf == 0 and cr == 0 and not bom and fffd == 0 and not ctrl)
    bad += 0 if ok else 1
    print('%-28s %7d B  CRLF=%d CR=%d BOM=%s FFFD=%d CTRL=%d  %s'
          % (p.name, len(b), crlf, cr, bom, fffd, len(ctrl), 'OK' if ok else 'BAD'))
print('RESULT: ' + ('ALL OK' if bad == 0 else '%d BAD' % bad))
sys.exit(1 if bad else 0)
