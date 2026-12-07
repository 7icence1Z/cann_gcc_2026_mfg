# -*- coding: utf-8 -*-
"""Write the nine-section NOTES.md skeleton for v1400-qyplane. LF only."""
from pathlib import Path

SKEL = """# v1400-qyplane —— 查询点整 chunk 向量载入（GridScan 臂）

> 状态：骨架已落盘，正文逐节补。所有时间数字一律 `[UNVERIFIED]`。

## ① 血统 + md5 + 唯一变量（具体到行）

- 血统父包：`ops/radius/v940-c2vec`（血统基线，134 063 B / 2 201 行 / md5 `3FDCDA816CE866E4E122719D2524F237`）。
- 本包复制自父包，复制后 `op_kernel/radius.cpp` md5 仍为 `3FDCDA816CE866E4E122719D2524F237`（未改前逐字节相同）。
- 唯一变量：TBD（待定位具体行号）。

## ② 为什么不是已封方向

- `RadiusLoadPoint` 是 cells 臂的同类项；`v1350-qprefetch` 在 cells 臂上做的是"缓存"。
- 本包在 **GridScan 臂**上做的是"整 chunk 向量载入"，两者独立可叠。
- TBD：补逐字论证。

## ③ 收益账（含 438+840 > 1109 的矛盾）

TBD

## ④ 预登记判据

TBD

## ⑤ 八门读数

TBD

## ⑥ §5 的四张表

TBD

## ⑦ `[UNVERIFIED]` 清单与反证条件

TBD

## ⑧ 失败记录

TBD

## ⑨ 32 B 安全分析（三个平面的容量/间距/对齐实数）

TBD
"""

p = Path(r"D:\cann_gcc_2026_mfg\ops\radius\v1400-qyplane\NOTES.md")
p.write_bytes(SKEL.replace("\r\n", "\n").encode("utf-8"))
b = p.read_bytes()
print("bytes", len(b), "crlf", b.count(b"\r\n"), "ctrl", sum(1 for c in b if c < 0x20 and c not in (0x0A, 0x09)))
