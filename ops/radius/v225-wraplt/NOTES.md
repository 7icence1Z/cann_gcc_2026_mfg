# v225-wraplt —— 环绕扫描 + 严格小于（`d2 < r*r`）

| 项 | 值 |
|---|---|
| 底座 | [`ops/radius/v218-wrapscan`](../v218-wrapscan)（逐字节复制 8 文件，仅改 1 个） |
| **唯一变量** | 半径判据 `<= r2` → `< r2`（闭区间 → 开区间）**5 处** |
| 目标语义格 | `wrap-attrlocal-global-scan-lt`（`window='wrap'`, `band='lt'`） |
| `op_kernel/radius.cpp` | md5 `3E16C9FFAB891F942B1129391828A068`，**15096 B**，**335 行** |
| 底座同文件 | md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B，335 行 |
| 门禁 | `RESULT: PASS 可以提交`（`tools/pre_submit.py`，2026-11-18） |
| `cell_diff` | 12/12 用例 `mism=0`；`--strict-on-implemented` 通过 |
| 本地亲测 | A（无边界点）10/10 逐字节相同；B（有边界点）5/5 真分岔 |

---

## §1 设计

### §1.1 这个包在赌什么

题面 `data/statements.md`（raw-LF 口径）L271/L308/L310 只承诺"按扫描序取前 K"，
**没有写半径判据是闭区间还是开区间**。`v218-wrapscan` 从 `v115-suffixlocal` 一路继承下来的是 `d2 <= r*r`，
而这个符号从未被任何一炮单变量打过——48 炮里它一直是常量。

本包把这一维单独拎出来：**除了这一个符号，什么都不动。**

> 外部旁证（`refsjsonl` 逐字复核，2026-11-18 00:2x）：官方仓 4 支队伍的 radius 设计文档里
> **只有 KuaaMU 写 `<=`，gcw L83 / ty1202 L308 / zhouzirui L200 写的是 `<`**。
> ⇒ 闭区间不是"唯一读法"，开区间有 3/4 的第三方支持。这是本包值得单独打一炮的理由。

### §1.2 怎么做的（复制 → 单点改 → 断言）

1. **复制**：从 `v218-wrapscan` 原样复制 8 个上传文件到 `ops/radius/v225-wraplt/`，
   复制前后各记一次 md5，逐文件断言相等（脚本 `build/_v225_01_copy.py`，日志 `build/_v225_01_copy.log`，`RESULT: COPY OK`）。
2. **改**：只打开 `op_kernel/radius.cpp`，把**每一处** `<= r2` 的字面量换成 `< r2`。
   不做全文正则替换——`r2 > 0.0f`（`r <= 0` 门控）和 `tiling->r2 = ...`（r² 计算）都在同一个文件里，
   全文替换必然误伤。脚本 `build/_v225_02_patch.py` 先做一次**全量普查**（列出所有含 `r2` 与所有含 `<=` 的行），
   再逐点改，最后断言（日志 `build/_v225_02_patch.log`，`RESULT: PATCH OK`）。
3. **锁死"只改了哪些行"**：改完对比"与底座不同的行号集合"，断言它**恰好等于** `[8, 141, 149, 157, 165, 176]`。
   这条断言比人眼读 diff 可靠：多改一行或少改一行都会直接失败。

### §1.3 明确不做什么

| 不做 | 为什么 |
|---|---|
| 不写 `d2 < r2 + eps`、不写 `nextafter`、不用任何近似 | 语义格定义就是精确的 `d2 < r2`；加 eps 是**第二个语义变量**，读数立刻不可归因 |
| 不动 `r2 = r * r` 的计算（`op_host/radius.cpp:68`） | 那是 r 的平方，与判据方向无关 |
| 不动 `if (r2 > 0.0f)`（`op_kernel/radius.cpp:125`） | 这是 `r <= 0` 的**门控**（题面规定 `r=0` 整段 `(-1,-1)`），不是半径判据 |
| 不动窗口 `[0,n)` / 起点 `px[b]` / 环绕序 | 那是 `v218` 的变量，已经单独打过 |
| 不动剔除 `ignSame`、`seg` 门控、`row0/row1`、prefill `(-1,-1)` | 同上，每一个都已经被单变量包打过，混进来就不可归因 |
| 不改 `NOTES.md` 以外的任何已有文件 | 任务书硬约束：不许改任何已有包、不许改 `tools/` |

---

## §1.7 自省（四个问题，各答一句实话说）

### ① 一共改了几处？每处行号

**5 处半径判据**，全部在 `op_kernel/radius.cpp`，行号 **L141 / L149 / L157 / L165 / L176**；
另有 **1 行契约注释**（L8）随语义更新。合计 diff `6 -` / `6 +`。

为什么是 5 处而不是 1 处：这个 kernel 的扫描循环是 **4 路展开 + 尾循环**：

- `L141 q0` / `L149 q1` / `L157 q2` / `L165 q3` —— 4 路展开，每路一个判据；
- `L176 d2` —— 尾循环（剩余不满 4 个点）的判据。

**只改其中任意一处都会得到一个"半个包"**：前 4 处决定 4 的倍数部分、第 5 处决定余数部分，
漏掉一处会让 `d2 == r2` 的点**有时进有时不进**（取决于它在扫描序里的下标模 4）。这正是本题最容易犯的错。

`L125` 的 `if (r2 > 0.0f)` **不是**半径判据（它是 `r <= 0` 的门控），**未动**；
`op_host/radius.cpp:68` 的 `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;` 也**未动**。

### ② 在什么输入上两个包完全不可见？

**当且仅当整个输入里不存在任何一对 `(i, j)` 使 `d2 == r*r`（float32 逐位相等）时，`<=` 与 `<` 在整个输入上恒等价，
两个包输出逐字节相同。**

证明是一句话：两个谓词只可能在 `d2 == r2` 这一个点上给出不同答案（`d2 < r2` 与 `d2 <= r2` 的差集就是 `{d2 == r2}`）；
若该集合为空，两个谓词在整个定义域上逐点相等，而 kernel 的其余代码路径完全相同 ⇒ 输出逐位相同。

**这就是 48 炮从来没见过这一维的原因**：所有历史用例（含 `cell_diff` 的 12 条固定 PLAN）坐标都是
`np.random` 连续值，`d2` 落在 `r²` 上的概率约 `2⁻²⁴` 量级 ⇒ 实测 **12 条累计 `#d2==r2` = 0**（见 §4.5 附表）。
所以本包在题面随机用例上**大概率读不出差别**——它是给"边界点密度高"的用例（整数/半整数坐标、fp16 小范围）
准备的一炮，而不是指望随机分布去命中。

### ③ `r = 0`、`r` 极大、fp16 输入三种情形下，`<=` / `<` 可观测吗？

- **`r = 0`：不可观测，而且是被门控挡死的。** `r = 0 ⇒ r2 = 0`，`L125` 的 `if (r2 > 0.0f)` 直接不成立 ⇒
  该查询整段输出 `(-1,-1)`，判据根本没被执行。即使有 `d2 == 0`（点完全重合）也看不出来。
  ⇒ 本包与 `v218` 在 `r = 0` 上必然逐字节相同（A7 实测 `same=True`）。**这不是"恰好相同"，是结构性的。**
- **`r` 极大：通常不可观测，但原因不同。** `r = 1e9 ⇒ r2 ≈ 1e18`，而坐标在 `[0,1]` 内 ⇒ `d2 ≤ 2`，
  `d2 == r2` 不可能成立 ⇒ 两包输出相同（A8 实测 `same=True`）。
  **可观测性不取决于 `r` 的大小，而取决于 `r²` 是否恰好等于某个可达的 `d2`。**
  反过来说，`r` 只要能取到一个"可被整数网格命中"的值（如 `r = 1`、`r = 0.5`），边界就会出现。
- **fp16 输入：更容易可观测。** `fp16` 只在输入端做窄化（内核仍转 `fp32` 算 `d2`），
  但 fp16 的坐标网格是 `2⁻ᵏ` 的整数倍 ⇒ 小整数/半整数坐标下 `d2` 与 `r²` 都常是**精确**的浮点值，
  `d2 == r2` 出现得比 f32 连续值频繁得多。B4 实测（`d2 = 0,1,1,4`、`r = 1`）边界元素 2 个，两包分岔。
  ⚠️ 但要注意：**fp16 不会制造边界，它只是让整数网格上本来就存在的边界显得更常见**；
  如果 fp16 坐标本身是任意连续值，量化后 `d2 == r2` 的概率与 f32 类似。

### ④ 为什么这一格不能和"映射 / 环绕 / 坐标系"混在一个包里？

- **映射（查询批号由 `ptr_y` 还是 `ptr_x` 决定）**：两者都会改变"哪些点进池"，
  混在一起时读数只能说明"池不对"，分不清是"批号映射错"还是"边界多收/少收"——
  而这两者要改的代码在不同的行、不同的函数里，一个标量 precision 无法拆开。
- **环绕（扫描起点从 `px[b]` 起）**：环绕改变的是**顺序**（同样 K 个槽，装哪几个 `j`），
  边界带改变的是**集合**（池里多/少一个候选）。两者都会改同一个 `(row0, row1)` 槽位，
  混在一起则"顺序错"和"集合错"耦合，`precision` 一个数读不出来。
- **坐标系（`row1` 写全局 `j` 还是批内 `j − xb`）**：坐标系是**值域变换**（同一组 `j` 换个写法），
  边界带是**集合选择**（换一组 `j`）。同时改 ⇒ "值错"和"集合错"互相掩盖，
  而按 `(f+g)/2` 分解，`f`（填哪些槽）和 `g`（其中多少个值对）是两个正交缺口，必须分开测。
- **一句话总结**：`precision` 是一个标量，一次只能承载**一个**可归因的变量；
  这四个维度任意两个混在一起，中间值就变成"哪个都可能错"，与 48 炮的血泪教训（纪律 10）完全一致。

---

## §2 改动点清单（`文件:行号` + 改前改后原文）

### §2.1 逐点清单

唯一被改的文件：`ops/radius/v225-wraplt/op_kernel/radius.cpp`（**共 6 行**：5 处判据 + 1 行注释）

| # | 文件:行号 | 改前 | 改后 | 类型 |
|---|---|---|---|---|
| 1 | `op_kernel/radius.cpp:8` | `//   C3 命中条件 \`d2 <= r*r\`；r <= 0 时按题面无命中（整段 -1）` | `//   C3 [v225] 命中条件 \`d2 < r*r\`（严格小于；v218 是 \`<=\`，本包唯一变量）；r <= 0 时按题面无命中（整段 -1）` | 注释 |
| 2 | `op_kernel/radius.cpp:141` | `            if (q0 <= r2) {` | `            if (q0 < r2) {` | 判据（4 路展开 0） |
| 3 | `op_kernel/radius.cpp:149` | `            if (q1 <= r2) {` | `            if (q1 < r2) {` | 判据（4 路展开 1） |
| 4 | `op_kernel/radius.cpp:157` | `            if (q2 <= r2) {` | `            if (q2 < r2) {` | 判据（4 路展开 2） |
| 5 | `op_kernel/radius.cpp:165` | `            if (q3 <= r2) {` | `            if (q3 < r2) {` | 判据（4 路展开 3） |
| 6 | `op_kernel/radius.cpp:176` | `            if (d2 <= r2) {` | `            if (d2 < r2) {` | 判据（尾循环） |

**⇒ 半径判据共 5 处（L141/L149/L157/L165/L176），全部改完，无遗漏。**

### §2.2 为什么确认"没有第 6 处"

改之前先做了普查（`build/_v225_02_patch.py`），把所有出现 `r2`、`<=`、`<` 的行逐行列出并人工归类：

| 出现位置 | 内容 | 是否半径判据 | 处置 |
|---|---|---|---|
| `L125` | `if (r2 > 0.0f) {` | **否**（`r <= 0` 门控） | 未动 |
| `L141/149/157/165` | `if (q0..q3 <= r2) {` | 是 | 改 `<` |
| `L176` | `if (d2 <= r2) {` | 是 | 改 `<` |
| `L8` | 契约注释里的 `d2 <= r*r` | 注释 | 同步改（不影响二进制语义） |
| `op_host/radius.cpp:68` | `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;` | 否（r² 计算） | 未动 |

改后断言（脚本内硬断言，不是人眼检查）：

```
剩余 `<= r2` 出现次数        = 0     ✅
`< r2`  出现次数             = 5     ✅
`r2 > 0.0f` 出现次数         = 1     ✅（门控还在）
无 eps / nextafter / 1e- 近似 = 0 处  ✅
`args_.r2 = td.r2;` 仍在     = 1     ✅
`a.r2, a.k, a.ignSame` 仍在  = 1     ✅
与底座不同的行号集合 == [8, 141, 149, 157, 165, 176]  ✅
```

### §2.3 diff 全文（`git --no-pager diff --no-index --unified=0`，逐字）

```diff
diff --git a/ops/radius/v218-wrapscan/op_kernel/radius.cpp b/ops/radius/v225-wraplt/op_kernel/radius.cpp
index 592b9b0..fd2bb42 100644
--- a/ops/radius/v218-wrapscan/op_kernel/radius.cpp
+++ b/ops/radius/v225-wraplt/op_kernel/radius.cpp
@@ -8 +8 @@
-//   C3 命中条件 `d2 <= r*r`；r <= 0 时按题面无命中（整段 -1）
+//   C3 [v225] 命中条件 `d2 < r*r`（严格小于；v218 是 `<=`，本包唯一变量）；r <= 0 时按题面无命中（整段 -1）
@@ -141 +141 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-            if (q0 <= r2) {
+            if (q0 < r2) {
@@ -149 +149 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-            if (q1 <= r2) {
+            if (q1 < r2) {
@@ -157 +157 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-            if (q2 <= r2) {
+            if (q2 < r2) {
@@ -165 +165 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-            if (q3 <= r2) {
+            if (q3 < r2) {
@@ -176 +176 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-            if (d2 <= r2) {
+            if (d2 < r2) {
```

（`git diff --no-index` 在 stderr 还打了两行 `warning: ... LF will be replaced by CRLF` —— 那是本仓
`core.autocrlf` 的提示，**不是 diff 内容**；两个文件在磁盘上都是纯 LF，`pack_gate` 的 A6 已判 PASS。）

### §2.4 逐 hunk 说明

| hunk | 行号 | 改的是什么 | 为什么必须改 |
|---|---|---|---|
| `@@ -8 +8 @@` | L8 | 文件头的契约注释 | 注释里写着 `d2 <= r*r`，若不改，注释与代码相反，下一个人会照着注释改回去。**纯注释，零二进制影响。** |
| `@@ -141 +141 @@` | L141 | 4 路展开第 0 路的 `q0` | `q0..q3` 是 4 个点的平方距离，每路一个独立判据；漏一路 ⇒ 下标 `mod 4 == 0` 的边界点仍被 `<=` 收进 |
| `@@ -149 +149 @@` | L149 | 4 路展开第 1 路的 `q1` | 同上（`mod 4 == 1`） |
| `@@ -157 +157 @@` | L157 | 4 路展开第 2 路的 `q2` | 同上（`mod 4 == 2`） |
| `@@ -165 +165 @@` | L165 | 4 路展开第 3 路的 `q3` | 同上（`mod 4 == 3`） |
| `@@ -176 +176 @@` | L176 | 尾循环的 `d2` | 尾循环处理"剩余不满 4 个"的点；漏掉它 ⇒ 扫描序末尾的边界点仍被收进 |

**这 5 处构成一个完备划分**：任意下标 `t` 的候选点，要么落在 4 路展开的某一路（`t mod 4 ∈ {0,1,2,3}`），
要么落在尾循环（`t ≥ 4·⌊n/4⌋`）。两处都改到 ⇒ 整个扫描序上判据一致。

### §2.5 `git diff --numstat`

```
6	6	ops/radius/{v218-wrapscan => v225-wraplt}/op_kernel/radius.cpp
```

⇒ **6 行删除 / 6 行新增，只涉及 1 个文件**（git 把它识别成 rename + 6 行改动）。

### §2.6 另外 7 个文件逐字节相同（md5 表）

| 文件 | md5(v218) | md5(v225) | bytes | 判定 |
|---|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | `4B962BF68579A72538511404C5EE7EBF` | 390 | **IDENTICAL** |
| `README.md` | `3C478C6942438C923034115991C73624` | `3C478C6942438C923034115991C73624` | 391 | **IDENTICAL** |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | `8FE847F485347A13C04F6FACA721C014` | 599 | **IDENTICAL** |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 | **IDENTICAL** |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 293 | **IDENTICAL** |
| `op_kernel/radius.cpp` | `B2B1D4F8AA337BFDFD45E0F6627F824A` | `3E16C9FFAB891F942B1129391828A068` | 15096 | **DIFF（唯一变量）** |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 | **IDENTICAL** |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 | **IDENTICAL** |

**⇒ 8 文件中 7 个逐字节相同（7/8 IDENTICAL），唯一不同的是 `op_kernel/radius.cpp`。**

⚠️ `op_host/CMakeLists.txt` 里有 24 个 CRLF —— 这是**故意的**：任务书要求 8 个文件逐字节复制，
而 `pack_gate` 的 A6 只检查 4 个上传文件（`op_kernel/*.h` ×2、`op_host/*.cpp`、`op_kernel/*.cpp`）的换行，
`op_host/CMakeLists.txt` 不在上传集里。改它反而会破坏"与底座逐字节相同"这条证据。

---

## §3 语义归因（`cell_diff`）

### §3.1 命令与结果

```
$ python tools/cell_diff.py --kernel ops/radius/v225-wraplt/op_kernel/radius.cpp --strict-on-implemented --verbose
```

- **12/12 用例 `mism=0`**（每条用例的 `best=` 都是某个 `mism=0` 的格）
- 全格排名**前 6 名**（12 条用例的错元素总数，升序）：

| # | cell | mismatch |
|---|---|---|
| 1 | `wrap-attrlocal-global-scan` | **0** |
| 2 | `wrap-attrlocal-global-scan-lt` | **0** |
| 3 | `wrap-equalbatch-global-scan` | 34 |
| 4 | `wrap-attrlocal-global-scanidx` | 38 |
| 5 | `suffix-attrlocal-global-scan` | 42 |
| 6 | `suffix-equalbatch-globalj` | 45 |

- 末行判定：`实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）`

### §3.2 为什么 `cell_diff` 报"两格等价"，而不是唯一一格

**因为它的 12 条固定用例里一个边界点都没有。**

`cell_diff` 的 PLAN 是硬编码的 12 条（坐标恒为 `np.random` 连续值），
`<=` 与 `<` 只在 `d2 == r²` 上分岔，而连续随机分布几乎不可能精确命中。我逐条数了：

```
  case00 bx=1 by=1 D=2 k=8  n=60  m=20 r=1    | #d2==r2 = 0
  case01 bx=1 by=1 D=3 k=8  n=60  m=20 r=1    | #d2==r2 = 0
  case02 bx=2 by=2 D=2 k=4  n=80  m=24 r=1    | #d2==r2 = 0
  case03 bx=3 by=3 D=2 k=4  n=80  m=24 r=1    | #d2==r2 = 0
  case04 bx=2 by=3 D=2 k=4  n=50  m=18 r=1    | #d2==r2 = 0
  case05 bx=3 by=2 D=2 k=4  n=50  m=18 r=1    | #d2==r2 = 0
  case06 bx=4 by=4 D=2 k=2  n=3   m=5  r=2    | #d2==r2 = 0
  case07 bx=2 by=2 D=2 k=32 n=12  m=6  r=5    | #d2==r2 = 0
  case08 bx=2 by=2 D=2 k=6  n=40  m=10 r=0    | #d2==r2 = 0
  case09 bx=2 by=2 D=3 k=4  n=64  m=16 r=1    | #d2==r2 = 0
  case10 bx=5 by=5 D=2 k=3  n=100 m=8  r=1.2  | #d2==r2 = 0
  case11 bx=1 by=1 D=2 k=1  n=7   m=1  r=10   | #d2==r2 = 0
  ⇒ 12 条合计 #d2==r2 = 0
```

`{d2 == r2} = ∅` ⇒ 两个谓词在这 12 条上**逐点相等** ⇒ 任何 kernel 的输出都同时等于两格。
**这是用例集的属性，不是本包的缺陷。** 反证：**未改动的底座 `v218` 在同一个 `ref` 上跑出完全相同的判定**——

```
$ python tools/cell_diff.py --kernel ops/radius/v218-wrapscan/op_kernel/radius.cpp --strict-on-implemented
（...）
实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
```

`v218` 是 `le` 格，它也被判成"两格等价"⇒ 这个"多格等价"是**用例集采样不到边界带**造成的，
与"v225 到底是哪一格"无关。

> ⚠️ **如实记账**：任务书期望门禁打印 `实现语义 = wrap-attrlocal-global-scan-lt`（唯一一格）。
> 实测打印的是**两格**。原因是 `cell_diff` 的 PLAN 不可配置（`tools/` 只读，也没有坐标分布开关），
> 连续随机坐标永远采不到 `d2 == r²`。**这一条改不掉，除非改用例集**——而改用例集就是改 `tools/`，被禁止。
> ⇒ 我的处置：① 保留门禁原样输出（`RESULT: PASS` 照旧）；② 追加一次**严格单格**判定把它钉死；
> ③ 用 §4.5 的 B 段整数坐标用例做**独立于 `cell_diff` 的**归因（有边界点，两包真分岔）。

### §3.3 严格单格判定（追加，非门禁项）

```
$ python tools/cell_diff.py --kernel ops/radius/v225-wraplt/op_kernel/radius.cpp --cell wrap-attrlocal-global-scan-lt
（...）
判定: cell=wrap-attrlocal-global-scan-lt -> 逐元素全等 PASS
```

**⇒ 目标格逐元素全等 PASS。** 这条是"把多格等价收敛到唯一一格"的直接证据：
在 `--cell` 模式下工具只比这一格，12/12 用例零错元素。

### §3.4 单变量归因的独立证据（不依赖 `cell_diff` 的用例）

§4.5 的 B 段用**我自己构造的整数/半整数坐标用例**（有真实的 `d2 == r²`），三条硬断言同时成立：

1. `v218` 逐元素 **等于 `le` 格**（`mism=0`）；
2. `v225` 逐元素 **等于 `lt` 格**（`mism=0`）；
3. **交叉不等**：`v225` vs `le` 格 `mism>0`、`v218` vs `lt` 格 `mism>0`。

⇒ 两个包**各自**钉在自己的语义格上，且**互相不同** ⇒ "本包只把 `<=` 换成了 `<`"这件事被证明，
不需要 `cell_diff` 的用例配合。这是本 NOTES 里最强的那条证据。

---

## §4 门禁输出（`tools/pre_submit.py`，**原文逐字**）

命令（前置 `$env:PYTHONIOENCODING="utf-8"`）：

```
python tools/pre_submit.py ops/radius/v225-wraplt --base ops/radius/v218-wrapscan
```

输出（`build/_v225_03_gate.log`，7 行，一字未改；2026-11-18 03:42 锁内重跑的那次）：

```
== 提交前门禁: ops/radius/v225-wraplt (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24231 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
  OK   [S4] 本地字面参考分歧 68/519 项，但 kernel 已逐元素精确等于语义格 wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分） ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

（退出码 `0`。）

### §4.1 逐项读法

| 项 | 读法 |
|---|---|
| `[S1] pack_gate PASS` | 4 个上传文件齐全、**纯 LF**、`workspace=0`、无禁用词、include 只引 3 个允许的头 |
| `[S2] 8 文件齐备，合计 24231 B` | 8 个文件都在，字节数与底座一致（底座 8 文件合计也是 24231 B，本包只多 56 B 的注释） |
| `[S3] 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"` | 只有 `op_kernel/radius.cpp`（代码）和 `NOTES.md`（文档）变了。**这个列表只含文件名，与文件内容字节无关** ⇒ 我后续再润色 NOTES 不会让它变。末尾的 `"` 是 `git --stat` 的引号、`.../` 是 `git --stat` 的路径缩写，**均为显示假象，不是失败**。（注：本包还没写 NOTES 时这一行显示的是 `dev/null`，因为 git 把目录里的文件当成未跟踪的新增。8 个上传文件本身与底座的关系不受影响——`[S1]`/`[S2]` 已单独验过。） |
| `[S6]` | 见 §3.2：报两格等价。`OK` 而非 `FAIL` |
| `[S4] 68/519` | 本地 519 条上与"题面字面参考"的分歧数（`v218` 同口径也是这个量级，是本包继承来的，**不与本包的改动相关**）；门禁自己写明"语义证据以 S6 为准" |
| `RESULT: PASS 可以提交` | **可以提交** |

### §4.2 这个 ref 是什么版本（并发环境必须记）

`tools/radius_ref.py` 是**只读件**，但本仓有**并发 agent** 在别的会话里改它。本次实测到两次漂移：

| 时刻 | md5 | 格数 | 说明 |
|---|---|---|---|
| 任务书给出的值 | `fc354eeaf1446c8de5f66d6d7246895a` | 59 | 我开工时的版本 |
| 03:37:33 被改 | `0f2490ef4dca680dee1d31211828271c` | 61 | 别人新增了 `wrap-pxbatch-global-scan` |
| **本次证据链实际使用** | **`3d64739d32615330fdaaf7fdb05d4d3a`** | **62** | `lead` 通知的最终版本，`--selftest` 25/25 PASS |

**§3/§4/§4.5 里所有读数都是在这份 `3d64739d…`（62 格）上跑的**，脚本 `build/_v225_10_capture.py`
在开跑和收尾各印一次 md5 并断言一致（`ref md5(开始) = 3D64739D…`、`ref md5(结束) = 3D64739D…`）。
改动是**纯新增格**，`wrap-attrlocal-global-scan-lt` 的定义未动——这一点我的 A/B 脚本用**字段断言**验证过
（两格只有 `band` 不同，其余 8 个字段逐项相同），不依赖字节 md5。

### §4.3 并发安全：所有工具调用都在共享门禁锁内跑（`build/.gate.lock`）

🔴 **本仓同时有 3 个建包 agent**，而 `tools/pre_submit.py` 与 `tools/cell_diff.py` **自己会写固定路径**：

- `build/radius_io.exe`（编译产物，路径固定）
- `build/cell_diff/case%02d.txt`（12 条用例落盘，路径固定）

这两处都是**共享缓存、不含内容签名** ⇒ 并发跑时一个进程可能读到另一个进程刚写下的 exe/用例文件，
读数的症状恰恰是 **"和基线一模一样 / 0 差 / PASS"——方向错误的假绿**（本仓纪律 8.3）。

⇒ 纪律：**每次调用 `pre_submit.py` / `cell_diff.py` 之前必须先拿锁，跑完释放。**
夹具在 [`build/_v225_lock.py`](../../../build/_v225_lock.py)（`O_CREAT|O_EXCL` 原子创建 + `finally` 必删 + 1800 s 超时）；
本 NOTES §3/§4 的四次工具调用由 [`build/_v225_11_relock.py`](../../../build/_v225_11_relock.py) 在锁内顺序重跑：

```
[lock] 已拿到锁（29160 v225lt 03:42:23），开始跑；期间其它 agent 的 pre_submit/cell_diff 会阻塞
$ python tools/pre_submit.py ops/radius/v225-wraplt --base ops/radius/v218-wrapscan        rc=0
$ python tools/cell_diff.py --kernel …/v225-wraplt/…/radius.cpp --strict-on-implemented --verbose   rc=0（12/12 mism=0）
$ python tools/cell_diff.py --kernel …/v225-wraplt/…/radius.cpp --cell wrap-attrlocal-global-scan-lt  rc=0（PASS）
$ python tools/cell_diff.py --kernel …/v218-wrapscan/…/radius.cpp --strict-on-implemented  rc=0
[lock] 已释放（build/.gate.lock 删除）
RESULT: RELOCK OK
```

**⏱️ 如实记账（时间顺序）**：第 10 步的 4 次调用**先跑了一次、没有拿锁**（当时还没收到这条纪律），
随后在锁内**原样重跑**了一遍（第 11 步）。两次读数**逐字相同**（门禁 6 行 `OK` + `RESULT: PASS`、
前 6 名 `0/0/34/38/42/45`、`--cell` PASS），⇒ 第 10 步没有被别的 agent 污染；
**但本 NOTES 引用的版本一律以锁内那次（`_v225_11_relock`）为准**，无锁读数只作交叉核对。
`build/_v225_11_relock.log` 还断言了：三次 `cell_diff` 的前两名都是双 0、第 3 名 `34 > 0`（否则不止两格等价）。

**为什么 A/B 亲测不需要这把锁**：它把 `tools/radius_hostsim.py` 逐字节复制到
`build/_v225_io/<tag>/tools/`，hostsim 的 `ROOT = dirname(dirname(__file__))` ⇒ 编译产物落在
`build/_v225_io/<tag>/build/radius_io.exe`，**完全不碰共享 `build/radius_io.exe`**，
用例文件也写在 `build/_v225_io/cases/` 下（脚本打印"共享 build/radius_io.exe 未被本脚本读写"）。


---

## §4.5 本地亲测（A：无边界点 ⇒ 逐字节相同；B：有边界点 ⇒ 真分岔）

### §4.5.1 怎么跑的（不碰共享 `build/radius_io.exe`）

```
$ python build/_v225_ab.py          # 日志 build/_v225_ab.log
```

机制（照抄 `build/_v222_ab.py` 的做法）：把 `tools/radius_hostsim.py` **逐字节复制**到私有根目录
`build/_v225_io/<tag>/tools/radius_hostsim.py`；hostsim 的 `ROOT = dirname(dirname(__file__))`、
`BUILD = ROOT/build` ⇒ 每个 kernel 各自编译出自己的 `build/_v225_io/<tag>/build/radius_io.exe`。
驱动方式与 `cell_diff` 一致（先 `--kernel … --io-case … --io-out … --io-bn 1 --keep` 编一次，之后直接跑 exe）。
环境变量照抄既有约定：`RADIUS_SEG=1`、`RADIUS_BXMODE=1`、`RADIUS_POLICY=suffixlocal`（编译期烘进 exe）。

```
[build] v218  exe = build\_v225_io\v218\build\radius_io.exe    md5(kernel)=B2B1D4F8AA337BFDFD45E0F6627F824A
[build] v225  exe = build\_v225_io\v225\build\radius_io.exe    md5(kernel)=3E16C9FFAB891F942B1129391828A068
（共享 build/radius_io.exe 未被本脚本读写）
```

脚本自己算 `d2`：`d2 = a0*a0 + a1*a1`（`DD==3` 再 `d2 + a2*a2`），每步 `float32` 舍入，
累加顺序与内核 `RadiusDist2` 逐位一致；`r2 = float32(float32(r) * float32(r))`。
边界判定就是 `d2 == r2` 的 float32 精确相等。

### §4.5.2 A 段：10 条用例，**每条都断言 `#(d2 == r²) == 0`**

| case | bx | by | D | k | n | m | r | #d2==r2 | same(bytes) | = le 格 | = lt 格 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `A1_n60m20d2k8` | 1 | 1 | 2 | 8 | 60 | 20 | 1 | **0** | **True** | True | True |
| `A2_n60m20d3k8ign` | 1 | 1 | 3 | 8 | 60 | 20 | 1 | **0** | **True** | True | True |
| `A3_n80m24d2k4ign` | 2 | 2 | 2 | 4 | 80 | 24 | 1 | **0** | **True** | True | True |
| `A4_n100m8d2k32` | 5 | 5 | 2 | 32 | 100 | 8 | 1.2 | **0** | **True** | True | True |
| `A5_n64m16d3f16` | 2 | 2 | 3 | 4 | 64 | 16 | 1 | **0** | **True** | True | True |
| `A6_n50m18bx2by3` | 2 | 3 | 2 | 4 | 50 | 18 | 0.8 | **0** | **True** | True | True |
| `A7_r0` | 2 | 2 | 2 | 6 | 40 | 10 | 0 | **0** | **True** | True | True |
| `A8_rhuge` | 1 | 1 | 2 | 4 | 30 | 8 | 1e+09 | **0** | **True** | True | True |
| `A9_KgtN` | 2 | 2 | 2 | 32 | 12 | 6 | 5 | **0** | **True** | True | True |
| `A10_n90m30d3` | 3 | 3 | 3 | 2 | 90 | 30 | 0.5 | **0** | **True** | True | True |

```
[A] 断言 `d2 == r*r` 元素数为 0 的用例 10/10；输出逐字节相同 10/10；且两边各自等于本格语义（le/lt 在这一类输入上恒等价）
[A] 结论：same=True —— 无边界点时两包逐字节相同（判据在整个输入上恒等价）
```

覆盖到的维度：单批/多批、`D=2/3`、`ign` 开/关、`bx≠by`、`fp16`、`r=0`、`r` 极大、`K>N`。
**10/10 全部 `same=True`**，且每条都证明了"边界集合为空"（不是碰巧相同）。

### §4.5.3 B 段：5 条整数/半整数坐标用例，**每条都必须分岔**

#### B1（任务书原例）

```
[B1_literal] 任务书原例：d2=0,1,1,4，le 命中 3 > K=2
  shape: bx=1 by=1 D=3 k=2 n=4 m=1 r=1 (r2=1) ign=0 f32
  `d2 == r*r` 的 (i,j) 元素数 = 2  ⇒ 两个判据在这一格上确实不同
  same(bytes) = False   |  v218 vs le 格 mism=0，v225 vs lt 格 mism=0
  反向：v225 vs le 格 mism=2，v218 vs lt 格 mism=2（都应为 >0 ⇒ 边界真的改变输出）
  查询 i=0（批 b=0, px[b]=0）：le 命中 3 个 [0, 1, 2]，lt 命中 1 个 [0]
    slot   v218 (row0,row1)   v225 (row0,row1)   说明
    1      (0,1)        (-1,-1)      v218 多收 j=1（d2=1，== r2 ⇒ <= 收、< 不收）
    ⇒ v218 独有 {1}；其中 d2==r2 的 {1} ⇒ 这正是 `<=` 多收的边界点
    ⇒ 命中数 le=3 > K=2 ⇒ v218 在槽位上"截断"；lt=1 ⇒ v225 少收 2 个，且因边界点排在前面，后续每个槽都整体前/后移。
```

**输入就是任务书给的那条**：`x = [[0,0,0],[1,0,0],[0,1,0],[2,0,0]]`、`y = [[0,0,0]]`、`r = 1`、`k = 2`。
`d2 = 0, 1, 1, 4` ⇒ 边界点 2 个（`j=1`、`j=2`），`<=` 收 3 个 > K=2，`<` 只收 1 个。
**v218 的 slot1 是 `(0,1)`，v225 的 slot1 是 `(-1,-1)`** —— 唯一差别就是 `<=` 多收的那个边界点。

#### B2：命中数 **恰好 == K**，被 `<=`/`<` 翻转

```
[B2_hit_eq_k] d2=0.25,0.5,1.0：le 命中 3 == K=3，lt 命中 2 ⇒ 恰好第 K 个被边界改变
  shape: bx=1 by=1 D=2 k=3 n=3 m=1 r=1 (r2=1) ign=0 f32
  `d2 == r*r` 的 (i,j) 元素数 = 1  ⇒ 两个判据在这一格上确实不同
  same(bytes) = False   |  v218 vs le 格 mism=0，v225 vs lt 格 mism=0
  反向：v225 vs le 格 mism=2，v218 vs lt 格 mism=2（都应为 >0 ⇒ 边界真的改变输出）
  查询 i=0（批 b=0, px[b]=0）：le 命中 3 个 [0, 1, 2]，lt 命中 2 个 [0, 1]
    slot   v218 (row0,row1)   v225 (row0,row1)   说明
    2      (0,2)        (-1,-1)      v218 多收 j=2（d2=1，== r2 ⇒ <= 收、< 不收）
    ⇒ v218 独有 {2}；其中 d2==r2 的 {2} ⇒ 这正是 `<=` 多收的边界点
    ⇒ **命中数 le == K == 3**：`<=` 恰好填满全部槽（无 (-1,-1)），`<` 只填 2 个 ⇒ 第 2 槽起变 (-1,-1)。
```

这条是本 NOTES 里"**`命中数 == K` 的边界被 `<=`/`<` 翻转**"的直接证据：
`<=` 时最后一个槽被填满（`[0,1,2]`，**一个 `(-1,-1)` 都没有**），`<` 时最后一个槽必须是 `(-1,-1)`。
如果判题用例恰好是"每查询命中数 ≈ K"，这一维的读数就会很响。

#### B3："命中数 > K ⇒ 后续槽位整体错位"（最直观的例子）

```
[B3_shift] d2=0,1,0.25,0.5：le 命中 4 > K=3，边界 j1 占掉 slot1 ⇒ 后续整体后移
  shape: bx=1 by=1 D=2 k=3 n=4 m=1 r=1 (r2=1) ign=0 f32
  `d2 == r*r` 的 (i,j) 元素数 = 1  ⇒ 两个判据在这一格上确实不同
  same(bytes) = False   |  v218 vs le 格 mism=0，v225 vs lt 格 mism=0
  反向：v225 vs le 格 mism=2，v218 vs lt 格 mism=2（都应为 >0 ⇒ 边界真的改变输出）
  查询 i=0（批 b=0, px[b]=0）：le 命中 4 个 [0, 1, 2, 3]，lt 命中 3 个 [0, 2, 3]
    slot   v218 (row0,row1)   v225 (row0,row1)   说明
    1      (0,1)        (0,2)        v218 多收 j=1（d2=1，== r2 ⇒ <= 收、< 不收）
    2      (0,2)        (0,3)        
    ⇒ v218 独有 {1}；其中 d2==r2 的 {1} ⇒ 这正是 `<=` 多收的边界点
    ⇒ v225 独有的 {3} 是"边界点让位后补进来/整体后移"的点（d2 = 0.5，均 < r2）
    ⇒ 命中数 le=4 > K=3 ⇒ v218 在槽位上"截断"；lt=3 ⇒ v225 少收 1 个，且因边界点排在前面，后续每个槽都整体前/后移。
```

**"整体错位"在这里是字面意义上的**：`<=` 得 `[0,1,2]`、`<` 得 `[0,2,3]`——
`slot1` 和 `slot2` **两个槽都不同**。原因不是"少收一个末尾"，而是"前面少收一个 ⇒ 后面每个都往前挪一格"。
这正是 `precision` 会被放大的地方：一个边界点能污染 K 个槽中的 `K-1` 个。

#### B4 / B5（fp16 路径、多批环绕）

```
[B4_f16] fp16 输入：整数坐标在 f16 里精确 ⇒ d2=0,1,1,4 仍然精确
  shape: bx=1 by=1 D=2 k=2 n=4 m=1 r=1 (r2=1) ign=0 f16
  `d2 == r*r` 的 (i,j) 元素数 = 2
  same(bytes) = False   |  mism: v218 vs le = 0，v225 vs lt = 0；交叉 = 2 / 2
  查询 i=0：le 命中 3 [0,1,2]，lt 命中 1 [0]
    slot 1: v218 (0,1)  vs  v225 (-1,-1)   ← v218 多收边界 j=1

[B5_multibatch] bx=by=2：查询 1 从 px[1]=3 起环绕 [3,4,5,0,1,2]，两个查询都分岔
  shape: bx=2 by=2 D=2 k=3 n=6 m=2 r=1 (r2=1) ign=0 f32
  `d2 == r*r` 的 (i,j) 元素数 = 4
  same(bytes) = False   |  mism: v218 vs le = 0，v225 vs lt = 0；交叉 = 6 / 6
  查询 i=0（b=0，px[0]=0）：le 命中 4 [0,1,3,4]，lt 命中 2 [0,3]
    slot1: v218 (0,1) vs v225 (0,3)     slot2: v218 (0,3) vs v225 (-1,-1)
  查询 i=1（b=1，px[1]=3）：le 命中 4 [3,4,0,1]，lt 命中 2 [3,0]
    slot1: v218 (1,4) vs v225 (1,0)     slot2: v218 (1,0) vs v225 (-1,-1)
```

`B5` 是**唯一一条同时覆盖环绕序与边界带**的用例：查询 `i=1` 的扫描序从 `px[1]=3` 起环绕
`[3,4,5,0,1,2]`，`<=` 收 `[3,4,0]`、`<` 收 `[3,0]` ⇒ **环绕序和边界带是正交的两个维度**，
这条用例说明本包没有动环绕（`v218` 侧的顺序仍然对），只是把边界点剔掉了。

### §4.5.4 B 段汇总

```
[B] 真分岔的用例 5/5；其中"命中数 == K 被边界改变"的 1 条（B2_hit_eq_k）
[B] 结论：分岔成立 —— 每条都用逐槽差异定位到"v218 多收的边界点"
```

| 断言 | 结果 |
|---|---|
| 每条 B 用例都有 `#(d2 == r²) > 0` | 5/5 ✅ |
| 每条 `same(218, 225) == False` | 5/5 ✅ |
| `v218` 逐元素 == `le` 格 | 5/5 `mism=0` ✅ |
| `v225` 逐元素 == `lt` 格 | 5/5 `mism=0` ✅ |
| 交叉不等（`v225` ≠ `le`、`v218` ≠ `lt`） | 5/5 `mism>0` ✅ |
| 至少 1 条 `命中数 == K` 被翻转 | B2 ✅ |

```
汇总：A 10 条（全部 same=True，#d2==r2 全 0）；B 5 条（全部 same=False，v218≡le 格 / v225≡lt 格，交叉不等）
RESULT: ALL PASS
```

### §4.5.5 复现命令（全部在本机跑过，退出码 0）

```
$env:PYTHONIOENCODING="utf-8"
python build/_v225_01_copy.py        # 复制 8 文件 + md5 记录        -> build/_v225_01_copy.log
python build/_v225_02_patch.py       # 单点改 5 处 + 断言              -> build/_v225_02_patch.log
python build/_v225_ab.py             # A/B 亲测（私有 exe，不需锁）    -> build/_v225_ab.log
python build/_v225_11_relock.py      # 锁内重跑门禁+cell_diff 四连      -> build/_v225_03/04/05/06*.log
```

`build/_v225_11_relock.py` 依次在 `build/.gate.lock` 内重跑：门禁、
`cell_diff --strict-on-implemented --verbose`、`cell_diff --cell …-lt`、`cell_diff`（底座 `v218`），
并把每份输出以 `newline='\n'` 写成 UTF-8，落盘后断言 `b'\r\n' not in data` 且无控制字符。
`build/_v225_10_capture.py` 是同一套捕获逻辑的**无锁版**（第 10 步用过一次，仅作交叉核对）；
`git diff --no-index` 的两份产物（`_v225_07_diff_u0.patch` / `_v225_08_numstat.log`）由它生成，
不经过任何工具缓存，无需拿锁。

