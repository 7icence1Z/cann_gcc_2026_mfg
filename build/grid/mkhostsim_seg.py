# -*- coding: utf-8 -*-
"""造两个"强制走新分支"的私有 hostsim 副本，用来在本地把 seg / coordEq 分支真正执行一遍
（官方驱动不过 SetTiling，seg 恒 false，新分支本地永远跑不到）。

只改驱动里构造 RadiusCoreArgs 的一行：
    a.r2 = c.r * c.r; a.ignSame = c.ign;
  seg 版：追加 a.seg = c.ign;
  seg+coord 版：追加 a.seg = c.ign; a.coordEq = c.ign;   （coordEq 只有 v30 的 struct 有）

这**不是**对拍证据（参考实现是"批内窗 + 全球 j==i 剔除"，与本网格的语义本来就不同），
只用来验：新分支能编译、能跑、槽位下标不越界（哨兵）、以及 v27/v29 是否逐位等价。
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRID = os.path.join(ROOT, 'build', 'grid')
src = open(os.path.join(GRID, 'hostsim.py'), encoding='utf-8').read()

OLD = "        a.r2 = c.r * c.r; a.ignSame = c.ign;"
assert OLD in src, '驱动行没找到'

seg = src.replace(OLD, "        a.r2 = c.r * c.r; a.ignSame = c.ign; a.seg = c.ign;")
open(os.path.join(GRID, 'hostsim_seg.py'), 'w', encoding='utf-8', newline='\n').write(seg)

both = src.replace(OLD, "        a.r2 = c.r * c.r; a.ignSame = c.ign; a.seg = c.ign; a.coordEq = c.ign;")
open(os.path.join(GRID, 'hostsim_segcoord.py'), 'w', encoding='utf-8', newline='\n').write(both)
print('written hostsim_seg.py / hostsim_segcoord.py')
