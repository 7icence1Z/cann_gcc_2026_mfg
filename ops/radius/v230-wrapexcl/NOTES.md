# v230-wrapexcl —— wrap 池 × 门控全局号剔除（单变量）

> 底座 **`ops/radius/v218-wrapscan`**（kernel md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B，335 行；
> 实测读数：用例 1 `Pass 35.653 µs`、用例 2 **`0.7125`（114/160）**）。
> 本包 kernel md5 **`806B617FA8055A20656217B9742A5924`**，**16039 B / 347 行**，`CR=0`。
> 状态：**门禁 `PASS 可以提交`，尚未发射**（发射时机由 lead 定，本炮最早 `2026-11-18 05:32` 之后）。
> 语义格：**`wrap-attr-global-scan`**（= window `wrap` + batch `ptr_y` + 起点 `ptr_x[b]` + row1 全局号 +
> **门控**全局剔除 `j == i`）。门禁与 `cell_diff` 都报这一个名字，且是**唯一** 0 差格。

---

## 0. 一句话

在 `v218-wrapscan` 上**只改 5 行剔除判据**：把"批内号相等"
`(j - xb) == (i - yb)` 换成题面 **L279** 的字面"全局号相等" `j == i`，**保留 `ignSame` 门控**；
窗、环绕顺序、取前 K、`(-1,-1)`、`d2 <= r*r`、批号映射（二分 + 单调前进）全部不动。`+17 / −5`。

---

## 1. 为什么改这 5 行

### 1.1 题面依据（raw-LF 口径，`grep` 与 `read` 一致）

- **L279**（属性表）原文：「`ignore_same_index` … 跳过 `j == i` 的索引对」。
  这是**全局号**，不是批内号；而 `v218` 的实现剔的是 `(j - xb) == (i - yb)`，
  即 `j = i + ptr_x[b] - ptr_y[b]`——只有 `ptr_x[b] == ptr_y[b]` 时才等价于 `j == i`。
- **L254** 括号里的「同一 batch 内即 `j = i - ptr_x[b]`」是**另一个**坐标系（批内局部号），
  它描述的是 `row1` 该写什么，不是剔除判据的基准。**L279 的措辞把基准钉死为全局号**。
- 剔除位置也不需要动：参照 `golden()` 是"先剔 `abs_j != i`，再 `[:k]` 截断"，
  kernel 的剔除在"计数递增之前"⇒ 天然是"先剔后截"，**顺序一致，不能移动**。

### 1.2 这一维在 wrap 池上**从未被测过**（本包的存在理由）

夜里的对照 `v169-fullscan`（全量窗）vs `v185`（全量窗 + 全局剔除）**零信息**：
- 两条都在 `full` 窗；
- 本地 519 条里 `bx == by` **519/519**，且 `full` 窗根本没有 `seg` 门控 ⇒ `xf = 0, yb = 0`；
- 于是批内判据 `(j - xb) == (i - yb)` **退化成** `j == i`，两种实现**逐字节相同**。

⇒「剔除基准是全局号还是批内号」这一维，**在 wrap 池（`start = ptr_x[b]`、`xb ≠ yb` 时两式分岔）上一次都没被打过**。
本包就是把它单变量钉死的那一炮。

### 1.3 门控 vs 无门控：定量拆分（本包最值钱的一条仪器结论）

`tools/radius_ref.py` 的 `golden()` 里，**只有 `excl in ('attr','attrlocal')` 按 `case.ignore_same` 门控**；
`excl in ('global','local')` 是**无门控**（永远剔）。本轮一开始矩阵里只有无门控的
`wrap-global-global-scan`，于是 12 条 `cell_diff` 用例上的错元素数如下（`build/_v230_attrib.log`）：

| 口径 | 12 条累计错元素 | 分布（逐条） |
|---|---|---|
| **门控全局**（=`excl='attr'`，本包 kernel） | **0** | 12/12 逐元素全等 |
| `wrap-global-global-scan`（**无门控**全局） | **128** | 全在 `ignore_same=0` 的 8 条上：`case00` 38 / `case02` 10 / `case04` 10 / `case05` 15 / `case06` 4 / `case07` 45 / `case10` 5 / `case11` 1（`case08` 也是 `ign=0`，但 `r=0` ⇒ 全空 ⇒ 0；`case01/03/09` 是 `ign=1`，此格与门控格**规则相同** ⇒ 0） |
| `wrap-attrlocal-global-scan`（门控**批内**，= `v218` 底座） | **31** | `case03` 20 + `case09` 11（两条 `ign=1 且 bx>1`、`ptr_x≠ptr_y`） |

⚠️ **"能不能分辨"有两种，别混**：
① 本包 vs `v218`（**门控全局 vs 门控批内**）= 只有 `case03`/`case09`（§4.3 说的就是这个）；
② 本包 vs `wrap-global-global-scan`（**门控 vs 无门控**）= 上表那 8 条（合计 128）。
① 动的是**剔除基准**、② 动的是**门控开关** ⇒ 两组用例各钉一个轴，**互不重叠**，不是重复的。

**⇒ 任何"全局剔除"的炮都必须保留 `ignSame` 门控。** 若按无门控实现，它在 8 条 `ignore_same=0`
的用例上会把 `j == i` 也剔掉，**连用例 1 都可能被毒死**：
用例 1 实测 `bx₁ = by₁ = 1`（`v215-bxby` 读数 `65`），此时 `xb = yb = 0`，
"剔 `j == i`"与"不剔"的唯一区别就是 `x[i]` 与 `y[i]` 的相互距离是否 `<= r²` 且落在前 K——
那不是构造性安全的，而是**靠数据碰运气**。而带门控时 `ignore_same=0` 整条分支短路，**逐字节无操作**。

### 1.4 仪器的一次扩展（谁改的、为什么、md5）

| 项 | 值 |
|---|---|
| 本轮开始时 `tools/radius_ref.py` | md5 `3A7481951D5384683EB10A3D0FCACB85`，**65 格** |
| 本轮结束时（lead 改） | md5 **`4228BC78D18DB5A2A9985C7C0AE80AFA`**，86443 B，**66 格**，`--selftest 25/25 PASS` |
| 新增格 | **`wrap-attr-global-scan`** = `window='wrap', excl='attr', jframe='global', order='scan', beyond='empty', batch='py', start='px'` |
| 保留不动 | `wrap-global-global-scan`（无门控全局，作为独立语义留在矩阵里） |

**为什么必须加**：`excl='global'` 在 `golden()` 里不看 `ignore_same`，而任务书钉死的 kernel 形式是
`if (!(ignSame && (j + N) == i))`——**带门控**。于是 S6 一度 `FAIL`（`最接近 wrap-equalbatch-global-scan，错 3 个元素`）。
本文 §1.3 的三行拆分就是当时的归因，lead 据此**纯增量**加了这一格（不动任何已有格）。
**本包作者没有修改 `tools/` 的任何字节**，只读调用其公开 API（`golden()` 接受任意 cell dict）。

---

## 1.7 机制上限自省：这一炮**先验不高**，价值在"把一维钉死"

（下面这段是 lead 的原话，照抄，不作美化）

> 我这一轮把"全局剔除"这条路的**机制上限**算了一遍——若 golden 剔 `j==i` 而我们剔
> `j0 = i + px[b] - py[b]`（`j0≠i`），两者列表只在"被剔的那个点恰好落在前 K+1 个命中里"时才分岔，
> 概率约等于单点命中率 `h`；`h` 通常在 0.05–0.3 ⇒ **这条路最多解释 5%–30% 的不一致，
> 解释不了用例 2 上约 58% 的不一致**。所以这一炮的先验不高，它的价值在于**把这一维一次钉死**
> （`≈0.71` ⇒ 剔除维度与"保持 `ignSame` 门控"这个口径都不用再怀疑了）。

⇒ 本包**不**主张"很可能中"；它主张的是"这一维从此不再是未知数"。
读数分支见 §2.4，判据只有 `1.0` 能定案（纪律 2/11：中间值跨炮不可归因）。

---

## 2. 单变量承诺与构造性安全

### 2.1 唯一变量

**5 行剔除判据**，一一对应，别的一律不动（本包 `+17 / −5`，其中 12 行是注释）：

| 底座行 | 本包行 | 底座 | 本包 |
|---|---|---|---|
| 142 | **154** | `if (!(ignSame && ((j + 0) - xb) == (i - yb))) {` | `if (!(ignSame && (j + 0) == i)) {` |
| 150 | **162** | `if (!(ignSame && ((j + 1) - xb) == (i - yb))) {` | `if (!(ignSame && (j + 1) == i)) {` |
| 158 | **170** | `if (!(ignSame && ((j + 2) - xb) == (i - yb))) {` | `if (!(ignSame && (j + 2) == i)) {` |
| 166 | **178** | `if (!(ignSame && ((j + 3) - xb) == (i - yb))) {` | `if (!(ignSame && (j + 3) == i)) {` |
| 177 | **189** | `if (!(ignSame && (j - xb) == (i - yb))) {` | `if (!(ignSame && j == i)) {` |

**没动**（逐条核过）：窗 `[xb, xe)`（`xe = a.n`，`:242/246`）、两趟环绕顺序
（pass0 `[xb, n)` + pass1 `[0, xb)`，`:140`）、"扫描序取前 K"（不是按距离）、
`cnt < k` 的截断与 `(-1,-1)` 填充（`:202-205`）、`d2 <= r*r`（float32 累加、顺序不变）、
批号映射——查询起点用二分（`:216`）、之后随 `i` 单调前进（`:228`），两处都没动、
`yb` 变量与调用点（只加 `(void)yb;`，与 `v202-faithful/op_kernel/radius.cpp:125` 同一惯例）。

### 2.2 三个"恒等"论证（为什么它不会伤已 Pass 的用例 1）

1. **`ptr_x == ptr_y` ⇒ 两式恒等**：`xb == yb` ⇒ `j - xb == i - yb ⇔ j == i`。
2. **`ignoreSame == 0` ⇒ 分支短路**：`!(0 && …)` 恒真 ⇒ 两种实现**逐字节相同**。
   这就是本包最重要的构造性安全点，A 组 9 条实测全部 `bytes_eq=True`（§4.5）。
3. **`bx == 1` ⇒ `seg=(bx>1)=false` ⇒ `xb = 0, yb = 0`**：两式又恒等。
   用例 1 实测 `bx₁ = by₁ = 1` ⇒ 本包在用例 1 上**逐字节等于 v218** ⇒ 用例 1 的 `Pass` 不可能被本包打掉。

### 2.3 本包**唯一**能改变行为的条件

```
行为改变 ⇔ (ignore_same == 1) ∧ (ptr_x[b] != ptr_y[b] 对某个 b)
```

- 若判题用例 2 的 `ignore_same = 0`，本包与 `v218` **逐字节相同**（一炮无效、但也无害）。
- 若 `ptr_x == ptr_y`，同样逐字节相同。
⇒ 所以读数若与 `v218` 同档（`≈0.71`），**不能**直接读成"全局剔除被否"——
它同样可以是"两个前提有一个不成立"。这正是纪律 11（恒等式不是证据）要防的过度解读。

### 2.4 读数分支（先登记，事后不许补）

| 读数 | 解释 |
|---|---|
| **`1.0`** | 定案：剔除基准 = 门控全局号，且"保持 `ignSame` 门控"这个口径正确；用例 3–8 打开 |
| `> 0.7125` 但 `< 1.0` | 行为确实变了（两个前提都成立），但还有别的错在；只能排除，不能定案 |
| `≈ 0.71` 同档 | **不可归因**：可能是 `ignore_same₂=0` 或 `ptr_x==ptr_y`，也可能是判据换了但集合恰好不变 |
| `< 0.7125` | 说明"门控全局"比"门控批内"更远；但仍受"用例 2 每炮重随机"限制，只能当方向性信号 |

⚠️ 纪律 2/11：用例 2 每炮重随机，**中间值跨炮比较不受保护**。本表只有第一行是判决书。

---

## 3. 文件清单与最小 diff

### 3.1 8 文件 md5（7 个与 v218 逐字节相同）

| 文件 | md5（v230-wrapexcl） | 字节 | 行 | 与 v218 |
|---|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | 390 | 21 | **同** |
| `NOTES.md` | 本文件（每次改都会变） | — | — | 不同（预期） |
| `README.md` | `3C478C6942438C923034115991C73624` | 391 | — | **同** |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | 599 | — | **同**（含 24 处 CRLF，与底座一致；A6 只查 4 个上传源文件） |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 | — | **同** |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 293 | — | **同** |
| `op_kernel/radius.cpp` | **`806B617FA8055A20656217B9742A5924`** | **16039** | **347** | 改（+17/−5） |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 | — | **同** |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 | — | **同** |

复核脚本：`build/_v230_00_table.py` → `build/_v230_table.log`（逐字节比对，不靠肉眼）。
kernel `CR=0`、`CRLF=0`；全包仅 `op_host/CMakeLists.txt` 带 CRLF（**与 v218 同一份字节**，非本包引入）。

### 3.2 diff（`--unified=0`，`+17 / −5`；`--numstat` 同样是 `17 / 5`，改动全部落在 `op_kernel/radius.cpp`）

```diff
@@ -2,0 +3,7 @@        # [v230] 头部：唯一改动 = 5 处剔除判据（4 点展开 + 尾循环）
@@ -9,0 +17,2 @@        # [v230] 原 C4 注释（"批内号"）后补两句，保证注释与代码一致
@@ -121,0 +131,3 @@      # (void)yb; + 2 行说明（保留变量与入参，不删不挪调用点）
@@ -142 +154 @@           if (!(ignSame && ((j + 0) - xb) == (i - yb)))  →  if (!(ignSame && (j + 0) == i))
@@ -150 +162 @@           if (!(ignSame && ((j + 1) - xb) == (i - yb)))  →  if (!(ignSame && (j + 1) == i))
@@ -158 +170 @@           if (!(ignSame && ((j + 2) - xb) == (i - yb)))  →  if (!(ignSame && (j + 2) == i))
@@ -166 +178 @@           if (!(ignSame && ((j + 3) - xb) == (i - yb)))  →  if (!(ignSame && (j + 3) == i))
@@ -177 +189 @@           if (!(ignSame && (j - xb) == (i - yb)))        →  if (!(ignSame && j == i))
```

全文与 `--numstat` 见 `build/_v230_diff_u0.txt`；重算脚本 `build/_v230_00_table.py`。
`xb` 仍在使用（窗起点），`yb` 自本包起不再入判据但**保留**（`(void)yb;`），所以没有第二个变量。

---

## 4. 门禁与语义格（原文）

### 4.1 门禁（锁内，`build/_v230_gate.log`，`rc=0`）

```
$ python tools/pre_submit.py ops/radius/v230-wrapexcl --base ops/radius/v218-wrapscan
== 提交前门禁: ops/radius/v230-wrapexcl (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25174 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-attr-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attr-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

- 上面这段是**最终树**上的重跑结果（`NOTES.md` 写完之后又跑了一次，`rc=0`；早先那次 `NOTES.md` 还不存在，
  `S3` 报的是 `dev/null, op_kernel/radius.cpp`）。两次 `S6`/`RESULT` 一字不差。
- `S2` 的"8 文件"= 8 个**非 `NOTES.md`** 的文件（`CMakeLists.txt` / `README.md` / `op_host/CMakeLists.txt` /
  `op_host/radius.cpp` / `op_kernel/CMakeLists.txt` / `op_kernel/radius.cpp` / `radius_tiling.h` /
  `tiling_key_radius.h`），所以 §3.1 的表有 9 行、`S2` 只数 8 个，两者不矛盾。
- `S3` 行尾那个多余的 `"` 是 `pre_submit.py` 自己的输出，照抄不改。
- `S4` 的 `64/519` 是 **hostsim 内置字面参考**的既有偏差（`v218` 同款），不是本包引入；
  `S4` 的放行条件是"S6 精确命中"而不是"519 全绿"，原文已写清。
- 锁：`build/.gate.lock`（`O_CREAT|O_EXCL`，3 s 重试），`pre_submit.py` 与 `cell_diff.py`
  都写固定的 `build/radius_io.exe` + `build/cell_diff/*`，并发会串味，故必须锁内跑。

### 4.2 `cell_diff`（锁内，`--strict-on-implemented --verbose`，`build/_v230_celldiff.log`，`rc=0`）

```
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=suffix-none-global-scan            mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=suffix-global-global-scan          mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5    best=wrap-attrlocal-global-scan         mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=wrap-attrlocal-global-scan         mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=suffix-global-global-scan          mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=suffix-none-global-scan            mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1    best=full-none-global-scan              mism=0
```

升序前 6 名（全 66 格见日志）：

```
  wrap-attr-global-scan                           0
  wrap-equalbatch-global-scan                     3
  wrap-attrlocal-global-scan                     31
  wrap-attrlocal-global-scan-lt                  31
  suffix-attr-global-scan                        42
  wrap-attrlocal-global-scanidx                  69
...
  wrap-global-global-scan                       128      # 无门控全局（§1.3）
实现语义 = wrap-attr-global-scan
```

> `best=` 这一列是按**该条用例单独**算的（同一条用例可能被多个格同时解释，例如 `case06/07` 的
> `best` 是 `wrap-attrlocal-global-scan` 而 `mism=0`——这两条 `ignore_same=0`/`bx` 结构让两格不可分辨）；
> 全局唯一的 0 差格是 **`wrap-attr-global-scan`**，这与 `S6` 的结论一致。

### 4.3 诚实结论：本地 12 条里**只有 2 条**能分辨"门控全局"与"门控批内"

逐条比两个参考格的输出（`build/_v230_analysis.log`）：

| 用例 | `ign` | `bx`/`by` | `ptr_x==ptr_y` | 两格差（门控全局 vs 门控批内） | 能否分辨 |
|---|---|---|---|---|---|
| case00 | 0 | 1/1 | — | 0 | 否（`ign=0` ⇒ 两格都走"不剔"） |
| case01 | 1 | 1/1 | 不同 | 0 | 否（`bx=1` ⇒ `xb=yb=0`，两式恒等） |
| case02 | 0 | 2/2 | — | 0 | 否（`ign=0`） |
| **case03** | **1** | **3/3** | **不同** | **20** | **能** |
| case04 | 0 | 2/3 | — | 0 | 否（`ign=0`） |
| case05 | 0 | 3/2 | — | 0 | 否（`ign=0`） |
| case06 | 0 | 4/4 | — | 0 | 否（`ign=0`） |
| case07 | 0 | 2/2 | — | 0 | 否（`ign=0`） |
| case08 | 0 | 2/2 | — | 0 | 否（`ign=0`，且 `r=0` 全空） |
| **case09** | **1** | **2/2** | **不同** | **11** | **能**（还是唯一的 `f16` 用例） |
| case10 | 0 | 5/5 | — | 0 | 否（`ign=0`） |
| case11 | 0 | 1/1 | — | 0 | 否（`ign=0`） |

**⇒ 本包在本地只被 `case03`（20 元素）与 `case09`（11 元素）这两条用例验证过。**
其余 10 条只证明"不是 `attrlocal-local`"「不是按距离取 K」「不是输出按 j 升序重排」这类**别的**维度，
**对剔除基准零信息**。这正是纪律 8.5 要的写法（确认门控分支真的执行了），
比"12/12 全等所以都验过了"强得多，也**不许**写成后者。

另外两条会被误读的数字：

- `wrap-equalbatch-global-scan` 差 **3** 个元素：**不是**剔除基准的差，是**批映射**的差。
  `case10` 的 `ptr_y = [0,2,4,6,7,8]`（5 批非等分），`b_eq = (i*By)//M = [0,0,1,1,2,3,3,4]`
  而 `b_py = [0,0,1,1,2,2,3,4]` —— **只在 `i=5` 一处不同**（`b_eq=3` vs `b_py=2`），
  于是窗起点从 `px[3]=60` 变成 `px[2]=40`，3 个元素偏掉。
  这条与本包的语义改动无关，只是"最近邻格"的巧合（`by>1` 且非等分才可能出现）。
- `wrap-attrlocal-global-scan-lt` 与 `wrap-attrlocal-global-scan` **同为 31**：说明本包这 12 条用例上
  `d2 <= r*r` 与 `d2 < r*r` 不可分辨（没有贴边命中），所以本包**不**声称验证了 `<=` 这一维。

---

## 4.5 A/B/C 三组亲测（真 kernel，私有 IO 根，不碰共享 `build/radius_io.exe`）

**方法**：与 `cell_diff` 完全相同的 IO 通路，但每个 kernel 有自己的私有根目录
`build/_v230_io/<tag>/`，里面是 **逐字节复制**的 `tools/radius_hostsim.py`
（`assert md5 == tools/ 版本`），于是 `ROOT=dirname(dirname(__file__))`、
`BUILD=ROOT/build` ⇒ 各自编译各自的 `radius_io.exe`。
脚本 `build/_v230_ab.py`，日志 `build/_v230_ab.log`。

**关于 `args_.seg` / `args_.ignSame` 的口径（查过源码，别再猜）**：
`-DRADIUS_IOMODE` 编译时（本组与 `cell_diff` 都走这条），`radius_hostsim.py:341-346` 里
**硬编码**了

```cpp
a.ignSame = c.ign;        // 属性原值
a.seg     = (a.bx > 1);   // v115 的 L275
```

⇒ IO 模式下**与 `op_host/radius.cpp` 的 `SetTiling` 逐字段对齐**，
`RADIUS_SEG` / `RADIUS_BXMODE` / `RADIUS_POLICY` 这三个 env（`radius_hostsim.py:760-767`）
**只影响 `--all` 路径**，对 IO exe **不生效**。脚本里仍按 `build/_v222_ab.py` 那套设上，
纯粹是为了"别让下游误以为跑的是 `--all` 口径"；真正的语义来自上面这两行硬编码。

> ⚠️ 纪律 8.3/8.5：`radius_hostsim.py --all` 不带 `--seg` 时 `a.seg` 不按 `bx` 置位，
> 所有 `if (a.seg)` 分支变死代码——症状是"两包汇总行一模一样"。本组**不用** `--all`，
> 而是直接跑 IO exe（IO 模式下 `seg`/`ignSame` 由上面那两行源码**硬编码**置位，不靠 env），
> 并逐条比对"是否真分岔"（B 组 6/6 都分岔、A 组 9/9 都不分岔，方向与预期一致），
> 所以不存在"分支没跑到"的假读数。

### A 组：`ignoreSame = 0` ⇒ 必须与 `v218` **逐字节相同**（构造性安全点）

```
case                               k        rc218/230  bytes_eq   arr_eq   m230 vs wrap-attr-global-scan
A1 bx=by=1 ign=0                   8        0/0        True       True     0
A2 bx=3 ign=0 n!=m                 4        0/0        True       True     0
A3 k>n ign=0                       32       0/0        True       True     0
A4 r=0 ign=0                       6        0/0        True       True     0
A5 n>m ign=0                       3        0/0        True       True     0
A6 m>n ign=0                       4        0/0        True       True     0
A7 x==y 自配对 ign=0                4        0/0        True       True     0
A8 px==py ign=1                    4        0/0        True       True     0
A9 bx=1,by=3 ign=1                 4        0/0        True       True     n/a
A 组小结：byte_eq=9/9
```

- `A9` 的 ref 列是 `n/a`：`bx==1 且 by>1` 的 shape **没有任何 wrap 格能建模**——
  它们一律按 `ptr_y` 映射批号并做 `b >= bx ⇒ 全空`，而 kernel 在 `seg=(bx>1)=false` 时走的是全量扫。
  这是**仪器**的既知缺口（本地 519 条 `bx==by` 519/519 正是这一维从未被覆盖的原因），
  与 `S4` 那条 `64/519` 同源。本包**没有**为了让 ref 好看而改任何一格。
- `A8/A9` 是"两个式子本来就恒等"的两条独立佐证：`ptr_x == ptr_y` 且 `ign=1`；`bx=1` 且 `ign=1`。
- `A7` 是 `x == y` 的自配对输入：`ignore_same=0` 时**两边都不剔** ⇒ 逐字节相同，
  说明"剔不剔"确实由 flag 控制，而不是被 `d2 == 0` 之类的东西带偏。

### B 组：`ignSame = 1` 且 `ptr_x != ptr_y` ⇒ 必须**真分岔**

```
B1 x==y dense r=100     n=40 m=40 k=4  ptr_x=[0,10,25,40] ptr_y=[0,20,30,40]   分岔 20 元素
B2 x==y dense r=100 反向 n=40 m=40 k=3  ptr_x=[0,20,30,40] ptr_y=[0,10,25,40]   分岔 24 元素
B3 x!=y dense r=100     n=80 m=24 k=4  ptr_x=[0,27,53,80] ptr_y=[0,8,16,24]    分岔 20 元素
B4 x!=y 稀疏 r=0.6      n=60 m=20 k=8  ptr_x=[0,20,40,60] ptr_y=[0,7,14,20]    分岔 53 元素
B5 x==y 稀疏 r=0.3      n=25 m=25 k=2  ptr_x=[0,5,15,25]  ptr_y=[0,12,18,25]   分岔 10 元素
B6 x!=y d=3 r=0.7       n=50 m=18 k=4  ptr_x=[0,15,50]    ptr_y=[0,6,18]       分岔 21 元素
```

跨全部 6 条：`v230` 对 `wrap-attr-global-scan` **0 差**、`v218` 对 `wrap-attrlocal-global-scan` **0 差**
⇒ 分岔的**全部来源**就是这 5 行，不是别的什么。

逐槽样例（`i` = 查询号，`b` = 由 `ptr_y` 得到的批号，`xb=ptr_x[b]`、`yb=ptr_y[b]`；
`j218 = i - yb + xb` 是 `v218` 剔掉的点，`j230 = i` 是本包剔掉的点）：

```
B1 (x==y, n=40, px=[0,10,25,40], py=[0,20,30,40], k=4)
  i    b   xb   yb   j218   j230   hit218            hit230        row1: v218 | v230
  20   1   10   20   10     20     True(d2=0.355)    True(d2=0)    [11,12,13,14] | [10,11,12,13]
  21   1   10   20   11     21     True(d2=0.406)    True(d2=0)    [10,12,13,14] | [10,11,12,13]
  30   2   25   30   25     30     True(d2=0.111)    True(d2=0)    [26,27,28,29] | [25,26,27,28]

B5 (x==y, n=25, px=[0,5,15,25], py=[0,12,18,25], k=2)
  13   1   5    12   6      13     True(d2=0.0731)   True(d2=0)    [9,13]  | [6,9]
  18   2   15   18   15     18     False(d2=0.123)   True(d2=0)    [18,20] | [20,21]

B6 (x!=y, n=50, d=3, px=[0,15,50], py=[0,6,18], k=4)
  7    1   15   6    16     7      True(d2=0.298)    False(d2=0.511)  [17,18,19,20] | [16,17,18,19]
  15   1   15   6    24     15     False(d2=0.567)   True(d2=0.0356)  [15,17,18,19] | [17,18,19,21]
```

**`d2 == 0` 的自配对，两种输入必须分开说**：

- **`x == y`**：`j == i` 时两点**逐位相同** ⇒ `d2 = 0` **必然命中**。所以本包在 `j = i` 上剔掉的
  **一定是一个真命中**；而 `v218` 剔的是 `j218 = i - yb + xb ≠ i`，那个点与 `x[i]` 是不同点，
  `d2 > 0`（上表 `d2=0.355/0.406/0.0731…`），**可能根本不命中**（B5 `i=18` 就是 `hit218=False`）。
  这是"剔错点"最直观的证据：不是"少剔/multi剔"，而是**剔了一个不相干的点**。
- **`x != y`**：`j == i` 比较的是两个**不同点集**的元素，`d2 = ||x[i] - y[i]||²` 一般 `> 0`（B6 `0.511`），
  所以 `d2 == 0` 的自配对**一般不可能**；此时 `j == i` 是否命中完全取决于数据。
  ⇒ 对 `x != y`，两种实现的区别是"剔一个可能命中、也可能不命中的点 vs 另一个"，没有 `d2=0` 兜底；
  这也是为什么 B3/B4/B6 的分岔数（20/53/21）不是"每查询必差"。

### C 组：退化 ⇒ 不崩、不越界（两端各 64 个 `int64` 的 `424242` 哨兵 = 512 B，`rc != 0` 即越界写）

```
case                                     rc218/230  out_size  eq218   m230   struct  note
C1 k=0                                   0/0        4         True    0      True
C2 r=0                                   0/0        365       True    0      True
C3 bx=0 (ptr_x=[0])                      0/0        85        True    -1     True    ref 不可表达（dump/load 均要求 BX>=1）
C4 by=0 (ptr_y=[0])                      0/0        85        True    -1     True    ref 不可表达（dump/load 均要求 BY>=1）
C5 n!=m (10/20) bx=2 by=2                0/0        365       True    0      True
C6 n>m (100/7)                           0/0        133       True    0      True
C7 m>n (7/100)                           0/0        2126      True    0      True
C8 i 超 ptr_x[bx] (n=10,m=30,bx=2,by=3)   0/0        606       False   0      True
C9 by>bx (bx=2,by=3) ign=1               0/0        373       False   0      True
C10 bx>by (bx=3,by=2) ign=1              0/0        361       False   0      True
```

- **全部 `rc=0`**：哨兵未被踩，没有越界写；`struct` 列是结构自检
  （空槽必须成对 `(-1,-1)`、非空槽 `row0 == i = slot//k`、`row1 ∈ [0,n)`），10/10 通过。
  输出缓冲本身预填 **`777`**（`radius_hostsim.py:319`，"未写哨兵"），所以这条自检同时抓**漏写**：
  任何没被写的槽会留下 `777`，既不是 `-1` 也不是合法 `row0`，直接判 False。
- `C1 k=0`：`E=0`，输出 4 字节（`0` + 空行），两包一致。
- `C2 r=0`：全 `(-1,-1)`，两包一致，且与参考 0 差。
- `C3/C4 bx=0 / by=0`：`radius_ref.dump_case/load_case` **拒绝** `BX/BY < 1`（`radius_ref.py:894/935`），
  所以这两条由本脚本手写同格式用例文件（C 端 `IO_MAIN` 不校验，`radius_hostsim.py:664-669`），
  只做"不崩 + 与 v218 相同 + 结构自检"，**不声称与参考对过**。kernel 侧 `bx=0 ⇒ seg=false`、
  `by=0 ⇒ b 恒 0`，都不越界读 `px/py`（`py[0]` 是唯一被读的元素，指针数组至少 1 个元素）。
- `C8/C9/C10` 的 `eq218=False` 是**预期**：它们 `ignSame=1` 且 `xb≠yb` ⇒ 就是 B 组那类真分岔；
  列出来是为了说明"退化形状下该分岔的地方照样分岔、不该崩的地方没崩"。
- `C7 m>n`：`m=100 > n=7`，`ptr_x=[0,3,7]`、`ptr_y=[0,30,60,100]`，`b=2` 的查询 `>= bx` ⇒ 两包都全空，
  且与参考 0 差（这条是"`b >= bx ⇒ (-1,-1)`"的有效性证据）。

### §4.5 的不确定性（宁可写清，也不许含糊）

1. **哨兵只抓越界写，不抓越界读**：`hostsim` 的 `424242` 是输出缓冲两端哨兵
   （`radius_hostsim.py:318/352`），越界**读**最多读到同 vector 内的邻接数据，不会 `rc != 0`。
   ⇒ C 组只能证明"没有越界写"，不能证明"没有越界读"。
2. **`bx=0`/`by=0` 不是题面形状**：题面 L267/L268 要求 `ptr_x[Bx] = N` 且单批传 `[0,N]`，
   即 `Bx >= 1`。C3/C4 是**防御性**测试（真机输入不该出现），过了不等于线上会走这条路径。
3. **`RADIUS_POLICY=suffixlocal` 在 IO 模式下不改变 kernel 行为**（它只影响 `--all` 里的内置参考），
   与 `cell_diff` 用的 env 一致只是为了"同一个驱动口径"；本组的判据是"两包互比 + 与 ref 格比"，
   不依赖该 policy。
4. **`x == y` 的 B1/B2/B5 是我构造的"同一点集"输入**，题面 L279 的"跳过 `j == i`"本来就是为了这种输入；
   但判题用例里 `x` 与 `y` 是否同点集**未知**，所以 B 组只证明"两式在这类输入上必然分岔"，
   不证明"判题用例 2 属于这类"。

---

## 4.6 本次**没做**的事

- **没有** `git commit`、**没有**提交判题（任务禁止；发射由 lead 在 `≥2026-11-18 05:32` 决定）。
- **没有**修改 `tools/` 下任何文件（`radius_ref.py` 的 `65→66` 是 lead 改的，本包只读调用；
  `radius_hostsim.py` 只做逐字节私有复制）。
- **没有**动 `build/radius_io.exe` 与 `build/cell_diff/*` 以外的共享产物；这两个只在锁内用，
  锁外一律走 `build/_v230_io/` 私有 exe。
- **没有**触碰任何既有包（`ops/radius/v218-wrapscan` 等只读）。
- **§5 不存在**：读数回填（sid / 用例 1 / 用例 2 三要素）要在发射之后，由 lead 那侧补；
  本文件**不预写**任何判题读数。

## 4.7 产出清单（可复核）

| 文件 | 内容 |
|---|---|
| `build/_v230_00_table.py` → `build/_v230_table.log` | 8 文件 md5/字节/行/CR + 逐字节对照 + diff/numstat |
| `build/_v230_01_copy.py` | 逐字节复制 + 只改 5 行（断言代码区 0 处批内判据、5 处全局判据） |
| `build/_v230_02_gate.py` → `build/_v230_gate.log` | 锁内 `pre_submit.py`（§4.1） |
| `build/_v230_03_celldiff.py` → `build/_v230_celldiff.log` | 锁内 `cell_diff --verbose`（§4.2） |
| `build/_v230_analysis.py` → `build/_v230_analysis.log` | 逐用例逐格错元素数 + 逐槽定位（§4.3） |
| `build/_v230_attrib.py` → `build/_v230_attrib.log` | 门控/无门控/局部 三口径拆分（§1.3） |
| `build/_v230_ab.py` → `build/_v230_ab.log` | A/B/C 三组（§4.5），私有 exe 在 `build/_v230_io/` |
| `build/_v230_04_assert.py` | 体检：包内 9 文件 + 全部 `build/_v230_*` 的 CRLF/裸 CR/控制符/UTF-8 |
| `build/_v230_lock.py` | `build/.gate.lock` 上下文管理器 |
