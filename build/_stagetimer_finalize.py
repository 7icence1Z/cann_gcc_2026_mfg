# -*- coding: utf-8 -*-
"""Finalize build/stagetimer_REPORT.md: fill self-check block with measured bytes/md5.

The md5 is reported for the *body* (everything before the self-check block) so the
value is not self-referential; the total byte count is exact.
"""
import hashlib, io, sys

P = r'D:\cann_gcc_2026_mfg\build\stagetimer_REPORT.md'

raw = open(P, 'rb').read()
assert not raw.startswith(b'\xef\xbb\xbf'), 'BOM present'
txt = raw.decode('utf-8')
assert '\ufffd' not in txt, 'U+FFFD present'

marker = '```\nSELFCHECK_PLACEHOLDER\n```\n'
idx = txt.index(marker)
prefix = txt[:idx]
pb = prefix.encode('utf-8')
pmd5 = hashlib.md5(pb).hexdigest()

# fixed-width fields => block length stable while solving for total
body = (
    '```\n'
    'file              = build/stagetimer_REPORT.md\n'
    'newline           = LF (CRLF count = %d)\n'
    'U+FFFD count      = %d\n'
    'control-char count= %d   (ord<0x20 and not \\n/\\t)\n'
    'BOM               = none\n'
    'body_bytes        = %08d   (everything above this block)\n'
    'body_md5          = %s\n'
    'total_bytes       = %08d   (body + this block)\n'
    '```\n'
) % (txt.count('\r\n'), txt.count('\ufffd'),
     sum(1 for c in txt if ord(c) < 0x20 and c not in '\n\t'),
     len(pb), pmd5, 0)

# solve total length (numeric field width fixed at 8)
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

# --- verify the written file ---
raw2 = open(P, 'rb').read()
t2 = raw2.decode('utf-8')
print('bytes      :', len(raw2))
print('md5(file)  :', hashlib.md5(raw2).hexdigest())
print('body_bytes :', len(pb), 'body_md5:', pmd5)
print('CRLF       :', raw2.count(b'\r\n'))
print('FFFD       :', t2.count('\ufffd'))
print('ctrl(<0x20, not \\n\\t):', sum(1 for c in t2 if ord(c) < 0x20 and c not in '\n\t'))
print('BOM        :', raw2.startswith(b'\xef\xbb\xbf'))
