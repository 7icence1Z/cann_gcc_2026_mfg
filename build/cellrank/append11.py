# -*- coding: utf-8 -*-
"""cellrank/append11 —— REPORT.md 第 11 节：地基核实 + v181 交付。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "REPORT.md")

SEC = u"""
---

## 11 地基核实（file:line）与 v181-pxlookup 交付

### 11.0 三句话

1. **更正**：`v134-closedlocal` 的剔除条件是**批内号** `((j+N)-xb)==(i-yb)`，**不是** 全局 `j==i`，
   所以它**不满足** §10.2 里"与 v173 同语义"的前提。§10.2 的推理仍然成立，但**承重墙只剩 v125 与 v151 两根**，
   v134 只能算**条件性佐证**（条件 = 由 v151 得出的 `by<=1`）。本文已按核实结果改写结论。
2. `ops/radius/v181-pxlookup/` 已建成、已过打包门禁，**但 S6 = `FAIL`**：门禁看穿了这个改动，
   与"预期它仍报 `suffix-attrlocal-global-scan`"不符。**门禁不是看不见，而是明确判它不在矩阵内。**
3. v115 与 v181 在「用例 1 拓扑」上**逐位相同**（5 个用例 MD5 全等），且在 `by>1` 上必然分叉（2 个灵敏度用例）。
   内核实现与自写 numpy 参考在 7 个用例上**逐元素全等** ⇒ 没有写坏。

### 11.1 关键语义行的 file:line 与原文（不经转述，直接来自文件）

生成：`python build/cellrank/verify_gates.py` → `build/cellrank/verify_gates.md`

| 包 | 窗口右端（原文 / 行号） | 剔除条件（原文 / 行号） | `args_.seg`（原文 / 行号） |
|---|---|---|---|
| **v173**-closedattrg | `xe = a.px[b + 1];` **L237** | `if (!(ignSame && (j + 0) == i)) {` **L143**（及 L151/159/167/178 的 `(j+1)/(j+2)/(j+3)/(j) == i`） | `args_.seg = (td.bx > 1u);` **L285**（注：v173 的 `a.seg` 已不被使用，窗口无条件闭合） |
| **v125**-closedglobal | `xe = a.px[b + 1];` **L223** | `if (!(ignSame && (j + 0) == i)) {` **L133**（及 L141/149/157 的 `(j+1)/(j+2)/(j+3) == i`、L168 的 `j == i`） | `args_.seg = (td.ignoreSame != 0u);` **L272** |
| **v151**-closedby | `xe = a.px[b + 1];` **L223** | `if (!(ignSame && (j + 0) == i)) {` **L133**（同上，L168 为 `j == i`） | `args_.seg = (td.by > 1u);` **L272** |
| **v134**-closedlocal | `xe = a.px[b + 1];` **L223** | `if (!(ignSame && ((j + 0) - xb) == (i - yb))) {` **L133**（L168 为 `(j - xb) == (i - yb)`）**← 批内号，与 v173 不同** | `args_.seg = (td.ignoreSame != 0u);` **L272** |
| **v115**-suffixlocal | `xe = a.n;` **L223** | `if (!(ignSame && ((j + 0) - xb) == (i - yb))) {` **L133** | `args_.seg = (td.bx > 1u);` **L272** |

（v125/v134/v151/v115 的 5 处剔除条件在 CORE 段内分别位于 L133/141/149/157/168；v173 因为多了一段 C4 注释整体后移 10 行，位于 L143/151/159/167/178。）

### 11.2 去注释归一化 diff：证明"只差 seg 门控"

`verify_gates.py` 把每个包的 `[CORE-BEGIN]..[CORE-END]` 段抽出来、去掉 `//` 注释与空行后做 unified diff。
**这能抓出"标签相同但代码另有差异"**。结果（基线 = v173，归一化后 181 行）：

| 包 | CORE 段行数 | 相对 v173 的实际差异 | 是否与 v173 同语义 |
|---|---|---|---|
| v125-closedglobal | 187 | ① `RadiusScanQuery` 多一个 `int64_t yb` 形参；② 剔除写成 `j == i`（v173 写 `(j) == i`，**等价**）；③ 窗口块多了 `if (a.seg) {...} else {xb=0; xe=0;}` 门控，且 `xe` 初值 `a.n`；④ 调用点多传 `yb` | **`seg==1` 时逐位同** |
| v151-closedby | 187 | 与 v125 **完全相同**的四处差异（只有 `args_.seg` 的赋值不同，在 CORE 段之外） | **`seg==1` 时逐位同** |
| v134-closedlocal | 187 | 同 v125 的四处，**但 5 处剔除条件都是批内号** | **不同**（等价于 v178） |
| v115-suffixlocal | 187 | 同 v125 的四处，**且 `xe = a.n`** | **不同**（后缀窗） |

⇒ 承重的两个比较是干净的：**v125 与 v151 在 `seg==1` 时与 v173 逐位同**，没有第三条差异。

### 11.3 重写后的推理（结论不变，证据链收窄）

设 `s(pkg)` = 该包在用例 1 上 "跑闭合窗" 的开关：

* **`v125`：`s = (ignSame != 0)`。** 若用例 1 的 `ign == 1`，则 `s=1` ⇒ v125 与 v173 逐位同 ⇒ 必然同样 WA。
  但台账（`build/shotlog.tsv`，sid `6afb76be6bd0f9be373938f2`）**v125 用例 1 = `Pass prec=1 50.692us`**
  ⇒ **`ign == 0`**。**这条不依赖 `by`，是独立的单包论证。**
* **`v151`：`s = (by > 1)`。** 若用例 1 的 `by > 1`，则 `s=1` ⇒ v151 与 v173 逐位同 ⇒ 同样 WA。
  但台账（sid `6afb93616bd0f9be375ac43a`）**v151 用例 1 = `Pass prec=1 43.890us`**
  ⇒ **`by <= 1`**。**这条不依赖 `ign`，也是独立的单包论证。**
* **v134 只能当条件佐证**：它的剔除是批内号，只有在 `by<=1`（由上一条给出）时才退化回 `j==i`。
  在 `by<=1` 前提下，若 `ign==1` 则 v134 与 v173 同 ⇒ 应 WA，但它 Pass（sid `6afb9a7c6bd0f9be376398c1`）
  ⇒ 又一次指向 `ign==0`。**它不能单独承担这条推理。**

于是 §10.2 的结论保持不变：**用例 1 的 `ign=0`、`by<=1`；再叠加 v173≠v115 得 `bx>=2`。**

### 11.4 v181-pxlookup：唯一语义改动与门禁结果

`ops/radius/v181-pxlookup/` 从 **v115** 派生，**只改 1 处**：

```cpp
// v115
while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }
...
xb = a.px[b];
// v181：新增一个查 px 的批号，窗口左端用它
while ((bb + 1) < a.bx && a.px[bb + 1] <= i) { ++bb; }   // bb = searchsorted(px, i, 'right') - 1
...
xb = a.px[bb];
```

未动：窗规则 `[xb, n)`、`b >= bx` 留空（仍按 `b` 判）、剔除 `(j-xb)==(i-yb)`（`yb` 仍取 `ptr_y[b]`）、
`row0=i`、`row1=j`、槽基址 `i*k`、未命中 `(-1,-1)`、fp32 距离与 `<=` 比较。

**已知耦合（诚实记录）**：v115 里 `xb` 同时是"扫描起点"和"剔除的批内号基准"，所以 `xb` 一移位，
剔除的批内号基准跟着移位。这是 v115 代码结构造成的耦合，不是额外引入的第二个变量。

门禁 `python tools/pre_submit.py ops/radius/v181-pxlookup --semantics contract`：

```
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25779 B
  OK   [S3] 相对 v12 变化 2 个文件
  FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因
  没有任何一格逐元素全等；最接近的是 full-attr-global-scan（错 45 个元素）
  FAIL [S4] 语义要求全绿，本地字面参考实际 64/519 不一致
RESULT: FAIL 不许提交
```

**这是本轮最重要的工具学发现：门禁不是"看不见批号映射"，而是把它判成了"不在矩阵内"。**
S6 的做法是把 kernel 放进 519 元素的用例集上真跑，再与 47 格逐元素比，
所以任何走出矩阵的改动都会被它抓到并给出"最接近的格 + 偏多少个元素"（这里 45）。
代价因此比预想的更重：**不是"门禁不管、要靠人担保"，而是"门禁明确不许提交"。**

⇒ 结论：**v181 不建议发**，除非主控愿意接受"顶着一个 `RESULT: FAIL` 的包去提交"。
若要走这条轴，正确做法是先把它**纳入矩阵**（在 `tools/radius_ref.py` 里加一个 `pxwin` 轴），
但那是 `tools/radius_ref.py`，本仓明令只读、不允许改。**所以这条轴在本仓现有工具下无法门禁认证。**

### 11.5 用例 1 逐位不变的证据（内核级 MD5）

`python build/cellrank/verify181.py` → `build/cellrank/verify181.md`

| 用例 | 拓扑 | v115 MD5 | v181 MD5 | 判定 |
|---|---|---|---|---|
| c1_0 | bx=2, by=1, m=150, px[1]=300 | `DA4502A362CC7F4770BF0CBDC5A63A2F` | 同左 | IDENTICAL ✓ |
| c1_1 | bx=3, by=1, m=150, px[1]=300 | `43853D530DF2BB33DC30151A543814E2` | 同左 | IDENTICAL ✓ |
| c1_2 | bx=4, by=1, m=150, px[1]=200 | `5DA2B64F985E5E89CC4AE3D52BE32640` | 同左 | IDENTICAL ✓ |
| c1_3 | bx=2, by=1, m=150, ign=1 | `6D81C84DD5FE73D4CF7C1B383ABCFBED` | 同左 | IDENTICAL ✓ |
| c1_4 | bx=5, by=1, m=90, px[1]=200 | `8D617F5F0A5C41DA75D25B0CF6EDDC14` | 同左 | IDENTICAL ✓ |
| sen_0 | bx=2, **by=4**, m=20 | `DE2657B332501BFC7DCF40214C3E30DB` | `64AB368610A22FE47D5D799C3C37DB4B` | DIFFER ✓ |
| sen_1 | bx=2, **by=4**, m=600 | `67AF234A758545FEC8BCFBDDED464DEC` | `DCC49E865752AA932AEED74123E878CD` | DIFFER ✓ |

后两行是灵敏度对照：`by>1` 且 `bb` 与 `b` 分叉时两包必须不同，实测确实不同 ⇒ 对拍工具没坏。

**内核正确性另有直接证据**：自写 numpy 参考先对 `radius_ref.golden(case,'suffix-attrlocal-global-scan')`
验真（7/7 全等），再用同一份参考按 v181 规则重算，**v181 内核输出 7/7 逐元素全等** ⇒ 内核确实按 spec 实现了 px 反查。

### 11.6 hostsim `--io-case` 的 `G_SEG=0` 陷阱（本轮踩到，记下来）

`tools/radius_hostsim.py` L330-331：

```c
a.bx = G_SEG ? (int64_t)c.px.size() - 1 : c.B;
a.by = G_SEG ? (int64_t)c.py.size() - 1 : c.B;
```

而 `--io-case` 的 loader 在 L674 写的是 `c.B = bx;`（只赋了 x 侧的批数）。
⇒ **在 `--kernel --io-case` 这条路上 `a.bx == a.by == bx`，用例文件里的 `by` 被丢弃。**
后果：**本地 io-mode 无法表达 `bx != by`**。第一次对拍时我的参考按真实 `py` 长度算 `by`，
于是 `sen_*` 两例出现"恰好一半元素不符"的假失败——那是参数口径不一致，不是内核写坏。
遇到"失配数恰好是半数/整数倍"时，先查 `a.bx/a.by` 的来源，别急着改内核。

### 11.7 对主控 `r2 = -1.0f` 探针的预判与一个免费自检

主控这一轮的探针（把 tiling 里的 `args_.r2` 改成 `-1.0f`）会让 `d2 >= 0 > r2` 恒不成立 ⇒ `cnt` 恒为 0
⇒ 全槽位保持 `(-1,-1)`。那么

```
matched = 2 x (E - F1)      precision = (E - F1) / E      =>   F1 = E x (1 - precision)
```

**免费自检**：`matched` 必为**偶**数。若实测 `precision x 4800` 是奇数，则 `E != 2400`，
§10.3 的"失配必为偶"论证就要改写；若 `precision x 9600` 是整数且为偶，则与 `E=4800` 自洽。
**这一炮可以独立检验 §10.3 的 `E` 推断**，代价是零（同一炮）。

另注：`v177`（空核，用例 1 = `0.000625`）不该被当作 `F1` 的读数——空核若不写槽位，
GM 里是**零**而不是 `-1`，此时 `matched` 统计的是"golden 里恰为 0 的元素"，
既非 `2(E-F1)` 也不可跨炮比较（`AGENTS.md` 教训 3 已经吃过一次这个亏）。

### 11.8 本节新增/更新文件

| 文件 | 内容 |
|---|---|
| `ops/radius/v181-pxlookup/` | v115 + px 反查窗口左端；PASS 打包、**S6 FAIL**、**建议不发** |
| `build/cellrank/verify_gates.py` / `.md` | v125/v134/v151/v173/v115 的关键行 file:line + CORE 段去注释 diff |
| `build/cellrank/verify181.py` / `.md` | 自写 numpy 参考验真 + v181 内核逐元素对拍 + MD5 表 |
| `build/cellrank/patch181.py` / `diff181.log` | v181 的生成脚本与相对 v115 的完整 diff |
| `build/cellrank/pre_submit_v181.txt` | 门禁原文（S6 FAIL） |
| `build/cellrank/diag181.py` / `diag181.log` | sen_0 的逐槽差异诊断（定位到 `G_SEG=0` 口径问题） |
"""


def main():
    s = io.open(P, encoding="utf-8").read()
    if "11 地基核实（file:line）与 v181-pxlookup 交付" in s:
        print("already appended")
        return 0
    # §10 的 v134 论断打补丁
    old10 = u"（v125、v134 两包独立佐证）"
    if old10 in s:
        s = s.replace(old10, u"（**v125 独立佐证；v134 只是条件性佐证，见 §11.1**）")
    old10b = u"| v134 | `seg = (ignoreSame != 0)` 关 ⇒ 同 上 |"
    s = s.replace(
        u"| v134-closedlocal | `(td.ignoreSame != 0u)` | **Pass prec=1 53.938 µs** |",
        u"| v134-closedlocal | `(td.ignoreSame != 0u)` | **Pass prec=1 53.938 µs**（⚠ 剔除是批内号，见 §11.1，只能算条件佐证） |")
    s = s.rstrip("\n") + "\n" + SEC
    io.open(P, "w", encoding="utf-8", newline="\n").write(s)
    print("REPORT.md lines =", s.count("\n") + 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
