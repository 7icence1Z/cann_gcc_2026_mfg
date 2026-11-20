# -*- coding: utf-8 -*-
"""加 'px' 落批口径：b = searchsorted(ptr_x, i)-1（题面 L254 括号的字面读法）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

def sub(old, new):
    global src
    assert src.count(old) == 1, (src.count(old), old[:70])
    src = src.replace(old, new)

sub("""BATCHES = ('py', 'equal')""",
    """BATCHES = ('py', 'equal', 'px')""")

sub("""#           whole query segment stays (-1,-1).  (v192 hypothesis cell.)""",
    """#           whole query segment stays (-1,-1).  (v192 hypothesis cell.)
# 'px'    : query i belongs to the x batch b with ptr_x[b] <= i < ptr_x[b+1]
#           (searchsorted on ptr_x).  This is the LITERAL reading of the
#           statement's own parenthesis at L254 -- "same batch, i.e.
#           j = i - ptr_x[b]" -- which uses ptr_x, not ptr_y, to place the
#           query.  It only differs from 'py' when ptr_x != ptr_y.
#           ([v226], never fired before.)""")

sub("""    if c['batch'] == 'equal':
        b_of_i = (np.arange(m, dtype=np.int64) * by) // m
    else:""",
    """    if c['batch'] == 'equal':
        b_of_i = (np.arange(m, dtype=np.int64) * by) // m
    elif c['batch'] == 'px':
        b_of_i = np.searchsorted(px, np.arange(m, dtype=np.int64),
                                 side='right') - 1
        np.clip(b_of_i, 0, bx - 1, out=b_of_i)
    else:""")

sub("""    cells.append(dict(name='wrap-attrlocal-global-scan-lt', window='wrap',""",
    """    # [v226] The literal reading of the statement's parenthesis at L254:
    # the query is placed with ptr_x, not ptr_y.  Single variable against
    # 'wrap-attrlocal-global-scan' (= v218) / 'closed-attr-global-scan' (= v202):
    # only the pointer used for the query -> batch map changes.
    for _w, _o, _x in (('wrap', 'scan', 'attrlocal'), ('closed', 'scan', 'attr')):
        cells.append(dict(name=f'{_w}-pxbatch-global-{_o}', window=_w,
                          excl=_x, jframe='global', order='scan',
                          beyond='empty', batch='px', start='px', fill=FILL,
                          note='query batch mapped with ptr_x (L254 parenthesis)'))
    cells.append(dict(name='wrap-attrlocal-global-scan-lt', window='wrap',""")

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))

import sys
sys.path.insert(0, 'tools')
import radius_ref as R
print('MATRIX =', len(R.MATRIX), '| BATCHES =', R.BATCHES)
print([c['name'] for c in R.MATRIX if c.get('batch') == 'px'])
