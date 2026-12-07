# SOURCES —— hunt 组全部 URL + 一句话它给了什么

> 口径：`[本地]` = 本仓已有文件；`[组内]` = 本组从本仓 dataset 里新抽出并落盘的文件；
> `[网]` = 本轮 `web_fetch` / `advanced_search` 实际抓到的页面（抓到的写"抓到"，只看到摘要的写"摘要"）。
> 本轮搜索引擎可用面：**exa / tavily / keenable / firecrawl / parallel 可用**；
> bing / ddg / ddg-lite / searxng / baidu / anysearch / jina / you / 知乎 全部 `FAIL [transient|auth]`（`free_search_test` 实测）。

---

## A. 同题（radius / ball query）真实实现与真实设计文档 —— 最高价值

| # | URL / 路径 | 它给了什么 | 可信度 |
|---|---|---|---|
| A1 | `[组内]` `build/cb01/hunt/_radius/cb8c02c5ac__…08-7-radius_KuaaMU_docs_design.md`（21 753 B）<br>上游（**构造，未 fetch**）：`https://gitcode.com/cann/cann-ops-competitions/blob/master/04_tasks/01_community-task-2026/tasklist/08-7-radius/KuaaMU/docs/design.md` | 8 月社区任务 radius 的**已实现**设计：SIMT 每查询一线程 + **3D 均匀空间网格（cell 边长 = r、27 邻域）** + **AABB 最小距拒绝** | ★★★★★ 带实测（10/10 达标） |
| A2 | `[组内]` `…08-7-radius_gcw_HFxe2py0_docs_design.md`（31 048 B） | 同一族，但 build 阶段拆成 **三趟 O(n) 流水：cellID+直方图 → 前缀和 → 按 cell 重排 x**；给了模式选择公式 `est_grid = M·min(3^F·avg_cell_pts, N_b)` | ★★★★☆ 设计文档，无实测数 |
| A3 | `[组内]` `…08-7-radius_zhouzirui_docs_design.md`（40 899 B） | hash-grid（cell = r）+ **原子 CAS 链表桶** + Philox 随机 top-K + 动态输出紧凑化；明确写"设计保留 SIMT brute-force 泛化路径，并为 1D/2D/3D 增加 hash-grid 路径" | ★★★★☆ 设计文档，无实测数 |
| A4 | `[组内]` `…08-7-radius_ty1202_docs_design.md`（24 555 B） | 纯 SIMT 暴力 + **`if (count == K) break;` 首 K 早停**；GRID_3D 只作"备选，仅在 brute-force 不达标时实现"，且明确"**启用前必须比较建表+排序+查询的总耗时，而不是只比较查询 kernel**" | ★★★★☆ 设计文档 |
| A5 | `[本地]` `build/refhunt/_driving/kernels__op_kernel__radius.cpp`（265 行）<br>上游：`https://raw.gitcode.com/Ascend/DrivingSDK/raw/ed2565107b80fa19c8343b34a08bf52889f244bd/harkernels/op_kernel/radius.cpp`（refhunt 报告的 URL，未本轮复核） | **华为官方 DrivingSDK 的 radius Ascend C 内核真源码**：`CompareScalar(LT)` → `CreateVecIndex` → `GatherMask` 压实 → `DataCopyPad`，**逐查询串行、无任何空间索引** | ★★★★★ 官方源码 |
| A6 | `[本地]` `build/refhunt/_driving/tests__torch__test_radius.py` + `_driving/docs__api__context__radius.md` | 官方 golden 与 API 文档：同批闭窗、按 x 索引升序前 K、`d2 < r²`、紧凑边表 | ★★★★★ 官方 |
| A7 | `[组内]` `…ops-math_conversion_ball_query_README.md`（4 609 B） | **官方 ops-math BallQuery**（支持 A2/A3/910 系）：明文"按 k=0..N-1 顺序查找…收集前 sample_num 个点"，`d2==0 或 min_r²≤d2<max_r²`；**无算法说明** ⇒ 官方实现就是扫描序暴力 | ★★★★★ 官方 README（抓自 dataset） |
| A8 | `[组内]` `…ops-math_conversion_stack_ball_query_README.md`（4 203 B） | 同族批量版，同上 | ★★★★★ |
| A9 | `[组内]` `…docs_202608_radius_task_doc.md`（7 708 B） | 8 月社区任务书：五组基准 `N=8K/16K/32K/64K`、`r=0.2~0.8`、"**在 3D 空间里按…建邻近图，数据为随机 3D 坐标**"（数据分布证据） | ★★★★★ 官方任务书 |
| A10 | `[本地]` `build/refhunt/_doc48.md`（23 860 B，原 dataset `docs_analysis.jsonl` doc 48） | **别队自己写的 radius 逐行分析**：其 `cand/hist8788`（813 行）"**候选块（被查 x 段）在外、查询点 tile 在内，候选块从 GM 只搬一次服务整个 tile**"，chunk 指数增长起步 128，fp16 手工位解码，mask 位序自校准 | ★★★★☆ 二手但逐行带行号 |
| A11 | `[本地]` `build/goldenhunt/ops-gnn-radius-golden.py` | 官方 ops-gnn golden：`(dist <= r*r).nonzero()`、`ignore_same_index` 用**全局下标**、剔除在 `[:k]` 之前 | ★★★★★ 官方 |

## B. 算法族（GPU/CPU 上精确 fixed-radius 的 SOTA）

| # | URL | 它给了什么 | 可信度 |
|---|---|---|---|
| B1 | https://ramakarl.com/pdfs/2014_Hoetzlein_Fast_Neighbors.pdf | **Hoetzlein 2014《Fast Fixed-Radius NN Search on the GPU》**：公认真源论文，正文标题就有一节 **"What is a good Grid Cell Size?"**（本轮 fetch 超时，只有摘要；**未读到正文数值**） | ★★★★☆ 论文，未读到正文 |
| B2 | https://github.com/lxxue/FRNN | FRNN：CUDA 精确固定半径搜索（uniform grid）。README 明写"**try use z-order for the grid cell indices**"仍是 TODO ⇒ 主流实现用**三维数组下标**而非 Z-order；且"**< 10 000 点用 brute force 可能更快**" | ★★★★☆ 源码 README（摘要） |
| B3 | https://lxxue.github.io/data/frnn_slides.pdf | FRNN 作者 slides，标题页 "Fixed Radius NN vs KNN"（本轮 fetch 0 字，只有标题） | ★★☆☆☆ 仅标题 |
| B4 | https://www.open3d.org/docs/latest/cpp_api/md__2home_2runner_2work_2open3d_2cpp_2open3d_2core_2nns__hashmap__cpu__cuda__sycl.html | Open3D NNS 设计说明：GPU 路径 = **uniform-grid fixed-radius + device hash map**，CPU 路径用 KD-tree；两套结构 | ★★★★☆ 官方文档（摘要） |
| B5 | https://www.open3d.org/docs/latest/cpp_api/_fixed_radius_search_s_y_c_l_impl_8h.html | Open3D `FixedRadiusSearch`：SYCL kernel 与 CUDA `FixedRadiusSearchImpl.cuh` **算法一致**，共享 `SpatialHash` / `ComputeVoxelIndex` | ★★★★☆ 官方文档（摘要） |
| B6 | https://www.open3d.org/docs/latest/python_api/open3d.ml.tf.layers.FixedRadiusSearch.html | 参数 `hash_table_size_factor`（默认 0.015625 = 1/64）⇒ **hash 表大小 = N/64**，说明格子数随点数线性增长 | ★★★★☆ |
| B7 | https://peerj.com/articles/cs-1929 | **SNN《Fast and exact fixed-radius neighbor search based on sorting》**（Chen & Güttel）：排序（Morton/z-order）族，无哈希、无原子；声称显著优于 brute force 与树方法（本轮被 Cloudflare 挡，只读到摘要） | ★★★★☆ 论文，正文被挡 |
| B8 | https://haug.codes/blog/locally-perfect-hashing/ | 《Locally Perfect Spatial Hashing》：GPU 邻域查询的 spatial hashing 新方法（只读到摘要） | ★★★☆☆ |
| B9 | https://jaantollander.com/post/searching-for-fixed-radius-near-neighbors-with-cell-lists-algorithm-in-julia-language | **cell lists** 与 brute force 的 benchmark 曲线随维度变化（只读到摘要） | ★★★☆☆ |
| B10 | https://github.com/ant-research/pointelligence/blob/main/docs/ADVANCED.md | fixed-radius（非 KNN）输出扁平 `(i,j)` 对的标准接口形态 | ★★★☆☆ |

## C. 本仓既有情报（本轮只读索引/结论段）

| # | 路径 | 它给了什么 |
|---|---|---|
| C1 | `refs/_总汇_扫荡成果_20261113.md` | 61 个选手仓总账；`wuooo339/JustKernel` = 冠军但**内容是多 agent 迭代基础设施，不是 radius 算法** |
| C2 | `build/gh-mine1/REPORT.md` §1.3 | **明证**："四个仓里一个字都没有 radius / 点云 / BallQuery / kNN 相关代码"（7758 条 tree + 165 个文件正文双向匹配） |
| C3 | `build/refhunt/REPORT.md` | 官方族三源取证（DrivingSDK golden + kernel + API 文档）；"判题机 `radius.py::impl` 全网无此物" |
| C4 | `refs/算子库_JSONL数据集/算子库_JSONL/{index,code_cann,docs_analysis}.jsonl` | **本轮金矿**：179 篇对手分析文档 + 16 690 个源码条目；从中定位到 A1–A4、A7–A9 |
| C5 | `ops/radius/v735-qcells-ncby-n/NOTES.md` | 我们现行 cells 臂：**格数只有 40 / 80**，一格一核，成本 `扫描 ∝ n·ceil(nc/40)`、`精确 ∝ m·n/nc` |
| C6 | `build/overnight/REORDER_SPEC_1124.md` | 已算清 c4 成本三项：**F（每查询固定开销）≈571 µs / 扫描 ≈127 µs / 精确 ≈20 µs**；分桶规格与 `workspace=0` 下借 out 缓冲的方案 |
| C7 | `build/cb01/BRIEF.md` §4 | 每对预算反解表；`tbest` ⇒ c4 0.0153 cycle/对 vs 理想暴力 0.094 |

## D. 平台 / 赛事面

| # | URL | 它给了什么 |
|---|---|---|
| D1 | https://cannjudge.cn/home | 平台首页：**CANN 算子天梯赛（10–11 月赛）**，2026/10/14–11/30，380 人参赛，月度结算奖励性能榜首 |
| D2 | https://cann.csdn.net/6aa79b3e61de6467390f1e9c.html | 8–9 月赛题解析**直播预告**（✦抓到全文，无技术内容✦：只说"权威解读 8 月获奖代码的优化策略"，无有效文本） |
| D3 | https://cann.csdn.net/6a59e02410ee7a33f28e714a.html | 6 月赛题实现评析 / 7 月赛题解析（同一系列，未抓） |
| D4 | https://www.bilibili.com/video/BV1y4421X7JD/ | 「CANN 训练营 - 算子挑战赛冠军"法宝"大揭秘」视频（未抓，无法转录） |
| D5 | https://gitcode.com/cann/cann-ops-competitions | A1–A4 的上游仓（`04_tasks/01_community-task-2026/tasklist/08-7-radius/<team>/docs/design.md`）——**本轮未 fetch 该 URL，路径由 dataset 内 `path` 字段构造** |
