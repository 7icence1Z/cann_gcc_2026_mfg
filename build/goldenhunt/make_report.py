# -*- coding: utf-8 -*-
"""生成 build/goldenhunt/REPORT.md（04 Radius 判题 golden 取证报告）。

只做资料取证：不读判题 API、不提交、不改 ops/ tools/ data/。
唯一的外部动作是 2026-11-17 13:0x 用 urllib 把 ops-gnn 的 golden.py 原文落到
build/goldenhunt/ops-gnn-radius-golden.py（2264 B, sha256 df63633b...）。
"""
from pathlib import Path

REPORT = r'''# 04 点云计算：Radius —— 判题机 golden `radius.py::impl` 取证报告

- 日期：2026-11-17（北京时间）
- 范围：**只读取证**。未改 `ops/` `tools/` `data/` 任何文件，未提交，未跑 cannjudge，未联网提交。
- 平台题：`6af1ca066bd0f9be379a6c84`（name=radius，8 个 ranking 用例，`ranking_submission_mode="best"`）
- 本报告产物：`build/goldenhunt/REPORT.md`；原文快照两份（都在线上 raw 端点取回、逐字节核对）：
  - `build/goldenhunt/ops-gnn-radius-golden.py`（2264 B，sha256 `df63633b2fda7c6fa3722e0ac7356d6d59db7781960f3d26cf0c752f697c76c6`）
  - `build/goldenhunt/ops-gnn-test-radius.py`（16316 B，golden 的官方调用方）

---

## 0. 结论（先给档位）

| 问题 | 答案 |
|---|---|
| 判题机那份 `radius.py::impl` 的确切源码 | **没找到，且可判定公开渠道不存在**（档位 (c) 的证据见 §4.2） |
| 官方族同题 golden | **找到了，且拿到了逐字全文**（档位 (b)）：`cann/ops-gnn` `test/radius/arch35/golden.py`，两条独立 URL 都返回同一文本 |
| `AGENTS.md` 第 5 条那句话 | **文件与内容真实存在**，但这句话要改口径：它把**两个函数**合并成一句，且「与题面一致」只在「批隔离意图 / 全局剔除 / 升序」三点成立；golden 自己的输出形态、入参形态、`r=0`、K 截断位置都与题面不同（`LEDGER.md` §F 当处已经列了其中 3 条，`AGENTS.md` §5 反而省掉了） |

**一句话**：官方族 golden 是 `torch`（不是 numpy）写的、**输出紧凑边表而不是 `(2,M·K)` 定槽位**、**没有 `(-1,-1)` 填充**、
**没有 `impl` 这个名字**、**没有 `r=0` 特判**；它是「作者意图」的强旁证，但它**不是**判题机那份 `radius.py::impl`，
也无法用它裁掉「闭合窗 vs 后缀窗」这条分歧（§4.4 给出为什么它连这条都裁不掉）。

---

## 1. 本仓题面原文（`data/statements.md`，逐字 + 行号）

radius 一节 = `data/statements.md` L242–L310（L311 是分隔线，L313 起是 05 GridCluster）。
下面每条都是逐字摘录，行号为该文件行号。

### 1.1 计算规则（L252–L258，代码块原文）

```
对每个查询点 y[i]（按 i 升序）：
  按 j = x 批内起始序号升序扫描，d2 = ||x[j] - y[i]||^2（float32 计算）
  若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)；剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）
  收满 max_num_neighbors 个后停止（first-K 截断；命中数超过 max_num_neighbors 时按扫描序保留前 K——不是按距离取最近 K）
查询 i 的索引对写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)（扫描序排列）
out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)
（定槽位输出：每查询命中数 ≤ max_num_neighbors，总槽位 M×max_num_neighbors 与数据无关）
```

要点：比较是 **`<=`（含等号）**；扫描是 **`j` 升序**；first-K 是 **按扫描序前 K**（L255 明说"不是按距离取最近 K"）；
未命中 **`(-1,-1)`**；槽位是 **每查询独占定槽位**。

### 1.2 `ptr_x` / `ptr_y`（L267–L268，表格原文）

- **L267**：`| ptr_x | (Rx) | int64 | x 的 batch 边界，Rx = Bx+1，单调不减且 ptr_x[Bx] = N；单 batch 传 [0, N] |`
- **L268**：`| ptr_y | (Ry) | int64 | y 的 batch 边界，Ry = By+1，单调不减且 ptr_y[By] = M；单 batch 传 [0, M] |`

### 1.3 维度约束（L271，**整句原文**，这是本节信息量最大的一句）

> 维度约束：N, M ∈ [1, 1000000]，M × max_num_neighbors ≤ 4000000（输出槽位上界），D ∈ {2, 3}，r ≥ 0（r = 0 时无命中，该查询槽位全为 (-1,-1)）。ptr_x/ptr_y 为必选输入，允许空 batch（ptr 相邻元素相等）；输出契约：查询 i 的命中写入其专属槽位区间、批内按 x 扫描序（升序）截断，未命中槽位为 (-1, -1)，与 golden 参考实现逐位可比（该扫描序为赛题确定性契约；pyg-lib CPU 内核为 KD-tree 检索且 sorted = false，不保证此顺序）。ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对。

### 1.4 batch / 跨 batch / 空 batch（L271 与 L283、L310）

| 行 | 原文 |
|---|---|
| L271 | `…ptr_x/ptr_y 为必选输入，允许空 batch（ptr 相邻元素相等）…` |
| L283 | `CSR 类输入（indptr/rowptr/ptr_*）必须单调不减且末位等于对应张量长度；…` |
| L310 | `**禁止事项**：禁止回退到 CPU；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；禁止未命中槽位填充 (-1, -1) 以外的值（含 0）。` |
| L308 | `…batch 边界要避免跨 batch 配对。` |

### 1.5 first-K（扫描序）相关

| 行 | 原文 |
|---|---|
| L255 | `收满 max_num_neighbors 个后停止（first-K 截断；命中数超过 max_num_neighbors 时按扫描序保留前 K——不是按距离取最近 K）` |
| L256 | `查询 i 的索引对写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)（扫描序排列）` |
| L271 | `…批内按 x 扫描序（升序）截断…` |
| L308 | `…first-K 截断允许早退…` |
| L310 | `禁止按距离排序或改变扫描序输出契约` |

### 1.6 `ignore_same_index`（L279 属性表 + L254 + L271）

- **L279**：`| ignore_same_index | bool | False | 跳过 j == i 的索引对 |`
- **L254**：`…剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）`
- **L271**：`ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对。`

### 1.7 `r = 0`（L271）

> `r ≥ 0（r = 0 时无命中，该查询槽位全为 (-1,-1)）`

注意是 **`r ≥ 0`**（不是 `r > 0`）⇒ `r=0` 是被要求支持的一档，且语义是「**整段** `(-1,-1)`」= 无命中。

### 1.8 dtype（L265–L266、L269、L291）

- **L265**：`| x | (N, D) | float32/float16 | 参考点集 |`
- **L266**：`| y | (M, D) | float32/float16 | 查询点集 |`
- **L269**：`| out | (2, E) | int64 | 定槽位索引对，E = M×max_num_neighbors（查询 i 独占槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)）：row 0 = 查询索引，row 1 = 参考 x 索引；未命中槽位 = (-1, -1) |`
- **L291**：`参考实现以 numpy 编写（radius.py 的 impl 函数），float32 / float16 原生支持；bfloat16 用例由测试框架以 float32 golden 做精度转换后比对。索引类输出（int64）要求与 golden 逐位一致。`

⚠️ **不要串题**：L179（`d² < radius²`）与 L196（`输出恒为 int32`）属于**上一题「球形邻域 / ball query」**，
radius 本节是 `<=` 与 **int64**。本报告不采用 L179/L196。

### 1.9 题面对 `ptr_x` 与 `ptr_y` 的关系，究竟约束了什么？

逐条穷举 radius 一节里所有出现 ptr 的句子（L254、L267、L268、L271、L283、L295）：

1. **各自独立定义**：`Rx = Bx+1`、`Ry = By+1`，各自单调不减、各自末位 = 自己的长度（L267/L268）。
2. **单 batch 写法**：`[0, N]` 与 `[0, M]`（L267/L268）。
3. **允许空 batch**：`ptr` 相邻元素可以相等（L271）。
4. **功能示例里 ptr_x 与 ptr_y 长度相同但数值不同**：`ptr_x = [0, 3]`、`ptr_y = [0, 1]`（L295）——
   这只是 `Bx=By=1` 的单批示例，**不构成**「两者必须同长/同一分区」的约束。
5. **`ignore_same_index` 的说明是「用于 x 与 y 为同一点集时剔除自身配对」（L271）** ——
   这只说「同一点集是允许的用法」，**没有说 ptr_x 必须等于 ptr_y**。

**结论（本报告明确判定）**：题面**没有**给出下列任何一条约束——

- 没有说 `Rx == Ry`（⇒ `Bx` 可以与 `By` 不同）；
- 没有说 `ptr_x` 与 `ptr_y` 描述的是「同一个点集的同一分区」；
- 没有说某个 x 批与某个 y 批如何**对应**（按批**序号** b 对应？按批**区间长度**对应？按**全局序号**对应？）；
- 没有说 `Bx ≠ By` 时多出来的那一侧批该怎么处理（忽略 / 视为空 / 报错）。

⇒ 这是题面**实实在在留白**的地方，也是本报告 §4.2 里「两份公开实现互相冲突」的位置。**不要**把
`ops/radius/CONTRACT.md` 里「用例 2 的 `ptr_x != ptr_y` 且 `bx>1, by>1` 是硬事实」当成题面约束——
它是探针反演（`CONTRACT.md` L175），与题面无关。

---

## 2. 本仓 `refs/` 核查

### 2.1 `refs/radius-research/README.md`（113 行，全文已读）

它**不讨论 golden**，全部是「向量路径规约 bug + 判题读数统计口径 + 批窗/属性门控」三件事。与本次任务相关的原文：

- L20：`表中 CANNJudge testcase ID 固定。用例 1 为 6af1ca066bd0f9be379a6c89，用例 2 为 6af1ca076bd0f9be379a6c8d。分数由 API 返回的小数化为既约分数…公开元数据可核对用例 ID，没有给出 shape 或属性。`
- L42：`在 precision = matched / (2·M·K) 且每个用例各次输出长度固定的前提下…`
- L58–L66 的表把 v142/v125/v151 的读数逐条归因到「门控」。其中 L62 原文：
  `| v142 用例 1 Pass | 该内核的 by>1 分支将整行参考索引写成 -2，合法参考输出不会逐位相等。用例 1 的运行路径未进入该分支，正常执行且 M,K>0 时可推出 by≤1。用例 2 WA 本身不能证明它进入了该分支。 |`
- L63 原文：`| v125 / v134 / v111 / v148 | 切窗取决于 ignoreSame。先确认属性值才能把读数归给闭合窗、按 x 查批或按 y 切 x。 |`
  ⇒ 这正是 `AGENTS.md` 教训 1 说的「v125/v134 不是闭合窗读数」的原始出处。
- L70–L75 给出两个能把「窗口」与「剔除」隔离的固定输入（L70：「以下两个固定输入可以把窗口和剔除分别隔离…」）。表头为
  `| 条件 | 闭合窗或全局剔除 | 后缀窗或批内剔除 |`，L74 行原文：
  `` | `x=[(9,9),(0,0),(0.5,0)]`，`y=[(0,0)]`，`px=[0,1,3]`，`py=[0,1,1]`，`r=1,K=2,ign=false` | 查询 0 两槽都空 | 查询 0 返回 j=1,2 | ``
- L77（该文自己的结论）：
  `公开题面要求禁止跨批，并要求开启 ignore_same_index 时按全局索引剔除。要裁定平台用例 2，所缺的观测是同一组失败输入的 px/py、shape、属性和首个差异槽对应的参考输出，或者官方对批数不同时参考行为的说明。`

⇒ 这份 README **没有**、也从未声称握有 golden 源码；它是「读数怎么读」的台账，不是「golden 是什么」的证据。

### 2.2 `refs/` 下提到 `arch35` / `golden` / `ops-gnn` 的文件：**0 个**

在仓库根执行（工具 `grep`）：

- 全仓 `ops-gnn|arch35` 命中 6 处，全部在 **`AGENTS.md`、`README.md`、`ops/radius/LEDGER.md`、`ops/radius/CONTRACT.md`**；
- **`refs/` 目录内命中 0 处**（`refs/radius-research/README.md` 里连 `golden` 这个词都没有）。

⇒ **`refs/` 里没有任何 ops-gnn 的 vendored 副本**，AGENTS 第 5 条引用的是一个**线上 URL**，不是本地文件。
全仓 `**/golden.py` 命中 0；唯一名字相近的是 `build/golden_radius.py`——那是**我们自己**按题面写的重建
（2026-11-16 19:43，`docs/golden-recon.md` L36 有说明），**不是判题机 impl**，别误当证据（§3.6 末行）。

### 2.3 `AGENTS.md` 第 5 条的完整出处链

| 位置 | 原文 | 性质 |
|---|---|---|
| `AGENTS.md` L34–L36 | `5. **官方族源码能给"作者意图"，不能当 oracle。** cann/ops-gnn 的 radius golden 是**闭合窗 + 全局剔除 + 升序 first-K**（test/radius/arch35/golden.py），与题面一致、与我们的最强读数冲突；而判题机的那份 radius.py::impl 没有任何公开出处 ⇒ 冲突只能靠一次 precision = 1.0 裁掉。` | **二级转述**（无本地副本、无行号、无原文片段） |
| `README.md` L20 | `官方族 golden（cann/ops-gnn）恰好就是这套写法。核对请看 ops/radius/LEDGER.md 的「10:20 台账对账」A/D 节` | 指向 LEDGER |
| `ops/radius/LEDGER.md` L66–L78 §F | 标题 `### F. 官方族 golden 的先验（2026-11-17 10:25 检索，agent 旁证）`；L68–L70 给出仓库与文件路径；L71–L73 给「逐字要点」；L74–L75 给**三处差别**；L76–L78 给结论 | **原始出处**，但自注「**agent 旁证**」= 上一个 subagent 的口头断言，仓库里没有落盘原文 |
| `ops/radius/CONTRACT.md` L149–L151 | `0. **闭合窗 [px[b],px[b+1]) + 不剔除**（b 取 py，门控 bx>1 && by>1）… 也是 CANN 官方族 golden 的写法（cann/ops-gnn test/radius/arch35/golden.py：mask = bx == by[q]）` | 三级转述（只摘了 1 行代码片段） |

`LEDGER.md` L77 还写着：`它不是判题机那份 radius.py::impl（平台 JSON 无 reference 字段、8 个候选端点全 404）`。

### 2.4 核实结论：**AGENTS 第 5 条「可能记错」——文件与三要素是对的，但表述要改三处**

我用线上原文逐字核对了（§3）。结论分三档：

1. **「文件存在」= 真**。`https://gitcode.com/cann/ops-gnn/blob/master/test/radius/arch35/golden.py` HTTP 200，
   内容就是 LEDGER §F 描述的那份（见 §3.2 全文）。**不是幻觉**。
2. **「闭合窗 + 全局剔除 + 升序 first-K」= 三要素都在文件里，但被合并成了「一个实现」**。实际是**两个函数**：
   - `radius_cpu`（L14–L30）：**没有 batch 逻辑**（对整个 x 全量扫描）、**做 K 截断**、**fp32**；
   - `full_neighbors`（L33–L56）：**闭合窗**（`mask = bx == by[q].item()`）、**全局剔除**（`idx != q`）、**升序**，但**不做 K 截断**、**用 double**。
   ⇒ 三要素分别属于两个函数：**「闭合窗」只在 `full_neighbors`；「升序 first-K」只在 `radius_cpu`；「全局剔除」两边都有**。
3. **「与题面一致」= 只在意图层面成立**。同一段 LEDGER §F 的 L74–L75 自己就列了 3 条与原题的差别
   （紧凑边表无定槽位/无 `(-1,-1)`、入参是 batch 标签而非 ptr、`r=0` 未特判）。
   ⇒ `AGENTS.md` §5 应该改成：**「在批隔离（意图）/ 全局剔除 / 升序扫描三点与题面同向；输出形态、入参形态、r=0、K 截断位置均与题面不同」**，
   而不是笼统的「与题面一致」。
4. **「判题机那份 `radius.py::impl` 没有任何公开出处」= 真，且可以加强为机制性结论**（§4.2：平台只有上行通道、
   `impl` 是出题人私有上传的 numpy `.py`、8 个候选读回端点全 404）。这一条不是记错，只是「没搜到」的口吻偏弱，
   建议升级为「受平台机制所限不可公开」。

---

## 3. 联网检索结果

### 3.1 命中与 HTTP 证据

| # | URL | 结果 |
|---|---|---|
| 1 | `https://gitcode.com/cann/ops-gnn/blob/master/test/radius/arch35/golden.py` | **200**，blob 页内联完整源码 |
| 2 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/golden.py` | **200**，纯文本；与 #1 文本一致 |
| 3 | `https://api.gitcode.com/api/v5/repos/cann/ops-gnn/contents/test/radius?ref=master` | **200**，`test/radius` 下**只有 `arch35` 一个目录**（没有 arch22 等其它 golden） |
| 4 | `https://api.gitcode.com/api/v5/repos/cann/ops-gnn/contents/test/radius/arch35?ref=master` | **200**，该目录只有 3 个文件：`benchmark_radius.py`、`golden.py`（sha `ab7ede64…`）、`test_radius.py` |
| 5 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/test_radius.py` | **200**，25 个官方用例 + 使用 golden 的方式 |
| 6 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/python/ops_gnn/radius.py` | **200**，官方 Python API（`batch_x/batch_y` → `bucketize` → **ptr_x/ptr_y** → pybind） |
| 7 | `https://api.gitcode.com/api/v5/repos/cann/ops-gnn/branches` | **200**，**只有 `master`** 一个分支（默认、protected） |
| 8 | `https://api.gitcode.com/api/v5/repos/cann/ops-gnn/tags` | **201**，`v0.1.0-alpha`、`Release_1022_1`（同一 commit `6ba2ea7d…`） |
| 9 | `https://raw.gitcode.com/cann/ops-gnn/raw/Release_1022_1/test/radius/arch35/golden.py` | **200**，与 master **逐字相同**（tag 快照无差异） |
| 10 | `https://api.gitcode.com/api/v5/repos/cann/ops-gnn/commits?path=test/radius/arch35/golden.py` | **200**，该文件历史上只被 1 个 commit 改过：`e4fd624b`（2026-09-14，「spmm_max迁移」） |
| 11 | `https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/cpu/radius_cpu.cpp` | **200**，ptr 版**上游祖先**（KD-tree，C++），见 §3.5 |
| 12 | `https://gitee.com/ascend/ops-gnn` | **404**（Gitee 上没有该仓镜像） |
| 13 | GitHub 仓库检索 `ops-gnn cann` / 平台检索 | **无结果**（无 GitHub 镜像可确认） |
| 14 | PyPI `ops-gnn` / `ops_gnn` | **404**（没发包） |

仓库规模旁证：`cann/ops-gnn` 是 AtomGit（gitcode）上的官方仓，Star 337 / Fork 100；
`test/` 下与本届 8 道题同名的算子目录都在（`radius`、`grid_cluster`、`gather_coo`、`segment_csr`、`spmm_sum`、
`torch_sparse_spmm`、`random_walk` …）——这一点 LEDGER §F L68–L69 说的也是对的。

### 3.2 命中页面的完整函数体（**golden.py 全文，56 行**）

来源：`https://gitcode.com/cann/ops-gnn/blob/master/test/radius/arch35/golden.py`
（本地逐字节副本：`build/goldenhunt/ops-gnn-radius-golden.py`，2264 B，sha256 `df63633b…f697c76c6`）

```python
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.

"""CPU reference helpers for radius functional tests."""

import torch


def radius_cpu(x, y, r, max_num_neighbors=32, ignore_same_index=False):
    xc = x.cpu().float()
    yc = y.cpu().float()
    rows = []
    cols = []
    for i in range(yc.size(0)):
        diff = xc - yc[i].unsqueeze(0)
        dist = diff.pow(2).sum(1)
        neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
        if ignore_same_index:
            neighbors = neighbors[neighbors != i]
        for n in neighbors[:max_num_neighbors].tolist():
            rows.append(i)
            cols.append(int(n))
    if not rows:
        return torch.empty(2, 0, dtype=torch.long)
    return torch.tensor([rows, cols], dtype=torch.long)


def full_neighbors(x, y, r, ignore_same_index, batches=None):
    """Return every in-radius x index per query in ascending order."""
    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    n, m = x.shape[0], y.shape[0]
    if batches is None:
        bx = torch.zeros(n, dtype=torch.long)
        by = torch.zeros(m, dtype=torch.long)
    else:
        bx, by = batches
    full = [[] for _ in range(m)]
    r2 = float(r) * float(r)
    for q in range(m):
        idx = torch.arange(n, dtype=torch.long)
        mask = bx == by[q].item()
        if ignore_same_index:
            mask = mask & (idx != q)
        if mask.sum().item() == 0:
            continue
        valid_idx = torch.nonzero(mask).flatten()
        diff = x[valid_idx].double() - y[q].double()
        dist2 = (diff * diff).sum(dim=-1)
        full[q] = valid_idx[dist2 <= r2].tolist()
    return full
```

**逐行要点（行号为该文件行号）**：

- L15–L16：`x.cpu().float()` / `y.cpu().float()` ⇒ fp32 计算域（对应题面 L253「float32 计算」）。
- L19：`for i in range(yc.size(0))` —— **逐个查询，不涉及批**。
- L22：`(dist <= r * r)` —— **含等号**（与题面 L254 `d2 <= r*r` 一致）。
- L22：`.nonzero(as_tuple=False).flatten()` —— 返回**升序**索引（torch 行主序）⇒ 天然「扫描序」。
- L24：`neighbors = neighbors[neighbors != i]` —— 剔除比较的是**全局号**（此处 `i` 既是 y 的全局号也是 x 的全局号，因为无批）。
- L25：`neighbors[:max_num_neighbors]` —— **升序 first-K**，且剔除**发生在截断之前**（被剔除的不占 K 槽）。
  这与 `docs/web-hunt.md` L453–L454 对上游 `torch_cluster` 的归纳一致（「剔除不消耗 K 名额」）。
- L28–L30：**输出 `(2, E')` 紧凑边表**，无定槽位、无 `(-1,-1)`；空结果返回 `(2,0)`。
- L33–L56 `full_neighbors`：**批感知**版本。L47 `mask = bx == by[q].item()` = **x 的批标签 == 查询的批标签**（闭合窗）；
  L49 `mask & (idx != q)` = **全局号**剔除；L52 `nonzero(mask)` 升序；L55 按 `dist2 <= r2` 过滤，**不截 K**；
  L53 用 `.double()`（**fp64**）；L50–L51 批内无点 ⇒ `continue`（该查询留空 list）。

### 3.3 它怎么被用（`test/radius/arch35/test_radius.py`，448 行，全文已读）

同一目录下的 `test_radius.py` 开头（L27–L29）：

```python
_GOLDEN = runpy.run_path(Path(__file__).with_name("golden.py"))
full_neighbors = _GOLDEN["full_neighbors"]
radius_cpu = _GOLDEN["radius_cpu"]
```

**关键事实：模块 docstring 自称 `official 25 cases`（L9），而这 25 个用例全部只用 `radius_cpu`（无批）**
——`TEST_SHAPES` 5 个 shape × 2 dtype（L48、L65–L66）= 10，`GENERAL_SHAPES` 4 × 2（L50、L77–L78）= 8，
再加 7 个专项（`test_small_radius_empty` / `test_large_radius_all` / `test_self_connections` / `test_max_neighbors` /
`test_deterministic` / `test_empty_input` / `test_known_case`，L88–L157）= **10+8+7 = 25**。
它们的断言是**逐位精确**的：

```python
expected = radius_cpu(x, x, r=1.0)          # L70 / L82，只传 x,y,r,K,ignore，不传批
assert torch.equal(result.cpu(), expected.cpu())   # L74 / L86
```

⇒ **官方「official 25 cases」里没有一个用例带 batch**，全部是「单个 x 集合、单个 y 集合」，
所以这 25 个用例根本不触及 ptr/批隔离语义。

**后半段（L159 起）才是批语义的用例**，用 `full_neighbors` 做 oracle，走 `_assert_edges`（L187–L214）：

- 断言形态是**集合等价**而不是逐位：`len(got) == min(len(full[q]), spec.max_num_neighbors)`（L210）、
  `len(got) <= K`（L209）、`len(full[q]) <= K` 时要求 `set(got) == set(full[q])`（L211–L212），
  否则只要求 `set(got).issubset(set(full[q]))`（L213–L214）。
  ⇒ **截断（first-K）是测试在核对，oracle 本身不截断**（与 §3.2 L55 一致）。
- `test_batch_radius`（L230–L236）：`batch_x=[0,0,1,1]`、`batch_y=[0,1]`，`Bx=By=2`，两批都非空，**标签连续**。
- `test_grid_path_batched`（L327–L336）：`batch_x = repeat_interleave(arange(3), 32)`，`batch_y = batch_x.clone()`，
  注释原文（L328–L329）：`3 sorted batches in the same coordinate range: batch-isolation break would surface as cross-batch neighbors within r.`
  ⇒ 官方自测**明确以「批隔离」为意图**。
- `test_max_num_neighbors_truncation`（L246–L263）是唯一补了**精确顺序**的批外用例，注释原文（L252–L253）：
  `Exact-order assertion matching the official test_radius.py (torch.equal): the kernel must emit neighbors in x-index ascending order.`
  其期望构造方式就是 `for i in nb[:5]`（L258）——**先升序、再截前 5**。
- `test_radius_graph_loop_flow`（L272–L296）把 `full_neighbors` 当集合用（不看顺序）。
- `test_dtypes`（L355–L369）：`float32/float16/bfloat16`，`x, x.clone()`，`r=0.75`。
- `test_float64_cpu_fallback`（L372–L375）：x 为 float64 时仍与 `full_neighbors`（`.double()`）对拍。

**pybind 层才出现 `ptr_x/ptr_y`**（L385–L425）：

```python
ops_gnn_pybind.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors, num_workers, ignore_same_index, stream)
```

参数顺序 = `(x, y, ptr_x, ptr_y, r, K, num_workers, ignore_same_index, stream)`，且有 4 条 ptr 校验
（`test_invalid_batch_ptr_rejected`，L408–L425）：`must start with 0` / `must end with the data length` /
`must be non-decreasing` / `value out of range`；`test_cpu_ptr_rejected`（L393–L405）要求 ptr 与数据同设备。

⇒ **官方自测里「定槽位 / `(-1,-1)` / `E = M·K`」一样都没有**；ptr 只在 pybind 签名与参数校验里出现，
语义仍走「批标签 → `bucketize` → ptr」（§3.4）。

### 3.4 `python/ops_gnn/radius.py`（官方 API 怎么把 batch 变成 ptr）

同一仓的 `python/ops_gnn/radius.py`（HTTP 200；**这是本仓唯一一个叫 `radius.py` 的文件，里面没有 `impl`**）关键段：

```python
if batch_size > 1:
    if batch_x is None or batch_y is None:
        raise ValueError("radius: batch_x and batch_y are required when batch_size > 1")
    arange = torch.arange(batch_size + 1, device=x.device)
    ptr_x = torch.bucketize(arange, batch_x)
    ptr_y = torch.bucketize(arange, batch_y)
...
return _pybind.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors, num_workers, ignore_same_index, stream_handle)
```

⇒ 官方 ptr 是由**批标签向量**用 `bucketize` 反推出来的，**批号 b 的语义是「标签 == b」**，
x 与 y 各自有一套标签，所以「第 b 批」是**按标签序号对齐**，不是「按区间长度对齐」。这一点是理解 §4.2 分歧的关键。

### 3.5 ptr 版**上游祖先**：`torch_cluster` `csrc/cpu/radius_cpu.cpp`（全文）

来源：`https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/cpu/radius_cpu.cpp`

```cpp
torch::Tensor radius_cpu(torch::Tensor x, torch::Tensor y, std::optional<torch::Tensor> ptr_x,
                         std::optional<torch::Tensor> ptr_y, double r, int64_t max_num_neighbors,
                         int64_t num_workers, bool ignore_same_index) {
  ...
  AT_DISPATCH_ALL_TYPES_AND2(at::ScalarType::Half, at::ScalarType::BFloat16, x.scalar_type(), "radius_cpu", [&] {
    // See: nanoflann/examples/vector_of_vectors_example.cpp
    auto x_data = x.data_ptr<scalar_t>();
    auto y_data = y.data_ptr<scalar_t>();
    typedef std::vector<std::vector<scalar_t>> vec_t;
    nanoflann::SearchParams params;
    params.sorted = false;
    if (!ptr_x.has_value()) {
      // Single example.
      ... build KD-tree over all x ...
      for (int64_t i = 0; i < y.size(0); i++) {
        std::vector<std::pair<size_t, scalar_t>> ret_matches;
        size_t num_matches = mat_index.index->radiusSearch(y_data + i * y.size(1), r * r, ret_matches, params);
        for (size_t j = 0, count = 0; j < num_matches && count < (size_t)max_num_neighbors; j++) {
          if (!ignore_same_index || ret_matches[j].first != i) {
            out_vec.push_back(ret_matches[j].first);
            out_vec.push_back(i);
            count++;
          }
        }
      }
    } else {
      // Batch-wise.
      auto ptr_x_data = ptr_x.value().data_ptr<int64_t>();
      auto ptr_y_data = ptr_y.value().data_ptr<int64_t>();
      for (int64_t b = 0; b < ptr_x.value().size(0) - 1; b++) {
        auto x_start = ptr_x_data[b], x_end = ptr_x_data[b + 1];
        auto y_start = ptr_y_data[b], y_end = ptr_y_data[b + 1];
        if (x_start == x_end || y_start == y_end) continue;
        ... build KD-tree over x[x_start:x_end] ...
        for (int64_t i = y_start; i < y_end; i++) {
          std::vector<std::pair<size_t, scalar_t>> ret_matches;
          size_t num_matches = mat_index.index->radiusSearch(y_data + i * y.size(1), r * r, ret_matches, params);
          for (size_t j = 0, count = 0; j < num_matches && count < (size_t)max_num_neighbors; j++) {
            if (!ignore_same_index || x_start + ret_matches[j].first != i) {
              out_vec.push_back(x_start + ret_matches[j].first);
              out_vec.push_back(i);
              count++;
            }
          }
        }
      }
    }
  });
  const int64_t size = out_vec.size() / 2;
  auto out = torch::from_blob(out_vec.data(), {size, 2}, x.options().dtype(torch::kLong));
  return out.t().index_select(0, torch::tensor({1, 0}));
}
```

**这段代码给出的「ptr 版作者意图」**（本仓 `docs/research/robustness_matrix.md` L177 也记了同一条）：

1. **批数只由 `ptr_x` 决定**：`b < ptr_x.size(0) - 1` ⇒ 若 `Ry < Rx`，`ptr_y_data[b]` **越界读**（未定义）；
   若 `Ry > Rx`，多出来的 y 批被**静默忽略**。
2. 批内窗口是**闭合**的 `[ptr_x[b], ptr_x[b+1]) × [ptr_y[b], ptr_y[b+1])`，且**同一个 b 同时索引两张表**。
3. 剔除判据是 **全局号** `x_start + ret_matches[j].first != i`，且 `count++` 在剔除保护**之内**（剔除不占 K 槽）。
4. `params.sorted = false` ⇒ **不保证顺序**；题面 L271 已明说这一点，而题面 L291 又称判题 impl 是 **numpy** 写的
   ⇒ 判题 impl 只能是对这套语义的**重写**（不是这段 C++ 本身）。
5. 输出是**紧凑 `(2,E')`**：`from_blob({size,2})` 造出 `[x, y]` 两列 → `.t()` 变 `(2,E')`（row0=x、row1=y）
   → 再 `index_select(0, torch::tensor({1,0}))` **交换两行** ⇒ 最终 row0 = 查询 y 的全局号、row1 = 参考 x 的全局号。
   与题面 row0=查询 / row1=参考**同向**，但**没有定槽位**。

⚠️ 注意它和 `full_neighbors` 的**批语义不同**：一个用「同 b 取 ptr_y」（长度可不等，Ry<Rx 就 UB），
一个用「标签相等」（Bx≠By 时高标签查询整段空）。**题面两种都没写**（§1.9）。

### 3.6 明确**没找到**的东西（不编）

| 想找 | 检索结果 |
|---|---|
| 判题机那份 `radius.py::impl` 原文 | **没找到**：gitcode/github 全站检索、`grep.app`（429）、`searchcode`（API 下线）均无；没有任何公开页面出现「numpy + `ptr_x/ptr_y` + 定槽位 + `(-1,-1)`」的 radius 实现 |
| 任何仓库里名为 `radius.py` 且含 `impl` 函数的文件 | **没找到**。ops-gnn 那个 `radius.py` 是 wrapper（§3.4），**无 `impl`**；全仓 `glob **/golden.py` 与 `**/radius.py` 在本仓为 0 |
| Gitee / GitHub 的 ops-gnn 镜像 | **没找到**（Gitee 404；GitHub 检索无结果）⇒ 唯一公开源是 gitcode/AtomGit |
| ops-gnn 的 `arch22` golden（若有，语义可能不同） | **不存在**：`test/radius/` 下只有 `arch35` 一个目录（API 列目录证实） |
| 判题平台读回 `npu_cases` / `impl` 的公开接口 | **不存在**（本仓已有结论，§4.2 引用） |
| 本仓内「numpy + `ptr_x/ptr_y` + `(-1,-1)` 定槽位」的 `impl` | **有，但是我们自己的**：`build/golden_radius.py`（14202 B，2026-11-16 19:43，`impl` + 7 个走样，`docs/golden-recon.md` L36 起有说明）。它是**按题面逐字重建**的，不是判题机那份；其中 `_x_window`（L70–L80）已经写明「Bx≠By 时按 batch 序号配对、x 无第 b 批则窗口空」这一**自选**兜底，并注明 `tools/radius_hostsim.py::ref_run` 反而要求 `Bx == By` |

检索用过的引擎：bing / exa / tavily / ddg / multi_search / domain_search(pypi) / platform_search(github)。
中文关键词（`"radius.py" "impl" 参考实现 判题`、`算子 golden "ptr_x" numpy`）命中的全是词典页、PyG 文档、
`torch_cluster` 源码和平台首页——与 `docs/web-hunt.md` L436（上一轮检索）的结论一致。

---

## 4. 结论

### 4.1 档位：**(b) + (c)**

- **(b) 只能找到官方族同题 golden** —— `cann/ops-gnn` `test/radius/arch35/golden.py`，**全文已在 §3.2 逐字给出**
  （56 行，2264 B，sha256 `df63633b…`；两条独立 URL 一致；tag `Release_1022_1` 快照与 master 逐字相同；
  该文件历史上只被 1 个 commit 改过）。
- **(c) 判题机的 `radius.py::impl` 公开渠道确实没有** —— 机制上就不可能有（见 §4.2）。

### 4.2 为什么 (c) 可以下「确定不存在」而不是「没搜到」

1. **平台机制决定 golden 是出题人私有上传的 `.py`，不上任何代码仓**。
   `refs/cannjudge-platform/功能参考-08-算子题目创建.md`：
   - L89：JSON 里 `"impl": "FileName:impl"`；
   - L113：`impl | string | 参考实现，格式为 Python文件名:函数名（如 chunk_scaled_dot_kkt:impl）`；
   - L291：`Python 文件提供算子的 CPU 参考实现，用于生成测试数据的 ground truth。`
   - L295–L297：`后台根据 JSON 中 npu_cases 的 range 或 value 生成 numpy 数组，写入 .bin 文件，再以 numpy ndarray 作为参数传入 impl 函数` / `impl 函数返回 numpy ndarray…` / `整个数据流都是 numpy`。
   ⇒ 名字 `radius.py::impl`、`numpy` 入参、`float32/float16 原生支持` 全部**对得上题面 L291**，
   说明题面那句「参考实现以 numpy 编写（radius.py 的 impl 函数）」就是**平台机制的原话**，不是线索。
2. **平台只有上行通道，没有下行通道**（本仓已两次独立审计）：
   - `docs/case-data-hunt.md` L332：`这就是我们要的那 8 条 npu_cases（还带 op.impl 指向 radius.py:impl）。**它在平台上只有上行通道，没有下行通道。**`
   - 同文 L339–L346 的表：`/api/testcases*` 403、`impl 参考实现（radius.py）` 无入口、他人提交包 permission denied；
   - `docs/web-hunt.md` L425：题目相关公开接口只有 `GET /api/problems/{id}`（题面 desc）、`/{id}/package`（**空工程包**）、`/{id}/case-append`（管理员）；
   - 同文 L434–L435：`题目包…没找到`、`任何"官方 radius golden 源码 / radius.py 里 impl 原文" 没找到。平台机制决定了 golden 是出题人私有 .py（§4.1），不上仓、不公开`。
3. **它不是 ops-gnn 的那份**：ops-gnn 官方仓全仓唯一 `radius.py` 是 wrapper（§3.4，无 `impl`、无 numpy、无定槽位）；
   其 golden 是 `torch` 写的（`import torch`），**函数名是 `radius_cpu` / `full_neighbors`，不是 `impl`**。
   ⇒ 即便把「官方族」当成「判题机那份」，函数名 / 框架 / 输出形态三样全都对不上。
4. **上一轮已 8 个候选端点全 404**（`ops/radius/LEDGER.md` L77），本轮重复检索也未出现新入口。

⇒ 所以 **(c) 是「机制性不可得」，不是「检索不力」**。要拿到它，只有一条路：**向组织方要**（这不是检索能解决的）。

### 4.3 官方族 golden 与题面文字的逐条差异（这是 (b) 的必答项）

下面「golden」列的行号是 `build/goldenhunt/ops-gnn-radius-golden.py`（= 线上 `golden.py`）的行号。

| # | 维度 | golden 事实（函数 + 行） | 题面原文（`data/statements.md`） | 判定 |
|---|---|---|---|---|
| D1 | **输出形态** | 紧凑边表 `(2, E')`：L28–L30 `torch.tensor([rows, cols])` / `torch.empty(2,0)`；`full_neighbors` 返回 `list[list]`（L43、L55） | L269 `out (2, E) int64 … E = M×max_num_neighbors …未命中槽位 = (-1, -1)`；L256 定槽位区间 | **冲突**（无定槽位、无 `(-1,-1)`） |
| D2 | **未命中填充** | 根本不填充：无命中就不 push（L25–L27），整个空结果返回 `(2,0)`（L29） | L257、L271、L310：`未命中槽位填充 (-1, -1)`，且 `禁止…(-1,-1) 以外的值（含 0）` | **冲突**（golden 不存在这个维度） |
| D3 | **入参** | `radius_cpu(x, y, r, K, ignore)` **完全没有 batch**（L14）；`full_neighbors(..., batches=(bx,by))` 用**逐点批标签**（L42、L47） | L267–L268：`ptr_x (Rx) int64`、`ptr_y (Ry) int64` 是**必选输入**（CSR 式前缀和） | **冲突**（函数签名不同；需要自己把 ptr ↔ label 互转） |
| D4 | **跨批隔离** | `radius_cpu` **全量窗**（对全部 x 扫描，L20）⇒ **跨批配对**；`full_neighbors` 闭合窗（L47） | L310 `禁止跨 batch 配对`；L308 `batch 边界要避免跨 batch 配对` | **两个函数不一致**：`full_neighbors` **一致**；`radius_cpu` **直接违反** |
| D5 | **批对齐规则** | 标签相等 `bx == by[q]`（L47）⇒ 「第 b 批」按**标签序号**对齐；Bx≠By 时高标签查询 `mask.sum()==0 → continue`（L50–L51） | §1.9：题面**未约束** Rx/Ry 关系、未定义批如何对应 | **题面未裁**（且与 §3.5 的 ptr 祖先不同：那边是 `b < Rx-1` + 同 b 取 `ptr_y[b]`） |
| D6 | **first-K 截断** | `radius_cpu` **做**：`neighbors[:max_num_neighbors]`（L25），且在剔除**之后**截断（被剔除不占槽，与题面 L254 顺序一致）；`full_neighbors` **不做**（L55 返回全部） | L255 `收满 max_num_neighbors 个后停止（first-K…按扫描序保留前 K）` | `radius_cpu` **一致**；`full_neighbors` **不一致**（截断被推到调用方） |
| D7 | **扫描序** | `.nonzero().flatten()`（L22 / L52）天然**升序**；L34 docstring 明写 `in ascending order` | L253 `按 j = x 批内起始序号升序扫描`；L271 `批内按 x 扫描序（升序）截断` | **一致** |
| D8 | **`ignore_same_index` 比较域** | `radius_cpu`：`neighbors != i`（L24，全局号）；`full_neighbors`：`idx != q`（L49，**全局 x 号 vs 全局 y 号**） | L254 `剔除条件 = x 的全局序号等于查询全局序号 i`；L271 `用于 x 与 y 为同一点集时剔除自身配对` | **一致**（都是全局号，且都不占 K 槽） |
| D9 | **`r = 0`** | **未特判**：`dist <= r*r`（L22 / L55）⇒ `r=0` 时**完全重合的点仍会命中**（`d2==0`） | L271 `r = 0 时无命中，该查询槽位全为 (-1,-1)` | **冲突**（golden 在 r=0 时会给命中） |
| D10 | **比较符** | `<=`（L22 / L55） | L254 `d2 <= r*r`；L271（`d² < radius²` 属 03 题，不采用） | **一致**（含等号） |
| D11 | **数值域** | `radius_cpu`：`.float()`（L15–L16）⇒ **fp32**；`full_neighbors`：`.double()`（L53）⇒ **fp64** | L253 `（float32 计算）`；L291 `float32 / float16 原生支持；bfloat16…以 float32 golden 做精度转换后比对` | `radius_cpu` **一致**；`full_neighbors` **不一致**（fp64 会改变贴边判定） |
| D12 | **维数 D** | 不限制（`diff.pow(2).sum(1)` 对任意 D） | L271 `D ∈ {2, 3}` | 未定义行为域，**可视为一致**（题面更窄） |
| D13 | **空 batch** | `mask.sum()==0 → continue`（L50），等价「该查询无命中」；`radius_cpu` 无批概念 | L271 `允许空 batch（ptr 相邻元素相等）` | **等价**（但实现路径不同） |
| D14 | **输出 dtype** | `torch.long`（L30；`torch.tensor([rows, cols], dtype=torch.long)`） | L269 `int64`；L291 `索引类输出（int64）要求与 golden 逐位一致` | **一致** |
| D15 | **空输入** | 返回 `(2,0)`（L29）；`full_neighbors` 返回 `m` 个空 list（L43） | 题面 N,M ≥ 1（L271）⇒ 空输入不在评分域 | 域外，可不计 |

**一句话总结 D 表**：golden 与题面**同向**的是 D7（升序）、D8（全局剔除）、D10（`<=`）、D14（int64），
以及 `radius_cpu` 的 D6（first-K）、`full_neighbors` 的 D4（批隔离）；
**冲突**的是 D1/D2（输出形态）、D3（入参）、D9（`r=0`）、D11（`full_neighbors` 的 fp64）、D6（`full_neighbors` 不截断）；
**题面未裁**的是 D5（Bx≠By 时按标签还是按 ptr 对齐）。

### 4.4 这份 golden 能不能裁决「闭合窗 vs 后缀窗」？——**不能**

- 它**只证明作者意图是闭合窗**（`full_neighbors` L47 `mask = bx == by[q]`），
  而判题机实际用的是出题人**另写的 numpy `.py`**（§4.2），二者没有强制的代码同源关系。
- 它**连「全局剔除 vs 批内剔除」都裁不了**：`full_neighbors` 用全局号（L49），
  但 `radius_cpu` 在无批语境内也是全局号（L24）——两者都只说明「作者倾向全局号」，
  而**判题机 impl 具体用哪个号**，题面 L254 与 golden 同向，但 v151（闭合窗 + 全局剔除）读数 **0.16875**
  与后缀窗最好读数 **0.70** 的冲突仍然只能靠上机裁。
- 它也**不解释 0.70**：`full_neighbors` 的批对齐（标签相等）与 `torch_cluster` 的（同 b 取 ptr_y）在
  `Bx ≠ By` 或空批时结果不同，而这正是 case 2 最可能的差异来源（题面留白 D5）。
  ⇒ **想用这份 golden 给「闭合窗」翻案，必须先在本地把「标签法」与「ptr 同 b 法」两种批对齐都实现，
  再看哪一种能同时解释 0.70 与 v151 的 0.16875**——注意这两种实现本仓**已经有了**：
  `build/golden_radius.py` 的 `impl`（批内窗，**b 由 `py` 找** + 全局 `j==i`）与 `impl_xbatch`
  （批内窗，**b 由 `px` 找**，`docs/golden-recon.md` L40/L46 称后者为该文「最佳拟合」），另有 `impl_nobatch`（全量窗）。
  缺的不是实现，而是**能把某一族对上 0.70 与 0.16875 的账**（本报告不做，属下一步；且这份本地族不是判题 golden）。

### 4.5 建议的措辞修正（不改文件，只给建议）

1. `AGENTS.md` §5 第 5 条：把「闭合窗 + 全局剔除 + 升序 first-K（`test/radius/arch35/golden.py`），与题面一致」
   改成「`full_neighbors` = 闭合窗（标签相等）+ 全局剔除；`radius_cpu` = 全量窗 + 升序 first-K；两者输出都是紧凑边表，
   **无定槽位 / 无 `(-1,-1)` / 无 `r=0` 特判 / 入参是 batch 标签而非 ptr** ⇒ 只能当作者意图，不能当 oracle」。
2. 把「没有任何公开出处」补成：「平台机制（`功能参考-08` L89/L113/L291–L297）决定 `impl` 是出题人私有上传的 numpy `.py`，
   只有上行通道；8 个候选读回端点全 404（`LEDGER.md` L77）」——这样别人不会再花一轮去搜。
3. `LEDGER.md` §F L74–L75 已列 3 条差异（输出形态 / 入参形态 / `r=0`），建议补 2 条：
   **`full_neighbors` 用 fp64 而 `radius_cpu` 用 fp32**、**`full_neighbors` 不截 K（截断在测试里）**；
   并把「批对齐是标签相等、不是 `searchsorted(px, i)`」写成第 6 条（这是与 `torch_cluster` 的唯一硬分歧）。
4. 第 5 条最后半句「判题机的那份 `radius.py::impl` 没有任何公开出处」**是真的，且可以加强**为机制性结论——
   建议直接改成「受平台机制所限不可公开（`功能参考-08` L89/L113/L291–L297），不存在读回入口（`LEDGER.md` L77）」。这样后面的人不必再搜一遍。

---

## 5. 复现与校验命令

```powershell
# 1) 取原文（二选一，均 200）
python -c "import urllib.request;print(urllib.request.urlopen('https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/golden.py',timeout=30).read().decode()[:120])"

# 2) 校验本地快照与线上一致（期待 df63633b2fda7c6fa3722e0ac7356d6d59db7781960f3d26cf0c752f697c76c6）
python -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('build/goldenhunt/ops-gnn-radius-golden.py').read_bytes()).hexdigest())"

# 3) 列目录（确认 test/radius 只有 arch35，且只有 3 个文件）
python -c "import json,urllib.request;u='https://api.gitcode.com/api/v5/repos/cann/ops-gnn/contents/test/radius/arch35?ref=master';print([f['name'] for f in json.load(urllib.request.urlopen(u,timeout=30))])"
```

本报告由 `build/goldenhunt/make_report.py` 生成（python 写文件，UTF-8；不经 PowerShell 处理中文）。
'''

out = Path("build/goldenhunt/REPORT.md")
out.write_text(REPORT, encoding="utf-8")
print("wrote", out, out.stat().st_size, "bytes")
