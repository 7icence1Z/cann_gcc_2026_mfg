# -*- coding: utf-8 -*-
"""交付前的最后一遍指纹 + 残留检查（只读，不改任何文件）。"""
import hashlib
import io
import os
import re

OPS = 'ops/radius'
for d in ('v347-densefp16', 'v346-gridfp16'):
    p = os.path.join(OPS, d, 'op_kernel/radius.cpp')
    b = io.open(p, 'rb').read()
    t = b.decode('utf-8')
    f = {
        'md5': hashlib.md5(b).hexdigest().upper(),
        'bytes': len(b),
        'crlf': t.count('\r\n'),
        'lines': t.count('\n'),
        'CVI(ix, uint': len(re.findall(r'CreateVecIndex\(ix,', t)),
        'GatherMask(sel, ix, ': len(re.findall(r'GatherMask\(sel, ix, ', t)),
        'ReinterpretCast': len(re.findall(r'ReinterpretCast', t)),
        'CMPMODE::GT': len(re.findall(r'CMPMODE::GT', t)),
        'CMPMODE::LE': len(re.findall(r'CMPMODE::LE', t)),
        'ixs uses': len(re.findall(r'\bixs\b', t)),
        'uint32 CreateVecIndex': len(re.findall(r'CreateVecIndex\([^,]+,\s*\(uint32_t\)', t)),
    }
    print(d, ' '.join('%s=%s' % kv for kv in f.items()))
    tot = 0
    n = 0
    for root, _, files in os.walk(os.path.join(OPS, d)):
        for fn in files:
            tot += os.path.getsize(os.path.join(root, fn))
            n += 1
    print('   package total %d B / %d files' % (tot, n))
