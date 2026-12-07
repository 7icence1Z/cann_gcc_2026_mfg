# -*- coding: utf-8 -*-
import glob
import io
import os

tot = 0
for p in glob.glob(r'ops/radius/v2003-c4c5-xband/**/*', recursive=True):
    if os.path.isfile(p):
        d = io.open(p, 'rb').read()
        tot += len(d)
        print('%8d  crlf=%d  %s' % (len(d), d.count(b'\r\n'), p))
print('TOTAL bytes = %d  (limit 390*1024 = %d)' % (tot, 390 * 1024))

p = r'ops/radius/v2003-c4c5-xband/NOTES.md'
d = io.open(p, 'rb').read()
print('NOTES crlf=%d  ctrl=%s' % (d.count(b'\r\n'),
                                  [hex(c) for c in d if c < 0x20 and c not in b'\n\t'][:6]))
t = io.open(p, encoding='utf-8').read()
print('NOTES chars=%d  backticks=%d (even=%s)' % (len(t), t.count('\x60'), t.count('\x60') % 2 == 0))
