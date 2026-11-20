# -*- coding: utf-8 -*-
"""记第 15 炮（v236-dgeneric）：NOTES §5 + FIRE §4.26 + 台账。"""
import io
import subprocess
import sys

SID = '6afcdd266bd0f9be3782fa24'
C1 = '47.093'
C2 = '0.55625'
US2 = '17.290'

P = 'ops/radius/v236-dgeneric/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 07:02:59，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（`D₁ ∈ {2,3}` ⇒ 走的是与 `v218` 同一个模板实例，构造性安全被实测确认） |
| 用例 2 | **WA `precision = @C2@`（`89/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped` |
| 结论 | **`D₂ ≥ 4` 不成立**（否则通用路径应读出 `1.0`）；且本包的读数**同时给出一条关于"数据是否固定"的硬证据**，见 §5.1。 |

### 5.1 这一炮意外地给 `VOID_1118.md` §2 添了一条实测旁证

本包的 A 组已实测：**`D ∈ {2,3}` 时与 `v218` 逐字节相同**（13/13 差异元素 0），改动只在 `D ≥ 4` 的新路径上。
于是：

| 包 | 在 `D₂ ∈ {2,3}` 时的行为 | 用例 2 读数 |
|---|---|---|
| `v218-wrapscan` | 同一个模板实例 | `0.7125` |
| 本包 | **逐字节相同**（A 组） | **`0.55625`** |

⇒ 两个"在被测 shape 上行为完全相同"的包读出**不同**的 precision，只有两种解释：
① **用例 2 每次提交的数据/形状不同**（`VOID_1118.md` §2 的结论，与本表完全一致）；
② `D₂ ≥ 4`，且 `v218` 的旧 2 维路径**碰巧比**本包的通用路径更接近 golden（先验很低：通用路径已用 numpy 在 `D∈{4,5,8}` 上 50 条查询、全部槽位逐位复算相等）。
⇒ **以 ① 为主**。第 17 炮（`v218` 原包重发，≥ `08:03:05`）是这一条的干净判决，见 `FIRE_1118.md` §4.24。

### 5.2 `0.55625` 本身的位置

`0.55625 > f_g/2 = 0.4969` ⇒ 按 `VOID_1118.md` §1 的槽级模型，**这一炮我们填满了全部槽位**（`u ≈ 1`、`e ≈ 0`），
于是 `m_j/E = 2p − 1 ≈ 0.1125`（只有约 11% 的槽 `row1` 也对上）。
对照 `v218` 的 `0.7125`（`m_j/E ≈ 0.418`）：**同一个语义、两次提交、`row1` 命中率 11% vs 42%**
——这条差异**无法用"我们代码不同"解释**（A 组逐字节相同），只能来自数据或 `D≥4` 情形，与 §5.1 的判断一致。
⇒ 另有一条方法论后果：**"`row1` 命中率"不是我们代码的性质，而是"这一次抽到的数据"的性质** ⇒ 任何"把 41.8% 当系统缺口去反查"的方案（`HANDOVER §7.4` 情形 B）只有第 17 炮判定为"数据固定"后才成立。

### 5.3 通用路径的处置

`D ≥ 4` 既然不是用例 2，本包的价值落在**用例 3–8**（它们至今从未执行）。
**保留本包作为 `D ≥ 4` 时的正确性保障**（它比 `v218` 严格更好：`D ∉ {2,3}` 时不再误用 2 维距离），
但它**不是**用例 2 的答案。若日后 `D₂` 被别的手段证明 `≥ 4`，这一炮读出的 `0.55625` 就是"通用路径也不对"的证据。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2).replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:300]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v236 NOTES ->', len(b), 'B')

P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.26' not in t2
sec2 = """
---

### §4.26 第 15 炮（`v236-dgeneric`，2026-11-18 07:02:59）：`precision = 0.55625` ⇒ **`D₂ < 4`；并给"数据每炮变"添了一条实测旁证**

| 项 | 值 |
|---|---|
| sid | `6afcdd266bd0f9be3782fa24` |
| 用例 1 | **Pass `47.093 µs`** |
| 用例 2 | **WA `0.55625`（`89/160`）`17.290 µs`** |
| 用例 3–8 | `Skipped` |
| 唯一变量 | 维度分派：`D ∉ {2,3}` 改走通用 D 标量路径（`D ∈ {2,3}` 与原包逐字节相同，A 组 13/13） |

**判决一**：`D₂ ≥ 4` **不成立**（若成立，通用路径应在 `D≥4` 上读出 `1.0`；读 `0.55625` ⇒ `D₂ ∈ {2,3}`，
或通用路径在语义上也错）。⇒ `OPTS2` 的"点云常带 4 维特征"这个先验**被实测否掉**，`D` 这一维可以关账（用例 2 上是 2 维或 3 维）。

**判决二（本炮最值钱的东西，不是语义，是方法论）**：
`v218`（`0.7125`）与本包（`0.55625`）在 `D₂ ∈ {2,3}` 上**行为逐字节相同**（A 组实测），却读出不同的 `precision`。
⇒ 与 `VOID_1118.md` §2 的算术结论**一致**：**用例 2 每次提交的数据/形状不同**。
⇒ 于是 `m_j/E` 这个量（`v218` 的 `0.418`、本包的 `0.1125`）**是数据性质，不是代码性质**
⇒ `HANDOVER §7.4` 情形 B（"按 `41.8%` 是哪一类槽反查"）**只有第 17 炮判定为"数据固定"后才允许启动**。

**判决三**：`0.55625 > f_g/2 = 0.4969` ⇒ 这一炮**填满了全部槽位**（`u ≈ 1`、`e ≈ 0`）。
这是 `v218` 之后第二个落在 `0.4969` 之上的读数，说明"填满"对我们不稀奇，**缺口确实在 `row1` 而不在覆盖**。

### §4.26b 现状：语义维度全部关账，剩下三类

| 类 | 内容 | 状态 |
|---|---|---|
| A. 语义（池/起点/落批/选区/剔除/坐标系/维度） | 七个维度全部至少两个取值、无一 `1.0` | **关账**，白天再打语义变体 = 纯赌博 |
| B. 实现窟窿（题面明文 vs 我们的代码） | `by > bx` 整批空（`v235`）、`r` 未平方（`v240`）、`D≥4`（本包，已证不是用例 2）、**bf16 完全没实现** | 见 `build/_dtype_audit/REPORT.md` |
| C. 性能 | `O(m·n)` 标量扫描；用例 1（`n,m ~ 2.4e3`）已要 35–61 µs，`n,m ≤ 1e6` 的用例 3–8 必 TLE | 语义通了立刻成为唯一的坎 |
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

for cmd in (['python', 'tools/shots.py', 'add', SID, 'v236-dgeneric', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-260:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)
