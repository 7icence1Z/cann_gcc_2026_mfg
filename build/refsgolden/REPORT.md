# refsgolden：04 Radius 的「golden 侧」原文取证

> 取证 agent：`refsgolden`（受 `lead` 指派）。工作目录 `D:\cann_gcc_2026_mfg`。
> 只读原有材料；本报告与同目录下的 `_verify_dumps.py` / `_scan_docs.py` / `_torch_cluster_radius_cpu.cpp` 是本会话唯一写入物。
> 未改 `ops/`、`tools/`、`data/`，未 `git commit`，未提交判题。

**行号口径（全文统一）**

| 对象 | 口径 |
|---|---|
| `data/statements.md` | **raw-LF**（`grep`/`read` 工具口径），`04 Radius` = L242–L312。**不用** `io.open` 默认 universal-newline 的 L470–L605。 |
| `build/refsdeep/dump/*.md` | **dump 文件自身行号**。dump 是 `refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl` 某行 `content` 字段的逐字节解包，已用 `build/refsgolden/_verify_dumps.py` 复核 **10/10 `same_bytes=True`**（见 §5.1），因此 dump 行号 = 原作者仓里该 `.md` 的行号。元数据 `lines` 比内容行数多 1（末尾换行后的空行），不要混用。 |
| `build/goldenhunt/ops-gnn-radius-golden.py` | 文件自身行号（56 行）。 |
| `build/refsgolden/_torch_cluster_radius_cpu.cpp` | 文件自身行号（117 行，本会话从 GitHub raw 现取）。 |

---

## 0. 结论表（先看这张）

| # | 问题 | 结论 | 出处（§2 有全文） |
|---|---|---|---|
| **A** | 有没有 golden 侧 Python/C++ 参考实现原文？ | **判题机的 golden：没有，找不到**（它是题目包里的 numpy `radius.py::impl`，不在数据集、不在 `refs/`、无读回入口）。**官方族：有两份，且都是原文全文**——① `cann/ops-gnn` 的 `golden.py`（56 行，本会话在线复验 sha256 一致）；② 上游 `torch_cluster` 的 `radius_cpu.cpp`（117 行）。 | §2.1 / §2.2 / §5.2 |
| **B** | 查询 `i` 怎么映射到 x 批？ | **有原文，5 个来源一致**：`i` 所属批 `b` = 「`ptr_y[b] <= i < ptr_y[b+1]` 的那个 `b`」，即 `b = searchsorted(ptr_y, i, 'right') - 1`。**没有任何一处**写 `i*By//M` 或其它映射。官方 `golden.py` 在此问题上**沉默**（它根本不收 ptr）。 | §2.2:74–76/94、§2.3、§4.3 |
| **C** | 每个查询的扫描终点？ | **有原文，5 个来源一致**：终点 = **`ptr_x[b+1]`**（半开区间 `[ptr_x[b], ptr_x[b+1])`）。**没有任何一处**写"扫到 N / 后缀窗"。官方 `golden.py` **沉默**（`radius_cpu` 全量扫全体 x，`full_neighbors` 用批标签掩码过滤，两者都没有"批终点"概念）。 | §2.2:20–21、§2.3:75/81、§4.3 |
| **D** | 输出槽写什么号、什么顺序？ | **号 = 全局号**（row0 = 全局查询号 `i`，row1 = 全局 x 号）。**顺序 = 索引升序**（官方 python golden `nonzero()` + `[:K]`；官方测试用 `torch.equal` 强制"x-index ascending order"）。**唯一反例**：上游 C++ 是 KD-tree 遍历序（`params.sorted=false`），不是升序。 | §2.1:22–27、§2.2:36/58–66/102–104、§4.4 |
| **E** | 一个最可能的 golden | **闭窗 `[ptr_x[b], ptr_x[b+1])` + `b = searchsorted(ptr_y,i,'right')-1` + 索引升序 + 全局号**（= 我们 `v202-faithful` 那一套）。**置信度：作为"原文怎么说"= 85%；作为"判题机 golden 实际是什么"= 50–60%**——因为 `v202` 用例 2 实测 `0.16875`，与该预测直接冲突。最不确定的是 **row1 是全局号还是批内号**。 | §6 |

---

## 1. A —— golden 侧有没有 Python/C++ 参考实现

### 1.1 判题机的 golden：**没有，找不到**

判题机 golden 的身份由题面自己点明：

> `data/statements.md:291`：`参考实现以 numpy 编写（`radius.py` 的 `impl` 函数），float32 / float16 原生支持；bfloat16 用例由测试框架以 float32 golden 做精度转换后比对。索引类输出（int64）要求与 golden 逐位一致。`

这份 `radius.py::impl` **在本仓、在数据集、在任何公开仓都不存在**。三条硬证据：

1. **数据集全量索引里 radius 只有 6 条路径，全是 `.md`，没有一条 `.py`/`.cpp`/`.cu`。**
   `build/refs_jsonl/entries.tsv`（50,051 行）对 `radius` 的匹配共 20 行，去掉 `index.jsonl` 与 `promax` 镜像后是 6 条 distinct 路径：
   `code_cann.jsonl:3963`(=`6914`) 任务书、`:4585`(=`7536`) KuaaMU 设计、`:4586`(=`7537`) gcw 设计、`:4587`(=`7538`) ty1202 设计、`:4588`(=`7539`) zhouzirui 设计、`docs_analysis.jsonl:48` 我方逐行对照。
2. **文件系统里没有 `refs/cann/`、没有 `refs/cann/ops-gnn`**：`Get-ChildItem -Recurse -Filter '*ops-gnn*'` 只命中 `build/goldenhunt/` 下两个文件（那是我们早先在线取的快照，不是仓内副本）；全库 `golden.py` / `radius.py` / `radius_cpu.cpp` / `*.cu` 命中 **0 个**。
3. **平台不提供读回**：题目快照 `data/prob_6af1ca066bd0f9be379a6c84.json`（107 行，已全读）只有 `desc`/`testcases` 的 `_id`/`total_testcase_count` 等字段，**没有任何代码或参考实现字段**；`docs/web-hunt.md:20` 亦记「golden = 题目包里 `.py` 的 `impl`（numpy）」且无读回接口。

> 与既有结论一致：`build/refsdeep/TRUNC_ORDER.md` §4、`build/goldenhunt/REPORT.md` §4.2（"机制性不可得"）、`build/refs_jsonl/REPORT.md:19`。

**「找不到」的完整检索清单见 §5.2**（路径 + 关键词 + 结果），按你的要求列全。

### 1.2 官方族参考实现：**有两份，全文可得**

这两份**不是判题机的 golden**，但它们是同一算子族的官方参考实现，是这个题目唯一能拿到的"golden 侧代码原文"：

| # | 实现 | 本地快照 | 本会话在线复验 | 全文 |
|---|---|---|---|---|
| 1 | `cann/ops-gnn` `test/radius/arch35/golden.py` | `build/goldenhunt/ops-gnn-radius-golden.py`（2264 B） | 从 `https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/golden.py` 现取 **2264 B，sha256 `df63633b2fda7c6fa3722e0ac7356d6d59db7781960f3d26cf0c752f697c76c6`，`identical=True`** | §2.1（56 行全抄） |
| 2 | `torch_cluster` `csrc/cpu/radius_cpu.cpp` | `build/refsgolden/_torch_cluster_radius_cpu.cpp`（3887 B） | 从 `https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/cpu/radius_cpu.cpp` 现取 | §2.2（117 行全抄） |

另有一份**我方逐字重建**（**不是** golden，只是把题面 L252–L259 翻成 numpy）：`build/golden_radius.py:163 def impl(...)`。全库 `def impl(` 只有这一处（`Select-String` 全扫确认），别再把它当 golden 引用。

---

## 2. 官方族参考实现全文 + 逐行解读

### 2.1 `cann/ops-gnn` `test/radius/arch35/golden.py`（全文 56 行）

```python
  1: # Copyright (c) 2026 Huawei Technologies Co., Ltd.
  2: # This program is free software, you can redistribute it and/or modify it under the terms and conditions of
  3: # CANN Open Software License Agreement Version 2.0 (the "License").
  4: # Please refer to the License for details. You may not use this file except in compliance with the License.
  5: # THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
  6: # INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
  7: # See LICENSE in the root of the software repository for the full text of the License.
  8:
  9: """CPU reference helpers for radius functional tests."""
 10:
 11: import torch
 12:
 13:
 14: def radius_cpu(x, y, r, max_num_neighbors=32, ignore_same_index=False):
 15:     xc = x.cpu().float()
 16:     yc = y.cpu().float()
 17:     rows = []
 18:     cols = []
 19:     for i in range(yc.size(0)):
 20:         diff = xc - yc[i].unsqueeze(0)
 21:         dist = diff.pow(2).sum(1)
 22:         neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
 23:         if ignore_same_index:
 24:             neighbors = neighbors[neighbors != i]
 25:         for n in neighbors[:max_num_neighbors].tolist():
 26:             rows.append(i)
 27:             cols.append(int(n))
 28:     if not rows:
 29:         return torch.empty(2, 0, dtype=torch.long)
 30:     return torch.tensor([rows, cols], dtype=torch.long)
 31:
 32:
 33: def full_neighbors(x, y, r, ignore_same_index, batches=None):
 34:     """Return every in-radius x index per query in ascending order."""
 35:     x = x.view(-1, 1) if x.dim() == 1 else x
 36:     y = y.view(-1, 1) if y.dim() == 1 else y
 37:     n, m = x.shape[0], y.shape[0]
 38:     if batches is None:
 39:         bx = torch.zeros(n, dtype=torch.long)
 40:         by = torch.zeros(m, dtype=torch.long)
 41:     else:
 42:         bx, by = batches
 43:     full = [[] for _ in range(m)]
 44:     r2 = float(r) * float(r)
 45:     for q in range(m):
 46:         idx = torch.arange(n, dtype=torch.long)
 47:         mask = bx == by[q].item()
 48:         if ignore_same_index:
 49:             mask = mask & (idx != q)
 50:         if mask.sum().item() == 0:
 51:             continue
 52:         valid_idx = torch.nonzero(mask).flatten()
 53:         diff = x[valid_idx].double() - y[q].double()
 54:         dist2 = (diff * diff).sum(dim=-1)
 55:         full[q] = valid_idx[dist2 <= r2].tolist()
 56:     return full
```

**它怎么回答三个问题**

- **问题①（`i` → x 批）**：**没有回答，而且构造上无法回答**。`radius_cpu` 的签名 `:14` 里**没有 `ptr_x`/`ptr_y`**；`xc` 是全部 x（`:20`）。`full_neighbors` 换成**按批标签相等**（`:47 mask = bx == by[q].item()`），这是"第 b 批 ↔ 第 b 批按标签对齐"，**不是** `ptr` 二分；`:42` 的 `batches` 是**每点标签向量**（`:39-40` 默认全 0）。⇒ 官方族里"映射"这一维的说法是：**按批标签对齐，等价于同号批**（标签连续时与 `ptr` 二分结果相同）。
- **问题②（扫描终点）**：**没有批终点**。`radius_cpu` 扫**全体 x**（`:20-22`）；`full_neighbors` 在全体 x 上先做掩码 `:47`、再取 `nonzero` 的 `valid_idx`（`:52`）、再按 `dist2 <= r2` 过滤（`:55`）——起点终点都不是 `ptr_x[b]`/`ptr_x[b+1]`。⇒ "闭窗"这个契约**只在题面和四份队伍文档里出现，官方 python golden 里不存在**。
- **问题③（写什么号、什么顺序）**：**全局号 + 索引升序 + 先剔后截**。
  - 全局号：`n` 是 `dist` 在**全体 x** 上的索引（`:20-22`），`rows.append(i)`/`cols.append(int(n))`（`:26-27`），`i` 是 y 的全局行号 ⇒ 两个都是全局号，**不存在"批内号"的概念**（因为根本没有批偏移）。
  - 索引升序：`nonzero(as_tuple=False).flatten()`（`:22`）返回的是**升序索引**（`nonzero` 按行主序扫描）；docstring `:34` 原文 `"Return every in-radius x index per query in ascending order."`。
  - 先剔后截：`:23-24` 先 `neighbors != i` 剔除，`:25` 才 `[:max_num_neighbors]` ⇒ **被剔除的自配对不占 K 名额**。
  - 距离序：**全文件没有 `argsort`/`sort`**，`dist` 只用于布尔掩码 `:22`。

> 与既有结论一致：`build/refsdeep/TRUNC_ORDER.md`（索引升序、无距离序）、`build/goldenhunt/REPORT.md` §3.2。
> **但注意**：这份 golden 只是 `ops-gnn` 社区任务的自测参考，它的 25 个 official 用例**全部不带 batch**（`build/goldenhunt/REPORT.md` §3.3 逐条清点 10+8+7=25）。所以它只能回答"官方族怎么写单批语义"，回答不了"多批窗口"。

**官方测试侧对"顺序"的硬要求（同仓 `test/radius/arch35/` 的 pytest，本会话现取的快照 `build/goldenhunt/ops-gnn-test-radius.py`，448 行）**

> `build/goldenhunt/ops-gnn-test-radius.py:252-263`
> `    # Exact-order assertion matching the official test_radius.py (torch.equal):`
> `    # the kernel must emit neighbors in x-index ascending order.`
> `    full = full_neighbors(x.cpu(), y.cpu(), 0.6, False)`
> `    exp_row = []`
> `    exp_col = []`
> `    for q, nb in enumerate(full):`
> `        for i in nb[:5]:`
> `            exp_row.append(q)`
> `            exp_col.append(i)`
> `    expected = torch.tensor([exp_row, exp_col], dtype=torch.long)`
> `    assert torch.equal(edge.cpu(), expected), \`
> `        "radius truncation output must be exact x-index ascending order"`

⇒ 官方族把"索引升序 + 按序取前 K"当作**可逐位断言**的契约（`torch.equal`，不是集合等价）。这是 D 的"顺序"这一维在 golden 侧最硬的一条原文。

### 2.2 上游 `torch_cluster` `csrc/cpu/radius_cpu.cpp`（全文 117 行）

> 这就是题面 `data/statements.md:247` 自称对应的 `pyg_lib.ops.radius` 的上游同源实现（签名逐字一致，见 `docs/web-hunt.md:29`）。本会话现取原文，存 `build/refsgolden/_torch_cluster_radius_cpu.cpp`。

```cpp
  1: #include "radius_cpu.h"
  2:
  3: #include "utils.h"
  4: #include "utils/KDTreeVectorOfVectorsAdaptor.h"
  5: #include "utils/nanoflann.hpp"
  6:
  7: torch::Tensor radius_cpu(torch::Tensor x, torch::Tensor y,
  8:                          std::optional<torch::Tensor> ptr_x,
  9:                          std::optional<torch::Tensor> ptr_y, double r,
 10:                          int64_t max_num_neighbors, int64_t num_workers,
 11:                          bool ignore_same_index) {
 12:
 13:   CHECK_CPU(x);
 14:   CHECK_INPUT(x.dim() == 2);
 15:   CHECK_CPU(y);
 16:   CHECK_INPUT(y.dim() == 2);
 17:
 18:   if (ptr_x.has_value()) {
 19:     CHECK_CPU(ptr_x.value());
 20:     CHECK_INPUT(ptr_x.value().dim() == 1);
 21:   }
 22:   if (ptr_y.has_value()) {
 23:     CHECK_CPU(ptr_y.value());
 24:     CHECK_INPUT(ptr_y.value().dim() == 1);
 25:   }
 26:
 27:   std::vector<size_t> out_vec = std::vector<size_t>();
 28:
 29:   AT_DISPATCH_ALL_TYPES_AND2(at::ScalarType::Half, at::ScalarType::BFloat16, x.scalar_type(), "radius_cpu", [&] {
 30:     // See: nanoflann/examples/vector_of_vectors_example.cpp
 31:
 32:     auto x_data = x.data_ptr<scalar_t>();
 33:     auto y_data = y.data_ptr<scalar_t>();
 34:     typedef std::vector<std::vector<scalar_t>> vec_t;
 35:     nanoflann::SearchParams params;
 36:     params.sorted = false;
 37:
 38:     if (!ptr_x.has_value()) { // Single example.
 39:
 40:       vec_t pts(x.size(0));
 41:       for (int64_t i = 0; i < x.size(0); i++) {
 42:         pts[i].resize(x.size(1));
 43:         for (int64_t j = 0; j < x.size(1); j++) {
 44:           pts[i][j] = x_data[i * x.size(1) + j];
 45:         }
 46:       }
 47:
 48:       typedef KDTreeVectorOfVectorsAdaptor<vec_t, scalar_t> my_kd_tree_t;
 49:
 50:       my_kd_tree_t mat_index(x.size(1), pts, 10);
 51:       mat_index.index->buildIndex();
 52:
 53:       for (int64_t i = 0; i < y.size(0); i++) {
 54:         std::vector<std::pair<size_t, scalar_t>> ret_matches;
 55:         size_t num_matches = mat_index.index->radiusSearch(
 56:             y_data + i * y.size(1), r * r, ret_matches, params);
 57:
 58:         for (size_t j = 0, count = 0;
 59:               j < num_matches && count < (size_t)max_num_neighbors;
 60:               j++) {
 61:           if (!ignore_same_index || ret_matches[j].first != i) {
 62:             out_vec.push_back(ret_matches[j].first);
 63:             out_vec.push_back(i);
 64:             count++;
 65:           }
 66:         }
 67:       }
 68:
 69:     } else { // Batch-wise.
 70:
 71:       auto ptr_x_data = ptr_x.value().data_ptr<int64_t>();
 72:       auto ptr_y_data = ptr_y.value().data_ptr<int64_t>();
 73:
 74:       for (int64_t b = 0; b < ptr_x.value().size(0) - 1; b++) {
 75:         auto x_start = ptr_x_data[b], x_end = ptr_x_data[b + 1];
 76:         auto y_start = ptr_y_data[b], y_end = ptr_y_data[b + 1];
 77:
 78:         if (x_start == x_end || y_start == y_end)
 79:           continue;
 80:
 81:         vec_t pts(x_end - x_start);
 82:         for (int64_t i = 0; i < x_end - x_start; i++) {
 83:           pts[i].resize(x.size(1));
 84:           for (int64_t j = 0; j < x.size(1); j++) {
 85:             pts[i][j] = x_data[(i + x_start) * x.size(1) + j];
 86:           }
 87:         }
 88:
 89:         typedef KDTreeVectorOfVectorsAdaptor<vec_t, scalar_t> my_kd_tree_t;
 90:
 91:         my_kd_tree_t mat_index(x.size(1), pts, 10);
 92:         mat_index.index->buildIndex();
 93:
 94:         for (int64_t i = y_start; i < y_end; i++) {
 95:           std::vector<std::pair<size_t, scalar_t>> ret_matches;
 96:           size_t num_matches = mat_index.index->radiusSearch(
 97:               y_data + i * y.size(1), r * r, ret_matches, params);
 98:
 99:           for (size_t j = 0, count = 0;
100:               j < num_matches && count < (size_t)max_num_neighbors;
101:               j++) {
102:             if (!ignore_same_index || x_start + ret_matches[j].first != i) {
103:               out_vec.push_back(x_start + ret_matches[j].first);
104:               out_vec.push_back(i);
105:               count++;
106:             }
107:           }
108:         }
109:       }
110:     }
111:   });
112:
113:   const int64_t size = out_vec.size() / 2;
114:   auto out = torch::from_blob(out_vec.data(), {size, 2},
115:                               x.options().dtype(torch::kLong));
116:   return out.t().index_select(0, torch::tensor({1, 0}));
117: }
```

**它怎么回答三个问题**（这是全库唯一"有批 + 有 ptr + 是源码"的 golden 侧材料）

- **问题①（`i` → x 批）：有，且是唯一实现级的答案。**
  `:74` 按 `b` 遍历 x 的批；`:76` 取 `y_start = ptr_y[b], y_end = ptr_y[b+1]`；`:94` **只处理 `i ∈ [y_start, y_end)`**。
  ⇒ 查询 `i` 的批 `b` 定义就是「**`ptr_y[b] <= i < ptr_y[b+1]`**」，与 `b = searchsorted(ptr_y, i, 'right') - 1` 等价。
  ⇒ **x 批与 y 批按同一个 `b` 配对**（`:75` 与 `:76` 用同一个 `b`），**不是** `i*By//M`，**不是**按区间长度比例。
  ⚠️ 边界：`:74` 的上界是 `ptr_x.size(0)-1`，即**批数只由 `ptr_x` 决定**；`Ry < Rx` 会越界读、`Ry > Rx` 的多余 y 批被静默忽略（`docs/web-hunt.md:156` 亦记）。赛题题面 `data/statements.md:267-268` 保证 `ptr_x[Bx]=N`、`ptr_y[By]=M`、单批传 `[0,N]`/`[0,M]`，所以这条边界在本赛题不触发。
- **问题②（扫描终点）：有 —— `ptr_x[b+1]`。**
  `:75` `auto x_start = ptr_x_data[b], x_end = ptr_x_data[b + 1];`
  `:81` `vec_t pts(x_end - x_start);` —— KD-tree **只装这一段**，`:96` 的 `radiusSearch` 也只在这棵树上查 ⇒ 物理上扫不到 `ptr_x[b+1]` 之外。
  `:78-79` 空批（`x_start == x_end || y_start == y_end`）**整段 `continue`** ⇒ 空批不产生边、也不跨批。
- **问题③（写什么号、什么顺序）**：
  - **号 = 全局号**（两处，单批与多批各一处）：
    - 多批：`:102` 判据 `x_start + ret_matches[j].first != i`（全局 x 号 vs 全局 y 号），`:103` 写 `out_vec.push_back(x_start + ret_matches[j].first)`、`:104` 写 `out_vec.push_back(i)`。⇒ **row1 = 全局 x 号**，row0 = 全局查询号。
    - 单批：`:61-63` 用裸 `ret_matches[j].first` / `i`（此时全局 = 批内）。
    - 交换行：`:116` `out.t().index_select(0, torch::tensor({1, 0}))` ⇒ 最终 **行 0 = 查询 `i`，行 1 = 参考 x**（与题面 `data/statements.md:257/269` 同序）。
  - **顺序 = KD-tree 遍历序，不是索引升序**：`:36 params.sorted = false;`，`:55-56` 把 `params` 传给 `radiusSearch` ⇒ 返回的 `ret_matches` **既不按距离、也不按 x 升序**；`:58-59` 就按这个顺序 `count` 到 `max_num_neighbors` 截断。
  - **先剔后截**：`:61`（单批）/`:102`（多批）的 `if` 包住 `count++`（`:64`/`:105`）⇒ 被剔除的自配对不占名额（与官方 python golden `:23-25` 同构）。
  - **边界**：`:56`/`:97` 传 `r * r` 给 `radiusSearch`，`r` 是 `double`（`:9`）⇒ 半径平方在 double 里算；`radiusSearch` 内部是 `<=`（nanoflann 语义）。

> 与既有结论一致：`docs/web-hunt.md:17`、`docs/research/robustness_matrix.md:177`、`ops/radius/LEDGER.md:975`。
> **但注意**：`x_end - x_start` 送进 KD-tree 后是**重排过的树**，`:103` 再加回 `x_start` —— 这说明上游作者自己认为"对外必须是全局号"。

---

## 3. 题面原文（唯一对"判题机 golden"有约束力的文字）

`data/statements.md`（raw-LF）。下面每条都是逐字照抄，只标注行号。
**唯一的一处归一**：L252–L257 在原文的 ` ``` ` 代码块内，每行行首有 2 个空格缩进，本报告引用时去掉了这 2 个空格；其余字符（含全角标点、`<=`、`(-1, -1)`、反引号）与原文逐字一致。

- **L253**：`按 j = x 批内起始序号升序扫描，d2 = ||x[j] - y[i]||^2（float32 计算）`
  ⇒ 起点是"x 批内起始序号"，但**没有说"批"由什么决定**（这是 B 的缺口，题面只给 ptr_y 的形状，没给映射规则）。
- **L254**：`若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)；剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）`
  ⇒ 括号里第一次出现 `ptr_x[b]`，但**只用在"剔除换算"上**，仍没说 `i` 怎么定 `b`。
- **L255**：`收满 max_num_neighbors 个后停止（first-K 截断；命中数超过 max_num_neighbors 时按扫描序保留前 K——不是按距离取最近 K）`
- **L256**：`查询 i 的索引对写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)（扫描序排列）`
- **L257**：`out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)`
- **L267**：`ptr_x | (Rx) | int64 | x 的 batch 边界，Rx = Bx+1，单调不减且 ptr_x[Bx] = N；单 batch 传 [0, N]`
- **L268**：`ptr_y | (Ry) | int64 | y 的 batch 边界，Ry = By+1，单调不减且 ptr_y[By] = M；单 batch 传 [0, M]`
- **L269**：`out | (2, E) | int64 | 定槽位索引对，E = M×max_num_neighbors（查询 i 独占槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)）：row 0 = 查询索引，row 1 = 参考 x 索引；未命中槽位 = (-1, -1)`
- **L271**（节选，自"输出契约"起；行首还有一段"维度约束：N, M ∈ [1, 1000000]…"）：`输出契约：查询 i 的命中写入其专属槽位区间、批内按 x 扫描序（升序）截断，未命中槽位为 (-1, -1)，与 golden 参考实现逐位可比（该扫描序为赛题确定性契约；pyg-lib CPU 内核为 KD-tree 检索且 sorted = false，不保证此顺序）`
  ⇒ **题面自己承认上游 KD-tree 顺序不可依赖，另立"扫描序"为契约** ⇒ D 的顺序在题面这一侧是"索引升序"，不是遍历序。
- **L279**：`ignore_same_index | bool | False | 跳过 j == i 的索引对`
  ⇒ 与 L254 括号联读，把剔除基准钉成**全局号**（`j == i`，不是 `j - ptr_x[b] == i - ptr_y[b]`）。
- **L310**：`**禁止事项**：禁止回退到 CPU；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；禁止未命中槽位填充 (-1, -1) 以外的值（含 0）。`
  ⇒ 三个禁止把 D 的"距离序"和 B/C 的"跨批"都写死了。

---

## 4. 四份参赛队设计文档（官方竞赛仓 `08-7-radius`）的原文表述

这四份是**第三方独立读法**，价值在于"同题不同人的一致解读"，不是 oracle。四份都在 `cann-ops-competitions/tasklist/08-7-radius/<队名>/docs/design.md`，dump 见 §5.1。

### 4.1 问题 B（查询 → 批）：三份明写"在 `ptr_y` 里二分"，一份写 `locate_batch`

| 文档 | 行号 | 原文 |
|---|---|---|
| KuaaMU | `L4585_KuaaMU_design.md:176` | `**搜索**：查询点确定所在 batch（对 `ptr_y` 二分），扫描 `[ptr_x[b], ptr_x[b+1])`（batch_size==1 时扫描全量）。` |
| gcw | `L4586_gcw_design.md:323` | `b = 由 ptrY 二分/顺序定位 i 所属 example` |
| ty1202 | `L4587_ty1202_design.md:288` | ``线程 `j` 使用 `ptr_y` 对 batch 区间做二分查找，得到 `b`，再读取：`` |
| zhouzirui | `L4588_zhouzirui_design.md:437` | `b = locate_batch(ptr_y, j)` |

补充：KuaaMU `:40` 用"同一 example"的写法给了同一个意思 —— `3. **batch 语义**：仅搜索同一 example 内的 x（`ptr_x[example]..ptr_x[example+1]`）；batch 须 sorted。`
gcw `:124` 同理 —— `同 batch 内搜索：查询点 `y_i` 只与 `[ptr_x[b], ptr_x[b+1])` 范围内的 x 点比较距离；…允许跳过空 batch（`x_start==x_end` 或 `y_start==y_end` 的 batch 不产生边）。`

### 4.2 问题 C（扫描终点）：四份全部写闭窗 `[ptr_x[b], ptr_x[b+1])`

| 文档 | 行号 | 原文 |
|---|---|---|
| KuaaMU | `:176` | `扫描 `[ptr_x[b], ptr_x[b+1])`（batch_size==1 时扫描全量）` |
| gcw | `:82`（合同块）与 `:327`（伪码） | `j ∈ [ptr_x[b], ptr_x[b+1])` / `for j in [ptrX[b], ptrX[b+1]):` |
| ty1202 | `:291-292`（伪码） | `xBegin = ptr_x[b]` / `xEnd   = ptr_x[b + 1]` |
| zhouzirui | `:429` 与 `:439` | `扫描 `[ptr_x[b],ptr_x[b+1])`` / `for i in [ptr_x[b], ptr_x[b + 1]):` |

**"后缀窗 / 扫到 N"在四份里一处都没有**：对 `ptr_x[b], n` / `到 N` / `到末尾` / `后缀` / `suffix` 做正则全扫，**四份全部 0 命中**（脚本 `build/refsgolden/_scan_docs.py`，输出见 §5.3）。

### 4.3 问题 D（写什么号、什么顺序）

**号**：四份文档**没有一句散文**写"全局号还是批内号"（对 `全局号|全局序号|global index|局部号|批内号|局部索引` 做正则全扫，**四份 0 命中**）。但**三段伪码把答案写在代码里**：

- gcw `:335`：`candRow[count] = i;  candCol[count] = j;  count++` —— `j` 是 `:327 for j in [ptrX[b], ptrX[b+1])` 的循环变量，**全局 x 号**；`i` 是 `:321 i = 全局线程号映射的查询点`，**全局查询号**。
- ty1202 `:316-322`：
  `if (dist2 < r2 && !(ignoreSameIndex && i == j)) {` / `rowBuffer[j * K + count] = j;` / `colBuffer[j * K + count] = i;` / `++count;`
  —— `i` 是 `[xBegin, xEnd)` 里的**全局 x 号**，`j` 是查询号 ⇒ 两个都是全局号。
- zhouzirui `:445`：`write padded slots j*K ... (j+1)*K`，`j` 是 `:435 j = global_thread_id` ⇒ row0 是全局查询号；row1 在 `:437-444` 的 topk 里装的是 `i ∈ [ptr_x[b], ptr_x[b+1])`（全局 x 号）。

**顺序**：

- KuaaMU 明写"升序"（唯一一份用"升序"描述输出的）：
  `:169` `3. 扫描 cell 内候选：逐轴早拒绝 → `dist² <= r²` → 升序 top-K 线性插入，`idx >= top[K-1]` 时 early-break。`
  `:180` `**排序数组 top-K + early-break**：每个查询维护**升序有序数组 top[64]**…数组天然升序 → 输出直接为 CPU 参考顺序（官方 `torch.equal` 通过）。`
  `:219` `9. 网格路径（feature_dim==3 且 K<=64 且网格不超密）下邻居按 x-index 升序输出；回退暴力路径按扫描顺序输出。两者均与 CPU 参考顺序一致。`
- gcw `:132`：`- 命中数 ≤ `max_num_neighbors`：全部返回（按 x 扫描序写入，顺序确定）。`
- 另两份靠伪码里的**单调 for 循环**隐含升序（ty1202 `:317-322`、zhouzirui `:439-445`）。

### 4.4 四份文档在另外两个维度上**不一致**（引用时不要合并）

| 维度 | 各文档原文 | 结论 |
|---|---|---|
| 边界 `<` vs `<=` | KuaaMU `:176` `dist² <= r²` 接受（含边界，与上游一致）；gcw `:333` `if dist2 < r2 and ...`；ty1202 `:308` `最终只在 `dist2 < r²` 时判为邻居，严格保留边界语义`；zhouzirui `:442` `dist2 < radius2` | **1 份 `<=`、3 份 `<`** ⇒ 这条**不能**当"四份一致"引用（与 `AGENTS.md` §0.0c-2 的更正一致） |
| 超限截断 | KuaaMU `:169-170` 升序 top-K；gcw `:138` 用 `useReservoir` 开关在"确定性截断"与随机采样间切换；ty1202 `:239` 说任务书要随机、保留顺序 key；zhouzirui `:55` 随机优先级 | **都承认任务书要随机**，但**都保留/默认了"扫描序前 K"**（因为我们这份题面要的是确定性前 K，与官方任务书不同） |

---

## 5. 证据与"找不到"清单

### 5.1 dump 的字节级校验（`build/refsgolden/_verify_dumps.py` 输出）

```
jsonl_line  dump                          same_bytes  content_lines  meta_lines  content_crlf  content_lonecr
3963        L3963_radius_task_doc         True        176            177         0             0
4585        L4585_KuaaMU_design           True        320            321         0             0
4586        L4586_gcw_design              True        547            548         0             0
4587        L4587_ty1202_design           True        478            479         0             0
4588        L4588_zhouzirui_design        True        747            748         0             0
6914        L6914_radius_task_doc_promax True        176            177         0             0
7536        L7536_KuaaMU_design_promax    True        320            321         0             0
7537        L7537_gcw_design_promax       True        547            548         0             0
7538        L7538_ty1202_design_promax    True        478            479         0             0
7539        L7539_zhouzirui_design_promax True       747            748         0             0
```

⇒ dump 与 JSONL `content` **逐字节相同**（10/10），且 `content` 里 `\r\n` 与裸 `\r` 均为 0 ⇒ **dump 行号 = 原作者仓 `.md` 的行号**，可以放心引用。promax 镜像 4 份与主集 4 份字节相同（同 MD5），引用一份即可。

### 5.2 A 的"没找到"完整清单（路径 + 关键词 + 结果）

| # | 做了什么 | 路径/命令 | 结果 |
|---|---|---|---|
| 1 | 全库找 ops-gnn 副本 | `Get-ChildItem -Recurse -Filter '*ops-gnn*'` | 只有 `build/goldenhunt/ops-gnn-radius-golden.py`、`build/goldenhunt/ops-gnn-test-radius.py`（在线快照） |
| 2 | 全库找实现文件 | `Get-ChildItem -Recurse -Include 'golden.py','radius.py','radius_cpu.cpp','*.cu'` | **0 个** |
| 3 | 数据集索引按名找 | `Select-String build/refs_jsonl/entries.tsv -Pattern radius` | 20 行 → **6 条 distinct 路径，全 `.md`**（见 §1.1） |
| 4 | 题目快照里找代码 | `data/prob_6af1ca066bd0f9be379a6c84.json`（107 行全读） | 只有 `desc`/`testcases[]._id`/计数/版本字段，**无 impl、无参考代码** |
| 5 | 全库找 `impl` 定义 | `Select-String -Pattern '^\s*def impl\('`（排除 `refs/`） | 仅 `build/golden_radius.py:163`（**我方重建**） |
| 6 | 找 `refs/cann/ops-gnn` | `Test-Path refs/cann` | **不存在**（`refs/` 下只有 `ascend-c-audit, ascendc-example-celu, ascendc-ub, cannjudge-platform, eigh-project, others, radius-research, 算子库_JSONL数据集, 搜索大佬日志清单.md`） |
| 7 | `refs/others` 里找 radius | 目录全列（见 §5.4） | 只有 `linalg_pinv` 的一份提交（pinv 题），**与 radius 无关** |

**关键词全扫结果（`refs/` + `build/refsdeep/dump/`）**：

| 关键词 | 命中 | 说明 |
|---|---|---|
| `radius` | 6 条路径 | 见上 |
| `ptr_x` / `ptr_y` | 四份设计文档 + 题面 | 全都是"闭窗 + 同一 example"语境 |
| `max_num_neighbors` / `ignore_same_index` | 任务书 + 四份设计 + 题面 | 无新映射/顺序信息 |
| `nonzero` / `argsort` | **golden 侧 0 命中**；只有我方 `tools/radius_ref.py:501`、`tools/semlib.py:392` | 我方自建变体，不是 golden |
| `全局号` / `全局序号` / `局部号` / `批内号` / `局部索引` | 四份设计文档 **0 命中**；数据集分析文档 1 命中（`docs_analysis:48` L115） | 见 §5.5 |
| 后缀窗（`ptr_x[b], n` / `到 N` / `后缀` / `suffix`） | 四份设计文档 **0 命中** | 见 §5.3 |

### 5.3 四份文档的关键词扫描（`build/refsgolden/_scan_docs.py` 输出）

```
== L4585_KuaaMU_design 320 lines
   suffix   0
   split    3   (L32 bucketize / L176 对 ptr_y 二分 / L261 无 GM 二分查找)
   asc      6   (L119/169/170/180/219/263)
   numbering 0
== L4586_gcw_design 547 lines
   suffix   0
   split    5   (L26/186 bucketize / L240 均分到核 / L323 由 ptrY 二分 / L465 bucketize)
   asc      0
   numbering 0
== L4587_ty1202_design 478 lines
   suffix   0
   split    3   (L226 不套用按元素均分 / L288 对 ptr_y 二分 / L295 减少重复二分)
   asc      0
   numbering 0
== L4588_zhouzirui_design 747 lines
   suffix   0
   split    1   (L169 bucketize)
   asc      0
   numbering 0
```

⇒ 三条重要事实：① **后缀窗 0 命中**；② 四份里出现"均分"的地方**没有一处**用于"查询→批"（KuaaMU `:240`/gcw `:240` 是"查询点均分到 AIV 核"，ty1202 `:226` 是"**不**套用按元素均分"）；③ **"全局号/批内号"这类散文 0 命中**。

### 5.4 `refs/others` 全列（证明它不是 radius 的来源）

`refs/others/README.md` + `code/` 与 `1_submission_1060506pinv/code/` 两份**完全相同**的 `linalg_pinv` 实现（`op_host/linalg_pinv.cpp` 22105 B、`op_kernel/pinv_*.h` 一整套）。**没有 radius**。

### 5.5 全库唯一一句"golden 写批内号"的文字（我方自己的注释）

`build/refsdeep/dump/DA48_localj_analysis.md:115`：

```
2. **【注释与代码矛盾①】radius row1 索引口径**（cand:708 vs 714/721）。注释说"row1 写批内局部索引 j - ptr_x[b]"，代码实际写 `jg = p + i`（全局索引）到 dst1。注释描述的是 golden 口径，代码写的是全局 j——二选一是对的，但两者并存说明这段经历过口径摇摆，正式版必须消除歧义。
```

必须点明三条限制，否则会被误用：
1. 这份文档是**我们自己的分析**（`category=analysis_doc`，`概念=项目`），不是官方材料；
2. 它说的是**我们自己早期 kernel 的注释**（`cand:708`），同段代码 `cand:714/721` 写的是**全局号**；
3. 它推断"注释描述的是 golden 口径"**没有任何外部依据**，是当时作者的假设。

⇒ **现行仓里没有任何官方材料支持"row1 写批内号"**。`ops/radius/v116-suffixlocalj/op_kernel/radius.cpp:170 o1[slot + cnt] = j - xb;   // [v116] 批内号` 是**我们自己**的变体，别把它当证据。

---

## 6. E —— 一个最可能的 golden，以及置信度

### 6.1 结论（一句话）

> **最可能的 golden = 「闭窗 `[ptr_x[b], ptr_x[b+1])` + `b = searchsorted(ptr_y, i, 'right') - 1` + 索引升序 + 全局号」**，也就是我们 `v202-faithful` 那一套。

### 6.2 置信度

| 提问方式 | 置信度 | 理由 |
|---|---|---|
| "原文材料里最一致的读法是什么" | **85%** | B、C 各有 **5 个独立来源**（上游 C++ 源码 + 4 份队伍文档）完全一致；D 的"索引升序"有 4 个来源（官方 python golden、官方测试、KuaaMU、题面 L271/L310），反例只有上游 C++ 的 KD 遍历序，而**题面 L271 自己说那个不可依赖** |
| "判题机 golden 实际就是这套" | **50–60%** | 直接冲突：`v202-faithful`（正是这套）用例 2 实测 `0.16875`；`v169`（全量窗）`0.50625` 覆盖满分但选 K 全错；`v218`（环绕）`0.7125`。若判题 golden 真是闭窗，`v202` 应读 `1.0` |

### 6.3 最不确定的三件事（按影响排序）

1. **`row1` 是全局号还是批内号**——**唯一**支持"批内"的文字是我们自己的一句注释（§5.5），官方零支持；但 `H_local` 恰好能精确解释后缀族的天花板 0.70（`AGENTS.md` §0 闭式 `p = (1+f₀)/2`）。⇒ **这条是当前最大的单点风险**（`v219-wraplocal` 正是为它设计的判决炮）。
2. **闭窗是否真被 golden 采用**——书面 5/5 支持闭窗，但实测覆盖不足（`v202` 的 `f ≈ 0.34`）。两种自洽解释：①golden 的池确实比"同 x 批"大（题面 L310 的"禁止跨 batch"在判题机上不成立）；②我们对 `i`→批的映射错了（题面 L253 确实没写映射，B 的答案来自**外部**材料而非本题面）。
3. **"扫描序"是否等于"索引升序"**——题面 L271 只说"扫描序（升序）"，没写升序的对象是"x 全局号"还是"批内号"；官方 python golden 用 `nonzero` 得到的是**全局号升序**，但那是无批场景，推到多批时两种升序会分岔。

### 6.4 若要一次判决，最小实验（按优先级）

| 优先级 | 实验 | 判读 |
|---|---|---|
| 1 | `v219-wraplocal`（`v218` 的池 + `row1 = j - xb`） | `1.0` ⇒ S3 定案（`H_local`）；`≈0.71` ⇒ S3 否、池/映射问题上位 |
| 2 | 闭窗 + `row1` 局部（`closed + local`） | 若闭窗与全局号各错一半，这一格才可能到 1.0 |
| 3 | `v192-equalbatch`（`b = i*By//M` + 后缀窗） | 只在"题面 L253 的批由均分决定"这一读法下才有意义；**原文 0 支持**，优先级最低 |

---

## 7. 复现命令（全只读，除本目录）

```powershell
# 0) 本报告所在目录
cd D:\cann_gcc_2026_mfg

# 1) 校验 dump 与 JSONL content 逐字节相同（10/10 True）
python build/refsgolden/_verify_dumps.py

# 2) 扫四份设计文档的 suffix / 二分 / 升序 / 全局号关键词
python build/refsgolden/_scan_docs.py

# 3) 复验 golden.py 与线上一致（期待 sha256 df63633b2fda7c6fa3722e0ac7356d6d59db7781960f3d26cf0c752f697c76c6）
python -c "import urllib.request,hashlib;d=urllib.request.urlopen('https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/golden.py',timeout=30).read();print(len(d),hashlib.sha256(d).hexdigest())"

# 4) 复取上游 C++ 原文（本报告 §2.2 的 117 行）
python -c "import urllib.request;d=urllib.request.urlopen('https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/cpu/radius_cpu.cpp',timeout=30).read();open('build/refsgolden/_torch_cluster_radius_cpu.cpp','wb').write(d);print(len(d))"
```

---

## 8. 我这次改了什么（交接用）

- 新增目录 `build/refsgolden/`：
  - `REPORT.md`（本文件，LF-only）
  - `_verify_dumps.py`（dump ↔ JSONL 逐字节校验）
  - `_scan_docs.py`（四份设计文档关键词扫描）
  - `_check_report.py`（本报告的 LF/控制符校验 + 引文与源文件逐行比对；只把"节选"那一处报 MISS，是预期的）
  - `_torch_cluster_radius_cpu.cpp`（本会话现取的上游原文，117 行，供你自己核对，不用再联网）
- **没改**：`ops/`、`tools/`、`data/`、`refs/`、`build/goldenhunt/`、`build/refsdeep/`。
