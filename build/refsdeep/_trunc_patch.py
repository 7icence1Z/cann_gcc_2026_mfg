# -*- coding: utf-8 -*-
"""Patch: replace the placeholder hash in _trunc.py's MD with the real md5/size."""
import io, re

p = 'build/refsdeep/_trunc.py'
s = io.open(p, encoding='utf-8', newline='').read()
if '__GOLDHASH__' not in s:
    s = s.replace(
        u'本仓逐字节副本 2264 B，sha256 `df63633b\u2026f697c76c6`（出处见',
        u'本仓逐字节副本 `__GOLDHASH__`（出处见')
    s = s.replace(
        "dst = os.path.join('build', 'refsdeep', 'TRUNC_ORDER.md')",
        "gm = hashlib.md5(open(GOLD, 'rb').read()).hexdigest()\n"
        "gsz = os.path.getsize(GOLD)\n"
        "MD = MD.replace('__GOLDHASH__', '%d B, md5=%s' % (gsz, gm))\n"
        "assert '__GOLDHASH__' not in MD\n"
        "dst = os.path.join('build', 'refsdeep', 'TRUNC_ORDER.md')")
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('patched')
else:
    print('already patched')
