# -*- coding: utf-8 -*-
"""修 check_matrix_structure：正交格断言只应覆盖 WINDOWS 正交网格，
'wrap' 是 window x order 的专用格（不属于正交网格），加有限定词。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

old = """    scan = {(c['window'], c['excl'], c['jframe']) for c in MATRIX
            if c['order'] == 'scan' and c['excl'] not in ('attr', 'attrlocal')}"""
new = """    # The orthogonal grid is WINDOWS x {none, global, local} x JFRAMES.  The
    # dedicated non-grid cells ('wrap', 'suffix-equalbatch', ...) are allowed to
    # carry any excl value; restricting to WINDOWS keeps the equality exact
    # (a stray grid cell would still be caught) without forbidding them.
    scan = {(c['window'], c['excl'], c['jframe']) for c in MATRIX
            if c['order'] == 'scan' and c['excl'] not in ('attr', 'attrlocal')
            and c['window'] in WINDOWS}"""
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
print('MATRIX =', len(R.MATRIX), '| WINDOWS =', R.WINDOWS, '| WINDOWS_ALL =', R.WINDOWS_ALL)
