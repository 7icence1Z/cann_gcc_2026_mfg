# -*- coding: utf-8 -*-
import hashlib, os
d = r'D:\cann_gcc_2026_mfg\ops\radius\v2114-c6-csr-true'
for dp, _, fs in os.walk(d):
    for f in sorted(fs):
        q = os.path.join(dp, f)
        b = open(q, 'rb').read()
        print('%-30s %7d %s crlf=%d' % (os.path.relpath(q, d), len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))