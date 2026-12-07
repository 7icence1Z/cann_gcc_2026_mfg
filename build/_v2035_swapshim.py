# -*- coding: utf-8 -*-
# 把生成器里的排序族桩来源从 v1932 换成 v1997（后者带 `MrgSortSrcList` 四参构造）。
import io

P = 'build/_v2035_mksuite.py'
s = io.open(P, encoding='utf-8', newline='').read()
old = "'build', 'v1932_sort32', 'shim_sort32.h'"
new = "'build', 'v1997_sort32', 'shim1997.h'"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ->', new)
