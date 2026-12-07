# -*- coding: utf-8 -*-
"""给 NOTES.md 追加 §5.1（三个地板）。用文件而不是 PowerShell here-string，避免转义事故。"""
import hashlib
import io
import os

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                 'ops', 'radius', 'v2376-c3opx7', 'NOTES.md')

ADD = """
### §5.1 三个「地板」—— 判据怎么读，先看这三个数

同样这 `1 161 216 lane/核` 的向量工作量，在不同计价口径下的**最小**耗时：

| 口径 | 系数 | 7 op 总价 | 含义 |
|---|---|---|---|
| **硬件峰值**（64 lane/cycle） | `1/64 = 0.0156 cycle/lane` | `1 161 216 / 64 / 1800` = **10.1 µs** | **物理下界**：向量管满吞吐时的最小代价，读数不应低于它（除非 op 被消，§8 盲点 2） |
| 紧凑循环实测 | `0.035 cycle/lane` | **22.6 µs** | 本仓 §17.1/§23 的紧凑循环实测价 |
| 机身有效价 | `0.0818 cycle/lane` | **52.8 µs** | §7 表「≈119」那一档用的就是它 |

**这三行把判据的读法钉死了**：
- **实测 `T < 10.1 µs` ⇒ 这 7 条 op 有相当一部分被「藏」进了向量管的空闲期**（c3 的每个（查询, 块）里都有一次 V→S 排空，
  向量管在那段时间是空的）。这与 `v637-gmfloor`（c1 上 8 条算术 + `CompareScalar` ≈ 0）是同一个机制，
  也是**唯一**能让「算术免费」成立的方式 ⇒ 若见 `T < 10.1`，请读成「c3 有明显的向量空闲容量」，
  **而不是**「算术便宜」——这两个说法导出的下一步完全不同。
- **实测 `T ≥ 10.1 µs`** ⇒ 向量管**没有**足够空闲把 7 条 op 全藏掉 ⇒ `T/7` 才有「单 op 价」的意义。
- 特别注意 §7 表第一档（`≤68.5`，即 `T ≤ 2 µs`）**比 10.1 µs 的物理下界还低 5 倍**。
  它若能成立，**只能**是「藏掉了 ＋ 没被消」，二者缺一即不成立。这也是 §7 末段要求保留那条歧义的算术原因。

---
"""

raw = open(P, 'rb').read()
assert b'\r\n' not in raw
t = raw.decode('utf-8')
k = '\n---\n\n## §6 与'
assert t.count(k) == 1, '锚点命中 %d 次' % t.count(k)
t = t.replace(k, ADD + '\n## §6 与')
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad[:8]
assert '\ufeff' not in t and '\ufffd' not in t
with open(P, 'wb') as f:
    f.write(t.encode('utf-8'))
b = open(P, 'rb').read()
assert b'\r\n' not in b
print('[notes] %d B  md5=%s  lines=%d  crlf=0' % (
    len(b), hashlib.md5(b).hexdigest().upper(),
    io.open(P, encoding='utf-8', newline='').read().count('\n') + 1))
