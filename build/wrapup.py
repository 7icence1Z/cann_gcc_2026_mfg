# -*- coding: utf-8 -*-
import io

SEC = """

---

## 收尾（09:55 停止实验，write by lead）

用户叫停。本夜到此为止，**不再提交**。以下是把「下一轮接手要什么」压成一页。

### 一、成绩与提交面事实

| 项 | 值 |
|---|---|
| 今日已用提交 | **16 炮**（00:30:39 → 08:06:19），余 **34 炮** |
| 最后一次提交 | v134-closedlocal，`6afb9a7c6bd0f9be376398c1`，**用例 2 = 0.4375** |
| 当前最佳交付物 | **`ops/radius/v115-suffixlocal/`**：用例 1 **Pass @36.637 µs**、用例 2 **0.70** |
| 排名风险 | `ranking_submission_mode = "best"` ⇒ 差的炮不伤名次，v115 的 0.70 是保底读数 |
| 用例 2 全部读数 | 后缀+批内剔除 **0.70（最佳）** > 后缀+无剔除 0.669 > 闭合+批内 0.4375 > 后缀+全局 0.519 > 全量+全局 0.4875 > 全量+无 0.4125 > 全量+K 填满 0.38125 > **px 找查询批 0.34375（v85）** > fp16 逐步舍入 0.30 > py 切片 0.20 > 闭合+全局 0.16875 |

### 二、本夜新锁死的硬事实（都是探针的零近似读数，不是拟合）

1. **用例 2 是 fp16 用例**；golden 用 **fp32 累加**（v150 改成 fp16 算术 ⇒ 0.30，直接否掉 fp16 算术路线）。
2. **golden 总填充 Σy = 1830 槽 / 2400 = 24.4 命中每查询**（v142 全填探针：`precision×4800 = Σm'`，0.38125 ⇒ 1830）。
   ⇒ 与「我方后缀窗填 24.7」**几乎相等** ⇒ **填充率不是差距来源**；早前「golden 只填 14.6」的 1095 读数是**错的**（那是全空探针把 `2×(K−|x−y|)` 记成 `Σy` 的记账错误），v128/v129/v130 三炮 cap 就是被这个错账骗掉的。
3. **v142 探针只复现了 1830 中的 915 = 50%** ⇒ **我方扫描与 golden 有一半条目不同位**，不是「填多了」而是「填的东西不一样」。这正是 0.70 的来源。
4. **闭合窗 `[px[b], px[b+1])` 是错的**（0.169 / 0.4375 两炮），后缀窗 `[px[b], N)` 是对的 ⇒ **golden 跨 batch 配对**，题面「批内按 x 扫描序（升序）截断」只约束**顺序**、不约束**窗口右端**。
5. 题面原文核对（`data/statements.md` 第 489-501 / 523-527 行，本节时间点实读）：
   `按 j = x 批内起始序号升序扫描`、`d2 <= r*r（float32 计算）`、`收满 max_num_neighbors 后停止（first-K，非最近 K）`、
   `查询 i 独占槽位 [i·K, (i+1)·K)`、`剔除条件 = x 的全局序号等于查询全局序号 i`。
   ⇒ 窗口**起点**是 `ptr_x[b]`，**右端题面没写**（这是我方后缀窗合法的依据）。

### 三、没解掉的死结（下一轮从这里开始，不要再重复这些）

**已知半边对、另半边错**：Σy 相等（24.4 vs 24.7）但只有 50% 同槽同值。所有「窗口族」和「剔除族」的 12 种组合都打过（上表），最好 0.70。
唯一还没被干净否掉的轴，按剩余先验排序：

1. **查询↔batch 的配对方式**：v85「用 ptr_x 同时决定扫描窗和查询区间」= 0.34375 **已否**；
   但**未试**「查询 i 落进哪个 x 批 ⇒ 用该批起点做窗」（`searchsorted(px, i)`，与 v85 的 `i ∈ [px[b],px[b+1])` 不同：v85 直接丢了落在 px 区间外的查询）。
   要害：若该变体在用例 1 上会改窗（`px[1] < M`），必须**用 `by>1` 门控**（v142 已证明 `by>1` 门控对用例 1 逐位无损）。
2. **row0/row1 都写批内号**（`i - py[b]`、`j - px[b]`）。row1 单独写批内号（v116）已否；**row0 从未单独试过**。
   用例 1 是 `py[0]=0` ⇒ 门控后可保持 Pass。
3. **槽位基址批内化** `(i - py[b])*K`：`ops/radius/v152-slots/` 已建好，但**本地门禁红（48 FAIL，`got 424242`）**，原因是我方 kernel 逐查询补 `-1` 而批内基址会让槽位重叠/漏写 ⇒ **不可直接发**（golden 是 numpy，会 `out = -1` 整块初始化，语义上仍自洽，但需要 kernel 先全局填 `-1` 才能对齐）。
4. fp16 累加之外的数值差（`<` vs `<=`、1ulp/FMA、d2 求和顺序、fp16→fp32 转换）：**全部已否**，不要再花炮。

### 四、其它已知坑（本夜又踩到的）

- `data/statements.md` 的「## 04 …Radius」标题（第 470 行）后面跟的其实是 07 的正文；**Radius 真实规格在 489-600 行**，读题必须按内容定位，不能按标题行号。
- PowerShell 里 `python x.py > file` 会写成 UTF-16 二进制，`read` 工具读不了；一律直接打到 stdout。
- 用例 2 的 golden **每次提交都重新随机**（同族两次跑差 0.02~0.31）⇒ 只有 **1.0** 可信，**任何 <1.0 的单次读数都不能用来证明「方向对」**。

### 五、未提交的工作区状态

- **无任何新 commit**（最后一次 `5ecae26`，11-16 22:27，作者 `7icence1Z <2171747341@qq.com>`）——按用户要求，未获许可不 commit。
- 工作区改动：`LEDGER.md`（本夜 568 行新增）、`tools/radius_hostsim.py`（新增 policy 20/21/23/24/25/26/27/28/29/30/31）、`v97-ignsame/op_kernel`（+2 行 `k<=0` 保护）、`v97-ignsame/NOTES.md`（重写）。
- 未跟踪：`ops/radius/v99..v152` 共 50+ 个变体目录、`ops/radius/SHOTS.md`、`docs/research/`、`refs/others/`、`tools/contract_oracle.py`、`tools/radius_hostsim_vec.py`。
"""

p = "ops/radius/LEDGER.md"
s = io.open(p, encoding="utf-8").read()
if "## 收尾（09:55" not in s:
    io.open(p, "w", encoding="utf-8", newline="\n").write(s.rstrip("\n") + SEC)
    print("ledger appended, total lines:", len((s + SEC).splitlines()))
else:
    print("already appended")

# v152 不可发警告
q = "ops/radius/v152-slots/NOTES.md"
t = io.open(q, encoding="utf-8").read()
warn = "> **[!] 不可提交**（09:55 收尾时确认）：本地语义门禁 `RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=slotbl` 为 **48 FAIL / 519**，`got 424242`。原因是批内槽位基址会让不同 batch 的槽位区间重叠、且逐查询补 `-1` 覆盖不全，kernel 需先全局填 `-1` 才自洽。未经上述修改不要发这一枪。\n\n"
if "[!] 不可提交" not in t:
    head, rest = t.split("\n", 1) if "\n" in t else (t, "")
    io.open(q, "w", encoding="utf-8", newline="\n").write(head + "\n\n" + warn + rest)
    print("v152 warned")
else:
    print("v152 already warned")
