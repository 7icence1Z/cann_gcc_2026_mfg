# -*- coding: utf-8 -*-
"""Append v471 NOTE 5.3: the null-kernel comparison (same prec, 4.12 us apart)."""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v471-earprobe\NOTES.md'
ADD = u"""
### 5.3 一个必须记住的对照：本炮 `prec = 0.000625`，与第 177 炮 `v177-nullkernel` **逐位相同**

`0.000625 = 3/4800` ⇒ 两个内核在判题机上**行为完全一样**（都是空核），但读数差 **4.12 µs**：

| 包 | 内核做了什么 | c1 µs |
|---|---|---|
| `v177-nullkernel`（第 177 炮） | 空核 | **13.283** |
| `v471-earprobe`（本炮） | 读 tiling 后 return | **9.163** |

⇒ **两个「什么都不做」的内核差 4.1 µs** ⇒ **launch 开销本身依内核二进制而定，不是一个常数地板。**
（4.1 µs 相对 ±3 µs 噪声属于"边缘显著"，今晚在 910B 上要用 20 次重复把它钉死。）

这条与 §5.2 的六臂合在一起，就是今晚唯一该做的事：**把入口从一个数变成一张结构图。**
"""

s = io.open(P, encoding='utf-8', newline='').read()
if u'### 5.3' in s:
    print('already')
else:
    io.open(P, 'w', encoding='utf-8', newline='').write(s.rstrip() + u'\n' + ADD)
    print('ok')
