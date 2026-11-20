# -*- coding: utf-8 -*-
"""记第 23 炮（v247-onecore）台账：包 NOTES §6 + FIRE_1118.md §4.34。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd124785ad43bbe01c943d'

frag6 = """
sid `__SID__`

| 项 | 值 |
|---|---|
| 门禁 | `RESULT: PASS 可以提交`；`S6 = wrap-attrlocal-global-scan` 逐元素全等（kernel 与 v218 逐字节同） |
| 用例 1 | **Pass** `precision = 1`，**`441.317 µs`**（`tbest 7.617` ⇒ `57.9×`，单核代价，预期内） |
| 用例 2 | **Wrong Answer** `precision = 0.81875`（`= 131/160`），**`12.280 µs`** |
| 用例 3–8 | `Skipped` |

### §6.1 这是 65 炮里用例 2 的最高读数

| 包 | 核数 | 用例 2 |
|---|---|---|
| **`v247-onecore`（本包）** | **1** | **`0.81875`** |
| `v218-wrapscan`（同 kernel） | 多核 | `0.7125` |
| `v218-wrapscan`（同 kernel，第 17 炮） | 多核 | `0.53125` |
| `v240-rnoquad` | 多核 | `0.734375`（且用例 1 WA） |

⇒ **同一份 kernel 字节，单核 `0.81875` > 多核 `0.7125` / `0.53125`**，而多核那两次自己差 `0.18`。
这与评审的假设方向**一致**：多核写回这一维可能**非确定性地**吃掉一部分槽位
（这正好也是"同一份字节两次读数差 `0.18`"的一个**机制性解释**）。

⚠️ 仍是**一个读数**：它不能证明"多核写坏"，只能说"单核不更差，且首次越过 `0.75`"。
⇒ 第 24 炮（≥ `11:07:08`）= **同一份字节再发一次（对照炮）**，验证 `0.81875` 是否可复现。
若可复现 ⇒ 以后所有语义炮一律单核（读数仪器的噪声垫被移走）；若跌回 `0.5x` ⇒ 单核优势是运气，噪声是固有的。

### §6.2 读数分解

`2p = F + MJ = 1.6375`；`F ≤ 1` ⇒ `MJ ≥ 0.6375`（`F = 0.99` 时 `MJ ≈ 0.65`）。
⇒ 若单核读数是"真实语义"，我们的扫描序/起点/行 1 已有约 **65%** 的槽位对，缺的是剩下 35%。
⇒ 若下一发单核复现 `0.82`，把同样的单核条件套到语义变体上，`±0.18` 的噪声就得重新量（预计显著变小）。
"""

frag_fire = """
### §4.34 第 23 炮 `v247-onecore`（2026-11-18 10:57:08，sid `__SID__`）——**单核对照，用例 2 首次越过 `0.75`**

**实测**：用例 1 **Pass `1`（`441.317 µs`，单核代价 `57.9×`）** / 用例 2 **WA `0.81875 = 131/160`（`12.280 µs`）** / 用例 3–8 `Skipped`。
包内容：`v218-wrapscan` 的 kernel / tiling / tiling_key **逐字节相同**，host 只把 `blockDim` 固定为 1（唯一变量）。

**判决**：
1. **`0.81875` 是 65 炮里用例 2 的最高读数**（此前最高 `v218` 多核 `0.7125`；`v240` `0.734375` 且用例 1 WA）。
   同一份 kernel 字节：单核 `0.81875`，多核 `0.7125` / `0.53125`。
2. **`2p = F + MJ = 1.6375`**、`F ≤ 1` ⇒ `MJ ≥ 0.6375` ⇒ **若这是真实语义，我们已对约 65% 的槽位**
   （此前按多核读数估的 `41%` 偏低，可能就是多核读数被压低所致）。
3. ⚠️ **一个读数不能定案**。它能说的只有"单核没变差、并且第一次越过 `0.75`"。
   "多核写回吃掉一部分槽位"这个机制若成立，它恰好也解释**同一份字节两次差 `0.18`**——但需要复现实验。
4. **第 24 炮（≥ `11:07:08`）= 对照炮**：`v247-onecore` 同一份字节**再发一次**。
   可复现 `0.8x` ⇒ 以后语义炮一律单核（仪器噪声垫被移走，`±0.18` 变成可测的小量）；
   跌回 `0.5x` ⇒ 单核优势是运气，噪声固有，回到"只有 `1.0` 可读"的口径。
5. 附带确认：`blockDim = 1` 在真机上**可运行、不崩、用例 1 仍逐元素全等**（评审要的"单核真机结果"这一项拿到了）。
"""

p1 = ROOT / 'ops/radius/v247-onecore/NOTES.md'
t1 = io.open(p1, encoding='utf-8', newline='').read().replace('\r\n', '\n')
old = '> 待填：sid / 用例 1（Pass + µs）/ 用例 2（precision + µs）/ 用例 3–8 是否真的执行。'
assert old in t1
t1 = t1.replace(old, frag6.strip() + '\n')
io.open(p1, 'w', encoding='utf-8', newline='\n').write(t1)

p2 = ROOT / 'build/overnight/FIRE_1118.md'
t2 = io.open(p2, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '### §4.34 ' not in t2
if not t2.endswith('\n'):
    t2 += '\n'
t2 += frag_fire.replace('__SID__', SID)
io.open(p2, 'w', encoding='utf-8', newline='\n').write(t2)

for p in (p1, p2):
    b = Path(p).read_bytes()
    assert b.count(b'\r\n') == 0, p
    txt = b.decode('utf-8')
    bad = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, (p, bad)
    print('OK %-24s %7d B crlf=0 ctrl=0' % (Path(p).name, len(b)))
