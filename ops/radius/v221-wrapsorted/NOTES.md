# v221-wrapsorted —— 04 Radius：环绕扫描 + **输出前按 j 升序**（S4）

> 底座 = `ops/radius/v218-wrapscan`（kernel md5 `b2b1d4f8aa337bfdfd45e0f6627f824a`、15040 B、335 行）。
> 本包 kernel = **md5 `e973ac79fd88014871414f39ab3463cb`、15613 B、346 行**（+573 B / +11 行）。
> 语义格：**`wrap-attrlocal-global-scanidx`**（`cell_diff` 12/12 用例逐元素全等，且是**唯一**全等的格）。
> 一炮未发（用例 1/2 的实测读数留给 lead 发炮后填 §5，本文件**故意不写 §5**）。

---

## §1 语义与假设

### 1.1 唯一变量（这次到底改了什么）

一个查询按**扫描序**（`ptr_x[b]` 起环绕：`xb..n-1, 0..xb-1`）收满 K 个命中之后、写入槽位之前，
把这 **K 个命中按 `j` 升序重排**。选区、池、起点、`row0`、`row1` 坐标系、截断规则、
空槽填充、槽布局**全部一字不动**（见 §1.5 的清单）。

对应的语义假设 = **S4**：golden 的**选区已经**是我们这 K 个（所以 `u ≈ 1`、`r` 卡在 41%），
差别只在"这 K 个命中落到 K 个槽里的顺序"——golden 按 `j` 升序写槽，我们按扫描序写槽。

### 1.2 语义格（归因用）

`wrap-attrlocal-global-scanidx`：

| 维 | 取值 | 含义 |
|---|---|---|
| `window` | `wrap` | 池 = 全部 n 个点，扫描序从 `ptr_x[b]` 起环绕 |
| `excl` | `attrlocal` | `ignore_same` 为真时剔除 `(j - ptr_x[b]) == (i - ptr_y[b])`（批内号口径） |
| `jframe` | `global` | `row1 = j`（全局号，非负） |
| `order` | `scanidx` | **扫描序取前 K**（不 argsort），输出前 `np.sort` 升序 |

`tools/radius_ref.py`（md5 `16fe0329067ae3e45e66129814de86be`，**只读、未改**）里对该格的实现是
`abs_j = abs_j[:k]` 之后才 `np.sort(abs_j)`（见该文件 `golden()` 的 `if order in ('distidx','scanidx')` 段与
`_golden_bruteforce()` 的 `hits = hits[:k]; hits.sort(key=lambda p: p[1])`）⇒ **截断先于排序**。

### 1.3 关键语义细节：**截断先于排序**

实现顺序严格是：

1. 按扫描序扫，命中即写槽、`++cnt`，`cnt == k` 立刻 `goto radius_done` 停（**先取扫描序前 K**）；
2. 到 `radius_done:` 后，对**已经选中的** `cnt ≤ k` 个槽做就地插入排序（**再排序**）；
3. 最后才把 `[cnt, k)` 填 `(-1,-1)`。

不是"先排序再取前 K"——在环绕序下这两件事会选出**不同集合**（例如扫描序 `6,7,8,9,10,11,0,1,2,…`，
取前 8 是 `{6,7,8,9,10,11,0,1}`，而"先排序再取前 8"是 `{0..7}`）。本包是前者，与 `scanidx` 格一致。

### 1.4 排序只搬 `o1` 的依据

`o0[slot + c]` 在 `c < cnt` 上**恒等于 `i`**（同一个查询的所有命中 `row0` 都是 `i`）。
对 `(row0,row1)` 成对做任意置换 ≡ 只置换 `row1`（因为 `row0` 全同）。所以只搬 `o1` 与"成对搬"逐位等价，
换来更小的 diff 与更少的 GM 写。

### 1.5 与 v218 完全相同、一个字节都不许动的部分（逐条自检）

- 池 = **全部 n 个点**（`pass 0` 扫 `[xb, xe)`，`pass 1` 扫 `[0, xb)`；`xb == 0` 时 `pass 1` 空转）。
- 扫描起点 = `ptr_x[b]`（`b` 由 `ptr_y` 二分 + 单调前进得到）；`seg = (bx > 1)`；`b >= bx` ⇒ 整段空。
- `row0 = i`（全局查询号）；`row1 = j`（**全局点号**，环绕第二段的 `j ∈ [0, xb)` 也是非负全局号）。
- 命中判据 `d2 <= r*r`，`d2` 用 float32 逐维累加；`r2 <= 0` ⇒ 该查询整段 `(-1,-1)`。
- 自剔除用批内号：`(j - xb) == (i - yb)`，仅 `ignore_same` 为真时生效。
- K 截断 = 扫描序前 K（收满即停），**不是**最近 K。
- 空槽填充 `(-1,-1)`；槽布局 `[i*k, (i+1)*k)`；`out` 为 int64 两行（`row1` 从 `o0 + m*k` 起）。
- 并行划分 `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn`；4 点展开；无 workspace / 无 SyncAll。

### 1.6 已知的真实代价（不是 bug）

`row1 = j` **没有**改成局部号。环绕第二段取到的命中 `j ∈ [0, xb)` 会被排序**搬到前面**，
于是同一个查询的槽位里 `row1` 会出现"先小后大、跨接缝"的序列（例如 `0,1,6,7,8,9,10,11`）。
这是 `wrap-attrlocal-global-scanidx` 格的**定义**，不是实现错误。

### 1.7 自省（逐条回答）

**Q1：相对 v218 是不是只改了一件事？有没有第二处文本改动？**

是。**只有一处**：`op_kernel/radius.cpp` 的**一个 hunk**（`@@ -188,0 +189,11 @@`，`+11 / -0`），
内容 = 3 行注释 + 8 行插入排序。逐行核过：

- 选 K 的那段循环（`for pass` / 4 点展开 / 尾循环 / `goto` / `j = 0`）**一行未动**；
- `(-1,-1)` 填充循环**一行未动**（排序插在它**之前**，所以填充的仍是 `[cnt, k)`）；
- `RadiusRunRange` / `SetTiling` / `Process` / host / tiling 头 / `CMakeLists` / `README`
  **全部与 v218 逐字节相同**（§3.1 的 md5 表，7/7 SAME）。
- 没有第二处文本改动 ⇒ **无口径偏差**。（注释里写了 `[v221]` 标记，与文件其余部分既有的 `[vNNN]` 风格一致，不改变语义。）

**Q2：`cnt == 1` 时排序是否恒等？`cnt == 0` 呢？**

- `cnt == 1`：`for (int64_t a = 1; a < cnt; ++a)` 的循环体**一次都不执行**（`1 < 1` 假）⇒ 恒等。
  槽位 `[slot, slot+1)` 保留扫描序的那一个命中，`[slot+1, k)` 填 `(-1,-1)`，与 v218 逐位相同。
- `cnt == 0`：同样一次都不执行 ⇒ 恒等；随后把 `[slot, k)` **全部**填 `(-1,-1)`，与 v218 逐位相同
  （覆盖两条到达路径：`r2 <= 0` 直接跳过扫描、以及扫完一圈一个都没命中）。
- `cnt == k == 1` 也逐元素测过（`cell_diff` 的 case11：`m=1, k=1, n=7, r=10`，`mism=0`）。

**Q3：这条改动在什么输入上完全不可见？**

四种（前三种在判题用例 1 上必然成立）：

1. **`ptr_x[b]` 全为 0**（等价于 `bx == 1`，题面 `ptr_x[0] = 0` + 单调不减）⇒ 环绕起点 = 0
   ⇒ 扫描序就是升序 `[0, n)` ⇒ 排序是恒等操作 ⇒ 与 v218 逐位相同。**平台用例 1 实测 `bx₁ = by₁ = 1`** ⇒ 这条对本炮的 A 台是**构造性安全**（§3.2 用本地 IO 亲测 `same=True`）。
2. **该查询命中数 `≤ 1`**（`cnt ∈ {0,1}`）⇒ 循环体不执行（见 Q2）。
3. **前 K 个命中的扫描序恰好已升序**（例如命中全部落在 `[xb, n)` 这一段、一段没满 K 也够，
   且没有跨接缝取到 `[0, xb)` 的点）⇒ 排序是恒等操作。
4. **`r == 0` / `r2 <= 0`** 的查询（整段 `(-1,-1)`，`cnt = 0`）。

反过来，**只有**"命中数 ≥ 2 且前 K 个命中的 `j` 序列非升序"的查询才会变。
最典型的触发形状：`K` 大于第一段 `[xb, n)` 的命中数 ⇒ 选区跨越接缝 `n-1 → 0`
⇒ 扫描序在接缝处**由大跳小**，排序一定改变输出。§3.2 的 B 用例就是照这个构造的（`n=12, px=[0,6,12], k=8, r=10`）。

### 1.8 残余风险（本地**验证不了**，诚实登记）

就地插入排序是**直接在 `o1` 的槽位上**读回刚才标量写进去的值（GM 标量 store → GM 标量 load,
同一个核、同一段地址）。"原地"是任务要求的写法，本地 `hostsim`（普通内存）无法暴露真机侧的问题：
**本仓没有真机，我无法验证 Ascend 上这条 store→load 的可见性/排序保证**。
如果 lead 发炮后出现"与语义无关的错乱"（例如用例 1 这个构造性安全格也开始 WA），
第一个该怀疑的就是这里，改法是先在寄存器/固定小数组里排序再写槽（`K` 只到 32 量级时安全）。
反过来，如果打出来是预期的 `0.71 → 1.0` 方向，这条就自然被证否。

---

## §2 diff 原文 + 逐 hunk 说明

### 2.1 `--unified=0` 全文（原样粘贴）

```
diff --git a/ops/radius/v218-wrapscan/op_kernel/radius.cpp b/ops/radius/v221-wrapsorted/op_kernel/radius.cpp
index 592b9b0..eae0e04 100644
--- a/ops/radius/v218-wrapscan/op_kernel/radius.cpp
+++ b/ops/radius/v221-wrapsorted/op_kernel/radius.cpp
@@ -188,0 +189,11 @@ radius_done:
+    // [v221] S4 / scanidx: 选区不动（仍是扫描序前 K，截断先于排序），
+    //   但这 K 个命中写入槽位前按 j 升序重排（就地插入排序，不引入头文件 / 不动态分配）。
+    //   o0[slot..slot+cnt) 恒为 i，所以只需搬 o1；两行的对调序与只排 o1 等价。
+    for (int64_t a = 1; a < cnt; ++a) {
+        const int64_t key = o1[slot + a];
+        int64_t p = a - 1;
+        for (; p >= 0 && o1[slot + p] > key; --p) {
+            o1[slot + p + 1] = o1[slot + p];
+        }
+        o1[slot + p + 1] = key;
+    }
```

命令（原样）：

```powershell
$env:PYTHONIOENCODING="utf-8"
git --no-pager diff --no-index --unified=0 ops/radius/v218-wrapscan/op_kernel/radius.cpp ops/radius/v221-wrapsorted/op_kernel/radius.cpp
```

`git` 另在 stderr 打了两行 `warning: ... LF will be replaced by CRLF the next time Git touches it`
（仓库 `core.autocrlf` 的提示，与包内容无关：本包 kernel 实测 `CRLF = 0`，见 §4 的 A6）。

### 2.2 `--numstat`

```
11	0	ops/radius/{v218-wrapscan => v221-wrapsorted}/op_kernel/radius.cpp
```

即 **+11 行 / -0 行**，全在 `@@ -188,0 +189,11 @@` 这一个 hunk 里；**没有第二个 hunk**。

### 2.3 逐 hunk 说明（本包只有 1 个 hunk）

- **插入位置**：`@@ -188,0 +189,11 @@` = 紧跟在 `radius_done:` 标签之后、`// C6: 未命中槽位必须是 (-1, -1)`
  填充循环之前。选这里的两个理由：
  ① `goto radius_done;`（4 点展开里收满 K）与"扫完自然落地"两条路径**都会**经过它 ⇒ 不存在漏排序的上车点；
  ② 位置在填充**之前** ⇒ 排序只碰 `[slot, slot+cnt)` 的真实命中，`[cnt, k)` 仍是原始 `(-1,-1)` 填充。
  同时它在**扫描循环之后** ⇒ 选区仍是"扫描序前 K"（**截断先于排序**，§1.3）。
- **`+` 的 3 行注释**：说明这一改动的语义（`S4` / `scanidx`）与两条约束（截断先于排序、只搬 `o1` 的理由）。
- **`+` 的 8 行代码**：标准**就地插入排序**，键 `key = o1[slot + a]` 在 `[slot, slot+a)` 已序段里
  从右往左搬大于它的元素，最后落位。
  - 规模 `cnt ≤ K`（题目 K 上限 32 量级）⇒ 最坏 `cnt²/2` 次比较，`cnt = 32` 时 ≤ 496 次，落在标量循环里可忽略；
  - **不引入头文件**（无 `<algorithm>`）、**不动态分配**（无数组/无 VLA）、**无 PRINTF / getenv**；
  - 稳定性：`j` 是互不相同的点号（一圈每个点只访问一次）⇒ 不存在相等键 ⇒ 稳定/不稳定无差别；
  - 就地写在 `o1` 的槽位上，不额外占任何缓冲。

### 2.4 为什么这不是"顺手改了第二件事"

`cell_diff` 的结论是**唯一**一格全等（§3.3）：若顺手改了选区或 `row1` 坐标系，`wrap-attrlocal-local-scanidx`
或 `wrap-attrlocal-global-scan` 会一起掉到 0；实际是 `scanidx` 0 / `scan` 38 / `local-scanidx` 264。

---

## §3 本地对拍证据

### 3.1 另外 7 个文件与 v218 逐字节相同

```powershell
$env:PYTHONIOENCODING="utf-8"; python build/_v221_bytecheck.py
```

```
file                                 v218 md5                           v221 md5                           byte-identical
CMakeLists.txt                       4b962bf68579a72538511404c5ee7ebf   4b962bf68579a72538511404c5ee7ebf   SAME  (390 B)
README.md                            3c478c6942438c923034115991c73624   3c478c6942438c923034115991c73624   SAME  (391 B)
op_host/CMakeLists.txt               8fe847f485347a13c04f6faca721c014   8fe847f485347a13c04f6faca721c014   SAME  (599 B)
op_host/radius.cpp                   f7c2757b5fd9bf91af56f943f950f74e   f7c2757b5fd9bf91af56f943f950f74e   SAME  (6165 B)
op_kernel/CMakeLists.txt             a24f638f4d4a7bcc75a0c6b287d9dc67   a24f638f4d4a7bcc75a0c6b287d9dc67   SAME  (293 B)
op_kernel/radius_tiling.h            500da3238c8f7e409d1be9a6f48967da   500da3238c8f7e409d1be9a6f48967da   SAME  (975 B)
op_kernel/tiling_key_radius.h        617ecda0a215f355f7493123eb2fefc3   617ecda0a215f355f7493123eb2fefc3   SAME  (322 B)
op_kernel/radius.cpp                 b2b1d4f8aa337bfdfd45e0f6627f824a   e973ac79fd88014871414f39ab3463cb   DIFF (预期)  (15040 B -> 15613 B)
```

⇒ **7/7 逐字节相同**；唯一不同 = kernel（这正是唯一变量所在）。
注：`op_host/CMakeLists.txt` 在 v218 里**本身**就是 CRLF 24 处（这是继承来的既有事实，`pack_gate` 的 A6 只查 4 个上传源文件，A6 实测 PASS）；为了满足"逐字节相同"我**没有**去改它。

### 3.2 用例 1 构造性安全 —— 本地 IO 亲测（不是推理）

```powershell
$env:PYTHONIOENCODING="utf-8"; python build/_v221_safety.py
```

关键输出（完整日志 `build/_v221_safety.log`）：

```
[A] bx=by=1 用例: n=60 m=20 k=8 r=1 ign=True
    ptr_x=[0, 60] ptr_y=[0, 20]  ⇒ px[0]=0
    v218 out md5=5db3fdeb4840f5562a4d0bbb55ac8f71  v221 out md5=5db3fdeb4840f5562a4d0bbb55ac8f71  same=True
    行数=3  逐字节差异=0
  [A/v218] 与语义格逐元素比对:
    wrap-attrlocal-global-scan             mism=0
    wrap-attrlocal-global-scanidx          mism=0
  [A/v221] 与语义格逐元素比对:
    wrap-attrlocal-global-scan             mism=0
    wrap-attrlocal-global-scanidx          mism=0

[B] bx>1 用例: n=12 m=6 k=8 r=10 bx=2 by=2 ign=False
    ptr_x=[0, 6, 12] ptr_y=[0, 3, 6]  ⇒ px[0]=0 < px[1]=6 ? True
    v218 out md5=37c475e2aeba75c3f276842e5720900d  v221 out md5=7e21d39953be1db1955b1c2070b1e680  same=False
    逐元素不同的元素数（v218 vs v221）=24 / 96
  [B/v218] 与语义格逐元素比对:
    wrap-attrlocal-global-scan             mism=0
    wrap-attrlocal-global-scanidx          mism=24
  [B/v221] 与语义格逐元素比对:
    wrap-attrlocal-global-scan             mism=24
    wrap-attrlocal-global-scanidx          mism=0

    批 1 首查询 i=3 的槽位 row1：
      v218 (扫描序) = [6, 7, 8, 9, 10, 11, 0, 1]
      v221 (升序)   = [0, 1, 6, 7, 8, 9, 10, 11]

结论: A same=True (期望 True)   B same=False / 差 24 元素 (期望 False)
SAFETY: PASS
```

读法：

- **A（`bx == by == 1`）**：`same=True`、逐字节差异 0 ⇒ 排序在单批用例上是**恒等操作**，
  与已 Pass 的 v218 **逐位相同**（`cell_diff` 里 A 用例的 scan 与 scanidx 两格也同时 `mism=0`，互相印证）。
- **B（`bx=2`、`px[0] < px[1]`、`k=8 > n-px[1]=6`）**：`same=False`、差 24 个元素
  ⇒ **排序分支真的跑到了**（本仓纪律 8.3/8.5：不用"与基线一样"当证据，必须造出一条能分岔的输入）。
  而且归因干净：同一用例上 **v218 ≡ `wrap-...-scan`（mism 0）**、**v221 ≡ `wrap-...-scanidx`（mism 0）**
  ⇒ 差别恰好落在"输出顺序"这一维，别的维没动。
- 这个 IO 通路用的是 `cell_diff` 同款环境（`RADIUS_SEG=1 / RADIUS_BXMODE=1`，`bn=1`），
  但**私有 BUILD 目录** `build/_v221_io/A218|A221|B218|B221`（不碰共享的 `build/radius_io.exe`，见 §3.3）。

### 3.3 语义格的独立复核（防并发串味，纪律 8.3）

`tools/cell_diff.py` 把可执行文件固定写成 `build/radius_io.exe`、用例固定写成 `build/cell_diff/case%02d.txt`；
今晚有多个 agent 同时在跑它（`build/radius_io.exe` 的 mtime 在 02:09 被别的 agent 更新过）。
为排除"共享固定临时文件名串味"，用**私有 exe + 私有重新生成的 12 条用例**（PLAN 与 `cell_diff.py` 逐字相同、
`gen_case` 确定性）再判一次：

```powershell
$env:PYTHONIOENCODING="utf-8"; python build/_v221_verify.py
```

```
语义格比对（全 12 个用例的错元素总数，升序，前 10）
  cell                                     mismatch
  wrap-attrlocal-global-scanidx                   0
  wrap-attrlocal-global-scan                     38
  suffix-attrlocal-global-scan                   61
  suffix-equalbatch-globalj                      64
  suffix-attr-global-scan                        92
  closed-attrlocal-global-scan                  103
  closed-attr-global-scan                       134
  suffix-none-global-scan                       155
  closed-none-global-scan                       197
  beyond-empty                                  197

逐元素全等的格: wrap-attrlocal-global-scanidx

逐用例 wrap-attrlocal-global-scanidx 的 mism:
  case00=0  case01=0  case02=0  case03=0  case04=0  case05=0  case06=0  case07=0  case08=0  case09=0  case10=0  case11=0

12/12 用例 mism=0 ? True（非零用例: 无）
VERIFY: PASS
```

与官方 `cell_diff` 的两条读数（§4 的 `S6` 与 §3.4 的排名表）**逐位一致** ⇒ 没有串味。

### 3.4 本地结论

- `wrap-attrlocal-global-scanidx` 是**唯一**逐元素全等的格（错 0 元素）；次名 `wrap-attrlocal-global-scan`
  错 38 元素，其后 61 / 64 / 92 —— 不是"最接近"，是"唯一全等"。
- 用例 1 的构造性安全已由 §3.2 的亲测（`same=True`）钉住，不是靠"因为 `bx=1` 所以应该一样"的推理。
- ⚠️ 上面所有读数都是**本地模拟器**（`g++` 抽 CORE 段）+ **numpy 参考**，只证明"这个包确实实现了那一格"，
  **不证明这一格就是判题机 golden 的语义**。判据只有一个：lead 发炮后用例 2 是否 `1.0`。

---

## §4 门禁完整输出（逐字复制）

命令：

```powershell
$env:PYTHONIOENCODING="utf-8"; python tools/pre_submit.py ops/radius/v221-wrapsorted --base ops/radius/v218-wrapscan
```

输出（完整、逐字；`PYTHONIOENCODING=utf-8` 必须设，否则 `pre_submit.py` 用 utf-8 解子进程的 cp936 输出会假 FAIL）：

```
== 提交前门禁: ops/radius/v221-wrapsorted (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24748 B
  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-attrlocal-global-scanidx
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attrlocal-global-scanidx ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

要点两条：`OK [S6] 实现语义 = wrap-attrlocal-global-scanidx` 与 `RESULT: PASS 可以提交`。
`S3` 报 2 个文件是**预期**：`NOTES.md`（每个变体自己的文档，当然与 v218 不同）+ `op_kernel/radius.cpp`（唯一变量）。
（`S3` 行尾那个多余的 `"` 是 `pre_submit.py` 自己按 `|` 切 `git diff --stat` 的字符串处理痕迹，与本包无关；
`git diff --numstat` 给出的真实改动只有 kernel 的 `11 / 0`。）
`S4` 的 64/519 与 v218 **完全相同**（走的是同一段"扫描序前 K"选区；hostsim 内置参考在那 64 条上本来就分歧）。
本文件写完后又重跑了一次门禁（`build/_v221_gate.py`，输出与上面**逐字节相同**，md5 `ef78abfb8b0d5420e1f1c570bb3a3a29`）
⇒ §4 这段不是手抄的。

### 4.5 自省（与 §1.7 同一组问题，结论复述）

1. **只改了一件事？** 是。单 hunk、`+11 / -0`、只碰 `op_kernel/radius.cpp`；7 个文件 7/7 逐字节相同（§3.1）。
   **没有第二处文本改动，无口径偏差。**
2. **`cnt == 1` 恒等？** 是（`a = 1; a < 1` 不进循环）。**`cnt == 0`？** 是（同样不进循环，且随后整段填 `(-1,-1)`）。
   以 `cnt == k == 1` 的真实用例（`cell_diff` case11）复核 `mism = 0`。
3. **什么时候完全不可见？** ① `ptr_x[b] == 0`（⇔ `bx == 1`，含平台用例 1 实测 `bx₁ = by₁ = 1`）；
   ② 命中数 ≤ 1；③ 前 K 个命中的扫描序恰好已升序（典型：命中全在 `[xb, n)` 一段内，未跨接缝）；
   ④ `r <= 0` 的查询。反过来，**只有**"命中 ≥ 2 且前 K 个 `j` 非升序"的查询会变（典型：`K` 大于第一段命中数，选区跨接缝）。
4. **最大的不确定性**：这一格是不是 golden 真值，本地无从判定（`u ≈ 1 / r ≥ 0.4125` 的分解是 lead 给的，
   我无法在本仓独立复核用例 2 的 shape）。本包只负责"把 S4 这一个变量干净地做出来"。

## 5. 提交读数（三要素）

| 项 | 值 |
|---|---|
| 变体 | `v221-wrapsorted` |
| sid | `6afca4d26bd0f9be373bfe99` |
| 提交时间（+08:00） | 2026-11-18 03:02:40 |
| 用例 1 | **Pass `49.902 µs`** |
| 用例 2 | **WA `precision = 0.3625`**（`58/160`）`19.090 µs` |
| 用例 3–8 | `Skipped` |

语义 = `wrap-attrlocal-global-scanidx`：池 = 全部 n 个点、扫描序从 `ptr_x[b]` 起环绕取前 K，**落槽前把选中的 K 个按 `j` 升序排列**。相对 `v218` 唯一变量 = 输出顺序（`+11/−0`，单 hunk）。

> 判读：`0.3625` 既不是 `1.0`（S4 定案）也不接近 `v218` 的 `0.7125`。**同 shape 下 `v221` 与 `v218` 的差异只可能出现在"环绕跨点"的查询上**，而 `build/_lead_scanidx_check.py` 实测这类查询只占 **52/1840 = 2.8%** ⇒ 同 shape 下两者读数应高度接近。实际差 `0.35` ⇒ 见 `FIRE_1118.md` §4.14 的三炮联合矛盾。
