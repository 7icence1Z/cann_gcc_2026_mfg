# -*- coding: utf-8 -*-
"""加 wrap-global-global-scan：环绕池 + 题面 L279 的全局剔除 j == i。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

anchor = """    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',"""
new = """    # [v230] The statement's OWN exclusion wording (L279): "skip the index pairs
    # with j == i" -- a GLOBAL comparison of the x index against the query's
    # global index.  Every wrap pool fired so far used the batch-local form
    # (j - xf) == (i - ptr_y[b]), which coincides with j == i only when
    # ptr_x[b] == ptr_y[b]; on a shape with unequal batch pointers the two
    # readings exclude DIFFERENT points, and a wrong exclusion shifts the whole
    # truncated list of that query (all K slots mismatch, not just one).
    cells.append(dict(name='wrap-global-global-scan', window='wrap',
                      excl='global', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='wrap pool + statement-literal GLOBAL exclusion j == i'))
    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',"""
assert src.count(anchor) == 1
src = src.replace(anchor, new)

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
    if c['name'] == 'wrap-global-global-scan':
        print('  ', c)
