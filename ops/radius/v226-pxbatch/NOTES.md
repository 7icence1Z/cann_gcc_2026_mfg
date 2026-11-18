# `v226-pxbatch` —— 环绕池 + **落批指针改用 `ptr_x`**，单变量：只换「查询 `i` 落在哪个 x 批」

> 基线 = `ops/radius/v218-wrapscan`（池 = **全部 n 个点**、扫描序从 `ptr_x[b]` 环绕起、收满 K 即停）。
> 本包的**唯一**语义改动：查询 `i` 的批号 `b` 从 `searchsorted(ptr_y, i, 'right') - 1` 换成
> `upper_bound(ptr_x, i) - 1`（钳到 `[0, bx-1]`）；**其余逐字照抄 v218**（环绕窗仍是 `[xb, n)` 接 `[0, xb)`、
> 自剔除仍是 `(j - xb) == (i - yb)`、`row0 = i`、`row1` = 全局 `j`、空槽 `(-1,-1)`、槽布局 `[i·k, (i+1)·k)`）。
> 目标语义格（`tools/radius_ref.py`）：**`wrap-pxbatch-global-scan`** —— 该格的入场注记原文就是
> `'note': 'query batch mapped with ptr_x (L254 parenthesis)'`。
>
> ⚠️ 参照实现在本次会话期间被**上游**（另一个 agent）改过，本包两个读数分别落在两个版本上：
>
> | 读数 | `radius_ref.py` md5 | 格数 | 本包 kernel md5 |
> |---|---|---|---|
> | `build/_v226_03_cell_diff.log`（lead 的旧日志，03:5x） | `3d64739d32615330fdaaf7fdb05d4d3a` | 62 | `ee7d1329…` |
> | `build/_v226_03_cell_diff_rerun.log`（本 subagent 04:16 持锁重跑） | `06145a6678880e0653f7366274499986` | **64** | `ee7d1329…`（同一个） |
> | `build/_v226_abc.log` 的 ref 旁证（本 subagent） | `06145a6678880e0653f7366274499986`（快照 `build/_v226_ref_snapshot.py`） | 64 | 两包都测 |
> | `build/_v226_03_cell_diff_now.log`（10:34 持锁，发炮后补的第三次） | `7451a646e7c85c8993f1444273626ff2` | **69** | `ee7d1329…`（同一个） |
>
> 三次的**结论完全一致**：累计 `0` 的格只有 `wrap-pxbatch-global-scan`，第二名 `56`。
> 62 → 64 新增的两格是 `wrap-pystart-global-scan`（累计 308）与 `wrap-attrlocal-global-dist`（累计 821），
> 64 → 69 又加了 5 格（含 `wrap-nextstart-global-scan` 347、`closed-equalbatch-globalj` 371、
> `wrap-attrlocal-global-scan-localslot` 1008 等），**全部在本包身后，不影响唯一性**；
> 目标格定义三次逐字相同（§4.2a）。
> ⇒ **本包的 S6 归因不依赖 ref 的版本**，只依赖"目标格语义没被上游改过"，这一点三次都验了。

| 项 | 值 |
|---|---|
| 语义格 | `wrap-pxbatch-global-scan` |
| `op_kernel/radius.cpp` md5 | `EE7D1329983569369743E44CDBFB07B3` |
| `op_kernel/radius.cpp` 字节 / 行 | 16011 B / 342 行 |
| 相对 v218 的 diff | 6 个 hunk，`--numstat` = **+29 / −22** |
| 8 个上传文件里变的 | **1 个**（`op_kernel/radius.cpp`），另 7 个逐字节相同（§2.1） |
| 门禁（持锁重跑，对我们的 16011 B 文件） | `RESULT: PASS 可以提交`；`S6 实现语义 = wrap-pxbatch-global-scan`；`S2 合计 25146 B`（§4） |
| 本地 12 条 `cell_diff` | 12/12 `mism=0`；累计 0 的格只有本格；第二近 `56`，同 `wrap` 窗最近 `737`（§4） |
| 本地 A/B/C 对拍 | A 7/7 恒等、B 5/5 真分岔、C 8/8 退化不崩（§3） |

---

## §1 语义：本包到底实现了什么

### §1.1 一句话

**「查询 `i` 属于哪个 batch」这件事，用 `ptr_x` 算，不用 `ptr_y` 算。** 其它一切照旧。

对应到代码只有一处实质改动（`op_kernel/radius.cpp:207-220`）：

```cpp
int64_t b = 0;
if (a.bx > 0) {
    int64_t lo = 0;
    int64_t hi = a.bx - 1;
    while (lo < hi) {
        const int64_t mid = (lo + hi + 1) >> 1;
        if (a.px[mid] <= i) { lo = mid; } else { hi = mid - 1; }
    }
    b = lo;
}
```

即 `b = upper_bound(ptr_x, i) - 1`（`ptr_x` 单调不减 ⇒ 与 `searchsorted(px, i, 'right') - 1` 同值），
`lo` 从 0、`hi` 从 `bx-1` 起 ⇒ 结果天然落在 `[0, bx-1]` 内，`bx == 0` 时 `b` 保持 0。

### §1.2 为什么打这一炮（依据在题面里，不是我猜的）

**① 题面 `data/statements.md:254`（raw-LF 行号）自己的括号，用的是 `ptr_x`。** 逐字：

```
254:   若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)；剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）
```

这个括号是在解释「`x` 的全局序号等于查询全局序号 `i`」在批内长什么样：它说**批内就是 `j = i - ptr_x[b]`**。
一句 `j = i - ptr_x[b]` 把「查询 `i` 落在哪个批」直接写成了**由 `ptr_x` 决定**
（否则 `i - ptr_x[b]` 不可能是 `j` 的批内号：`j` 是 `x` 的下标，减的必须是 `x` 那侧的批起点）。

而 `v218` 以及它之前的 **9 炮**（`v115` 后缀族、`v169` 全量、`v195` 最近 K、`v198` 局部号、`v202`、`v218`、`v222` …）
用的**全部**是 `searchsorted(ptr_y, i) - 1`。⇒ **「落批用哪根指针」这一格，从开局到现在一次都没打过。**

**② 定量动机（不是"试试看"，是有一条闭式在等它）。** 由 `p = (u + r + 2e)/(2E)` 与
`H_local`（`row1` 写批内局部号）可推出 `p = (1 + f₀)/2`（`f₀` = 批 0 占的槽比例），
而 `v218` 用例 2 实测 **`0.7125`** ⇒ **`f₀ = 0.425`**。这个数有两支自洽解释：

| 故事 | 内容 | 对本包的预测 |
|---|---|---|
| **S3** = `H_local` | 选区已全对，只差 `row1` 该写 `j - ptr_x[b]` | 本包不动 `row1` ⇒ 用例 2 仍 ≈ `0.7125`（无变化） |
| **S2** = 落批错 | 批号/起点按 `ptr_y` 算错了，`r = 1 - f₀` | 本包把批号改成 `ptr_x` ⇒ 用例 2 有实质变化 |

⇒ 本包是**能把 S2 与 S3 分开的第一发单变量炮**：`bx == by` 时两者同值（没信息），
只有 `bx != by`（或 `ptr_x != ptr_y`）时才分岔 —— 这正是 §3 的 B 组要证明的事。

### §1.3 与底座 v218 的逐维对照（除最后两行外**逐字相同**）

| 维度 | v218-wrapscan（底座） | v226-pxbatch（本包） |
|---|---|---|
| 池（候选点集合） | 全部 `n` 个点，两段 `[xb,xe)` + `[0,xb)` | 同 |
| 扫描起点 | `xb = ptr_x[b]`（`seg` 开时 `xe = n`） | 同（公式未动，但**喂给它的 `b` 换了来源**） |
| 距离门控 | `d2 <= r*r` | 同 |
| 自剔除 | `ignSame && (j-xb)==(i-yb)` | 同（公式未动，但 **`yb = py[b]` 里的 `b` 换了来源**） |
| `row0` | `i`（全局查询号） | 同 |
| `row1` | 全局 `j` | 同 |
| 空槽 | `(-1,-1)` | 同 |
| 槽布局 | `[i*k, (i+1)*k)`，`cnt = min(hits,k)` | 同 |
| **查询→批号的映射** | `b = searchsorted(ptr_y, i, 'right') - 1`，钳 `[0, by-1]`；**每核一次二分 + 循环内单调前进** | **`b = upper_bound(ptr_x, i) - 1`，钳 `[0, bx-1]`；每查询一次二分** |
| **空窗守卫** | `if (b < a.bx)` | **`if (bq)`，其中 `bq = (b < a.bx) && (b <= a.by)`** |

最后一行是**必须登记的第二个改动面**（§1.7 第 5 条）：只换指针而不加这个守卫，`bx >= by + 2` 时
`a.py[b]` 会越界读。它在本包的语义里表现为「该查询整段 `(-1,-1)`」，与参照格在该角落**不一致**。

### §1.4 行为矩阵（`hits` = 通过门控与剔除后的候选数）

| 情形 | 本包行为 | 与参照格 `wrap-pxbatch-global-scan` 一致？ |
|---|---|---|
| `hits == 0` | `[i*k,(i+1)*k)` 全写 `(-1,-1)` | 是 |
| `1 <= hits <= k` | 按**扫描序**写前 `hits` 个，尾部补 `(-1,-1)` | 是 |
| `hits > k` | 按扫描序保留前 `k`（**不是**按距离） | 是 |
| `r <= 0` | 不扫，整段 `(-1,-1)`（题面 `:271` 明写「`r = 0` 时无命中」） | 是 |
| `k == 0` | `E = 0`，输出两行空 | 是 |
| `bx <= 1`（`seg = (bx > 1)` 关闭） | 池 = `[0, n)` 纯升序，`yb = 0` | 是（v218 亦如此） |
| `i >= ptr_x[bx]`（查询号超出 x 覆盖范围） | `b` 钳到 `bx-1`，照常扫 | 是（参照格 `clip(b, 0, bx-1)` 同值）✓ 实测 C4 |
| `bx == by` 且 `ptr_x == ptr_y` | 与 v218 **逐字节相同** | 是 ✓ 实测 A 组 7/7 |
| **`b == by`**（`bx == by+1`） | 读 `py[by]`（= `m`，合法端点值） | 是 ✓ 实测 B4/B5 |
| **`b > by`**（`bx >= by+2`） | `bq` 假 ⇒ `xb=0, xe=0, yb=0` ⇒ 整段 `(-1,-1)` | **否**（参照格不置空，且它会读 `py[b]` 越界）✓ 实测 C2/C7 |

### §1.5 硬约束自检

| 约束 | 本包做法 |
|---|---|
| 不动态分配 | 只多两个 `int64_t`（`lo`/`hi`）+ 一个 `bool`，全在寄存器/标量栈；无 `new`/`malloc`/`std::vector` |
| 不新增头文件 | `#include` 一行未动（上传面只允许 4 类文件，自造头文件会编译期报错） |
| 无 `PRINTF` / `getenv` | 新代码零打印、零环境读取（`pack_gate A5` 已扫，§4 `S1 PASS`） |
| 单变量 | 8 个上传文件只差 1 个；该文件 6 个 hunk 里 **2 个纯注释**、**4 个是同一件事**（换指针 + 守卫） |
| LF-only | 全部生成走 `io.open(..., newline="\n")`；写完断言无 `\r\n`、无 `0x00–0x1F` 控制字符（`pack_gate A6` 已过，且本 subagent 另做了一次体检，见 §4.5 第 8 条） |
| `workspace_bytes = 0` | `op_host/radius.cpp` 与 v218 逐字节相同 ⇒ `GetWorkspaceSizes(1)[0] = 0` 未动 |

### §1.6 代价（明写在前面，不藏在末尾）

v218 的批号是**摊还**的：每核进循环前二分一次（`searchsorted(py, q0)`），循环内靠
`while ((b+1) < by && py[b+1] <= i) ++b;` 单调前进 ⇒ 全程 `O(log by + m + by)`。
本包改成**每个查询各二分一次** ⇒ `O(m · log₂ bx)`。`bx ≤ 1e6` 时 `log₂ bx ≤ 20`，
与每查询内层那趟 `O(n)` 扫描相比是小量，**但方向上是增加**，不是减少。

⚠️ **本会话没有计时**（没有 µs 读数，也没跑 `benchs`）。这里只写结构性判断，不写任何 µs 数字。

---

## §1.7 自省（逐条自问，含**口径偏差**与不可见条件）

### 1) 是否只改了一件事？

**基本是，但必须诚实登记第二处。** 6 个 hunk 的归属：

| hunk | 内容 | 性质 |
|---|---|---|
| `@@ -12 +12,2 @@` | C7 注释改成 `[v226]` 的说法 | 纯注释（0 指令） |
| `@@ -196 +197 @@` | 去掉「批号从二分起头，之后随 i 单调前进」这句注释 | 纯注释（0 指令） |
| `@@ -199,15 +199,0 @@` | 删掉循环**外**的 `b` 声明 + `searchsorted(py, q0)` 初始化（15 行） | 指令（移除旧机制） |
| `@@ -215,3 +201,19 @@` | 循环**内**新增 `upper_bound(px, i)`（17 行代码 + 6 行注释） | **唯一语义变量** |
| `@@ -228 +230,6 @@` | `const bool bq = …` + `yb` 改用 `bq` 门控 | 防越界守卫（见第 5 条） |
| `@@ -232 +239 @@` | `if (b < a.bx)` → `if (bq)` | 同上，同一个守卫的另一半 |

⇒ 语义变量 = 「落批用 `ptr_x` 还是 `ptr_y`」**一件**；`bq` 是它的**必要安全条件**，
但它确实改变了 `bx >= by+2` 角落的行为（从"越界读"变成"整段空窗"）。**不把它说成"零代价"。**

### 2) 为什么用例 1 一类输入**构造性不可见**（这条最要紧）

判题用例 1 实测 `bx₁ = by₁ = 1`（台账 43 炮的读数推出来的事实，见 `AGENTS.md` §0.0）。

* `bx = 1` ⇒ `ptr_x` 只有一个批，且题面 `:267` 钉死「单 batch 传 `[0, N]`」⇒ `px = [0, N]`；
* `by = 1` ⇒ 同理 `py = [0, M]`；
* 两个指针都只有一个批 ⇒ 二分/lookup 在**任何**实现下都只能返回 `b = 0`；
* `b = 0` ⇒ `xb = px[0] = 0`、`yb = py[0] = 0`、`seg = (bx > 1) = false` ⇒ 窗 = `[0, n)`。

⇒ **两边算出来的 `(b, xb, xe, yb)` 逐位相同**，所以**逐字节相同**。这不是"实测凑巧"，是恒等式。

**结论（必须让读的人记住）**：本包在用例 1 上 Pass **对"落批指针"这一维零信息**。
§3 的 A 组 7 条就是在本地把这条恒等式实测了一遍（其中 2 条 `bx=by=1`、5 条 `bx=by>1`）。

**什么时候才可见？** 需要 `ptr_x != ptr_y`。注意：`ptr_x == ptr_y`（逐字节相同）时
它们的末元素也相等，而题面钉死 `ptr_x[Bx] = N`、`ptr_y[By] = M` ⇒ **`N == M`**。
⇒ A 组全部 `n == m` 是**恒等式的前提**，不是挑选偏差（`build/_v226_abc.log` 末尾就是这么写的）。

### 3) 可见的时候，差在哪？

三个地方会同时动（`build/_v226_abc.log` 的 B1 逐槽原文）：

```
   逐槽证据（查询 i=10）：
     v218: b=0  xf=0   xe=40  yb=0    （b=upper_bound(ptr_y)-1）
     v226: b=1  xf=10  xe=40  yb=20   （b=upper_bound(ptr_x)-1）
     v218 row1[i=10] = [0 1 2 3]
     v226 row1[i=10] = [10 11 12 13]
```

1. **环绕起点变了**（`xf: 0 → 10`）⇒ 扫描序变了 ⇒ 取的 K 个、乃至发射顺序都可能变；
2. **剔除基准变了**（`yb: 0 → 20`）⇒ 「跳过哪个 `j`」变了；
3. 二者都会改 `row1`，`row0` 恒为 `i`（两边都同）。

**④ 附带发现（B4）**：`hits <= k` 时**集合可以完全相同、只有顺序不同**：

```
     v218 row1[i=9] = [20 22 40 1]
     v226 row1[i=9] = [1 20 22 40]
```

这是因为「扫描序 = 从 `xf` 环绕」而 `row1` 按扫描序落槽 ⇒ 起点一换，同一个集合就换个顺序写。
⇒ **本包的分岔不只在"选哪 K 个"，也在"同集合的发射顺序"**（后者在 `hits <= k` 时也会发生）。

### 4) 为什么这一炮不能和「剔除 / 环绕 / 坐标系」那几个包混在一起

* 剔除基准换成全局 `j == i` 是 `v224` 的格；`row1` 写局部号 `j - xb` 是 `v219/v223` 的格；
  环绕顺序本身是 `v218` 的格。**每一格都已被单独打过或正在单独打**。
* 纪律 10：一个改动里混两件事，读数就不可归因。本包的读数值就在于「**只**换指针」——
  若同时把剔除改成全局号，则用例 2 的变化就无法判断来自指针还是来自剔除。
* 所以本包在 `yb` 那一行**故意只改门控、不改公式**：仍是 `py[b]`，只是 `b` 换了来源。
  这一点在 diff 里看得见（`@@ -228 +230,6 @@` 只加了 `bq`，`yb` 的表达式形状没变）。

### 5) `bq` 守卫：唯一一处"必要但会分岔"的补充

行 `234-235`：

```cpp
const bool bq = (b < a.bx) && (b <= a.by);
const int64_t yb = (a.seg && bq) ? a.py[b] : 0;
```

* **为什么必要**：`py` 的合法下标是 `0..by`。`b` 现在由 `ptr_x` 定，取值范围是 `0..bx-1`。
  若 `bx >= by + 2`，就会有查询落进 `b > by` ⇒ `a.py[b]` **越界读**（不是写，但同样是 UB）。
  v218 的守卫 `b < a.bx` 在旧机制下刚好够用（`b <= by-1 < bx` 未必成立，但旧 `b` 的上界是 `by-1`），
  换了指针之后就不够了。
* **为什么它会分岔**：`b > by` 时 `xb = 0, xe = 0` ⇒ 扫描窗为空 ⇒ 该查询整段 `(-1,-1)`。
  参照格 `wrap-pxbatch-global-scan` 在这一格**不置空**（它 `clip(b, 0, bx-1)` 之后照样扫，并且会读 `py[b]` 越界）。
  ⇒ **`bx >= by + 2` 是本包与参照格唯一已知的不一致面。**
* **这一格被覆盖了吗？** `cell_diff` 的 12 条 PLAN **一条都没有**触及（`bx <= by+1` 恒成立，见 §4 的逐条 `bx/by`）。
  唯一覆盖它的是 §3 的 C2/C7（`bx=4, by=1`），实测：v226 整段 `(-1,-1)`、`py[b]` 未被读、无 CANARY。
* **诚实结论**：这是「严格按题面契约（`ptr_x` 定批）」与「不越界读」两个要求撞在一起的产物。
  题面 `:267/:268` 并没有保证 `Bx` 与 `By` 的关系，所以这个角落**在契约上是可能发生的**；
  但它也**可能永远不发生**（若判题机 `bx == by`）。⇒ 记为 §4.5 第 3 条不确定项。

### 6) 边界与残留风险（逐条列，不藏）

| 风险 | 本包行为 | 是否在题面契约内 |
|---|---|---|
| `px[b] > n` | 环绕扫描的 `jend = xb` 会读到 `x` 之外（**越界读**，不是写） | **契约外**：题面 `:267` 要求 `px` 单调不减且 `px[Bx] = N` ⇒ 合法输入下 `px[b] ≤ n` 恒成立。未测。 |
| `bx = 0`（`ptr_x` 只有一个元素） | `b` 保持 0、`seg = false` ⇒ 全量窗，不崩 | **契约外**（`px[Bx] = N > 0` 会违反）。C3 只作鲁棒性探针，**不作正确性主张**。 |
| `k = 0` / `r = 0` | 走原有分支：`E = 0` 空输出 / 整段 `(-1,-1)` | 是 ✓ C5/C6 |
| `m > n`（查询比点还多） | `i >= px[bx]` 时 `b` 钳到 `bx-1`，照常扫 | 契约未禁止；C4 实测不崩、与参照格 0 差 |
| `hits` 超过 `k` | 按扫描序保留前 `k`（题面 `:255` 明写「不按距离」） | 是 |
| `bx >= by + 2` | 整段 `(-1,-1)` | 见第 5 条，**与参照格不一致** |

---

## §2 与基线的完整差异（`--unified=0` 原文 + 逐 hunk 解释）

命令（`git diff --no-index` 在 Windows 上 `rc=1` 表示"有差异"，是正常语义，不是失败；
stderr 的 `warning: LF will be replaced by CRLF` 是本仓 `autocrlf` 的提示，**与文件内容无关**——
两个文件实测都是纯 LF、`\r\n` 计数 0，见 §2.1）：

```
git --no-pager diff --no-index --unified=0 ops/radius/v218-wrapscan/op_kernel/radius.cpp ^
                                        ops/radius/v226-pxbatch/op_kernel/radius.cpp
git --no-pager diff --no-index --numstat （同上两个文件 / 同两个目录）
```

`--numstat`：**`29	22`**（+29 行、−22 行，全部落在 `op_kernel/radius.cpp` 一个文件里）。

`--unified=0` 原文（`build/_v226_04_numstat_diff_u0.txt`，61 行，逐字）：

```
diff --git a/ops/radius/v218-wrapscan/op_kernel/radius.cpp b/ops/radius/v226-pxbatch/op_kernel/radius.cpp
index 592b9b0..8ad5ee1 100644
--- a/ops/radius/v218-wrapscan/op_kernel/radius.cpp
+++ b/ops/radius/v226-pxbatch/op_kernel/radius.cpp
@@ -12 +12,2 @@
-//   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批
+//   C7 [v226] 查询 i 的 x 批号 = upper_bound(ptr_x, i) - 1（钳到 [0, bx-1]）；
+//      x 范围取 ptr_x[b] 起的环绕窗，b 由 ptr_x 定，不是 ptr_y
@@ -196 +197 @@ radius_done:
-// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
+// 一个核负责的查询区间 [q0, q1)
@@ -199,15 +199,0 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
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
-    }
@@ -215,3 +201,19 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        // 批边界只前进：i 单调 ⇒ b 单调
-        while ((b + 1) < a.by && a.py[b + 1] <= i) {
-            ++b;
+        // [v226] 查询 i 落在哪个 **x** 批：对 ptr_x 二分 ⇒ b = upper_bound(ptr_x, i) - 1，
+        //   并钳到 [0, bx-1]（lo 从 0 起、hi = bx-1 ⇒ 结果天然在区间内；bx == 0 时 b = 0）。
+        //   依据 = 题面 L254 自己的括号原文「同一 batch 内即 j = i - ptr_x[b]」——那里写的
+        //   就是 ptr_x，不是 ptr_y。v218 与它之前的炮用的全是 searchsorted(ptr_y)-1，
+        //   这一格一次都没打过（唯一变量只有"落批用哪根指针"）。
+        //   ptr_x 单调不减（题面 L267）⇒ 本二分与参照的 searchsorted(px,i,'right')-1 同值。
+        int64_t b = 0;
+        if (a.bx > 0) {
+            int64_t lo = 0;
+            int64_t hi = a.bx - 1;
+            while (lo < hi) {
+                const int64_t mid = (lo + hi + 1) >> 1;
+                if (a.px[mid] <= i) {
+                    lo = mid;
+                } else {
+                    hi = mid - 1;
+                }
+            }
+            b = lo;
@@ -228 +230,6 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        const int64_t yb = a.seg ? a.py[b] : 0;
+        // [v226] 剔除基准原样取 py[b]（b 是上面新的 ptr_x 批号）：只换"落批用哪根指针"，
+        //   不把剔除改成全局 j == i（那是 v224 的另一个包）。py 的合法下标是 0..by，故
+        //   b == by 时照参照原样读 py[by]（= m，端点值）；只有 b > by（ptr_y 的批数真的
+        //   比 ptr_x 少）才走原有"空窗"退化路径（整段 (-1,-1)），不越界读 py[b]。
+        const bool bq = (b < a.bx) && (b <= a.by);
+        const int64_t yb = (a.seg && bq) ? a.py[b] : 0;
@@ -232 +239 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-            if (b < a.bx) {
+            if (bq) {
```

逐 hunk 读法：

1. **`@@ -12 +12,2 @@`（纯注释）**：v218 的 C7 注释说「`b` 是查询 `i` 在 `ptr_y` 里所属的批」。
   本包把它改写为真实语义。**0 条指令差**，但它是"这一炮改了哪一维"的唯一自描述，所以保留。

2. **`@@ -196 +197 @@`（纯注释）**：原来那句「批号从二分起头，之后随 `i` 单调前进（`O(B + 查询数)`）」
   描述的是**摊还**机制，本包已改成每查询二分 ⇒ 这句必须删掉，否则注释说谎。

3. **`@@ -199,15 +199,0 @@`（−15 行，移除旧机制）**：删的是循环**外**的
   `int64_t b = 0;` + `if (a.by > 0) { … searchsorted(py, q0) … }`。
   ⚠️ 注意 `b` 的**声明位置**从"循环外"挪到了"循环内"（见 hunk 4）——
   这是本包唯一一处结构变化，也是 §1.6 那条代价的来源。

4. **`@@ -215,3 +201,19 @@`（−3 / +19，唯一语义变量）**：删掉循环内的单调前进
   `while ((b+1) < a.by && a.py[b+1] <= i) ++b;`，换成对 `ptr_x` 的 `upper_bound`。
   两个细节值得指出：
   * `lo` 从 **0** 起、而不是从 `a.px[0]` 或上一次的 `b` 起 ⇒ 天然钳在 `[0, bx-1]`，
     **不需要额外的 `clip`**（这也是为什么 `bx == 0` 时 `b` 保持 0 而不是 -1）；
   * 用 `<=` 而不是 `<` ⇒ 语义是 `upper_bound - 1`（右界包含），与参照格的
     `searchsorted(px, i, side='right') - 1` **逐值相同**；若误写成 `<` 就会变成 `lower_bound`，
     在 `px[b] == i` 时把查询分到**前**一个批 —— 这是一个容易写错、且 `bx=by=1` 时看不出来的点。

5. **`@@ -228 +230,6 @@`（−1 / +6，守卫）**：`yb` 的表达式**形状没变**（仍是 `a.py[b]`），
   只把门控从 `a.seg` 换成 `(a.seg && bq)`，并新增 `bq` 的定义。⇒ 剔除基准没被改，
   这是"单变量"的关键证据。

6. **`@@ -232 +239 @@`（守卫的另一半）**：`if (b < a.bx)` → `if (bq)`，
   使空窗退化路径与 `yb` 的门控**共用同一个条件**（否则会出现"`yb` 用了 `py[by]` 但窗是空的"这种半开状态）。

### §2.1 另 7 个上传文件逐字节相同的证据（md5 现场重算）

| 文件 | md5 | 字节 | 行 | CRLF | 与 v218 逐字节相同 |
|---|---|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | 390 | 21 | 0 | **是** |
| `README.md` | `3C478C6942438C923034115991C73624` | 391 | 12 | 0 | **是** |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | 599 | 24 | 24 | **是**（v218 同 24 处 CRLF，基线自带的，与本包无关） |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 | 128 | 0 | **是**（⇒ `workspace_bytes = 0` 未动） |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 293 | 14 | 0 | **是** |
| `op_kernel/radius.cpp` | `EE7D1329983569369743E44CDBFB07B3` | 16011 | 342 | 0 | **否（唯一变量）**；v218 是 `B2B1D4F8AA337BFDFD45E0F6627F824A` / 15040 B / 320 行 |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 | 20 | 0 | **是** |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 | 13 | 0 | **是** |
| `NOTES.md` | —（本文件，**不上传**） | — | — | — | 否（自写文档，不在 `UPLOAD_8` 里，也不参与 `S2` 的字节和） |

⇒ 8 个上传文件里**逐字节相同的有 7 个**，唯一差异文件是 `op_kernel/radius.cpp`（+971 B）。
8 个上传文件字节和 = **25146 B**（`S2` 现场复算同值，§4），远低于 390 KB 的编译悬崖。

---

## §3 本地对拍（两包真跑，同一 IO 通路、**私有 BUILD 目录**）

### §3.1 环境与纪律

* 脚本：`build/_v226_abc.py`；日志：`build/_v226_abc.log`（189 行，LF）。
* 驱动 = `tools/radius_hostsim.py`（md5 `F4F99CBFB0B6487509D80886DB162AD6`，**本 subagent 未修改**）。
* 参照 = `tools/radius_ref.py` 的**冻结快照** `build/_v226_ref_snapshot.py`
  （md5 `06145A6678880E0653F7366274499986` = 当前 ref 的 md5）⇒ 本会话里 ref 被上游反复改写也不影响本组读数可复现。
* **私有 BUILD 目录**：把 hostsim 复制到 `build/_v226_io/{v218,v226}/tools/`（复制时断言 md5 相同）再各自编译
  ⇒ 得到 `build\_v226_io\v218\build\radius_io.exe` 与 `build\_v226_io\v226\build\radius_io.exe`。
  **共享的 `build/radius_io.exe` 本脚本一次都没读写**（并发纪律；`pre_submit`/`cell_diff` 那两个读数另见 §4，是持 `build/.gate.lock` 跑的）。
* 环境变量与 `tools/cell_diff.py` 的 `env_ok()` 逐字一致：`RADIUS_SEG=1`、`RADIUS_BXMODE=1`、`RADIUS_POLICY=suffixlocal`。
* 判据只用**kernel-vs-kernel 逐字节比对**（v218 exe vs v226 exe）。ref 旁证是**附加**的、可缺失的（C2/C7 就主动跳过）。
* 每个用例还跑了**独立模型**（`model()`，按两边源码各自复算 `b/xf/xe/yb`），
  `模型 v218==got218` / `模型 v226==got226` 全部 `True` ⇒ §3 的 `b/xf` 归因是**验证过的**，不是断言。

日志 `build/_v226_abc.log` 的头部逐字（`私有 exe` 那一行就是"没碰共享 `radius_io.exe`"的凭据）：

```
== v226-pxbatch 本地亲测（A 恒等 / B 分岔 / C 退化）==
hostsim   = tools/radius_hostsim.py            md5 = F4F99CBFB0B6487509D80886DB162AD6
ref 快照  = build/_v226_ref_snapshot.py        md5 = 06145A6678880E0653F7366274499986（只作旁证）
v218 kernel = ops/radius/v218-wrapscan/...     md5 = B2B1D4F8AA337BFDFD45E0F6627F824A
v226 kernel = ops/radius/v226-pxbatch/...      md5 = EE7D1329983569369743E44CDBFB07B3
env = RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal（与 cell_diff.env_ok() 逐字一致）

[build] v218  exe = build\_v226_io\v218\build\radius_io.exe    md5(kernel)=b2b1d4f8aa337bfdfd45e0f6627f824a
[build] v226  exe = build\_v226_io\v226\build\radius_io.exe    md5(kernel)=ee7d1329983569369743e44cdbfb07b3
私有 exe：build\_v226_io\v218\build\radius_io.exe / build\_v226_io\v226\build\radius_io.exe（共享 build/radius_io.exe 未被本脚本读写）

```

### §3.2 A 组：`ptr_x == ptr_y` ⇒ 必须**逐字节相同**

用例 7 条（含 `bx=by=1` 两条、`bx=by>1` 五条）：

```
[A] A1_bxby1_dense_k32       n=12 m=12 d=2 k=32 r=10 ign=0 f32 bx=1 by=1 px=[0 12] py=[0 12]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A2_bxby1_f16_ign         n=60 m=60 d=3 k=8 r=1 ign=1 f16 bx=1 by=1 px=[0 60] py=[0 60]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A3_bxby3_dense           n=80 m=80 d=2 k=4 r=1 ign=0 f32 bx=3 by=3 px=[0 26 53 80] py=[0 26 53 80]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A4_bxby3_ign             n=40 m=40 d=2 k=6 r=1.5 ign=1 f32 bx=3 by=3 px=[0 15 27 40] py=[0 15 27 40]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A5_bxby2_d3              n=200 m=200 d=3 k=8 r=0.6 ign=0 f32 bx=2 by=2 px=[0 110 200] py=[0 110 200]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A6_bxby5_tiny            n=8 m=8 d=2 k=2 r=10 ign=0 f32 bx=5 by=5 px=[0 1 3 4 6 8] py=[0 1 3 4 6 8]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差

[A] A7_bxby4_emptybatch      n=30 m=30 d=2 k=5 r=1.2 ign=1 f32 bx=4 by=4 px=[0 0 15 15 30] py=[0 0 15 15 30]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
```

A7 特意带**空 batch**（`px=[0 0 15 15 30]`，题面 `:271` 允许"空 batch，`ptr` 相邻元素相等"）
⇒ 二分在相等元素上仍返回唯一值，两边同值。

### §3.3 B 组：`ptr_x != ptr_y` ⇒ 必须**真分岔**（含逐槽证据）

B1 是任务书点名的那条（`n=m=40, ptr_x=[0,10,25,40], ptr_y=[0,20,30,40]`）。
B4 与 B5 的 `b` 会取到 `by`（`bx == by+1`）⇒ **实测了"读 `py[by]`（合法端点）"这条路径**。
B4 还额外给出「同集合、不同顺序」的证据（见 §1.7 第 3 条第 ④ 点）。

```
[B] B1_n40_px1025_py2030     n=40 m=40 d=2 k=4 r=10 ign=0 f32 bx=3 by=3 px=[0 10 25 40] py=[0 20 30 40]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=60
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     逐槽证据（查询 i=10）：
       v218: b=0  xf=0  xe=40  yb=0   （b=upper_bound(ptr_y)-1）
       v226: b=1  xf=10  xe=40  yb=20   （b=upper_bound(ptr_x)-1）
       v218 row1[i=10] = [0 1 2 3]
       v226 row1[i=10] = [10 11 12 13]
       不同槽（前 3 个）：
         slot 40   v218=(10,0)  v226=(10,10)
         slot 41   v218=(10,1)  v226=(10,11)
         slot 42   v218=(10,2)  v226=(10,12)

[B] B2_n60m40_d3             n=60 m=40 d=3 k=3 r=9 ign=0 f32 bx=3 by=3 px=[0 20 45 60] py=[0 15 30 40]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=45
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     逐槽证据（查询 i=15）：
       v218: b=1  xf=20  xe=60  yb=15   （b=upper_bound(ptr_y)-1）
       v226: b=0  xf=0  xe=60  yb=0   （b=upper_bound(ptr_x)-1）
       v218 row1[i=15] = [20 21 22]
       v226 row1[i=15] = [0 1 2]
       不同槽（前 3 个）：
         slot 45   v218=(15,20)  v226=(15,0)
         slot 46   v218=(15,21)  v226=(15,1)
         slot 47   v218=(15,22)  v226=(15,2)

[B] B3_bx2_by3               n=50 m=18 d=2 k=4 r=1.5 ign=0 f32 bx=2 by=3 px=[0 25 50] py=[0 6 12 18]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=40
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     逐槽证据（查询 i=6）：
       v218: b=1  xf=25  xe=50  yb=6   （b=upper_bound(ptr_y)-1）
       v226: b=0  xf=0  xe=50  yb=0   （b=upper_bound(ptr_x)-1）
       v218 row1[i=6] = [38 41 43 45]
       v226 row1[i=6] = [8 11 12 14]
       不同槽（前 3 个）：
         slot 24   v218=(6,38)  v226=(6,8)
         slot 25   v218=(6,41)  v226=(6,11)
         slot 26   v218=(6,43)  v226=(6,12)

[B] B4_bx3_by2               n=50 m=18 d=2 k=4 r=1.5 ign=0 f32 bx=3 by=2 px=[0 17 34 50] py=[0 9 18]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=24
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     逐槽证据（查询 i=9）：
       v218: b=1  xf=17  xe=50  yb=9   （b=upper_bound(ptr_y)-1）
       v226: b=0  xf=0  xe=50  yb=0   （b=upper_bound(ptr_x)-1）
       v218 row1[i=9] = [20 22 40 1]
       v226 row1[i=9] = [1 20 22 40]
       不同槽（前 3 个）：
         slot 36   v218=(9,20)  v226=(9,1)
         slot 37   v218=(9,22)  v226=(9,20)
         slot 38   v218=(9,40)  v226=(9,22)

[B] B5_bx4_by3_ign_f16       n=64 m=16 d=2 k=2 r=2 ign=1 f16 bx=4 by=3 px=[0 16 32 48 64] py=[0 8 12 16]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=16
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     逐槽证据（查询 i=8）：
       v218: b=1  xf=16  xe=64  yb=8   （b=upper_bound(ptr_y)-1）
       v226: b=0  xf=0  xe=64  yb=0   （b=upper_bound(ptr_x)-1）
       v218 row1[i=8] = [19 32]
       v226 row1[i=8] = [14 19]
       不同槽（前 3 个）：
         slot 16   v218=(8,19)  v226=(8,14)
         slot 17   v218=(8,32)  v226=(8,19)
         slot 18   v218=(9,19)  v226=(9,14)
```

**读这两处时要小心（诚实标注）：**

* **B4 的 `row1` 集合完全相同**（`{1,20,22,40}`），差的只有顺序 ⇒ 分岔是真的，但**不是"选错了点"**，
  而是"同集合的发射顺序随扫描起点变"。这类用例不能用来论证"选的 K 个不同"。
* **B5 的 `slot 18` 不属于查询 `i=8`**：`k=2` ⇒ `i=8` 的槽是 `16,17`，`slot 18` 是 `i=9` 的第一个槽。
  脚本的"前 3 个不同槽"是**全文件**前 3 个，跨了查询边界。`i=8` 本身的两个槽（16/17）已经足以证明分岔。

### §3.4 C 组：退化必须**不崩**（`rc=0` / 无 `CANARY` / 无 `424242`·`777` 残留）

哨兵是**编译进 exe 的**，不是我另加的：`tools/radius_hostsim.py:317-319`
`PAD = 64`、`std::vector<int64_t> big(2*E + 2*PAD, 424242)`、`out.assign(2*E, 777)`，
检查在 `:351-353`，命中就打印 `CANARY 越界写` 并令 `main` 返回 1。
⇒ **`rc = 0` 且残留计数 0** 就是"没写到槽区之外 32 B"的证明（两端各 512 B 哨兵 ≫ 32 B）。

```
[C] C1_bx1_by3_segOFF        n=30 m=18 d=2 k=4 r=2 ign=0 f32 bx=1 by=3 px=[0 30] py=[0 6 12 18]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 82 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     退化统计: bx=1 by=3  v226 的 ptr_x 批号集合=[0]  b>by（bq 守卫置空窗）的查询数=0/18

[C] C2_bx4_by1_guardON       n=40 m=36 d=2 k=4 r=9 ign=0 f32 bx=4 by=1 px=[0 10 20 30 40] py=[0 36]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=104
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: 跳过（bmax=3 > by=1，本包在该角落有 bq 守卫空窗，见 C7）
     退化统计: bx=4 by=1  v226 的 ptr_x 批号集合=[0, 1, 2, 3]  b>by（bq 守卫置空窗）的查询数=16/36
       例：i=20（b=2 > by=1）v226 row0=[-1 -1 -1 -1] row1=[-1 -1 -1 -1]  v218 row1=[1 2 3 4]  ⇒ 该查询整段 (-1,-1) 且 py[b] 未被读

[C] C3_bx0                   n=20 m=8 d=2 k=4 r=9 ign=0 f32 bx=0 by=2 px=[0] py=[0 4 8]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     退化统计: bx=0 by=2  v226 的 ptr_x 批号集合=[0]  b>by（bq 守卫置空窗）的查询数=0/8

[C] C4_i_beyond_px_bx        n=8 m=16 d=2 k=3 r=9 ign=0 f32 bx=3 by=3 px=[0 3 5 8] py=[0 5 11 16]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=24
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     退化统计: bx=3 by=3  v226 的 ptr_x 批号集合=[0, 1, 2]  b>by（bq 守卫置空窗）的查询数=0/16

[C] C5_k0                    n=20 m=6 d=2 k=0 r=9 ign=0 f32 bx=2 by=2 px=[0 10 20] py=[0 3 6]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     退化统计: bx=2 by=2  v226 的 ptr_x 批号集合=[0]  b>by（bq 守卫置空窗）的查询数=0/6

[C] C6_r0                    n=20 m=6 d=2 k=4 r=0 ign=0 f32 bx=2 by=2 px=[0 10 20] py=[0 3 6]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     退化统计: bx=2 by=2  v226 的 ptr_x 批号集合=[0]  b>by（bq 守卫置空窗）的查询数=0/6

[C] C7_bx4_by1_guard2        n=20 m=18 d=2 k=2 r=9 ign=1 f32 bx=4 by=1 px=[0 5 10 15 20] py=[0 18]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=26
     same(逐字节)=False   模型 v218==got218:True  v226==got226:True
     ref 旁证: 跳过（bmax=3 > by=1，本包在该角落有 bq 守卫空窗，见 C7）
     退化统计: bx=4 by=1  v226 的 ptr_x 批号集合=[0, 1, 2, 3]  b>by（bq 守卫置空窗）的查询数=8/18
       例：i=10（b=2 > by=1）v226 row0=[-1 -1] row1=[-1 -1]  v218 row1=[0 1]  ⇒ 该查询整段 (-1,-1) 且 py[b] 未被读

[C] C8_n1m1                  n=1 m=1 d=2 k=1 r=1 ign=0 f32 bx=1 by=1 px=[0 1] py=[0 1]
     rc218=0 rc226=0 canary218=clean canary226=clean  越界/漏写值(424242/777)命中 0/0 个  不同槽数=0
     same(逐字节)=True   模型 v218==got218:True  v226==got226:True
     ref 旁证: v218 vs wrap-attrlocal-global-scan       = 0 差 ; v226 vs wrap-pxbatch-global-scan = 0 差
     退化统计: bx=1 by=1  v226 的 ptr_x 批号集合=[0]  b>by（bq 守卫置空窗）的查询数=0/1
```

**C 组两个诚实标注：**

1. **C2/C7 是这一轮特意加大 `m` 重做的**。第一版 `C2` 用 `m=10`（`px=[0,14,27,40]`）、`C7` 用 `m=4`，
   结果所有查询的 `b` 都还是 0，`bq` 守卫**一次都没命中**、`same=True` ——
   那是"读数看起来绿、但分支压根没跑"的典型假绿（纪律 8.5）。
   现在 `C2` 有 **16/36**、`C7` 有 **8/18** 个查询真的落在 `b > by`，输出整段 `(-1,-1)`，
   且 `py[b]` 未被读（否则 `b=2 > by=1` 必然是越界读）。
2. **C1 的 `v218 vs wrap-attrlocal-global-scan = 82 差` 不是本包的问题**：
   `bx=1, by=3` 时 `seg = (bx>1) = false` ⇒ 底座（v218 与本包都一样）走全量窗，
   而参照格 `batch='py'` 会把 `b >= bx` 的查询置空。这个偏差**在 v218 上就存在**，
   本包把它修掉了一半（`v226 vs wrap-pxbatch-global-scan = 0 差`），
   但"`bx=1` 而 `by>1`"这种形状**在题面契约下是合法的**（`ptr_x` 单批传 `[0,N]`，`ptr_y` 可以多批）。
   ⇒ 记入 §4.5。

### §3.5 三组判决（`build/_v226_abc.log` 末尾逐字）

```
==============================================================================
A 判据：ptr_x == ptr_y ⇒ 两包输出**逐字节相同**（same=True）
  A 组 7 条：same=True 的 7 条；same=False 的 0 条 
  含 bx=by=1 的 2 条、含 bx=by>1 多批的 5 条

B 判据：ptr_x != ptr_y ⇒ 两包**必须真分岔**（same=False 且槽位内容不同）
  B 组 5 条：same=False 且不同槽>0 的 5 条；未分岔 0 条 

C 判据：退化不崩（rc=0 / 无 CANARY / 无 424242、777 残留）
  C1_bx1_by3_segOFF      rc=0/0 canary=clean/clean 残留=0/0 same=True   （预期 same=True ⇒ 符合）
  C2_bx4_by1_guardON     rc=0/0 canary=clean/clean 残留=0/0 same=False
  C3_bx0                 rc=0/0 canary=clean/clean 残留=0/0 same=True   （预期 same=True ⇒ 符合）
  C4_i_beyond_px_bx      rc=0/0 canary=clean/clean 残留=0/0 same=False
  C5_k0                  rc=0/0 canary=clean/clean 残留=0/0 same=True 
  C6_r0                  rc=0/0 canary=clean/clean 残留=0/0 same=True 
  C7_bx4_by1_guard2      rc=0/0 canary=clean/clean 残留=0/0 same=False
  C8_n1m1                rc=0/0 canary=clean/clean 残留=0/0 same=True 
  C 组 8 条：全绿 8 条；坏 0 条 

==============================================================================
RESULT: PASS —— A 恒等 / B 分岔 / C 退化 三组全部达标

附：A 组为什么必然 n == m —— ptr_x 与 ptr_y 若逐字节相等，则它们的末元素也相等，
    而题面钉死 ptr_x[Bx] = N、ptr_y[By] = M ⇒ N == M。故 A 组用例全部 n == m，
    这不是挑选偏差，是恒等式本身的前提。
```

**这组读数证明的是「这一维在本地跑得起来、且确实能分岔」，不证明「语义对」。**
语义对与否只有判题机的 `precision = 1.0` 能定（§4.5）。

---

## §4 门禁与 `cell_diff`（本文档落盘前的读数）

### §4.1 门禁 —— 注意：lead 的旧日志与当前文件不是同一个 kernel

`build/_v226_04_gate.log`（03:45）逐字：

```
== 提交前门禁: ops/radius/v226-pxbatch (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25049 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: dev/null, op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-pxbatch-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-pxbatch-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
exit=0
```

⚠️ **`S2 = 25049 B` 与当前 8 个上传文件字节和 `25146 B` 差 97 B。**
`tools/pre_submit.py:91` 就是 `sum((vdir / f).stat().st_size for f in UPLOAD_8)`，
而 `UPLOAD_8`（`:40-45`）的其它 7 个文件与 v218 **逐字节相同**（§2.1）
⇒ 那次门禁量到的是 **`radius.cpp = 15914 B`**，不是现在要上传的 **16011 B**（md5 `ee7d1329…`）。
⇒ **旧 `PASS` 结论不能算作对当前文件的读数**（虽然它的 `S6` 结论事后被证明是对的）。

⇒ 本 subagent 按并发纪律**先抢 `build/.gate.lock` 再重跑**（`O_CREAT|O_EXCL`，3 s 轮询，跑完释放），
日志 `build/_v226_04_gate_rerun.log`（脚本 `build/_v226_gate_rerun.py`），逐字：

```
== v226-pxbatch 门禁重跑（持 build/.gate.lock，等锁 0.0s）==
时间 = 2026-11-18 04:15:25
命令 = python tools/pre_submit.py ops/radius/v226-pxbatch --base ops/radius/v218-wrapscan
跑之前 md5：
  tools/pre_submit.py                            92dc895f11943a71dd63368e517f03a7
  tools/cell_diff.py                             7a8a31cdfcd09adb479a368b35b1131f
  tools/radius_ref.py                            06145a6678880e0653f7366274499986
  tools/radius_hostsim.py                        f4f99cbfb0b6487509d80886db162ad6
  ops/radius/v226-pxbatch/op_kernel/radius.cpp   ee7d1329983569369743e44cdbfb07b3
8 个上传文件字节和（本脚本现场算）= 25146 B

---- stdout/stderr 逐字 ----
== 提交前门禁: ops/radius/v226-pxbatch (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25146 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: dev/null, op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-pxbatch-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-pxbatch-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
---- 逐字结束 ----
rc = 0
跑之后 md5 漂移的文件 = 无（工具在跑的过程中没被并发改写）
exit = 0
```

**这次 `S2 = 25146 B` 与现场复算一致 ⇒ 这一份 PASS 才真正对应 `EE7D1329…` 那个 16011 B 的文件。**
`S3` 里那个 `dev/null` 是 `pre_submit` 列"新增文件"时的一个格式产物
（本包没有任何 `dev/null` 文件，`UPLOAD_8` 现场齐备），不影响结论。
`S6` 的这条分支内部驱动的是 `tools/cell_diff.py` ⇒ **下面 §4.2 的语义判定是持锁、用当前 ref 重算过的**。

### §4.1b 门禁再重跑（上游把 ref 又加了 5 格：64 → **69**，2026-11-18 10:32）

`tools/radius_ref.py` 在本包落盘后仍在被上游扩格（`3d64739d…` 62 格 → `06145a66…` 64 格 →
**`7451a646e7c85c8993f1444273626ff2` 69 格**）。同一条命令（持锁）又跑了一次，
`build/_v226_04_gate.log` 被覆盖为最新读数，逐字：

```
== 提交前门禁: ops/radius/v226-pxbatch (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25146 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-pxbatch-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-pxbatch-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

- `S2 = 25146 B` 与现场一致 ⇒ 这次量的就是 `ee7d1329…` / 16011 B 那个文件；
- `S3` 这次列出 `NOTES.md` 与 `op_kernel/radius.cpp` 两个名字：**`NOTES.md` 是本文档，不在 `UPLOAD_8` 里**，
  所以 8 个上传文件里真正变的仍只有 kernel（上传清单 = 4 个 `op_*` 源文件 + 2 个 CMake + README + 根 CMake，
  见 §2.1 的 md5 表）；`S2` 的字节和也印证了这一点；
- `S4` 的 64/519 与 62 格时代**一模一样**（那是 hostsim 本地 519 条用例上的字面参考分歧，与格数无关），
  它不阻断，语义证据以 `S6` 为准。

### §4.2 `cell_diff`（持锁重跑三次：ref 62 / 64 / **69** 格，结论一致）

#### §4.2a 最新一次（ref 69 格，2026-11-18 10:34，脚本 `build/_v226_celldiff_now.py`）

跑之前 md5（跑完复算，**漂移 = 无**），日志头部逐字：

```
== v226-pxbatch cell_diff（当前 ref；持 build/.gate.lock，等锁 0.0s）==
时间 = 2026-11-18 10:34:50
命令 = python tools/cell_diff.py --kernel ops/radius/v226-pxbatch/op_kernel/radius.cpp --strict-on-implemented --verbose
跑之前 md5：
  tools/cell_diff.py                             7a8a31cdfcd09adb479a368b35b1131f
  tools/radius_ref.py                            7451a646e7c85c8993f1444273626ff2
  tools/radius_hostsim.py                        f4f99cbfb0b6487509d80886db162ad6
  ops/radius/v226-pxbatch/op_kernel/radius.cpp   ee7d1329983569369743e44cdbfb07b3
ref 格数 = 69   目标格 wrap-pxbatch-global-scan 存在 = True
目标格定义 = {'name': 'wrap-pxbatch-global-scan', 'window': 'wrap', 'excl': 'attrlocal', 'jframe': 'global', 'order': 'scan', 'beyond': 'empty', 'batch': 'px', 'start': 'px', 'fill': -1, 'note': 'query batch mapped with ptr_x (L254 parenthesis)'}
```

目标格定义与 62/64 格时代**逐字相同** ⇒ 上游加的 5 格没有改动本格的语义。

12 条用例（`--strict-on-implemented --verbose`）逐字，**12/12 `mism=0`**：

```
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=full-none-global-scan              mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=full-global-global-scan            mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=wrap-pxbatch-global-scan           mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=wrap-pxbatch-global-scan           mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5    best=wrap-pxbatch-global-scan           mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=full-none-global-scan              mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=full-global-global-scan            mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=full-none-global-scan              mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1    best=full-none-global-scan              mism=0
```

汇总表前 6（累计错元素，升序）：

```
  wrap-pxbatch-global-scan                        0
  full-attr-global-scan                          56
  full-attrlocal-global-scan                     56
  closed-pxbatch-global-scan                     86
  full-none-global-scan                         119
  wrap-attrlocal-local-scan                     120
```

末尾逐字：`实现语义 = wrap-pxbatch-global-scan`、`cell_diff rc = 0`、`跑之后 md5 漂移的文件 = 无`。
完整日志：`build/_v226_03_cell_diff_now.log`（69 格 / 全部 69 行汇总表）。

同一份日志里**所有 `wrap` 窗的格子**（17 条，逐字；本包 0，其余全在 120 以上）：

```
  wrap-attrlocal-local-scan                     120
  wrap-attrlocal-local-scanidx                  139
  wrap-attrlocal-global-scanidx                 271
  wrap-attrlocal-global-scan                    308
  wrap-pystart-global-scan                      308
  wrap-attr-global-scan                         308
  wrap-attrlocal-global-scan-lt                 308
  wrap-equalbatch-global-scan                   308
  wrap-nextstart-global-scan                    347
  wrap-global-global-scan                       426
  wrap-pxbatch-global-distidx                   737
  wrap-attrlocal-global-distidx                 761
  wrap-attrlocal-local-distidx                  796
  wrap-attrlocal-global-scan-lastk              809
  wrap-attrlocal-global-dist                    821
  wrap-attrlocal-global-scan-localslot         1008
```

**唯一性没变**：累计 `0` 的格仍然只有本格，第二近 `56`（`full-attr-global-scan` /
`full-attrlocal-global-scan`），同 `wrap` 窗最近的是 `wrap-attrlocal-local-scan = 120`（换 `row1` 坐标系的 v219），
再往下才是 `wrap-pystart-global-scan = 308`（另一炮）与 `wrap-pxbatch-global-distidx = 737`（同"落批用 `ptr_x`"、只换"选哪 K 个"）。
⇒ 在 `wrap` 窗内部，本格与第二名的差距是 **120**（不是并列、不是靠别的格遮掩）。

#### §4.2b 前两次读数（ref 62 格 / 64 格）

`build/_v226_03_cell_diff.log`（lead 的旧日志，ref `3d64739d…` / 62 格）与
`build/_v226_03_cell_diff_rerun.log`（本 subagent，ref `06145a66…` / **64 格**）
**12 条用例逐行完全相同**，只有汇总表多了两格。以下是**重跑版**逐字（`--verbose`）：

```
== v226-pxbatch cell_diff 重跑（持 build/.gate.lock，等锁 0.0s）==
时间 = 2026-11-18 04:16:58
命令 = python tools/cell_diff.py --kernel ops/radius/v226-pxbatch/op_kernel/radius.cpp --verbose
跑之前 md5：
  tools/cell_diff.py                             7a8a31cdfcd09adb479a368b35b1131f
  tools/radius_ref.py                            06145a6678880e0653f7366274499986
  tools/radius_hostsim.py                        f4f99cbfb0b6487509d80886db162ad6
  ops/radius/v226-pxbatch/op_kernel/radius.cpp   ee7d1329983569369743e44cdbfb07b3

---- stdout/stderr 逐字 ----
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=full-none-global-scan              mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=full-global-global-scan            mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=wrap-pxbatch-global-scan           mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=wrap-pxbatch-global-scan           mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5  best=wrap-pxbatch-global-scan           mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=full-none-global-scan              mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=full-global-global-scan            mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=full-none-global-scan              mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1  best=full-none-global-scan              mism=0

语义格比对（全 12 个用例的错元素总数，升序）
  cell                                     mismatch
  wrap-pxbatch-global-scan                        0
  full-attr-global-scan                          56
  full-attrlocal-global-scan                     56
  closed-pxbatch-global-scan                     86
  full-none-global-scan                         119
  wrap-attrlocal-local-scan                     120
  wrap-attrlocal-local-scanidx                  139
  suffix-attrlocal-local-scan                   141
  closed-attrlocal-local-scan                   181
  full-local-global-scan                        186
  full-global-global-scan                       196
  suffix-none-local-scan                        198
  closed-none-local-scan                        238
  suffix-global-local-scan                      248
  closed-global-local-scan                      270
  wrap-attrlocal-global-scanidx                 271
  wrap-attrlocal-global-scan                    308
  wrap-pystart-global-scan                      308
  wrap-attrlocal-global-scan-lt                 308
  wrap-equalbatch-global-scan                   308
  full-attrlocal-local-scan                     313
  suffix-local-local-scan                       316
  suffix-attrlocal-global-pystart               327
  suffix-attr-global-scan                       331
  suffix-attrlocal-global-scan                  331
  suffix-equalbatch-globalj                     331
  closed-local-local-scan                       339
  closed-attr-global-scan                       371
  closed-attrlocal-global-scan                  371
  closed-equalbatch-globalj                     371
  full-none-local-scan                          376
  suffix-none-global-scan                       394
  beyond-clamp-last                             410
  full-global-local-scan                        428
  full-local-local-scan                         429
  closed-none-global-scan                       434
  beyond-empty                                  434
  suffix-local-global-scan                      447
  suffix-global-global-scan                     448
  closed-global-global-scan                     470
  closed-local-global-scan                      471
  wrap-pxbatch-global-distidx                   737
  wrap-attrlocal-global-distidx                 761
  wrap-attrlocal-local-distidx                  796
  full-none-global-dist                         821
  wrap-attrlocal-global-dist                    821
  suffix-attrlocal-global-dist                  823
  full-none-local-dist                          828
  full-global-global-dist                       835
  full-local-global-dist                        838
  full-global-local-dist                        839
  full-local-local-dist                         843
  suffix-none-local-dist                        850
  suffix-none-global-dist                       855
  suffix-global-local-dist                      861
  suffix-local-local-dist                       865
  suffix-global-global-dist                     866
  closed-none-local-dist                        868
  suffix-local-global-dist                      869
  closed-none-global-dist                       874
  closed-global-local-dist                      878
  closed-local-local-dist                       883
  closed-global-global-dist                     884
  closed-local-global-dist                      889

实现语义 = wrap-pxbatch-global-scan
---- 逐字结束 ----
跑之后 md5 漂移的文件 = 无
cell_diff rc = 0
```

**读法（只看累计列）：**

* 逐条看时 `case00/01/07/08/11` 的 `best=` 是别的格 —— 这 5 条是 `bx == by` 且多为单批的用例，
  多格并列 0 差，"落批用哪根指针"在它们身上**不可分辨**（正是 §1.7 第 2 条的恒等式）。
  `case04/05/06` 才是真正把本格拉出来的三条（`bx != by` 或 `px != py`）。
* 12 条**累计**为 0 的格**只有** `wrap-pxbatch-global-scan`。
  第二名 `full-attr-global-scan` / `full-attrlocal-global-scan` 都是 **56**；
  同 `wrap` 窗里最近的竞争格 `wrap-pxbatch-global-distidx` 差 **737**（`scan` vs `distidx`），
  `wrap-attrlocal-global-scan`（即 v218 的格，`batch='py'`）差 **308**。
  ⇒ 唯一性有 308 倍量级的间隔，不是并列取胜。
* 12 条 PLAN 的 `bx/by`：`(1,1) (1,1) (2,2) (3,3) (2,3) (3,2) (4,4) (2,2) (2,2) (2,2) (5,5) (1,1)`
  ⇒ **最大 `bx - by` 是 1**（`case05` 的 `(3,2)`）⇒ **`bq` 守卫在 `cell_diff` 里从未被触发**。
  这一格只有 §3 的 C2/C7 覆盖。

---

## §4.5 自省复盘 / 不确定项（写给下一个人，也写给我自己）

### 已确定（有本地实测支撑）

1. 本包与目标格 `wrap-pxbatch-global-scan` **逐元素全等**：`cell_diff` 12/12 `mism=0`，
   累计 0 唯一，第二近 56、同窗最近 737。**在两个 ref 版本（62 格 / 64 格）上结论一致。**
2. 门禁对**真正要上传的那个文件**（16011 B / `EE7D1329…`）是 `RESULT: PASS 可以提交`，
   `S2 = 25146 B` 与现场复算一致（§4.1）。旧的 25049 B 那份是针对 15914 B 的旧 kernel，已作废。
3. 与底座的差异**只在"落批用哪根指针"**：7 个上传文件逐字节相同；kernel 6 个 hunk 里 2 个纯注释、
   4 个是同一件事（换指针 + 它的必要守卫）。
4. `ptr_x == ptr_y` 时两包**逐字节相同**（A 组 7/7，含 `bx=by=1` 与 `bx=by>1`、空 batch、fp16）；
   `ptr_x != ptr_y` 时**必然分岔**（B 组 5/5，含逐槽 `b/xf/yb` 证据，且独立模型对两边全部 `True`）。
5. 退化不崩：`bx=1/ by>1`、`bx>1/ by=1`、`bx=0`、`i` 超出 `ptr_x[bx]`、`k=0`、`r=0`、`n=m=1`
   全部 `rc=0`、`CANARY` 干净、`424242`/`777` 残留 0（C 组 8/8）。
6. `bq` 守卫分支**真的被执行过**：C2 有 16/36、C7 有 8/18 个查询落在 `b > by`，输出整段 `(-1,-1)`，
   且 `py[b]` 未被读（否则 `b=2 > by=1` 必然越界）。

### 不确定（必须让读的人自己判断）

1. **用例 1 上本包构造性不可见**（§1.7 第 2 条）。`bx₁ = by₁ = 1` ⇒ 两边都只能得 `b = 0`。
   ⇒ 本包若 Pass 用例 1，**对"落批指针"零信息**，别把它当成支持证据；
   **有用信息只可能来自多批用例**（用例 2 及以后）。
2. **`bx >= by + 2` 与参照格不一致**（§1.7 第 5 条）。这是"严格按 `ptr_x` 定批"与"不越界读 `py[b]`"
   撞出来的产物。`cell_diff` 的 12 条 PLAN 最大 `bx - by = 1`，**从未覆盖**；
   题面 `:267/:268` 也没保证 `Bx` 与 `By` 的关系 ⇒ 这一格**可能发生也可能不发生**。
   如果判题机 golden 在该角落**不置空**而是"钳到最后一个 py 批"，本包会在这些查询上错。
3. **本包没有修 `bx==1 && by>1` 的底座偏差**（§3.4 第 2 条）。C1 实测：
   v218 与该格差 **82**，本包差 **0** —— 这是本包"顺带"修对了的一个角落，但
   `seg = (bx > 1)` 这个总开关仍是底座原样（本包没动它）。⇒ 该形状下若判题机要求"逐批"，仍可能错。
4. **没有 µs 读数**（§1.6）。本包在结构上每查询多一次二分，方向上比 v218 略重；
   但没有实测，不作任何速度断言。若判题读数里 µs 变差且 `precision` 未变，先读 §1.6 再谈"是不是包坏了"。
5. **`precision` 只有 `1.0` 能定案。** 中间值只能用来排除方向，不能证明；
   且用例 2 每炮重随机，跨炮比较不受保护（纪律 2）。本包的价值只在"能把 S2 与 S3 分开"这一件事上。
6. **`tools/radius_ref.py` 仍在被上游改写**（本会话内 md5 至少变过 3 次：
   `3d64739d…` → `589d6647…` → `06145a66…`）。§3 的 ref 旁证用的是冻结快照
   `build/_v226_ref_snapshot.py`（= `06145a66…`）；§4.2 是在 `06145a66…` 上持锁重跑的。
   ⇒ 若上游再改，`S6` 的结论**可能**变（例如给某格补上一个与我们逐元素相同的实现）——
   到那时以 `S6` 为准，不要引本文档的旧行。
7. **`i` 超出 `ptr_x[bx]`（C4）时本包与 v218 分岔**（`same=False`），但**两边都与参照格 0 差**
   （C4 的 ref 旁证两行都是 0）。这不是缺陷：题面只钉死 `ptr_x[Bx] = N`，没说"查询号必须落在 `x` 覆盖范围内"；
   两边给出不同答案是因为 `b` 的钳位不同，参照格 `clip` 与我们同值。
8. **文件体检**：`NOTES.md`（本文件）与 §3/§4 引用的全部日志都用 `io.open(..., newline="\n")` 写，
   已断言 `b'\r\n' not in data`、且无 `0x00–0x1F` 控制字符（`\n`/`\t` 除外）。
   `op_host/CMakeLists.txt` 有 24 处 CRLF，**这是 v218 基线自带的**（与本包无关，`pack_gate A6` 只查源文件）。

### 如果读数不是「预期」该怎么办

| 读数 | 读法 | 下一步 |
|---|---|---|
| 用例 2 = `1.0` | **S2 成立**（落批该用 `ptr_x`），用例 3–8 打开 | 收工/转性能；并把 `row1` 坐标系（`v219/v223`）作为下一维 |
| 用例 2 ≈ `0.7125`（与 v218 一字不差） | **S2 被否**：`bx == by` 或 `px == py`，这一维在用例 2 上也是隐形的 | 本包回收；把 `f₀` 的解释权交回 `H_local`（`v219` 那条），去改 `row1` |
| 用例 2 变了但既不是 0.7125 也不是 1.0 | 指针这一维**有作用但没对**：可能只在部分批上对（`bx != by` 的批才对） | 下一发单独查 `bx==by` vs `bx!=by` 的分段精度 |
| 用例 1 变 WA | 说明用例 1 **不是** `bx=by=1`（与台账 43 炮的推断冲突） | 先当仪器用：记下这个读数去反推 `bx₁/by₁`，**不要**改语义 |
| 用例 1 RE / 超时 | 与语义无关，先查包（`§1.6` 的二分开销 / 越界） | 回退到 v218 再逐项定位 |

---

## §5 提交读数（2026-11-18 04:32:47，真机判题）

| 项 | 值 |
|---|---|
| sid | `6afcb9f06bd0f9be375813e7` |
| 用例 1 | **Pass `38.810 µs`**（tbest 9.163 µs） |
| 用例 2 | **WA `precision = 0.40625`（`65/160`）`11.053 µs`** |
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
