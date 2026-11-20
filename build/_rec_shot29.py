# -*- coding: utf-8 -*-
"""记第 29 炮 v253-gexcl（完整包 + 题面字面的全局号剔除）进台账。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd1d9385ad43bbe034e165'

frag = """sid `__SID__`

| 项 | 值 |
|---|---|
| 用例 1 | **Pass `45.268 µs`** |
| 用例 2 | **WA `0.575`，`10.870 µs`** |
| 用例 3–8 | `Skipped` |

**判决**：完整包打 `0.575`，**比底座 `v218` 的 `0.7125` 更低**（且在噪声带内也谈不上变好）
⇒ **"剔除基准（批内局部号 → 题面 L279 的全局号 `j == i`）"不是那个病灶**。
反解 `r = 320p − 82 = 102`（`K₂=2/M₂=80/E₂=160` 口径）——等一下，`0.575 → 2pE = 184 → r = 102`？
这是 `u ≈ 159` 的**完整包**口径（`2pE = u + r + 2e`，`u ≈ 159`、`e ≈ 1`）：`r = 184 − 159 − 2 = 23`。
即 **159 个槽里只有 23 个两个元素都对**（14%），比 `v247` 的 101/159（64%）差得多。

⇒ 与第 28 炮的探针读数（同一改动让第 0 槽的命中数 34 → 40，**变好**）**方向相反**：
探针（`kcap=1`）说"变好"，完整包（`kcap=k`）说"变坏"。
两边都是单变量、都只差这 5 行 ⇒ 唯一自洽的解释是**跨炮噪声（用例 2 每次提交重随机）压过了这个语义维度的效应**
⇒ **这条维度用中间值判不了**，只能靠 `1.0`。
""".replace('__SID__', SID)

p = ROOT / 'ops/radius/v253-gexcl/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '> 待填。' in t
t = t.replace('> 待填。', frag)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = Path(p).read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('OK NOTES %d B' % len(b))

fp = ROOT / 'build/overnight/FIRE_1118.md'
t = io.open(fp, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '§4.40' not in t
if not t.endswith('\n'):
    t += '\n'
t += """
### §4.40 第 29 炮 `v253-gexcl`（sid `6afd1d9385ad43bbe034e165`）用例 2 = `0.575`

语义 = 语义格 `wrap-attr-global-scan` 的**完整包**（环绕全量池 + 起点 `px[b]` + `row1` 全局号 +
**题面 L279 字面的门控全局号剔除 `j == i`**），单变量 vs `v218`：只有 5 行剔除。
用例 1 **Pass `45.268 µs`**、用例 2 **WA `0.575`（`10.870 µs`）**、用例 3–8 `Skipped`。

**判决**：`0.575 < v218 的 0.7125` ⇒ **剔除基准不是病灶**。
且与第 28 炮探针（同一改动、`kcap = 1`、第 0 槽命中 34 → 40 **变好**）**方向相反**
⇒ **跨炮重随机噪声 > 该维度的效应** ⇒ 这条维度只能用 `1.0` 判定，中间值判不了。
"""
io.open(fp, 'w', encoding='utf-8', newline='\n').write(t)
b = Path(fp).read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('OK FIRE %d B' % len(b))
