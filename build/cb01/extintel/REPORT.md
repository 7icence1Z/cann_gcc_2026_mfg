# REPORT.md — 外部情报终稿（extintel）

> 出战：2026-11-26 07:35 起，滚动笔记见 [`NOTES.md`](NOTES.md)，逐字可复制材料见 [`SNIPPETS.md`](SNIPPETS.md)，
> lead 插单的专项见 [`DEINTERLEAVE.md`](DEINTERLEAVE.md)。
> 全部结论带 URL。凡"查不到/不存在"的结论，都写明搜了什么词、看了哪些页。

---

## 0. 头条判决（a）：我们能不能在本地做性能采集？

# **有条件能 —— 而且很可能今天就能做。**

**条件（按从硬到软）**：

1. **需要一台 Linux（x86 或 aarch64）+ CANN ≥ 9.0.0 的机器，不需要 NPU、不需要驱动。**
   一手证据（我们自己的机器，不是传闻）：`build/env1/result_x/logs/env_dump.log` 140 行里逐条记着
   `npu-smi: command not found`，同时 `ASCEND_HOME_PATH=/home/developer/Ascend/cann-9.0.0`，
   `bin/{ccec,bisheng,msopgen,msopprof}` 全在，`tools/simulator/` 存在，且 `cmake_rc=0` / `build_rc=0`（`build/env1/result_x/logs/build.summary`）。
   ⇒ **"没有 NPU 就不能做性能采集"这句话在我们的环境里已经被证伪过一次。**
2. **需要走 `msopprof --config=<.o> + json` 这条直调路径，不要走 aclnn 驱动那条。**
   官方原文（`refs/ascendc-ub/msopprof_user_guide.md` L83）：`--config` 接一个 `*.o` + 一个 json；
   json 里 `"mode": "ca"` = 性能仿真、`"mode": "onboard"` = 上板；需要 `kernel_name`/`kernel_path`/`blockdim`/`magic`（Vector 算子用 `RT_DEV_BINARY_MAGIC_ELF_AIVEC`）+ `test_cases[].param_desc`。
   ⇒ 这条路**不需要写 ACLNN driver**，把前置成本从 `build/sim-prof/REPORT.md` 估的 3~6 h 降到"准备 .o + 一份 json"。
   ⇒ **`build/sim-prof` 的 Verdict B 是基于旧路径下的判决，本单把它改判为"有条件能"。**
3. **需要接受它的产出边界**：仿真器给的是**cycle/指令/pipe 计数**，不是判题机的 µs。
   ⇒ 只许用来**做机制判定与相对比较**（"哪个变体的哪段更贵"），**绝不许把模型 cycle 折成 µs 记进台账**
   （`FACTS.md` §58.1 纪律；冠军仓自己也写了 `[judge-only.md]` L54「**CPU 仿真指标不换算成 NPU 耗时或官方分数。**」）。
4. **仍然只有 1 个采集槽**：官方明说同一 Device 同时只能拉一个采集任务（`judge-only.md` L36 原文见 `SNIPPETS.md` §1）。
   ⇒ 并发采集会互相踩，这在千域云上尤其危险。

**⚠️ 唯一的现实未知数不是技术，是"机器还在不在"**：那台无 NPU 的 aarch64 机器是 2026-11-18 那一轮留下的
（`build/env1/REPORT.md` 记用户原话「卡时 910B3/910C 只有 3h，CPU 仿真环境 720h」），而 `AGENTS.md` 说 devlab 已关、
现行测量台换成了千域云 910B2。**这个只有用户能回答**（见 §4 问 1）。

**置信度**：技术路径 **0.85**（官方手册 + 本机一手 dump 双向支持）；"那台机器还能用" **0.3**。

---

## 1. 最有价值的三条（每条一句话 + URL）

### ★TOP-1｜`msopprof --config=<.o> + json` 直调 + 上板模式，让我们**第一次能拿到 `ResourceConflictRatio` / `MemoryUB` 这两张表**
一句话：官方 profiler 的直调接口只要一个 `*.o` 和一个 json 就能跑（`"mode":"ca"` 走仿真、`"mode":"onboard"` 走真机），
而**上板模式产出的 `ResourceConflictRatio.csv` / `MemoryUB.csv` / `PipeUtilization.csv` 正好是我们 8 个格子里最缺的那三个视角**
—— 我们的 UB bank 冲突、UB 有效带宽、各 pipe 占用率，至今**一次都没测过**。
URL: <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>（已核）
+ 手册原文 `refs/ascendc-ub/msopprof_user_guide.md` L83/L241-266（本仓已有，见 `SNIPPETS.md` §1）。

### ★TOP-2｜官方 UB bank 结构规格（NPU arch 2201）：**48 bank × 128 行 × 32 B，16 个 bank group × 3 bank，每拍每组一行**
一句话：这是**第一份能拿来做定量模型的 A2 UB 微架构原文** ——「Vector 计算单元每拍能够从每个 bank group 中读取或写入一行数据」，
用它算出的 UB 带宽上限是 **16 × 32 B = 512 B/cycle**；再把它和我们已钉死的 `max(73, lanes×0.036)` 价式对照，
**8192 B × 3（2 读 1 写）= 48 拍 + 约 25 拍开销 = 73 拍**，两者第一次对上了。
⇒ 也就是说 `73` 这个"平坦价"很可能就是 **UB 带宽地板**，而不是"指令发射价"；这直接解释了为什么会有一个 `2028` 的拐点。
URL: <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_ub_bank_conflict/avoid_bank_conflict_npu_arch_2201.html>
⚠️ **这是模型不是实测**，只许当假设用；反证条件写在 `SNIPPETS.md` §2。

### ★TOP-3｜同类算子（radius/KNN）的 4 份官方社区提交，**全部用 SIMT，而 SIMT 在 A2 上不存在**
一句话：`cann/ops-gnn` 的「2026 年 8 月社区任务 · 08-7-radius」有 4 份公开设计文档，它们的核心手段是
**SIMT 一查询一线程（彻底绕开我们那个"每查询一次 V→S 握手"）**，但 `asc_atomic_cas` 的产品支持表逐条写着
**「Atlas A2 系列产品：不支持」** ⇒ **这条最诱人的外部技术在我们的 910B 级硬件上结构性不可用**，
所以"别人怎么这么快"的答案不是"他们有个我们没用的原语"，而是"**他们在 950PR 上跑**"。
URL: <https://asc.gitcode.com/api/SIMT-API/atomic_operations/asc_atomic_cas.html>（A2 不支持，逐字见 `SNIPPETS.md` §3）
+ 4 份文档已落盘 `build/cb01/extintel/_rival_design/{KuaaMU,gcw_HFxe2py0,ty1202,zhouzirui}__docs__design.md`。

---

## 2. 六个专题的结论

### §2.1 本地性能采集（P0）
- **能做**，条件见 §0。官方 `msopprof` 随机附在 CANN 里（`msopprof_user_guide.md` L61），不用另装。
- **仿真侧**：`msprof op simulator --soc-version=Ascend910B3 --application=./app`（`docs/real-machine/HIASCEND-CPU-DEBUG.md` L41）。
  库在 `${INSTALL_DIR}/tools/simulator/<soc-version>/lib`；`ASCEND_HOME_PATH/tools/simulator/` 下 100+ SoC 目录**含 `Ascend910B3` 与 `dav_2201`**（`docs/real-machine/CANNLab-AUTOMATION.md` L342）。
- **上板侧**：一张单算子采集会产出 10 个文件，其中 7 个是 CSV：
  `ArithmeticUtilization / L2Cache / Memory / MemoryL0 / MemoryUB / PipeUtilization / ResourceConflictRatio` + `OpBasicInfo.csv` + `visualize_data.bin` + `trace.json`
  （`msopprof_user_guide.md` L241-266 逐字，见 `SNIPPETS.md` §1）。**这 4 个 `Memory*`/`ResourceConflictRatio` 是我们从未见过的视角。**
- **官方限制（10 条，`build/sim-prof/REPORT.md` §2.6 已逐字摘过，不重复）**，但要补一条新的：
  `--dump` + `--core-id`（0-49）只在 `--aic-metrics=TimelineDetail` 下可用，且限 A2/A3（`msopprof_user_guide.md` L95-96）。
- **冠军仓的做法（二手、可信度中高）**：`judge-only.md` L40 说他们「按输入包固定选择每种归约轴类别中元素数最少的一个代表点，运行 **CAModel / msopprof** 详细性能采集」，
  L42 给出预算「功能仿真默认每点最多 1800 秒、整次实验最多 3600 秒…编译和详细性能采集的单阶段上限仍为 600 秒」，
  L54 明确「**CPU 仿真指标不换算成 NPU 耗时或官方分数**」。
  ⇒ **读法：他们把 profiler 当"机制判别器"，不当"计时器"。这正是我们应该抄的口径。**

### §2.2 我们没在用的向量原语（P1）
按"对我们有没有用"分三档，全部带 A2 支持情况：

| 原语 | A2 | 我们能用它干什么 | URL |
|---|---|---|---|
| **`ReduceRepeat`** | ✅ 支持 | **一次指令产出「每个 repeat 一个结果」，结果按序写入 dst** ⇒ 这是"把 T 条查询的计数一次算完"的唯一官方形状 | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/reduction_compute/ReduceRepeat.html> |
| **`GetReduceRepeatSumSpr`** | ✅ 支持 | **归约结果以"全局变量/SPR"形式存着，可随时取** ⇒ 不需要"写 UB 再标量读"的往返。**这是 `q-vs` 线最直接的官方候选** | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/reduction_compute_aux_config/GetReduceRepeatSumSpr_ISASI.html> |
| `GetReduceRepeatMaxMinSpr` | ✅ 支持 | 同上，取 max/min | 同族页面 |
| `TransDataTo5HD` | ✅ 支持(float) | 32 位模式可做 16×8→8×16 转置；**但对"步长 2 抽取"无效**（见 `DEINTERLEAVE.md` §1.7） | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/TransDataTo5HD.html> |
| `Transpose`（增强） | ✅ 支持(float) | 需要额外 tmp buffer；**语义是矩阵转置，不是抽取**（`DEINTERLEAVE.md` §1.6） | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/Transpose.html> |
| `Gatherb` | ⚠️ 只吃 `uint16/uint32` | 只能按 32 B DataBlock 搬 | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gatherb_ISASI.html> |
| **`DeInterleave`/`Interleave`** | ❌ **不支持** | —— | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_rearrange_ISASI/DeInterleave.html> |
| **`PairReduceElem`** | ❌ **不支持** | "相邻两元素相加"在 A2 上没有 | <https://asc.gitcode.com/api/SIMD-API/basic_api/reg_vector_compute/reduction_compute/PairReduceElem.html> |
| **SIMT 全家（`asc_atomic_*`/`__simt_vf__`/`VF_CALL`）** | ❌ **不支持** | 见 §1 TOP-3 | <https://asc.gitcode.com/api/SIMT-API/atomic_operations/asc_atomic_cas.html> |

**关于「把 V→S 从每查询一次降到每批一次」的结论（这是 `q-vs` 线的正面回答）**：
官方确实有两块拼图 —— `ReduceRepeat`（一次算 T 个结果）+ `GetReduceRepeatSumSpr`（从 SPR 直接取标量，不经 UB），
**两块在 A2 上都支持**。⇒ **这条线不是"没有原语"，是"我们没用这两条原语"**，值得作为一次正经实验立项。
（⚠️ 我不能凭文档断言"SPR 读取没有 pipe drain"—— 文档只说"可以随时调用获取"，**没有说代价**。这必须靠 §0 的 profiler 判。）

### §2.3 别人怎么实现同类算子（P2）
- **4 份官方社区提交（同一个算子族）已取回**：`build/cb01/extintel/_rival_design/`（14 294 / 20 916 / 14 955 / 26 481 B）。
  它们的目标硬件是 **Ascend 950PR**，验收口径是「所有用例 ≥ 0.6 倍 A100 标杆耗时」。核心手段四条：
  1. **SIMT 一查询一线程**（KuaaMU/gcw）—— A2 不可用（§1 TOP-3）；
  2. **均匀网格 + 27 邻域 + 逐 cell AABB 最小距离拒绝**（gcw Tier-2）—— 这正是我们 `AGENTS.md` §0.2 里"仍然开着"的「按空间重排点」那条；
  3. **连续区间分核替代 grid-stride**：原文「相比全局 grid-stride（q = globalTid，只用到前 m/1024 个块），连续区间让全部 AIV 核参与，避免 7/8 核空闲（**实测 kernel 4.4ms → 1.5ms**）」
     —— 这是**别人真机上的 2.9×**，且方向和我们的 `blockDim` 钳到 20 完全同源；4. **网格构建全放 device**（min/max、cell、sort、index_select、offsets），
     对比「CPU `torch::sort` 在 cgroup 下 N≥32K 退化至 ~8ms，device 上 ~0.07ms」。
  5. ⚠️ 它们都有**"凑够 K 就早停"**（`idx >= top[K-1]` 即 break，自报「剪枝 4.8x」）—— **我们的契约是"按扫描序 first-K"，早停会改答案 ⇒ 这条不能抄**。
- **官方成品实现**：`Ascend/DrivingSDK` 里有**真的 Ascend C `radius.cpp` kernel**（265 行）+ **真 Python golden**（`tests/torch/test_radius.py`，123 行），
  已在 `build/refhunt/REPORT.md` §E1/§E2 取回过（raw URL 见该报告 L25/L51）。**它们的 kernel 不需要 `ignore_same_index` 自剔除、输入平面已分开** ⇒ 结构性不适用我们（`AGENTS.md` §0.1 已判）。
- **正反结论**：GitHub/Gitee 上**没有**「Ascend C + 点云 + 半径搜索」的公开优化经验文 —— `platform_search(github)` 两次均 `No results found`，
  能拿到的只有上面这 5 处（4 份社区提交 + DrivingSDK）。**⇒ 外部已经没有"抄一个实现"的空间了，剩下的都是设计取舍。**

### §2.4 官方「性能优化实践」系列里我们还没用的条目（P3）
已抓 35 页在 `build/doc-perf/`；**`p00_index.md` 末尾显式列了未抓清单**。
本轮新抓到 2 页（`avoid_ub_bank_conflict/overview` + `avoid_bank_conflict_npu_arch_2201`），结论见 §1 TOP-2。
未抓且**对我们最相关的 5 页**（按价值排序，留给下一轮）：`l2_cache_mode_config`、`shared_temp_buffer`、`vecin_vecout_reuse`、
`reduce_non_contiguous_transfer`、`best_practices/simt_operator_optimization/memory_access/soa_layout_efficiency`。
⚠️ 一眼否决：`simd_operator_impl/*` 与 `matrix_compute/*` 属"从零实现一个算子"的教程系，与"优化已有实现"无关；
`vf_optimization/*` 是 950 代 Reg/VF 模型（与 §2.2 的 A2 不支持结论一致）。

### §2.5 910B / Atlas A2 公开微架构数据（P4）
- **唯一拿到手的定量原文**：UB = 192 KB、48 bank、每 bank 128 行 × 32 B、16 个 bank group × 3 bank、每拍每 bank group 一行（§1 TOP-2）。
- **530 亿次/秒级别的算力、L2 带宽、指令吞吐表：公开文档里没有。** 我搜的关键词：`Atlas A2 微架构 / 910B vector core 数量 / VLEN / L2 带宽 / UB 带宽`，
  官方侧能翻到的只有"产品规格"页（不给微架构）。⇒ **我们的 `max(73, lanes×0.036)` 仍然是唯一可用的价式，不要指望外部标定它。**
- 一条顺带的外部数字（**不可直接比**）：KuaaMU 在 950PR 上的实测，`N=64K, r=0.2`（fp32）端到端 **7 959 µs**、`N=8K, r=0.8` **2 644 µs**
  （口径：warmup20/iters100/perf_counter，含 Python host）。我们的 c4/c5 是 505~633 µs 量级但与它 **shape/口径/硬件三代不同** ⇒ 只做量级参照，**禁止写进任何算式**。

### §2.6 赛事情报（P5）
- **找不到任何本届/上届本赛题的公开题解、博客、提交记录分析。** 我试过的关键词：
  `CANN 算子挑战赛 2026 制造行业 点云 Radius 题解`、`Ascend C 点云 半径搜索 KNN 算子 优化 github`、
  `cann 算子挑战赛 站内 题解 点云计算 Radius ignore_same_index first-K`、`昇腾 CANN 算子开发 挑战赛 2026 制造 赛题 攻略 博客`。
  返回的全部是 CANN 门户页、百科词条与字典页（搜索引擎把这几个中文词按"昇/升"字面路由了）。
  ⇒ **负结果，可信**：本题的外部情报面基本为零，别再把额度花在"找别人的题解"上。
- **唯一真正可用的赛事级外部材料，是"同族算子（radius/radius_graph）在别的昇腾赛道上怎么做"** —— 即 §2.3 的 4 份社区提交。
  它们的任务书 = `cann/ops-gnn`「2026 年 8 月社区任务 · radius 算子开发」，验收 = 0.6× A100，硬件 = 950PR。

---

## 3. 「查了、确认不存在 / 不可用」清单（负结果也是有价值的交付）

| # | 结论 | 依据 |
|---|---|---|
| N1 | **SIMT 编程模型（`__simt_vf__` / `VF_CALL` / `asc_atomic_*`）在 Atlas A2 上不存在** | 产品支持表逐条「不支持」；<https://asc.gitcode.com/api/SIMT-API/atomic_operations/asc_atomic_cas.html> |
| N2 | **`DeInterleave` / `Interleave`（内存级 ISASI）在 A2 上不存在** | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_rearrange_ISASI/DeInterleave.html> |
| N3 | **`PairReduceElem`（相邻两元素归约）在 A2 上不存在** | <https://asc.gitcode.com/api/SIMD-API/basic_api/reg_vector_compute/reduction_compute/PairReduceElem.html> |
| N4 | **`DataCopyPad` 的 `PaddingMode::Compact` 在 A2 上不支持** ⇒ "4 字节 blockLen 直接解交错"这条路死 | <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html> |
| N5 | **`blockLen ≥ 32 字节`这条旧记录是错的**（`DataCopyExtParams` 下限 1 B、单位字节）；错的是旧 `DataCopyParams` | 同上，逐字见 `DEINTERLEAVE.md` §1.1 |
| N6 | **没有名为 `StridedRead` / `TransData` 的独立原语页**（396 条 API 索引里没有） | `build/cb01/extintel/_api_vecpages.txt` 全量 grep |
| N7 | **`Gather` 官方文档不含任何吞吐/带宽/cycle 数字**；也没有"规则步长快路"的描述 | <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gather.html> |
| N8 | **公开网络上没有本赛题的题解/博客/提交分析** | 4 组关键词 × 2 引擎，全部返回门户页/字典页 |
| N9 | **官方 `cann/ops-gnn` 的 NPU kernel 源码在 API 上取不到**（401 需鉴权，逐目录探测证明该仓只有任务书与 golden） | `build/refhunt/REPORT.md` §5 第 2 条 |
| N10 | **"满核头开销 20~21 µs" 与我们的实测（B=1 3.547 / B=48 9.250 µs）对不上，口径未明** ⇒ 不许做任何算术 | `build/doc-perf/p00_index.md` 引 `analyze_performance_data.html`；实测在 `AGENTS.md` §0.1 |

---

## 4. 只有用户能回答的两个问题（挡住行动）

1. **`build/env1` 那台"无 NPU + CANN 9.0.0 + tools/simulator"的 aarch64 机器（镜像 `py3.11-a5-arm-20261106`，报的配额 720 h）现在还能连吗？**
   能 ⇒ §0 的路径今天就能跑；不能 ⇒ 退到千域云 910B2 上跑 `msopprof onboard`（有真 NPU，能出 §2.1 那 7 张 CSV，但**要花卡时**且**仍不是判题机**）。
2. **本轮是否允许为"机制判别"花掉一次卡时？** 我说的是**不产出任何提交包**的纯采集
   （`msopprof --config=<我们现成的 .o> + json`，`"mode":"onboard"`，`--launch-count=1`）。
   它不占判题额度、不动任何冻结区，但会消耗千域云时间。

---

## 5. 我建议的三步（按性价比）

1. **先做"零成本"的那半**：在**任何**能跑 CANN 的 Linux 上用 `--config` + `"mode":"ca"` 跑一次 `v940-c2vec` 的 CAModel 采集，
   拿 `core0.veccore0_instr_exe.csv` 的 `pipe` 列把 `73 cycle` 那条价式**按 pipe 拆开**（V / MTE2 / MTE3 / S）。
   这一步不改代码、不花卡时、不需要真机，**却能一次性回答"73 到底是 UB 带宽地板还是发射价"**（§1 TOP-2 的假设）。
2. **再验 `ReduceRepeat` + `GetReduceRepeatSumSpr` 的"成批 V→S"**（§2.2）。这是 `q-vs` 线的正面候选，两个原语 A2 都支持。
3. **最后才谈上板**：只有 1 和 2 给了方向之后，才值得花千域云的卡时去拿 `ResourceConflictRatio` / `MemoryUB`。
