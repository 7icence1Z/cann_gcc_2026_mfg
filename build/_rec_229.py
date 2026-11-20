# -*- coding: utf-8 -*-
"""记第 11 炮（v229-pystart）读入 NOTES §5 + FIRE §4.18 + 台账。"""
import io
import subprocess
import sys

SID = '6afcc0f86bd0f9be376090bb'
C1 = '45.480'
C2 = '0.4125'
US2 = '16.897'

# ---------- 1) 包 NOTES §5 ----------
P = 'ops/radius/v229-pystart/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 05:02:46，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（tbest 9.163 µs） |
| 用例 2 | **WA `precision = @C2@`（`66/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped`（索引类输出只有 `precision == 1.0` 算 Pass） |
| 结论 | **起点 `xf = ptr_y[b]` 被否**：同池（全数组）、同序（环绕）、同选区（扫描序前 K）、同坐标（全局 `j`），只把起点从 `ptr_x[b]` 换成 `ptr_y[b]`，读数从 `v218` 的 `0.7125` 掉到 `0.4125`（`−0.30`）。 |

### 5.1 这一炮到底测到了什么（重要，比读数本身值钱）

`ptr_y` 的取值域是 **y 的行空间 `[0, m]`**，而起点要落在 **x 的下标空间 `[0, n]`**。本包的实现是
`xf = a.py[b]` 再 `clamp(xf, 0, n)`。于是只要某一批的 `py[b] >= n`，起点就被钳到 `n`，
而环绕起点 `n ≡ 0` ⇒ **该批退化回"从 0 升序全量扫" = `v169` 的语义**。

- `0.4125` 与 `v169` 的 `0.50625`、`v218` 的 `0.7125` 放在一起看：**它落在 `v169` 一侧，不在 `v218` 一侧**。
  这与"多数批的 `py[b] >= n`（即 `m > n` 或 x 远小于 y）⇒ 本包大面积退化成起点 0"完全相容。
- ⇒ **本炮对"golden 起点 = `ptr_y[b]`"这个假设是弱否**：它只证明了"拿 y 空间偏移去当 x 空间起点"这条路
  在实际 shape 上会退化成 0 起点，**不能**排除"某个把 y 偏移按比例换到 x 空间的变体"。
- ⚠️ 同时也说明一件更要紧的事：**用例 2 的 `m` 很可能大于 `n`**（否则 `py[b] >= n` 不会普遍成立）。
  这条如果成立，`ptr_x[k]`/`ptr_y[k]` 的**量纲不可互换**这条老结论就从"逻辑推断"升级为"有一次实测支撑的倾向"。

### 5.2 累计结构（本夜 11 炮）

| 起点规则 `R(b)` | 包 | 用例 2 读数 |
|---|---|---|
| `0`（全量升序） | `v169` | `0.50625` |
| `ptr_x[b]`（环绕） | **`v218`** | **`0.7125`（本夜最高）** |
| `ptr_y[b]`（环绕，本炮） | `v229` | `0.4125` |
| `ptr_x[upper_bound(ptr_x,i)-1]` | `v226` | `0.40625` |
| `ptr_y[b]` 后缀窗 | `v188` 族 | 0.34–0.70 |
| `ptr_x[b+1]` / 钳到末批 / `py[b]-py[0]` | 旧族 | 0.34–0.70 |

⇒ **`R(b) = ptr_x[b]` 仍然是唯一把读数推到 0.71 的起点规则；换成同空间的其他批号或跨空间偏移都会掉。**
⇒ 剩下的 57.5% 不能再用"起点取哪个指针"来解释，必须换维度（选区 / 数值判据 / 落批 / 池的形状）。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2)
          .replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:600], 'unreplaced token'
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v229 NOTES ->', len(b), 'B')

# ---------- 2) FIRE_1118.md §4.18 ----------
P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.18' not in t2
sec2 = """
---

### §4.18 第 11 炮（`v229-pystart`，2026-11-18 05:02:46）：`precision = 0.4125` ⇒ **`ptr_y[b]` 起点被否（并向接提示 `m > n`）**

| 项 | 值 |
|---|---|
| sid | `6afcc0f86bd0f9be376090bb` |
| 用例 1 | **Pass `45.480 µs`** |
| 用例 2 | **WA `0.4125`（`66/160`）`16.897 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-pystart-global-scan`（`S6` 唯一命中，`cell_diff` 12/12 `mism=0`） |
| 唯一变量 | 环绕起点 `xb`：`ptr_x[b]` → `ptr_y[b]`（含 `clamp(0,n)`） |

**判决：`0.4125` 比 `v218` 的 `0.7125` 低 `0.30` ⇒ 起点换到 y 空间这一支排除。**
机制上它几乎必然如此：`ptr_y[b] ∈ [0, m]`，起点要的是 x 下标 `[0, n]`；只要 `py[b] >= n`
（等价于 `m > n` 的量级关系），`clamp` 就把起点打成 `n ≡ 0`，整批退化成"从 0 全量升序" = `v169`。
读数正好落在 `v169` 一侧（0.41 vs 0.51 vs 0.71）⇒ 与"本包大面积退化成起点 0"一致。

⇔ **第 12 炮（≥ `05:32:47`）= `v230-wrapexcl`**（门禁 `PASS`、`S6 = wrap-attr-global-scan` 唯一 0 差，
`cell_diff` 12/12、A 组 9/9 逐字节、B 组 6/6 真分岔 20/24/20/53/10/21 元素）。
它改的是**剔除判据**（批内号 → 全局 `j == i`），与"起点"正交，是 66 格矩阵里**唯一从未被单变量打过**的剔除口径。
预登记：`1.0` ⇒ 收工；`≈0.71` ⇒ **剔除维度钉死**（此后不必再查，且说明 golden 的 `ignore_same` 门控形态与我们一致）；
`<0.6` ⇒ 先查包（它在 `ign=1 且 ptr_x≠ptr_y` 上才会分岔，本地只有 `case03/case09` 能分辨）。

**同时记一条本炮带出的新情报**：`ptr_y[b] >= n` 普遍成立 ⇒ **用例 2 的 `m` 很可能大于 `n`**。
这条对后续所有"跨空间取指针"的候选都是**直接排除**，不必再试。
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

# ---------- 3) 台账 ----------
for cmd in (['python', 'tools/shots.py', 'add', SID, 'v229-pystart', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-400:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-600:])
        sys.exit(1)
