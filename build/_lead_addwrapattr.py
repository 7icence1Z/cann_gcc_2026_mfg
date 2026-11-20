# -*- coding: utf-8 -*-
"""加 wrap-attr-global-scan：环绕池 + 按 ignore_same 门控的全局剔除 j == i。
不改已有任何格（纯增量 65 -> 66）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

anchor = """    cells.append(dict(name='wrap-global-global-scan', window='wrap',"""
new = """    # [v230] v230-wrapexcl keeps the runtime gate (`ignSame &&`) and compares
    # GLOBAL indices: `if (!(ignSame && (j + t) == i))`.  In this reference that
    # is `excl='attr'` (= 'global' when case.ignore_same, else 'none'), NOT
    # `excl='global'` (which is ungated and would also exclude on ign=0 cases).
    # Hence a dedicated cell; measured on the 12 PLAN cases: gated-global = 0
    # wrong elements, ungated-global = 128 (all on the 7 ign=0 cases),
    # attrlocal (= v218) = 31 (case03 = 20 + case09 = 11).
    cells.append(dict(name='wrap-attr-global-scan', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='wrap pool + GATED global exclusion j == i'))
    cells.append(dict(name='wrap-global-global-scan', window='wrap',"""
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
    if c['name'].startswith('wrap-'):
        print('  ', c['name'], '| excl=', c['excl'])
