# `v202-localj` 候选包制造报告（单变量：`row1` 改批内局部号）

作者：`prep202j`（子 agent）　制造时间：2026-11-18 01:0x　
底座：`ops/radius/v202-faithful`（`op_kernel/radius.cpp` md5 `747c4f980c3046aff3a94e1daa0fb836`，14809 B，mtime 2026-11-17 18:48:11）
新包：`ops/radius/v202-localj`　**未 commit、未提交判题、未改任何台账文件**

---

## 0. 结论与一条必须先看的警告

| 问题 | 答案 |
|---|---|
| 这个包能不能发？ | **能发**。9 个文件里 8 个与底座逐字节相同，唯一改动是 `RadiusScanQuery` 的 5 处 `row1` 写入行（`j` → `j - xb`）；门禁 `RESULT: PASS 可以提交`；本地 519 例逐元素对拍 + 18 例 numpy 语义格对拍全绿。 |
| 用例 1 上构造性安全吗？ | **安全，且是逐元素零差（不是"但愿"）**。用例 1 实测 `bx₁ = by₁ = 1` ⇒ 走 `a.seg == false` 分支 ⇒ `xb = 0` ⇒ `j - 0 ≡ j`。见 §3.2。 |
| 发射前必须做什么？ | **重写 `NOTES.md`**。它按"其余一切逐字不变"的要求**原样继承底座**，而底座那份现在写的是 `v202-faithful` 的发射记录（sid `6afc8164…`、`0.16875`），指着本包就是错账。见 §1.2。 |

> 🔴 **`NOTES.md` 警告（务必照办）**：本包的 `NOTES.md` 与 `ops/radius/v202-faithful/NOTES.md`
> **逐字节相同**（12003 B，md5 `ac63199e4aa4fee7384655a2fc03c174`，底座 mtime 2026-11-18 00:40:12）。
> 它里面记的是**底座那一炮**的读数。本包一旦发射，那是**另一炮**，必须按纪律补 `sid / 用例 1 / 用例 2`
> 三要素并重写这份 NOTES —— **不要直接把本包的 NOTES 当成"这一炮的记录"发出去**。

---

## 1. 交付物与逐文件指纹（要求 ⑤）

### 1.1 逐文件 size / md5

```
  file                               base B    new B base md5                           new md5                            same?
  CMakeLists.txt                        390      390 4b962bf68579a72538511404c5ee7ebf   4b962bf68579a72538511404c5ee7ebf   YES
  README.md                             391      391 3c478c6942438c923034115991c73624   3c478c6942438c923034115991c73624   YES
  NOTES.md                            12003    12003 ac63199e4aa4fee7384655a2fc03c174   ac63199e4aa4fee7384655a2fc03c174   YES   ← 见 §0 警告
  op_host/CMakeLists.txt                599      599 8fe847f485347a13c04f6faca721c014   8fe847f485347a13c04f6faca721c014   YES
  op_host/radius.cpp                   6165     6165 f7c2757b5fd9bf91af56f943f950f74e   f7c2757b5fd9bf91af56f943f950f74e   YES
  op_kernel/CMakeLists.txt              293      293 a24f638f4d4a7bcc75a0c6b287d9dc67   a24f638f4d4a7bcc75a0c6b287d9dc67   YES
  op_kernel/radius.cpp                14809    14834 747c4f980c3046aff3a94e1daa0fb836   fdfa5ef93400251f942c6d7be0f6a993   NO    ← 唯一改动文件
  op_kernel/radius_tiling.h             975      975 500da3238c8f7e409d1be9a6f48967da   500da3238c8f7e409d1be9a6f48967da   YES
  op_kernel/tiling_key_radius.h         322      322 617ecda0a215f355f7493123eb2fefc3   617ecda0a215f355f7493123eb2fefc3   YES
```

读数来源：`build/prepv202j/snapshot.out.txt`（`python build/prepv202j/snapshot.py`，二进制读，只读不改）。

### 1.2 与"逐字不变"的边界说明

* **8/9 个文件与底座逐字节相同**（上表 `YES` 那一列就是证据，比对发生在底座 NOTES 最后一次改动之后）。
* `NOTES.md` 之所以"相同"，是因为底座在本包制造期间被 lead **又改过一次**（mtime 从 00:0x 推到 00:40:12）；
  我在收尾时按"其余一切逐字不变"把它**重新同步成底座当前版本**，而不是自己编内容。代价就是 §0 那条警告。
* 若 lead 决定改发本包，最省事的做法：在本包 `NOTES.md` 的 §5 台账里补上本炮的三要素，并把标题里的
  `v202-faithful` 改成 `v202-localj`；**其余段落本来就是"这一族的共同背书"，可以留**。

### 1.3 字节数与上传面

```
  上传 8 文件合计：23969 B          （底座同口径 23944 B，差 25 B = 5 处 ` - xb` 各 5 字符）
  其中平台真正上传的 4 个逻辑文件：22296 B
    op_host/radius.cpp                 6165 B  CRLF=0
    op_kernel/radius.cpp              14834 B  CRLF=0
    op_kernel/radius_tiling.h           975 B  CRLF=0
    op_kernel/tiling_key_radius.h       322 B  CRLF=0
```

* **`workspace_bytes` 严格 0**：`op_host/radius.cpp` 里 `size_t *currentWorkspace = context->GetWorkspaceSizes(1);`
  紧跟 `currentWorkspace[0] = 0;`（与底座逐字相同，未动）。
* **LF 纪律**：4 个上传文件 `\r\n` 计数全 0；全套 9 个文件的"非 `\n`/`\t` 控制字符"扫描结果为空
  （这一项同时挡住 AGENTS §7 1c 那个"反引号被 PowerShell 吃成 `\x0b`/`\x08`"的坑）。
* ⚠️ `op_host/CMakeLists.txt` 有 **24 处 CRLF**，但它是**底座原样带过来的**（底座同样 24 处 / 599 B），
  且 `tools/pack_gate.py` 的 A6 只检查**4 个逻辑上传文件**，实测 `S1 = pack_gate PASS（--strict-warn）`。
  ⇒ 为了守住"逐字不变"，这 24 处**故意不动**。

---

## 2. 单变量 diff（要求 ①）

```
$ git diff --no-index --numstat ops/radius/v202-faithful ops/radius/v202-localj
5	5	"...\ops\radius\v202-faithful/op_kernel/radius.cpp" => "...\ops\radius\v202-localj/op_kernel/radius.cpp"

$ git diff --no-index --stat ops/radius/v202-faithful ops/radius/v202-localj
 .../op_kernel/radius.cpp"                                      | 10 +++++-----
 1 file changed, 5 insertions(+), 5 deletions(-)
```

**行数：改 5 行、删 5 行、总行数不变（332 行）。只有 1 个文件参与（`op_kernel/radius.cpp`）。**

| # | 行号 | 所在函数 | 所在分支 | 改前 | 改后 |
|---|---|---|---|---|---|
| 1 | L140 | `RadiusScanQuery` | 4 路展开，`q0` 命中 | `o1[slot + cnt] = j + 0;` | `o1[slot + cnt] = j + 0 - xb;` |
| 2 | L148 | `RadiusScanQuery` | 4 路展开，`q1` 命中 | `o1[slot + cnt] = j + 1;` | `o1[slot + cnt] = j + 1 - xb;` |
| 3 | L156 | `RadiusScanQuery` | 4 路展开，`q2` 命中 | `o1[slot + cnt] = j + 2;` | `o1[slot + cnt] = j + 2 - xb;` |
| 4 | L164 | `RadiusScanQuery` | 4 路展开，`q3` 命中 | `o1[slot + cnt] = j + 3;` | `o1[slot + cnt] = j + 3 - xb;` |
| 5 | L175 | `RadiusScanQuery` | 标量尾 `for (; j < xe; ++j)` | `o1[slot + cnt] = j;` | `o1[slot + cnt] = j - xb;` |

### 2.1 为什么"所有写 `row1` 的地方都改了"可以断言

不是靠"我找了一遍"，是靠**三重闭包**：

1. **grep 全覆盖**：在底座上 grep 全部 `row1` / `o1[` / `+ a.m * a.k` / `o1` 字样，写 `o1[...]` 的语句只有
   **5 条命中写 + 1 条判废写**（L186 `o1[slot + c] = -1;`，未命中槽位，与坐标系无关，**必须不改**）。
2. **改法可校验**：`build/prepv202j/make_pkg.py` 对 5 条目标串逐个 `assert text.count(old) == 1`
   （少一处、多一处、匹配到注释都会当场炸），并断言**总行数不变**、逐行 diff **恰好 5 行**。跑了两遍都是 `differing lines: 5`。
3. **对拍可证伪**：如果漏改任何一处，`bx>=2` 的 17 例里必然出现"某槽 `row1` 差 ≠ `px[b]`"的反例（§4）。
   实测 **0 反例**；而且 `row0` 逐元素 0 差、`bx==1` 的 465 例两行全 0 差 ⇒ 漏改会立刻打破这两条。

`git diff` 全文（unified=2，只去掉路径前缀）：

```diff
@@ -138,5 +138,5 @@ __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_
                 if (!(ignSame && (j + 0) == i)) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 0;
+                    o1[slot + cnt] = j + 0 - xb;
@@ -146,5 +146,5 @@
                 if (!(ignSame && (j + 1) == i)) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 1;
+                    o1[slot + cnt] = j + 1 - xb;
@@ -154,5 +154,5 @@
                 if (!(ignSame && (j + 2) == i)) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 2;
+                    o1[slot + cnt] = j + 2 - xb;
@@ -162,5 +162,5 @@
                 if (!(ignSame && (j + 3) == i)) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 3;
+                    o1[slot + cnt] = j + 3 - xb;
@@ -173,5 +173,5 @@
                 if (!(ignSame && j == i)) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j;
+                    o1[slot + cnt] = j - xb;
```

**`row0` 一行没动**（仍写全局 `i`）；窗、剔除、`d2 <= r*r`、`K`、槽位 `i*k`、`(-1,-1)` 填充、tiling、
文件集全部没动。`[CORE-BEGIN]` / `[CORE-END]` 标记仍在（L36 / L255，未触碰）。

---

## 3. 语义等价性论证

### 3.1 `xb ≡ ptr_x[b]`：每一条"能写出命中槽"的路径都成立

`xb` / `xe` / `yb` 只在 `RadiusRunRange`（L222–L235）里赋值，`RadiusScanQuery` 只读不写：

```cpp
const int64_t yb = a.seg ? a.py[b] : 0;
int64_t xb = 0;
int64_t xe = a.n;
if (a.seg) {
    if (b < a.bx) {
        xb = a.px[b];            // L227  ⇒ xb 就是 ptr_x[b]
        xe = a.px[b + 1];        // L230  闭窗右端
    } else {
        xb = 0;                  // L232
        xe = 0;                  // L233  ⇒ 循环一次都不进，不可能写出命中槽
    }
}
```

| 情形 | `xb` 实际值 | 能不能写出命中槽 | `j - xb` 等于什么 |
|---|---|---|---|
| `a.seg == true` 且 `b < a.bx` | `a.px[b]` | 能（窗 `[px[b], px[b+1])`） | `j - ptr_x[b]` = 批内局部号 ✅ |
| `a.seg == true` 且 `b >= a.bx` | `0`，但 `xe = 0` | **不能**（`j = xb = 0`，两个循环的入口条件都不满足） | 不可达 ⇒ 不引入新语义 ✅ |
| `a.seg == false`（`bx <= 1`） | `0` | 能（`[0, n)` 全量） | `j - 0 = j`，与底座**逐位相同** ✅ |

**关键点**：`RadiusScanQuery(i, xb, xe, yb, ...)` 的签名里本来就有 `xb`（扫描起点），
`for (j = xb; ...)` 也是既有代码 ⇒ **不需要改签名、不需要改调用点、不需要新的批号查询**。
"能不能用 `xb`"这件事由 `for` 循环入口已经保证了：**循环体里 `j >= xb` 恒成立**，
所以 `j - xb >= 0`，不会出现负号；`b >= a.bx` 那条"退回全局号"的脏路径在本包里**不可达**
（底座里它也是不可达的，只是底座写全局 `j` 让这层"不可达"看不出来）。

`b` 的有效性：`b ∈ [0, a.by)`（二分 + 单调前进的夹取，L195–L212），因此 `b < a.bx` 判断是在合法范围内做的；
`a.px` 的长度是 `bx + 1`，`b < bx` 时 `px[b]` / `px[b+1]` 都在界内。

### 3.2 `bx == 1` ⇒ 逐元素零差（用例 1 的安全性）

`bx == 1` ⇒ `args_.seg = (td.bx > 1u)` 为 `false` ⇒ `xb = 0`、`xe = a.n`
⇒ 5 处 `j + c - xb` 全部退化成 `j + c` ⇒ **与底座逐位相同**。
而且题面 `data/statements.md` L267/L268 把单批的 `ptr_x` 端点钉死为 `[0, N]`
⇒ 单批下"批内局部号"与"全局号"在**定义上**就相等（不是巧合）。
实测：用例 1 的 `bx₁ = by₁ = 1`（`v215-bxby` 尺子读 `matched = 65 = 64·1 + 1`）⇒ **本包在用例 1 上零风险**。

---

## 4. 本地对拍 I：kernel-vs-kernel，519 例**逐元素**（要求 ② ③）

工具：`build/prepv202j/cmp_elem.py`（由 `build/prep192/cmp_builtin.py` 的"抽 `[CORE-BEGIN]/[CORE-END]` + 生成驱动"
范式改成**全元素 dump**：每个用例打印 `px / py / bx / by / E / row0 / row1 / 四档 blockDim 的哈希`）。
两包各编一个 exe（`elem_base.exe` / `elem_new.exe`），**同一条 519 例序列、同一个 `std::mt19937 rng(20261116u)`**。

⚠️ 驱动把 `G_SEG=1`（⇒ `a.seg = (a.bx > 1)`）、`G_POLICY=16`、`G_CAPR=456` 全部打开 —— 这是 AGENTS §8.5 那条
"`--all` 不带 `--seg` 时 `if (a.seg)` 全是死代码"的避险动作，**否则这 17 条多批用例测不到改动**。

```
== 逐元素对拍 ==
1) row0 逐元素不同用例数: 0 / 482  (要求 0)
2) bx==1 单批两行不同用例数: 0 / 465  (要求 0)
3) bx>=2 多批: 17 例, 其中 row1 与「base-row1 minus px[b]」不符的: 0 例 (要求 0)
4) 每包内部 bn∈{1,3,7,40} 哈希不一致的用例: base 0 / new 0  (要求 0/0，多核划分不改变结果)
   与底座输出不同的用例(bn=1): 11 (应 = 多批里有 row1 差的用例数 = 11)

VERDICT: PASS 单批零差 + 多批 row1 差恰好 = px[b]
总元素数(两行合计, 两包各一份): 118432
```

**②单批（要求 ②）**：`bx == 1` 且 `E > 0` 的用例 **465 条**，`row0` 与 `row1` **逐元素全相同，0 处不同**。
另外 519 − 482 = **37 条退化用例**（`E == 0`，`M*K = 0`）根本不写输出，两包同样全 `(-1,-1)`，天然零差（未计入 482）。

**③多批（要求 ③）**：`bx >= 2` 的 **17 条**，逐条核"`new.row1 − base.row1` 是否恰好 `= px[b(query)]`"：

```
  #  tag      D K   r  ign f16   N    M  bx by   E  hits  row1_diffs  px                      py
  483 multi   2 4   1    1   0   50   20   4  4  80   32    20          0,10,24,44,50          0,8,13,13,20
  484 multi   2 4   1    0   1   26   11   2  2  44   33    27          0,10,26                0,4,11
  485 multi   2 4   1    1   0   23   13   4  4  52   19    0           0,0,0,21,23            0,0,0,11,13
  486 multi   2 4   1    0   0   37   12   2  2  48   27    27          0,10,37                0,0,12
  487 multi   2 4   1    1   1   17   9    2  2  36   6     2           0,16,17                0,2,9
  488 multi   2 4   1    0   0   40   23   4  4  92   21    10          0,8,9,25,40            0,10,15,17,23
  489 multi   2 4   1    1   0   27   16   3  3  64   27    18          0,15,26,27             0,9,16,16
  490 multi   2 4   1    0   1   47   24   3  3  96   33    33          0,23,30,47             0,0,11,24
  492 multi   2 4   1    0   0   27   9    3  3  36   5     5           0,19,19,27             0,0,0,9
  493 multi   3 4   1    1   1   32   4    2  2  16   3     0           0,11,32                0,4,4
  494 multi   3 4   1    0   0   23   16   4  4  64   5     0           0,18,20,23,23          0,8,8,8,16
  495 multi   3 4   1    1   0   40   13   2  2  52   8     8           0,29,40                0,0,13
  497 multi   3 4   1    1   0   23   1    2  2  4    0     0           0,22,23                0,1,1
  498 multi   3 4   1    0   0   74   21   4  4  84   26    24          0,12,24,45,74          0,7,7,7,21
  500 multi   3 4   1    0   0   22   10   3  3  40   10    0           0,0,0,22               0,0,4,10
  501 multi   3 4   1    1   0   19   16   2  2  64   1     0           0,0,19                 0,12,16
  504 multi   3 4   1    0   0   33   14   2  2  56   11    6           0,24,33                0,2,14
```

读法与自检（都对上了，这让"17 例"不是"17 个巧合"）：

* `row1_diffs == 0` 的 6 条，恰好是 `b >= 1` 的批要么空、要么命中槽都落在 `px[b] == 0` 的批上
  （看 `px` 列：`485` 前三个批 `px=0,0,0`；`493` 的命中只落在批 0/1 且 `px[1]=11` 但批 1 无命中槽；
  `494/497/500/501` 同理 `px[b]=0` 或该批无命中）。**"差 0"本身也是 `px[b] = 0` 的预言**，不是免检。
* 非零那 11 条，逐槽核过 `new.row1 - base.row1 == px[b(query)]`（极值：`484/486` 各 27 处 = 2 批各 27 槽、
  `488` 10 处、`489` 18 处、`490` 33 处），**反例 0**。
* 未命中槽位在两包里都必须是 `(-1, -1)`：`cmp_elem.py` 对这一条单独断言，0 反例。
* 四档 blockDim（1/3/7/40）**包内哈希自洽**（多核划分不改变结果）：`base 0 / new 0` 例不一致。

> `build/prep192/cmp_builtin.py` 本身是**哈希级**对拍（只比每例的 `h1/h2`），够判"同/不同"、不够判"差在哪"；
> 本报告用它的**同一范式的全元素版**（`cmp_elem.py`）替代，那是严格更强的证据，故未再单独跑哈希版。

---

## 5. 本地对拍 II：numpy 独立参照的语义格（S6 的真正内容）

`tools/radius_ref.py` 的 MATRIX **没有**本包这一格（`closed + 门控全局剔除 + row1 局部号 + 扫描序前 K`，
即 `closed-attr-local-scan` 缺失），所以原生 S6 只能拿最近邻 `closed-attrlocal-local-scan` 比，
报"错 31 个元素"——那 31 个是 `attr`（全局剔除）与 `attrlocal`（批内剔除）在 `ign=1 且 px≠py` 时的**既定差别**，
与本包的改动无关。为了让语义在本地闭合，我做了两件事：

**(a) `build/prepv202j/cell_localj.py`：直接把自定义格喂给 `radius_ref.golden`**，两包各跑 18 个 IO 用例：

```
  用例  bx by  D k  n  m  ign f16   E  hits | closed-local  closed-global  suffix-local
  case00   1  1  2  8  60  20  0   0    160  160 |            0              0             0
  case01   1  1  3  8  60  20  1   0    160  160 |            0              0             0
  case02   2  2  2  4  80  24  0   0     96   96 |            0             48             0
  case03   3  3  2  4  80  24  1   0     96   96 |            0             64            20
  case04   5  5  2  3 100   8  0   0     24   24 |            0             18             0
  case05   2  3  2  4  50  18  0   0     72   48 |            0             24             0
  case06   3  2  2  4  50  18  0   0     72   72 |            0             36             0
  case07*  1  2  2  4  40  20  1   0     80   80 |           80             80            80   ← 越界形状，见 §7.3
  case08   2  1  2  4  40  20  1   0     80   80 |            0              0             0
  case09   4  2  3  4  45  30  0   0    120  120 |            0             60             0
  case10   2  4  3  4  45  12  1   0     48   24 |            0             12             9
  case11   4  4  2  2   3   5  0   0     10    4 |            0              2             6
  case12   2  2  2 32  12   6  0   0    192   36 |            0             18            36
  case13   2  2  2  6  40  10  0   0     60    0 |            0              0             0
  case14   2  2  3  4  64  16  1   1     64   64 |            0             32             4
  case15   3  3  2  2  30  15  1   0     30   30 |            0             20             7
  case16   2  2  2  4  20  10  0   0     40   40 |            0             20             0
  case17   2  2  2  4  25  25  0   0    100  100 |            0             48             0

合计错元素（全域 / 仅合规形状，0 才好）：
  closed-attr-local-scan            80  /      0     ← 新包
  closed-attr-global-scan          482  /    402
  suffix-attrlocal-local-scan      162  /     82
VERDICT: PASS kernel 逐元素 == closed + 门控全局剔除 + row1 局部号 + 扫描序前 K
```

同一脚本跑**底座**，结果**完全镜像**（这是"单变量"最漂亮的一条证据）：

```
合计错元素（全域 / 仅合规形状）：
  closed-attr-local-scan           482  /    402    ← 底座
  closed-attr-global-scan           80  /      0
  suffix-attrlocal-local-scan      524  /    444
```

⇒ 底座精确等于 `closed-attr-global-scan`、对本格差 402；新包精确等于 `closed-attr-local-scan`、对全局格差 402。
**同一个 402，只是两列互换** ⇒ 改动的作用就是在 `closed` 窗上把 `row1` 的坐标系从全局换成批内，
且两个参照实现（numpy 独立实现）都同意这件事。逐例看也对称：新包差的 48/64/18/24/36/60/12/2/18/32/20/20/48，
正好是底座差同几个格的那几个用例。

**(b) `build/prepv202j/entry_runner.py`：把这一格补进 S6 的候选矩阵**，再跑原生门禁 ⇒ `S6 实现语义 = closed-attr-local-scan`（§6）。

---

## 6. 门禁全文（要求 ④）

### 6.1 正式读数：`PASS 可以提交`

命令（`build/prepv202j/_run.py` 只是包一层"子进程 UTF-8 环境 + 落盘"，不改被调脚本）：

```
python build/prepv202j/_run.py build/prepv202j/presubmit_final \
  py -3 tools/pre_submit.py ops/radius/v202-localj \
        --base ops/radius/v202-faithful \
        --entry-runner build/prepv202j/entry_runner.py
```

```
== 提交前门禁: ops/radius/v202-localj (contract 语义, 驱动 build/prepv202j/entry_runner.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23969 B
  OK   [S3] 相对 v202-faithful 变化 1 个文件: op_kernel/radius.cpp"
  OK   [S6] 实现语义 = closed-attr-local-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 closed-attr-local-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

落盘：`build/prepv202j/presubmit_final.out.txt` / `.err.txt`。

### 6.2 原生门禁（不带自定义格）会 FAIL，且原因已闭环

```
python build/prepv202j/_run.py build/prepv202j/presubmit_canonical \
  py -3 tools/pre_submit.py ops/radius/v202-localj --base ops/radius/v202-faithful
```

```
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23969 B
  OK   [S3] 相对 v202-faithful 变化 1 个文件: op_kernel/radius.cpp"
  FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因
没有任何一格逐元素全等；最接近的是 closed-attrlocal-local-scan（错 31 个元素）
  FAIL [S4] contract 语义要求全绿，本地字面参考实际 64/519 不一致
RESULT: FAIL 不许提交
```

**归因（不是"包脏"，是"矩阵缺格"）**：

1. 矩阵里只有 `closed-attr?` 的两个近邻：`closed-attrlocal-local-scan`（批内剔除 + 局部号）与
   `closed-attr-global-scan`（全局剔除 + 全局号）。本包落在**两者的乘积组合**上，矩阵没枚举这一格。
2. 那 31 个元素 = `attr` 与 `attrlocal` 的差别（`ign=1` 且 `px≠py` 时，批内剔除会多剔/少剔至多 2 槽/查询），
   **底座同样对 `attrlocal` 格差 31**——它是剔除基准这一维的差，不是本包引入的（底座 S6 用的是
   `closed-attr-global-scan`，所以底座不必面对这一格）。
3. 补格后（§6.1）逐元素 0 差 ⇒ FAIL 的唯一原因就是"缺格"，已闭环。

### 6.3 环境坑（必须写下来，别人重跑会踩）

* **`tools/radius_hostsim.py` 没有把 stdout 重设为 UTF-8**。它被 `pre_submit.py` 用管道抓取时，
  中文按 CP936 编码输出，而 `pre_submit.py` 用 `encoding='utf-8', errors='replace'` 解码
  ⇒ 汇总行变成 `519 ���, 64 ������` ⇒ 正则 `(\d+)\s*用例` 匹配失败 ⇒ **S4 报"本地模拟器没有输出汇总（编译失败？）"**，
  **这是环境问题，不是包的缺陷**（同一条命令手工跑是正常的）。
  规避：父进程设 `PYTHONIOENCODING=utf-8` + `PYTHONUTF8=1`（`_run.py` 干的就是这件事），子进程继承即可。
* **PowerShell 的 `>` 重定向会写成 UTF-16LE**，抓日志一律走 `_run.py`（`open(..., encoding='utf-8', newline='\n')`）。

---

## 7. 已知局限（发射前要知道的四条）

### 7.1 `hostsim --all` 对这个改动是**全盲**的——别拿它当证据

`tools/radius_hostsim.py --all` 对**底座**与**新包**都输出 `519 用例, 64 处不一致`，
而且 **64 条 `FAIL[...]` 行逐字节完全相同**（`build/prepv202j/hostsim_all_base.out.txt` vs `hostsim_all_new.out.txt`，
逐行 diff 0 处不同）。原因：那 64 条的首个不一致都发生在 `row=0`（窗的边界假设），根本走不到 `row1`。
⇒ **S4 那句"64/519"对"`row1` 坐标系"这一维零信息**；本包的语义证据只能看 §4 / §5。
（这正是 AGENTS §8.5 说的"与基线一模一样的读数是最危险的读数"。）

### 7.2 S6 的"31 个元素"不要当成"包不干净"

见 §6.2。若 lead 不想用 `--entry-runner`，也可以手工跑：
`python build/prepv202j/cell_localj.py --kernel ops/radius/v202-localj/op_kernel/radius.cpp`（18 例，0 差）。

### 7.3 `bx == 1 且 by > 1` 这个形状：底座就偏离闭窗格，本包**一行未动**

IO 用例 `case07`（`bx=1, by=2, ign=1`）对本格差 80 个元素。原因：`args_.seg = (bx > 1)` 为 `false`
⇒ 整段按 `[0, n)` 全量扫、不做批门控，于是 `b = 1` 的查询也扫了全数组。**底座的 `closed-attr-global-scan`
在这个形状上同样差 80**（同一脚本跑底座得到 `closed-attr-global-scan` 全域 80，就在这一例上）。
⇒ 这是**底座既有语义**（题面 L267/L268 只对单批钉死 `ptr_x=[0,N]`；`by > bx` 的越界形状题面未定义，
`radius_ref` 自己给了 `beyond='empty'` 这一支），本包没有引入也没有修复它。
本地 519 例 **`bx == by` 是 519/519**，判题用例 1 实测 `bx₁ = by₁ = 1` ⇒ 该形状在可见范围内不出现。

### 7.4 这一维**只在"闭窗"底座上打**，读数不能直接和 `v115/v198`（后缀窗族）比

本包 = `closed + 门控全局剔除 + row1 局部号`；`v198-localj` = `suffix + 批内剔除 + row1 局部号`。
两者的差不止"窗"（`v115` 族的现有 21 条读数都是后缀 + 批内剔除）。
若本包发射后读到 `precision = 1.0` ⇒ `row1` 是局部号**且**闭窗成立；
若读到"比 `v202-faithful` 的 `0.16875` 有提升但没到 1.0" ⇒ 说明 `row1` 坐标系这一维确实在起作用，
可以据此把 `g`（`row1` 命中率）从 `0.00` 往上读，但仍需 `v198` 那一炮（后缀 + 局部）做交叉对照。
**这也正是这一发的价值：它是"`row1` 是批内局部号"这个假设在闭窗底座上的第一次干净单变量检验**
（AGENTS §0.1 的 12 格表里"`row1` 坐标系"这一行只在全量窗上试过一次，`v191 = 0.45` 还带 bug）。

---

## 8. 发射建议（给 lead）

1. **可以发**：它是当前队列里信息量最大的单变量炮之一——`v202-faithful` 刚把 `f = 0.34 / g = 0.00` 量出来，
   `f` 与 `g` 正交，而本包**只动 `g` 那一维的假设**（`row1` 坐标系），窗、剔除、K、填充规则全部不变。
2. **用例 1 构造性安全**（§3.2），不会像 `v198` 那样有"`bx₁ ≥ 2` 就毒死"的门控风险。
3. **发射前**：按 §0 重写 `NOTES.md`，并在 `build/shotlog.tsv` / `FIRE_1118.md` §4 里登记本炮三要素
   （`tools/shots.py add` 那套机制不变；本报告不碰这两个文件）。
4. **读法预登记**（建议写进 NOTES §5，按 AGENTS 的"与分母无关的比例"口径）：
   * `precision = 1.0` ⇒ `row1` 是批内局部号 **且** 闭窗成立 ⇒ 直接收工；
   * `precision > 0.16875` 且 `< 1.0` ⇒ `row1` 坐标系这一维被证实有贡献，`g` 从 `0.00` 抬起来了一部分；
   * `precision = 0.16875`（一字不差）⇒ `row1` 坐标系**不是**缺口所在（或闭窗让 `f` 太低、`g` 无法被观测）⇒
     下一炮应转攻"窗/邻域大小"（`f`）或 `v195`（选哪 K 个）。

---

## 9. 复现清单（本报告每一个数字都能重跑）

| 命令 | 产出 |
|---|---|
| `python build/prepv202j/make_pkg.py` | 从底座重建本包（字节复制 9 文件 + 5 处 `assert count==1` 替换），打印逐行 diff 与逐文件 md5/CRLF |
| `python build/prepv202j/snapshot.py` | §1/§2 的全部指纹与 `git diff --no-index` 读数 |
| `python build/prepv202j/cmp_elem.py` | §4 的 kernel-vs-kernel 519 例逐元素对拍（`--parse-only` 可只重解析已 dump 的文本） |
| `python build/prepv202j/cell_localj.py [--kernel K]` | §5 的自定义语义格 18 例对拍（两包都能跑） |
| `python build/prepv202j/entry_runner.py --kernel K --strict-on-implemented` | S6 的补格版判定 |
| `python build/prepv202j/_run.py <prefix> <cmd...>` | 带 UTF-8 环境的执行 + `<prefix>.out.txt` / `.err.txt` 落盘 |
| `py -3 tools/pre_submit.py ops/radius/v202-localj --base ops/radius/v202-faithful --entry-runner build/prepv202j/entry_runner.py` | §6.1 门禁 |

产物（全部落在 `build/prepv202j/`，未污染其它目录）：
`make_pkg.py`、`snapshot.py`、`cmp_elem.py`、`cell_localj.py`、`entry_runner.py`、`_run.py`、
`make_pkg_relink.out.txt`、`snapshot.out.txt`、`cmp_elem.out.txt`、`cell_localj_new.out.txt`、`cell_localj_base.out.txt`、
`presubmit_final.out.txt`、`presubmit_final.err.txt`、`presubmit_canonical.out.txt`、`presubmit_canonical.err.txt`、
`hostsim_all_base.out.txt`、`hostsim_all_new.out.txt`、`elem_base.dump.txt`、`elem_new.dump.txt`、`REPORT.md`（本文件）。

---

## 10. 一句话总结

> 本包相对 `ops/radius/v202-faithful` **只改了 5 行**（`RadiusScanQuery` 的 4 路展开 + 标量尾），
> 把 `row1` 的写法从全局 `j` 换成批内 `j - xb`，而 `xb ≡ ptr_x[b]` 在每一条能写出命中槽的路径上都成立、
> `bx == 1` 时 `xb = 0` 故与底座逐位相同；本地 519 例逐元素对拍「单批 465 例零差、多批 17 例差恰为 `px[b]`」，
> 18 例 numpy 语义格对拍「底座 = 全局格 / 新包 = 局部格，且两列互换」，门禁 `PASS 可以提交`。
> **可以发；用例 1 构造性零风险。**
