# -*- coding: utf-8 -*-
"""Generate ops/radius/v1410-stack2/NOTES.md skeleton (LF only)."""
import sys
from pathlib import Path

SKELETON = """# v1410-stack2 —— 合成包（usprep + qprefetch）

> 状态：**骨架**（合并在进行中，本文件随每个 hunk 更新）

## ① 血统

- 父包：`ops/radius/v940-c2vec`，134 063 B / 2 201 行 / md5 `3FDCDA816CE866E4E122719D2524F237` / crc32 `4CE34977` / CRLF 0
- 父包基线读数：逐格 µs `8.850 / 7.240 / 69.754 / 584.988 / 266.638 / 385.774 / 8.983 / 7.297`，均分 33.595
- 本包：`ops/radius/v1410-stack2`（整目录副本 + 逐 hunk 打补丁）

| 机制 | 来源包 | 函数 / 行 | hunk | 预登记值 |
|---|---|---|---|---|
| usprep | `ops/radius/v1340-usprep` | TODO | TODO | +0.68 |
| qprefetch | `ops/radius/v1350-qprefetch` | TODO | TODO | +0.70 |

## ② 为什么这不是"违反唯一变量"

TODO

## ③ 收益账

TODO

## ④ 预登记判据

TODO

## ⑤ 八门读数

TODO

## ⑥ §5 的四类读数

TODO

## ⑦ `[UNVERIFIED]` 清单

TODO

## ⑧ 失败记录

TODO

## ⑨ 还能往上叠什么（第二批）

TODO

## 附表：机制栈（供第二批继续往上叠）

| 序 | 机制 | 来源包 | hunk（函数 + 行） | 值 | 互斥关系 |
|---|---|---|---|---|---|
| 1 | usprep | `v1340-usprep` | TODO | +0.68 | 与 qprefetch 不相交 |
| 2 | qprefetch | `v1350-qprefetch` | TODO | +0.70 | 与 usprep 不相交 |

合并顺序：`v940-c2vec` → +usprep → +qprefetch = `v1410-stack2`。

**两对互斥（铁律，不许踩）**：
- `v1380-us4planA` 与 `v1231-idrow` 改同一段（命中路径 L1277–1309）⇒ 同一修复的两种实现，只能选一个进栈。
- `v1390-rowwide` 是 `v1231-idrow` 的超集 ⇒ 若 `rowwide` 成立，`idrow` 只是它的子集。
- 第二批待叠：`qyplane`（查询点整 chunk 向量载入）、`rowwide`（chunk 步长夹紧，基于 `v1231-idrow`）。
"""

out = Path("ops/radius/v1410-stack2/NOTES.md")
out.write_text(SKELETON.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
b = out.read_bytes()
crlf = b.count(b"\r\n")
ctrl = [c for c in b.decode("utf-8") if ord(c) < 0x20 and c not in "\n\t"]
print("bytes=%d crlf=%d ctrl=%d" % (len(b), crlf, len(ctrl)))
