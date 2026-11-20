# -*- coding: utf-8 -*-
"""给参照加 closed/wrap × equalbatch 两格：
   用 i*By//M 作查询→批映射（题面对此**一个字都没写**，是 48 炮唯一从未打过的维度）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

anchor = """    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-distidx', window='wrap',
                          excl='attrlocal', jframe=_jf, order='distidx',
                          beyond='empty', batch='py', start='px', fill=FILL,
                          note='K nearest by d2 (stable), emitted ascending j'))
"""
add = """    # [v223/v224] The ONLY dimension the statement never constrains: how a query
    # i is mapped to an x batch.  Every pre-existing cell uses
    #   b = last b with ptr_y[b] <= i          ('py')
    # while these two use the equal split
    #   b = (i * By) // M                      ('equal')
    # with the statement's own window (closed, L253+L271+L308+L310) and with the
    # full-coverage wrap pool.  Variable naming: the two cells differ from
    # 'closed-attrlocal-global-scan' and 'wrap-attrlocal-global-scan' in the batch
    # axis ONLY, so they are single-variable against v202 / v218 respectively.
    # 'attr' keeps the statement-literal global j == i exclusion (L254 + L279);
    # v218's 'attrlocal' basis is a deviation whenever ptr_x != ptr_y.
    cells.append(dict(name='closed-equalbatch-globalj', window='closed',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='equal', start='px', fill=FILL))
    cells.append(dict(name='wrap-equalbatch-global-scan', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='equal', start='px', fill=FILL))
"""
assert src.count(anchor) == 1
src = src.replace(anchor, anchor + add)

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))

import sys
sys.path.insert(0, 'tools')
import radius_ref as R
print('MATRIX =', len(R.MATRIX))
print([c['name'] for c in R.MATRIX if 'equalbatch' in c['name']])
