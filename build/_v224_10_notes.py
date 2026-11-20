# -*- coding: utf-8 -*-
"""[v224] 生成 ops/radius/v224-wrapequal/NOTES.md（LF-only，UTF-8，无 §5）。

门禁原文从 build/_v224_03_gate.log 注入；写完后必须再跑一次门禁并与注入文本比对。
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal')
OLD = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
OUT = os.path.join(PKG, 'NOTES.md')
GATE = os.path.join(ROOT, 'build', '_v224_03_gate.log')
CELL = os.path.join(ROOT, 'build', '_v224_02_cell_diff.log')
ABC = os.path.join(ROOT, 'build', '_v224_04_abc.log')
EDGE = os.path.join(ROOT, 'build', '_v224_07_edge.log')
PATCH = os.path.join(ROOT, 'build', '_v224_05_diff_u0.patch')


def read(path):
    if not os.path.exists(path):
        return '(该日志尚未生成)'
    with io.open(path, 'r', encoding='utf-8') as fh:
        return fh.read().replace('\r\n', '\n').rstrip('\n')


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def size(path):
    return os.path.getsize(path)


def nlines(path):
    with open(path, 'rb') as fh:
        return fh.read().count(b'\n')


FILES = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']

gate = read(GATE)
cell = read(CELL)
abc = read(ABC)
edge = read(EDGE)
patch = read(PATCH)
_check = read(os.path.join(ROOT, 'build', '_v224_11_check.log'))
check_verdict = '\n'.join([l for l in _check.split('\n')
                           if l.startswith('检查文件数') or l.startswith('LF-ONLY RESULT')])
if not check_verdict:
    check_verdict = '(体检尚未运行)'

k_new = os.path.join(PKG, 'op_kernel/radius.cpp')
k_old = os.path.join(OLD, 'op_kernel/radius.cpp')

rows = []
for rel in FILES:
    a = os.path.join(OLD, rel)
    b = os.path.join(PKG, rel)
    same = (md5(a) == md5(b)) and (size(a) == size(b))
    rows.append('| `%s` | `%s` | %d | %s |' % (
        rel, md5(b), size(b),
        '与 v218 逐字节相同' if same else '**已改**（v218：`%s`，%d B）' % (md5(a), size(a))))

# cell_diff 的 12 行逐用例 + 升序前 6
cell_lines = cell.split('\n')
case_rows = [l for l in cell_lines if l.strip().startswith('case')]
head6 = []
started = False
for l in cell_lines:
    if l.strip().startswith('cell') and 'mismatch' in l:
        started = True
        continue
    if started and l.strip():
        head6.append(l)
    elif started and not l.strip():
        break
head6 = head6[:6]

total_bytes = sum(size(os.path.join(PKG, r)) for r in FILES)

body = '''# v224-wrapequal —— 环绕扫描 × 等分批映射 × 全局剔除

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

命令（仓库根 `D:\\cann_gcc_2026_mfg`）：

```
git --no-pager diff --no-index --unified=0 ops/radius/v218-wrapscan/op_kernel/radius.cpp ops/radius/v224-wrapequal/op_kernel/radius.cpp
```

**stdout 逐字**（`--unified=0`，无上下文行；共 **15 个 hunk**、**+38 / −29** 行，其中纯代码 **+15 / −25**）：

```
{PO__PATCH}
```

**逐 hunk 说明**（15 个 hunk、5 类）：

| # | hunk | 内容 | 性质 |
|---|---|---|---|
| 1 | `@@ -12 +12,2 @@` | 文件头 C7（"`b` 是查询 `i` 在 `ptr_y` 里所属的批" → "`b = i*by/m` 等分批号；v218 是 `ptr_y` 二分"） | 注释 |
| 2 | `@@ -115,0 +117,2 @@` | `RadiusScanQuery` 头上加 2 行：**`xb` 现在只是环绕起点**，不再兼任剔除原点 | 注释 |
| 3 | `@@ -117 +120 @@` | 函数签名删掉 `int64_t yb`（改动 2 的连带结果，局部剔除原点不再存在） | **代码** |
| 4 | `@@ -132,0 +136,3 @@` | 环绕循环前加 3 行：剔除基准换成全局 `j == i`、仍受 `ignSame` 门控、只在 `px[b]==py[b]` 时与旧判据重合 | 注释 |
| 5–9 | `@@ -142/-150/-158/-166/-177` | **5 处剔除判据**：`((j+d) - xb) == (i - yb)` → `(j+d) == i`（`d = 0,1,2,3` 的 4 点展开 + 尾部循环） | **代码（改动 ②）** |
| 10 | `@@ -196 +202,2 @@` | `RadiusRunRange` 头上加 2 行：批号不再二分+单调前进，改为每条查询直接算 `i*by/m` | 注释 |
| 11 | `@@ -199,14 +206,8 @@` | **删掉整段二分 + 单调前进**（`int64_t b = 0;` … `b = lo;`，14 行），换成 **`by<=0 \\|\\| m<=0` 早退**（整段 `(-1,-1)`、绝不做除法）+ 三行 `braw`/钳位注释 | **代码（改动 ①）** |
| 12 | `@@ -215,4 +216,7 @@` | `while ((b+1) < by && py[b+1] <= i) ++b;`（4 行）→ `const int64_t braw = (i*a.by)/a.m;` + 钳位 `b` 到 `[0, bx-1]`（7 行） | **代码（改动 ①）** |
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

`op_kernel/radius.cpp`：**md5 `{K_MD5}`，{K_BYTES} B，{K_LINES} 行**
（底座 `v218`：md5 `{O_MD5}`，{O_BYTES} B，{O_LINES} 行）

| 文件 | md5 | 字节 | 相对 `v218` |
|---|---|---|---|
{ROWS}

其它体检（全部通过）：

* 4 个上传文件 **CRLF = 0**（`pack_gate` A6 通过，`pre_submit` S1 绿）；
  `op_host/CMakeLists.txt` **保留底座原本的 24 处 CRLF**——它不是"上传的 4 个源文件"之一，
  且"整包二进制复制"要求它逐字节不变（A6 只查那 4 个）。
* 编译面 **{SURF} KB / 390 KB**（`pack_gate` A2）。
* 8 文件合计 **{TOTAL} B**（`pre_submit` S2 原文："8 文件齐备，合计 {TOTAL} B"）。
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
@@GATE@@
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
{CASES}
```

**语义格比对（全 12 用例错元素总数，升序）前 6 名**：

```
{HEAD6}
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
> `build/_v224_io_v218` / `build/_v224_io_v224`，**共享的 `radius_io.exe` 一次都没被写过**。

```
$env:PYTHONIOENCODING="utf-8"; python build/_v224_abc.py
```

**stdout 逐字**：

```
{ABC}
```

三组的读法：

* **A（单批等价，5 条）**：`bx=by=1` ⇒ `ptr_x=[0,n]`、`ptr_y=[0,m]`；等分映射恒 `b=0`，
  局部剔除 `(j-0)==(i-0)` ⟺ 全局 `j==i` ⇒ **两处改动同时退化**，`same=True 5/5`（含 `d=3`、`ign=True`、
  `same_points`、`m=1`、`n=100/m=8`）。这就是"改动在单批上完全不可见"的**真 kernel** 证据。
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
{EDGE}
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
| 字节 | {O_BYTES} → {K_BYTES}（**+{DBYTES} B**，编译面 +{DSURF} KB，远低于 390 KB 悬崖） |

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
   届时本 kernel 会在 case04 上当场失配（\u2014\u2014 现在的 `beyond-clamp-last` 在它身上是 198 个错元素）。
3. **`S4` 64/519**：与底座一字不差，属参考内置的"题面字面窗"假设；`S6` 全等时被豁免。
4. **本地证据的边界**：`cell_diff`/`hostsim` 走的是 `--io-*` 链路并显式置 `RADIUS_SEG=1`、`RADIUS_BXMODE=1`
   （避免 `a.seg` 死代码陷阱，纪律 8.5）；`_v224_edge.py` 是自己构造 `RadiusCoreArgs` 的旁路探针，
   **两条不是同一条链路**，读数分别只支持各自覆盖的分支。
5. **未提交、未跑判题机**：本包没有任何 sid / 用例读数；`§5` 按交付要求**不写**（本地-only 文档）。
6. **不是单变量**：见页面顶部 ⚠️。若要归因，需要另做 `v224-map`（只改映射）与 `v224-excl`（只改剔除）
   两个派生包 —— **本次未做**（超出授权范围）。

**④ 文件体检（全部生成物 LF-only、无控制字符）**

（`build/_v224_11_check.py` 逐个文件数 `CRLF` / 裸 `CR` / 控制字符，并验 UTF-8；
逐文件明细在 `build/_v224_11_check.log`，这里只贴结论两行）

```
@@CHECKVERDICT@@
```
'''

surf = round((size(k_new) + size(os.path.join(PKG, 'op_host/radius.cpp'))
              + size(os.path.join(PKG, 'op_kernel/radius_tiling.h'))
              + size(os.path.join(PKG, 'op_kernel/tiling_key_radius.h'))) / 1024.0, 1)
osurf = 22.0
body = (body.replace('{PO__PATCH}', patch)
        .replace('{K_MD5}', md5(k_new)).replace('{K_BYTES}', str(size(k_new)))
        .replace('{K_LINES}', str(nlines(k_new)))
        .replace('{O_MD5}', md5(k_old)).replace('{O_BYTES}', str(size(k_old)))
        .replace('{O_LINES}', str(nlines(k_old)))
        .replace('{ROWS}', '\n'.join(rows))
        .replace('{SURF}', '%.1f' % surf)
        .replace('{TOTAL}', str(total_bytes))
        .replace('{GATE}', gate)
        .replace('{CASES}', '\n'.join(case_rows))
        .replace('{HEAD6}', '\n'.join(head6))
        .replace('{ABC}', abc)
        .replace('{EDGE}', edge)
        .replace('{DBYTES}', str(size(k_new) - size(k_old)))
        .replace('{DSURF}', '%.1f' % (surf - osurf)))
body = body.replace('@@GATE@@', gate).replace('@@CHECKVERDICT@@', check_verdict)

with io.open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(body)
print('WROTE', OUT, size(OUT), 'bytes')
