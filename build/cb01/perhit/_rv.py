# -*- coding: utf-8 -*-
"""_rv.py —— 把 v1594-hitpad 的「向量整行写」试验块整段撤掉，回到全绿截面。
   用法: python -B build\\cb01\\perhit\\_rv.py [--check|--revert]
"""
import hashlib
import io
import sys

P = r'ops\radius\v1594-hitpad\op_kernel\radius.cpp'
MARK = ('// ===== [v1594 \u00b7 \u672c\u5305\u552f\u4e00\u673a\u5236] '
        'burst \u81c2\u7684\u300c\u6bcf\u67e5\u8be2\u5411\u91cf\u6574\u884c\u5199\u300d=====')
END = '} else if (a.ignSame) {'

b = open(P, 'rb').read()
m = MARK.encode('utf-8')
i = b.find(m)
print('marker at', i)
if i < 0:
    print('md5', hashlib.md5(b).hexdigest().upper())
    sys.exit(0)
j = b.find(END.encode('utf-8'), i)
print('end at', j)
assert j > i
# 找到该行行首缩进
ls = b.rfind(b'\n', i, j) + 1
print('insert range', ls, j + len(END))
print(repr(b[ls:ls + 60].decode('utf-8', 'replace')))
print(repr(b[j:j + 40].decode('utf-8', 'replace')))
if '--revert' in sys.argv:
    nb = b[:ls] + b'                        if (a.ignSame) {' + b[j + len(END):]
    open(P, 'wb').write(nb)
    print('reverted bytes', len(nb), 'md5', hashlib.md5(nb).hexdigest().upper())
    print('CR', nb.count(b'\r'))
