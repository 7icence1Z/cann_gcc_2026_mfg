# -*- coding: utf-8 -*-
"""加 band 轴（'le' = d2 <= r2 题面口径 / 'lt' = d2 < r2，3/5 个来源写的口径）
   并新增一格 wrap-attrlocal-global-scan-lt。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

def sub(old, new):
    global src
    assert src.count(old) == 1, (src.count(old), old[:60])
    src = src.replace(old, new)

# 1) 读 band
sub("""    beyond = c['beyond']
    px_last = bx - 1""",
    """    beyond = c['beyond']
    # [v225] boundary band: 'le' = d2 <= r*r (the statement's own wording, L256 /
    # L279, and what every package built so far uses) / 'lt' = d2 < r*r (what
    # gcw L83, ty1202 L308, zhouzirui L200 wrote).  Only reachable through a cell
    # that sets band='lt'; every pre-existing cell keeps 'le' by default.
    band = c.get('band', 'le')
    px_last = bx - 1""")

# 2) golden() 命中判据
sub("""        jj = np.flatnonzero(d2 <= r2)""",
    """        jj = np.flatnonzero((d2 < r2) if band == 'lt' else (d2 <= r2))""")

# 3) bruteforce 命中判据（selftest 用）
sub("""            if not bool(acc <= r2):""",
    """            if not bool((acc < r2) if c.get('band', 'le') == 'lt' else (acc <= r2)):""")

# 4) 新格
sub("""    # [v223/v224] The ONLY dimension the statement never constrains:""",
    """    # [v225] The boundary band as its own axis.  Everything fired so far uses
    # `d2 <= r*r`; three of the five independent readings of this statement
    # wrote `d2 < r*r` instead.  On integer coordinates d2 == r*r is common, so
    # this is not a 1-element corner case.  Single variable against
    # 'wrap-attrlocal-global-scan' (= v218): one comparison operator.
    cells.append(dict(name='wrap-attrlocal-global-scan-lt', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      band='lt', note='d2 < r*r instead of <= (gcw/ty1202/zhouzirui)'))
    # [v223/v224] The ONLY dimension the statement never constrains:""")

data = src.encode('utf-8')
assert b'\r\n' not in data
with io.open(P, 'wb') as f:
    f.write(data)
print('AFTER  md5 =', hashlib.md5(data).hexdigest(), len(data))

import sys
sys.path.insert(0, 'tools')
import radius_ref as R
print('MATRIX =', len(R.MATRIX))
print([c['name'] for c in R.MATRIX if c.get('band') or 'lt' in c['name']])
