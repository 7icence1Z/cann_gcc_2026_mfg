# -*- coding: utf-8 -*-
"""[v218] radius_ref.py 补丁 2：让 _norm_cell 接受 'wrap'，并把"窗口轴覆盖"断言放宽为包含关系。

WINDOWS 元组本身不动 ⇒ 正交 18 格与 `scan == want` 断言（第 1012 行）逐元素不变。
"""
import hashlib
import io

P = 'tools/radius_ref.py'
t = open(P, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0


def once(old, new, tag):
    global t
    n = t.count(old)
    assert n == 1, '%s: count=%d' % (tag, n)
    t = t.replace(old, new)


once("""WINDOWS = ('full', 'suffix', 'closed')
""",
     """WINDOWS = ('full', 'suffix', 'closed')
# [v218] 'wrap' is a *window x order* combination, deliberately kept OUT of
# WINDOWS: the orthogonal grid stays exactly 18 cells, and only the two
# dedicated 'wrap-attrlocal-*-scan' items use it.
WINDOWS_ALL = WINDOWS + ('wrap',)
""", 'windows-all')

once("""    for key, allowed in (('window', WINDOWS), ('excl', EXCLS),""",
     """    for key, allowed in (('window', WINDOWS_ALL), ('excl', EXCLS),""",
     'norm-cell')

once("""    _a({c['window'] for c in MATRIX} == set(WINDOWS), 'window axis not covered')""",
     """    _a(set(WINDOWS) <= {c['window'] for c in MATRIX}, 'window axis not covered')""",
     'axis-check')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
s = b.decode('utf-8')
assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('radius_ref.py md5', hashlib.md5(b).hexdigest(), 'bytes', len(b), 'lines', b.count(b'\n'))
import py_compile
py_compile.compile(P, doraise=True)
print('py_compile OK')
