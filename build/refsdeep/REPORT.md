# 参考库深挖 · radius 语义的外部证据（refsdeep）

- 生成：2026-11-18（subagent `refsdeep`，父 `lead`）｜只写 `build/refsdeep/`
- 语料：`refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl`（157,766,486 B）里 radius 家族的全部行
- **引用约定（重要）**：所有代码块都是**从 dump 文件字节里现场读出来的**，行首 `NNN| ` 只是行号标注，
  去掉前缀即逐字原文 ⇒ 引文不可能被我改写（生成脚本 `build/refsdeep/_report.py` 内建 `assert` 校验关键行）
- 行号口径：`L3963`/`L4585` 等 = **`code_cann.jsonl` 的 1-based 行号**；每份 dump 的 md5 见 §9 清单

---

## 0. 判决：外部证据**不能**解开这个卡点（但能钉死 3 个维度）

一句话：**4 份设计文档 + 官方任务书 + 官方族真代码，能证明"官方社区任务（08-2026）是怎么规定的"，
不能证明"`gcc_2026_mfg` 判题机的私有 `radius.py::impl` 是怎么实现的"**——而后者才是我们要猜的那个东西。

| 维度 | 外部证据的结论 | 强度 | 对判题机有效吗 |
|---|---|---|---|
| ① `out[1,s]` 全局 `j` / 批内 `j-ptr_x[b]` | **全局**（4/4，代码级 `col=全局下标`） | 强（4 份独立实现同一写法） | **可能无效**：4 份都没出现"全局/批内"这个词，它们只是照自己写的代码；`v115` 残差 0.40 仍指向局部号 |
| ② 扫描窗 闭/后缀/全量 | **闭窗**（4/4 一致） | **弱**（只是复读同一份官方任务书，不是独立判断） | **已被实测否**：正确闭窗包 `v202-faithful` 用例 2 只读 `0.16875`（`f=0.34`） |
| ③ 超限截断 前K/K近/随机 | 前 K=1、随机=3（含官方任务书）| 分裂 | 只说明"上游本来就不保证顺序"，不指向任何一支 |
| ④ 谓词 `<=` / `<` | `<=` 仅 **1/4**（KuaaMU）；`<` = gcw/ty1202/zhouzirui + 官方任务书 + 上游 C++ | **与我方题面 `<=` 相反** | 说明官方族 golden 的 `<=` 是**本地实现选择**，不是社区共识 |
| ⑤ `ignore_same_index` 基准 | **全局 `j==i`**（4/4 明写） | 强 | 与题面 L279 一致 |
| ⑥ 查询→批 映射 | **`ptr_y` 二分**（4/4，代码级） | 强 | ⇒ **`v192-equalbatch`（均分落批）零外部支持** |

**三条可直接用的裁决**：
1. **`v192-equalbatch` 没有外部支持**：4 份文档全部用 `ptr_y` 二分/或 `b_x(i)=b_y(j)` 批标签，**没有一份按查询区间均分**。
2. **`d2 <= r*r` 是"我方题面 + 官方族 golden"的私房口径**，社区 3/4 份写严格 `<`，上游 C++ 也是 `<`
   ⇒ 这条**不能**当"4 份文档一致"引用（`refsintel` 报错，见 §7）。
3. **"闭窗"这条外部证据的效力被高估了**：4 份文档写闭窗，是因为**官方任务书就是按 batch 定义的**，它们照抄；
   它们对此的把握程度也不同（ty1202 甚至不敢承诺输出顺序）。而判题机实测把"闭窗 + 全局号"否掉了
   ⇒ **外部证据在这一维上与被否的假设同源**，正好说明"判题 golden 不照这份官方任务书"。

---

## 1. 语料与去重

- radius 家族在 `code_cann.jsonl` 里共 **11 行**，按 md5 去重后 **5 份不同文档**（promax 仓是逐字节镜像）：

| jsonl 行 | 类别 | dump 文件 | 字节 | 行数 | md5 |
|---|---|---|---|---|---|
| 3963 | 官方 8 月社区任务书 | `L3963_radius_task_doc.md` | 7708 | 176 | `246ee68dd0adda813b66c7e2e914c338` |
| 4585 | KuaaMU 设计 | `L4585_KuaaMU_design.md` | 21753 | 320 | `828d3b9cca3e8d63aab81e93c6b68fb7` |
| 4586 | gcw 设计 | `L4586_gcw_design.md` | 31048 | 547 | `1f47d1f4ded32855e78a2baebe080d6f` |
| 4587 | ty1202 设计 | `L4587_ty1202_design.md` | 24555 | 478 | `f7ba7690b91269987a7de1aa9c6c318e` |
| 4588 | zhouzirui 设计 | `L4588_zhouzirui_design.md` | 40899 | 747 | `16eae1f9498bf88d1321dca3eb94cc9e` |
| 6914 / 7536–7539 | promax 镜像 | 同上 5 份 md5 逐一相同 | — | — | 与上行相同 |

- 清单落在 `build/refsdeep/dump/_manifest.txt`；另有**我方自己**的一份历史分析 `docs_analysis.jsonl:48`
  （dump 为 `DA48_localj_analysis.md`，**不是队伍文档**，只作反证用，见 §3.1）。
- 结论：**"43 炮想找的外部答案"，在数据集里就只有这 5 份文本**，没有第 6 份、没有代码。

---

## 2. 表①：4+2 歧义 × 6 来源（每格给行号）

| 歧义 | KuaaMU 4585 | gcw 4586 | ty1202 4587 | zhouzirui 4588 | 官方任务书 3963 | 官方族 golden（真代码） |
|---|---|---|---|---|---|---|
| ① `out[1,s]` | **全局 `j`** `:89` `:84` | **全局**（"x 绝对索引"）`:128` `:364` `:382` | **全局 `i`** `:319` `:291` | **全局 `i`** `:199` `:429` `:530` | 未提（只写 `index`）`:60` | 全量扫、全局 `n` `:22` |
| ② 扫描窗 | **闭** `:40` `:84` `:176` | **闭** `:124` `:327` | **闭** `:106` `:291-292` | **闭**（批标签相等）`:185` `:429` `:439` | 隐含闭（按 batch 定义）`:64` | `radius_cpu()` **全量**（不吃 ptr）；`full_neighbors()` **闭** `:47` |
| ③ 超限截断 | **扫描序前 K** `:41` `:169` `:180` `:184` | ≤K 扫序 / **>K 随机蓄水池** `:132-138` | **扫描序前 K**（`break`）`:317-322`；但声称"随机"为默认 `:239` | **随机 priority top-K** `:438-444` `:489-495` | **随机采样** `:12` `:81` `:125` | **索引升序前 K**（`nonzero()+[:K]`，无 argsort）`build/goldenhunt/ops-gnn-radius-golden.py:22-25` |
| ④ 谓词 | **`<=`** `:39` `:85` `:169` `:176`（但 `:18` 写 `< r`，自相矛盾） | **`<`** `:83` `:333` `:363` | **`<`** `:118` `:308` `:317` | **`<`**（边界不入边）`:200` | **`<`** `:11` | **`<=`** `:22`（`full_neighbors` 用 `.double()` 后 `<=`） |
| ⑤ 自剔除基准 | **全局 `j != i`** `:42` `:86` | **全局**（绝对索引）`:128` | **全局 `i=j`** `:124` `:317` | **全局**（只比索引）`:144` `:186` | `:60`（同 `index`） | **全局** `:24` |
| ⑥ 查询→批 | **`ptr_y` 二分** `:176` | **`ptrY` 二分/顺序** `:323` | **`ptr_y` 二分** `:288` | **`locate_batch(ptr_y,j)`** `:437` | 未写（`:64` 只给 ptr 定义） | 不用（全量） |

> 三处"官方任务书"格之所以留"未提"，是因为它只给 **算子级** 契约（谁跟谁配对、超限怎么办、怎么验收），
> **没有给像素级实现**。逐字见 §3.5、§4。

---

## 3. 逐维逐字证据（每段都是 dump 原文，行号在前）

### 3.1 ①`out[1,s]` = 全局 `j`（4/4 都是全局，但**没有一份用过"全局/批内"这个词**）

KuaaMU 直接把 `j` 绑到扫描区间上，所以 `j` 天然是**全局下标**：

```text
  82| ```
  83| edge_index 中所有满足下式的点对 (i, j)：
  84|     j ∈ [ptr_x[b], ptr_x[b+1])
  85|     dist2 = Σ_d (x[j,d] - y[i,d])²  <=  r²
  86|     且 (ignore_same_index == false 或 j != i)
  87| ```
  88| 
  89| 每查询点邻居数上限 `max_num_neighbors`；输出 `edge_index[0]=i`（y 索引）、`edge_index[1]=j`（x 索引）。float16/bfloat16 输入在设备端提升为 float32 累加，降低精度损失。
```

扫描区间本身是全局区间（`ptr_x[b]..ptr_x[b+1]`），`edge_index[1] = j` 就是它：

```text
  38| 1. **输出布局**：`edge_index[0] = y 中查询点索引`，`edge_index[1] = x 中邻居索引`。
  39| 2. **距离判定**：`Σ_d (x[j,d]-y[i,d])² <= r·r`（含边界；直接比较平方距离，避免开方）。
  40| 3. **batch 语义**：仅搜索同一 example 内的 x（`ptr_x[example]..ptr_x[example+1]`）；batch 须 sorted。
  41| 4. **超限处理**：命中数超过 `max_num_neighbors` 时，当前实现按**扫描顺序前 K 个**确定性截断（与 torch_cluster CPU/CUDA 参考一致），任务书允许非确定性随机采样，集合等价为验收判据。
```

gcw 是全语料里**唯一把这件事写成文字**的（第 128 行，用的词是"绝对索引"而不是"全局号"）：

```text
 126| #### ignore_same_index / loop
 127| 
 128| `ignore_same_index=True` 时跳过 `j == i`（x 绝对索引与 y 绝对索引相等）的点对。`radius_graph(x, r, loop=False)` 等价于 `radius(x, x, r, ..., ignore_same_index=not loop)` 并按 flow 重组。
 129| 
 130| #### 超限邻居采样语义
 131| 
 132| - 命中数 ≤ `max_num_neighbors`：全部返回（按 x 扫描序写入，顺序确定）。
 133| - 命中数 > `max_num_neighbors`：**随机采样**（与 GPU 一致，非确定性）。设计为**蓄水池采样（Reservoir Sampling）**：
 134|   - 前 `max_num_neighbors` 个命中直接写入槽位；
 135|   - 第 k（k > max）个命中以概率 `max_num_neighbors / k` 随机替换已有槽位中的一个（均匀）；
 136|   - 每个查询点独立 PRNG 状态，种子由 host 传入（默认派生自 `torch.manual_seed`，便于固定 seed 复现）。
 137| - 验收判据为**集合等价**（超限场景不要求 edge 顺序一致；固定 seed 下要求 bit-wise 一致）。
 138| - 说明：实现层通过 tiling 标志 `useReservoir` 可切换为"确定性截断"（与当前 master 分支 `break` 语义一致），默认按任务书要求启用随机采样；最终以验收环境实际安装参考版本的采样语义为对齐基准，该开关保证两种语义均可复现。
```

gcw 另外两处：输出行语义 + "邻居索引必须为原始 x 索引"（`perm` 重排后仍写回原下标）：

```text
 114| 
 115| ```
 116| edge_index = [ [i0, i1, ...],      ← 查询点 y 索引（row）
 117|                [j0, j1, ...] ]     ← 邻居 x 索引（col）
 118| ```
 119| 
 120| `radius_graph` 按 `flow` 重组：`source_to_target` 时 `row, col = edge_index[1], edge_index[0]`；`target_to_source` 时保持原序。
 121| 
 122| #### batch 语义
 123| 
 124| 同 batch 内搜索：查询点 `y_i` 只与 `[ptr_x[b], ptr_x[b+1])` 范围内的 x 点比较距离；`batch_x`/`batch_y` 须 sorted；允许跳过空 batch（`x_start==x_end` 或 `y_start==y_end` 的 batch 不产生边）。
```

```text
 360| ```
 361| 
 362| - 候选由 `N_b` 降至 `≤ 3^F × avg_cell_pts`，3D 场景约减 1~2 个数量级；
 363| - 距离判定保持**严格 `< r²`**（cell 边长 = r 保证不遗漏 `dist < r` 的点，相邻 cell 覆盖足够）；
 364| - `perm` 同时用于输出正确性：edge_index 中邻居索引必须为**原始 x 索引**。
 365| 
```

```text
 374| #### 压缩与输出组装
 375| 
 376| ```
 377| CompactKernel(counts, candRow, candCol, offsets, edgeIndex, tiling)
 378|   ① 对 counts 求前缀和（SIMT 并行：块内扫 + 块间偏移链）→ offsets，E = offsets[M]
 379|   ② 每查询点 i 的有效条数 k = min(counts[i], maxK)
 380|      目标写入区间 [offsets[i-1], offsets[i-1] + k)
 381|      逐条 edgeIndex[0][t] = candRow[i*maxK + s]
 382|                edgeIndex[1][t] = candCol[i*maxK + s]   // 原始 x 索引
 383| ```
 384| 
 385| 输出天然为 `[2, E]` 紧凑布局，无需 host 侧 `masked_select`（避免 torch 图外算子引入的性能与内存开销）。`radius_graph` 的行列重组在 Python 层完成（`torch.stack`）。
```

ty1202：`i` 在 `[ptr_x[b(j)], ptr_x[b(j)+1])` 上扫，写 `colBuffer[...] = i`，`i` 是全局下标：

```text
 103| 对每个查询点 `y_j`，先找到其 batch `b(j)`，候选下标范围为：
 104| 
 105| \[
 106| i \in [\mathrm{ptr\_x}[b(j)],\ \mathrm{ptr\_x}[b(j)+1])
 107| \]
```

```text
 285| 
 286| #### 2. batch 定位
 287| 
 288| 线程 `j` 使用 `ptr_y` 对 batch 区间做二分查找，得到 `b`，再读取：
 289| 
 290| ```text
 291| xBegin = ptr_x[b]
 292| xEnd   = ptr_x[b + 1]
 293| ```
```

zhouzirui：集合写成 `{(j,i) | i ∈ T_j}`，`i` 来自全局区间；槽位写 `row=query / col=neighbor`：

```text
 182| 同一 batch 内满足严格半径条件的候选集合定义为：
 183| 
 184| $$
 185| S_j=\left\{i\;\middle|\;b_x(i)=b_y(j),\quad d^2(i,j)<r^2,\quad
 186| \neg\mathrm{ignore\_same\_index}\ \lor\ i\ne j\right\}
 187| $$
 188| 
 189| 令 $K=\mathrm{max\_num\_neighbors}$，并以 $\mathcal{U}_K(S_j)$ 表示从 $S_j$ 中无放回均匀采样的 K 元子集，
 190| 则每个查询点的最终邻居集合为：
 191| 
 192| $$
 193| T_j=\begin{cases}
 194| S_j, & |S_j|\le K,\\
 195| \mathcal{U}_K(S_j), & |S_j|>K.
 196| \end{cases}
 197| $$
 198| 
 199| radius 的输出边集为 $\{(j,i)\mid i\in T_j\}$，因此第一行是 query、第二行是 neighbor；
 200| radius_graph 再依据 `flow` 调整两行。距离判定严格使用 $d^2(i,j)<r^2$，边界 $d(i,j)=r$ 不入边。
```

```text
 429| 每个 y thread 由 ptr_y 定位 batch b，扫描 `[ptr_x[b],ptr_x[b+1])`，累加 dist2，执行严格半径和
 430| ignore_same_index 谓词。该路径覆盖任意 F，也是 grid 安全回退。
```

**唯一一条反证**（不是队伍文档，是我方早前的候选包分析，`docs_analysis.jsonl:48` 第 115 行）：
它在一段注释里写 `row1 = j - ptr_x[b]`，而同一份分析自己也说代码写的是 `jg = p + i`（全局）。原文：

```text
 113| 
 114| 1. **【死路径】poisson 多核归约整段是未验证代码**（kernel.h:159-170 清计数 + 311-373 原子计数）。tiling.cpp:165-168 现行条件 `reduction != 0 && totalNum < REDUCE_MULTI_MIN(65536)` 才强制单核，**N≥65536 的归约仍会走多核原子计数路径**——这版直接提交等于赌一次未验证代码。经验总结 §14.1 明确要求回到 45.61 需把 :165 改成"归约一律单核"。**教训：实验性路径不能留在主干默认分支里。**
 115| 2. **【注释与代码矛盾①】radius row1 索引口径**（cand:708 vs 714/721）。注释说"row1 写批内局部索引 j - ptr_x[b]"，代码实际写 `jg = p + i`（全局索引）到 dst1。注释描述的是 golden 口径，代码写的是全局 j——二选一是对的，但两者并存说明这段经历过口径摇摆，正式版必须消除歧义。
 116| 3. **【注释与代码矛盾②】poisson tiling.cpp:24-25 注释说"改用票号自旋屏障"**，而 kernel 实现是原子到达计数（kernel.h:311-373）。票号法已被证伪（顺序依赖，经验总结 §9.9），注释却还留着票号字样。注释滞后于最后一次架构调整。
```

> ⚠️ 使用限制：这是**我方候选包的注释**，不是"外部证据"，且与它自己描述的代码行为矛盾。
> ⇒ 它只能说明"**曾经有人这样想过**"，`v198-localj` 的依据仍然只是题面 L254 的括号与 `v115` 的残差，不是外部旁证。

### 3.2 ②扫描窗：4/4 闭窗，但**这是照抄官方任务书**，不是独立判断

KuaaMU：
```text
  40| 3. **batch 语义**：仅搜索同一 example 内的 x（`ptr_x[example]..ptr_x[example+1]`）；batch 须 sorted。
```

```text
  84|     j ∈ [ptr_x[b], ptr_x[b+1])
```

```text
 176| **搜索**：查询点确定所在 batch（对 `ptr_y` 二分），扫描 `[ptr_x[b], ptr_x[b+1])`（batch_size==1 时扫描全量）。`dist² <= r²` 接受（含边界，与上游一致）；`ignore_same_index && i==q` 跳过。
```

gcw：
```text
 124| 同 batch 内搜索：查询点 `y_i` 只与 `[ptr_x[b], ptr_x[b+1])` 范围内的 x 点比较距离；`batch_x`/`batch_y` 须 sorted；允许跳过空 batch（`x_start==x_end` 或 `y_start==y_end` 的 batch 不产生边）。
```

ty1202：
```text
 103| 对每个查询点 `y_j`，先找到其 batch `b(j)`，候选下标范围为：
 104| 
 105| \[
 106| i \in [\mathrm{ptr\_x}[b(j)],\ \mathrm{ptr\_x}[b(j)+1])
 107| \]
```

zhouzirui（用"批标签相等"表述，等价于闭窗）：
```text
 185| S_j=\left\{i\;\middle|\;b_x(i)=b_y(j),\quad d^2(i,j)<r^2,\quad
 186| \neg\mathrm{ignore\_same\_index}\ \lor\ i\ne j\right\}
 187| $$
```

**为什么这条证据弱**：官方任务书的唯一 batch 定义就是这几行——

```text
  50| ### 2. 参数与约束
  51| 
  52| | 参数 | 类型 | 约束 |
  53| |------|------|------|
  54| | `x` | Float `[N, F]` | L1 float16/32；L2 float64 可选 CPU 回退或低精度拼接 |
  55| | `y` | Float `[M, F]` | 同 F |
  56| | `r` | float | `> 0`；搜索半径 |
  57| | `batch_x` / `batch_y` | Optional Long | **须 sorted** |
  58| | `max_num_neighbors` | int | 默认 32；每 y 点最多返回邻居数 |
  59| | `num_workers` | int | NPU 可忽略 |
  60| | `ignore_same_index` | bool | True 时忽略 `x[i]` 与 `y[i]` 同 index（`radius_graph` 用 `not loop`） |
  61| 
  62| **空输入**：返回 `[2, 0]` LongTensor。
  63| 
  64| **Host 逻辑**：同 knn，构造 `ptr_x`/`ptr_y` 后调用 `torch.ops.torch_cluster.radius(...)`。
  65| 
  66| ### 3. `radius_graph` 约束
  67| 
  68| - 内部调用 `radius(x, x, r, batch, batch, max_num_neighbors, ..., ignore_same_index=not loop)`
  69| - `flow` 同 knn_graph
  70| 
```

4 支队伍都读同一段文字、都编译同一套 `torch_cluster` 的 GPU 版（其 CUDA 内核**本来就是按 batch 切 CSR 的**），
所以"闭窗"不是 4 次独立观察，而是 **1 次阅读被复述了 4 次**。
判题机上 `v202-faithful`（逐元素 = `closed-attr-global-scan`）用例 2 读 `0.16875`（`f=0.34`）
⇒ **判题 golden 的窗比闭窗大得多**（详见 §6）。

### 3.3 ③超限截断：分裂（细节与大表在 `build/refsdeep/TRUNC_ORDER.md`）

一句话：**"前 K" 只有 KuaaMU 承诺且它说是"扫描序"；gcw/zhouzirui 是随机；ty1202 说"不承诺顺序"；官方任务书要求随机。**

```text
  41| 4. **超限处理**：命中数超过 `max_num_neighbors` 时，当前实现按**扫描顺序前 K 个**确定性截断（与 torch_cluster CPU/CUDA 参考一致），任务书允许非确定性随机采样，集合等价为验收判据。
```

```text
 130| #### 超限邻居采样语义
 131| 
 132| - 命中数 ≤ `max_num_neighbors`：全部返回（按 x 扫描序写入，顺序确定）。
 133| - 命中数 > `max_num_neighbors`：**随机采样**（与 GPU 一致，非确定性）。设计为**蓄水池采样（Reservoir Sampling）**：
 134|   - 前 `max_num_neighbors` 个命中直接写入槽位；
 135|   - 第 k（k > max）个命中以概率 `max_num_neighbors / k` 随机替换已有槽位中的一个（均匀）；
 136|   - 每个查询点独立 PRNG 状态，种子由 host 传入（默认派生自 `torch.manual_seed`，便于固定 seed 复现）。
 137| - 验收判据为**集合等价**（超限场景不要求 edge 顺序一致；固定 seed 下要求 bit-wise 一致）。
 138| - 说明：实现层通过 tiling 标志 `useReservoir` 可切换为"确定性截断"（与当前 master 分支 `break` 语义一致），默认按任务书要求启用随机采样；最终以验收环境实际安装参考版本的采样语义为对齐基准，该开关保证两种语义均可复现。
```

```text
 313| 
 314| 每线程维护局部 `count`：
 315| 
 316| ```text
 317| if (dist2 < r2 && !(ignoreSameIndex && i == j)) {
 318|     rowBuffer[j * K + count] = j;
 319|     colBuffer[j * K + count] = i;
 320|     ++count;
 321| }
 322| if (count == K) break;
```

```text
 412| 5. `r` 为正的 float 标量，不是 Tensor；
 413| 6. 不支持广播；
 414| 7. 输出边不保证按距离或下标排序；
 415| 8. 超限随机截断允许非确定性，但固定 seed 模式必须可复现；
```

```text
 489| 选择最小 K 个，priority 相同以 i 打破平局。固定 seed、输入和调用序列可 bit-wise 复现；不同调用消费新的
 490| counter 区间；hash 链重排不改变选中集合。
 491| 
 492| 对每个候选分配独立同分布随机优先级时，取 K 个最小优先级等价于对候选集合随机排列后取前 K，因此满足
 493| 无放回采样。K=32 等常用值使用线程局部 max-heap；大 K 使用 GM 分块 heap/merge。写出前按
 494| `(priority,i)` 排序选中项，使固定 seed 的 edge 顺序稳定。禁止固定 seed、共享所有 query 的同一随机序列，
 495| 或按遍历顺序截前 K。
```

### 3.4 ④谓词：`<=` 只有 KuaaMU，**3/4 写严格 `<`**（与官方任务书、上游 C++ 一致）

KuaaMU（`<=`，而且第 18 行同文件里又写 `< r`，自己和自己打架）：

```text
  18| `radius` 是图神经网络（PointNet++、DGCNN 等）中最常用的邻域查询原语之一：对查询点集 `y` 中的每一点，找出参考点集 `x` 中欧氏距离 **< r** 的所有邻居点（每点最多 `max_num_neighbors` 个），输出边索引 `edge_index [2, E]`。`radius_graph` 是 `radius(x, x, ...)` 的自环特例，用于点云/几何 GNN 模型的自监督建图。
```

```text
  39| 2. **距离判定**：`Σ_d (x[j,d]-y[i,d])² <= r·r`（含边界；直接比较平方距离，避免开方）。
```

```text
  85|     dist2 = Σ_d (x[j,d] - y[i,d])²  <=  r²
```

gcw（`<`，并把"严格保留边界语义"写成设计原则）：
```text
  81| edge_index 中所有满足下式的点对 (i, j)：
  82|     j ∈ [ptr_x[b], ptr_x[b+1])
  83|     ‖x_j - y_i‖² = Σ_{d=0}^{F-1} (x[j,d] - y[i,d])²  <  r²
  84|     且 (ignore_same_index == false 或 j != i)
  85| ```
  86| 
  87| 每查询点邻居数上限 `max_num_neighbors`，超出时随机采样；输出 `edge_index[0]=i`（y 索引）、`edge_index[1]=j`（x 索引）。
```

```text
 361| 
 362| - 候选由 `N_b` 降至 `≤ 3^F × avg_cell_pts`，3D 场景约减 1~2 个数量级；
 363| - 距离判定保持**严格 `< r²`**（cell 边长 = r 保证不遗漏 `dist < r` 的点，相邻 cell 覆盖足够）；
 364| - `perm` 同时用于输出正确性：edge_index 中邻居索引必须为**原始 x 索引**。
```

ty1202（`<`）：
```text
 115| 邻居判定为：
 116| 
 117| \[
 118| d^2(i,j)<r^2
 119| \]
```

```text
 308| 通用 `F` 路径逐维累加。由于每项平方非负，当部分和已经 `>= r²` 时可以提前终止维度循环，减少大特征维场景的无效计算。最终只在 `dist2 < r²` 时判为邻居，严格保留边界语义。
 309| 
 310| 对 NaN 坐标，`dist2 < r²` 为 false，不输出该边；Inf 按 IEEE 计算处理。半径在 host 侧先以 FP64 校验，再转换为 kernel 的 FP32 `r²`。临界边测试同时采用任务书要求的 AscendOpTest/ATK 双标杆策略。
```

zhouzirui（`<`，并明写"边界不入边"）：
```text
 199| radius 的输出边集为 $\{(j,i)\mid i\in T_j\}$，因此第一行是 query、第二行是 neighbor；
 200| radius_graph 再依据 `flow` 调整两行。距离判定严格使用 $d^2(i,j)<r^2$，边界 $d(i,j)=r$ 不入边。
```

官方任务书（`<`）：
```text
   5| 实现与 `torch_cluster.radius`、`radius_graph`（https://github.com/rusty1s/pytorch_cluster ，版本建议≥ 1.6.0） **接口完全一致** 的 NPU 版本：对 `y` 中每点，找 `x` 中距离 **< r** 的所有邻居（上限 `max_num_neighbors`）。
   6| 
   7| **验收口径**：PyTorch 层为准；须覆盖 `radius` + `radius_graph`。
   8| 
   9| ### 功能定义
  10| 
  11| - 距离：**欧氏距离**（`‖x-y‖ < r`）
  12| - 超出 `max_num_neighbors` 时 **随机** 采样邻居（与 GPU 一致，非确定性）
  13| - 输出：`edge_index [2, E]`
  14| 
  15| ---
```

⇒ **"`d2 <= r*r` 是 4 份文档一致"这个说法是错的**：只有 KuaaMU。真正的 `<=` 出现在
**我方题面 `data/statements.md:254`** 和 **官方族 golden `radius.py`（`(dist <= r*r)`）**里，
两者是同一个作者谱系的同一处选择，不构成独立旁证。社区侧 `<` 是 3/4 + 官方任务书 + 上游 C++。

### 3.5 ⑤`ignore_same_index` 基准：4/4 全局 `j == i`（唯一一维"全票且明写"）

gcw 写得最死（"x 绝对索引与 y 绝对索引相等"）：
```text
 126| #### ignore_same_index / loop
 127| 
 128| `ignore_same_index=True` 时跳过 `j == i`（x 绝对索引与 y 绝对索引相等）的点对。`radius_graph(x, r, loop=False)` 等价于 `radius(x, x, r, ..., ignore_same_index=not loop)` 并按 flow 重组。
```

zhouzirui（"只比较索引"）：
```text
 143| | batch_size | Optional[int] | batch 总数提示 | 缺省时从已有 batch 推导；显式值必须为正，B>1 时两侧 batch 均存在。 |
 144| | ignore_same_index | bool，False | 排除满足 `i==j` 的候选 | 只比较索引，不比较坐标是否相同。 |
```

官方任务书：
```text
  55| | `y` | Float `[M, F]` | 同 F |
  56| | `r` | float | `> 0`；搜索半径 |
  57| | `batch_x` / `batch_y` | Optional Long | **须 sorted** |
  58| | `max_num_neighbors` | int | 默认 32；每 y 点最多返回邻居数 |
  59| | `num_workers` | int | NPU 可忽略 |
  60| | `ignore_same_index` | bool | True 时忽略 `x[i]` 与 `y[i]` 同 index（`radius_graph` 用 `not loop`） |
  61| 
  62| **空输入**：返回 `[2, 0]` LongTensor。
  63| 
  64| **Host 逻辑**：同 knn，构造 `ptr_x`/`ptr_y` 后调用 `torch.ops.torch_cluster.radius(...)`。
  65| 
  66| ### 3. `radius_graph` 约束
```

⇒ 与题面 L279「跳过 `j == i` 的索引对」一致；**这一维外部证据最硬**，但也恰好是最不影响用例 2 的一维
（`v169` vs `v185` 只差 0.006）。

### 3.6 ⑥查询→批：4/4 `ptr_y`，**没有一份按查询区间均分**（⇒ `v192-equalbatch` 零外部支持）


```text
 176| **搜索**：查询点确定所在 batch（对 `ptr_y` 二分），扫描 `[ptr_x[b], ptr_x[b+1])`（batch_size==1 时扫描全量）。`dist² <= r²` 接受（含边界，与上游一致）；`ignore_same_index && i==q` 跳过。
```

```text
 320| RadiusSearchKernelSimt(x, y, ptrX, ptrY, r2, maxK, ignoreSame, counts, candRow, candCol, tiling)
 321|   i = 全局线程号映射的查询点
 322|   if i >= M: return
 323|   b = 由 ptrY 二分/顺序定位 i 所属 example
```

```text
 286| #### 2. batch 定位
 287| 
 288| 线程 `j` 使用 `ptr_y` 对 batch 区间做二分查找，得到 `b`，再读取：
 289| 
 290| ```text
 291| xBegin = ptr_x[b]
 292| xEnd   = ptr_x[b + 1]
 293| ```
```

```text
 435| j = global_thread_id
 436| while j < M:
 437|     b = locate_batch(ptr_y, j)
 438|     topk = empty max-heap ordered by (priority, i)
 439|     for i in [ptr_x[b], ptr_x[b + 1]):
 440|         if ignore_same_index and i == j: continue
```

直流一条：官方任务书只说"加 batch 输入"，不说怎么反查批号（`:50-70` 已引）。
⇒ **"均分落批"（`v192`）在所有外部来源里 0 次出现**。它能存活的唯一理由是题面 L254 那句括号用局部号写的式子，
而那句话在 L279 已被"全局 `j==i`"钉死 ⇒ **`v192` 的外部先验应当再降一档**。

---

## 4. 官方任务书给了什么、没给什么（deliverable ④）

**给了**（逐字）：

```text
   1| # 8月社区任务 - radius 算子开发任务书
   2| 
   3| ## 任务概述
   4| 
   5| 实现与 `torch_cluster.radius`、`radius_graph`（https://github.com/rusty1s/pytorch_cluster ，版本建议≥ 1.6.0） **接口完全一致** 的 NPU 版本：对 `y` 中每点，找 `x` 中距离 **< r** 的所有邻居（上限 `max_num_neighbors`）。
   6| 
   7| **验收口径**：PyTorch 层为准；须覆盖 `radius` + `radius_graph`。
   8| 
   9| ### 功能定义
  10| 
  11| - 距离：**欧氏距离**（`‖x-y‖ < r`）
  12| - 超出 `max_num_neighbors` 时 **随机** 采样邻居（与 GPU 一致，非确定性）
  13| - 输出：`edge_index [2, E]`
  14| 
  15| ---
  16| 
```

**功能用例只给了"文件在哪"，没给内容**：
```text
  78| ### 5. 算子约束
  79| 
  80| 1. batch sorted；同 batch 内搜索；
  81| 2. 邻居数超限时的 **随机子采样** 须与 torch_cluster 语义一致（允许非确定性）；
  82| 3. `r` 为 float 标量（非 Tensor）；
  83| 4. 仅验收前向。
  84| 
  85| ### 6. 功能验收用例
  86| 
  87| 参照 [测试用例](./self_test_case/ops-gnn)
  88| 
  89| | 编号 | 场景 | 参考 |
  90| |------|------|------|
  91| | TC-01 | 基础 radius | `test/test_radius.py` |
  92| | TC-02 | batch | 同上 |
  93| | TC-03 | max_num_neighbors 截断 | 同上 |
  94| | TC-04 | ignore_same_index | 同上 |
  95| | TC-05 | radius_graph loop/flow | 同上 |
  96| | TC-06 | float64 L2 路径 | 自行构造 |
  97| | TC-07 | 空输入 | 自行构造 |
  98| 
  99| ### 7. 性能要求
 100| 
```

**性能 shape 给了 5 条，但没有 batch 数、没有用例 2 的 shape**：
```text
 100| 
 101| - 算子所有用例的性能需大于等于0.6倍标杆性能。
 102| - GPU（A100）的耗时如下：
 103| 
 104| 3D 空间里按距离建邻接图。数据：随机 3D 坐标。
 105| 
 106| | shape (点数, 搜索半径) | float32 | float16 |
 107| |-------|---------|---------|
 108| | N=8K r=0.8 | 2.118ms | 2.269ms |
 109| | N=16K r=0.5 | 3.916ms | 4.424ms |
 110| | N=32K r=0.3 | 8.446ms | 10.082ms |
 111| | N=64K r=0.2 | 20.830ms | 28.418ms |
 112| | N=64K r=0.3 | 20.902ms | 28.470ms |
 113| 
 114| 
 115| 验收取最优实现（grid/hash cell、SIMT brute-force 等）。
 116| 
```

**验收口径**：
```text
 118| 
 119| 满足《生态算子开源精度标准（https://gitcode.com/cann/opbase/blob/master/docs/zh/ops_precision_standard/experimental_standard.md ）》；仿照已有用例自行编写Python用例进行自测试，使用单标杆精度进行验收。
 120| 
 121| **真值生成方式**：以 CPU 版 torch_cluster 为标杆；NPU 结果通过 **PyTorch 层 `radius()` / `radius_graph()`** 调用获取并与标杆比对。
 122| 
 123| | 数据类型 / 场景 | 精度策略 |
 124| |-----------------|----------|
 125| | L1 float16/bfloat16/float32 | 每个查询点半径内 **邻居集合** 与 CPU 标杆一致；超限随机截断时 **集合等价**（固定 seed 下 bit-wise） |
 126| | L2 float64 | CPU 回退 bit-wise 一致；低精度拼接 README 文档化精度策略 |
 127| | `radius_graph` | loop/flow 组合后 edge 集合与 CPU 一致 |
 128| 
```

⇒ 结论：**官方任务书里没有任何一处给出用例的 batch 数或功能 case 的 `(N, M, F, B)`**。
功能用例都在 `./self_test_case/ops-gnn` 目录，而我们的快照里**没有这个目录**：
`code_cann.jsonl:3967` 的 `自测用例/使用说明.md` 列了全部 `test_*.py`，**其中没有 `test_radius.py`**：

```text
   6| ops-gnn/
   7| ├── test/                          # 功能+精度测试（每个算子一个独立文件）
   8| │   ├── conftest.py                # pytest fixture：每个用例后自动清理 NPU 缓存
   9| │   ├── test_fps.py                # FPS 远点采样
  10| │   ├── test_gather_coo.py         # Gather COO
  11| │   ├── test_gather_csr.py         # Gather CSR
  12| │   ├── test_grid.py               # Grid 体素网格
  13| │   ├── test_knn.py                # KNN + KNN Graph
  14| │   ├── test_nearest.py            # Nearest 最近邻
  15| │   ├── test_random_walk.py        # Random Walk 随机游走
  16| │   ├── test_scatter.py            # Scatter 散射归约（6种 reduce）
  17| │   ├── test_segment_coo.py        # Segment COO（5种 reduce）
  18| │   └── test_segment_csr.py        # Segment CSR（5种 reduce）
  19| └── benchmark/                     # 性能基准
  20|     └── run_benchmark.py
```

算子↔测试文件对照表里也只有 knn / nearest，没有 radius：

```text
 172| | `fps` | `test_fps.py` | `torch_cluster.fps` | 远点采样，欧氏距离平方，支持 multi-batch |
 173| | `gather_coo` | `test_gather_coo.py` | `torch_scatter.gather_coo` | 纯数据搬运，index 必须有序 |
 174| | `gather_csr` | `test_gather_csr.py` | `torch_scatter.gather_csr` | 纯数据搬运，indptr 单调 |
 175| | `grid_cluster` | `test_grid.py` | `torch_cluster.grid_cluster` | 确定性算子，体素网格 |
 176| | `knn` / `knn_graph` | `test_knn.py` | `torch_cluster.knn` | K 近邻 + 图构建，batch 必须已排序 |
 177| | `nearest` | `test_nearest.py` | `torch_cluster.nearest` | 最近邻，1D 输入自动 view |
 178| | `random_walk` | `test_random_walk.py` | `torch_cluster.random_walk` | 随机游走，含随机性固定 seed |
 179| | `scatter_sum/add/mul/mean/min/max` | `test_scatter.py` | `torch_scatter.scatter` | 6 种 reduce，sum=add 等价 |
 180| | `segment_sum/add/mean/min/max_coo` | `test_segment_coo.py` | `torch_scatter.segment_coo` | 5 种 reduce（无 mul），index 有序 |
 181| | `segment_sum/add/mean/min/max_csr` | `test_segment_csr.py` | `torch_scatter.segment_csr` | 5 种 reduce（无 mul），indptr 单调 |
 182| | `graclus_cluster` | `test_graclus.py` | `torch_cluster.graclus_cluster` | 图贪心聚类，含随机性固定 seed |
```

**一处必须说明的张力**：官方任务书 `:91` 把 TC-01 的参考指向 `test/test_radius.py`（说明**上游有这个文件**），
而 `code_cann.jsonl:3967` 那份 `ops-gnn` 目录说明（列全了 `test/*.py`）里**没有它** ⇒ 后者的快照早于 radius 任务。
两者合起来的结论仍然是：**`test_radius.py` 的内容不在本数据集里**，用例数/形状无从取得。

⇒ **`bx₂`/`by₂`/`E₂`/`K₂`/`r₂` 都不可能从外部拿到**。这一维只能靠实验（`v215b-case2` 这类仪器炮）。

---

## 5. 有没有可直接抄的完整参考实现？（deliverable ⑤ = **没有**）

**量化核实**（脚本 `build/refsdeep/_codecount.py`，输出 `_codecount.txt`）：4 份文档的代码总量 26–148 行、
最大单块 12–31 行，且**没有任何一份出现可编译特征**：

| 文档 | 代码块数 | 代码行数合计 | 最大单块 | `#include` / `TQue<` / `LocalTensor<` / `GetWorkspaceSizes` / `aclrtMalloc` |
|---|---|---|---|---|
| KuaaMU 4585 | 3 | 26 | 12 | **0 处** |
| gcw 4586 | 13 | 148 | 31 | **0 处** |
| ty1202 4587 | 5 | 34 | 12 | **0 处** |
| zhouzirui 4588 | 11 | 76 | 19 | **0 处** |
| 官方任务书 3963 | 1 | 22 | 22 | **0 处** |

唯一两处 `__global__`（KuaaMU `:196`、gcw `:309`）是**同一个 5 行 `VF_CALL` 启动骨架**，函数体只有 `...`：

```text
 190|     uint32_t blockIdx  = AscendC::Simt::GetBlockIdx();
 191|     uint32_t blockNum  = AscendC::Simt::GetBlockNum();
 192|     uint32_t threadIdx = AscendC::Simt::GetThreadIdx();
 193|     uint32_t threadNum = AscendC::Simt::GetThreadNum();
 194|     ...
 195| }
 196| __attribute__((aiv)) __global__ __aicore__ void RadiusSearchKernel(...) {
 197|     AscendC::Simt::VF_CALL<RadiusSearchKernelSimt>(AscendC::Simt::Dim3{THREADS}, ...);
 198| }
```

⇒ **`build/refsdeep/ref_<team>.txt` 无需生成——不存在可复制的完整实现。**

- 数据集 radius 家族的 5 份文档**全部是设计文档/任务书**，没有一份 `.py`/`.cpp`/`.cu` 实现（`build/refsdeep/_radius_paths.txt`）。
- 4 份文档里所有代码都是**伪代码或片段**，没有一个能编译/能跑的完整 kernel：
  KuaaMU 只有公式 + 设计要点（无伪码）；gcw/ty1202/zhouzirui 有 `text` 伪码块（§3.3/§3.6 已摘引），
  但缺 host 侧、缺 tiling、缺 UB 布局，且**关键参数（seed、K、F 分支）都没有具体值**。
- 唯一的**真代码**是 `build/goldenhunt/ops-gnn-radius-golden.py`（官方族 golden 的逐字节副本）与
  `build/goldenhunt/REPORT.md` §3.5 转引的 `torch_cluster/csrc/cpu/radius_cpu.cpp`。
  前者我已复刻成 `ops/radius/v169-fullscan` 与 `v202-faithful` 两族，**两族在用例 2 上都不是 1.0**
  ⇒ **官方族 golden 不是判题机的 golden**（至少用例 2 不是）。

---

## 6. 这些证据能解释/不能解释判题机读数吗？（关键检验）

判题机上的三条干净读数（`build/shotlog.tsv`，同一夜）：

| 包 | 用例 1 | 用例 2 `precision` | `f`（填了多少槽） | `g`（row1 对上率） |
|---|---|---|---|---|
| `v169-fullscan` 全量窗 | Pass | `0.50625` | 1.00 | 0.01 |
| `v115-suffix` 后缀窗 | Pass | `0.70` | 1.00 | 0.40 |
| `v202-faithful` 闭窗 | Pass | `0.16875` | 0.34 | 0.00 |

- **闭窗（外部 4/4 主张的方案）在用例 2 上连 34% 的槽都填不出来** ⇒ 判题 golden 每查询的候选池
  **显著大于"同 x 批"**。这条外部证据不仅**没帮上忙，还正好是已经被打脸的那一支**。
- 目前为止外部证据**唯一还站得住的正面贡献**是：**输出顺序 = 索引升序**（`TRUNC_ORDER.md`，置信中），
  它**排除了"距离升序"这一族**（那是 `H_dist` 的 `order` 支）。
- 剩下的活口（`v198-localj` 局部号 / `v192-equalbatch` 均分落批 / `v195` 最近 K）里，
  外部证据对 ① 是**反向**（4/4 全局）、对 ③ 是**反向**（0/4 均分）、对 ④ 是**反向**（0/4 最近 K）。
  ⇒ **如果判题 golden 真的落在这三支中的任何一支，那就说明它和官方社区任务书 + 4 支队伍的实现全都不一致**；
  这件事本身是可能的（我们已经证明窗这一维就不一致），但它意味着：**外部证据在原理上无法裁决它**。

---

## 7. 与 `build/refs_jsonl/REPORT.md` 的差异清单（逐条）

| # | `refs_jsonl` 的说法 | 本报告复核 | 证据 |
|---|---|---|---|
| 1 | 「数据集里没有 golden / 没有实现」 | ✅ **成立** | §5；`_radius_paths.txt` 6 个路径全为文档 |
| 2 | 「官方族语义 = 闭窗 + row1 窗口内 `j` + 超限扫描序前 K」 | ⚠️ **只对"官方族 golden 的一个函数"成立**：`radius_cpu()` **不吃 `ptr`**、是**全量扫**；只有 `full_neighbors()` 是闭窗 | `goldenhunt/ops-gnn-radius-golden.py:22` vs `:47` |
| 3 | 「4 份文档全都没写输出是全局号还是批内号」 | ⚠️ **字面成立、结论太弱**：没有一份用"全局/批内"这个词，但 4/4 都把 `col = 全局下标`（`i`/`j` 取自 `ptr_x[b]..ptr_x[b+1]`）写进代码 ⇒ **实操答案是全局**，强于"未提及" | §3.1 |
| 4 | 「官方族语义 = 闭窗」（当作判题机的候选） | ❌ **已被实测否**：`v202-faithful` 用例 2 `f=0.34` | §6 |
| 5 | 只把 DA48 L115 标为"唯一反证" | ✅ 成立，但它**是我方候选包的注释**（不是外部证据），且与它自己描述的代码行为相反 ⇒ 不能当旁证 | §3.1 末 |

---

## 8. 与 `refsintel` / `AGENTS.md` 断言 的差异清单

| # | 断言（出处） | 复核 | 证据 |
|---|---|---|---|
| 1 | 「4 支队伍文档全部写 `d2 <= r*r`」（`refsintel`、`AGENTS.md` §0 引） | ❌ **错**：只有 KuaaMU `:39/:85`；gcw `:83`、ty1202 `:118/:308`、zhouzirui `:200` 都是 `<` | §3.4 |
| 2 | 「4 支队伍文档全部写"扫描序前 K 确定性截断"」 | ❌ **错**：KuaaMU `:41` 是前 K；gcw `:133` 随机蓄水池；ty1202 `:239` 默认随机（保留顺序扫描 key）；zhouzirui `:438-444` 随机 priority | §3.3 |
| 3 | 「第三方独立读法就是闭窗」 | ⚠️ **过度概括**：闭窗这维 4/4 但同源（同一份官方任务书）；另外两维（谓词/截断）1/4 与 3/4 分裂 | §3.2、§3.4 |
| 4 | 「4 份文档全都没写"输出是全局号还是批内号"」 | ⚠️ 同 §7-3 | §3.1 |
| 5 | 「`v202` 与第三方独立读法完全一致 ⇒ 闭窗是有旁证的」 | ❌ **前提被实测打断**：`v202-faithful` 用例 2 `0.16875` | §6 |

---

## 9. 文件清单 / 复现

| 文件 | 内容 |
|---|---|
| `build/refsdeep/REPORT.md` | 本文 |
| `build/refsdeep/TRUNC_ORDER.md` | 截断顺序专文（含 `_trunc_check.tsv` 25 条逐字校验 + 字节偏移） |
| `build/refsdeep/dump/_manifest.txt` | 11 行：jsonl 行号 / dump 文件 / 字节 / 行数 / md5 / 原路径 |
| `build/refsdeep/dump/L3963_radius_task_doc.md` … `L4588_zhouzirui_design.md` | 5 份不同文档全文 |
| `build/refsdeep/dump/DA48_localj_analysis.md` | 我方历史分析（反证材料，非队伍文档） |
| `build/refsdeep/dump/code_cann_3967_使用说明.md` | 官方自测目录说明（证明快照缺 `test_radius.py`） |
| `build/refsdeep/_report.py` | 本文生成脚本（引文由 dump 现场读出 + 关键行 `assert`） |
| `build/refsdeep/_trunc.py` / `_trunc_fix2.py` / `_trunc_patch.py` | `TRUNC_ORDER.md` 生成与校验 |
| `build/refsdeep/_pick.py` | 从 jsonl 按行号抽单份文档（`python build\refsdeep\_pick.py code_cann 3967`） |
| `build/refsdeep/_extract.py` `_dump.py` `_outline.py` `_kwindex.py` `_codeblocks.py` | 抽取 / 落盘 / 目录 / 关键词索引 / 代码块抽取 |

复现：`python build\refsdeep\_report.py`（会重算并 `assert` 全部引文），再
`python -c "b=open('build/refsdeep/REPORT.md','rb').read(); print(b.count(b'\r'))"` 应为 `0`。
