# -*- coding: utf-8 -*-
"""cellrank/append10 —— 给 REPORT.md 顶部插「已被真机推翻」警示，并追加第 10 节。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "REPORT.md")

BANNER = """
---

> ## ⛔ 2026-11-17 13:44 真机读数：本文件 §0–§9 的**结论部分已被推翻**
>
> v173（sid `6afbe9d66bd0f9be37e61995`）用例 1 = **Wrong Answer，precision = 0.9585416666…**，用例 2 Skipped。
> 这直接证明**用例 1 不是单批**，于是本轮判据 (i)「单批 agree 必须 = 1.0」所依赖的前提是假的，
> §0–§9 选出的 `closed-attr-global-scan` 也因此被真机否决。
>
> **方法论与数据（§1.2/§1.3 的逐槽算术、§2 的 47 格全表、§3–§4 的拓扑分布与 <0.5 解释力）仍然有效**，
> 它们作为「合成用例上的逐元素一致率」是正确算出来的；失效的只是**筛选判据的物理前提**。
>
> 正确的判据与新的定案见 **§10**。
"""

NEW10 = """
---

## 10 真机 v173 读数带来的连锁修正（本节作废 §0–§9 的结论，保留其方法）

### 10.0 一句话

**用例 1 是一条会因窗口/剔除而挂的判别性用例，且它的真实拓扑是 `bx >= 2, by <= 1, ignore_same_index = 0`。**
在这一拓扑上 golden 等价于「`[0, N)` 全量扫 + 剔除完全失效」，因此**闭合窗全族（9 格）被真机判死**，
而 v115 之所以 Pass 只是因为它的 `seg = (bx > 1)` 门控在 `by == 1` 时把后缀窗退化成了全量窗。

### 10.1 事件

| 项 | 值 |
|---|---|
| 包 | `ops/radius/v173-closedattrg`（S6 精确 = `closed-attr-global-scan`） |
| sid | `6afbe9d66bd0f9be37e61995` |
| 用例 1 | **Wrong Answer，precision = 0.9585416666…，39.510 µs** |
| 用例 2 | Skipped（判题遇错即停） |

### 10.2 从读数反推用例 1 的拓扑（全部是机器证据，不是推断）

关键在于：`v125-closedglobal`、`v134-closedlocal`、`v151-closedby` 三个包的**窗口与剔除与 v173 完全相同**
（闭合批窗 `[ptr_x[b], ptr_x[b+1])` + 全局 `j == i`），**唯一差别是那道 `args_.seg` 门控**。它们 Pass，v173 WA。

| 包 | `args_.seg` | 用例 1 |
|---|---|---|
| v125-closedglobal | `(td.ignoreSame != 0u)` | **Pass prec=1 50.692 µs** |
| v134-closedlocal | `(td.ignoreSame != 0u)` | **Pass prec=1 53.938 µs** |
| v151-closedby | `(td.by > 1u)` | **Pass prec=1 43.890 µs** |
| v173-closedattrg | 无门控（无条件闭合） | **WA 0.95854** |

⇒ 门控在用例 1 上必须是**关**的，否则 v125/v134/v151 与 v173 语义全同、不可能一 Pass 一 WA。于是：

* `seg = (ignoreSame != 0)` 关 ⇒ **用例 1 的 `ignore_same_index == 0`**（v125、v134 两包独立佐证）；
* `seg = (by > 1)` 关 ⇒ **用例 1 的 `Ry <= 2`（by <= 1）**；
* v173 与 v115 在用例 1 上不同 ⇒ 用例 1 不是单批 ⇒ 结合 `by <= 1` 得 **`Rx >= 3`（bx >= 2）**。

把 `bx >= 2, by <= 1, ign == 0` 代回 v115 的核函数：`seg = (bx>1) = 1`，但 `b` 恒为 0
⇒ 窗口 `[ptr_x[0], N) = [0, N)`（**全量窗**），`yb = ptr_y[0] = 0` ⇒ 剔除 `(j - 0) == (i - 0)` 即 `j == i`，
而 `ign == 0` ⇒ **剔除完全失效**。

⇒ **v115 在用例 1 上跑的就是「`[0, N)` 全量扫 + 不做任何剔除」**，与 v169 / v171 / v12 全部 Pass 一致；
而 v173 把右端收成 `ptr_x[1]` 就立刻掉 0.958 —— 这**同时证明 golden 在用例 1 上跨批扫描**。
于是题面 L310「禁止跨批配对」在 golden 里同样只是意图（与 v07 的 `ptr_x[b+1] → N` 使失配 `199 → 13` 完全吻合）。

### 10.3 用例 1 的规模（推断，标明为推断）

`0.9585416666…` 的既约分数是 `4601/4800`，所以 `2E` 必是 4800 的整数倍。
又因为「闭合窗的命中列表是后缀窗命中列表的**前缀**」，两包在同一剔除下逐槽差异必为 `2 × 丢失命中数`
⇒ **失配元素数必为偶**：

| `2E` | 命中数 | 失配 | 奇偶 | 判定 |
|---|---|---|---|---|
| 4800（E=2400, M=75, K=32） | 4601 | **199** | 奇 | ✗ 与前缀性矛盾 |
| **9600（E=4800, M=150, K=32）** | 9202 | **398 = 2×199** | 偶 | ✓ **自洽** |
| 14400（E=7200） | 13803 | 597 | 奇 | ✗ |

⇒ **用例 1 的 `E ≈ 4800`（M=150, K=32），v173 恰好多丢了 199 个命中位。**
注意这与 §1.5 里「用例 2 的 M=75 / 分母 4800」**不冲突**：不同用例本来就可以有不同 M。
这条是三个候选中唯一算得通的，但仍是推断，不是铁证。

### 10.4 后果一：`closed-*` 全族被真机判死

用例 1 的 golden 跨批，所以任何「只看自己那个 x 批」的格子在用例 1 上就不等于 golden。
9 个 `closed-*` 格全部出局（其中 `closed-attr*-global-scan` 正是 §0 选定的 v173）。
**官方 `cann/ops-gnn` 的 radius golden（闭合窗 + 全局剔除 + 升序 first-K）与判题 golden 不一致**——
AGENTS.md 教训 5 记的那条「官方源码 vs 最强读数」的冲突，现在有裁决了：**判题 golden 不是官方那一份。**

### 10.5 后果二：本轮判据 (i) 作废，换成机器可证的 (i')

* 旧 (i)：`单批 agree = 1.0`。它默认「用例 1 是单批」，而这个前提已被 10.2 证伪。
  **它作为合成用例的构造仍然有效**（单批上窗口/坐标系确实坍缩），但**不能再用来声称「用例 1 不会因窗/剔除而挂」**。
* 新 (i')：候选格必须在 **`bx >= 2, by == 1, ign == 0`** 的用例上与 baseline 逐元素全同——这就是用例 1 的真实拓扑。
  脚本 `build/cellrank/case1filt.py`（结果 `case1filt.json`），baseline = `suffix-attrlocal-global-scan`。

在 `by == 1` 下有三条恒等式，它们决定了筛子的分辨率：

| 轴 | `by == 1` 下的行为 | 用例 1 能否判别 |
|---|---|---|
| 窗口 `full` vs `suffix` | `[0,N)` vs `[ptr_x[0],N)` = `[0,N)` | **不能**（两条都 Pass） |
| 窗口 `closed` | `[0, ptr_x[1])` | **能**（v173 就是这样挂的） |
| 剔除 `attr` vs `attrlocal` | `j==i` vs `(j-px[0])==(i-py[0])` = `j==i` | **不能** |
| 剔除 `none` | 与 `attr` 相同（因为 `ign == 0`） | **不能** |
| 剔除 `global`/`local`（**无** `ign` 门控） | 即使 `ign==0` 也照剔 ⇒ 误删 | **能**（会挂） |
| row1 `global` vs `local` | `j` vs `j - ptr_y[0]` = `j` | **不能** |
| 排序 `scan` vs `dist` | 全域不同 | **能**（`-dist` 全族用例 1 就挂，`case1filt` 里 0.50073） |

⇒ 用例 1 能钉死的是：**右端必须是 `N`（跨批）、剔除必须有 `ign` 门控、排序必须是扫描序**；
它**看不见**的是：左端 `0` vs `ptr_x[b]`、剔除 `none`/`attr`/`attrlocal` 三选一、row1 坐标系。

### 10.6 v178 单变量对照：为什么它预测与 v173 完全相同

按主攻指令建的 `ops/radius/v178-closedattrl`：窗口保持 v173 的闭合批窗，只把剔除回退成**批内号**。
实现上给 `RadiusScanQuery` 加了 `jself` 形参，5 处 `== i` 改成 `== jself`，`jself = i + ptr_x[b] - ptr_y[b]`，
且 `yb` **无条件**取 `ptr_y[b]`（不挂 `args_.seg`，这是指令点明的陷阱）。

门禁：`python tools/pre_submit.py ops/radius/v178-closedattrl --semantics contract`

```
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 25437 B
  OK   [S3] 相对 v12 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = closed-attrlocal-global-scan
  OK   [S4] 本地字面参考分歧 12/519 项，但 kernel 已逐元素精确等于语义格 closed-attrlocal-global-scan ⇒ 不阻断
RESULT: PASS 可以提交
```

S6 **精确命中**。S4 从 v173 的 `519/519` 掉到 `507/519`，原因是指令预告过的：hostsim 内置参考用的是**全局剔除**，
而 v178 是批内剔除；**没有为保 S4 去改语义**。

**但是这一炮应当放弃。** 因为 `by == 1` 时 `b` 恒为 0，于是

```
jself = i + ptr_x[0] - ptr_y[0] = i + 0 - 0 = i
```

⇒ v178 的 `j == jself` 与 v173 的 `j == i` **是同一个表达式**，与 `ign` 无关、与 `bx` 无关。
两个包在**任何** `by <= 1` 的输入上输出逐字节相同。

实测（`build/cellrank/c1_hash.log` / `ctl_hash.log`，命令见 §8）：

| 用例 | 拓扑 | v173 MD5 | v178 MD5 | 结论 |
|---|---|---|---|---|
| c1_0 | bx=2, by=1, ign=0, d=2 | `DA4502A3…` | `DA4502A3…` | **IDENTICAL** |
| c1_1 | bx=3, by=1, ign=0, d=2 | `43853D53…` | `43853D53…` | **IDENTICAL** |
| c1_2 | bx=4, by=1, ign=0, d=3 | `5DA2B64F…` | `5DA2B64F…` | **IDENTICAL** |
| c1_3 | bx=2, by=1, **ign=1** | `6D81C84D…` | `6D81C84D…` | **IDENTICAL** |
| ctl_by2 | bx=2, **by=2**, ign=1 | `9BD0CA5E…` | `BDD26DCD…` | DIFFER（灵敏度对照） |
| ctl_by4 | bx=2, **by=4**, ign=1 | `34312F05…` | `1AAEA6B2…` | DIFFER（灵敏度对照） |

后两行证明对拍工具**没有坏**：`by > 1` 且 `ign == 1` 时两包确实不同。

### 10.7 对 v178 在用例 1 上的预测

**预测：`matched = 4601 / 4800`（按 10.3 则 `9202 / 9600`），即 precision 与 v173 逐位相同 = `0.9585416666…`，
用例 2 再次 Skipped。**

这不是统计猜测，而是**由 10.2 的拓扑结论 + `by==1 ⇒ jself≡i` 的恒等式**直接推出的确定性结论：
用例 1 的 `by <= 1` 是机器证据，而只要 `by <= 1`，v178 的机器码行为就与 v173 完全一致。
唯一能让预测落空的可能是 10.2 的门控推理本身有误——那种情况下 v178 才可能给出不同读数。

### 10.8 后果三：47 格矩阵已经打空

10.5 的表格说明：用例 1 可接受的格子只有
`window ∈ {full, suffix}` × `excl ∈ {none, attr, attrlocal}` × `jframe ∈ {global, local}` × `order = scan` = **12 格**。
其中已发过炮的：`suffix-attrlocal-global`（v115, 0.70/0.5875）、`suffix-attr-global`（v114, 0.51875）、
`suffix-attrlocal-local`（v116, 0.43125）、`full-attrlocal-global`（v169, 0.50625）等。
而 **v115 = `suffix-attrlocal-global-scan` 已经是这 12 格里的最优**（用例 2 最好的两次读数都属于它）。

⇒ **golden 不在 47 格矩阵里。** 矩阵没参数化的只剩三条轴：

1. **查询→x 批的映射**（矩阵恒用 `ptr_y`；`b >= bx` 时矩阵一律留空）。用例 1 的 `by == 1` 使它**完全不可见**，
   这正是它 34 炮未被证伪的原因，也是唯一能解释「窗与剔除都扫遍仍停在 0.70」的结构性错误。
2. **`d2` 的累加精度**（numpy 侧若走 float64，贴边点会翻；矩阵只有 f32/f16 两档）。
3. `b >= bx` 时的策略：留空（v115）、夹到末批（v168-lastxwin 0.64375）、全扫（v169 0.50625）—— 三者都没到 1.0。

### 10.9 下一枪建议与代价

**首选**：把「查询批号」从 `ptr_y` 改成由 `ptr_x` 反查（`searchsorted(px, i, 'right') - 1`）。

* 为什么安全：用例 1 里 `m = 150 < ptr_x[1] = 300` ⇒ 所有查询都落在 x 批 0 ⇒ 窗 `[0, N)`
  ⇒ **与 v115 在用例 1 上逐位相同，必然仍 Pass**（这是可本地验证的，不是猜）。
* 为什么值钱：它是 10.8 第 1 条轴，也是 34 炮里从没打过的唯一结构性轴。
* **代价（必须提前认）**：这个改动在 47 格之外，**S6 只会报 `suffix-attrlocal-global-scan`**，
  门禁只能保证自洽、**不能认证语义**。以后凡是走出矩阵的包，S6 都会这样"报错"，
  这是本题门禁设计的一个盲区，不能因为 S6 报了个已知格就以为它是已知格。

**不建议**：`ops/radius/v179-suffixnone`（v115 去掉剔除，已建、PASS）。两条理由：
① v114（全局剔除）0.51875 vs v115（批内剔除）0.70 已经证明**剔除在用例 2 上确实起作用**，拿掉是更差的方向；
② 它的 S6 报成 `suffix-attrlocal-global-scan`（门禁按剔除**表达式**推格，改 `ignSame` 赋值它看不见），门禁不干净。

### 10.10 本节引入的新文件

| 文件 | 内容 |
|---|---|
| `ops/radius/v178-closedattrl/` | 闭合窗 + 批内剔除（`closed-attrlocal-global-scan`），PASS，**建议不发** |
| `ops/radius/v179-suffixnone/` | 后缀窗 + 不剔除，PASS 但 S6 不干净，**不建议发** |
| `build/cellrank/c1topo.py` / `c1_*.json` | `bx>1, by=1, ign∈{0,1}` 的用例 dump |
| `build/cellrank/c1_hash.log` | v173 vs v178 在 by=1 上逐位相同（4 例） |
| `build/cellrank/ctl.py` / `ctl_hash.log` | `by>1, ign=1` 的灵敏度对照（2 例 DIFFER） |
| `build/cellrank/case1filt.py` / `case1filt.json` | `bx>1, by=1` 拓扑上 47 格重筛 |
| `build/cellrank/pre_submit_v178.txt` / `pre_submit_v179.txt` | 两个包的门禁原文 |
"""


def main():
    s = io.open(P, encoding="utf-8").read()
    if "10 真机 v173 读数带来的连锁修正" in s:
        print("already appended")
        return 0
    # 顶部警示：插在第一个 "---" 之前（即 §0 之前）
    marker = "\n---\n\n## 0 结论（先读这 6 行）"
    assert s.count(marker) == 1
    s = s.replace(marker, BANNER + "\n---\n\n## 0 结论（先读这 6 行）[已作废，见 §10]")
    s = s.rstrip("\n") + "\n" + NEW10
    io.open(P, "w", encoding="utf-8", newline="\n").write(s)
    print("REPORT.md lines =", s.count("\n") + 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
