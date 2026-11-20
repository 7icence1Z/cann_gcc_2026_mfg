# -*- coding: utf-8 -*-
"""记第 10 炮（v226-pxbatch）读入 NOTES §5 + FIRE §4.17 + 台账。"""
import io
import subprocess
import sys

SID = '6afcb9f06bd0f9be375813e7'
C1, C2, US1, US2 = '38.810', '0.40625', '38.810', '11.053'

# ---------- 1) 包 NOTES §5 ----------
P = 'ops/radius/v226-pxbatch/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 04:32:47，真机判题）

| 项 | 值 |
|---|---|
| sid | `%s` |
| 用例 1 | **Pass `%s µs`**（tbest 9.163 µs） |
| 用例 2 | **WA `precision = %s`（`65/160`）`%s µs`** |
| 用例 3–8 | `Skipped`（索引类输出只有 `precision == 1.0` 算 Pass，判题遇首个失败即停） |
| 结论 | **`ptr_x` 落批这一支被否**：同池同序同坐标，只把"查询 `i` 属于哪个批"从 `searchsorted(ptr_y)` 换成 `upper_bound(ptr_x)-1`，读数从 `v218` 的 `0.7125` 掉到 `0.40625`（`−0.30625`）。 |

### 5.1 怎么读这个数（照纪律，不做跨炮定量）

- `0.40625 < 0.5`。用槽级分解 `p = (u + r + 2e)/(2E)` 看：golden 的 `e/E = 1/160 = 0.00625`（`v186` 实测比例），
  于是 `2p = 0.8125 ⇒ u + r + 2e ≈ 0.8125 ⇒ u + r ≈ 0.8`。**`u` 与 `r` 都不可能为 1** ⇒ 至少有一个缺口。
- 与 `v218` 的 `0.7125`（⇒ `u + r ≈ 1.4125`，即 `u ≈ 1`、`r ≈ 0.4125`）对照：`ptr_x` 落批**同时**把覆盖面与"选对"都拉低了。
  这与"`ptr_x` 是 x 空间的偏移，用它去索引 y 空间的查询号 `i` 本身量纲不对"一致（`n ≠ m` 时 `upper_bound(ptr_x, i)` 会把查询塞进错误的批）。
- ⚠️ 用例 2 每炮重随机，**跨炮的绝对差值不受保护**（纪律 2 / `AGENTS.md` §0.0b）。这里能说的只有一句：
  **如果 `ptr_x` 落批是对的，这一炮应该显著高于 `0.7125` 而不是低于它**；它低了 0.31，方向上不像是"对了但形状差"。
- 题面 **L254** 括号「同一 batch 内即 `j = i - ptr_x[b]`」的正确读法因此被这条读数反证：
  那个括号里的 `ptr_x[b]` 是**已经在同一批里**的语境（`j` 是 x 空间的量），**不是**"用 `ptr_x` 给查询号定批"。

### 5.2 排除了什么、下一步

- 排除：`batch='px'`（落批用 `ptr_x`）。仍然活着的"落批/起点"变体：`equal`（查询号均分，`v224` 已备）、
  以及**起点取 `ptr_y[b]`**（`v229-pystart`，已备、门禁 `S6 = wrap-pystart-global-scan` PASS）。
- 排在第 11 炮（≥ `05:02:47`）= `v229-pystart`：单炮内 `(1+f₀)/2 ∧ v169=0.50625` 联立要求
  **`R(0) = 0` 且 `R(b) ≠ ptr_x[b]`（`b ≥ 1`）**，`R(b) = ptr_y[b]` 正是满足这两条的最短一行改动。
""" % (SID, C1, C2, US2)

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v226 NOTES ->', len(b), 'B')

# ---------- 2) FIRE_1118.md §4.17 ----------
P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.17' not in t2
sec2 = """
---

### §4.17 第 10 炮（`v226-pxbatch`，2026-11-18 04:32:47）：`precision = 0.40625` ⇒ **`ptr_x` 落批被否**

| 项 | 值 |
|---|---|
| sid | `6afcb9f06bd0f9be375813e7` |
| 用例 1 | **Pass `38.810 µs`** |
| 用例 2 | **WA `0.40625`（`65/160`）`11.053 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-pxbatch-global-scan`（`S6` 唯一命中；`cell_diff` 累计 0 唯一，第二近 56，同窗最近竞争格 737） |
| 唯一变量 | "查询 `i` 属于哪个 x 批"：`searchsorted(ptr_y)-1` → `upper_bound(ptr_x)-1` |

**判决：`0.40625` 比 `v218` 的 `0.7125` 低 `0.31` ⇒ `batch='px'` 排除。**
题面 L254 括号「同一 batch 内即 `j = i - ptr_x[b]`」不能被读成"用 `ptr_x` 给查询号定批"——
那个 `j` 是 x 空间的量，"同一 batch 内"是前提，不是待求的映射。

⇔ **第 11 炮（≥ `05:02:47`）= `v229-pystart`**（起点 `xf = ptr_y[b]`，门禁 `S6 = wrap-pystart-global-scan` PASS、
`cell_diff` 0 / 第二近 28、A 组实测 `ptr_x==ptr_y ⇒ 与 v218 逐字节相同` 7/7）。
它虽然改的也是"起点"，但**换的是空间**（y 偏移去索引 x 数组），与 `v226`（换的是"哪个批号"）是两个不同的东西：
- `v226` 错的机制：批号错 ⇒ 起点错，且**覆盖面也掉**（`u+r ≈ 0.8 < 1`）。
- `v229` 的机制：批号仍由 `ptr_y` 定，只有起点数值换空间 ⇒ 覆盖面不受影响。
⇒ 若 `v229` 也读 `≈0.4–0.7` 且不是 `1.0`，则"起点规则"这一维**三个自然候选（`0` / `ptr_x[b]` / `ptr_y[b]`）全部否掉**，
下一炮转 `v224-wrapequal`（查询号均分落批）与 `v228-ycand`（候选点换成 y）。
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

# ---------- 3) 台账 ----------
for cmd in (['python', 'tools/shots.py', 'add', SID, 'v226-pxbatch', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-500:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-600:])
        sys.exit(1)
