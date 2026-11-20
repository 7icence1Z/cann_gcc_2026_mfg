# -*- coding: utf-8 -*-
import hashlib

for p in ['build/refsdeep/REPORT.md', 'build/refsdeep/TRUNC_ORDER.md']:
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    fence = sum(1 for ln in t.split('\n') if ln.startswith('```'))
    print('%-34s %6d B  CR=%d  CRLF=%d  LF=%d  ctrl=%s  fence_lines=%d  md5=%s'
          % (p, len(b), b.count(b'\r'), b.count(b'\r\n'), b.count(b'\n'),
             ctrl or 'none', fence, hashlib.md5(b).hexdigest()))
