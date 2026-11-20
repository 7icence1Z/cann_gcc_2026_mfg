# -*- coding: utf-8 -*-
"""AGENTS.md 顶部模型补第 5 炮（修正：表格行带粗体）。"""
import io

A = 'AGENTS.md'
ta = open(A, encoding='utf-8', newline='').read()
assert ta.count('\r\n') == 0
assert 'v218-wrapscan' not in ta, 'already inserted'

old_row = "> | **`v198-localj`** | 换 `row1` 坐标系 | `0.575` | **≈0.5625** | ≈0 | 与 `v115` **同掩码**，只换值 ⇒ 差额只能来自覆盖 |"
print('old_row count =', ta.count(old_row))
assert ta.count(old_row) == 1
new_row = old_row + """
> | **`v218-wrapscan`** | **池 = 全量 + 顺序从 `px[b]` 环绕** | **`1.425`** | **≈1** | **≥0.4125（硬界）** | **同池单变量：起点从 0 改成 `px[b]` ⇒ `r` 从 ≤1.25% 跃到 ≥41.25%** |"""
ta = ta.replace(old_row, new_row)

anchor = "> ## 三、四条必须撤掉的旧推断"
print('anchor count =', ta.count(anchor))
assert ta.count(anchor) == 1
ins = """> ## 二·五、第 5 炮（`v218-wrapscan`，02:04:00）**实测**：用例 1 `Pass 35.653 µs`、用例 2 **`0.7125`（`114/160`，`11.507 µs`）**，网格 **47/47**。
> **`0.7125` 是 47 炮最高，且首次越过后缀族 21 炮的实测天花板 `0.70`。**
> **硬界（与 `E`、`e` 都无关）**：`r ≥ 2p − 1 − 2e/E ≥ 1.425 − 1 − 0.0125 = 0.4125`。
> ⇒ ① `u ≈ 1`、`r ∈ [0.4125, 0.425]`；② `v169` 与 `v218` **池完全相同**（都是全数组）⇒ **今晚第一个"同覆盖面下的干净单变量对照"**成立，`r` 的跃升可放心归因到"扫描序起点"这一维，不需要任何跨炮 shape 假设。
> ⇒ ③ **剩下的 58.75% 有两个自洽故事**：**S3 = `H_local`**（选区已全对，只差 `row1` 该写 `j − ptr_x[b]`，`r = f₀ ≈ 0.4125`）与 **S2 = 批号/起点对批 0 无效**（`r = 1 − f₀`，`f₀ ≈ 0.5875`）。
> **S3 先验高得多**：它精确兑现 01:1x 的闭式 `p = (1 + f₀)/2`（`f₀ = 0.425 ⇒ 0.7125`），而旧后缀族上界 `0.70 ⇔ f₀ ≤ 0.40` ——**两个独立来源在同一数值会合**。
> ⇒ ④ **第 6 炮 = `v219-wraplocal`**（`v218` + `row1 = j − xb`，md5 `EAD87B6F`，门禁 `PASS`、`S6 = wrap-attrlocal-local-scan`，≥ `02:32:21`）：**`1.0` ⇒ S3 定案、用例 3–8 打开**；`≈0.71` ⇒ S3 否、S2 上位。详见 `FIRE_1118.md` §4.10 / §4.11。
>
""" + anchor
ta = ta.replace(anchor, ins)

with io.open(A, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ta)
ba = open(A, 'rb').read()
sa = ba.decode('utf-8')
assert ba.count(b'\r\n') == 0
assert not [c for c in sa if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md', len(ba), 'B', sa.count('\n'), 'lines  (<65536:', len(ba) < 65536, ')')
print('v218 occurrences:', sa.count('v218-wrapscan'))
