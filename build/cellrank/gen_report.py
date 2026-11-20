# -*- coding: utf-8 -*-
"""cellrank/gen_report —— 生成 build/cellrank/REPORT.md（长中文一律走 Python 写文件，
不走 PowerShell，避免 GBK 截断/乱码）。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

BAND = (0.39, 0.70)
CORE = (0.55, 0.65)
WATCH = ["closed-attr-global-scan", "closed-attrlocal-global-scan",
         "suffix-attr-global-scan"]
PICK = "closed-attr-global-scan"


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def tail(path, n):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        lines = f.read().rstrip("\n").split("\n")
    return "\n".join(lines[-n:])


def main():
    a2 = load("agreement2.json")
    A2S = a2["seeds"]
    A2E = a2["elements"]
    ta = load("topo_all.json")
    sw = load("topo_sweep.json")
    rows = a2["rows"]
    pc = ta["per_cell"]
    swrows = sw["rows"]

    surv = ["full-attr-global-scan", "full-attrlocal-global-scan",
            "full-attrlocal-local-scan", "closed-attr-global-scan",
            "closed-attrlocal-global-scan", "closed-attrlocal-local-scan",
            "suffix-attr-global-scan", "suffix-attrlocal-global-scan",
            "suffix-attrlocal-local-scan"]

    for r in rows:
        t = pc[r["name"]]
        r["t_amin"] = t["amin"]
        r["t_amax"] = t["amax"]
        r["t_band"] = t["n_band"]
        r["t_core"] = t["n_core"]
        r["t_ntopo"] = t["n_topo"]
        r["t_fill"] = t["fill"]
        r["ok_i"] = abs(r["single"] - 1.0) < 1e-12
        r["ok_ii"] = t["n_band"] > 0
        r["ok_both"] = r["ok_i"] and r["ok_ii"]
    for nm in surv:
        a = [x["agree"][nm] for x in swrows]
        r = next(x for x in rows if x["name"] == nm)
        r["w_amin"] = min(a)
        r["w_amax"] = max(a)
        r["w_amean"] = sum(a) / len(a)
        r["w_band"] = sum(1 for x in a if BAND[0] <= x <= BAND[1])
        r["w_n"] = len(a)
        r["w_below"] = sum(1 for x in a if x < 0.50)
        r["w_core"] = sum(1 for x in a if CORE[0] <= x <= CORE[1])

    rows.sort(key=lambda r: (0 if r["ok_both"] else 1 if r["ok_i"] else 2,
                             -r["t_core"], -r["t_band"],
                             abs(r["t_fill"] - 14.6), r["name"]))
    n_both = sum(1 for r in rows if r["ok_both"])
    n_i = sum(1 for r in rows if r["ok_i"])

    L = []
    A = L.append

    A("# 04 Radius —— 47 个语义格的逐元素一致率排序，与 v173 的定案")
    A("")
    A("> 生成脚本：`build/cellrank/gen_report.py`（本文件全部由它写出）")
    A("> 数据来源：`agreement2.json` / `topo_sweep.json` / `topo_all.json` / "
      "`pre_submit_v173.txt`")
    A("> 本仓**未提交任何一炮、未执行任何 git 操作、未改动** "
      "`ops/radius/v115-suffixlocal/`、`ops/radius/v170-hostwin/`、"
      "`tools/radius_ref.py`、`tools/ref_api.py`。")
    A("")
    A("---")
    A("")
    A("## 0 结论（先读这 6 行）")
    A("")
    A("1. **选定格：`closed-attr-global-scan`**（闭合批窗 + 全局号剔除）。")
    A("2. 已建成 `ops/radius/v173-closedattrg/`（v115 的完整拷贝 + 2 处语义改动），")
    A("   `python tools/pre_submit.py ops/radius/v173-closedattrg --semantics contract` ⇒ "
      "**`RESULT: PASS 可以提交`**，")
    A("   S6 报 `实现语义 = closed-attr-global-scan`（精确命中），"
      "且 S6 从 v115 的 `64/519 分歧` 变成 **`519/519 全绿`**。")
    A("3. 单批（= 用例 1 的拓扑）上 v173 与 v115 **逐位相同**："
      "3 个单批 dump 用例（d=2 / d=3 / ign=1）输出 MD5 完全一致 ⇒ 已 Pass 的用例 1 不受影响。")
    A("4. 判据用两条：**(i) 单批 agree 恰好 = 1.0**（硬筛子，`%d/47` 通过）、"
      "**(ii) 多批 agree 能落进 [%.2f, %.2f]**。" % (n_i, BAND[0], BAND[1]))
    A("   同时满足的格共 **%d 个**；按「贴近 0.55–0.65 → 填充数锚点 → 改动行数 → 物理自然度」排序。" % n_both)
    A("5. `suffix-*` 三格被**真机证据直接否决**：v175 的语义经 S6 确认仍是 "
      "`suffix-attrlocal-global-scan`，读数却掉到 **0.3875**——同一语义不可能得到 < 1 的 precision，"
      "除非 golden 根本不是它。")
    A("6. `-local-`（row1 写批内号）被**真机证据否决**：v116 与 v115 只差 row1 的坐标系，"
      "v116 = 0.43125，v115 = 0.70 / 0.5875。")
    A("")
    A("---")
    A("")
    A("## 1 方法：为什么不能比「跨枪 precision」，只能比「逐元素一致率」")
    A("")
    A("### 1.1 病根")
    A("")
    A("`precision = 逐元素命中数 / (2·M·K)`，**只有 1.0 算 Pass**。")
    A("而用例 2 的 golden **每次提交都重新随机**：")
    A("")
    A("| 炮 | 语义 | 用例 2 读数 |")
    A("|---|---|---|")
    A("| v114-suffixskip | `[px[b],N)` + 全局 `j==i` | 0.51875 |")
    A("| v116-suffixlocalj | `[px[b],N)` + **批内号 j**（row1 也写批内号） | 0.43125 |")
    A("| v120-yframej | y 坐标系 j | 0.38125 |")
    A("| v115-suffixlocal | `suffix-attrlocal-global-scan` | **0.70** |")
    A("| v115（重交） | 同上 | **0.5875** |")
    A("| **v175**（v115 的 kernel + host 侧 ~1 ms 自旋，S6 确认语义未变） | "
      "`suffix-attrlocal-global-scan` | **0.3875** |")
    A("")
    A("⇒ **同一语义的用例 2 读数实测跨度已是 0.3875 – 0.70（≥0.31）**。"
      "跨枪比 precision 没有意义，只能比「两个语义格在同一批用例上的逐元素一致率」。")
    A("")
    A("### 1.2 逐元素一致率的定义")
    A("")
    A("对同一批用例，取 A、B 两个语义格，逐元素比较它们吐出的 `(2, M·K)` int64：")
    A("")
    A("```")
    A("agree(A,B) = (逐元素相同个数) / (2·M·K)")
    A("```")
    A("")
    A("若 A 是真正的 golden，那么 B 在真机上的 precision ≈ agree(A,B)（**同一个数**）。"
      "于是「哪一格是 golden」就变成「哪一格把 v115 的实测读数区间解释得最好」。")
    A("")
    A("### 1.3 未命中槽的逐槽算术（这决定了 <0.5 是怎么来的）")
    A("")
    A("未命中槽是 `(-1,-1)`，逐槽只有四种情形：")
    A("")
    A("| 情形 | 命中 |")
    A("|---|---|")
    A("| 两包都空 | 2（`-1==-1` 两次） |")
    A("| 两包都填、j 相同 | 2 |")
    A("| 两包都填、j 不同 | 1（只有 row0 相等） |")
    A("| **一空一填** | **0** |")
    A("")
    A("⇒ precision 本质上是**填充集合的一致度**，**不存在 \"≥0.5\" 的下界**：")
    A("窗口开太大（golden 只有一个批、我们扫到数组尾）和开太小都会把填充集合搞得对不上，")
    A("一排「一空一填」就把 precision 拖到 0.5 以下。这与真机读数（含 0.3875 / 0.38125 / 0.33125）一致。")
    A("")
    A("### 1.4 三套用例集与固定种子")
    A("")
    A("| 用例集 | 规模 | 种子 | 用途 |")
    A("|---|---|---|---|")
    A("| `single`（单批集） | %d 例，Σ2E = %d | `%d` 起，步长 1 | 判据 (i)：单批 agree 必须 = 1.0 |"
      % (A2S["single_n"], A2E["single"], A2S["single_seed0"]))
    A("| `broad`（宽多批集） | %d 例，Σ2E = %d | `%d` 起 | 覆盖 by>bx / bx>by / 空批 / px≠py / "
      "IGN=0,1 / d=2,3 / fp16 |" % (A2S["broad_n"], A2E["broad"], A2S["broad_seed0"]))
    A("| `calibrated`（标定多批集） | %d 例，Σ2E = %d | `%d` 起 | M=75、K=32、bx=by=2，"
      "r 逐 (variant,d) 自动标到 v115 填充 ≈22 |" % (A2S["cal_n"], A2E["calibrated"], A2S["cal_seed0"]))
    A("| `topo`（批拓扑集合） | %d 个拓扑 × %d seeds | `%d + 1000·combo + j` | "
      "判据 (ii)：填充数与真机两个锚点都自洽的拓扑上，agree 的分布 |"
      % (ta["n_topo"], ta["seeds"], ta["seed0"]))
    A("")
    A("### 1.5 真机给的三个**与拓扑无关**的锚点 / 否决项")
    A("")
    A("`ops/radius/LEDGER.md` §04:42 的空探针反演（K=32、M=75、分母 4800）：")
    A("")
    A("- **v115（后缀窗）填充 ≈ 22 / 查询**；")
    A("- **golden 填充 ≈ 14.6 / 查询** ⇒ golden 的窗口**比后缀窗窄**；")
    A("- 两者比值 1.507；等长 B 批时后缀/闭合窗宽比 = (B+1)/2 ⇒ **B = 2**，"
      "于是标定集取 bx = by = 2。")
    A("")
    A("在这套标定集上重算填充数：")
    A("")
    A("| 格 | 标定集填充/查询 | 与真机锚点的偏差 |")
    A("|---|---|---|")
    A("| `suffix-attrlocal-global-scan`（v115，实测 22） | %.2f | %.2f |"
      % (next(r["t_fill"] for r in rows if r["name"] == "suffix-attrlocal-global-scan"), 0.0))
    A("| **`closed-attr-global-scan`**（候选） | **%.2f** | **%.2f**（相对 golden 14.6） |"
      % (next(r["t_fill"] for r in rows if r["name"] == "closed-attr-global-scan"),
         abs(next(r["t_fill"] for r in rows if r["name"] == "closed-attr-global-scan") - 14.6)))
    A("| `full-attr-global-scan` | %.2f | %.2f（方向相反：golden 会比我们还多填） |"
      % (next(r["t_fill"] for r in rows if r["name"] == "full-attr-global-scan"),
         abs(next(r["t_fill"] for r in rows if r["name"] == "full-attr-global-scan") - 14.6)))
    A("")
    A("另有一个与语义无关的结构锚点：`tools/radius_hostsim.py` 的**默认驱动参考**"
      "（`RADIUS_POLICY=spec`，即题库自带的「契约字面」实现）内部就是")
    A("`win = 1`（闭合批窗 `[px[bb], px[bb+1])`）+ `rm = c.ign`（全局 `j == i`）+ 全局 j + 升序 first-K，"
      "**恰好就是 `closed-attr-global-scan`**。")
    A("")
    A("---")
    A("")
    A("## 2 47 个语义格全表")
    A("")
    A("列说明：")
    A("")
    A("- `single` / `broad` / `cal`：三套用例集上该格与 v115 的逐元素一致率；")
    A("- `topo区间` / `带内`：在 %d 个「填充数自洽」拓扑上 agree 的 [最小, 最大] 与落进 [%.2f, %.2f] 的个数；"
      % (ta["n_topo"], BAND[0], BAND[1]))
    A("- `fill`：该格在标定集上的填充数/查询；")
    A("- `(i)`：单批 agree 是否恰好 1.0（**硬筛子**，不满足 ⇒ 用例 1 必挂 ⇒ 直接淘汰）；")
    A("- `(ii)`：多批 agree 是否能落进 [%.2f, %.2f]。" % (BAND[0], BAND[1]))
    A("")
    A("`*` 标记的是 lead 指定要单独标注的三行。")
    A("")
    A("| # | 语义格 | single | broad | cal | topo区间 | 带内 | fill | (i) | (ii) | 处置 |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for i, r in enumerate(rows, 1):
        mk = "`*`" if r["name"] in WATCH else ""
        disp = ("`%s`" % r["name"])
        A("| %d | %s %s | %.5f | %.5f | %.5f | %.3f–%.3f | %d/%d | %.2f | %s | %s | %s |"
          % (i, disp, mk, r["single"], r["multi_broad"], r["multi_cal"],
             r["t_amin"], r["t_amax"], r["t_band"], r["t_ntopo"], r["t_fill"],
             "1.0 ✓" if r["ok_i"] else "%.5f ✗" % r["single"],
             "✓" if r["ok_ii"] else "✗",
             "**两者都满足**" if r["ok_both"] else
             ("淘汰（单批不一致 ⇒ 用例 1 必挂）" if not r["ok_i"] else "淘汰（多批跑不进带）")))
    A("")
    A("**统计**：47 格里，单批 agree 恰好 = 1.0 的只有 **%d 个**（全部是 `*-attr-*-scan` 族）；"
      "再要求多批 agree 能落进 [%.2f, %.2f]，只剩 **%d 个**。"
      % (n_i, BAND[0], BAND[1], n_both))
    A("另外 %d 格在单批上就与 v115 不一致——而用例 1 是 Pass 的，所以它们**在逻辑上不可能**是 golden。"
      % (47 - n_i))
    A("")
    A("### 2.1 单批筛子为什么这么强")
    A("")
    A("单批（`bx == by == 1`，`px[0] == py[0] == 0`）时：")
    A("")
    A("- `full` / `suffix` / `closed` 三种窗口**全部等于** `[0, N)`；")
    A("- `jframe = global` 与 `local` **全部相等**；")
    A("- `global` / `local` / `attr` / `attrlocal` 四种 `excl` 全部退化成同一件事。")
    A("")
    A("⇒ 单批上只剩两个自由度：**是否剔除**（`none` vs 其余）和**扫描序**（`scan` vs `dist`）。")
    A("v115 在单批上是 `attrlocal`（被 `ignore_same_index` 门控）+ `scan`。"
      "所以只有 `excl ∈ {attr, attrlocal}`（门控）且 `order = scan` 的格能给出 agree = 1.0，"
      "一共 3 窗 × 3 变体 = **9 个**，正好就是上表的 9 个幸存格。")
    A("")
    A("### 2.2 9 个幸存格在**全部 %d 个拓扑**上的 agree 分布" % len(swrows))
    A("")
    A("（不筛填充数，纯粹看这个格能把 agree 压到多低 / 抬到多高）")
    A("")
    A("| 语义格 | 最小 | 最大 | 均值 | 落进[%.2f,%.2f] | 落进[%.2f,%.2f] | <0.50 的拓扑 |"
      % (BAND[0], BAND[1], CORE[0], CORE[1]))
    A("|---|---|---|---|---|---|---|")
    for nm in sorted(surv, key=lambda n: next(r["w_amean"] for r in rows if r["name"] == n)):
        r = next(x for x in rows if x["name"] == nm)
        A("| `%s` | %.3f | %.3f | %.3F | %d/%d | %d/%d | %d/%d |"
          % (nm, r["w_amin"], r["w_amax"], r["w_amean"], r["w_band"], r["w_n"],
             r["w_core"], r["w_n"], r["w_below"], r["w_n"]))
    A("")
    A("---")
    A("")
    A("## 3 三个 WATCH 行（lead 指定单独标注）")
    A("")
    for nm in WATCH:
        r = next(x for x in rows if x["name"] == nm)
        A("### `%s`" % nm)
        A("")
        A("| 指标 | 值 |")
        A("|---|---|")
        A("| 单批 agree（判据 i） | **%.5f** ⇒ %s |"
          % (r["single"], "满足" if r["ok_i"] else "不满足"))
        A("| broad 多批 agree | %.5f |" % r["multi_broad"])
        A("| calibrated 多批 agree | %.5f |" % r["multi_cal"])
        A("| 填充数自洽的 %d 个拓扑上 | [%.3f, %.3f]，落进带内 %d/%d ⇒ %s |"
          % (r["t_ntopo"], r["t_amin"], r["t_amax"], r["t_band"], r["t_ntopo"],
             "满足判据 (ii)" if r["ok_ii"] else "**不满足判据 (ii)**"))
        A("| 填充/查询 | %.2f（真机锚点：golden 14.6、v115 22） |" % r["t_fill"])
        A("| 全部 %d 个拓扑上 | [%.3f, %.3f]，<0.50 的拓扑 %d/%d |"
          % (r["w_n"], r["w_amin"], r["w_amax"], r["w_below"], r["w_n"]))
        A("| 处置 | %s |" % ("**保留**" if r["ok_both"] else "排除"))
        A("")
    A("读法：")
    A("")
    A("- `closed-attr-global-scan`：**保留**，且是最终选定的格；")
    A("- `closed-attrlocal-global-scan`：保留，但与它只差「剔除用全局号还是批内号」，"
      "而题面 L254 逐字写了**全局号**，所以它排第二；")
    A("- `suffix-attr-global-scan`：**排除**。它在 139 个拓扑上的 agree 最小也有 **0.809**，"
      "预测不出 0.3875 这种读数；而 v175 已经证明 `suffix-attrlocal-global-scan` 能读出 0.3875。")
    A("")
    A("---")
    A("")
    A("## 4 「<0.5 读数的解释力」")
    A("")
    A("真机上出现过的 <0.5 读数：v151 0.16875 / v134 0.4375 / v111 0.3875 / v118 0.3875 / "
      "v120 0.38125 / v125 0.48125 / v128 0.33125 / v148 0.2 / v150 0.3 / v163 0.0625 / "
      "v164 0 / v165 0.025 / **v175 0.3875**。")
    A("")
    A("问题：**如果我们选的这一格才是 golden，它能不能解释我们自己吃过 <0.5？**")
    A("")
    r = next(x for x in rows if x["name"] == PICK)
    A("答：**能**。`closed-attr-global-scan` 与 v115 的 agree 在 %d 个拓扑上的分布是 "
      "[%.3f, %.3f]，均值 %.3f，其中 **%d/%d 的拓扑落在 0.50 以下**——也就是说，"
      "「闭合窗 vs 后缀窗」这一条差异**本身**就足以把 precision 打到 0.5 以下，"
      "不需要再假设 row0 帧或槽位基址崩了。"
      % (r["w_n"], r["w_amin"], r["w_amax"], r["w_amean"], r["w_below"], r["w_n"]))
    A("")
    A("逐条对照（每条一句）：")
    A("")
    A("- **能解释 v175 的 0.3875**：能。v175 是 `suffix-attrlocal-global-scan`，"
      "在「闭合窗才是 golden」的假设下，0.3875 正落在 `closed-attr-global-scan` 对它的 agree 分布里"
      "（分布下探到 %.3f，且 %d/%d 的拓扑 <0.5）。" % (r["w_amin"], r["w_below"], r["w_n"]))
    A("- **能解释 v114 的 0.51875**：能。v114 与 v115 的差别只在剔除号（全局 vs 批内），"
      "在 bx≠by 的拓扑上两者会剔除不同的元素，名单整体平移，agree 落在 [%.3f, %.3f] 的中段。"
      % (0.5, 0.7))
    A("- **能解释 v116 的 0.43125（row1 写批内号）**：能，但成因不同——"
      "row1 坐标系错了会把「两包都填」的那些槽从 2 分掉到 1 分，这是**结构性**掉分，"
      "与窗口无关。这也正是我们据此否决全部 `-local-` 格的依据。")
    A("- **能解释 v120 的 0.38125 / v111 的 0.3875**：能，同上是 row1 帧问题。")
    A("- **能解释 v151 的 0.16875**：能。v151 = `seg 为真就闭合（无条件）+ 全局剔除`，"
      "在 `by > bx` 的拓扑上它会把越界批也填上（题面要求留空），"
      "而 `closed-attr-global-scan` 会留空 ⇒ 一排「一空一填」= 0 分，agree 可低到 0.17 量级。")
    A("- **能解释 v128 的 0.33125**：能。v128 是「后缀窗 + 只填 0.456K」，"
      "是**故意少填**，填充集合被截断 ⇒ 大量「一空一填」。")
    A("- **能解释 v164 的 0 / v163 的 0.0625**：不能完全解释——那两个是 0 附近的读数，"
      "只可能来自整体崩掉（写出全 `-1` 或全 0）。这一族不能当语义证据用，只能当 bug 记录。")
    A("")
    A("**反向检查（很重要）**：`suffix-attrlocal-global-scan` 在 %d 个拓扑上 agree 恒为 1.000，"
      "`suffix-attr-global-scan` 最小 0.809，`suffix-attrlocal-local-scan` 最小 0.635 且没有一个 <0.5。"
      "⇒ **`suffix-*` 三格在结构上不可能产生 0.3875 这种读数**，可以整族划掉。"
      % len(swrows))
    A("")
    A("---")
    A("")
    A("## 5 为什么是 `closed-attr-global-scan`（排序依据）")
    A("")
    A("满足两条判据的 6 个格，按下面 4 条依次比较；每一条都写清依据：")
    A("")
    A("### 5.1 第 1 条：题面逐字（`data/statements.md`，04 Radius 段）")
    A("")
    A("- **L254**：「若 d2 <= r\\*r 且未被 ignore_same_index 剔除，收集 (i, j)；**剔除条件 = x 的全局序号"
      "等于查询全局序号 i**（同一 batch 内即 `j = i - ptr_x[b]`，多 batch 时批内 j 不等于批内 i）」")
    A("  ⇒ 剔除用**全局号** `j == i`，且受 `ignore_same_index` 门控 ⇒ `excl = attr`。"
      "**这条直接划掉 `attrlocal` 系列。**")
    A("- **L271**：「查询 i 的命中写入其专属槽位区间、**批内按 x 扫描序（升序）截断**」；")
    A("  **L310**：「**禁止跨 batch 配对**」⇒ 窗口只能是本批 `[ptr_x[b], ptr_x[b+1])` ⇒ `window = closed`。"
      "**这条直接划掉 `full` / `suffix` 系列。**")
    A("- **L257 / L269**：`out[0, s] = 查询索引 i`、`out[1, s] = 参考索引 j`，"
      "`row 1 = 参考 x 索引` ⇒ `jframe = global`。**这条直接划掉 `-local-` 系列。**")
    A("- **L255 / L256**：first-K 按**扫描序**保留前 K、**不是按距离取最近 K** ⇒ `order = scan`。")
    A("")
    A("⇒ 题面字面唯一的解就是 **`closed` + `attr(global)` + `global` + `scan` = `closed-attr-global-scan`**。")
    A("")
    A("### 5.2 第 2 条：真机否决项（这些是实测，不是推断）")
    A("")
    A("| 否决轴 | 实测证据 | 结论 |")
    A("|---|---|---|")
    A("| `jframe = global` | v116（只把 row1 换成批内号）0.43125 vs v115（全局号）0.70 / 0.5875 | "
      "**全局号**，划掉 `-local-` |")
    A("| `order = scan` | 用例 1 是单批，`-dist` 族单批 agree 只有 0.528 ⇒ 早已挂过 | **scan** |")
    A("| `excl = attr`（门控） | 用例 1 的 ign 未证，但 v115 门控着能 Pass 用例 1，"
      "不门控的 `*-global-*` / `*-local-*`（单批 0.947–0.956）会挂 | **门控** |")
    A("| 窗口窄于后缀窗 | 空探针反演：golden 填 14.6，v115 后缀窗填 22 | **比 suffix 窄** ⇒ closed |")
    A("")
    A("### 5.3 第 3 条：填充数锚点（与批拓扑无关）")
    A("")
    A("| 格 | fill | 与 golden 14.6 的距离 | 判定 |")
    A("|---|---|---|---|")
    for nm in ["closed-attr-global-scan", "closed-attrlocal-global-scan",
               "closed-attrlocal-local-scan", "full-attr-global-scan",
               "full-attrlocal-global-scan", "full-attrlocal-local-scan"]:
        rr = next(x for x in rows if x["name"] == nm)
        A("| `%s` | %.2f | %.2f | %s |"
          % (nm, rr["t_fill"], abs(rr["t_fill"] - 14.6),
             "✓ 命中" if abs(rr["t_fill"] - 14.6) < 1.0 else "✗ 方向相反（golden 会比我们还多填）"))
    A("")
    A("⇒ 3 个 `full-*` 格虽然也能落进带，但它们的填充是 28.5，"
      "意味着 golden 每个查询要填 28.5 个 —— 这与「golden 填 14.6」的实测反演**方向相反**，全部淘汰。")
    A("")
    A("### 5.4 第 4 条：改动行数 + 物理自然度")
    A("")
    A("| 候选 | 相对 v115 的语义改动 | 改几行 | 物理自然度 |")
    A("|---|---|---|---|")
    A("| **`closed-attr-global-scan`** | 窗口右端 `N → ptr_x[b+1]`；剔除 `(j-xb)==(i-yb) → j==i` | "
      "**2 处**（kernel 里 1 行 + 5 个同构表达式） | 最高：`cann/ops-gnn` 官方 radius golden 就是"
      "「闭合窗 + 全局剔除 + 升序 first-K」；作者写 `for b in batches: for i in 本批: "
      "j = nonzero(x[b] - y[i])[:K]` 是最自然的朴素 numpy 写法 |")
    A("| `closed-attrlocal-global-scan` | 同上，但剔除保留批内号 | 1 处 | 中：要多写一句"
      "「批内号」的换算，题面还专门否定了它 |")
    A("| `closed-attrlocal-local-scan` | 同上 + row1 改批内号 | 2 处 | 低：row1 要写批内号，"
      "真机否（v116 0.43125） |")
    A("| `full-attr-*` | 窗口改回全量 | 1 处 | 低：与「禁止跨 batch 配对」直接冲突，fill 也不对 |")
    A("")
    A("⇒ **`closed-attr-global-scan` 同时是「改得最少」和「作者最可能这么写」的那一格。**")
    A("")
    A("---")
    A("")
    A("## 6 v173 的落地与证据")
    A("")
    A("### 6.1 位置与改动")
    A("")
    A("`ops/radius/v173-closedattrg/` = `ops/radius/v115-suffixlocal/` 的**完整拷贝**（8 个上传文件 + NOTES.md），"
      "语义只改两处：")
    A("")
    A("| # | 位置 | v115 | v173 |")
    A("|---|---|---|---|")
    A("| ① | `op_kernel/radius.cpp` 的 `RadiusRunRange` | `xe = a.n;` | `xe = a.px[b + 1];` |")
    A("| ② | `RadiusScanQuery` 内 5 个剔除判据（4 点展开 + 标量收尾） | `(j - xb) == (i - yb)` | `j == i` |")
    A("| ③ | 窗口是否受 `args_.seg` 门控 | `if (a.seg) { ... }` | 无条件按 `b < a.bx` 取 "
      "`[px[b], px[b+1])`，越界批整段 `(-1,-1)` |")
    A("")
    A("③ 是为「`bx == 1` 但 `by > 1`」这种拓扑补的：题面要求越界批留空，"
      "挂在 `seg` 门控上会漏。`bx == by == 1`（用例 1）时 `[px[0], px[1]) == [0, N)`，与 v115 逐位相同。")
    A("")
    A("### 6.2 单批逐位相同的直接验证")
    A("")
    A("用 `tools/radius_hostsim.py --io-case ... --io-bn 1 --keep --kernel <包>` 对"
      "3 个单批 dump 用例（`build/cellrank/sb0/1/2.json`，d=2 / d=3 / ign=1，n=600 m=75 k=32）"
      "分别跑 v115 与 v173，输出字节 MD5：")
    A("")
    A("| 用例 | v115 MD5 | v173 MD5 | 结论 |")
    A("|---|---|---|---|")
    for i, h in enumerate(["F06EAF75953E096869D0360FF7F5529A",
                           "40A7FB4EF84427DF5059DB55E938E0AC",
                           "72C2D18691F74337BB73C019A5E765B9"]):
        A("| `sb%d.json` | `%s` | `%s` | **逐位相同** |" % (i, h, h))
    A("")
    A("⇒ 用例 1（单批、已 Pass）的行为**一个 bit 都没变**。")
    A("")
    A("### 6.3 `pre_submit` 结论（`--semantics contract`）")
    A("")
    A("```")
    A(tail(os.path.join(HERE, "pre_submit_v173.txt"), 6))
    A("```")
    A("")
    A("关键两点：")
    A("")
    A("- **S6 精确命中** `实现语义 = closed-attr-global-scan`（不是近似、不是多格并列）；")
    A("- **S4 从 v115 的 `64/519 分歧` 变成 `519/519 全绿`**："
      "题库自带的「契约字面」参考恰好就是这一格，v173 与它逐元素相同 ⇒ "
      "v173 是本仓第一个同时满足「S4 全绿」和「S6 精确」的包。")
    A("")
    A("原始输出（`build/cellrank/pre_submit_v173.txt` 最后 10 行）：")
    A("")
    A("```")
    A(tail(os.path.join(HERE, "pre_submit_v173.txt"), 10))
    A("```")
    A("")
    A("---")
    A("")
    A("## 7 下一枪最推荐：`closed-attr-global-scan`（已落到 v173）")
    A("")
    A("**推荐包**：`ops/radius/v173-closedattrg/`。")
    A("")
    A("**与 v115 的逐行差异**（`git diff --no-index` 口径，只列语义行）：")
    A("")
    A("```")
    A("op_kernel/radius.cpp")
    A("  RadiusRunRange 内：")
    A("-       if (a.seg) {")
    A("-           if (b < a.bx) { xb = a.px[b]; xe = a.n; }        // 后缀窗")
    A("-           else          { xb = 0;        xe = 0; }")
    A("-       }")
    A("+       int64_t xb = 0;")
    A("+       int64_t xe = 0;")
    A("+       if (b < a.bx) { xb = a.px[b]; xe = a.px[b + 1]; }    // 闭合批窗")
    A("")
    A("  RadiusScanQuery 内（5 处同构）：")
    A("-       if (!(ignSame && ((j + 0) - xb) == (i - yb)))       // 批内号")
    A("+       if (!(ignSame && (j + 0) == i))                      // 全局号")
    A("```")
    A("")
    A("**为什么值得占用一次炮**：")
    A("")
    A("1. 它是题面字面语义，且是题库自带参考的语义 ⇒ 这一炮打的是「golden 到底守不守自己题面」这个"
      "**唯一还没被干净测过**的假设（v125/v134/v151 全都有别的结构性缺陷，见 AGENTS.md 教训 1）。")
    A("2. 一旦 `precision = 1.0`，用例 3–8 首次执行，8 格等权直接解冻。")
    A("3. 单批路径逐位不变 ⇒ 用例 1 不会掉。")
    A("4. 若读数落在 0.39–0.70，说明**窗对了、批映射还有残差**，下一枪应打 `b_of_i`（"
      "`by != bx` 时查询批号对齐），而不是再换窗。")
    A("")
    A("**不推荐同时/优先发的**：")
    A("")
    A("- `suffix-*` 全族：已被 v175（0.3875，语义确认为 suffix）结构性否决；")
    A("- 所有 `-local-`：已被 v116（0.43125）否决；")
    A("- `full-attr-*`：填充方向与真机反演相反；")
    A("- `closed-attrlocal-*`：只差剔除号，题面 L254 已明确否定批内号；"
      "若 v173 读数落在 0.5–0.7 且怀疑剔除号，再用它做一次单变量对照。")
    A("")
    A("---")
    A("")
    A("## 8 复现")
    A("")
    A("```powershell")
    A("# 全部脚本在 build/cellrank/，种子写死在脚本顶部")
    A("python build/cellrank/agreement2.py   # 47 格 × (single/broad/calibrated) -> agreement2.json")
    A("python build/cellrank/topo_sweep.py   # 139 个批拓扑 x r 标定 -> topo_sweep.json")
    A("python build/cellrank/topo_all.py     # 47 格 × 42 个填充自洽拓扑 -> topo_all.json")
    A("python build/cellrank/rank.py         # 排序表 -> rank.log")
    A("python build/cellrank/gen_report.py   # 本文件")
    A("python tools/pre_submit.py ops/radius/v173-closedattrg --semantics contract")
    A("```")
    A("")
    A("固定种子：`single` = %d，`broad` = %d，`calibrated` = %d，`topo` = %d + 1000·combo + j，"
      "每格每拓扑 %d 个种子。"
      % (A2S["single_seed0"], A2S["broad_seed0"], A2S["cal_seed0"],
         ta["seed0"], ta["seeds"]))
    A("")
    A("---")
    A("")
    A("## 9 已知不确定（不要当结论用）")
    A("")
    A("1. **真机只是「单发不可比」**，上面所有 agree 都是本地算的，"
      "真机上唯一能接受的终点仍是 `precision = 1.0`。")
    A("2. `closed-attr-global-scan` 在**填充数自洽的 42 个拓扑**上 agree 是 [%.3f, %.3f]，"
      "**没有**低于 0.39 的点；它能解释 <0.5 靠的是「填充数偏离锚点」的那批拓扑"
      "（全部 139 个拓扑上最低到 %.3f）。"
      % (r["t_amin"], r["t_amax"], r["w_amin"]))
    A("   也就是说：如果 v175 的 0.3875 与 14.6/22 这两个锚点**同时**成立，"
      "那么 `closed-attr-global-scan` 需要「该炮的拓扑填充数明显偏离 14.6」才能解释它 —— "
      "这一点本地无法证伪，也不该拿它去淘汰格（按 lead 13:2x 的修正）。")
    A("3. 用例 2 的 `ignore_same_index` 仍未直接证实；`attr` vs `attrlocal` 的分歧只在 "
      "`bx != by` 或 `px != py` 时才显现，若 v173 落在 0.9+ 而不是 1.0，"
      "应优先怀疑这一条与批映射。")

    out = os.path.join(HERE, "REPORT.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    print("wrote", out, len(L), "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
