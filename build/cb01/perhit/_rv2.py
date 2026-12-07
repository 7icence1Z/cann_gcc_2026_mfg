# -*- coding: utf-8 -*-
"""_rv2.py —— 撤掉 v1594-hitpad 里那段「向量整行写」试验块（含上一次误删的 `} else`）。
   做法：从 MARK 行行首删到下一处 `if (a.ignSame) {` 行行首；不插入任何东西。
"""
import hashlib
import sys

P = r'ops\radius\v1594-hitpad\op_kernel\radius.cpp'
MARK = ('// ===== [v1594 \u00b7 \u672c\u5305\u552f\u4e00\u673a\u5236] '
        'burst \u81c2\u7684\u300c\u6bcf\u67e5\u8be2\u5411\u91cf\u6574\u884c\u5199\u300d=====')

b = open(P, 'rb').read()
m = MARK.encode('utf-8')
i = b.find(m)
if i < 0:
    print('MARK not found; md5', hashlib.md5(b).hexdigest().upper(), 'bytes', len(b))
    sys.exit(0)
ms = b.rfind(b'\n', 0, i) + 1
k = b.find(b'if (a.ignSame) {', i)
assert k > i
ns = b.rfind(b'\n', 0, k) + 1
print('delete [%d, %d) = %d bytes' % (ms, ns, ns - ms))
nb = b[:ms] + b[ns:]
print('before', len(b), 'after', len(nb), 'CR', nb.count(b'\r'))
if '--go' in sys.argv:
    open(P, 'wb').write(nb)
    print('written md5', hashlib.md5(nb).hexdigest().upper())
