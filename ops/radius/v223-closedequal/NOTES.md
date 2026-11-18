# 04 Radius: v223-closedequal —— 只把「查询 → x 批」从 ptr_y 映射换成**均分**映射

底座：`ops/radius/v202-faithful/`（8 个上传文件**逐字节**拷过来；`NOTES.md` 是本包自己写的，不是拷的）。
只改 `op_kernel/radius.cpp` 一个文件。
**唯一语义变量 = 查询 `i` 落到哪个 x 批 `b`。**

- v202：`b = 最后一个满足 ptr_y[b] <= i 的 b`（二分起头 + 随 `i` 单调前进）
- v223：`b = i * by / m`（64 位整数除，`by` = `ptr_y` 元素个数 − 1，**不是** `bx`）

语义格：**`closed-equalbatch-globalj`**（`window='closed'`、`excl='attr'`、`jframe='global'`、
`order='scan'`、`beyond='empty'`、`batch='equal'`、`start='px'`、`fill=(-1,-1)`）。
本包 = `tools/radius_ref.py` 里那一格的 C++ 实现；`cell_diff` 实测 12 个用例**累计 0 差**。

---

## 0. 为什么有这一包

1. `v202` 已实测：用例 1 Pass（`52.120 µs`）、用例 2 WA `0.16875`（`f≈0.34`）。
   按槽级分解，它输在**覆盖**（"同批闭窗"这个池太小），不是数值精度。
2. 题面 **L267/L268** 只写「`ptr_x`/`ptr_y` 单调不减、`ptr_x[Bx]=N`；单 batch 传 `[0,N]`」，
   **从没写过"查询 `i` 属于哪个批"**。这一维在 43 炮里从来没有被单独打过：
   `v202` 选了 `searchsorted(ptr_y)`，`v192`/`v203` 选了 `i*By//M`。
3. 本包就是把"均分落批"装到 **v202 的其余全部口径**上：闭窗、全局 `row1`、扫描序前 K、
   `(-1,-1)`、`j==i` 全局剔除。**只换这一维**，所以读数可归因（纪律 10）。

---

## 1. 语义与假设

### 1.0 一句话

对每个查询 `i ∈ [q0,q1)`：`b = i*by/m`；若 `b >= bx`（`By > Bx` 时可能）该查询整段 `(-1,-1)`；
否则在 x 的闭窗 `[px[b], px[b+1])` 里按 `j` 升序扫，`d2 <= r*r` 才收，凑满 `k` 即停；
`row0 = i`、`row1 = 全局 j`、`ignore_same_index` 为真时跳过 `j == i`；没凑满的位置写 `(-1,-1)`。

### 1.1 保留下来的口径（逐条与 v202 相同，未动）

| 维度 | 取值 | 本包动作 |
|---|---|---|
| 窗 | 闭窗 `[px[b], px[b+1])` | 不动 |
| 窗门控 | `args_.seg = (td.bx > 1)`；`seg=false` 时窗 = `[0,n)` | 不动 |
| 越界批 | `b >= bx` ⇒ `xb=xe=0`（整段空，题面 only 保证 `ptr_x` 端点） | 判据保留（见 §1.3） |
| 距离 | `d2 = a0²+a1²(+a2²)`（float32，与 v202 同序） | 不动 |
| 半径门控 | `d2 <= r*r`；`r>0 \|\| r2>0` 才扫（`r=0` 整段空） | 不动 |
| 选哪 K 个 | **扫描序前 K**（`j` 升序），不按距离 | 不动 |
| `row0` | 全局查询号 `i` | 不动 |
| `row1` | **全局**点号 `j` | 不动 |
| 自剔除 | `ignoreSame` 且 `j == i`（全局号） | 不动 |
| 未命中 | `(-1,-1)`，每查询 `k` 个位置全写 | 不动 |
| 分核 | `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn` | 不动 |

### 1.2 换掉的那一段（唯一的语义改动）

```cpp
// v202
int64_t b = 0;
if (a.by > 0) { /* 二分找 q0 落在哪个 y 批 */ b = lo; }
for (i...) { while ((b+1) < a.by && a.py[b+1] <= i) { ++b; } ... }
// v223
const int64_t bIn = (i * a.by) / a.m;    // 等分，64 位整数除
int64_t b = bIn; if (b > a.bx-1) b = a.bx-1; if (b < 0) b = 0;
```

依据：题面 **L254** 括号「同一 batch 内即 `j = i - ptr_x[b]`」是拿**查询区间均分**写的式子
（`v192`/`v203` 引的是同一句）；而 `ptr_y` 只说明 y 侧的分段，不说明"查询 `i` 用哪个 x 批"。
两支解释都自洽 ⇒ 这是**一维可打的假设**，不是"照题面唯一解"。

### 1.3 关于钳位：`b` 钳到 `[0,bx-1]`，但"越界即空"用钳位前的 `bIn` 判

- `px[b+1]` 的下标必须 `< bx` ⇒ `b <= bx-1`；`b >= 0` 由 `i,by,m >= 0` 保证，仍写了兜底。
- 越界只可能发生在 `By > Bx`（`bIn ∈ [bx, by-1]`）。这时如果拿钳位后的 `b` 去判 `b < bx`，
  会把"没有 x 批归属"的查询**错扫到最后一个 x 批**——那就变成了另一个语义格
  （`beyond='clamp-last'`，`cell_diff` 里 114 差的那一格）。
- 所以判据用 `bIn`：**`b` 只用于取 `px[b]/px[b+1]/py[b]`，`bIn` 只用于判"越界即空"**。
  v202 的 `if (b < a.bx)` 里 `b` 本来就是未钳位的原值 ⇒ 这一句的**字面义没变**，只是把原值叫成了 `bIn`。
- 于是钳位在任何"能产出非空输出"的输入上都是**惰性的**（`by <= bx` 时 `bIn <= by-1 <= bx-1`，
  钳位不触发）。它只防将来有人删掉 `bIn < bx` 守卫时越界。

### 1.4 退化输入

| 输入 | 行为 | 除零？ |
|---|---|---|
| `m <= 0` | `Process()` 早退（v202 原样，未动） | 否（不进 `RadiusRunRange`） |
| `by <= 0` | 入口守卫：本核 `[q0,q1)` 每个查询走 `RadiusScanQuery(i,0,0,...)` 空窗 ⇒ 输出全 `(-1,-1)`，随后 `return` | 否（不执行除法） |
| `bx <= 0` | `seg=(bx>1)=false` ⇒ 窗 = `[0,n)`（v202 既有门控）；`b` 钳位后取 `py[0]`，不读 `px` | 否 |
| `m > 0, by > 0` | 正常等分 | 否（`a.m > 0` 由 `Process` 保证） |

`by` 取的是 **`len(ptr_y) - 1`**（`op_host` 里 `by = shape_py.Dim(0)-1`，`SetTiling` 原样搬进 `td.by`），
**不是 `bx`**；`bx` 只用于"越界即空"和窗端点。

### 1.5 已知**不覆盖**的格子（写在这里，别当成已验）

`bx == 1` **且** `by > 1` 时：`seg=(bx>1)=false` ⇒ 窗固定 `[0,n)`，`b` 根本不参与取窗
（这是 v202 的既有门控，本包没动）。而参考格在 `b >= bx` 时会把查询**整段置空** ⇒
这一格本包与 `closed-equalbatch-globalj` **不一致**。
它不在 S6 的 12 例里（`bx∈{1,2,3,4,5}` 的 12 例中没有 `bx=1&by>1`），
本地 519 条又 `bx==by` 519/519 ⇒ 这一格至今**零覆盖**，不是"验过了没问题"。

### 1.6 没有验证的东西（诚实清单）

1. **没有真机**：全部证据来自 `g++` 抽 `[CORE-BEGIN]..[CORE-END]` 的 IO 模拟器。本地绿 ≠ 真机不炸。
2. **IO 驱动不填 `a.r`**（只填 `a.r2`，见 `tools/radius_hostsim.py` 的 `run_kernel`）⇒ 本地的 `r` 门控
   实际走的是 `r2 > 0` 分支。这与 v202 完全同源（不是本包引入），但意味着
   "`0 < r < float32-下溢`"那一格本地根本没验（S6 的用例 8 是 `r=0`，两边都全空）。
3. **S4 的 `64/519`**：`v202` 与 `v223` 报同一个数，**这不是"两包等价"的证据**——
   S4 数的是"与内置字面参考的分歧"，两个不同的语义错误可以凑出同样的计数。
   本包对 `by>1` 必与 v202 分岔（B 组实测），所以 519 条里必然有一批用例的输出变了。
   唯一干净的等价证据是 A 组（`by==1` 的 12 次逐字节相同）。
4. **`bx == 1 && by > 1`**：见 §1.5，零覆盖。
5. **`by == 0` / `bx == 0`**：题面不允许（`ptr` 长度 = `B+1`，`B>=1`），本包只保证**不崩、不除零、全 `(-1,-1)`**，
   没有对拍（参考格在这种退化输入上的口径本身就不是题面语义）。
6. 本包**没有提交**、没有 sid、没有判题读数（按分工，发炮是 lead 的事）。

### 1.7 自省（逐条答，一条不落）

**Q1 相对 v202 是不是只改了一件事？**
**语义上：是**，只有"查询 `i` → 批号 `b`"这一维。**文本上除了映射本体还有 3 处**，逐条列清：

| # | 文本改动 | 定性 |
|---|---|---|
| ① | 入口 `if (a.by <= 0) { 每个查询走空窗; return; }` | **口径偏差**（指令要求的"不许除零 + 输出全 `(-1,-1)`"防御分支）。题面下 `by>=1` ⇒ **判题路径不可达**，不影响任何可判读数 |
| ② | `if (b < a.bx)` → `if (bIn < a.bx)` | 钳位的**配套**，不是新语义：v202 那句里 `b` 也是未钳位原值，只是这里多了个钳位副本，所以必须继续用原值判"越界即空"（§1.3） |
| ③ | `op_kernel/radius.cpp:190` 的注释改写（"批号从二分起头…"→"一个核负责的查询区间 `[q0,q1)`"） | 纯注释 |

映射本体以外**没有任何**行为改动；`git diff --numstat` = `20 +, 19 -`，其中 14 行是注释。

**Q2 `by==1` / `bx==1` / `bx!=by` / `m==0` / `by<=0` 各是什么行为？**
- `by==1`：`bIn = i*1/m = 0`（`i<m`）⇒ `b≡0`，与 v202 的二分结果**逐位相同** ⇒ 用例 1 构造性安全。实测见 A 组。
- `bx==1`：`seg=false` ⇒ 窗 = `[0,n)`，与 v202 相同；`by>1` 时与参考格不一致（§1.5）。
- `bx!=by`：`by<bx` ⇒ `bIn⊂[0,by-1]⊂[0,bx-1]`，钳位不触发，正常取窗；
  `by>bx` ⇒ 尾部 `bIn∈[bx,by-1]` 的查询整段 `(-1,-1)`（v202 既有的 `else` 分支）。
- `m==0`：`Process()` 早退，不进本函数，不除零。
- `by<=0`：入口守卫，整段 `(-1,-1)`，不除零、不猜批。

**Q3 在什么输入上这个改动完全不可见？**
① `by==1`（含 `bx=by=1`，即用例 1）：`b≡0` 两边同；
② `bx<=1`：`seg=false`，窗根本不看 `b`；
③ `ptr_y` 恰好等于等分边界 `py[k] = ceil(k*m/by)` 时，两种映射给出同一个 `b` ⇒ 输出相同。
（②③ 合起来解释了为什么 S6 的 12 例里只有 `bx!=by` 的 case04/05 才真正分岔。）

**Q4 等分划分下每批最多/最少几个查询？**
第 `b` 批 = `{i : floor(i*by/m) = b}`，个数 = `floor((b+1)m/by) - floor(bm/by)` ⇒
**最多 `ceil(m/by)`、最少 `floor(m/by)`，两者差 ≤ 1**。`m<by` 时最少是 `0`（有 x 批一个查询都没有）。
这与"y 侧空批"无关：本包不看 `ptr_y` 的内容。

**Q5 空 batch（`ptr_y` 相邻元素相等）会不会让 `b` 越界？钳位了吗？**
不会。等分映射只依赖 `(i, by, m)`，`b∈[0,by-1]` 恒成立，`ptr_y` 相邻相等只表示 y 侧空批。
**能越界的只有 `by>bx`**，已按 §1.3 处理（`bIn>=bx` ⇒ 整段空），并且 `b` 另钳到 `[0,bx-1]` 保证
`px[b+1]` 的下标 `< bx` 永远合法。空 **x** 批（`px[b]==px[b+1]`）则窗为空 ⇒ 该批查询整段 `(-1,-1)`，
与参考一致（S6 case06 就是这种，`mism=0`）。

**Q6 为什么不能和"环绕窗"混在一个包里？**
环绕窗改的是**池与扫描顺序**（覆盖维度），本包改的是**查询落哪个批**；同时改，读数分不出是哪一个的作用（纪律 10）。
`cell_diff` 里 `wrap-equalbatch-global-scan` = 84 差，正好是"这两维确实分开"的证据。

**Q7 为什么不能和"局部 `row1`"混在一个包里？**
局部号是 `j - ptr_x[b]`，**直接以 `b` 为基**：`b` 错了局部号也错，两个改动会互相掩盖；
分开打才能把 `row1` 的差异归因到"批映射"还是"坐标系"。

---

## 2. 改动（diff 全文 + 逐 hunk）

```
$ git --no-pager diff --no-index --numstat ops/radius/v202-faithful/op_kernel/radius.cpp ops/radius/v223-closedequal/op_kernel/radius.cpp
20      19      ops/radius/{v202-faithful => v223-closedequal}/op_kernel/radius.cpp
```

```
$ git --no-pager diff --no-index --unified=0 ops/radius/v202-faithful/op_kernel/radius.cpp ops/radius/v223-closedequal/op_kernel/radius.cpp
diff --git a/ops/radius/v202-faithful/op_kernel/radius.cpp b/ops/radius/v223-closedequal/op_kernel/radius.cpp
index 08c58c6..c08de37 100644
--- a/ops/radius/v202-faithful/op_kernel/radius.cpp
+++ b/ops/radius/v223-closedequal/op_kernel/radius.cpp
@@ -190 +190 @@ radius_done:
-// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
+// 一个核负责的查询区间 [q0, q1)
@@ -193,12 +193,6 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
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
+    // [v223] by <= 0（ptr_y 只有一个元素 ⇒ 没有可用的 y 批边界）：不许除零、也不许猜批。
+    //   本核负责的查询整段 (-1,-1)：走空窗路径，(-1,-1) 预填策略与命中路径逐字相同。
+    if (a.by <= 0) {
+        for (int64_t i = a.q0; i < a.q1; ++i) {
+            RadiusScanQuery<DD, FP16>(i, 0, 0, 0, a.x, 0.0f, 0.0f, 0.0f,
+                                      a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);
@@ -206 +200 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        b = lo;
+        return;
@@ -209,4 +203,9 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-        // 批边界只前进：i 单调 ⇒ b 单调
-        while ((b + 1) < a.by && a.py[b + 1] <= i) {
-            ++b;
-        }
+        // ===== [v223] 本包**唯一**语义变量：查询 i → x 批号 =====
+        //   v202: b = last b with ptr_y[b] <= i（二分起头 + 随 i 单调前进；那两段只做这件事）
+        //   v223: b = i * by / m（64 位整数除），即 M 个查询按 By 等分。
+        //   题面 L267/L268 只说 ptr 是 batch 边界；「查询 i 用哪个 x 批」这一维题面从未写过。
+        //   by == 1 ⇒ b ≡ 0 ⇒ 与 v202 逐位相同（用例 1 构造性安全；另有 A 组实测）。
+        const int64_t bIn = (i * a.by) / a.m;   // m > 0 由 Process 早退保证 ⇒ 不除零
+        int64_t b = bIn;
+        if (b > a.bx - 1) { b = a.bx - 1; }     // 钳到 [0, bx-1]：px[b+1] 的下标必须 < bx
+        if (b < 0) { b = 0; }
@@ -226 +225,3 @@ __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-            if (b < a.bx) {
+            // 批号越界（By > Bx，题面不保证两者相等）⇒ 没有 x 批归属该查询：整段空。
+            //   判据用钳位前的 bIn —— 钳位只服务 px 下标安全，不改变这条「越界即空」的语义。
+            if (bIn < a.bx) {
```

`--unified=0` 把连续改写切成了 5 个 hunk；按**语义**只有 2 处，逐 hunk 说明：

| hunk | 行 | 内容 | 性质 |
|---|---|---|---|
| 1 | `-190/+190` | 注释："批号从二分起头…" → "一个核负责的查询区间 `[q0,q1)`" | 纯注释 |
| 2 | `-193,12/+193,6` | 删 `int64_t b = 0;` + 二分整块（10 行）；加 `by<=0` 守卫（6 行，不含 hunk3 的 `return`） | ① 守卫（口径偏差）+ 删二分 |
| 3 | `-206/+200` | `b = lo;` → `return;` | hunk2 守卫的收尾（同一件事） |
| 4 | `-209,4/+203,9` | 删"随 `i` 单调前进"三行；加 `bIn = i*by/m` + 钳位（5 行注释 + 3 行代码） | **本包唯一的语义改动** |
| 5 | `-226/+225,3` | `if (b < a.bx)` → `if (bIn < a.bx)`（+2 行注释） | 钳位的配套（§1.3） |

**8 个上传文件的 md5 对照**（目标 vs v202；只有 kernel 变）：

| 文件 | 字节 | md5 | vs v202 |
|---|---|---|---|
| `CMakeLists.txt` | 390 | `4b962bf68579a72538511404c5ee7ebf` | 逐字节相同 |
| `README.md` | 391 | `3c478c6942438c923034115991c73624` | 逐字节相同 |
| `op_host/CMakeLists.txt` | 599 | `8fe847f485347a13c04f6faca721c014` | 逐字节相同（**v202 原样就是 CRLF 24 处**，见下） |
| `op_host/radius.cpp` | 6165 | `f7c2757b5fd9bf91af56f943f950f74e` | 逐字节相同 |
| `op_kernel/CMakeLists.txt` | 293 | `a24f638f4d4a7bcc75a0c6b287d9dc67` | 逐字节相同 |
| `op_kernel/radius.cpp` | 15688 | `53d875b37c861d38c14457725c3ea210` | **唯一改动**（333 行） |
| `op_kernel/radius_tiling.h` | 975 | `500da3238c8f7e409d1be9a6f48967da` | 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` | 逐字节相同 |
| **合计** | **24823** | — | 与 S2 的 `24823 B` 一致 |

> ⚠️ `op_host/CMakeLists.txt` 在 v202 里**本来就是 CRLF**（24 处）。两条硬要求在这里打架：
> "另 7 个文件与 v202 逐字节相同" vs "生成文件 LF-only"。我选了**前者**（md5 是更硬的证据），
> 理由：它不是 `pack_gate` 的 primary 文件，**A6 只查 4 个上传文件**（`tools/pack_gate.py:669-677`），
> 门禁实测 `S1 PASS`。本包**自己写出**的文件（`op_kernel/radius.cpp`、`NOTES.md`）全部 LF-only。

---

## 3. 本地证据

### 3.1 语义归因（`cell_diff`，12 例）

```
$ python tools/cell_diff.py --kernel ops/radius/v223-closedequal/op_kernel/radius.cpp --strict-on-implemented --verbose
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=suffix-none-global-scan            mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=suffix-global-global-scan          mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5  best=closed-none-global-scan            mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=closed-none-global-scan            mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=suffix-global-global-scan          mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=suffix-equalbatch-globalj          mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1  best=full-none-global-scan              mism=0

语义格比对（全 12 个用例的错元素总数，升序）
  cell                                     mismatch
  closed-equalbatch-globalj                       0
  closed-attr-global-scan                         3
  closed-attrlocal-global-scan                   34
  suffix-attr-global-scan                        45
  closed-none-global-scan                        66
  beyond-empty                                   66
  suffix-equalbatch-globalj                      73
  suffix-attrlocal-global-scan                   76
  wrap-equalbatch-global-scan                    84
  closed-global-global-scan                     102
  ...（其余 48 格 108–829，全文在 build/logs/_v223_cell_diff.txt）

实现语义 = closed-equalbatch-globalj
```

读法（**别读错**）：

- 语义标签由**最后那张"12 例累计"表**唯一确定：`closed-equalbatch-globalj` **0 差**，
  第二名 `closed-attr-global-scan` 已经 3 差，`wrap-equalbatch-global-scan`（下一炮的格）84 差。
- 每例那行的 `best=` **不是**语义标签：多格并列 0 差时它取表里的第一个，
  所以大小写/字典序先到的格（`full-…`/`suffix-…`）会冒充。真正的判据是"累计 0 差"。
- 累计 0 的格只有一个 ⇒ 12 个用例**每例都 0 差**（错元素数非负，总和为 0 ⟺ 每例为 0）。
- `bx≠by` 的 case04（`bx=2,by=3`）与 case05（`bx=3,by=2`）都在里面 ⇒
  §1.3 的钳位/越界口径**真的**被这 12 例考到了（`beyond-empty` 66 差、`beyond-clamp-last` 114 差就是反面对照）。

### 3.2 A 组亲测：单批（`bx=by=1`）逐字节等价 —— 硬要求 2 的实证

私有 BUILD 目录分别编译 v202 / v223 的 IO 驱动（`RADIUS_SEG=1,RADIUS_BXMODE=1`，
即 `a.seg=(bx>1)`、`a.bx/by` 与 `SetTiling` 对齐），6 个 shape × `bn∈{1,3}`：

```
  v202 exe md5=edea0bec1bff872e378e9e16c910c11a kernel md5=747c4f980c3046aff3a94e1daa0fb836
  v223 exe md5=cbec5e7ac48f53d121df2d259bc8aa56 kernel md5=53d875b37c861d38c14457725c3ea210
  A1  bn=1 n=60  m=20 k=8  r=1.0  same=True  (727 B)
  A1  bn=3 n=60  m=20 k=8  r=1.0  same=True  (727 B)
  A2  bn=1 n=60  m=20 k=8  r=1.0  same=True  (734 B)   [d=3]
  A2  bn=3 n=60  m=20 k=8  r=1.0  same=True  (734 B)
  A3  bn=1 n=37  m=13 k=4  r=2.5  same=True  (225 B)
  A3  bn=3 n=37  m=13 k=4  r=2.5  same=True  (225 B)
  A4  bn=1 n=100 m=7  k=32 r=0.5  same=True  (1148 B)  [d=3]
  A4  bn=3 n=100 m=7  k=32 r=0.5  same=True  (1148 B)
  A5  bn=1 n=5   m=1  k=1  r=10.0 same=True  (8 B)
  A5  bn=3 n=5   m=1  k=1  r=10.0 same=True  (8 B)
  A6  bn=1 n=12  m=6  k=32 r=5.0  same=True  (1026 B)  [K>N]
  A6  bn=3 n=12  m=6  k=32 r=5.0  same=True  (1026 B)
  => A 组 12/12 次逐字节相同
```

`A1` 的 `py=[0,20]`、`px=[0,60]`（`bx=by=1` 的题面单批形态）；比较的是**输出文件逐字节**（不是"数值相等"）。
⇒ **"`by==1 ⇒ b≡0`"从推理升级为实测**，不是一个只靠嘴说的构造性论断。

### 3.3 B 组亲测：分支真的跑到 —— 硬要求 3（纪律 8.3/8.5）

`m=10, by=2` 但 `ptr_y=[0,1,10]`（y 的第一个批只有 1 条，最后一批 9 条），`bx=2`、`px=[0,5,10]`：

```
      等分 b = i*by//m : [0, 0, 0, 0, 0, 1, 1, 1, 1, 1]
      ptr_y  b = last   : [0, 1, 1, 1, 1, 1, 1, 1, 1, 1]
      两种映射不一致的查询: [1, 2, 3, 4]
  E=30  逐元素不同的个数=12  same=False
  逐槽样例 查询 i=2  k=3：
    v202 (b=1, 窗=[px[1],px[2])=[5,10)): row0=[2, 2, 2] row1=[5, 6, 7]
    v223 (b=0, 窗=[px[0],px[1])=[0,5)) : row0=[2, 2, 2] row1=[0, 1, 2]
    row0 相同（都是全局查询号 i）: True
    row1 完全不同、且分别落在各自窗内: v202⊂[5,10)=True  v223⊂[0,5)=True
  各查询 row1 v202 / v223：
    i=0  [0,1,2] / [0,1,2]     ← 唯一一致的查询
    i=1  [5,6,7] / [0,1,2]
    i=2  [5,6,7] / [0,1,2]
    i=3  [5,6,7] / [0,1,2]
    i=4  [5,6,7] / [0,1,2]
    i=5  [5,6,7] / [5,6,7]
    i=6..i=9  [5,6,7] / [5,6,7]     ← 这 4 行在上面的日志里逐行列出，此处折叠
```

- 不同的**恰好**是 `i=1..4`（映射不一致的那 4 个查询）× `k=3` 槽 × 1 行（`row0` 相同）= **12** 个元素
  ⇒ 差异**逐位**落在"批号变了"这一因上，不是噪声、不是别的分支。
- `row1` 的值域分别是 `[5,10)` 与 `[0,5)` ⇒ 两个窗真的不同，`row1` 写的是各自窗内的全局号。
- 结论：**这不是死代码**。`by==1` 的 A 组全同 + `by==2` 的 B 组必不同 ⇒ 这一维确实在跑。

> 为什么必须真测：`v202` 的批映射藏在 `if (a.seg)` 里，而 `a.seg` 由 `bx>1` 决定；
> 驱动不置位就会让**所有**变体退化成同一个包（纪律 8.3 的最危险读数）。
> 本节两组的 IO 驱动环境都显式 `RADIUS_SEG=1 / RADIUS_BXMODE=1`，且 `a.bx/by` 取自 `ptr` 长度，
> 与 `op_host/SetTiling` 逐字段对齐。

### 3.4 与 `v203-equalbatch` 的关系（lead 03:32 告知它已是同一格）

`v203` 的 kernel md5 `152E64C470E6787932566B82D3BDA1F6`（325 行），本包 `53D875B37C861D38C14457725C3EA210`（333 行）。
**语义相同的实测由 lead 给出**（`v203` 的 `S6 = closed-equalbatch-globalj`、`RESULT: PASS`）；
我这里只做**文本/退化口径**的比较（未重跑 v203 的 S6）：

| 维度 | v203 | v223 | 输出是否相同 |
|---|---|---|---|
| 主映射 | `b = i*by/m`（`if (by>1 && m>0)` 内） | `bIn = i*by/m`（无条件） | 同（`by==1` 时 `bIn=0`，`by<=1` 两边都是 0） |
| 钳位 | 钳到 `by-1` | 钳到 `bx-1` | 同（两边都另有"越界即空"，钳位惰性） |
| 越界判据 | `if (b < a.bx)`，`b` 未钳到 `bx` | `if (bIn < a.bx)` | 同 |
| `by<=0` | `b=0` ⇒ 照常扫 `px[0]` 窗 | 守卫 ⇒ 整段 `(-1,-1)` | **不同**，但题面 `By>=1` ⇒ 不可达 |
| `by==1` | `b=0` | `bIn=0` | 同（等价） |
| 注释/行数 | 325 行 | 333 行 | 不影响 |

⇒ **在判题可达的输入上两包等价**；唯一的差异格是 `by<=0`（题面不允许），
以及本包多一个"不许除零"的显式守卫（指令要求）。

---

## 4. 门禁原文（`RESULT: PASS 可以提交`）

```
$ python tools/pre_submit.py ops/radius/v223-closedequal --base ops/radius/v202-faithful
== 提交前门禁: ops/radius/v223-closedequal (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24823 B
  OK   [S3] 相对 v202-faithful 变化 2 个文件: dev/null, op_kernel/radius.cpp"
  OK   [S6] 实现语义 = closed-equalbatch-globalj
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 closed-equalbatch-globalj ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

读法（两处别误会）：

1. `S3` 里的 **`dev/null`** 就是 `NOTES.md`：那次门禁跑在本文件写出**之前**，
   `v202` 有 `NOTES.md`、`v223` 还没有 ⇒ `git diff --stat` 记成一次删除。
   `pre_submit.py:94-104` 的名字解析对 `--stat` 的引号/rename 记法不做处理，行尾那个 `"` 是解析残留，
   **不是失败**（该行仍是 `OK`）。`NOTES.md` 落盘后这一行会变成 `NOTES.md`（本条按 lead 指令未重跑门禁）。
2. `S4 = 64/519` 与 `v202` 同数。**不许读成"两包等价"**（§1.6 第 3 条）；
   S4 只是"与内置字面参考的分歧计数"，语义标签以 `S6` 为准。

> 归档：门禁原文另存 `build/logs/_v223_gate.txt`（569 B）、`cell_diff` 全 58 格另存
> `build/logs/_v223_cell_diff.txt`、A/B 另存 `build/logs/_v223_ab.log`。
> 两个控制台日志原先被 PowerShell 用控制台码页误解码（中文成乱码、ASCII 完好），
> 上面引用的中文按会话原文补回，`RESULT:`/`S6`/`S3`/`64/519`/`24823` 等 ASCII 部分与原日志逐字核对过。

---

## 4.5 纪律自检（8.3 / 8.5：这条分支到底跑没跑）

| 检查 | 结论 | 证据 |
|---|---|---|
| 改动是否在死代码里 | **否** | B 组 `same=False`，差异恰好 12 个元素，位置与"批号变了的 4 个查询"对齐 |
| `by==1` 的等价是构造的还是实测的 | **两种都有** | 构造：`b≡0`；实测：A 组 12/12 逐字节相同 |
| 是否只改了一维 | 语义上**是** | §1.7 Q1 的表格（1 处口径偏差 + 1 处配套 + 1 处注释） |
| 门控变量是否被驱动置位 | **是** | IO 环境 `RADIUS_SEG=1 / RADIUS_BXMODE=1`，`a.bx/by = len(ptr)-1`，与 `SetTiling` 对齐 |
| 是否拿共享 `build/radius_io.exe` 凑读数 | **否** | A/B 全在 `build/_v223_build/{build_v202,build_v223}/` 私有目录编译（`RADIUS_PRIVATE_BUILD`） |
| 与 v202 的等价是否被 S4 的 `64/519` 支持 | **否**（明确否认） | §1.6 第 3 条 |
| 未覆盖的格是否写清 | **是** | §1.5（`bx==1 && by>1`）、§1.6（真机 / `a.r` / 退化输入） |
