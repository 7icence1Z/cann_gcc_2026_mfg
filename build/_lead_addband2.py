# -*- coding: utf-8 -*-
"""把 'band' 正式登记进 DEFAULT_CELL + BANDS（校验器要求白名单）。"""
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

sub("""DTYPES = ('f32', 'f16')""",
    """DTYPES = ('f32', 'f16')
# [v225] boundary band of the radius predicate.
#   'le' : d2 <= r*r  -- the statement's own wording (L256/L279) and what every
#          package fired so far implements.
#   'lt' : d2 < r*r   -- what gcw L83, ty1202 L308 and zhouzirui L200 wrote.
# On integer-valued coordinates d2 == r*r is common, so this is a real axis and
# not a 1-element corner case.  Default stays 'le' so every pre-existing cell is
# bit-identical to before.
BANDS = ('le', 'lt')""")

sub("""DEFAULT_CELL = dict(window='closed', excl='none', jframe='global',
                    order='scan', beyond='empty', batch='py', start='px',
                    fill=FILL)""",
    """DEFAULT_CELL = dict(window='closed', excl='none', jframe='global',
                    order='scan', beyond='empty', batch='py', start='px',
                    fill=FILL, band='le')""")

sub("""                         ('start', STARTS)):""",
    """                         ('start', STARTS), ('band', BANDS)):""")

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))

import sys
sys.path.insert(0, 'tools')
import radius_ref as R
print('MATRIX =', len(R.MATRIX), '| BANDS =', R.BANDS, '| DEFAULT.band =', R.DEFAULT_CELL['band'])
print([c['name'] for c in R.MATRIX if c.get('band') == 'lt'])
