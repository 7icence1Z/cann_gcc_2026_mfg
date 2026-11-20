# v218-wrapscan —— 环绕扫描（wrap-around scan）

> 📌 **时效声明（2026-11-18 14:1x 加；正文一字未改）**
> 本文是 **`v218-wrapscan` 的完整设计说明（11-18 11:1x 从包内继承）** 的快照，**不是现状**。
> 现状只看三处：[`AGENTS.md`](AGENTS.md) 顶部 🟢 块 · [`build/anchor/ANCHOR_REPORT.md`](build/anchor/ANCHOR_REPORT.md) §13–§15 · [`build/shotlog.tsv`](build/shotlog.tsv)。
> 本文**仍然有效**的部分：整份有效 —— `v218` 的语义就是现在台账里那一发（用例 2 = `0.7125`）。
> 全量文档索引（哪些活的、哪些只是历史）：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)。

**底座**：`ops/radius/v115-suffixlocal`（8 文件整包二进制复制；只有 `op_kernel/radius.cpp` 一个文件被改）
**唯一变量**：扫描窗口 —— 从"后缀 `[xb, n)`"改成"**从 `xb` 起环绕一圈**"。

---

## §1 设计

**一句话语义**：一条查询的扫描序 = `xb, xb+1, …, n-1, 0, 1, …, xb-1`（即先扫 `[xb, n)`、再扫 `[0, xb)`），
两段**共用一个命中计数 `cnt` 与同一个上限 `K`**，按这个顺序取**前 K** 个命中；于是候选池 = 全部 `n` 个点，
而顺序从 `xb` 起。等价写法是 `for t in 0..n-1: j = xb + t; if (j >= n) j -= n;`——本实现用两段循环代替取模，
逐位等价，且原始全局号 `j` 一路不被改写（`row1 = j` 因此天然是全局号）。

**相对底座改了什么（只有扫描窗口）**：

| | 底座 v115 | 本包 v218 |
|---|---|---|
| 第一段 | `[xb, xe)`（`seg` 开时 `xe = n`） | `[xb, xe)`（不变） |
| 第二段 | 无 | `[0, xb)`，**接在第一段之后** |
| 池 | `xb..n-1`（后缀） | `0..n-1`（**全部点**，覆盖拉满） |
| 命中计数 | `cnt` 从 0 起，满 `k` 即停 | `cnt` **跨两段连续**，满 `k` 即停 |

**为什么"第一段收满就不进第二段、没满就在第二段补"是同一件事**：
外层 `for (int64_t pass = 0; pass < 2 && cnt < k; ++pass)` 的循环条件里带 `cnt < k`——
`cnt` 是两段共用的同一个变量、`k` 是同一个上限，所以"第一段收满 `K`"会让第二段**整段不执行**，
而"第一段没收满"会让第二段接着用**同一个 `cnt`** 往上补、补满立刻 `goto radius_done`。
这就是题面"按扫描序取前 K"在窗口上的实现，两段之间不清零、不重置、不重复计数。

**退化与安全性（谁都不受伤）**：

* `xb == 0`（`seg == false`，或 `b >= bx`）⇒ 第二段长度 0 ⇒ 空转 ⇒ **与底座逐位相同**。
  这正是要求 4 的退化情形（`seg == false` ⇒ `xb = 0` ⇒ 第二段长度 0 ⇒ 不需要任何特判）。
* `b >= bx`（`xe == 0`）⇒ 两段都空 ⇒ 仍然与底座逐位相同（`k` 个槽全 `(-1,-1)`）。
* `xb == 0` 时"第一段 = `[0, n)` 全量扫 + 第二段空"= `v169-fullscan` 的语义（见 §2 末的只读论证）；
  用例 1 实测 `bx₁ = by₁ = 1`、题面 L267/L268 又钉死单批 `ptr_x = [0, N]` ⇒ `px[0] = 0` ⇒ `xb = 0`
  ⇒ **用例 1 上本包与 `v169-fullscan`（已 Pass）逐位相同**。

**自剔除保持原样、并按单变量原则记录其后果**：
自剔除仍是字面式 `(j - xb) == (i - yb)`（**一个字都没改**）。第二段里 `j - xb < 0` 而 `i - yb >= 0`，
这条等式在第二段**永不成立** ⇒ 环绕补进来的点不做自剔除。
这是"只改扫描窗口"这一个变量的**忠实后果**，在此记录，**不"顺手修正"**（否则就同时改了两个变量，读数不可归因）。

**一个字都没动的**：`row0 = i`、`row1 = j`（全局号）、`d2 <= r*r`、`K` 的取值、槽布局 `slot = i*k`、
`(-1,-1)` 填充、4 点展开、tiling、host、`seg` 的判据 `(td.bx > 1u)`。

---

## §2 与底座 `v115-suffixlocal` 的差异

`git diff --no-index --unified=0 ops/radius/v115-suffixlocal/op_kernel/radius.cpp ops/radius/v218-wrapscan/op_kernel/radius.cpp`
（逐字，stdout 原文；git 那条 "LF will be replaced by CRLF" 是 PowerShell 的 stderr 格式化噪声，不属于 diff）：

```
diff --git a/ops/radius/v115-suffixlocal/op_kernel/radius.cpp b/ops/radius/v218-wrapscan/op_kernel/radius.cpp
index aca6353..592b9b0 100644
--- a/ops/radius/v115-suffixlocal/op_kernel/radius.cpp
+++ b/ops/radius/v218-wrapscan/op_kernel/radius.cpp
@@ -114 +114,2 @@ __aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, f
-// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
+// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
+// 剩下的槽位填 (-1,-1)。
@@ -125,0 +127,8 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
+        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。
+        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；
+        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是
+        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。
+        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。
+        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。
+        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
+            const int64_t jend = (pass == 0) ? xe : xb;
@@ -127 +136 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-        for (; j + 4 <= xe; j += 4) {
+        for (; j + 4 <= jend; j += 4) {
@@ -165 +174 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
-        for (; j < xe; ++j) {
+        for (; j < jend; ++j) {
@@ -175,0 +185,2 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
+            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）
+        }
```

**共 5 个 hunk**，其中真正改代码的只有 3 类：

| # | hunk | 内容 | 性质 |
|---|---|---|---|
| 1 | `@@ -114 +114,2 @@` | 函数头注释改写（"从 xb 扫到 xe" → "从 xb 起环绕扫一圈"） | 注释 |
| 2 | `@@ -125,0 +127,8 @@` | 插入 6 行说明 + `for (pass …; cnt < k; …)` + `const int64_t jend = (pass == 0) ? xe : xb;` | **代码** |
| 3 | `@@ -127 +136 @@` | 4 点展开循环界 `xe` → `jend` | **代码** |
| 4 | `@@ -165 +174 @@` | 尾部循环界 `xe` → `jend` | **代码** |
| 5 | `@@ -175,0 +185,2 @@` | 插入第二段起点 `j = 0;` + 外层"两段"壳的收尾大括号 | **代码** |

即：**循环体内部（4 点展开的 4 个 `if`、自剔除式、`goto radius_done`、尾部循环体）一行未动**，
只在它外面套了一层"两段"的壳（`jend` 决定每一段的右端点，段与段之间 `j = 0`）。

### 与 `v169-fullscan` 的只读等价性论证（`bx == 1` 时**逐位相同**，未跑 diff，纯读码）

已核实：`ops/radius/v169-fullscan/op_kernel/radius.cpp` 与底座 `v115` 相对
`git diff --no-index --unified=0` **只有 1 个 hunk**（`@@ -275 +275,7 @@`），即
`-        args_.seg = (td.bx > 1u);` 被换成若干注释行 + `+        args_.seg = false;`——**没有任何别的实质差异**
（`row0/row1`、自剔除式、`d2 <= r*r`、`K`、槽布局、4 点展开、补 `(-1,-1)` 全部逐字相同）。

于是当 `bx == 1` 时：

* `seg = (bx > 1) = false` ⇒ `xb = 0`、`xe = n`（两个包都一样，`v169` 是恒 `false`、本包是 `false`）；
* 本包 pass 0 = `[xb, xe) = [0, n)` = **`v169` 的整段扫描**；pass 1 = `[0, xb) = [0, 0)` = **空**；
  且 `pass = 0` 结束时若 `cnt == k` 则循环条件 `cnt < k` 直接跳出、根本不会进入 pass 1；
* 剩余逻辑（`row0 = i`、`row1 = j`、`(j - xb) == (i - yb)`、`d2 <= r*r`、`goto radius_done`、补 `(-1,-1)`）
  与 `v169` 逐字相同。

⇒ **`bx == 1` 时本包与 `v169-fullscan` 是同一段代码执行同一件事，逐位相同**。
`bx == 1` 之外（`bx > 1` 且 `b >= 1`）本包才会真的多扫一段 `[0, xb)`。
用例 1 实测 `bx₁ = by₁ = 1`（`v215-bxby` 读 `matched = 65`）⇒ 用例 1 上这条等价链是闭合的。

---

## §3 校验和与字节数

`op_kernel/radius.cpp`：**md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B，335 行**
（底座 `v115`：md5 `3D62A5844B0E1975D031AA4F318650DD`，14117 B，324 行）

| 文件 | md5 | 字节 | 相对底座 |
|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | 390 | 与底座一致（逐字节相同） |
| `README.md` | `3C478C6942438C923034115991C73624` | 391 | 与底座一致（逐字节相同） |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | 599 | 与底座一致（逐字节相同） |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 | 与底座一致（逐字节相同） |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 293 | 与底座一致（逐字节相同） |
| `op_kernel/radius.cpp` | `B2B1D4F8AA337BFDFD45E0F6627F824A` | 15040 | **已改** |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 | 与底座一致（逐字节相同） |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 | 与底座一致（逐字节相同） |

其它体检（全部通过）：

* 4 个上传文件 **CRLF = 0**（A6 通过）；`op_host/CMakeLists.txt` 保留底座原本的 24 处 CRLF——
  它不是上传文件、且"整包二进制复制"要求它逐字节不变（A6 只查 4 个上传文件）。
* 编译面 22.0 KB / 390 KB（`pack_gate` A2）。
* 8 文件合计 24175 B（`pre_submit` S2）。

---

## §4 门禁输出（原文）

命令（仓库根 `D:\cann_gcc_2026_mfg`，无 `--dir`）：

```
python tools/pre_submit.py ops/radius/v218-wrapscan --base ops/radius/v115-suffixlocal
```

**stdout 逐字**（末尾 `RESULT: FAIL 不许提交`，退出码 1）：

```
== 提交前门禁: ops/radius/v218-wrapscan (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24175 B
  OK   [S3] 相对 v115-suffixlocal 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因
  suffix-none-local-dist                        804
  suffix-global-global-dist                     811
  suffix-global-local-dist                      816
  suffix-local-global-dist                      817
  closed-none-global-dist                       817
  suffix-local-local-dist                       819
  closed-none-local-dist                        825
  closed-global-global-dist                     827
  closed-local-global-dist                      834
  closed-global-local-dist                      835
  closed-local-local-dist                       840

没有任何一格逐元素全等；最接近的是 suffix-attrlocal-global-scan（错 42 个元素）
⇒ 这颗 kernel 实现的语义不在矩阵内，或实现有 bug。
  FAIL [S4] contract 语义要求全绿，本地字面参考实际 64/519 不一致
ign=1 fp16=0 N=40 M=13 B=2
CASE multi D=3 K=4 r=1 ign=0 fp16=1 N=19 M=12 B=1
CASE multi D=3 K=4 r=1 ign=1 fp16=0 N=23 M=1 B=2
CASE multi D=3 K=4 r=1 ign=0 fp16=0 N=74 M=21 B=4
CASE multi D=3 K=4 r=1 ign=1 fp16=1 N=12 M=13 B=1
CASE multi D=3 K=4 r=1 ign=0 fp16=0 N=22 M=10 B=3
CASE multi D=3 K=4 r=1 ign=1 fp16=0 N=19 M=16 B=2
CASE multi D=3 K=4 r=1 ign=0 fp16=1 N=13 M=3 B=1
CASE multi D=3 K=4 r=1 ign=1 fp16=0 N=17 M=11 B=1
CASE multi D=3 K=4 r=1 ign=0 fp16=0 N=33 M=14 B=2
CASE M=0 D=2 K=4 r=1 ign=0 fp16=0 N=10 M=0 B=1
CASE K=0 D=2 K=0 r=1 ign=0 fp16=0 N=10 M=5 B=1
CASE N=0 D=2 K=4 r=1 ign=0 fp16=0 N=0 M=5 B=1
CASE N=0-fp16 D=2 K=4 r=1 ign=1 fp16=1 N=0 M=5 B=1
CASE M=1 D=2 K=4 r=1 ign=0 fp16=0 N=7 M=1 B=1
CASE ignore-and-self D=2 K=4 r=1 ign=1 fp16=0 N=1 M=1 B=1
CASE self-hit D=2 K=4 r=1 ign=0 fp16=0 N=1 M=1 B=1
CASE boundary D=2 K=8 r=1 ign=0 fp16=0 N=4 M=3 B=1
CASE big D=2 K=32 r=0.7 ign=0 fp16=1 N=999 M=137 B=1
CASE big D=3 K=32 r=0.7 ign=0 fp16=0 N=999 M=137 B=1
CASE big D=2 K=32 r=0.7 ign=0 fp16=1 N=999 M=137 B=1
CASE big D=3 K=32 r=0.7 ign=0 fp16=0 N=999 M=137 B=1
CASE r=1e30 D=3 K=32 r=1e+30 ign=0 fp16=0 N=12 M=5 B=1
CASE r=1e30-fp16 D=2 K=32 r=1e+30 ign=1 fp16=1 N=12 M=5 B=1


RESULT: FAIL 不许提交
```

### 失败项的归因（如实记录，未为迁就门禁改动 kernel 语义）

**① `S6` FAIL —— 语义矩阵里没有"环绕扫描"这一格。**
`tools/radius_ref.py` 的 `WINDOWS = ('full', 'suffix', 'closed')`（3 种窗 × 剔除 × 坐标系），矩阵里最近的是
`suffix-attrlocal-global-scan`（错 42 个元素）。本包的语义与该格的关系正是题意：

> **`bx == 1` 时两者逐元素恒等**（`xb = 0` ⇒ 第二段空，见 §2 末的等价论证）；
> **`bx > 1` 时本包 = 该格 + 在第一段之后接上 `[0, px[b])`**，差别只出现在"第一段没收满 `K`、从而真的用上了第二段"的查询上。
> 语出题面"按扫描序取前 K"的窗口选择，属于矩阵未覆盖的新窗（既非 `closed`、也非 `suffix`，池与 `full` 相同但顺序不同）。

⇒ 这是**矩阵缺格**，不是 kernel 语义不明；按交付纪律**不为了让 S6 变绿而改 kernel**。

**② `S4` FAIL（64/519）—— 与底座一字不差，不是本包引入的。**
同一台机器、同一时刻、同一条命令跑底座 `v115-suffixlocal`（`--base ops/radius/v114-suffixskip`），原文：

```
== 提交前门禁: ops/radius/v115-suffixlocal (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23252 B
  OK   [S3] 相对 v114-suffixskip 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = suffix-attrlocal-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 suffix-attrlocal-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

两边的分歧数**都是 64/519**（同一台机器、同一条命令；底座那次 S4 被豁免、没有打印 CASE 明细，
故这里只按"同一个数字 + 同一条豁免路径"对照，**没有逐条比对用例清单**）。底座之所以 `PASS`，是因为
`S4` 的分歧在 `S6` **逐元素全等**时被豁免（"分歧源自参考内置的题面字面窗假设，不阻断"）；
本包恰好卡在 `S6` 无格可认，于是 `S4` 的这 64 项也一并显示为 FAIL。
⇒ **只要矩阵补上一格 `wrap`，这两项会同时转绿**（`S4` 被豁免 + `S6` 逐元素全等），
本包 kernel 不需要任何改动。是否改共享工具 `tools/radius_ref.py`、以及由谁改，
**超出本包作者的改动范围（`tools/` 是共享仪器，另有 agent 在维护）**，留给 lead 决定。

### 附：自建的环绕语义核验（**不是门禁项**，仅作旁证）

因为矩阵里没有 `wrap` 格，另写了一份**独立的 numpy 环绕参考**（`build/_v218_wrapcheck.py`：
按 §1 的扫描序 + 字面自剔除式 + first-K 直接实现），用 `tools/cell_diff.py` 的**同一批 12 个用例**
和**同一条 IO 链路**（`radius_hostsim --io-*` 把真 kernel 编译成 `build/radius_io.exe`）逐元素对拍。
自检项：`bx == 1` 的用例上，这份 wrap 参考必须等于 `ref_api.golden(..., 'suffix-attrlocal-global-scan')`
（否则说明参考本身写错了）——结果 3 条 `bx == 1` 用例（case00/case01/case11）全部 `0`。原文：

```
case   shape                                           wrap-mism sfx-identity
case00 bx=1 by=1 D=2 k=8 n=60 m=20 r=1.0                       0          0
case01 bx=1 by=1 D=3 k=8 n=60 m=20 r=1.0                       0          0
case02 bx=2 by=2 D=2 k=4 n=80 m=24 r=1.0                       0           
case03 bx=3 by=3 D=2 k=4 n=80 m=24 r=1.0                       0           
case04 bx=2 by=3 D=2 k=4 n=50 m=18 r=1.0                       0           
case05 bx=3 by=2 D=2 k=4 n=50 m=18 r=1.0                       0           
case06 bx=4 by=4 D=2 k=2 n=3 m=5 r=2.0                         0           
case07 bx=2 by=2 D=2 k=32 n=12 m=6 r=5.0                       0           
case08 bx=2 by=2 D=2 k=6 n=40 m=10 r=0.0                       0           
case09 bx=2 by=2 D=3 k=4 n=64 m=16 r=1.0 f16                   0           
case10 bx=5 by=5 D=2 k=3 n=100 m=8 r=1.2                       0           
case11 bx=1 by=1 D=2 k=1 n=7 m=1 r=10.0                        0          0

合计错元素 = 0（0 ⇒ 真 kernel 逐元素 = 环绕扫描参考）
```

⇒ **335 行的 kernel 与"环绕扫描"参考在 12/12 用例上逐元素 0 差**，覆盖
`bx/by = 1/1, 2/2, 3/3, 2/3, 3/2, 4/4, 2/2(K>N), 2/2(r=0), 2/2(f16), 5/5, 1/1(M*K=1)`
⇒ 其中 9 条 `bx > 1` 的用例（含 `K > N`、`r = 0`、`f16`）是第二段 `[0, xb)` **真的被执行**的证据，
且它们共用同一个 `cnt` 与同一个 `K` 上限。

---

*(§5 = 判题机实测读数：本包**尚未提交**，无可填内容，按交付要求不写本节。)*

## 5. 提交读数（2026-11-18 02:02:21 发射，判题 02:04:00 出结果）

| 项 | 值 |
|---|---|
| sid | `%s` |
| 用例 1 | %s |
| 用例 2 | %s |
| 用例 3–8 | `Skipped`（判题遇首个失败即停） |
| verdict | `Wrong Answer` |

**网格校验（与分母无关的判分粒度）**：`0.7125 × 160 = 114` 为整数 ⇒ 仍落在 `1/160` 网格上，台账 **47/47**。

### 5.1 这是 47 炮以来最高的用例 2 读数，且首次越过历史天花板 0.70

`0.7125 > 0.70`（后缀族 21 炮的实测上界）。按槽级分解 `p = (u + r + 2e)/(2E)`：

- `2p = 1.425`；
- `e` = 两边都空的槽，`e ≤ golden 的空槽数 ≤ E/160` ⇒ **`2e/E ≤ 1/80 = 0.0125`**（`v186-fillrate` 实测 golden 空槽占比 `1/160`，`build/audit186/REPORT.md` §1/§4）；
- `u ≤ 1`。

⇒ 由 `2p = u + r + 2e/E` 得 **`r = 1.425 − u − 2e/E ≥ 1.425 − 1 − 0.0125 = 0.4125`**，
即 **`r/E ≥ 41.25%`（硬下界，与 `E`、与 `e` 的取值都无关）**。

对照两条已发炮（同一分解、同样只依赖比例）：

| 包 | `2p` | `u/E` | `r/E` |
|---|---|---|---|
| `v169-fullscan`（池 = 全量、序从 0 升序） | `1.0125` | ≈1（池 = 全数组） | **≤ 0.0125** |
| `v218-wrapscan`（池 = 全量、序从 `px[b]` 起环绕） | `1.425` | ≈1（同池） | **≥ 0.4125** |

⇒ 两包**池完全相同**（都是全数组，已由 `v169` 的 `u/E ≈ 0.99` 与 `v218` 的池构造共同确定），
**唯一差异是扫描顺序的起点/环绕** ⇒ `r` 从 `≤1.25%` 抬到 `≥41.25%` 是**同一覆盖面下的单变量对照**，
即 **`H_wrap` 的"顺序从 `px[b]` 起"这一半被证实：起点必须是 `px[b]` 附近（不是 0）**。

### 5.2 但 `r = 41.25%…` 仍然远不到 1.0，两种自洽解释（必须用下一炮分辨）

记 `f₀` = **批 0 查询占的槽比例**。两条故事都能解释"起点 `px[b]` 只对 41%、其余全错"，且都与 `v169` 的 `r ≈ 0.01` 相容：

- **S2（集合对、'批号/起点' 对批 0 无效）**：批 `b ≥ 1` 的查询选区**完全正确**，批 0 全错 ⇒ `r = 1 − f₀ ⇒ f₀ ≈ 0.5875`。
  这要求"golden 对批 0 查询的扫描起点 ≠ `px[0]`"。⚠️ 与题面 L253/L267 的读法有张力，**不能当结论**。
- **S3（集合完全正确、只差 `row1` 坐标基 = `H_local`）**：`golden` 的 `row1` = **批内局部号** `j − ptr_x[b]`，
  我们写全局 `j` ⇒ 只有 `ptr_x[b] = 0`（即 `b = 0`）的槽能对上 ⇒ `r = f₀ ∈ [0.025, 0.40]` 区间附近 ⇒ **`f₀ ≈ 0.4125`**。
  这与 01:1x 写的 `H_local` 闭式 **`p = (1 + f₀)/2`** 完全吻合（`f₀ = 0.425` ⇒ `p = 0.7125`，
  而旧后缀族 21 炮的实测上界 `0.70` 正对应 `f₀ ≤ 0.40`）——**这个"天花板正好 0.70、今天正好 0.7125"的巧合极强**。

⇒ 两故事的分歧点只有一个：**`row1` 是否该减 `ptr_x[b]`**。
⇒ 下一炮 = **`v219-wraplocal`**（本包 + `row1` 换成 `j − xb`，矩阵格 `wrap-attrlocal-local-scan`，已建好、门禁 `PASS`）：
`S3` 成立 ⇒ 应读 `1.0`；`S2` 成立 ⇒ 不动（约 `0.7125`）。**这是真正能一次定案的对照。**

---

## 5.3 第 17 炮：原包重发（仪器标定，2026-11-18 08:03:1x，判题 08:04 出结果）

> 本包（`op_kernel/radius.cpp` md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B）**提交过两次**，
> 第二次是 2026-11-18 08:03 的**仪器标定炮**：kernel 一个字节都没改，目的就是看同一个包会不会读出不同的 `precision`。

| 炮 | 时间 | sid | 用例 1 | 用例 2 | 用例 3–8 |
|---|---|---|---|---|---|
| 第 5 炮 | 2026-11-18 02:02:21 | `6afc96ad6bd0f9be3726a698` | **Pass `35.653 µs`** | **WA `0.7125`（`114/160`）`11.507 µs`** | `Skipped` |
| 第 17 炮 | 2026-11-18 08:03:1x | `6afceb406bd0f9be3793e9fc` | **Pass `39.310 µs`** | **WA `0.53125`（`85/160`）`10.160 µs`** | `Skipped` |

### 5.3.1 判决：用例 2 的判题数据**每炮重随机**（本夜最硬的一条结论，实测）

同一份 kernel 字节、同一份 host/tiling、同一个包目录，两次提交读出 `0.7125` 与 `0.53125`。
`precision` 只取决于"我们的输出 vs 判题端 golden"，与耗时无关（用例 1 的 µs 在 35.6–61.0 之间浮动而 `precision` 恒为 `1.0`，
已经证明 µs 抖动不影响判分）。⇒ **两次的 golden 数据不同，这一点没有任何替代解释。**

这条与以下三条读数完全一致（它们在被测 shape 上与 `v218` 行为逐字节相同，却读出不同的值）：

| 炮 | 包 | 与 `v218` 的关系 | 用例 2 |
|---|---|---|---|
| 5 | `v218-wrapscan` | 本身 | `0.7125` |
| 15 | `v236-dgeneric` | `D ∈ {2,3}` 逐字节同（A 13/13） | `0.55625` |
| 16 | `v235-bxfallback` | `by ≤ bx` 逐字节同（A 9/9） | `0.61875` |
| 17 | `v218-wrapscan` | **同一份字节** | **`0.53125`** |

⇒ **纪律（今后一律照此）**：
1. `precision ∈ (0,1)` 的读数**只能否证**"这个包能到 1.0"，**不能**给两个包排序、**不能**反解 `E`/`K`/空槽数、
   **不能**拿 `0.7125` 或 `0.53125` 去当"谁更好"的证据。
2. 唯一可跨炮比较的读数只有 **`1.0`**。
3. 本包第 5 炮的 `0.7125`「全夜最高」这句话**作废**——它不是本包的性质，是那一次抽到的数据的性质。

### 5.3.2 顺带的两个观察

- 本炮 `0.53125 > f_g/2 = 0.4969` ⇒ 又是"填满全部槽位"的一次（`u ≈ 1`、`e ≈ 0`），`m_j/E = 2p − 1 ≈ 0.0625`。
  同一份代码三次读出的 `m_j/E` 分别是 `0.418`(炮5) / `0.0625`(炮17) —— **`row1` 命中率在 6%–42% 之间漂，与代码无关**。
- 用例 1 的耗时也从 `35.653` 变成 `39.310 µs`（+10%），与"每次提交机器状态不同"一致；但**用例 1 每次都是 Pass**，
  说明用例 1 的数据/形状是稳定的（这也与"用例 1 是构造性安全格"的既有结论一致）。
