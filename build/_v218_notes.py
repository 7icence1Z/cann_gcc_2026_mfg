# -*- coding: utf-8 -*-
"""生成 ops/radius/v218-wrapscan/NOTES.md（LF-only；全部证据从磁盘上的日志文件读取，不手抄）。"""
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'ops' / 'radius' / 'v218-wrapscan'
BASE = ROOT / 'ops' / 'radius' / 'v115-suffixlocal'

FILES = ['CMakeLists.txt', 'README.md',
         'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest().upper()


def strip_tail(path, prefixes=('exit=',)):
    lines = Path(path).read_text(encoding='utf-8').split('\n')
    txt = '\n'.join(l for l in lines if not l.startswith(prefixes)).rstrip('\n')
    return txt.replace('\ufeff', '')      # PowerShell Out-File 的 BOM，不属于 stdout


diff = strip_tail(ROOT / 'build' / '_v218_kernel.diff')
gate = strip_tail(ROOT / 'build' / '_v218_gate2.log')
wrap = strip_tail(ROOT / 'build' / '_v218_wrapcheck.log')
base_gate = strip_tail(ROOT / 'build' / '_v218_gate_v115.log').strip('\n')

kn = PKG / 'op_kernel' / 'radius.cpp'
kb = kn.read_bytes()
kmd5 = md5(kn)
kbytes = len(kb)
klines = kb.decode('utf-8').count('\n')

rows = []
for rel in FILES:
    p = PKG / rel
    same = md5(p) == md5(BASE / rel) if rel != 'op_kernel/radius.cpp' else False
    rows.append('| `%s` | `%s` | %d | %s |' % (
        rel, md5(p), p.stat().st_size, '与底座一致（逐字节相同）' if same else '**已改**'))
manifest = '\n'.join(rows)

nf = lambda: None  # noqa: E731  (占位，避免误用 f-string)

doc = f"""# v218-wrapscan —— 环绕扫描（wrap-around scan）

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
{diff}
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

`op_kernel/radius.cpp`：**md5 `{kmd5}`，{kbytes} B，{klines} 行**
（底座 `v115`：md5 `{md5(BASE / 'op_kernel' / 'radius.cpp')}`，{ (BASE / 'op_kernel' / 'radius.cpp').stat().st_size } B，{ (BASE / 'op_kernel' / 'radius.cpp').read_bytes().decode('utf-8').count(chr(10)) } 行）

| 文件 | md5 | 字节 | 相对底座 |
|---|---|---|---|
{manifest}

其它体检（全部通过）：

* 4 个上传文件 **CRLF = 0**（A6 通过）；`op_host/CMakeLists.txt` 保留底座原本的 24 处 CRLF——
  它不是上传文件、且"整包二进制复制"要求它逐字节不变（A6 只查 4 个上传文件）。
* 编译面 22.0 KB / 390 KB（`pack_gate` A2）。
* 8 文件合计 24175 B（`pre_submit` S2）。

---

## §4 门禁输出（原文）

命令（仓库根 `D:\\cann_gcc_2026_mfg`，无 `--dir`）：

```
python tools/pre_submit.py ops/radius/v218-wrapscan --base ops/radius/v115-suffixlocal
```

**stdout 逐字**（末尾 `RESULT: FAIL 不许提交`，退出码 1）：

```
{gate}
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
{base_gate}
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
{wrap}
```

⇒ **{klines} 行的 kernel 与"环绕扫描"参考在 12/12 用例上逐元素 0 差**，覆盖
`bx/by = 1/1, 2/2, 3/3, 2/3, 3/2, 4/4, 2/2(K>N), 2/2(r=0), 2/2(f16), 5/5, 1/1(M*K=1)`
⇒ 其中 9 条 `bx > 1` 的用例（含 `K > N`、`r = 0`、`f16`）是第二段 `[0, xb)` **真的被执行**的证据，
且它们共用同一个 `cnt` 与同一个 `K` 上限。

---

*(§5 = 判题机实测读数：本包**尚未提交**，无可填内容，按交付要求不写本节。)*
"""

out = PKG / 'NOTES.md'
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(doc)

b = out.read_bytes()
assert b.count(b'\r\n') == 0, 'NOTES.md has CRLF'
assert b.count(b'\r') == 0
ctrl = [c for c in doc if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, ctrl
print('NOTES.md md5=%s bytes=%d lines=%d ctrl=%d'
      % (hashlib.md5(b).hexdigest().upper(), len(b), doc.count('\n'), len(ctrl)))
