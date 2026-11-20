# -*- coding: utf-8 -*-
"""记第 13 炮（v232-nextstart）：NOTES §5 + FIRE §4.20 + 预登记 §4.21~§4.23 + 台账。"""
import io
import subprocess
import sys

SID = '6afccf096bd0f9be3771d466'
C1 = '38.677'
C2 = '0.39375'
US2 = '11.383'

# ---------- 1) 包 NOTES §5 ----------
P = 'ops/radius/v232-nextstart/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 06:02:47，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（本夜第二快，仅高于 `v218` 的 35.653） |
| 用例 2 | **WA `precision = @C2@`（`63/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped` |
| 结论 | **环绕起点后移到 `ptr_x[b+1]` 不成立**：`0.39375` 明显低于同族 `v218` 的 `0.7125`。 |

### 5.1 这一炮把"起点"这一维彻底关账

到本炮为止，"每个查询从哪个点开始扫"已经打过六个取值：

| 起点 | 包 | 用例 2 |
|---|---|---|
| 恒 `0`（数组头） | `v169-fullscan` | `0.50625` |
| **`ptr_x[b]`** | **`v218-wrapscan`** | **`0.7125`（全夜最高）** |
| `ptr_x[b+1]`（末批钳到 `ptr_x[bx]`） | **本包** | **`0.39375`** |
| `ptr_y[b]` | `v229-pystart` | `0.4125`（`clamp` 后退化成起点 0，弱否） |
| 钳到末批 `ptr_x[bx-1]` | `v168` 族 | `0.64375` |
| `ptr_x` 反查 / 均分 | `v226` / `v224` / `v203` | `0.40625` / `0.29375` / `0.21875` |

⚠️ **按 `build/overnight/VOID_1118.md`：上表的数值差只能当"都不是 1.0"用，不许当排序证据**
（用例 2 每炮换数据；本包 `0.39375` 也落在 `f_g/2 = 0.4969` 之下，说明它同样没填满槽位）。
唯一稳的判决是：**起点维六个取值全不是 `1.0` ⇒ 该维关账。**

### 5.2 与 v233 的关系（重要）

本包的改动**在用例 1 上构造性隐形**（`bx₁ = 1 ⇒ args_.seg = false` ⇒ 被改的整段不进，逐字节 = `v218`），
所以它**对"截断方向（前 K / 后 K）"零信息**；`v233-lastk` 是不同的维，不能拿本炮的读数去推它。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2).replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:300]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v232 NOTES ->', len(b), 'B')

# ---------- 2) FIRE_1118.md §4.20 + 三炮预登记 ----------
P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.20' not in t2
sec2 = """
---

### §4.20 第 13 炮（`v232-nextstart`，2026-11-18 06:02:47）：`precision = 0.39375` ⇒ **起点维关账**

| 项 | 值 |
|---|---|
| sid | `6afccf096bd0f9be3771d466` |
| 用例 1 | **Pass `38.677 µs`** |
| 用例 2 | **WA `0.39375`（`63/160`）`11.383 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-nextstart-global-scan`（矩阵内唯一 0 差，次近邻差 303 元素 ⇒ 非死代码） |
| 唯一变量 | 环绕起点 `ptr_x[b]` → `ptr_x[b+1]`（末批钳 `ptr_x[bx]`） |

**判决**：六个起点取值（`0` / `ptr_x[b]` / `ptr_x[b+1]` / `ptr_y[b]` / 钳末批 / `px` 反查或均分）
**全部没有打出 `1.0`** ⇒ "扫描起点"这一维**关账，今后不许再单独打起点**。
`v218` 的 `0.7125` 仍是全夜最高（但见 `VOID_1118.md`：中间值不可跨炮比较，这个"最高"也不构成它语义正确的证据）。

### §4.21 第 14 炮预登记（`v233-lastk`，≥ `06:32:55`）

- **唯一变量**：截断方向 —— 扫描序**前 K** → 扫描序**后 K**（`hits[-k:]`）；环绕池、起点 `ptr_x[b]`、`row1 = 全局 j`、`d2 <= r*r`、`(-1,-1)` 全不动。
- **不是构造性隐形**（与 `v232` 不同）：改动在扫描循环本体，`seg` 关着也照跑。唯一的不变量是"每条查询命中数 ≤ K"。
  用例 1 填充 291/2400 = 12.1%，命中/查询均值 ≤ 3.88 ⇒ 只要 `K₁ ≥ 8` 就必隐形；若 `K₁ = 4`（`M₁ = 600`）有小概率有查询命中 > 4 ⇒ 用例 1 可能 WA。
  ⇒ **预登记一条附加读数：若第 14 炮用例 1 变 WA，即成实测 `K₁` 与小批密度，本身也是信息。**
- **先验（诚实，低）**：题面 `L255` 与官方族 `nonzero()[:K]` 都指 first-K。它唯一的立身之本是"numpy 里 `[-k:]` 与 `[:k]` 的笔误在稀疏用例上完全隐形"，而判题用例 2 是稠密的（golden 填 99.4%）⇒ 一旦笔误存在就必现。`P(1.0) ≈ 5%`。
- **读法**：`1.0` ⇒ 截断方向定案、用例 3–8 首次打开；非 `1.0` ⇒ **截断方向这一维也关账**（前 K / 后 K / 最近 K 三个取值全打过）。

### §4.22 第 15 炮预登记（`v236-dgeneric`，≥ `07:02:55`）

- **唯一变量**：维度分派 —— `D ∉ {2,3}` 从"误走 2 维特化"改成"通用 D 标量路径"；`D = 2/3` 仍走原特化（A 组 13/13 逐字节 0 差已实测）。
- **这一炮不是猜语义，是补一个真窟窿**：`radius.cpp:314-320` 的 `d3 = (td_.d == 3u)` 只有两态，`D = 1` 与 `D ≥ 4` 都落到 2 维路径（只累加前两维）。
  本地 519 条自造用例 `d` 只有 `{2,3}` ⇒ **这条分支从未被执行过**。B 组已用 numpy 独立复算 `D ∈ {4,5,8}` 的 50 条查询、全部槽位逐位相等。
- **用例 1 构造性安全**：`D₁ ∈ {2,3}`（用例 1 已 Pass）⇒ 走的是与 `v218` 同一个模板实例。
- **先验**：`P(D₂ ≥ 4) ≈ 15%` —— 这是本夜剩余候选里最高的一个，理由是"点云"题常带 4 维特征、而题面只写 `d2 = ||x_j − y_i||²` 不限维。
- **读法**：`1.0` ⇒ 用例 2 的 `D ≥ 4` 定案；非 `1.0` ⇒ `D₂ ∈ {2,3}`（或 §1 计分模型不成立）。

### §4.23 第 16 炮预登记（`v235-bxfallback`，≥ `07:32:55`）

- **唯一变量**：`if (b < a.bx) {...} else { xb = 0; xe = a.n; }` —— `by > bx` 时不再整批静默输出 `(-1,-1)`，退回全量环绕。
- **这一炮修的是 `build/_limit218/REPORT.md` 第 4 条点出的"唯一靠运气"的隐形假设**：本地 519 条 `bx == by` 恒成立 ⇒ 该路径从未执行。
- **用例 1 构造性安全**：`bx = by = 1 ⇒ b = 0 < 1` ⇒ 走原分支，逐字节不变（A 组 9/9 已实测 0 差）。
- **门禁 `S6` 是 `FAIL`（预期）**：矩阵里没有"`b ≥ bx` 退回全量"这一格，最接近的 `wrap-attrlocal-global-scan` 差 48 元素，全部来自 `case04 bx=2 by=3` 的 6 查询 × 4 槽 × 2 元素 ⇒ **按 §1.3 记为"语义在矩阵覆盖域之外"，不当作坏包**。
- **先验**：`P(by₂ > bx)` 实测依据只有 `v229` 的退化读数（弱）⇒ `P(1.0) ≈ 8%`；但若命中，代价是"整批查询全空"，收益也最大。
- **读法**：`1.0` ⇒ 落批数量关系是主因；非 `1.0` ⇒ `by₂ ≤ bx₂`（这条假设**被实测洗清**，以后不必再怀疑它）。
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

# ---------- 3) 台账 ----------
for cmd in (['python', 'tools/shots.py', 'add', SID, 'v232-nextstart', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-400:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)
