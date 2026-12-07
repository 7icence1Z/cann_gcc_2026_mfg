# 华为 Ascend C 官方《算子实践 / 性能优化》逐字摘录

> **本文的性质**：**只抄原文，不推算，不外推。**
> 每一条断言后面都跟着可点开的 URL 与页面内位置。文中出现的**所有数字都是文档原文自带的数字**，
> 本文**没有做过任何算术运算**（没有相加、相减、相乘、相除、折算、外推）。
> 凡是文档没有明说的地方，一律写 **"文档未涉及"**，**不用记忆补**。

- 抓取站点：`https://asc.gitcode.com/guide/`（页面页脚统一标注：版本 **master**，提交 `764fc683e9b2`，
  构建于 **2026/11/25 11:53:04**，"本站内容由 asc-devkit 仓 master 分支自动编译生成"）
- 抓取方式：全部 `web_fetch` 抓**页面本体**（不使用搜索摘要）。**本轮所有抓取均返回 HTTP 200，没有死页。**
- 抓取时间：2026-11-25。
- 本文**不改动仓库任何既有文件**；只写 `build/doc-perf/` 下的新文件。

---

## 阅读须知（三个必须先知道的口径）

1. **"原文位置"的粒度是节标题/表号/"说明"框**。官方页面里的 `【优先级】`、`说明` 框、
   `【反例】/【正例】`、产品支持列表，都是**判定 applicability 的关键**，本文逐条抄出。
2. **官方的适用型号判定写在每条建议页自己的"说明"框里**，各页不同。本仓判题机是 **910B3 类（Atlas A2 族）**，
   所以凡标 "仅 Ascend 950PR&950DT" 的建议，**对本仓无效**（本文逐条标注）。
3. **"对我们哪条机制有关"这一列里的机制名，用的是本仓内部叫法**，只做对应，不加因果。

---

## 索引表（共 35 页：34 页已逐字摘录 + 1 页仅目录）

| # | 页面标题 | URL | 主题 | 对我们哪条机制有关 |
|---|---|---|---|---|
| 1 | 优化建议总览表 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/optimization_summary.html | SIMD 性能优化建议全清单（28 条） | 全仓索引；确认**官方没有**"反模式专页" |
| 2 | 头尾开销优化（分类页） | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/overhead_optimization.html | 5 条降头尾开销建议目录 | µs 级总时间（机制 iii） |
| 3 | 设置合适的核数和算子核函数（Kernel）类型 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html | 头开销 4 来源；µs 级算子减核建议；Kernel 类型 | **(a) µs 级建议**、**(b) 同地址访问**、每核工作量（机制 i/iii） |
| 4 | 限制TilingData结构大小 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html | TilingData 大小限制与取值建议 | 入口头开销；每核读同一份 tiling（机制 i） |
| 5 | 避免TPipe在对象内创建和初始化 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html | TPipe 生命周期 | 入口头开销（机制 iii） |
| 6 | 核函数（Kernel）内删除Workspace相关冗余操作 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html | Kernel 内别碰 workspace | 我们 `workspace[0]=0`，直接相关 |
| 7 | 设置DCI编译选项来减少算子尾开销 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/dci_compile_option.html | DCI 编译选项 | **仅 950PR&950DT，对我们无效** |
| 8 | Tiling策略（分类页） | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/tiling_strategy/tiling_strategy.html | Tiling 分类目录 | 每核工作量（机制 iii） |
| 9 | 核间负载均衡 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/tiling_strategy/inter_core_load_balance.html | 核间负载均衡 | `blockDim=20` vs 40 AIV（机制 iii） |
| 10 | 流水编排（分类页） | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/pipeline_scheduling.html | 流水编排分类目录 | 双缓冲（机制 ii） |
| 11 | 开启Double Buffer | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/enable_double_buffer.html | 双缓冲开启方法与**不适用条件** | 双缓冲（机制 ii） |
| 12 | 启用Iterate或IterateAll异步接口避免AIC/AIV同步依赖 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/enable_iterate_avoid_sync.html | 异步接口需 workspace | **与我们 `workspace=0` 冲突** |
| 13 | 内存访问（分类页） | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/memory_access.html | 内存访问分类目录 | 搬运（机制 i） |
| 14 | 尽量一次搬运较大的数据块 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/transfer_larger_data_blocks.html | 16 KB 建议 | GM↔UB 搬运粒度（机制 i） |
| 15 | GM地址尽量512B对齐 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/gm_address_512b_alignment.html | 512 B vs 32 B 对齐带宽 | 点云 GM 地址（机制 i） |
| 16 | 高效的使用搬运API | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/efficient_transfer_api.html | `DataCopyParams` 各字段单位 | 我们的 DMA 参数（机制 i） |
| 17 | 非对齐场景减少无效数据的搬运 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/reduce_invalid_data_transfer.html | `PaddingMode::Normal/Compact` | **Compact 仅 950**；尾块搬运 |
| 18 | 避免同地址访问 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_same_address_access.html | 同地址访问冲突的成因与规避 | **(b) 每核入口读同一份点云（机制 i）** |
| 19 | 基于全局掩码复用的计算性能优化 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html | `isSetMask` 带来的每调用固定开销 | **每次 `CompareScalar`/`GatherMask` 的掩码配置**（机制 ii） |
| 20 | Vector算子灵活运用Counter模式 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html | Normal vs Counter 掩码模式 | 尾块/非整 repeat（机制 ii） |
| 21 | 选择低延迟指令，优化归约操作性能 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html | `ReduceRepeat` 延迟 ≈2–5× `Add` | 我们**没有**归约链，相关度低 |
| 22 | 通过Unified Buffer融合实现连续vector计算 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/ub_fusion_vector_compute.html | 中间结果留 UB、不绕 GM | 反模式：绕 GM 的往返 |
| 23 | VF性能优化（分类页，仅目录） | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/vf_optimization.html | VF 优化 4 条目录 | VF/寄存器级（我们未用 `Reg::*`） |
| 24 | 指令双发优化 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/dual_issue_optimization.html | 依赖链塞满执行队列 → 无法双发；寄存器上限 | **① 最接近的官方表述** |
| 25 | 分析性能数据 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/analyze_performance_data.html | 理论参数公式；**头开销 ≈20~21 µs（A2 满核）**；查找瓶颈 4 法 | **(a)(b) 的量化出处**、µs 级（机制 iii） |
| 26 | 获取性能数据 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/collect_performance_data.html | `msopprof` / 仿真流水图 | 我们**从未**用过（无 NPU） |
| 27 | 多核Tiling切分·概述 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/multi_core_tiling/overview.html | 32 B 最小切分单位；整核/尾核/主块/尾块定义 | 切分粒度（机制 iii） |
| 28 | 非对齐场景 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/unaligned_scenario.html | 非 32 B 对齐的 6 种处理；`GatherMask`+`DataCopy` 搬出 | **② `mask→GatherMask→DataCopy` 官方唯一写法** |
| 29 | DataCopyPad（UB -> GM 非对齐数据搬运） | https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_UBToGM.html | `blockLen`/`srcStride`/`dstStride` 单位与对齐 | **③ 写回段的 API 级合法性** |
| 30 | DataCopyPad（GM -> UB 非对齐数据搬运） | https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_GMToUB.html | 同上（反方向） | 点云搬入 |
| 31 | LocalTensor::SetValue | https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/SetValue.html | **"不要大量使用SetValue……会使性能下降"** | **每核 224 次 SetValue 造表（机制 iv）** |
| 32 | LocalTensor::GetValue | https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/GetValue.html | 约束说明 = **"无"**；原型标 `__inout_pipe__(S)` | **每查询 V→S 回读（机制 ii）** |
| 33 | 设置Kernel类型（hiascend 商用文档） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html | Kernel 类型表 2：各类型启动多少核 | `blockDim` 计 Vector 核（机制 iii） |
| 34 | SIMT实现InsertHashTable算子案例 | https://asc.gitcode.com/guide/operator_practice/best_practices/simt_insert_hash_table.html | 桶/散列只适合 SIMT，不适合 SIMD | 空间索引/分桶（机制 v 的上游） |
| 35 | （缺）`avoid_ub_bank_conflict` 等 9 页 | 见文末 §缺页声明 | — | — |

### 本轮**没有**抓取的 `simd_operator_optimization` 页面（如实登记，不代填内容）

以下页面在官方目录里存在，但**本轮未抓取**，因此本文**不对它们做任何断言**：

- `memory_access/reduce_non_contiguous_transfer.html`（非连续搬运）
- `memory_access/l2_cache_mode_config.html`（L2 CacheMode）
- `memory_access/shared_temp_buffer.html`（共享临时 Buffer）
- `memory_access/vecin_vecout_reuse.html`（VECIN/VECOUT 复用）
- `memory_access/reduce_shapeinfo_optimize_stack.html`（ShapeInfo 维度/栈空间）
- `memory_access/avoid_ub_bank_conflict/overview.html` 及其 3 个子页（UB bank 冲突）
- `memory_access/l2_cache_split.html`（L2 Cache 切分）
- `vector_compute/vf_optimization/vf_loop_optimization.html`、`continuous_unaligned_optimization.html`、`vf_fusion_optimization.html`
- `matrix_compute/*`（6 页，与本仓无关）
- `simd_operator_impl/*` 中的 `tbuf_usage.html`、`double_buffer_scenario.html`、`basic_vector_operator.html`、
  `multi_core_tiling/{main_block_even_split,tail_block_even_split,tail_core_split,tail_core_tail_block_split}.html`
- `best_practices/simt_operator_optimization/memory_access/soa_layout_efficiency.html`

---
