# v229-pystart —— 环绕扫描，起点改成 `ptr_y[b]`

> 底座：`ops/radius/v218-wrapscan`（环绕扫描，起点 `ptr_x[b]`；用例 2 实测 `precision = 0.7125`，47 炮最高）
> 本包**唯一改动**：`op_kernel/radius.cpp` 里环绕起点 `xb = a.px[b]` → `xb = a.py[b]`（+ 参照的钳位口径）。
> 其余 7 个上传文件 **逐字节复制**，逐位对照见 §3。
> kernel md5 `B3C0B15BB59E8558FD006DAC36A6D766`，`15334 B`，`338` 行（v218：`B2B1D4F8…` / `15040 B` / `335` 行）。
> 参照 `tools/radius_ref.py` md5 `06145a6678880e0653f7366274499986`（只读，本轮未改一个字节）。

---

## §1 为什么是这一维

### §1.1 把 `precision` 拆成槽级三项（v218 之后唯一还能读的口径）

判分是**逐元素**、`D = 2E`。把 `precision` 写成

```
p = (u + r + 2e) / (2E)
```

* `u` = 两边都非空的槽数占比（"覆盖"：我们有没有把这些槽填上）
* `r` = 其中 `(row0, row1)` **两个元素都相等**的槽数占比（"选对"：填的是不是 golden 那 K 个、坐标对不对）
* `e` = 两边都是 `(-1,-1)` 的槽数占比（空槽也对得上）
* `E` = 总槽数

`u` 与 `r` 是**正交**的两个缺口，合并成一个 `g` 是 11-17 整夜读不出方向的根因。

### §1.2 v218 的 `0.7125` 说明什么

v218 的池 = **全数组**（`u = 1`，`v169` 已用覆盖率证明过），`e/E = 1/160 = 0.00625`（`v186` 全空填探针的比例读数）。代入：

```
0.7125 = (1 + r + 0.0125) / 2   ⇒   r = 0.4125
```

若用两项近似 `p = (1 + f₀)/2`（把 `2e/E` 并进误差），则 `f₀ = 0.425`。两式正好差 `2e/E` 的一半，
⇒ **`r ∈ [0.4125, 0.425]`**，与 `AGENTS.md` 记的硬界 `r ≥ 2p − 1 − 2e/E = 0.4125` 完全一致。

两种读法给出同一个定性结论：**约 41% 的槽 `row1` 已经对上**。

⇒ 如果 golden 的"起批规则"就是 `px`，那么 v218 的选取集合与顺序**应当全对**，`r ≈ 1`、`p = 1.0`。
实测不是 ⇒ **golden 的起点不是 `ptr_x[b]`**（至少对所有 `b ≥ 1` 不是）。

### §1.3 与 `v169` 的 `0.50625` 联立，能钉住什么

`v169-fullscan`（起点恒 `0`）用例 2 读 `0.50625`。它和 v218 在**批 0 的查询上逐位相同**
（`ptr_x[0] = 0` ⇒ 起点都是 0、扫描序都是 `0,1,…,n−1`），所以：

```
0.7125 − 0.50625 = 0.20625 的全部抬升，只能来自 b ≥ 1 的查询
```

⇒ 两条**必要条件**（不是充分条件）：

* **R(0) = 0**：golden 在批 0 上的起点是 `0`（否则 v169 在批 0 上就该全错，`0.50625` 会低得多）；
* **∃ b ≥ 1, R(b) ≠ ptr_x[b]**：起点一旦从 `0` 换成 `ptr_x[b]` 就抬了 41%，但没抬到 100%
  ⇒ `ptr_x[b]` 是**方向对、落点错**。

### §1.4 最省的一行：`xf = ptr_y[b]`

题面里能当"每个查询的批起点"用的指针只有两根：`ptr_x[b]` 与 `ptr_y[b]`。
把起点换到 `ptr_y[b]`：

* **R(0) = 0 自动兑现**：题面 L267/L268 钉死 `ptr_x[0] = 0`，而 `ptr_y[0] = 0` 是同样的单调不减 + `ptr_y[By] = M` 结构；
* **b ≥ 1 时与 `ptr_x[b]` 不同**：`bx` 与 `by` 一般不等分，`ptr_x[b] ≠ ptr_y[b]`；
* **它是"+0 行 / 改 1 行"的量级**：与 v218 相比只动 `xb` 这一个算式，不碰窗方向、不碰 first-K、不碰 `d2 <= r*r`、不碰 `(-1,-1)`、不碰 `b` 的求法；
* 它还有**独立的口径出处**：题面 L254 括号原话是"同一 batch 内即 `j = i - ptr_x[b]`"，而**查询 `i` 属于哪个 batch 是由 `ptr_y` 切的**——
  "起点跟着**查询所在的 y 批**走"是这句话的自然读法；`batch='py'` 这一维在 `radius_ref.MATRIX` 里也是 `wrap-attrlocal-global-scan` 的既有选择。

⚠️ **诚实标注**：`(1 + f₀)/2` 与 `0.50625` 这组方程只把 `R(0) = 0 ∧ ∃b≥1: R(b) ≠ ptr_x[b]` 钉住，
**推不出** `R = ptr_y`。它是"满足这两条的最省一行"，不是被证明的唯一解。
（顺带：它把 `0.7125 ⇔ f₀ = 0.425` 落到实处——`px[b] == py[b]` 只在 `b = 0` 重合，所以 v218 的 `r` 恰好等于"批 0 槽占比"这一读法自洽；
但 `v169` 的 `0.0125` 要求同一批 0 槽上几乎全错，两账不能同时严格闭合，见 §4.5 的未决项。）

### §1.5 这一维在环绕池上**从没被打过**

`v200-pystart` 打的是**闭窗 / 后缀族**的 `start` 维（`window='suffix'`，起点 `px[b] → py[b]`），
它被 `refs/radius-research` 判定会把上一个 x 批的点当邻居并**移出队列**。
⇒ **"环绕池 + 起点 `py[b]`"这个组合在 47 炮里一次都没有出现在判题机上**。
`radius_ref.MATRIX` 里对应的格 `wrap-pystart-global-scan`（`window='wrap'`, `start='py'`, `excl='attrlocal'`, `jframe='global'`, `order='scan'`, `beyond='empty'`, `batch='py'`）
是 2026-11-18 才补进去的，本包是它的第一发。

### §1.6 与参照的逐字对齐（钳位 / 退化口径）

`tools/radius_ref.py` 的 `golden()` 里环绕起点那几行（`start == 'py'` 分支）是：

```python
xf = int(py[b])            # 起点取 ptr_y[b]
if xf > n:  xf = n         # 只做上钳位
s0 = max(0, min(xf, n))    # 环绕的起点 = clamp 到 [0, n]
seq = concat(arange(s0, n), arange(0, s0))
```

本包逐条照抄：

| 参照 | kernel |
|---|---|
| `xf = int(py[b])` | `const int64_t xf = a.py[b];` |
| `if xf > n: xf = n` | `xb = (xf > a.n) ? a.n : xf;` |
| `s0 = max(0, min(xf, n))` | `if (xb < 0) { xb = 0; }` |
| 环绕 = `[s0, n) ++ [0, s0)` | v218 原有的两趟 `pass` 循环（**未改一字**） |
| 剔除 `(abs_j − xf) != (i − py[b])` | 原有 `(j − xb) == (i − yb)`，其中 `yb = a.py[b]`（**未改一字**） |

`py` 为空（`by == 0`）与 `py[b] > n` 两个退化在 §4.5 的 C 组里**真跑过**；`py[b] < 0` 被
`radius_ref._check_ptr`（`p[0] >= 0` + 单调）直接拒绝，任何 golden-合法输入都不可能触发（详见 §1.7 第三点）。

---

## §1.7 自审（先把这次改动最容易被自己骗的地方写在前面）

### 1.7.1 到底改了哪几行

v218 `op_kernel/radius.cpp` 的 **第 233 行**（`RadiusRunRange` 里 `if (a.seg)` → `if (b < a.bx)` 内）：

```cpp
xb = a.px[b];                                    // v218
```
换成 v229 的第 **233–236 行**：

```cpp
const int64_t xf = a.py[b];
xb = (xf > a.n) ? a.n : xf;
if (xb < 0) { xb = 0; }
```
外加一行注释。**全包 4 插入 / 1 删除，1 个 hunk，没有第二处改动**（§2 逐字）。`xe = a.n;` 那一行**没动**。

### 1.7.2 剔除判据的副作用（这是本包最反直觉的一处）

`RadiusScanQuery` 的剔除是 `(j − xb) == (i − yb)`，而 `yb = a.seg ? a.py[b] : 0` **本来就读 `ptr_y`**。
起点换成 `ptr_y[b]` 之后，对**所有 golden-合法输入**（`py[b] ≥ 0`）：

```
xb = clamp(py[b], 0, n) = py[b]        （因为 0 ≤ py[b] ≤ n 时 s0 = py[b]；py[b] > n 时两边都变成 n）
⇒ (j − xb) == (i − yb)  ⟺  (j − py[b]) == (i − py[b])  ⟺  j == i
```

⇒ **`attrlocal`（批内局部剔除）在这一格上退化成全局 `j == i`**——
这不是我"顺手改了剔除"，而是 `radius_ref.py` 自己在 `STARTS` 的注释里就写明的那件事
（`:171-174`："`'attrlocal' + start='py'` makes the exclusion test become `(j - py[b]) == (i - py[b])`, i.e. plain global `j == i`"）。
**剔除判据一个字都没改**（4 处展开 + 1 处尾巴共 5 处代码原样），退化是"起点换成 `py`"的**代数后果**。
`py[b] > n` 时：参照的剔除原点用**上钳位后**的 `xf = n`，本包用 `xb = n`、`yb = py[b]`（raw）⇒ 逐元素一致（§4.5 C4 实测 0 差）。

### 1.7.3 什么时候这个改动**完全隐形**

* **用例 1（`bx₁ = by₁ = 1`）**：`ptr_x = [0, N]`、`ptr_y = [0, M]`（题面 L267/L268 钉死单批传 `[0,N]`），
  `b ≡ 0`、`a.seg = (bx > 1) = false` ⇒ 走 `xb = 0, xe = n, yb = 0` 的旧路，**`a.py[b]` 这行根本不执行**。
  ⇒ 与 v218 **逐位相同**、与 `v169` 也逐位相同。§4.5 的 A 组用真 kernel 验过（A1/A2/A5 共 3 条 `bx=by=1`，全 `same=True`）。
* **`ptr_x == ptr_y` 的任何 shape**：`py[b] == px[b]` ⇒ `xb` 与 v218 逐位相同 ⇒ 整包逐位相同。
  A2/A3/A4/A6/A7 共 5 条（含 `bx=by=2/3/4`、含空批 `counts=[0,40]`）实测 `same=True`。
* **`by == 1`（`ptr_y = [0, M]`）**：`py[0] = 0 = px[0]` ⇒ 只有 `b = 0`，隐形。C3 实测 `same=True`。
* **`bx == 1` 且 `by > 1`**：`a.seg = false` ⇒ 起点仍是 0 ⇒ 与 v218 逐位相同（C2 实测 `same=True`）。

### 1.7.4 判分粒度带来的盲区（这些是"本包测不出来"的，不是"本包对了"）

1. **`bx = 1` 且 `by > 1` 时本包与参照不一致**：参照在 `b ≥ bx = 1` 上把查询整段留空（`beyond='empty'`），
   而 kernel 的 seg 门控是 `bx > 1` ⇒ seg 关时它照旧全数组扫。C2 实测两边都差参照 **112 个元素**。
   这是 **v218 就有的**、不是本包引入的（两边 112 完全相同），但它意味着**本包不能宣称"覆盖 `bx=1,by>1` 格"**。
2. **`py[b] < 0` 不可达但没被 oracle 覆盖**：`_check_ptr` 要求 `p[0] >= 0` 且单调 ⇒ golden-合法输入里 `py` 全非负。
   若真的喂 `py[0] < 0`，参照的剔除原点用 raw `xf = py[b]`（负）、起点 `s0 = 0`，本包两处都用 `s0 = 0`
   ⇒ **剔除原点会不同**（`j == i − py[b]` vs `j == i`）。本包在这种输入下**不越界、不崩**，但语义与参照不同；
   由于参照自身拒绝该输入，这条差异**不可判定**，只能登记。
3. **用例 2 的 shape 未知**：`bx₂/by₂`、`ptr_x/ptr_y` 的真实值从来没有被量到（`v215b-case2` 未发）。
   ⇒ 本包在用例 2 上是否真的"落到一处 `px ≠ py`"，**发之前不可知**；若用例 2 恰好 `ptr_x == ptr_y`，
   本包与 v218 逐位相同（读 `0.7125`），这一发就**零信息**。
4. **`p = 0.7125` 的两个自洽故事**：`S3`（选区已全对、只差 `row1` 坐标系）与 `S2`（批 0 之外全错）。
   本包只针对 `S2` 的"起点"子故事；若 `S3` 为真，本包读到的仍是 `0.7125` 附近（起点换了但 `row1` 还是错的）。
   ⇒ **读数分岔**：`1.0` ⇒ 起点=py 且 `row1` 全局；`0.7125`（±）⇒ 起点维不是瓶颈（或用例 2 里 `px==py`）；
   明显低于 `0.5` ⇒ 起点维被证伪（且比 v218 更差，说明 `py` 连"方向对"都算不上）。

---

## §2 与底座的最小 diff

```
$ git --no-pager diff --no-index --unified=0 ops/radius/v218-wrapscan/op_kernel/radius.cpp ops/radius/v229-pystart/op_kernel/radius.cpp
@@ -233 +233,4 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-                xb = a.px[b];
+                // [v229] 环绕起点：ptr_x[b] -> ptr_y[b]（唯一变量；钳位口径照抄参照 golden 的 xf/s0）
+                const int64_t xf = a.py[b];
+                xb = (xf > a.n) ? a.n : xf;   // 参照: if xf > n: xf = n
+                if (xb < 0) { xb = 0; }       // 参照: s0 = max(0, min(xf, n))
```

```
$ git --no-pager diff --no-index --numstat ...
4       1       ops/radius/{v218-wrapscan => v229-pystart}/op_kernel/radius.cpp
```

**逐 hunk 解释（只有 1 个 hunk）**

| 行 | 内容 | 为什么必须在这里 |
|---|---|---|
| 新增 `const int64_t xf = a.py[b];` | 起点取值 | 这就是**唯一变量**：`ptr_x[b] → ptr_y[b]` |
| 新增 `xb = (xf > a.n) ? a.n : xf;` | 上钳位 `xf > n ⇒ n` | 参照原文；`n < m` 时（如 cell_diff 的 `case06 n=3,m=5`）`py[b] > n` 是真会发生的，不钳就会扫越界 |
| 新增 `if (xb < 0) { xb = 0; }` | 下钳位 `max(0, ·)` | 参照 `s0 = max(0, min(xf, n))`；合法输入不可达，但保持"照抄"、并保证任何输入都不越界 |
| 未改 `xe = a.n;` | 环绕第一段右端 | 第二趟仍是 `[0, xb)`，两趟合起来正好覆盖全 `n` 个点 |
| 未改 `(j − xb) == (i − yb)`（5 处） | 剔除 | 剔除判据**逐字不动**，退化是代数的后果（§1.7.2） |
| 未改 4 点展开 / `cnt < k` 早退 / `(-1,-1)` 填充 / `d2 <= r2` / `b` 的二分开头 | 其余全部 | 与 v218 逐字节相同 |

⇒ 除 `op_kernel/radius.cpp` 外，**其余 7 个上传文件 + 目录结构逐字节相同**（§3）。

---

## §3 8 文件字节体检（`build/_v229_06_md5.py`，`RESULT: PASS`）

```
file                                  bytes  v218 md5                          bytes  v229 md5                          same
CMakeLists.txt                          390  4B962BF68579A72538511404C5EE7EBF     390  4B962BF68579A72538511404C5EE7EBF  IDENTICAL
README.md                               391  3C478C6942438C923034115991C73624     391  3C478C6942438C923034115991C73624  IDENTICAL
op_host/CMakeLists.txt                  599  8FE847F485347A13C04F6FACA721C014     599  8FE847F485347A13C04F6FACA721C014  IDENTICAL
op_host/radius.cpp                     6165  F7C2757B5FD9BF91AF56F943F950F74E    6165  F7C2757B5FD9BF91AF56F943F950F74E  IDENTICAL
op_kernel/CMakeLists.txt                293  A24F638F4D4A7BCC75A0C6B287D9DC67     293  A24F638F4D4A7BCC75A0C6B287D9DC67  IDENTICAL
op_kernel/radius.cpp                  15040  B2B1D4F8AA337BFDFD45E0F6627F824A   15334  B3C0B15BB59E8558FD006DAC36A6D766  differs
op_kernel/radius_tiling.h               975  500DA3238C8F7E409D1BE9A6F48967DA     975  500DA3238C8F7E409D1BE9A6F48967DA  IDENTICAL
op_kernel/tiling_key_radius.h           322  617ECDA0A215F355F7493123EB2FEFC3     322  617ECDA0A215F355F7493123EB2FEFC3  IDENTICAL
```

* 8 文件合计 **24469 B**（v218：24175 B），`pre_submit` S2 报的也是 24469 B。
* 生成方式：7 个文件 `shutil.copyfile` 二进制复制（逐字节），kernel 用 `bytes.replace` 定点改 1 处后 `open(..., 'wb')`。
* `op_kernel/radius.cpp`：`LF = 338`、`CR = 0`；除 `\n`/`\t` 外**无控制字符**（`ctrl = []`）。
* ⚠️ **底座自带的 CRLF**：`op_host/CMakeLists.txt` 在 **v218 里本来就是 CRLF**（`599 B`，`CR = 24`，md5 `8FE847F4…`）。
  本包对它做的是**逐字节复制**（`v218 == v229` 二进制相同），所以保持原样——改成 LF 反而会破坏"7 个非 kernel 文件逐字节相同"这条交付。
  `pre_submit` 的 CRLF 检查没有拦它（`S1 pack_gate PASS`，v218 同样通过），登记在这里以免下一手误判为"本包产出了 CRLF"。
* 本 NOTES 同样 LF-only、无控制字符（`build/_v229_07_notes_check.py`：`OK`，`CR = 0`、`ctrl = 0`）。
* `tools/radius_ref.py` 全程未改：md5 `06145a6678880e0653f7366274499986`。

---

## §4 门禁与归因（逐字）

### §4.1 提交前门禁（`build/_v229_04_gate.py`，先拿共享锁 `build/.gate.lock`）

```
== 提交前门禁: ops/radius/v229-pystart (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24469 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-pystart-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-pystart-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
exit=0
```

`S4` 的 `64/519` 与 v218 同值（底座同，差异全在"参考内置的题面字面窗"那一侧），不阻断；语义证据以 `S6` 为准。

### §4.2 归因（`build/_v229_05_cell.py`，同一把锁；`--strict-on-implemented --verbose`）

```
case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=wrap-pystart-global-scan           mism=0
case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=wrap-pystart-global-scan           mism=0
case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=wrap-pystart-global-scan           mism=0
case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=wrap-pystart-global-scan           mism=0
case06 bx=4 by=4 D=2 k=2 n=3 m=5    best=wrap-pystart-global-scan           mism=0
case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=wrap-pystart-global-scan           mism=0
case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=wrap-pystart-global-scan           mism=0
case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=wrap-pystart-global-scan           mism=0
case11 bx=1 by=1 D=2 k=1 n=7 m=1    best=full-none-global-scan              mism=0

语义格比对（全 12 个用例的错元素总数，升序）
  cell                                     mismatch
  wrap-pystart-global-scan                        0
  suffix-attrlocal-global-pystart                28
  full-attr-global-scan                         260
  full-attrlocal-global-scan                    260
  wrap-attrlocal-global-scanidx                 261
  wrap-attrlocal-global-scan                    262

实现语义 = wrap-pystart-global-scan
```

* **12/12 用例 `mism = 0`**（逐元素精确），`最佳格` 全落在 `wrap-pystart-global-scan` 上。
* 累计错元素 **第 1 名 0、第 2 名 28（`suffix-attrlocal-global-pystart`）**，差 **28**；第 6 名（= v218 自己那格 `wrap-attrlocal-global-scan`）已经 **262**。
  ⇒ 与"起点就在 `py[b]`"之外的任何单一语义都拉得很开，归因干净。
* `case00/01/11`（`bx=by=1`）的 `best` 落在 `full-*` 上是**正常的**：单批下环绕池 = `[0,n)` 升序 = 全量扫，
  多格并列 0 差；`wrap-pystart` 同样 0 差（总计表可证）。
* `case06`（`n=3, m=5` ⇒ `n < m`）是**上钳位 `py[b] > n` 真正生效**的那条：`mism = 0` ⇒ 钳位口径与参照一致（不是死的）。
* `case04`（`bx=2, by=3`）含 `b ≥ bx` 的整批留空；`case05`（`bx=3, by=2`）含批号越界方向，两条都 0 差。

---

## §4.5 A / B / C 亲测（真 kernel，私有 BUILD，`build/_v229_ab.py` → `RESULT: ALL PASS`）

驱动方式与 `cell_diff` 相同（`radius_hostsim.py --kernel … --io-case … --io-bn 1 --keep` 编一次，再逐用例跑 exe），
但 `radius_hostsim.py` 被**逐字节复制**到 `build/_v229_io/<tag>/tools/`，于是 `ROOT/BUILD` 落在私有目录：
`build/_v229_io/v218/build/radius_io.exe`、`build/_v229_io/v229/build/radius_io.exe`。**共享 `build/radius_io.exe` 全程没被碰。**
env 照抄 `build/_v222_ab.py`：`RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal`（编译期烘进 exe）。
`ref md5 = 06145a6678880e0653f7366274499986`。

### A 组：`ptr_x == ptr_y` ⇒ v229 必须与 v218 逐字节相同（7 条，含 `bx=by=1`）

```
A1  bx=1 by=1 n=60 m=20 D=2 k=8 r=1    ign=0  ptr_x==ptr_y=False  px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A2  bx=1 by=1 n=40 m=40 D=3 k=8 r=1    ign=1  ptr_x==ptr_y=True   px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A3  bx=3 by=3 n=48 m=48 D=2 k=4 r=10   ign=1  ptr_x==ptr_y=True   px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A4  bx=4 by=4 n=40 m=40 D=2 k=3 r=0.6  ign=1  ptr_x==ptr_y=True   px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A5  bx=1 by=1 n=7 m=1 D=2 k=1 r=10     ign=0  ptr_x==ptr_y=False  px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A6  bx=2 by=2 n=40 m=40 D=2 k=5 r=1    ign=0  ptr_x==ptr_y=True   px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
A7  bx=2 by=2 n=60 m=60 D=3 k=6 r=0.7  ign=1  ptr_x==ptr_y=True   px[0]=0 py[0]=0  same=True  v218~cell:0  v229~cell:0
```

* **7/7 `same=True`**（输出文件逐字节相同 + 数组逐元素相同），其中**整条 `ptr_x == ptr_y` 的 5 条**。
* A1/A5 是 `bx=by=1` 但 `n ≠ m`（`ptr_x = [0,60]/ptr_y = [0,20]`、`[0,7]/[0,1]`，数组不全等但 `ptr[0]` 都 0）
  ⇒ 用例 1 的隐形性**用真 kernel 验过**：`a.seg = (bx>1) = false` ⇒ `a.py[b]` 那行根本不执行。
* A5 的 `n=7, m=1, k=1` 与 `cell_diff case11` 同形（那格也是 `full-none-global-scan` 并列 0 差）。
* 两包在这些用例上都**逐元素等于各自的语义格**（`v218~cell = v229~cell = 0`），说明 A 组不是"两个都坏得一样"。

### B 组：`ptr_x != ptr_y` ⇒ 必须真分岔（5 条，含任务书点名的那条）

```
B1  bx=3 by=3 n=40 m=40 k=3 r=1    ign=0  same=False  不同槽 60/120   v218~cell:0  v229~cell:0
     ptr_x=[0, 10, 25, 40]  ptr_y=[0, 20, 30, 40]
     b/xf 逐查询（只列 xf 不同的查询）：i=20:b=1 xf218=10 xf229=20  …  ……共 20 条
     slot=60    q=20  kth=0    v218=(20,10)  v229=(20,20)
     slot=61    q=20  kth=1    v218=(20,11)  v229=(20,21)
     slot=62    q=20  kth=2    v218=(20,12)  v229=(20,22)
     slot=63    q=21  kth=0    v218=(21,10)  v229=(21,20)
B2  bx=3 by=3 n=60 m=60 k=4 r=0.8  ign=0  same=False  不同槽 240/240  v218~cell:0  v229~cell:0
     ptr_x=[0, 20, 40, 60]  ptr_y=[0, 0, 30, 60]
     i=0:b=1 xf218=20 xf229=0  …  ……共 60 条
     slot=0     q=0   kth=0    v218=(0,20)  v229=(0,0)
     slot=1     q=0   kth=1    v218=(0,22)  v229=(0,2)
B3  bx=2 by=2 n=50 m=50 k=2 r=1.5  ign=0  same=False  不同槽 80/100   v218~cell:0  v229~cell:0
     ptr_x=[0, 25, 50]  ptr_y=[0, 10, 50]
     i=10:b=1 xf218=25 xf229=10  …  ……共 40 条
     slot=20    q=10  kth=0    v218=(10,25)  v229=(10,10)
B4  （任务书点名：n=m=40, ptr_x=[0,10,25,40], ptr_y=[0,20,30,40]）  same=False  不同槽 60/120
B5  bx=3 by=3 n=60 m=60 k=4 r=1.5  ign=1  same=False  不同槽 200/240  v218~cell:0  v229~cell:0
     ptr_x=[0, 20, 40, 60]  ptr_y=[0, 10, 30, 60]
     slot=40    q=10  kth=0    v218=(10,21)  v229=(10,11)
```

* **5/5 `same=False`**，且**两包各自逐元素精确等于自己的语义格**（`v218~cell = v229~cell = 0`）
  ⇒ 分岔不是"谁的包坏了"，就是**起点这一维**的差别。
* 分岔第一处永远在 `b = 1` 的查询上：B1/B4 的 `i=20..39` 起点 `10 → 20`，B2 的 `i=0..59` 起点 `20 → 0`
  （`ptr_y[1] = 0`：批 1 是**空批**，起点直接回到 0——这条专门测"起点落在空批上"的边界），B3/B5 同理。
* B2/B5 的 `ign=1` 说明**剔除也随起点一起动了**：因为 `xb` 现在 = `py[b]`，剔除退化成全局 `j == i`（§1.7.2），
  输出里 `v218=(10,20)/(10,21)` vs `v229=(10,10)/(10,11)` 的错位正是"起点 + 剔除原点"两个后果叠加。

### C 组：退化（9 条，全部 `rc = 0` ⇒ IO exe 两端 32 B `424242` 哨兵未被踩）

```
C1  bx=2 by=0 n=40 m=20 k=4 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← ptr_y=[0]（by=0）
C2  bx=1 by=3 n=40 m=20 k=4 r=1    ign=0  same=True   v218~cell:112  v229~cell:112  ← seg 关 ⇒ 与 v218 同（见 §1.7.4 第 1 点）
C3  bx=3 by=1 n=40 m=20 k=4 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← ptr_y=[0,20]，只有 b=0
C4  bx=2 by=2 n=10 m=20 k=4 r=1    ign=0  same=False  v218~cell:0    v229~cell:0    ← py[1]=15 > n=10 ⇒ 上钳位
C5  bx=2 by=3 n=10 m=20 k=4 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← b=2 ≥ bx=2 ⇒ 整批留空
C6  bx=1 by=1 n=30 m=8  k=0 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← k=0 ⇒ E=0
C7  bx=2 by=2 n=40 m=10 k=4 r=0    ign=0  same=True   v218~cell:0    v229~cell:0    ← r=0 ⇒ 全 (-1,-1)
C8  bx=2 by=2 n=40 m=0  k=4 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← m=0 ⇒ E=0
C9  bx=1 by=1 n=0  m=6  k=4 r=1    ign=0  same=True   v218~cell:0    v229~cell:0    ← n=0 ⇒ 池空
```

* **C1（`ptr_y = [0]`，`by = 0`）**：参照把 `ptr.size < 2` 归一成 `[0, m]` ⇒ `b = 0`、起点 `0`；
  kernel 侧 `a.by = 0` ⇒ `b = 0`、`py[0] = 0` ⇒ 起点也是 0 ⇒ **与 golden 逐元素 0 差、与 v218 逐位相同**。
  这条 case 文件是**手写**的（`dump_case` 拒绝 `ptr.size < 2`），IO 驱动照常读 `by = 0`。
* **C4（上钳位）**：`n=10 < m=20`、`py = [0,15,20]` ⇒ `b=1` 的查询起点 `15 → 钳到 10`，`xe = n = 10`
  ⇒ 第一趟 `[10,10)` 空、第二趟 `[0,10)` 全部 10 个点。`v229~cell = 0` 证明**钳位口径与参照逐元素一致**，
  且 `same=False`（相对 v218）证明这条路径**真的执行了**。
* **C8/C9（`m=0` / `n=0`）**：payload 为空 token，`dump_case` 会写空行（驱动读不出来），
  这里手写成 `0`（`io_unhex("0")` = 空缓冲）⇒ 驱动正常走完 `E = 0` 的路径，哨兵无损。
* C2 两边都对参照差 112 个元素，是**底座自带的 `bx=1,by>1` 门控差异**（§1.7.4 第 1 点），本包未引入新差异。

### §4.5 未决项（不许当结论用）

1. **`(1+f₀)/2` 与 `0.50625` 这组方程只到"必要条件"**：它钉住 `R(0)=0 ∧ ∃b≥1: R(b)≠ptr_x[b]`，
   不排除"起点是 `px[b]` 的某个偏移"（`px[b]±c`、`px[b+1]`、`px[b]−px[0]` 等）也同样满足这两条。
   `py` 是其中最省的一行，且是唯一有题面括号口径支撑的那一条，但**不是被证明的唯一解**。
2. **`v169` 的 `0.0125` 与 `f₀ = 0.425` 不能同时严格闭合**：若起点 = `py[b]`，则 v218 的 `r` 应等于"`px[y]` 与 `py[b]` 重合的槽占比"
   （`bx=by` 时 ≈ 批 0 槽占比 `f₀`）；而按同一读法 v169（起点 0）的 `r` 也应是 `f₀`，实测却是 `0.0125`。
   ⇒ 要么 `v169` 的实现与"纯起点 0"还有别的差异，要么 `u = 1` 的假设有 `1/160` 量级的偏差。**本包只需要 `R(0)=0`，不依赖这条闭合。**
3. **用例 2 的 shape 未知**（`bx₂/by₂`/两根 `ptr` 的真实值从未量到）：若 `ptr_x == ptr_y`，本包与 v218 逐位相同、读数 `0.7125`，**零信息**；
   §1.7.4 第 1 点的 `bx=1,by>1` 门控差异在用例 2 上也可能咬一口。
4. **`py[b] < 0` 的剔除原点差异不可判定**（参照自身拒绝该输入）：本包保证不越界不崩，但语义与"raw 原点"读法不同。已登记，不进任何结论。
5. **本包未在真机/Ascend 上跑过**，`5` 行标量栈、`__gm` 直读、`KERNEL_TASK_TYPE_DEFAULT` 全部继承 v218（v218 用例 1 已 Pass、用例 2 `0.7125`），
   编译期字节数 `24469 B` 远低于 390 KB 悬崖，但**"本地绿 ≠ 真机不炸"** 这条纪律仍然适用。

---

## §5 提交读数（2026-11-18 05:02:46，真机判题）

| 项 | 值 |
|---|---|
| sid | `6afcc0f86bd0f9be376090bb` |
| 用例 1 | **Pass `45.480 µs`**（tbest 9.163 µs） |
| 用例 2 | **WA `precision = 0.4125`（`66/160`）`16.897 µs`** |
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
