# -*- coding: utf-8 -*-
"""给终局账补一条对照：bn=1（厚臂）幻影 = 0，证明幻影计数器不是无脑减。"""
import io

p = 'build/uslean8/US4_BODY_CLOSED.md'
s = io.open(p, encoding='utf-8', newline='').read()
anchor = "### 2.5 复现\n"
assert s.count(anchor) == 1
add = (
    "### 2.5 对照：厚臂（`bn=1`）的幻影是 0\n\n"
    "同一发探针换到 `--bn 1`（厚臂 `RadiusGridScan`，75 条查询全在一核）：\n\n"
    "```\n"
    "MK m0=0 m1=0 m2=0 m3=0 m4=0 m5=0 ph1=0 ph2=0 ph3=0\n"
    "STAT get=1575 dc=6144 | ST3 cmp=75 gmsk=75 | ST2 sf=5 wait=5 bar=239\n"
    "TOTAL get=1575 vs=1 sv=0 yy=0 bs=0 hit=0 arm=1/1/0\n"
    "```\n\n"
    "- 三段幻影 **全 0** ⇒ 幻影计数器不是「无脑减」：它只在薄臂真调用那三个补丁时才计；\n"
    "- `get = 1575` 全是**真**标量读：5 个张量各 75 次 + 一个 128 float 张量 1 200 次（索引 0…15）\n"
    "  ⇒ 厚臂 **21 次/查询**（普查页那个数是**真的**），薄臂 **3 次/查询** ——\n"
    "  **薄臂在标量面上比厚臂干净 7 倍**，而普查页把薄臂写成「多出 12 419 次」，方向完全反了。\n\n"
    + anchor)
s = s.replace(anchor, add)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
t = io.open(p, encoding='utf-8', newline='').read()
print('ok', len(t.encode()), 'CR', t.count('\r'))
