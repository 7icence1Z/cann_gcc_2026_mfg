# v224-wrapequal —— 环绕扫描 × 等分批映射 × 全局剔除

**底座**：`ops/radius/v218-wrapscan`（8 个上传文件整包二进制复制；**只有 `op_kernel/radius.cpp` 一个文件被改**）
**目标语义格**：**`wrap-equalbatch-global-scan`**（`window=wrap`、`excl=attr`、`jframe=global`、`order=scan`、
`beyond=empty`、`batch=equal`、`start=px`；本包**没有改动该格的任何定义**）。

> ## ⚠️ 先读这一句：本包相对 `v218` **不是单变量**
> 本包同时改了两件事（题面/评审指定）：
> 1. **查询 → 批的映射**：`last b with ptr_y[b] <= i`（二分 + 单调前进） ⇒ **`b = i*by/m`**（等分，64 位整数除，钳到 `[0, bx-1]`）。
> 2. **剔除基准**：批内局部号 `(j - px[b]) == (i - py[b])` ⇒ **全局 `j == i`**。
>
> 因此本包**不能**用来给"改动 1 单独贡献了多少"或"改动 2 单独贡献了多少"下结论
> （纪律 10：一个改动里混两件事，读数就不可归因）。要单独归因必须另做两个单变量派生包。
> 本包的自证材料是**语义矩阵 12/12 逐元素 0 差**（§4.2）+ **两组人工隔离亲测**（§4.3 的 B 隔离映射、C 隔离剔除）。

---

## §1 设计

**一句话语义**：查询 `i` 的 x 批号 **`b = i*by/m`**（把 `m` 条查询**等分**成 `by` 段，64 位整数除），
钳到 `[0, bx-1]` 后取 `xb = ptr_x[b]` 作为**环绕起点**；扫描序 = `xb, xb+1, …, n-1, 0, 1, …, xb-1`
（池 = 全部 `n` 个点、顺序从 `xb` 起）；按这个顺序取**前 K** 个满足 `d2 <= r*r` 的点；
剔除用**全局** `j == i`（只在 `ignore_same_index` 为真时生效）；未命中槽位填 `(-1,-1)`，
`row0 = i`、`row1 = j`（全局号）。

**相对底座改了什么（两处，别的一字未动）**：

| | 底座 `v218-wrapscan` | 本包 `v224-wrapequal` |
|---|---|---|
| **① 查询 → x 批的映射** | `b` = 二分找 `last b with ptr_y[b] <= i`，随后随 `i` 单调前进 | **`braw = (i * by) / m`**（64 位整数除），再钳到 `[0, bx-1]` |
| **② 剔除基准** | `(j - xb) == (i - yb)`（批内**局部**号，`yb = py[b]`） | **`j == i`**（**全局**号），仍由 `ignSame` 门控 |
| 环绕起点 | `xb = ptr_x[b]` | `xb = ptr_x[b]`，**`b` 换成新的等分批号** |
| 池 / 扫描序 | 全部点、从 `xb` 环绕 | **不变** |
| 前 K / `d2 <= r*r` / `row0` / `row1` / `(-1,-1)` / `seg` 门控 | — | **不变** |
| `ptr_y` 的用途 | 查批号 + 局部剔除原点 | **只剩"元素个数 − 1 = by"**（内核不再读 `ptr_y`） |

### ⚠️ `xb`（= 环绕起点 `xf`）的身份变了，必须点明

`v218` 里 `xb` / `xf` 是**两个身份合一**的：
1. **环绕扫描的起点**（`j` 从 `xb` 起环绕一圈）；
2. **批内局部剔除的原点**（判据 `(j - xb) == (i - yb)` 里的 `xb`）。

本包把剔除换成全局 `j == i` 之后，**身份 2 彻底消失**：`xb` 现在**只是扫描起点**，
不再出现在任何剔除判断里（连带把已经失效的 `yb` 形参一并删掉，避免"留一个没人用的参数"误导后来人）。
⇒ 代码注释（`RadiusScanQuery` 函数头）与本节都把这件事写死了：
**取 `xf = ptr_x[b]` 时用的必须是新的等分批号 `b = i*by/m`**，绝不能沿用旧二分的批号
（否则"起点换了、剔除没换"会被读成"剔除换了、起点没换"，归因全错）。

### 一个字都没动的

`row0 = i`、`row1 = j`（全局号，**不做** `j - xb`）、`d2 <= r*r`（含 `r == 0 ⇒ r2 == 0 ⇒ 全不命中`）、
first-K-in-scan-order（**不是**最近 K）、4 点展开 + 尾部循环、`slot = i*k`、
`(-1,-1)` 预填、`goto radius_done`、两段环绕壳（`pass` / `jend` / `j = 0`）、
`seg = (bx > 1)` 的判据与"批号越界 ⇒ 池为空"的门控、`a.r` / `a.r2` 的用法、
`op_host/`（tiling 字段、`block_dim`、`workspace = 0`）、两个头文件、两个 `CMakeLists.txt`、`README.md`。

---

## §1.7 口径偏差与自省（逐条回答）

**(0) 口径偏差的正式记录**

> **口径偏差：相对 v218 不是单变量。** 本包一次改了两件正交的事（映射 + 剔除），
> 见页面顶部的警告框。任何"本包证明了 X 单独有效"的读法都是错的，最多只能说
> "这一对改动合起来使 kernel 逐元素等于 `wrap-equalbatch-global-scan`"。

**(1) 两个改动合起来的联合效果**

设查询 `i`、`b = clamp(i*by/m, 0, bx-1)`、`braw = i*by/m`、`xb = ptr_x[b]`：

* 池：`seg` 开（`bx > 1`）且 `braw < bx` ⇒ `[xb, n)` 再环绕接 `[0, xb)` = **全部 n 个点**；
  `braw >= bx` ⇒ 两段皆空 ⇒ 该查询整段 `(-1,-1)`（`beyond = empty`）；
  `seg` 关（`bx <= 1`）⇒ `xb = 0`、`xe = n`，纯升序扫全数组。
* 顺序：从 `xb` 起的环绕序。
* 剔除：`ignSame` 为真时跳过 `j == i`。
* 输出：前 K 个命中，`row0 = i`、`row1 = j`，不足补 `(-1,-1)`。

联合效果 = 题面 L254 括号残句的**唯一自洽读法**（"同一 batch 内即 `j = i - …`"残缺，
L267/L268 只钉 `ptr` 是批边界、单批传 `[0, N]`，从没说 `ptr_y` 怎么把**查询**分到批 ⇒
"均分"是矩阵里 `batch='equal'` 的读法），再叠加 L279 明文的**全局** `j == i` 剔除。

**(2) 五种形状下各是什么行为**

| 形状 | 映射 `b = i*by/m` | 剔除 | 实测证据 |
|---|---|---|---|
| **`by == 1`** | `by=1 ⇒ b = i/m = 0`（`0 <= i < m`）⇒ 恒批 0；与旧二分**恒等** | `py[0] = 0`、`px[0] = 0` ⇒ `(j-0)==(i-0)` ⟺ `j==i`，与全局**恒等** | §4.3 的 A1–A5：5/5 与 v218 **逐字节相同** |
| **`bx == 1`** | `seg = (bx>1) = false` ⇒ 不查 `ptr_x`，`xb=0`、`xe=n` ⇒ 映射**不可见** | 剔除仍在（`ignSame` 真时跳 `j==i`，全局号） | S6 里 case00/case01/case11（`bx=by=1`）全 `mism=0` |
| **`bx != by`** | 这是两处改动的**主战场**：等分批号可以与 `ptr_y` 完全无关；`braw >= bx` 的查询整段空 | 全局 vs 局部号的差 = `px[b] - py[b]`，一般非 0 ⇒ 剔的点不同 | §4.3 的 **B1/B2**（映射，`ign=False` 隔离）与 **C1**（剔除，令 `py` 映射 == 等分映射以隔离） |
| **`m == 0`** | 早退：**不做除法**（`0` 做分母是 UB），输出区间为空 ⇒ 什么都不写 | 不进入 | §4.4 的 `m=0` / `m=0 强制区间[0,1)`（后者是"如果守卫被删就会 SIGFPE"的负向探针，rc 仍为 0） |
| **`by <= 0`** | 早退：商不存在（`ptr_y` 元素 < 2 个）⇒ 整段 `(-1,-1)`，**绝不做除法** | 不进入 | §4.4 的 `by=0` / `by=-1`：v224 空 20 槽；**v218 会把它们当 `b=0` 照扫**（填 20 槽）——差异是刻意的 |

**(3) 哪些输入上这两个改动完全不可见**

1. **`bx == by == 1`（单批）**：映射恒 `b=0`、`px[0]=py[0]=0` ⇒ 两处改动都退化，
   **与 v218 逐字节相同**（§4.3 A 组 5/5 `same=True`）。这也解释了为什么本包在
   "用例 1 是单批"的前提下**构造性安全**（用例 1 实测 `bx₁ = by₁ = 1`，`v215-bxby` 读数 `matched = 65`）。
2. **`ptr_y` 恰好是等分边界**（`ptr_y[b] == b*m/by` 逐 b 成立）：等分映射 == 旧 py 映射 ⇒ 改动 1 不可见。
   S6 的 case02/03/04/05/08/09/10 就是这样（`gen_case` 默认 `_equal_counts`），所以那几条用例上
   "`suffix-*` 格也能 `mism=0`"——**它们是同一个 `b`，只是窗不同**，聚合到 12 条才把格分开。
3. **`ptr_x == ptr_y`**：改动 2 不可见（`(j-px[b])==(i-py[b])` ⟺ `j==i`）。§4.3 的 **C2** 实测 `same=True`。
4. **`ignore_same_index = False`**：剔除整条路径不进（`ignSame` 门控）⇒ 改动 2 完全不可见。B1/B2 就靠这条隔离。
5. **`k == 0` 或 `r <= 0`**：没有槽可写 / 一个点都不命中 ⇒ 两处改动都读不出（S6 的 case08 `r=0.0`）。

**(4) 为什么"局部剔除"在 `ptr_x != ptr_y` 时会剔错点（改动 2 的动机）**

`v218` 的判据是 `(j - px[b]) == (i - py[b])`，等价于 `j == i - py[b] + px[b]`。
只有当 `px[b] == py[b]` 时它才等于 `j == i`；一旦 `ptr_x != ptr_y`，它剔掉的是
**`j = i + (px[b] - py[b])`** —— 一个和 `i` 毫无关系的点，同时**把真正的 `j == i` 留了下来**。

§4.3 的 C1（`bx=by=3`、`n=m=48`、`y=x` 每点都命中、`k=4`、`px=[0,20,44,48]`、`py=[0,16,32,48]`）
把这件事抓成了字面证据：

* `i=16`（批 1，`Δ = px[1]-py[1] = 20-16 = 4`）：**全局**剔 `j=16`（真自己）；**局部**剔 `j=20`（无关点）；
  于是同一条查询 v218 输出 `21,22,23,24`、v224 输出 `20,21,22,23`。
* `i=20`（批 1）：**局部**剔除的是 `j = 20-16+20 = 24`，于是 v218 的 slot 0 = `(20,20)`
  ——**在 `ignore_same_index=True` 下把自己配给了自己**；v224 剔 `j=20`，slot 0 = `(20,21)`。
* `i=32`（批 2，`Δ = 44-32 = 12`）：局部剔 `j=44`、全局剔 `j=32`。

⇒ 局部判据把 `px` 的相对位移当成了"同一个点"，**只在 `ptr_x ≡ ptr_y` 时才是对的**。
题面 L254 主句 + L279「跳过 `j == i` 的索引对」写的是**全局号**，所以改动 2 是"回归题面"，
不是"顺手优化"。

**(5) 钳位与门控的张力（本包唯一一处需要 lead 复核的口径选择）**

题面要求"`b` 钳到 `[0, bx-1]`"，但语义格 `wrap-equalbatch-global-scan` 的 `beyond = empty` 要求
**批号越界 ⇒ 该查询整段空**。两者在 `bx < by` 时**不可同时按字面执行**：若把钳位后的 `b` 交给池门控，
越界批就会落到**末批**（`b = bx-1`）并扫出结果，那正好是矩阵里另一个格 `beyond='clamp_last'` 的语义。
⇒ 本包的选择（并在 kernel 注释里写死理由）：

* **钳位只作为"取值保护"**：`px[]` 只允许按合法批号取，越界编号不许落到 `px[]` 之外；
* **池的空/非空仍由"未钳的 `braw` 与 `bx` 比较"决定**（`v218` 的门控一字未动）。

在 `braw < bx` 时钳位是**恒等变换**，所以它在本格语义下不改变任何输出；
它是为了 `braw >= bx` 时**不读 `px[]` 越界**（`bx = 0` 时 `b` 会算成 `-1`，`px[-1]` 是非法读）。
这条选择有硬证据支撑：S6 的 **case04 正好 `bx=2 / by=3`**，一旦让钳位参与门控就会当场 `mism > 0`
（矩阵里 `beyond-clamp-last` 那格在本 kernel 上是 198 个错元素）。
⇒ **结论**：目标格要求的是"越界留空"，钳位只是取值安全网；若 lead 认为题面的"钳到 `[0,bx-1]`"
应当**同时**决定池的归属（即 `beyond='clamp_last'`），那要改的是**语义格定义**，不是这颗 kernel。

**(6) 已知的残余偏差（矩阵 12 条覆盖不到、但形状上合法）**

* `bx == 1` 且 `by > 1`：`seg = (bx > 1) = false` ⇒ kernel 扫**全数组**并给每条查询都填结果；
  而按 `beyond='empty'` 的思路，`braw >= bx` 的查询（`i >= m/by`）应当整段空。
  本包**按要求保持 `seg` 门控不动**，于是这一类形状上 kernel 与参考格会分岔。
  **S6 的 12 条里没有这种形状**（`bx=1` 的三条都是 `by=1`），所以不影响 12/12；
  但若判题机出现 `bx=1, by>1`，本包会走"全量扫"而不是"整段空"。**这一条如实记录，未做规避性改动。**
* `by <= 0`：v218 会把非法 `by` 当 `b=0` 照扫，本包整段空（§4.4 实测）。题面保证 `ptr_y[0]=0`、
  单批传 `[0,M]`，所以线上不会出现 `ptr_y` 只有 1 个元素的输入。
* `a.m <= 0`：`Process()` 层已有早退（`m <= 0` 直接返回），本包的守卫是**第二道**保险
  （也保护 hostsim 直接调 `RadiusRunRange` 的路径）。

---

## §2 与底座 `v218-wrapscan` 的差异

命令（仓库根 `D:\cann_gcc_2026_mfg`）：

```
git --no-pager diff --no-index --unified=0 ops/radius/v218-wrapscan/op_kernel/radius.cpp ops/radius/v224-wrapequal/op_kernel/radius.cpp
```

**stdout 逐字**（`--unified=0`，无上下文行；共 **15 个 hunk**、**+38 / −29** 行，其中纯代码 **+15 / −25**）：

```
diff --git a/ops/radius/v218-wrapscan/op_kernel/radius.cpp b/ops/radius/v224-wrapequal/op_kernel/radius.cpp
index 592b9b0..17416ff 100644
--- a/ops/radius/v218-wrapscan/op_kernel/radius.cpp
+++ b/ops/radius/v224-wrapequal/op_kernel/radius.cpp
@@ -12 +12,2 @@
-//   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批
+//   C7 禁止跨 batch 配对：x 范围从 ptr_x[b] 起，b = i*by/m（[v224] 等分批号；
+//      v218 是"ptr_y 里 last b with ptr_y[b] <= i"）
@@ -115,0 +117,2 @@ __aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, f
+//   [v224] xb 现在**只是环绕起点**：v218 里它还兼任"局部剔除原点"（判据 (j-xb)==(i-yb)），
+//   剔除改成全局 j==i 之后，xb 不再参与任何剔除判断 ⇒ 连带删掉失效的 yb 形参。
@@ -117 +120 @@ template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
@@ -132,0 +136,3 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
+        // [v224] 剔除基准换成**全局 `j == i`**（题面 L254 主句 + L279 "跳过 j == i 的索引对"），
+        //   仍受 ignSame 门控；v218 的 (j-xb)==(i-yb) 用的是批内局部号，只在
+        //   ptr_x[b] == ptr_y[b] 时与全局判据逐位重合（单批 bx==by==1 正是这种情形）。
@@ -142 +148 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 0) == i)) {
@@ -150 +156 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 1) == i)) {
@@ -158 +164 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 2) == i)) {
@@ -166 +172 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 3) == i)) {
@@ -177 +183 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-                if (!(ignSame && (j - xb) == (i - yb))) {
+                if (!(ignSame && j == i)) {
@@ -196 +202,2 @@ radius_done:
-// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
+// 一个核负责的查询区间 [q0, q1)：
+//   [v224] 批号不再"从二分起头、随后随 i 单调前进"，而是每条查询直接算 b = i*by/m（等分）。
@@ -199,14 +206,8 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-    int64_t b = 0;
-    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
-    if (a.by > 0) {
-        int64_t lo = 0;
-        int64_t hi = a.by - 1;
-        while (lo < hi) {
-            const int64_t mid = (lo + hi + 1) >> 1;
-            if (a.py[mid] <= a.q0) {
-                lo = mid;
-            } else {
-                hi = mid - 1;
-            }
-        }
-        b = lo;
+    // [v224] 改动 1：查询 → x 批的映射，从「last b with ptr_y[b] <= i（二分 + 单调前进）」
+    //   换成「**b = i*by/m**（64 位整数除，把 m 条查询等分成 by 段）」。这是题面完全没写
+    //   的那一维（L267/L268 只钉 ptr 是批边界、单批传 [0,N]，L254 括号残缺）。
+    //   by/m 非法（by <= 0 或 m <= 0）时商根本不存在 ⇒ 整段查询输出全 (-1,-1)，
+    //   并且**绝不执行那次除法**（除零是 UB，真机上会炸）。
+    if (a.by <= 0 || a.m <= 0) {   // 分母非法：整段 (-1,-1)，且**绝不做那次除法**
+        for (int64_t s = a.q0 * a.k; s < a.q1 * a.k; ++s) { a.o0[s] = -1; a.o1[s] = -1; }
+        return;
@@ -215,4 +216,7 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        // 批边界只前进：i 单调 ⇒ b 单调
-        while ((b + 1) < a.by && a.py[b + 1] <= i) {
-            ++b;
-        }
+        // [v224] 等分批号（**未钳**）：i、by 非负且 m > 0 ⇒ braw ∈ [0, by-1]
+        const int64_t braw = (i * a.by) / a.m;
+        // [v224] 钳到 [0, bx-1]：px[] 只允许用合法批号取，越界编号不许落到 px[] 之外。
+        //   braw < bx 时这行是恒等变换；它只在"编号越界"时生效（见下面的门控）。
+        int64_t b = braw;
+        if (b > a.bx - 1) { b = a.bx - 1; }
+        if (b < 0) { b = 0; }
@@ -228 +232,2 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        const int64_t yb = a.seg ? a.py[b] : 0;
+        // [v224] 至此 ptr_y 在 kernel 里**彻底不再被读取**：批号来自 i*by/m，剔除来自全局 j==i，
+        //   by 只剩"ptr_y 的元素个数 - 1"这一个作用（而且只作为等分的分母之一）。
@@ -232 +237,5 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-            if (b < a.bx) {
+            // [v224] 批数门控一字未动（v218 的 L238-244）：批号越界 ⇒ 池为空 ⇒ 整段 (-1,-1)。
+            //   判据必须用**未钳的 braw**：若改用钳位后的 b，则在 bx < by 时会把"越界批留空"
+            //   变成"越界批并到末批"，那是矩阵里 beyond='clamp_last' 的语义、不是本格
+            //   （S6 的 12 个用例里 case04 正好 bx=2/by=3，一钳就当场对不上参考）。
+            if (braw < a.bx) {
@@ -255 +264 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
```

**逐 hunk 说明**（15 个 hunk、5 类）：

| # | hunk | 内容 | 性质 |
|---|---|---|---|
| 1 | `@@ -12 +12,2 @@` | 文件头 C7（"`b` 是查询 `i` 在 `ptr_y` 里所属的批" → "`b = i*by/m` 等分批号；v218 是 `ptr_y` 二分"） | 注释 |
| 2 | `@@ -115,0 +117,2 @@` | `RadiusScanQuery` 头上加 2 行：**`xb` 现在只是环绕起点**，不再兼任剔除原点 | 注释 |
| 3 | `@@ -117 +120 @@` | 函数签名删掉 `int64_t yb`（改动 2 的连带结果，局部剔除原点不再存在） | **代码** |
| 4 | `@@ -132,0 +136,3 @@` | 环绕循环前加 3 行：剔除基准换成全局 `j == i`、仍受 `ignSame` 门控、只在 `px[b]==py[b]` 时与旧判据重合 | 注释 |
| 5 | `@@ -142 +148 @@` | 4 点展开第 1 点：`((j + 0) - xb) == (i - yb)` → `(j + 0) == i` | **代码（改动 ②）** |
| 6 | `@@ -150 +156 @@` | 4 点展开第 2 点：`((j + 1) - xb) == (i - yb)` → `(j + 1) == i` | **代码（改动 ②）** |
| 7 | `@@ -158 +164 @@` | 4 点展开第 3 点：`((j + 2) - xb) == (i - yb)` → `(j + 2) == i` | **代码（改动 ②）** |
| 8 | `@@ -166 +172 @@` | 4 点展开第 4 点：`((j + 3) - xb) == (i - yb)` → `(j + 3) == i` | **代码（改动 ②）** |
| 9 | `@@ -177 +183 @@` | 尾部标量循环：`(j - xb) == (i - yb)` → `j == i` | **代码（改动 ②）** |
| 10 | `@@ -196 +202,2 @@` | `RadiusRunRange` 头上加 2 行：批号不再二分+单调前进，改为每条查询直接算 `i*by/m` | 注释 |
| 11 | `@@ -199,14 +206,8 @@` | **删掉整段二分**（`int64_t b = 0;` … `b = lo;`，共 14 行），换成 6 行说明 + 早退 3 行（`if (a.by <= 0 \|\| a.m <= 0) {` / 一行 `for` 填 `(-1,-1)` / `return; }`） | **代码（改动 ①）** |
| 12 | `@@ -215,4 +216,7 @@` | `while ((b+1) < by && py[b+1] <= i) ++b;`（4 行）→ 2 行注释 + `const int64_t braw = (i*a.by)/a.m;` + 2 行注释 + 3 行钳位（`int64_t b = braw;` / `if (b > a.bx-1) b = a.bx-1;` / `if (b < 0) b = 0;`） | **代码（改动 ①）** |
| 13 | `@@ -228 +232,2 @@` | 删 `const int64_t yb = a.seg ? a.py[b] : 0;`，换成 2 行注释（`ptr_y` 在内核里彻底不再被读取） | **代码（删）+ 注释** |
| 14 | `@@ -232 +237,5 @@` | 池门控 `if (b < a.bx)` → **`if (braw < a.bx)`** + 4 行注释说明为什么必须用未钳的 `braw`（case04 `bx=2/by=3` 一钳就错） | **代码（改动 ①）** |
| 15 | `@@ -255 +264 @@` | 调用点去掉 `yb` 实参 | **代码** |

**最小性要点**：

* **改动 ①** 只落在 hunk 11/12/14（+ 注释 hunk 10/13）：删掉「二分 + 单调前进」的**批号来源**，
  换成一次 64 位整数除 + 钳位；`xb/xe/y0/y1/y2` 的读取、`seg` 的三段门控结构、调用点形状**全部保留**。
  `ptr_y` 因此不再被读（只有 `by = len(ptr_y) - 1` 还用它），这是"映射换成等分"的**必然结果**，不是额外改动。
* **改动 ②** 只落在 hunk 5–9（5 处同一条判据）+ 连带删除的 hunk 3/13/15（`yb` 形参/局部量/实参）。
  剔除**位置不变**（仍在命中计数之前、仍在 4 点展开与尾部循环里各判一次），
  **门控不变**（仍由 `ignSame` 决定要不要剔除），只有**坐标基准**从局部号换成全局号。
* 二者之外**没有任何**其他改动：`d2 <= r*r`、first-K、`row0`、`row1`、`(-1,-1)`、`goto`、两段环绕壳、
  `slot` 布局、`DD/FP16` 分支、`KernelRadius::Process()`、`__global__ radius()` 全部逐字相同（见上面的 diff：一个 hunk 都没有）。

---

## §3 校验和与字节数

`op_kernel/radius.cpp`：**md5 `6FFB7F8418176A720726F63E77FF565C`，16899 B，344 行**
（底座 `v218`：md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B，335 行）

| 文件 | md5 | 字节 | 相对 `v218` |
|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | 390 | 与 v218 逐字节相同 |
| `README.md` | `3C478C6942438C923034115991C73624` | 391 | 与 v218 逐字节相同 |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | 599 | 与 v218 逐字节相同 |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 | 与 v218 逐字节相同 |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 293 | 与 v218 逐字节相同 |
| `op_kernel/radius.cpp` | `6FFB7F8418176A720726F63E77FF565C` | 16899 | **已改**（v218：`B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B） |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 | 与 v218 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 | 与 v218 逐字节相同 |

其它体检（全部通过）：

* 4 个上传文件 **CRLF = 0**（`pack_gate` A6 通过，`pre_submit` S1 绿）；
  `op_host/CMakeLists.txt` **保留底座原本的 24 处 CRLF**——它不是"上传的 4 个源文件"之一，
  且"整包二进制复制"要求它逐字节不变（A6 只查那 4 个）。
* 编译面 **23.8 KB / 390 KB**（`pack_gate` A2）。
* 8 文件合计 **26034 B**（`pre_submit` S2 原文："8 文件齐备，合计 26034 B"）。
* 全部**新建**文件（含本 NOTES、`build/_v224_*` 脚本与日志）均为 **LF-only、UTF-8、无控制字符**（§4.5 末尾的体检输出）。

---

## §4 门禁与亲测输出（原文）

### §4.1 `pre_submit`（S1–S6 + `RESULT`）

命令（**必须带 `PYTHONIOENCODING=utf-8`**；不带时 `S4` 会因 PowerShell 默认 GBK 输出编码而**假 FAIL**，
不是包的问题）：

```
$env:PYTHONIOENCODING="utf-8"; python tools/pre_submit.py ops/radius/v224-wrapequal --base ops/radius/v218-wrapscan
```

**stdout 逐字**（退出码 0）：

<!-- v224:gate-begin -->
```
== 提交前门禁: ops/radius/v224-wrapequal (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 26034 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-equalbatch-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-equalbatch-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```
<!-- v224:gate-end -->

> **`S6` 与 `RESULT` 两行原文**：
> * `  OK   [S6] 实现语义 = wrap-equalbatch-global-scan`
> * `RESULT: PASS 可以提交`
>
> `S4`（本地字面参考分歧 64/519）与 `v218`/`v115` **一字不差**，是参考内置的"题面字面窗"假设造成的，
> 与本包无关；在 `S6` 逐元素全等时被豁免（原文见上）。

### §4.2 `cell_diff`（12/12 `mism=0`，唯一 0 差格）

```
$env:PYTHONIOENCODING="utf-8"; python tools/cell_diff.py --kernel ops/radius/v224-wrapequal/op_kernel/radius.cpp --strict-on-implemented --verbose
```

**逐用例（12 条全部 `mism=0`）**：

```
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=suffix-none-global-scan            mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=suffix-global-global-scan          mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5  best=wrap-attrlocal-global-scan         mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=wrap-attrlocal-global-scan         mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=suffix-global-global-scan          mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=suffix-equalbatch-globalj          mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1  best=full-none-global-scan              mism=0
```

**语义格比对（全 12 用例错元素总数，升序）前 6 名**：

```
  wrap-equalbatch-global-scan                     0
  wrap-attrlocal-global-scan                     34
  suffix-attr-global-scan                        45
  wrap-attrlocal-global-scanidx                  72
  suffix-equalbatch-globalj                      73
  suffix-attrlocal-global-scan                   76
```

`strict-on-implemented` 的原文结论行：`实现语义 = wrap-equalbatch-global-scan`，
且它是**唯一** `0` 差格（第 2 名 `wrap-attrlocal-global-scan` 就已经 34 个错元素）。

> 注意：逐用例的 `best=` 列会显示别的格也 `mism=0`（如 case02 显示 `suffix-none-global-scan`）。
> 那是因为这些用例的 `ptr_y` 恰好是**等分边界**（`gen_case` 默认 `_equal_counts`），
> 等分映射与旧 `ptr_y` 映射给出**同一个批号**，于是"窗不同但起点相同"的格在这些用例上重合。
> 12 条聚合后只有 `wrap-equalbatch-global-scan` 一条线全绿 —— 这正是 §1.7 (3) 第 2 条说的"不可见输入"。

### §4.3 A/B/C 三组亲测（真 kernel，**私有 BUILD 目录**）

> **为什么必须私有目录**：`tools/radius_hostsim.py` 把 `BUILD` 硬编码成 `<repo>/build`，
> 于是 `build/radius_io.exe` 是**全仓共享**的一个文件；多 agent 并发时它会互相覆盖，
> 症状恰恰是"结果和基线一模一样"（纪律 8.3 最危险的读数）。
> 本组测试用 `build/_v224_hostsim.py` 在 import 之后把 `hs.BUILD` 改到
> `build/_v224_io_v218` / `build/_v224_io_v224`：A/B/C 的两次编译分别落在
> `build/_v224_io_v218/radius_io.exe`（03:17:45）与 `build/_v224_io_v224/radius_io.exe`（03:17:46），
> **没有读写共享的 `build/radius_io.exe`**。共享那个文件只会被门禁自己
> （`pre_submit.py` → `radius_hostsim.py`，`BUILD` 硬编码为 `build/`）重写，与本组无关。

```
$env:PYTHONIOENCODING="utf-8"; python build/_v224_abc.py
```

**stdout 逐字**：

```
==============================================================================
[v224] A/B/C 亲测 —— kernel 私有 BUILD：D:\cann_gcc_2026_mfg\build\_v224_io_v218 / D:\cann_gcc_2026_mfg\build\_v224_io_v224
kernel v218 md5 = B2B1D4F8AA337BFDFD45E0F6627F824A  v224 md5 = 6FFB7F8418176A720726F63E77FF565C
==============================================================================
两个 IO exe 就绪（各自私有目录，共享 build/radius_io.exe 未被触碰）

------------------------------------------------------------------------------
A（单批等价）：bx=by=1 ⇒ ptr_x=[0,n], ptr_y=[0,m]；两种映射都恒为 b=0，
   局部剔除 (j-px[0])==(i-py[0]) ⟺ (j-0)==(i-0) ⟺ 全局剔除 j==i
  A1 n=60  m=20  d=2 k=8  r=1.0  ign=False bytes=726   same=True
  A2 n=40  m=40  d=3 k=8  r=1.0  ign=True  bytes=1539  same=True
  A3 n=32  m=32  d=2 k=4  r=0.6  ign=True  bytes=616   same=True
  A4 n=7   m=1   d=2 k=1  r=10.0 ign=False bytes=8     same=True
  A5 n=100 m=8   d=2 k=3  r=1.2  ign=False bytes=101   same=True
  ⇒ A 组全部 same=True ? True

------------------------------------------------------------------------------
B（映射分支跑到）：bx=2, by=2, ptr_x=[0,40,80], ignore_same=False（剔除门控关）
  B1 ptr_x=[0, 40, 80] ptr_y=[0, 1, 10] ⇒ 两包输出 same=False
      i : b_v218(xf=px[b]) | b_v224(xf=px[b])
       1: b=1 (xf=40) | b=0 (xf=0)   <== 起点不同
       2: b=1 (xf=40) | b=0 (xf=0)   <== 起点不同
       3: b=1 (xf=40) | b=0 (xf=0)   <== 起点不同
       4: b=1 (xf=40) | b=0 (xf=0)   <== 起点不同
      逐槽差异：共 16 个槽（row0,row1 任一不同）
        i=1  slot=0   v218=(1,40)  v224=(1,0)
        i=1  slot=1   v218=(1,41)  v224=(1,1)
        i=1  slot=2   v218=(1,42)  v224=(1,2)
        i=1  slot=3   v218=(1,43)  v224=(1,3)
        i=2  slot=0   v218=(2,40)  v224=(2,0)
        i=2  slot=1   v218=(2,41)  v224=(2,1)
        i=2  slot=2   v218=(2,42)  v224=(2,2)
        i=2  slot=3   v218=(2,43)  v224=(2,3)
        i=3  slot=0   v218=(3,40)  v224=(3,0)
        i=3  slot=1   v218=(3,41)  v224=(3,1)
        i=3  slot=2   v218=(3,42)  v224=(3,2)
        i=3  slot=3   v218=(3,43)  v224=(3,3)
        …… 其余 4 个槽同形（省略）
  B2 ptr_x=[0, 40, 80] ptr_y=[0, 9, 10] ⇒ 两包输出 same=False
      i : b_v218(xf=px[b]) | b_v224(xf=px[b])
       5: b=0 (xf=0) | b=1 (xf=40)   <== 起点不同
       6: b=0 (xf=0) | b=1 (xf=40)   <== 起点不同
       7: b=0 (xf=0) | b=1 (xf=40)   <== 起点不同
       8: b=0 (xf=0) | b=1 (xf=40)   <== 起点不同
      逐槽差异：共 16 个槽（row0,row1 任一不同）
        i=5  slot=0   v218=(5,0)  v224=(5,40)
        i=5  slot=1   v218=(5,1)  v224=(5,41)
        i=5  slot=2   v218=(5,2)  v224=(5,42)
        i=5  slot=3   v218=(5,3)  v224=(5,43)
        i=6  slot=0   v218=(6,0)  v224=(6,40)
        i=6  slot=1   v218=(6,1)  v224=(6,41)
        i=6  slot=2   v218=(6,2)  v224=(6,42)
        i=6  slot=3   v218=(6,3)  v224=(6,43)
        i=7  slot=0   v218=(7,0)  v224=(7,40)
        i=7  slot=1   v218=(7,1)  v224=(7,41)
        i=7  slot=2   v218=(7,2)  v224=(7,42)
        i=7  slot=3   v218=(7,3)  v224=(7,43)
        …… 其余 4 个槽同形（省略）

------------------------------------------------------------------------------
C（剔除分支跑到）：bx=by=3, n=m=48, y=x（每点都命中）, k=4, r=10
  C1 ptr_x=[0, 20, 44, 48] ptr_y=[0, 16, 32, 48]
     py 映射 == 等分映射 ? True（48 条查询逐条相等）
     两包输出 same=False
     两种剔除各自剔除的 j（query → 被剔的 j）：
       i=0  b=0: 全局剔 j=0 （在 pool 里：yes）  局部剔 j=0 （=i-py[b]+px[b]）
       i=16 b=1: 全局剔 j=16（在 pool 里：yes）  局部剔 j=20（=i-py[b]+px[b]）
       i=32 b=2: 全局剔 j=32（在 pool 里：yes）  局部剔 j=44（=i-py[b]+px[b]）
     逐槽差异：共 40 个槽
       i=16 slot=0   v218(局部剔)=(16,21)  v224(全局剔)=(16,20)
       i=16 slot=1   v218(局部剔)=(16,22)  v224(全局剔)=(16,21)
       i=16 slot=2   v218(局部剔)=(16,23)  v224(全局剔)=(16,22)
       i=16 slot=3   v218(局部剔)=(16,24)  v224(全局剔)=(16,23)
       i=17 slot=1   v218(局部剔)=(17,22)  v224(全局剔)=(17,21)
       i=17 slot=2   v218(局部剔)=(17,23)  v224(全局剔)=(17,22)
       i=17 slot=3   v218(局部剔)=(17,24)  v224(全局剔)=(17,23)
       i=18 slot=2   v218(局部剔)=(18,23)  v224(全局剔)=(18,22)
       i=18 slot=3   v218(局部剔)=(18,24)  v224(全局剔)=(18,23)
       i=19 slot=3   v218(局部剔)=(19,24)  v224(全局剔)=(19,23)
       i=20 slot=0   v218(局部剔)=(20,20)  v224(全局剔)=(20,21)
       i=20 slot=1   v218(局部剔)=(20,21)  v224(全局剔)=(20,22)
       i=20 slot=2   v218(局部剔)=(20,22)  v224(全局剔)=(20,23)
       i=20 slot=3   v218(局部剔)=(20,23)  v224(全局剔)=(20,24)
       i=21 slot=1   v218(局部剔)=(21,21)  v224(全局剔)=(21,22)
       i=21 slot=2   v218(局部剔)=(21,22)  v224(全局剔)=(21,23)
       …… 其余 24 个槽同形（省略）
  C2 ptr_x=[0, 16, 32, 48] ptr_y=[0, 16, 32, 48]
     py 映射 == 等分映射 ? True（48 条查询逐条相等）
     两包输出 same=True
     ⇒ ptr_x == ptr_y ⇒ 局部剔除 (j-px[b])==(i-py[b]) 与全局 j==i 逐位重合

==============================================================================
结论：A 5/5 same=True；B1/B2 same=False 且起点列在 px[0] ↔ px[1] 之间摆动；
      C1 same=False（全局剔 j=i vs 局部剔 j=i+Δ）；C2 same=True。
==============================================================================
```

三组的读法：

* **A（单批等价，5 条）**：`bx=by=1` ⇒ `ptr_x=[0,n]`、`ptr_y=[0,m]`；等分映射恒 `b=0`，
  局部剔除 `(j-0)==(i-0)` ⟺ 全局 `j==i` ⇒ **两处改动同时退化**，`same=True 5/5`
  （含 `d=3`、`ign=True`、`m=1`、`n=100/m=8` 等形状）。这就是"改动在单批上完全不可见"的**真 kernel** 证据。
* **B（映射分支跑到，2 条）**：`bx=2, by=2, ptr_x=[0,40,80]`，`ignore_same=False`（**把剔除门控关掉 ⇒ 唯一变量是映射**）。
  * B1 `ptr_y=[0,1,10]`（批大小 1/9）⇒ `same=False`；`i=1..4` 上 v218 的 `xf=px[1]=40`、v224 的 `xf=px[0]=0`。
  * B2 `ptr_y=[0,9,10]`（批大小 9/1）⇒ `same=False`；`i=5..8` 上 v218 的 `xf=px[0]=0`、**v224 的 `xf=px[1]=40`**
    （这正是题面/xf 换批后的典型读数：同一条查询，起点从 `px[0]` 摆到 `px[1]`）。
  * 逐槽差异各 16 个槽，样例：B1 `i=1 slot=0`：v218 `(1,40)` vs v224 `(1,0)`；
    B2 `i=5 slot=0`：v218 `(5,0)` vs v224 `(5,40)`。
* **C（剔除分支跑到，2 条）**：`bx=by=3, n=m=48, y=x`（每点都命中）、`k=4`、`r=10`。
  * **C1** `ptr_x=[0,20,44,48]`、`ptr_y=[0,16,32,48]`，且**刻意让"`py` 映射"与"等分映射"逐条相等**
    （脚本里断言 `py 映射 == 等分映射 ? True`）⇒ **两包之间唯一的变量就是剔除基准**。
    `same=False`：`i=16 slot=0` v218 `(16,21)` vs v224 `(16,20)`；`i=20 slot=0` v218 `(20,20)`
    （**把自己配给了自己**）vs v224 `(20,21)`。共 40 个槽不同。
  * **C2** `ptr_x == ptr_y == [0,16,32,48]` ⇒ `same=True`：`px[b]==py[b]` 时局部判据与全局判据**逐位重合**。

### §4.4 退化 shape 亲测（`by<=0` / `m<=0` 早退 + 越界写哨兵）

> IO 用例文件格式**不允许** `by=0`（`ptr_y` 至少 2 个元素）也不允许 `m=0`（`y` 至少 1 行），
> 所以 §4.1–§4.3 与 `cell_diff` 都**进不到**这条分支。这里按 hostsim 的写法直接构造
> `RadiusCoreArgs` 调 `RadiusRunRange`，用"整数除零在 x86 上直接 SIGFPE ⇒ 进程 rc≠0"
> 代替本机缺失的 UBSan（MinGW 无 `libasan`/`libubsan`，`ld: cannot find -lasan`），
> 用输出缓冲两端各 64 个 `424242` 哨兵抓越界写。

```
$env:PYTHONIOENCODING="utf-8"; python build/_v224_edge.py
```

**stdout 逐字**：

```
==============================================================================
[v218] D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp
kernel md5 = B2B1D4F8AA337BFDFD45E0F6627F824A
compile: g++ -std=c++14 -O1 -Wall -Wextra   rc=0
run rc=0
==== kernel = v218 ====
-- 1) by <= 0：商无处可映射 --
  by=0                 m=5  k=4  bx=2  by=0  n=10 q=[0,5) E=20  填充=20  空=0   未写=0   半空=0  期望(20,0,0) OK
  by=-1                m=5  k=4  bx=2  by=-1 n=10 q=[0,5) E=20  填充=20  空=0   未写=0   半空=0  期望(20,0,0) OK
-- 2) m <= 0：没有查询 --
  m=0                  m=0  k=4  bx=2  by=2  n=10 q=[0,0) E=0   填充=0   空=0   未写=0   半空=0  期望(0,0,0) OK
  m=0 强制区间[0,1) m=0  k=4  bx=2  by=2  n=10 q=[0,1) E=4   填充=4   空=0   未写=0   半空=0  期望(4,0,0) OK
-- 3) 空区间 / k=0：什么都不该写 --
  q0==q1               m=4  k=4  bx=2  by=2  n=10 q=[2,2) E=16  填充=0   空=0   未写=16  半空=0  期望(0,0,16) OK
  k=0                  m=4  k=0  bx=2  by=2  n=10 q=[0,4) E=0   填充=0   空=0   未写=0   半空=0  期望(0,0,0) OK
-- 4) bx 越界 / 正常路径对照 --
  bx=0 seg=1           m=4  k=4  bx=0  by=2  n=10 q=[0,4) E=16  填充=0   空=16  未写=0   半空=0  期望(0,16,0) OK
  bx=1 by=2 seg=1      m=10 k=4  bx=1  by=2  n=10 q=[0,10) E=40  填充=20  空=20  未写=0   半空=0  期望(20,20,0) OK
  bx=1 by=1 seg=0      m=3  k=4  bx=1  by=1  n=6  q=[0,3) E=12  填充=12  空=0   未写=0   半空=0  期望(12,0,0) OK
  bx=2 by=2 seg=1      m=20 k=4  bx=2  by=2  n=10 q=[0,20) E=80  填充=80  空=0   未写=0   半空=0  期望(80,0,0) OK
EDGE RESULT: PASS

==============================================================================
[v224] D:\cann_gcc_2026_mfg\ops\radius\v224-wrapequal\op_kernel\radius.cpp
kernel md5 = 6FFB7F8418176A720726F63E77FF565C
compile: g++ -std=c++14 -O1 -Wall -Wextra   rc=0
run rc=0
==== kernel = v224 ====
-- 1) by <= 0：商无处可映射 --
  by=0                 m=5  k=4  bx=2  by=0  n=10 q=[0,5) E=20  填充=0   空=20  未写=0   半空=0  期望(0,20,0) OK
  by=-1                m=5  k=4  bx=2  by=-1 n=10 q=[0,5) E=20  填充=0   空=20  未写=0   半空=0  期望(0,20,0) OK
-- 2) m <= 0：没有查询 --
  m=0                  m=0  k=4  bx=2  by=2  n=10 q=[0,0) E=0   填充=0   空=0   未写=0   半空=0  期望(0,0,0) OK
  m=0 强制区间[0,1) m=0  k=4  bx=2  by=2  n=10 q=[0,1) E=4   填充=0   空=4   未写=0   半空=0  期望(0,4,0) OK
-- 3) 空区间 / k=0：什么都不该写 --
  q0==q1               m=4  k=4  bx=2  by=2  n=10 q=[2,2) E=16  填充=0   空=0   未写=16  半空=0  期望(0,0,16) OK
  k=0                  m=4  k=0  bx=2  by=2  n=10 q=[0,4) E=0   填充=0   空=0   未写=0   半空=0  期望(0,0,0) OK
-- 4) bx 越界 / 正常路径对照 --
  bx=0 seg=1           m=4  k=4  bx=0  by=2  n=10 q=[0,4) E=16  填充=0   空=16  未写=0   半空=0  期望(0,16,0) OK
  bx=1 by=2 seg=1      m=10 k=4  bx=1  by=2  n=10 q=[0,10) E=40  填充=20  空=20  未写=0   半空=0  期望(20,20,0) OK
  bx=1 by=1 seg=0      m=3  k=4  bx=1  by=1  n=6  q=[0,3) E=12  填充=12  空=0   未写=0   半空=0  期望(12,0,0) OK
  bx=2 by=2 seg=1      m=20 k=4  bx=2  by=2  n=10 q=[0,20) E=80  填充=80  空=0   未写=0   半空=0  期望(80,0,0) OK
EDGE RESULT: PASS

注：本机 MinGW 无 libasan/libubsan（ld: cannot find -lasan / -lubsan），
    故 UB 证据改用两条：① 整数除零在 x86 上直接 SIGFPE ⇒ rc≠0；
    ② 输出缓冲两端各 64 个 424242 哨兵抓越界写。
```

要点：

* `by=0` / `by=-1`：v224 **20 槽全空**；v218 把非法 `by` 当成 `b=0` 照扫（填 20 槽）⇒ 这是**刻意差异**。
* `m=0 强制区间[0,1)`：这是**负向探针**——若早退守卫被删，`(i*by)/m` 就会真的除以 `0` ⇒ SIGFPE ⇒ rc≠0。
  实测 **rc=0 且 4 槽全 `(-1,-1)`** ⇒ 除法**没有执行**。
* `bx=0, seg=1`：v224 走 `braw < bx` 为假 ⇒ 池空、16 槽全 `(-1,-1)`，**没有读 `px[-1]`**（哨兵未被改）。
* `bx=1, by=2, seg=1`：两包**都是 20 填 / 20 空** ⇒ `seg` 门控确实**一字未动**。
* `q0==q1` / `k=0`：一槽未写（保持哨兵 `777`）。
* 正常对照（`bx=1/by=1/seg=0` 12 槽、`bx=2/by=2/seg=1` 80 槽）**全填满** ⇒ 探针不是"恒返回空"。

---

## §4.5 最小性与残余风险

**① 改动的体量**

| 指标 | 值 |
|---|---|
| 变更文件 | **1 个**（`op_kernel/radius.cpp`）；另外 7 个上传文件 **逐字节相同**（§3 表） |
| hunk | **15 个**（其中真正改代码的 **5 类**：签名 `yb`、5 处剔除式、二分→等分、`braw` 门控、调用点） |
| 行数 | **+38 / −29**（纯代码 **+15 / −25**；其余是注释） |
| 字节 | 15040 → 16899（**+1859 B**，编译面 +1.8 KB，远低于 390 KB 悬崖） |

**② 为什么其它 7 个文件必须逐字节不动**
`op_host/radius.cpp` 决定 tiling 字段（`bx/by/m/k/r2/ignSame`）、`block_dim = min(AIV, m)`、
`workspace = 0`；两个头文件决定 tiling key；两个 `CMakeLists.txt` + `README.md` 决定算子注册。
本包是**纯 kernel 语义**实验，host 一行都不该改（否则"映射/剔除"这两件事就不再是唯一变量）。
`README.md` 仍是底座原文（描述的是算子契约、不是版本语义），**不改**，避免上传面出现版本叙述。

**③ 残余风险（如实登记）**

1. **`bx == 1 且 by > 1` 形状**：`seg = (bx>1)` 关 ⇒ kernel 全量扫、每条查询都有结果；
   参考格 `beyond='empty'` 会让 `braw >= bx` 的查询整段空。**按要求没有改 `seg` 门控**，
   12 条 S6 用例里也没有这种形状 ⇒ 不影响 12/12，但这是**已知的、未规避的**偏差（§1.7 (6)）。
2. **钳位 vs 门控**（§1.7 (5)）：目标格要"越界留空"，钳位只作取值安全网。
   若 lead 认为钳位应**同时**决定池归属，那要改语义格定义（变成 `beyond='clamp_last'`），
   届时本 kernel 会在 case04 上当场失配（本次实测 `beyond-clamp-last` 在 12 条用例上共 198 个错元素）。
3. **`S4` 64/519**：与底座一字不差，属参考内置的"题面字面窗"假设；`S6` 全等时被豁免。
4. **本地证据的边界**：`cell_diff`/`hostsim` 走的是 `--io-*` 链路并显式置 `RADIUS_SEG=1`、`RADIUS_BXMODE=1`
   （避免 `a.seg` 死代码陷阱，纪律 8.5）；`_v224_edge.py` 是自己构造 `RadiusCoreArgs` 的旁路探针，
   **两条不是同一条链路**，读数分别只支持各自覆盖的分支。
   另外 `pre_submit` / `cell_diff` 这两条共享仪器自己会写 `build/radius_io.exe` 与
   `build/cell_diff/case%02d.txt`（固定路径、无内容签名）⇒ 若同一时刻别的 agent 也在跑，
   读数可能串味（纪律 8.3）；本文所有读数都是**串行、单进程**跑出来的，且 A/B/C 用私有 BUILD 目录隔离。
5. **未提交、未跑判题机**：本包没有任何 sid / 用例读数；`§5` 按交付要求**不写**（本地-only 文档）。
6. **不是单变量**：见页面顶部 ⚠️。若要归因，需要另做 `v224-map`（只改映射）与 `v224-excl`（只改剔除）
   两个派生包 —— **本次未做**（超出授权范围）。

**④ 文件体检（全部生成物 LF-only、无控制字符）**

（`build/_v224_11_check.py` 逐个文件数 `CRLF` / 裸 `CR` / 控制字符，并验 UTF-8；
逐文件明细在 `build/_v224_11_check.log`，这里只贴结论两行）

```
检查文件数 = 36（其中白名单 1：底座原样 CRLF）；CRLF>0 / 裸 CR>0 / 控制字符>0 / 非 UTF-8 的**非白名单**文件数 = 0
LF-ONLY RESULT: PASS
```

---

## §5 提交读数（2026-11-18 05:32:48，真机判题）

| 项 | 值 |
|---|---|
| sid | `6afcc8026bd0f9be37694f14` |
| 用例 1 | **Pass `54.901 µs`**（tbest 9.163 µs ⇒ 约 6.0×，本夜最慢的一炮） |
| 用例 2 | **WA `precision = 0.29375`（`94/160`）`14.190 µs`** |
| 用例 3–8 | `Skipped`（索引类输出只有 `precision == 1.0` 算 Pass） |
| 结论 | **等分落批 `b = i·by/m` 没有被判题机采用**：读数 `0.29375` 是本夜环绕族的最低值，落在 `v218`（`0.7125`）与 `v169`（`0.50625`）之下。 |

### 5.1 这一炮的语义位置（必须一起读，否则会误读归因）

本包相对 `v218` **不是严格单变量**：它同时带了 `v230` 的"剔除改全局号 `j == i`"（`v224` 是在 `v230` 之后造的底座）。
但那一维在判题用例上**近乎死代码**：

- `v169`（全局号剔除关着）与 `v185`（全局号剔除开着）在用例 2 上只差 `0.006`；
- ⇒ 自配对 `x[i] ↔ y[i]` 在用例 2 上几乎不落在半径内 ⇒ 剔除判据换不换都读不出差别。

因此本炮的实际自变量仍是**一条**：查询 → x 批的映射规则（`searchsorted(ptr_y, i) - 1` → `i·by/m`）。
读数 `0.29375` 只能得出结论"**判题机不是等分落批**"，它与"落批用 `ptr_y`"或"落批用 `ptr_x`"都相容
（`v226` 的 `pxbatch` 读 `0.40625`，本夜的三条落批规则中 `ptr_y` 一族读数最高）。

### 5.2 读数口径警告

按 `build/overnight/VOID_1118.md`（§2 有算术证明）：用例 2 每次提交的 golden 数据/形状不同
（`v218` 与 `v219/v221/v222` 在同一填充集合下互相矛盾，只有"换数据"能自洽），
因此 **`0.7125 > 0.29375` 这个方向不许当"`ptr_y` 比等分更正确"的证据**；本炮唯一可判决的读数是"它不是 `1.0`"。
下列两条是与 `E` 无关的硬界（只在本炮"我方填满"前提下成立，见 VOID §1）：`p ≤ f_g ≤ 1`、`p ≥ f_g/2 = 0.4969`。
本炮读出 `0.29375 < 0.4969` ⇒ 本炮在判题机上**没有填满槽位**（或 §1 的计分模型不成立）
⇒ 这条读数又一次落进 `VOID_1118.md` §2 那张矛盾表，**不参与语义排序**。
