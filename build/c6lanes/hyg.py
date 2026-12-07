# -*- coding: utf-8 -*-
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FILES = [
    r'build\copack\_in\c6\SPEC.md',
    r'build\copack\_in\c6\radius.cpp',
    r'ops\radius\v2586-c6lanes\NOTES.md',
    r'ops\radius\v2586-c6lanes\op_kernel\radius.cpp',
]
for rel in FILES:
    p = os.path.join(ROOT, rel)
    b = open(p, 'rb').read()
    t = b.decode('utf-8', 'replace')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-46s %7d B  %5d L  crlf=%d cr=%d ufffd=%d ctrl=%d brace=%d md5=%s'
          % (rel, len(b), b.count(b'\n'), t.count('\r\n'), len(t) - len(t.replace('\r', '')) - t.count('\r\n'),
             t.count('\ufffd'), len(ctrl), t.count('{') - t.count('}'), hashlib.md5(b).hexdigest()))
for rel in FILES[:1]:
    t = io.open(os.path.join(ROOT, rel), encoding='utf-8', newline='').read()
    for key in ('v1730', 'v2088', '6b09116c85ad43bbe0736805', '6b0d02d185ad43bbe0714e63', 'Σnq', 'ok/40', '150'):
        print('  has %-24s %s' % (key, key in t))
