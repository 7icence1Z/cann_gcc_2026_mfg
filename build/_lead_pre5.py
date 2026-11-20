# -*- coding: utf-8 -*-
"""(1) AGENTS.md 顶部 🔵 块按 audit186 判词改口径；(2) FIRE_1118.md 写第 5 炮预登记 §4.9。"""
import hashlib
import io

# ---------------------------------------------------------------- AGENTS.md
A = 'AGENTS.md'
ta = open(A, encoding='utf-8', newline='').read()
assert ta.count('\r\n') == 0

old = """> - 用例 2 的 `E₂ = 160`、`D₂ = 320`、**golden 填充 159/160（空 1 槽）**：由 `v186-fillrate` 用例 1 Pass、用例 2 = `0.00625 = 1/160` 直接得（`p = e/E`）。⚠️ 待 `build/audit186` 复核其 kernel 是否真写全空，复核前按"有条件可引用"处理。"""
new = """> - 用例 2 的 **golden 空槽占比 = `1/160`（填充 99.375%）**：由 `v186-fillrate` 用例 2 = `0.00625 = 1/160` 得（`p = e/E`）。
>   ⚠️ **`audit186` 2026-11-18 01:5x 复核后的口径（必须照此写）**：这是**比例**，`E₂` 无关；**`E₂ = 160`、`D₂ = 320`、空 1 槽这三个绝对量一律不可引**（`1/160` 网格只给"`E₂` 是 160 的整数倍"这一必要条件，`160` 与 `320` 至今未分辨）。
>   另两个前提写在引用处：**C1** 该探针的门控是 `a.by > 1`（不是无条件）⇒ `by₂ ≥ 2` 是由 `0.00625` 自身反推的必要条件，**不是实测**；**C2** golden 的空槽标记必须恰为 `(-1,-1)`（若写 `0` 本探针会读 `0`）——`C2` 由用例 1 的 `1.0` + `v180`/`v177` 差分 + 题面 `:257/:269/:310` 支撑。
>   反面：`v186` 的用例 1 **Pass 对"全空"零信息**（门控关着，跑的就是 `v115`；真正的全空探针 `v180` 在用例 1 读 `0.87875`）。详 `build/audit186/REPORT.md` §1/§4。"""
assert ta.count(old) == 1
ta = ta.replace(old, new)

# 追加一格参考仪表登记（wrap 格是新加的，必须留痕，否则别人不知道 radius_ref 变了）
anchor = """**现行的出炮依据只看三处**"""
add = """> 🔧 **2026-11-18 01:5x 仪器变更（唯一一次，别人接手必须知道）**：`tools/radius_ref.py` md5 `e7134eab…` → **`3a8af7ea…`**，
> 新增 `window='wrap'` 与两格矩阵项 `wrap-attrlocal-global-scan` / `wrap-attrlocal-local-scan`（环绕扫描：池 = 全数组，顺序从 `ptr_x[b]` 起）。
> `WINDOWS` 元组**未动**（正交 18 格与 `scan == want` 断言逐元素不变）。改完的三条独立回归：
> ① `--selftest` **25/25 PASS**；② `v115` 仍逐元素等于 `suffix-attrlocal-global-scan`；③ `v218` 逐元素等于 `wrap-attrlocal-global-scan`（= build218 自写独立参考的 12/12 零差）。

"""
assert ta.count(anchor) == 1
ta = ta.replace(anchor, add + anchor)

with io.open(A, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ta)
ba = open(A, 'rb').read()
sa = ba.decode('utf-8')
assert ba.count(b'\r\n') == 0
assert not [c for c in sa if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md', len(ba), 'B', sa.count('\n'), 'lines  (<65536:', len(ba) < 65536, ')')

# ------------------------------------------------------------ FIRE_1118.md
F = 'build/overnight/FIRE_1118.md'
tf = open(F, encoding='utf-8', newline='').read()
assert tf.count('\r\n') == 0

SEC = """
## 4.9 第 5 炮预登记（2026-11-18 02:0x 发射）= `v218-wrapscan`（`H_wrap` 环绕扫描）

**包**：`ops/radius/v218-wrapscan`，kernel md5 **`B2B1D4F8AA337BFDFD45E0F6627F824A`**、15040 B / 335 行；
底座 `v115-suffixlocal`（md5 `3D62A584`、14117 B / 324 行），`git diff --no-index` = **5 hunk / 14+ 3-**，循环体内部一行未动。

**门禁（02:0x 由 lead 亲自复跑）**：`RESULT: PASS 可以提交`
```
OK [S6] 实现语义 = wrap-attrlocal-global-scan
OK [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 ⇒ 不阻断
```
S6 之所以能从 FAIL 转 PASS：**不是改 kernel 迁就门禁**，而是给 `tools/radius_ref.py` 加上了这一格（md5 `e7134eab…`→`3a8af7ea…`，见 `AGENTS.md` §0.4 上方留痕）。
改完三条回归：`--selftest 25/25`、`v115` 仍 0 差命中自己的格、`v218` 0 差命中新格；另有 build218 用**自己独立写的** numpy 参考对真 kernel 12/12 零差（含 9 条 `bx>1`，证明第二段 `[0, xb)` 真的执行了）。

**唯一变量（相对 `v115`）**：扫描顺序。`v115` 只扫 `[px[b], n)`（池窄）；`v218` 从 `px[b]` 起扫**整个数组**并环绕（`px[b], …, n-1, 0, …, px[b]-1`），两段共用**同一个** `cnt` 与**同一个** `k` 上限。
⇒ 池覆盖 = 全数组（与 `v169-fullscan` 同覆盖面，`u/E ≈ 0.99` 且**与批划分无关**），顺序仍从 `px[b]` 起（继承 `v115` 的 0.40 那点 `r`）。

**用例 1 构造性安全**：`bx₁ = by₁ = 1`（`v215-bxby` 实测）⇒ `seg=false` ⇒ `xb=0, xe=n` ⇒ pass 0 = `[0,n)` 纯升序、pass 1 空转 ⇒ **与 `v169`（已 Pass）/`v115` 逐位相同**。
已亲自读守卫确认：`seg` 开且 `b ≥ bx` 时 `xb=0, xe=0` ⇒ 两段都不进循环 ⇒ 与 `v115` 同样什么都不填（**不引入新行为**）。

**读法（发射前预登记，不许事后改）**：

| 用例 2 读数 | 判决 | 下一步 |
|---|---|---|
| **`1.0`** | `H_wrap` 命中、用例 2 解开 ⇒ **用例 3–8 首次真正执行** | 收工，转性能 |
| **`≈0.50–0.52`**（与 `v169` 的 `0.50625` 同值） | 顺序维度与"从 0 升序"等价 ⇒ **扫描顺序不是缺口**；覆盖面已满分（本包与 `v169` 同池）⇒ `r ≈ 0` 的原因只剩"取哪 K 个"或"坐标/落批" | 转 `v192-equalbatch`（落批）或 `H_dist_order`（距离升序输出） |
| **`0.52 < p < 0.99`** | `r` 抬起来了但没到 1 ⇒ 环绕方向对了一半，起点还差一点 | 下一炮：把起点换 `py[b]`（`v219`）或 `px[b]+1` |
| **`< 0.45`** | 与"池 = 全数组"矛盾（覆盖不该掉） | **先查包**：`cnt`/`k` 共用是否写错、`seg` 门控是否误伤；不许据此给任何假设排序 |

⚠️ 一条必须写在前面的先验：本包的 `u` **与批划分无关**（池 = 全数组），所以 `v169` 家族那种"稳定在 0.50–0.51"正是本包失败时的预测值 —— 即 **`≈0.506` 这个读数本身是有信息量的**（它证明覆盖面满分而顺序白改），不是"又一个中间值"。
"""

marker = '\n## 5'
assert tf.count(marker) >= 1, tf.count(marker)
i = tf.index(marker)
tf = tf[:i] + SEC + tf[i:]
with io.open(F, 'w', encoding='utf-8', newline='\n') as f:
    f.write(tf)
bf = open(F, 'rb').read()
sf = bf.decode('utf-8')
assert bf.count(b'\r\n') == 0
assert not [c for c in sf if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md', len(bf), 'B', sf.count('\n'), 'lines')
print('  §4.9 位置:', sf.index('## 4.9'), '/', len(sf))
