# -*- coding: utf-8 -*-
"""bruteforce 同步 'px' 落批口径。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

old = """        if c['batch'] == 'equal':
            b = (i * by) // m                # equal split of the query range
        else:
            b = int(np.searchsorted(py, i, side='right')) - 1
            b = min(max(b, 0), by - 1)"""
new = """        if c['batch'] == 'equal':
            b = (i * by) // m                # equal split of the query range
        elif c['batch'] == 'px':
            b = int(np.searchsorted(px, i, side='right')) - 1   # L254 parenthesis
            b = min(max(b, 0), bx - 1)
        else:
            b = int(np.searchsorted(py, i, side='right')) - 1
            b = min(max(b, 0), by - 1)"""
assert src.count(old) == 1
src = src.replace(old, new)

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))
