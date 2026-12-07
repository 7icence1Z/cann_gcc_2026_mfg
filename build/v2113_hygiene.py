# -*- coding: utf-8 -*-
import os, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'ops/radius/v2113-c4-csr-fast/NOTES.md'
b = open(p, 'rb').read()
s = b.decode('utf-8')
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('NOTES.md bytes=%d chars=%d CR=%d ctrl=%d fences=%d'
      % (len(b), len(s), b.count(b'\r'), len(ctrl), s.count(chr(96)*3)))
print('--- package listing ---')
tot = 0
for root, _d, fs in os.walk('ops/radius/v2113-c4-csr-fast'):
    for f in sorted(fs):
        fp = os.path.join(root, f)
        n = os.path.getsize(fp)
        bb = open(fp, 'rb').read()
        print('%-44s %7d  crlf=%d' % (fp.replace('\\', '/'), n, bb.count(b'\r\n')))
        if not f.endswith('NOTES.md'):
            tot += n
print('UPLOAD4 sum = %d  (limit 399360)' % tot)
