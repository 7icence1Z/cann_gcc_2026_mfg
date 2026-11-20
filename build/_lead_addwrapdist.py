# -*- coding: utf-8 -*-
"""加 wrap-attrlocal-global-dist（环绕池 + 最近 K + 距离序发射）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

old = """    cells.append(dict(name='wrap-pxbatch-global-distidx', window='wrap',"""
new = """    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',
                      excl='attrlocal', jframe='global', order='dist',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='the K NEAREST, emitted in distance order'))
    cells.append(dict(name='wrap-pxbatch-global-distidx', window='wrap',"""
assert src.count(old) == 1
src = src.replace(old, new)

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))

import sys
sys.path.insert(0, 'tools')
import radius_ref as R
print('MATRIX =', len(R.MATRIX))
print([c['name'] for c in R.MATRIX if ('dist' in c['name'] and ('wrap' in c['name'] or 'full' in c['name']))])
