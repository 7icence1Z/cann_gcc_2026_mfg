# -*- coding: utf-8 -*-
"""Rewrite the self-check block of build/stagetimer_REPORT.md with fresh readings."""
import hashlib, re

P = r'D:\cann_gcc_2026_mfg\build\stagetimer_REPORT.md'
raw = open(P, 'rb').read()
txt = raw.decode('utf-8')

# cut the trailing self-check fenced block (starts with '\n```\nfile              = ')
i = txt.rindex('\n```\nfile              = ')
prefix = txt[:i + 1]           # keep the newline that precedes the block
pb = prefix.encode('utf-8')
pmd5 = hashlib.md5(pb).hexdigest()

body = (
    '```\n'
    'file              = build/stagetimer_REPORT.md\n'
    'newline           = LF (CRLF count = %02d)\n'
    'U+FFFD count      = %02d\n'
    'control-char count= %02d   (ord<0x20 and not \\n/\\t)\n'
    'BOM               = none\n'
    'body_bytes        = %08d   (everything above this block)\n'
    'body_md5          = %s\n'
    'total_bytes       = %08d   (body + this block)\n'
    '```\n'
) % (txt.count('\r\n'), txt.count('\ufffd'),
     sum(1 for c in txt if ord(c) < 0x20 and c not in '\n\t'),
     len(pb), pmd5, 0)

total = len(pb) + len(body.encode('utf-8'))
for _ in range(4):
    body = body.replace('total_bytes       = %08d' % (0 if _ == 0 else total),
                        'total_bytes       = %08d' % total)
    nt = len(pb) + len(body.encode('utf-8'))
    if nt == total:
        break
    total = nt
body = body.replace('total_bytes       = %08d' % 0, 'total_bytes       = %08d' % total)
final = prefix + body
open(P, 'wb').write(final.encode('utf-8'))

r2 = open(P, 'rb').read()
t2 = r2.decode('utf-8')
print('bytes      :', len(r2))
print('md5(file)  :', hashlib.md5(r2).hexdigest())
print('body_bytes :', len(pb), 'body_md5:', pmd5)
print('CRLF       :', r2.count(b'\r\n'))
print('FFFD       :', t2.count('\ufffd'))
print('ctrl       :', sum(1 for c in t2 if ord(c) < 0x20 and c not in '\n\t'))
print('BOM        :', r2.startswith(b'\xef\xbb\xbf'))
print('tail_ok    :', t2.rstrip().endswith('```'))
