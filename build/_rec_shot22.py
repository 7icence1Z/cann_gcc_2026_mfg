# -*- coding: utf-8 -*-
"""记第 22 炮（v246-equalbatch）台账：包 NOTES §6 + FIRE_1118.md §4.33。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd0fca85ad43bbe017014e'

frag6 = """
| 项 | 值 |
|---|---|
| 门禁 | `RESULT: PASS 可以提交`；`S6 = wrap-equalbatch-global-scan` 逐元素全等；`S4` 分歧 `64/519`（不阻断） |
| 用例 1 | **Pass** `precision = 1`，`52.984 µs` |
| 用例 2 | **Wrong Answer** `precision = 0.35625`（`= 57/160`），`16.050 µs` |
| 用例 3–8 | `Skipped` |

**读法**：`0.35625 ⇒ 2p = F + MJ = 0.7125`。同底座（`py` 落批）的两炮读 `0.7125` 与 `0.53125`
⇒ **等分落批这一炮落在"同一份 kernel 字节两次提交"的噪声带内**（见 `v218/NOTES.md` §329 那次对照：
同一份字节读 `0.7125` / `0.53125`）。

⇒ 本炮**不能被当成"等分落批被否"**（纪律 2）：它的信息量只有"用例 1 仍 Pass、包没坏"。
⇒ 但它与 `v226-pxbatch` 的 `0.40625` 一起说明：**落批这三支（`py` / `px` / 等分）用单炮读数分不开**，
以后**不许再用中间值给落批排序**——要判落批只能靠"`1.0` 或低噪声探针"（见 FIRE §4.33 的下一步）。
"""

frag_fire = """
### §4.33 第 22 炮 `v246-equalbatch`（2026-11-18 10:39:06，sid `__SID__`）

**实测**：用例 1 **Pass `1`（`52.984 µs`）** / 用例 2 **WA `0.35625 = 57/160`（`16.050 µs`）** / 用例 3–8 `Skipped`。
门禁 `PASS`、`S6 = wrap-equalbatch-global-scan`（逐元素全等）。语义：`b = (i·By)//M` + 题面字面自剔除 `j == i`。

**判决（降级口径，纪律 2）**：
1. `2p = 0.7125`，与同底座 `py` 落批的两次读数（`0.7125` / `0.53125`）**完全同带**
   ⇒ **等分落批既没被否、也没被支持**。用例 1 Pass 是构造性保证（`by₁ = 1 ⇒ b ≡ 0`）。
2. 结合第 14 炮 `v226-pxbatch = 0.40625`：**落批三支（`py` / `px` / 等分）单炮读数分不开**。
   **停止**用中间值给这一维排序。

### §4.33b 一条方法论硬事实（今晚最贵，写死）

**同一份 kernel 字节、同一份 host/tiling 的两次提交读 `0.7125` 与 `0.53125`**（`v218` 第 5 炮 vs 第 17 炮，
`ops/radius/v218-wrapscan/NOTES.md` §329）⇒ **用例 2 的逐炮噪声 ≈ ±0.18**（`F + MJ` 从 `1.425` 掉到 `1.0625`）。
⇒ 63 炮里所有 `0.33–0.73` 之间的"跨炮比较"**全部落在噪声带内**，
包括此前记的"闭窗 `0.17` 最差""`v195` 最近 K `0.325` 被否""`v115` 后缀 `0.70` 是上界"这一类排序。
**唯一站得住的读数仍然只有 `1.0`**；差别只有"大幅低于噪声带"（如 `v202` `0.16875`、`v215` `0.0135`）才有排除力。

### §4.33c 下一炮方向（低噪声探针，替代猜语义）

既然中间值分不开假设，就换**降低噪声**的读数：**单槽探针**——
只填每个查询的**第 `c` 个槽**（写 `(i, 我们的 j)`），其余槽一律 `(-1,-1)`。

- 读数变成 `2p = [0.994 + r_c + 0.0125·(K−1)] / K`（`r_c` = 第 `c` 槽 `row1` 对上的查询比例），
  **`F` 的逐炮波动被结构性地消掉**（这是 `±0.18` 噪声的唯一来源）；
- 分辨率 = `1/M`（若 `M = 5`，每对上一个查询就跳 `0.0156`），比现在的 `±0.18` 高一个数量级；
- **用例 1 安全**：门控 `if (m*k != 2400)`（`E₁ = 2400` 实测）⇒ 用例 1 走原路径，仍 Pass；
- 用途：`c = 0` 打一次就知道"**起点这一维对没对**"；再对 `c = 1,2,4,8,16` 打，就是在扫描序上**二分定位第一个错槽**。
  这正是 10:2x 那条 steer（"定位第一个错误槽"）的可执行版本。
"""

p1 = ROOT / 'ops/radius/v246-equalbatch/NOTES.md'
t1 = io.open(p1, encoding='utf-8', newline='').read().replace('\r\n', '\n')
old = '> 待填：门禁结论 / sid / 用例 1（Pass + µs）/ 用例 2（precision + µs）。'
assert old in t1
t1 = t1.replace(old, ('sid `%s`\n' % SID) + frag6.strip() + '\n')
io.open(p1, 'w', encoding='utf-8', newline='\n').write(t1)

p2 = ROOT / 'build/overnight/FIRE_1118.md'
t2 = io.open(p2, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '### §4.33 ' not in t2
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
