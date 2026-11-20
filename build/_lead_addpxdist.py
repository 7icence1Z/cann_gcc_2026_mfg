# -*- coding: utf-8 -*-
"""加 wrap-pxbatch-global-distidx（px 落批 + 最近 K 再按 j 升序）供 v227 用。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

old = """    for _w, _o, _x in (('wrap', 'scan', 'attrlocal'), ('closed', 'scan', 'attr')):"""
new = """    cells.append(dict(name='wrap-pxbatch-global-distidx', window='wrap',
                      excl='attrlocal', jframe='global', order='distidx',
                      beyond='empty', batch='px', start='px', fill=FILL,
                      note='ptr_x batch map + the K NEAREST, emitted ascending j'))
    for _w, _o, _x in (('wrap', 'scan', 'attrlocal'), ('closed', 'scan', 'attr')):"""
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
print([c['name'] for c in R.MATRIX if 'pxbatch' in c['name']])
