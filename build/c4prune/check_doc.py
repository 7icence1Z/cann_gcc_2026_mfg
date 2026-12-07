# -*- coding: utf-8 -*-
# check_doc.py — 体检本目录文本：字节/行/CRLF/裸 CR/U+FFFD/控制字符
import hashlib
import io
import os
import sys

FILES = [
    'build/c4prune/REFUTATION.md',
    'build/c4prune/geom_exact.py',
    'build/c4prune/score_calc.py',
]


def main():
    for f in FILES:
        b = open(f, 'rb').read()
        t = b.decode('utf-8')
        crlf = b.count(b'\r\n')
        bare_cr = b.count(b'\r') - crlf
        fffd = t.count('\ufffd')
        ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
        md5 = hashlib.md5(b).hexdigest()
        print('%-32s %7d B %5d lines CRLF=%d bareCR=%d FFFD=%d ctrl=%d md5=%s'
              % (f, len(b), t.count('\n'), crlf, bare_cr, fffd, len(ctrl), md5))
        if ctrl:
            print('  CTRL CHARS:', [hex(ord(c)) for c in ctrl[:20]])


if __name__ == '__main__':
    main()
