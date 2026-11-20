# -*- coding: utf-8 -*-
"""给 tools/radius_ref.py 加一格 'scanidx'（S4：选区=扫描序前K，但输出按 j 升序）。

只加，不改：
  * ORDERS 多一个 'scanidx'
  * golden()/bruteforce 里"输出前排序"的条件从 ("distidx") 扩到 ("distidx","scanidx")
  * 新增两格 wrap-attrlocal-{global,local}-scanidx
  * 头部 docstring 补一行
已有 18+ 格逻辑一个字都不动（选择仍按扫描序，argsort 分支不含 scanidx）。
"""
import hashlib
import io
import re

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
old_md5 = hashlib.md5(raw).hexdigest()
print('BEFORE md5 =', old_md5, len(raw), 'B')


def sub1(pat, rep, count=1):
    global src
    n = src.count(pat)
    assert n == count, 'expected %d got %d for %r' % (count, n, pat[:60])
    src = src.replace(pat, rep)


# 1) 头部口径
sub1("         'dist'   -> hits sorted by (d2 ascending, j ascending) (K nearest,\n"
     "                     emitted in distance order -- the 18 grid 'dist' cells)\n",
     "         'dist'   -> hits sorted by (d2 ascending, j ascending) (K nearest,\n"
     "                     emitted in distance order -- the 18 grid 'dist' cells)\n"
     "         'distidx' -> K nearest, emitted in ascending j\n"
     "         'scanidx' -> first K by scan order, emitted in ascending j  [v221/S4]\n"
     "                     (selection is 'scan' -- only the slot order changes)\n")

# 2) ORDERS
sub1("ORDERS = ('scan', 'dist', 'distidx')",
     "ORDERS = ('scan', 'dist', 'distidx', 'scanidx')")

# 3) golden(): 输出前排序
sub1("        if order == 'distidx':\n"
     "            abs_j = np.sort(abs_j)  # emit the selected set in ascending j\n",
     "        if order in ('distidx', 'scanidx'):\n"
     "            abs_j = np.sort(abs_j)  # emit the selected set in ascending j\n")

# 4) bruteforce 镜像
sub1("        if c['order'] == 'distidx':\n"
     "            hits.sort(key=lambda p: p[1])       # emit in ascending j\n",
     "        if c['order'] in ('distidx', 'scanidx'):\n"
     "            hits.sort(key=lambda p: p[1])       # emit in ascending j\n")

# 5) 新格：紧跟 wrap 那一对后面插
anchor = """    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-scan', window='wrap',
                          excl='attrlocal', jframe=_jf, order='scan',
                          beyond='empty', batch='py', start='px', fill=FILL))
"""
add = """    # [v221/S4] Same wrap scan (pool = whole array, order opening at
    # ptr_x[b_eff]) and the same row1 frame, but the K selected hits are
    # *emitted in ascending j* instead of scan order -- i.e. the implementation
    # picked the right set and then sorted / used nonzero() before writing.
    # Selection is untouched ('scanidx' never argsorts), so this isolates
    # "wrong set" from "right set, wrong slot order" in one variable.
    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-scanidx', window='wrap',
                          excl='attrlocal', jframe=_jf, order='scanidx',
                          beyond='empty', batch='py', start='px', fill=FILL,
                          note='first K by wrap scan order, emitted ascending j'))
"""
sub1(anchor, anchor + add)

data = src.encode('utf-8')
assert b'\r\n' not in data
assert not [c for c in src if ord(c) < 0x20 and c not in '\n\t']
with io.open(P, 'wb') as f:
    f.write(data)
new_md5 = hashlib.md5(data).hexdigest()
print('AFTER  md5 =', new_md5, len(data), 'B')

import py_compile
py_compile.compile(P, doraise=True)
print('py_compile OK')

import sys
sys.path.insert(0, 'tools')
import importlib
import radius_ref
importlib.reload(radius_ref)
M = radius_ref.MATRIX
print('MATRIX cells =', len(M), ' names with scanidx:',
      [c['name'] for c in M if c['order'] == 'scanidx'])
assert {c['order'] for c in M} == set(radius_ref.ORDERS)
print('order axis covered OK')
