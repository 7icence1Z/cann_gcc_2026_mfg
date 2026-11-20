# 算子库 JSONL 数据集勘察报告（服务 04 Radius）

- 生成时间：2026-11-18 00:2x（本机）
- 数据集：`refs/算子库_JSONL数据集/算子库_JSONL/`（`catalog.json` 记 `generated 2026-11-17 21:39`，`source_lib = 算子库（只读转换，库零改动）`，`analysis_docs=179`、`source_files=24846`）
- 勘察脚本：`build/refs_jsonl/`（`probe_schema.py`、`scan_meta.py`、`scan_kw2.py`、`scan_kw3.py`、`kw_table.py`、`sub.py`、`ctx.py`、`rng.py`、`sem.py`、`filter2.py`、`filter3.py`）
- 纪律：全部按行 `readline()` 流式读 + `errors='replace'`；`code_cann.jsonl` 157 MB 从未整文件 `read()`；未提交、未改 `ops/radius/`。

---

## 0. 一眼三条（详细论证见 §1–§3）

**① 结构一句话**：`catalog.json` 记 25025 条内容；`index.jsonl`（25025 行）是**元数据 + 120 字 `summary` 的索引表**，`code_*.jsonl`（24846 行）+`docs_analysis.jsonl`（179 行）是**同一批 `id` 的全文表**，两边按 `id = sha1(path+content)[:12]` **精确一一对应**（24846/24846 与 179/179 都对得上），所以在 `index.jsonl` 上用 `summary` 预筛、再回大表按 `id` 取 `content` 是完全可行的。

**② 关键词检索结果**：全库只有 **11 个不同的 radius 家族路径（每个存两份：全文行 + 索引行）**，**全部是 `.md` 文档**——1 份官方任务书、4 份参赛队设计文档、1 份官方用例使用说明、1 份第三方逐行对照、2 份 ball_query README。**没有任何 `op_kernel/radius.*`、没有任何 `radius.py`/`golden.py`、没有任何 `.py` 实现。**

**③ 最重要的结论（没有 golden）**：
1. **数据集里没有 radius 的参考实现/黄金真值。明确是「没有」。**（§3.1 有 5 条相互独立的否证证据）
2. 与题面逐点对照后，**能确认的只有"官方族语义"**：闭窗 `[ptr_x[b], ptr_x[b+1])`、`row1` 取窗口内的 `j`（合同里写成 `j ∈ [ptr_x[b], ptr_x[b+1])`，按此即全局号；但**没有一份文档显式声明"全局/批内"**，这与 `refsintel` 的结论一致）、超限按**扫描序前 K** 截断；`(-1,-1)` 填充、`[M,K,2]` 输出、`r=0` 语义**在本数据集里一个字都没有**。
3. **对"用例 2 语义"没有任何能直接裁决的东西。** 结构性理由先摆出来：这个赛事族验收用的是**集合等价**（任务书 **L125/L172**）、输出是**变长 `[2,E]`**（L13），**它整个设计里就没有"K 槽序"这个概念**；而我们的判题是定长 `[M,K,2]` 逐元素比对 ⇒ 就算把这里的 golden 原样搬来也裁不了我们争的那件事（详见 §3.3）。尽管如此，还是挖到一条**方向性旁证**：`docs_analysis.jsonl:48` 第 115 行记录了一段第三方 kernel 注释，称「golden 口径是 `row1` 写**批内**局部索引 `j - ptr_x[b]`」——这是全库**唯一**把"批内局部号"与"golden"绑在一起的文字，且与我们 `v198-localj` 同向；但它只是**一句注释**（同段代码写的是全局号），**不是 oracle**。

---

## 1. ① 结构与 schema

### 1.1 文件清单（实测行数 / 字节）

| 文件 | 行数 | 字节 | 角色 |
|---|---|---|---|
| `catalog.json` | 875 B | — | 顶层清单：`generated`、`source_lib`、`counts{analysis_docs=179, source_files=24846}`、说明（我方源码已移回 `桌面\其他比赛\`，本库只留"大佬代码 + 全部 AI 分析文档"） |
| `index.jsonl` | 25025 | 12,944,146 | 索引行：元数据 + `summary`（≈120 字），**无 `content`** |
| `code_cann.jsonl` | 16690 | 157,766,486 | 官方/大佬 CANN 源码与文档全文 |
| `code_s5s6_2024.jsonl` | 5749 | 36,489,408 | 2024/2025 赛季提交 |
| `code_elec.jsonl` | 1396 | 17,685,732 | 电力专场（我方上届项目）提交与分析 |
| `code_skill.jsonl` | 1011 | 10,865,739 | skill / 规则类 |
| `docs_analysis.jsonl` | 179 | 5,914,802 | 我方 179 篇逐行对照分析（`doc_no` 1..179） |
| 合计 | **50050 行** | 241.6 MB | 内容行 25025 + 索引行 25025 |

### 1.2 每类文件首行 schema（只读第 1 行，值只记类型/长度/前 40 字）

公共字段（三类都有）：`id:str`(12 位 hex)、`category:str`、`season:str`、`team:str`、`operator:str`、`path:str`、`file:str`、`lang:str`、`lines:int`、`bytes:int`。

| 文件 | 键数 | 差异 |
|---|---|---|
| `code_*.jsonl` | 11 | 公共 10 键 + `content:str`（`category='source_code'`；`operator` 是粗标签，`官方参考/大佬研究/**` 下全是 `'究'`，**别拿它当算子名，用 `path`/`file`**） |
| `docs_analysis.jsonl` | 12 | 公共 10 键 + `doc_no:int` + `content:str`（`category='analysis_doc'`，`season='项目'`） |
| `index.jsonl` | 12 | 公共 10 键 + `summary:str`（实测 120 字截断）+ `doc_no`（有的行是 `None`）；**无 `content`** |

`id` 口径（实测验证）：`id = sha1(path + content)[:12]` ⇒ **同一文件内容换目录就换 id**（例：`radius_task_doc.md` 在两份"大佬研究"镜像目录里是 `ce9b5f576971`（`code_cann:3963`）与 `6d3da01e6198`（`code_cann:6914`），内容逐字相同、id 不同）。

### 1.3 `index.jsonl` ↔ `code_*.jsonl` 的关系（有 id 就能直接 join）

- `index.jsonl` 25025 行 ↔ 内容行 25025 行（`24846 code + 179 docs`）**一一对应，按 `id` 精确命中**：代码 id 覆盖 24846/24846，文档 id 覆盖 179/179。
- 全库 **唯一 id 25000**：其中 **25 个 `id` 同时出现在 `code_*.jsonl` 与 `docs_analysis.jsonl`**（内容行 24846+179=25025，25025−25000=25 即为重复），这 25 个 id 在 `index.jsonl` 里也各出现两行。
- radius 家族实测（`build/refs_jsonl/entries.tsv` 反查）：每个 radius 文档 id 恰好 **2 行**（1 行全文 + 1 行索引），例如 `9b502684d301` = `code_cann.jsonl:4585` + `index.jsonl:6160`（两边 `bytes` 都是 21753）。

### 1.4 「用 `docs_analysis` 式摘要表先预筛」可行性判定：**可行，但有盲区**

- 可行：`index.jsonl` 12.9 MB，一行一个 `summary`（≈120 字），流式扫一遍 ≈1.5 s（实测全库 6 文件 4.4 s）。先按 `path`/`summary` 关键词筛出候选 `id`，再只打开对应 `code_*.jsonl` 取 `content`，可以把 157 MB 的检索成本压到"命中行"级别。
- **盲区（必须知道）**：`summary` 只有 120 字，且不保证包含 `ptr_x`/`ignore_same_index` 这类小写标识符——本次 radius 家族里 `ignore_same_index`、`max_num_neighbors`、`ptr_x` 在 `index.jsonl` 里**命中 0 次**（只在 `code_*.jsonl` 命中）。⇒ **结构级/大词（算子名、文件名）可以先预筛；语义级小词必须回大表全文扫。**
- 另一条更省力的路：`docs_analysis.jsonl` 只有 5.9 MB/179 行，**直接整份流式扫**比走索引更快、更准（本报告的 `docs_analysis:48` 就是这样找到的）。

---

## 2. ② 关键词检索

### 2.1 方法

单遍流式：`for raw in f: o=json.loads(raw.decode('utf-8','replace')); text=content or summary; low=text.lower()`，**大小写不敏感子串**匹配。三轮：
- 第 1 轮（`scan_meta.py`）：结构词 + 基础词（radius/neighbor/knn/ptr_x/pointcloud/BallQuery…）；
- 第 2 轮（`scan_kw2.py`）：**实现级**词（`radius_cpu`/`radius_cuda`/`test_radius`/`def radius`/`argsort`/`topk`/`first_k`/`cdist`/`golden`/`pointnet`/`dgcnn`/`voxel`…）；
- 第 3 轮（`scan_kw3.py`）：**中文**词（扫描序/前 K/批内/半径/近邻/点云/`(-1,-1)`/判题/对拍…）。

### 2.2 关键词覆盖表（记录数，`kw_table.py` 实测；含镜像重复）

| 关键词 | 合计 | docs | elec | cann | s5s6 | skill | index |
|---|---|---|---|---|---|---|---|
| `radius` | 80 | 19 | 20 | 27 | 0 | 2 | 12 |
| `neighbor` | 67 | 0 | 8 | 52 | 2 | 5 | 0 |
| `neighbour` | 3 | 0 | 1 | 1 | 0 | 1 | 0 |
| `knn` | 57 | 1 | 0 | 52 | 0 | 0 | 4 |
| `ptr_x` | 17 | 1 | 0 | 16 | 0 | 0 | 0 |
| `ptr_y` | 18 | 0 | 0 | 18 | 0 | 0 | 0 |
| `ignore_same_index` | 10 | 0 | 0 | 10 | 0 | 0 | 0 |
| `max_num_neighbors` | 10 | 0 | 0 | 10 | 0 | 0 | 0 |
| `test_radius` | 10 | 0 | 0 | 10 | 0 | 0 | 0 |
| `radius_cpu` | 8 | 0 | 0 | 8 | 0 | 0 | 0 |
| `radius_graph` | 16 | 0 | 0 | 10 | 0 | 0 | 6 |
| `torch_cluster` | 74 | 0 | 0 | 52 | 0 | 0 | 22 |
| `point cloud`（带空格） | 15 | 0 | 5 | 10 | 0 | 0 | 0 |
| `fps` | 21 | 1 | 1 | 15 | 0 | 0 | 4 |
| `grid_cluster` | 17 | 0 | 0 | 11 | 0 | 0 | 6 |
| `ball_query` | 7 | 0 | 0 | 6 | 0 | 1 | 0 |
| `ballquery` | 6 | 1 | 1 | 2 | 0 | 0 | 2 |
| `chamfer` | 4 | 1 | 0 | 2 | 0 | 1 | 0 |
| `poisson` | 11 | 6 | 3 | 0 | 0 | 0 | 2 |
| `golden.py` | 148 | 1 | 0 | 103 | 14 | 15 | 15 |
| `first_k` | 11 | 0 | 0 | 8 | 0 | 3 | 0 |
| `扫描序` | 6 | 0 | 0 | 6 | 0 | 0 | 0 |
| `前 K` | 153 | 3 | 1 | 133 | 0 | 13 | 3 |
| `(-1,-1)` | **1** | 0 | 0 | 1 | 0 | 0 | 0 |

**扫描过但 0 命中的关键词（"没有"就是实测没有）**：`pointcloud`、`point_cloud`、`radiussample`、`radius_sample`、`furthestpoint`、`furthest_point`、`局部号`、`全局号`。
（`pointcloud`/`point_cloud` 全 0，但 `point cloud` 带空格有 15 条；`furthest_point` 全 0，但概念以 `fps`(21)/`最远点`/`farthest`(4) 出现。）

**唯一的 `(-1,-1)` 命中** 是 `code_cann.jsonl:8649`（`ops-solver/docs/QUICKSTART.md`，72846 B），与 radius 无关（讲求解器 padding）。⇒ **本数据集里没有任何 radius/邻居类记录写过 `(-1,-1)` 填充语义。**

### 2.3 命中明细表（radius 家族，按"路径"去重后 11 条）

分类口径：**题库实现** = 平台题库里的官方/参考实现；**官方黄金参考** = golden/impl 级可执行真值；**参赛队提交** = 队伍自己的设计/代码；**官方文档** = 任务书/用例说明；**第三方分析** = 我方或他人写的对照笔记。

| # | 文件:行号 | id | 字节 | 文件 | 分类 | 关键片段（真实行号） |
|---|---|---|---|---|---|---|
| 1 | `code_cann.jsonl:3963` | `ce9b5f576971` | 7708 | `cann-ops-competitions/…/docs/202608/radius_task_doc.md` | **官方文档（任务书）** | L5「对 `y` 中每点，找 `x` 中距离 **< r** 的所有邻居（上限 `max_num_neighbors`）」；L11「欧氏距离（‖x-y‖ < r）」；L13「输出：`edge_index [2, E]`」；L60「`ignore_same_index` … 忽略 `x[i]` 与 `y[i]` **同 index**」；L64「Host 逻辑：构造 `ptr_x`/`ptr_y` 后调用 `torch.ops.torch_cluster.radius(...)`」；L91–97「TC-01～TC-07 参考 `test/test_radius.py`」；L152「参考资料 `torch_cluster/radius.py`、`csrc/cpu/radius_cpu.cpp`、`csrc/cuda/radius_cuda.cu`」 |
| 2 | `code_cann.jsonl:6914` | `6d3da01e6198` | 7708 | 同上（`promax` 镜像目录） | 官方文档（同一份，id 因路径不同而不同） | 同上 |
| 3 | `code_cann.jsonl:4585` | `9b502684d301` | 21753 | `tasklist/08-7-radius/KuaaMU/docs/design.md` | **参赛队提交（设计文档）** | L36「关键语义（已对照参考源码与官方 `test/test_radius.py` 逐一核对）」；L38「`edge_index[0]=y 查询点索引`，`edge_index[1]=x 中邻居索引`」；L39「`Σ(x-y)² <= r·r`（**含边界**）」；L41「超限时按**扫描顺序前 K 个**确定性截断（**与 torch_cluster CPU/CUDA 参考一致**）」；L84–86 合同块「`j ∈ [ptr_x[b], ptr_x[b+1])` / `dist2 <= r²` / `(ignore_same_index==false 或 j != i)`」 |
| 4 | `code_cann.jsonl:7536` | `5cea26955c7e` | 21753 | 同上（`promax` 镜像） | 同上 | 同上 |
| 5 | `code_cann.jsonl:4586` | `f50b26256f34` | 31048 | `tasklist/08-7-radius/gcw_HFxe2py0/docs/design.md` | **参赛队提交（设计文档）** | L26–28 三层实现表：「Python 宿主 `torch_cluster/radius.py`」「CPU `csrc/cpu/radius_cpu.cpp`：nanoflann KD-tree `radiusSearch(sorted=false)`」「GPU `csrc/cuda/radius_cuda.cu`：每查询点一线程，`dist < r*r` 判定，写 `[M×max_num_neighbors]` 缓冲，`masked_select` 压缩为 `[2,E]`」；L82–84 合同块「`j ∈ [ptr_x[b], ptr_x[b+1])` / `‖x_j-y_i‖² **<** r² / `j != i`」；L132「命中数 ≤ max：全部返回（**按 x 扫描序写入，顺序确定**）」；L138「可切换为"确定性截断"（与当前 master 分支 `break` 语义一致）」 |
| 6 | `code_cann.jsonl:7537` | `d06fd1914165` | 31048 | 同上（`promax` 镜像） | 同上 | 同上 |
| 7 | `code_cann.jsonl:4587` | `6458186e7c51` | 24555 | `tasklist/08-7-radius/ty1202/docs/design.md` | **参赛队提交（设计文档）** | L239「任务书要求随机截断，但**当前上游 CUDA 源码采用顺序扫描并保留前 K 个命中点**，两者存在语义差异」；L308「最终只在 `dist2 < r²` 时判为邻居，**严格保留边界语义**」；L444「TC-11 临界半径 `dist<r`/`==r`/`>r` ⇒ 严格小于语义」 |
| 8 | `code_cann.jsonl:7538` | `08588fc4df49` | 24555 | 同上（`promax` 镜像） | 同上 | 同上 |
| 9 | `code_cann.jsonl:4588` | `00b4c587b848` | 40899 | `tasklist/08-7-radius/zhouzirui/docs/design.md` | **参赛队提交（设计文档）** | L32「**上游 1.6.3 CUDA 超过 K 时按扫描顺序保留前 K，并非随机**」；L55「RQ-05 超过 K 时随机无放回采样：Philox priority top-K，**不按遍历顺序截断**」；L200「距离判定严格 `d²(i,j) < r²`，边界 `d(i,j)=r` 不入边」；L495「或按遍历顺序截前 K」；L497–500「测试侧实现同一 Philox priority 规则的 CPU 随机 golden … 上游旧截断仅用于非截断候选集合参考，**不能作为随机真值**」 |
| 10 | `code_cann.jsonl:7539` | `29ec75fd005d` | 40899 | 同上（`promax` 镜像） | 同上 | 同上 |
| 11 | `docs_analysis.jsonl:48` | `e61146270fbb` | 23860 | `逐行对照_大佬代码\48_我方radius与poisson逐行.md`（`index.jsonl:48` 同 id） | **第三方分析（我方写的）** | L115「【注释与代码矛盾①】**radius row1 索引口径**：注释说"row1 写批内局部索引 `j - ptr_x[b]`"，代码实际写 `jg = p + i`（全局索引）到 `dst1`。**注释描述的是 golden 口径**，代码写的是全局 `j`」；L103「tiling 结构体把 `r2` 放首字段 … 被截断会静默变成零命中」 |

补充（同一家族的邻居/点云记录，均 `.md`，**无实现**）：

| 文件:行号 | 字节 | 路径 | 说明 |
|---|---|---|---|
| `code_cann.jsonl:3967` | 7600 | `docs/202608/self_test_case/ops-gnn/使用说明.md` | 官方自测用例总说明：L6–21 目录结构列出 **10 个 test 文件**（`fps/gather_coo/gather_csr/grid/knn/nearest/random_walk/scatter/segment_coo/segment_csr`）——**没有 `test_radius.py`** |
| `code_cann.jsonl:4796` | 9999 | `tasklist/09-36-knn-950/hyjw6/docs/design.md` | KNN：L80「欧氏模式按平方距离排序 … 稳定比较键为 `(distance,index)`」；L94 输出固定 `[2,M*k]`（knn 是**按距离**，与 radius 的"按扫描序"正相反） |
| `code_cann.jsonl:4793` | 18471 | `tasklist/09-34-fps-950/dy_dessert/docs/design.md` | FPS 远点采样（`ptr` + 全局点下标 `[K]`） |
| `code_cann.jsonl:4794` | 25591 | `tasklist/09-34-fps-950/gcw_i0yFZkCV/docs/design.md` | FPS（含"对拍"章节） |
| `code_cann.jsonl:4795` | 74609 | `tasklist/09-35-grid_cluster-950/2403_87496454/docs/design.md` | grid_cluster（体素） |
| `code_cann.jsonl:15616` | 4609 | `ops-math/conversion/ball_query/README.md` | 官方 BallQuery：L70/77 环形半径 `min_radius`/`max_radius`；L97「输出 idx 的 dtype 固定为 INT32，shape 为 `(M,B,sample_num)`」；**L90–102 约束全表里没有"不足 `sample_num` 时填什么"** |
| `code_cann.jsonl:15955` | 4203 | `ops-math/conversion/stack_ball_query/README.md` | 同上（stack 版） |
| `code_cann.jsonl:16113` | 113474 | `ops-math/docs/zh/op_list.md` | 官方算子总表（3261 行），含"半径/近邻/邻居索引"字样 |

### 2.4 分类结论

- **题库实现：0 条。**
- **官方黄金参考（golden/impl）：0 条。**
- **参赛队提交：8 条**（4 份 `design.md` × 2 镜像副本），全部是设计文档，**没有一行 kernel 代码**。
- **官方文档：3 条**（任务书 ×2 副本 + 自测用例使用说明）。
- **第三方分析：1 条**（`docs_analysis:48`，我方上届写的对照笔记）。

> 关键：`tasklist/08-7-radius/` 下的 `<team>/` 目录**只有 `docs/design.md` 一个文件**（4 个队全是），说明该仓库快照只收了"评审通过的设计文档"，**实现代码在个人仓、不在本库**。

---

## 3. ③ 结论（最重要）

### 3.1 有没有 Radius 参考实现/黄金真值？——**没有。**

五条相互独立的否证（都可复现）：

1. **路径级**：全库正则 `radius`（不区分大小写）只命中 **11 个不同路径**（见 §2.3），全部 `.md`；`op_kernel/`、`op_host/`、`csrc/` 下一个都没有。
2. **扩展名级**：这 11 条路径的 `lang` 全是 `md`；全库 `.py` + `radius` 同现的只有 `docs_analysis:48`（分析文字里提到 `radius.py`），**不是 `radius.py` 本体**。
3. **实现级关键词**：`radius_cpu`(8 条)、`radius_cuda`(10 条)、`def radius`(6 条)、`test_radius`(10 条)、`radius_graph`(16 条) 的**全部命中**都落在同一批 `.md` 里（任务书 + 4 份设计文档），是"引用/签名"不是"实现"（`def radius(` 的 6 条全是任务书与设计文档里贴的 Python 接口声明，不是可执行文件）。
4. **官方用例集快照**：`docs/202608/self_test_case/ops-gnn/使用说明.md`（`code_cann:3967`）列的 10 个 test 文件里**没有 `test_radius.py`**；任务书 L87/L91–97 却把验收指向 `test/test_radius.py` ⇒ 该文件在**这份快照里根本不存在**，其 golden 自然也不在。
5. **`(-1,-1)`/`[M,K,2]` 级**：全库 `(-1,-1)` 只有 1 条（`ops-solver/docs/QUICKSTART.md`，无关）；`[M, K, 2]`/`[M,K,2]` **0 条**。⇒ 我们这道 `04 Radius` 的**稠密输出题面本身**在这个数据集里没有对偶物，更谈不上它的 golden。

**⇒ 结论：数据集提供不了判题机的 oracle。它与 AGENTS.md §0 教训 5 一致：判题机那份 `radius.py::impl` 没有任何公开出处。**

### 3.2 题面七要素逐点对照（数据集能核的只有 5 项，且都属于"官方族"，不是判题 golden）

| 题面要素 | 数据集证据 | 与题面/我方实现的关系 |
|---|---|---|
| `ignore_same_index` 跳过 `j==i` | 任务书 L60「忽略 `x[i]` 与 `y[i]` **同 index**」；gcw L84/L128「跳过 `x` 绝对索引与 `y` 绝对索引相等」；KuaaMU L86「`j != i`」 | **一致，且都是"全局号"**⇒ 支持题面 L543 的钉死口径（`v202` 那套），**不支持**「批内偏移剔除」 |
| `ptr_x`/`ptr_y` 批指针 | 任务书 L64「构造 `ptr_x`/`ptr_y` 后调 `torch.ops.torch_cluster.radius`」；gcw L34/L124；KuaaMU L84；zhouzirui L366（允许相邻相等=空批） | **一致**：族内标准是**闭窗** `[ptr_x[b], ptr_x[b+1])`、且只搜同 batch |
| 扫描序前 K（非距离） | gcw L41「按扫描顺序前 K 个确定性截断，与 torch_cluster CPU/CUDA 参考一致」；ty1202 L239「上游 CUDA 源码采用顺序扫描并保留前 K 个命中点」；zhouzirui L32「上游 1.6.3 CUDA 超过 K 时按扫描顺序保留前 K，并非随机」 | **一致**：三份独立文档 + 任务书都说"扫描序"⇒ **对 `v195`（按距离取 K 近）是负向证据**；对照：`knn` 才是按 `(distance,index)` 排序（`code_cann:4796` L80–81） |
| `(-1,-1)` 填充 | **0 条记录**（唯一 `(-1,-1)` 命中在无关的 solver 文档） | **无法核对**，只能靠题面（题面 L544 一类表述） |
| `row1` 坐标系：全局 `j` vs 批内 `j-px[b]` | **没有任何一份文档显式声明**：任务书 L13 只写 `edge_index [2,E]`；KuaaMU L38 写「`edge_index[1]=x 中邻居索引`」、gcw L87 写「`edge_index[1]=j`（x 索引）」而 `j` 在合同里取 `[ptr_x[b], ptr_x[b+1])`（⇒ 按定义是全局号，但**没写出来**）。**唯一把"批内局部号"与"golden"绑在一起的是 `docs_analysis:48` L115 的一句注释** | **无法核对**（与 `refsintel` 结论一致：`row1` 拿不到外部旁证，`v198` 仍是纯假设） |
| 距离判据 `<` vs `<=` | **数据集自相矛盾**：任务书 L5/L11「`< r`」；gcw L83「`< r²`」；ty1202 L308/L444「严格小于」；zhouzirui L200「`d=r` 不入边」；但 **KuaaMU L39/L85「`<=`，含边界」** | **不能用来裁决**；且用例 2 填充率 99.4% ⇒ 半径判据几乎不生效（AGENTS.md 已定），这一维本来就不值钱 |
| 超限截断：随机 vs 扫描序 | **任务书 L12「超出 `max_num_neighbors` 时随机采样邻居（与 GPU 一致，非确定性）」、L81「随机子采样须与 torch_cluster 语义一致（允许非确定性）」、L172「集合等价而非 edge 顺序一致」** vs **三份队伍文档说上游 CUDA 是确定性的"扫描序前 K"**（gcw L41、ty1202 L239、zhouzirui L32） | **数据集内部就打架**：官方说随机，队伍说上游是确定性。两边都不能裁决我们的槽序问题（见 §3.3） |

> ⚠️ **与 `refsintel` 的两处口径差异（以逐行引文为准，我这边每条都带行号）**：
> ① refsintel 记「4 份文档都写边界 `d2 <= r*r`」，但逐行读原文只有 **KuaaMU** 写 `<=`（L39、L85，还特意注"含边界"），**gcw L83 / ty1202 L308 / zhouzirui L200 都写 `<`**（ty1202 还说"严格保留边界语义"、zhouzirui 说"`d(i,j)=r` 不入边"）⇒ 这一维库内**确实自相矛盾**，不能当"4 队一致"用。
> ② refsintel 记「4 份文档都没写全局/批内号」——这条我复核**同意**（见上表 `row1` 行）。

### 3.3 这个数据集对「用例 2 语义」有没有任何能**直接裁决**的东西？——**没有；但有一条方向性旁证**

**答：无。** 逐条排查了三种能被称作"直接裁决"的东西：

| 想找的裁决物 | 结果 |
|---|---|
| 某个 golden 用**批内局部号** | **只有一句注释**：`docs_analysis.jsonl:48` L115——某第三方 kernel 注释称「row1 写批内局部索引 `j - ptr_x[b]`」，同段代码却写全局 `jg = p + i`；我们当时的判词是"注释描述的是 golden 口径"。**注释 ≠ oracle，且那份 kernel 不在本数据集里**（本库只有这段分析文字）。 |
| 某个 golden 用**闭合窗** | 4 份设计文档 + 任务书**一致写闭窗** `[ptr_x[b], ptr_x[b+1])`（`refsintel` 独立得出同一结论）。**但它在用例 1 上与"全量扫"逐元素等价**：00:00 尺子实测 `bx₁=by₁=1`（单批 ⇒ 闭窗 `[0,n)` = 全量），`build/v173bug/b1_cellcmp.log` 又在本地 502 条 `B==1` 用例上给出 `cellA==cellB==cellC` **502/0**；而 `v169`（全量窗）用例 1 Pass ⇒ **闭窗包在用例 1 上构造性 Pass，`v173` 的 `0.95854` 只能判该包本身不干净**（AGENTS.md 2026-11-18 00:14 已推翻旧结论）。⇒ 这些文档只能说明"官方族怎么想"，**不能裁决用例 2**（用例 2 才是它们与全量扫分岔的地方）。 |
| 某个 golden 用**距离排序的 K** | 4 份文档一致说"扫描序前 K（上游 CUDA 行为）"，**没有任何一条说按距离**；`knn` 才按距离。⇒ 反向支持"不是距离排序"，同样不是裁决。 |

**还有一条更根本的否证（比上面三条都硬）**：这个数据集/这个赛事族的**验收口径与我们的判分口径根本不是一回事**——

- 官方任务书 **L121**「真值生成方式：以 **CPU 版 torch_cluster 为标杆**」；
- **L125** 精度策略：「每个查询点半径内的**邻居集合**与 CPU 标杆一致；超限随机截断时**集合等价**（固定 seed 下 bit-wise）」；
- **L172**「超限随机采样导致浮点验收用**集合等价**而非 **edge 顺序一致**」；
- 输出是 **`edge_index [2, E]`**（L13），**E 随输入变化**、**没有 K 槽位**。

⇒ 这个族在**设计上就对顺序不敏感**（集合判等 + 变长输出），而 `cannjudge` 的 04 Radius 是**定长 `[M,K,2]` + 逐元素比对**（`precision` 必须 1.0）。**即使把这份数据集里的 golden 原样搬来判我们的输出，它也没有"槽序"这个概念，裁不了我们争的那件事。** 这就是"没有能直接裁决『用例 2 语义』的东西"的**结构性理由**，而不是"恰好没找到"。

**唯一值得拿去改先验的一条**（写给 lead 的判读）：
- `docs_analysis:48` L115 说明：**至少有一个写过 radius 的队伍，在其 kernel 注释里把"批内局部索引"记成 golden 口径**。这与 `v198-localj` 同向，且来源与我方假设**无关**（不是我们自己的推理），可作为 `v198` 的**弱旁证**（先验略升），但**绝不能当证据用**——它是被同一份文档判为"注释与代码矛盾"的那句注释。
- 同时 `ty1202:239` / `zhouzirui:32`（两份独立队伍文档）明确指出**"上游 torch_cluster CUDA 超限时按扫描序保留前 K"** ⇒ `v195`（距离取 K 近）在"判题 golden 抄上游"这一支上的先验应**下调**；而 `v115`（扫描序前 K）这一支与上游一致，因此 0.70 的残差**更可能来自"坐标基/落批"而不是"选哪 K 个"**。

### 3.4 如果"没有 golden"，三条最接近的邻居/点云记录（按参考价值排序）

1. **`code_cann.jsonl:4586`**（`f50b26256f34`，31048 B）`tasklist/08-7-radius/gcw_HFxe2py0/docs/design.md` —— 4 份里最完整的一份：三层实现对照（Python/CPU/GPU 各自语义）、形式化合同（L82–85）、超限语义（L132–138）、tiling/kernel 伪码（L240–345）。**本合同 = 闭窗 + `<r²` + 全局 `j` + 扫描序**。
2. **`code_cann.jsonl:4588`**（`00b4c587b848`，40899 B）`…/08-7-radius/zhouzirui/docs/design.md` —— 唯一详细写了"**随机截断 golden 该怎么造**"的文档（L481–500：Philox priority top-K、CPU 侧 golden、`(seed,base_offset,j,i)` counter、固定 seed bit-wise），并明确「上游旧截断**不能作为随机真值**」。若将来要自己造对拍器，这是模板。
3. **`code_cann.jsonl:4585`**（`9b502684d301`，21753 B）`…/08-7-radius/KuaaMU/docs/design.md` —— 唯一把"**扫描序前 K 与 torch_cluster 参考一致**"（L41）和"`<=` 含边界"（L39）写在一起的一份，正好是 §3.2 那张矛盾表的另一半。

（第 4 名 `code_cann.jsonl:4587` ty1202，24555 B：给出"上游 = 顺序扫描保留前 K"的最直白一句话 + TC-11 临界半径用例设计。）

---

## 4. 给 04 Radius 的可执行结论（不含猜测）

1. **别指望这个数据集出 oracle**：它连 `test_radius.py` 都没有，`[M,K,2]`/`(-1,-1)` 一次都没出现过。它能提供的只有"官方族语义"（**且这份语义在用例 1 上与全量扫逐元素等价，502/0 实测 ⇒ 用例 1 对它零信息**；旧结论"官方族与用例 1 冲突"已于 2026-11-18 00:14 推翻）。
2. **`v198-localj` 的旁证 +1**（comment 级，`docs_analysis:48` L115 —— 全库**唯一**把 `row1` 局部号与 golden 绑在一起的文字）；**`v195-nearestk` 的上游依据 −1**（三份独立队伍文档说上游是扫描序前 K；且 `knn` 才是按距离）。**两条都只是方向，不是判据。**
3. **`(-1,-1)` 填充、`r=0`、空批、`int64` 这四条契约在本数据集里查无对证**，继续按题面执行；`<` 与 `<=` 在库内自相矛盾（KuaaMU `<=` vs 其余 `<`），不要拿它当依据。
4. **这份数据集对"槽序/坐标系"结构性无用**：它的验收口径是集合等价 + 变长 `[2,E]`（任务书 L121/L125/L172），根本没有"第 k 个槽"的概念。⇒ **再翻也不会翻出能裁决 `v202-faithful` vs `v198-localj` 的东西**；要裁决只能靠判题机一次 `precision = 1.0`，或去 `cann-ops-competitions` 的 PR/个人仓（本库快照不收实现）。

---

## 5. 复现命令（全部在 `D:\cann_gcc_2026_mfg`）

```powershell
$env:PYTHONIOENCODING="utf-8"
python build\refs_jsonl\probe_schema.py        # 各文件首行 schema -> schema_probe.txt
python build\refs_jsonl\scan_meta.py           # 单遍扫描 -> entries.tsv / kw_hits.tsv / scan_summary.txt
python build\refs_jsonl\scan_kw2.py            # 实现级关键词 -> kw_hits2.tsv
python build\refs_jsonl\scan_kw3.py            # 中文关键词 -> kw_hits3.tsv
python build\refs_jsonl\kw_table.py            # 覆盖表（本报告 §2.2）
python build\refs_jsonl\sub.py "(-1,-1)"       # 子串直查（pattern 含逗号也能用）
python build\refs_jsonl\ctx.py code_cann.jsonl:4586 --maxfull 40000
python build\refs_jsonl\rng.py code_cann.jsonl 4586 78 90
python build\refs_jsonl\sem.py code_cann.jsonl 4585,4586,4587,4588 '语义|截断|扫描|升序|边界|ignore|ptr' 0
```

产物：`entries.tsv`（50050 行全量元数据）、`kw_hits.tsv`/`kw_hits2.tsv`/`kw_hits3.tsv`、`schema_probe.txt`、`scan_summary.txt`、`cands_cann.txt`、`path_cands2.txt`、`prefix_list.txt`、`code_cann_3963.txt`、`docs_analysis_48.txt`。
