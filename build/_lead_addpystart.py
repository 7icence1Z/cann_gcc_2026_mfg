# -*- coding: utf-8 -*-
"""加 wrap-pystart-global-scan（环绕池 + 起点用 ptr_y[b] + 全局名 + 扫描序）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

old = """    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',"""
new = """    cells.append(dict(name='wrap-pystart-global-scan', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='py', fill=FILL,
                      note='wrap pool but the scan start comes from ptr_y[b]'))
    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',"""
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
for c in R.MATRIX:
    if c['name'] in ('wrap-pystart-global-scan', 'wrap-attrlocal-global-scan',
                     'wrap-pxbatch-global-scan'):
        print(' ', c['name'], '| start =', c['start'], '| batch =', c['batch'])
