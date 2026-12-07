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

---

## 3.8.3 头尾开销优化（分类页）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/overhead_optimization.html

【官方原文】
> 头尾开销优化
>
> - 设置合适的核数和算子Kernel类型
> - 限制TilingData结构大小
> - 避免TPipe在对象内创建和初始化
> - 核函数内删除Workspace相关冗余操作
> - 设置DCI编译选项来减少算子尾开销

【原文位置】页面正文（本子树唯一内容即该 5 条目录）

【它说了什么】这一分类下官方共给出 5 条降低头尾开销的建议。

---

## 设置合适的核数和算子核函数（Kernel）类型

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html

【官方原文】
> 在算子执行过程中，可能会因为以下几个原因产生额外的启动开销或者头开销：
>
> 1.  **核启动**：每个核在启动时需要进行初始化操作，加载必要的配置和资源。
> 2.  **核取址TLB MISS**：当核在访问内存时，如果Translation Lookaside Buffer（TLB）中没有对应的页表项，就需要从内存中加载页表项，这会导致额外的延迟。
> 3.  **同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。
> 4.  **变量资源初始化**：在算子执行前，需要初始化一些变量和资源，这也可能带来额外的性能开销。
>
> 头开销会随着使用的核数增加而增加。下图展示了这部分头开销随启动核数的变化情况。
>
> **图1** 头开销随启动核数的变化
> ![](/assets/header_cost.DiCD0ZZU.png "头开销随启动核数的变化")
>
> **对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**这种优化方式的本质是在头开销耗时和单核计算量耗时之间进行权衡。为了达到最佳性能，开发者需要通过实践尝试，找到最合适的核数设置。
>
> - 对于自定义算子工程，可以在TilingFunc（算子工程提供的在Host侧计算Tiling的默认函数）中通过SetSimdNumBlocks接口来设置算子使用的核数，具体设置方法请参考SetSimdNumBlocks；对于核函数（Kernel）直调工程，可以在<<<>>>调用时指定算子使用的核数。
>
> - 此外，算子的核函数（Kernel）类型也会影响算子启动的核数。以纯Vector算子为例，如果以混合启动的方式执行该算子，调度器会同时启动Vector核和Cube核。然而，此时Cube核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销。因此，建议设置合适的核函数（Kernel）类型以最小化头开销。
>
>   通常，算子工程会通过算子使用的指令自动识别算子类型，但该功能无法区分AIC和AIV的配比，默认按照AIC:AIV为1:2的配比下发任务。此外，自动识别功能可能失效，因为其依赖于编译优化的结果。所以推荐用户手动设置算子的核函数（Kernel）类型。具体设置方法请参考[设置核函数（Kernel）类型](../../../../api/SIMD-API/basic_api/tool_interface/execution_mode/set_Kernel_type.html)。

【原文位置】第 1 节（四条头开销来源，编号列表 1–4）；第 2 节（图1 + 加粗结论段）；第 3 节（两个 `-` 列表项）

【它说了什么】该页把算子启动的额外开销列成四类来源（其中第 3 条即"同地址访问冲突"），给出"头开销随启动核数增加而增加"的定性结论，并对微秒级算子给出"减少启动核数、增加单核计算量"的写法建议，同时要求手动指定 Kernel 类型以免 Cube 核空启动。

> **★ 特别提醒 (a)：µs 级算子的官方写法建议 —— 原文已在上面加粗，逐字为：**
>
> **对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**
>
> 出处同页（core_count_kernel_type.html）。原文只给方向（减少核数 / 增加单核计算量 / "通过实践尝试找到最合适的核数设置"），**未给任何量化比例或具体核数**。

> **★ 特别提醒 (b)：所有核在入口读同一份数据（同地址访问冲突）—— 官方的描述在第 1 节第 3 条，原文逐字为：**
>
> **同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。
>
> 出处同页（core_count_kernel_type.html）。**该条只是"头开销来源"清单中的一条，本页没有展开任何规避写法**；规避写法在另一页
> `memory_access/avoid_same_address_access.html`（见下文该页摘录）。

---

## 限制TilingData结构大小

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html

【官方原文】
> 【优先级】中
>
> 【描述】TilingData结构是Tiling切分信息的载体，当Host侧按照Tiling切分策略计算完Tiling后，算子会以入参的方式将Tiling切分信息从Host侧传递到Device侧，此时Tiling信息存放在GM上。调用GET_TILING_DATA宏后，会将Tiling信息从GM拷贝到AI处理器的栈空间上，期间会有拷贝开销，由于GM访问效率较低，同时考虑到栈空间限制，需要限制TilingData结构大小。拷贝耗时为us级别，在小shape的场景下，进行此类优化收益会更加明显。
>
> 限制TilingData结构大小，可以从以下方面考虑：
>
> - 减少不必要的TilingData结构变量；
> - 根据Tiling的数据范围选择合适的变量类型；
> - 合理排布TilingData结构；
> - TilingData整体结构要求8字节补齐。

【原文位置】页面开头"【描述】"段 + 其后的 4 条 `-` 列表

【它说了什么】TilingData 由 GM 拷到栈空间会产生拷贝开销，官方称该拷贝"耗时为us级别"，并称小 shape 下这项优化收益更明显；减小结构体有 4 个方向（减变量、缩类型、调排布、8 字节补齐）。

【官方原文】（反例，字段类型过大 / 字段冗余）
> 【反例】
>
> - 如下的示例中存在TilingData结构变量冗余的情况：NumBlocks信息已经通过SetSimdNumBlocks接口进行设置，可以在核函数（Kernel）侧调用GetBlockNum接口获取，无需通过TilingData结构传递。
> - 此外，变量的数据类型也不合理：formerNum和tailNum分别为计算整块数据的核数和计算尾块数据的核数，不会超过NUM_BLOCKS的值，使用uint8_t类型即可；formerLength等变量根据其计算逻辑，不会超出uint32_t的范围，使用uint32_t类型即可。

【原文位置】"【反例】"小节

【它说了什么】官方明确"核数不必走 TilingData 传，Kernel 侧用 `GetBlockNum` 取"，并给出 uint8_t / uint32_t 的类型收缩示例。

【官方原文】（8 字节对齐的字节数后果）
> 【反例】
>
> 如下的示例中TilingData结构不合理：由于AI处理器访存需要8字节对齐，在用户定义TilingData结构后，Ascend C工程框架会按照8字节对齐的方式对字节进行补齐，并保证整体TilingData结构满足8字节对齐要求。如下TilingData结构formerNum和tailNum变量都会补充3个字节，整体TilingData结构会因为8字节对齐再补充4个字节，该TilingData结构共计补充**10**个字节。
>
> 【正例】
>
> 如下的示例中，对Tiling参数的排布进行了调整，字节排布合理，只需要补充**2**个字节，达到了减小TilingData结构的目的。

【原文位置】页面末尾两组"【反例】/【正例】"（8 字节对齐）

【它说了什么】同一组字段只改排布，框架补齐的字节数从 10 B 降到 2 B（原文自报数字，非本文推算）。

---

## 避免TPipe在对象内创建和初始化

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html

【官方原文】
> 【优先级】中
>
> 【编译器背景知识】创建类对象时，会分配内存空间，用于存储类中的相关成员变量或函数。当类中变量需要参与计算时，变量值从内存被加载到寄存器，计算完成后，变量从寄存器存储回内存。Scalar常量折叠和常量传播是编译器编译时的优化方式，优化前编译器会判断变量是否只初始化过一次或只赋值过一次，若满足此编译优化的前提条件，变量值将会尽量驻留在寄存器中，从而在后续使用变量时，将减少读取内存的操作，提升运行性能。
>
> 【描述】TPipe是用来管理全局内存和同步的框架，用户可以调用TPipe的接口，为TQue/TBuf进行内存分配。在编写Ascend C算子过程中，经常用一个类存放计算所需的相关变量，这里称类名为KernelExample。当TPipe对象在KernelExample类的实现中定义并初始化时，TPipe对象的内存空间在整个KernelExample对象的内存空间之中；需要注意的是，创建TPipe对象时，对象初始化会设置全局变量的TPipe指针，这导致KernelExample对象的内存有被外部污染的风险，此时编译器的编译优化将采取保守策略，不会对KernelExample对象中的Scalar变量进行常量折叠和常量传播。因此，在任何场景下，我们都建议将TPipe对象创建于KernelExample类外部，使得TPipe对象的内存空间独立于KernelExample类对象的内存空间，触发编译器对KernelExample类内Scalar的编译优化，减少算子Scalar指令耗时。

【原文位置】"【优先级】"行、"【编译器背景知识】"段、"【描述】"段

【它说了什么】TPipe 放在算子类内部会让编译器放弃对该类 Scalar 变量的常量折叠/传播，官方建议"在任何场景下"把 TPipe 建在 KernelExample 类外部，以减少 Scalar 指令耗时。

【官方原文】（性能对比）
> 【性能对比】
>
> **图1** aiv_scalar_time优化前后对比
> ![](/assets/aiv_time.uQwu_-nY.png "aiv_scalar_time优化前后对比")
>
> **图2** aiv_scalar_ratio优化前后对比
> ![](/assets/aiv_ratio.B4piXX6l.png "aiv_scalar_ratio优化前后对比")
>
> 通过性能数据对比可以看出，Scalar优化效果显著，平均时间从281us减少到236us，下降17%；平均scalar_time时延占比从21%下降到17%。因此在Scalar bound（达到上限）的场景下可以使用此优化措施。

【原文位置】"【性能对比】"小节（两张图 + 一段结论）

【它说了什么】官方自报：该改造后平均耗时 281 µs → 236 µs（原文称"下降17%"），scalar_time 占比 21% → 17%（数字全部为原文抄录，本文未复算）。

---

## 核函数（Kernel）内删除Workspace相关冗余操作

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html

【官方原文】
> 【优先级】中
>
> 【描述】在Ascend C算子工程中，编写核函数（Kernel）时传入的参数workspace已经直接赋值为用户Workspace，因此无需再通过SetSysWorkspace和GetUserWorkspace来设置和获取Workspace。减少这些冗余判断后，编译器可以在不使用该参数的情况下进一步优化未用到的workspace变量。

【原文位置】"【描述】"段

【它说了什么】算子工程里 Kernel 入参 `workspace` 已是用户 Workspace，不必再判空、不必再 `SetSysWorkspace`/`GetUserWorkspace`；删掉后编译器可进一步优化。

【官方原文】（反例代码中与本条对应的 7 行）
> ```cpp
>     // 反例，冗余判断
>     if (workspace == nullptr) {
>         return;
>     }
>     SetSysWorkspace(workspace);
>     __gm__ uint8_t* userWS = GetUserWorkspace(workspace);
>     if (userWS == nullptr) {
>         return;
>     }
> ```

【原文位置】"【反例】"代码块开头

【它说了什么】给出被官方点名删除的具体 7 行冗余代码。

---

## 设置DCI编译选项来减少算子尾开销

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/dci_compile_option.html

【官方原文】
> 说明 该性能优化建议适用于如下型号：
>
> - Ascend 950PR&950DT系列产品
>
> 【优先级】高
>
> 【描述】算子执行结束时，需要将DCache置为无效，防止后续算子继续使用DCache中的数据而受到影响。可以通过在编译选项中添加--cce-no-dcache-flush，用于在算子尾部增加DCI（DataCacheInvalid）指令来使DCache失效。如果不开启该选项，则会默认增加DCCI（DataCacheCleanAndInvalid）指令来使DCache失效。
>
> 插入DCI指令相比于插入DCCI指令，其减少了数据从DCache同步到GM（Clean）的过程，性能上会有一定优势。插入DCCI是一种额外的容错保证，如果开发者使用了\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数时，没有正确的调用DataCacheCleanAndInvalid接口来保证Cache一致性，编译框架自动插入DCCI恰好可以保证算子精度正常。
>
> 所以在如下场景，可以通过开启该编译选项来降低算子尾部开销：
>
> - 算子使用\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数时，正确的使用DataCacheCleanAndInvalid接口，手动将数据从DCache中回刷到GM上，保证Cache的一致性。不依赖编译框架自动插入DCCI指令来保证一致性。
> - 算子不包含使用\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数的代码。

【原文位置】页首"说明"框（型号限定）、"【优先级】"行、"【描述】"段、"所以"引导的两个 `-` 列表项

【它说了什么】在 Ascend 950PR&950DT 上可用 `--cce-no-dcache-flush` 把尾部的 DCCI 换成 DCI，省掉 DCache→GM 的 Clean 过程；前提是算子自己已保证 DCache 一致性。

> ⚠️ **适用性注意（本仓事实，不是文档内容）**：该页在页首"说明"框内把适用范围限定为 **Ascend 950PR&950DT 系列产品**。判题机是 910B3 类（见 `AGENTS.md` §0.0"千域云 910B2 / 判题机 910B3 类"），本页未声明 910B 适用。

---

## 3.8.2.1 核间负载均衡

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/tiling_strategy/inter_core_load_balance.html

【官方原文】
> 【优先级】：中
>
> 【描述】AI处理器的物理核数是固定的，当L2 Cache切分之后，可能发生部分核有计算拖尾的情况，即每次所有核计算量除以每个核处理的数据量不能被核数整除，导致最后需要部分尾核来计算尾块数据。而在尾核计算时，部分核始终处于空闲状态，从而使得算子的整体性能变差。如[图1](#fig26395321518)，假设总的数据量为TotalSize，L2 Cache切分之后分为两份TotalSize / 2，每个核每次的计算量为TotalSize / 2 / 25，即需要25个核进行处理，由于AI处理器的核数为20，因此每次计算时，1到5核的每个核需要多算一份数据，导致发生拖尾的情况。
>
> 更详细的多核Tiling切分过程请参见[多核Tiling切分](../../simd_operator_impl/vector_programming_basic_api/multi_core_tiling/overview.html)。

【原文位置】"【描述】"段（含 TotalSize / 20 核 / 25 核 的算例）

【它说了什么】当"总计算量 ÷ 单核处理量"不能被核数整除时，尾核计算期间其余核空闲，整体性能变差；官方随后用"调整拖尾核的位置"给出正例。

【官方原文】（正例）
> 【正例】
>
> 针对上述切分策略，调整拖尾核的位置后可以达到全局负载最优，如[图2](#fig133658471154)所示。完成所有计算时，1到10核多一次数据块的计算，可以实现全局负载最优。

【原文位置】"【正例】"小节

【它说了什么】官方给的规避写法是"调整拖尾核的位置"使各核的数据块数尽量拉平（而不是改变总核数）。

---

## 避免同地址访问

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_same_address_access.html

【官方原文】
> 【优先级】高
>
> 说明 该性能优化指导适用于如下产品型号：
>
> -   Ascend 950PR&950DT系列产品
>
> -   Atlas A3系列产品
>
> -   Atlas A2系列产品
>
> 【描述】MTE2、MTE3、Scalar等单元访问Global Memory数据时，其地址请求会按照512字节粒度对齐后进行处理。当同时访问Global Memory的数据，且地址处于连续的512字节范围内时，由于数据一致性的原因，多个请求会被串行处理，进而影响数据搬运效率。
>
> 当前算子执行机制保证用户核函数（Kernel）入参（包括Workspace/Tiling）的地址512字节对齐，因此开发者只需要根据地址的偏移量即可判断两个地址是否会落入连续的512字节范围内。
>
> 如下图所示，AI Core内的各个核对Global Memory的数据同时发出读写请求，尽管addr0~addr5是多个不同的地址，但因为落在连续的512字节范围内，被视为同一个地址请求，此时这几个数据请求会被串行处理，数据访问效率会降低。同地址访问的影响受同时访问的核数影响，同地址访问的核数越多时，串行导致的性能劣化越严重。
>
> ![](/assets/reduce_opt.CINSLhDE.png)
>
> 避免同地址访问的方法主要是**调整数据访问顺序**。下文介绍配套的样例请参考[DataCopy最佳实践样例](https://gitcode.com/cann/asc-devkit/tree/master/examples/01_simd_cpp_api/05_best_practices/04_memory_access/data_copy)中的优化点4。

【原文位置】"【优先级】"行、"说明"框、"【描述】"段（共 4 段正文 + 1 张图）

【它说了什么】GM 地址请求按 **512 字节**粒度对齐处理；多个核同时访问落在同一连续 512 B 范围内的地址时，请求被**串行**处理；同时访问的核数越多劣化越严重；官方给的规避手段是"调整数据访问顺序"。

> **★ 特别提醒 (b)：所有核在入口读同一份数据（同地址访问冲突）—— 本页就是官方专页，全文核心已逐字抄在上方。**
>
> 其中最关键的两句（逐字）：
>
> **"当同时访问Global Memory的数据，且地址处于连续的512字节范围内时，由于数据一致性的原因，多个请求会被串行处理，进而影响数据搬运效率。"**
>
> **"同地址访问的影响受同时访问的核数影响，同地址访问的核数越多时，串行导致的性能劣化越严重。"**
>
> ⚠️ 页码适用范围含 **Atlas A2 系列产品**（判题机 910B 属该系列；本仓 `AGENTS.md` §0.0 记"判题机 910B3 类"）。

【官方原文】（优化写法：块组内轮转访问顺序）
> **调整数据访问顺序**
>
> 本节以Atlas A2系列产品或Atlas A3系列产品上一个形状为 \[6144, 512\]的half类型输入进行GM到Unified Buffer（UB）搬运这一种场景为例，说明如何通过调整数据访问顺序规避同地址访问冲突，该场景使用48个核参与搬运，即`numBlocks=48`。
>
> 为了体现同地址冲突的影响，上述场景关闭L2Cache hint。输入每行数据大小为1024字节（512个half），Tile为 (\[128, 64\])，通过`DataCopyPad`完成GM到UB搬运。每个核都会完整载入一遍输入矩阵，N方向按64列切分，单次搬运数据量为`128 * 64 * 2`字节。原始实现中，所有核按相同的mBlockIdx顺序访问同一输入矩阵，容易在同一时刻访问相同的GM地址段；优化实现中，每个核按 ((mBlockIdx + blockIdx) % numBlocks)在块组内轮转访问顺序，降低同地址访问冲突概率。

【原文位置】"**调整数据访问顺序**"小节第 1–2 段

【它说了什么】官方样例（48 核、同一矩阵每核各载一遍）中，把所有核"同一时刻访问同一 mBlockIdx"改成"按 `(mBlockIdx + blockIdx) % numBlocks` 在块组内轮转"，以降低同地址冲突概率。

【官方原文】（对照表：实现方案 / 实现方法 / 示例代码）
> | 实现方案 | 原始实现 | 优化实现 |
> | --- | --- | --- |
> | 实现方法 | `offsetAddr=false`，所有核按相同顺序访问完整输入矩阵，均从同一个mBlockIdx开始搬运，容易产生同地址访问冲突。 | `offsetAddr=true`，所有核按块组内轮转顺序访问完整输入矩阵，使不同核在同一时刻尽量访问不同的GM地址段。 |
>
> 优化实现代码：
> ```cpp
> uint32_t blockIdx = AscendC::GetBlockIdx();
> for (uint32_t mBlockIdx = 0;
>      mBlockIdx < fullMBlockCount;
>      mBlockIdx++) {
>     // 优化实现：在每组numBlocks 个M块内，
>     // 按当前核的blockIdx轮转访问顺序。
>     uint32_t blockGroupStart =
>         (mBlockIdx / numBlocks) * numBlocks;
>     uint32_t curMBlockIdx = blockGroupStart +
>         (mBlockIdx + blockIdx) % numBlocks;
>     uint32_t mStart = curMBlockIdx * singleCoreM;
>     DataCopyPad(...) // 搬运逻辑相同
> }
> ```
>
> 访问顺序示例：本样例中`numBlocks=48`。原始实现下，48个核在同一时刻访问相同的`curMBlockIdx`：T0时刻均访问M0，T1时刻均访问M1，T2时刻均访问M2，依次类推。 / 优化实现下，不同核在同一时刻访问不同的`curMBlockIdx`：T0时刻`block0`访问M0、`block1`访问M1、`block46`访问M46、`block47`访问M47；T1时刻分别访问M1、M2、M47、M0。

【原文位置】"调整数据访问顺序"小节的对照表（"实现方法"行、"示例代码"行、"访问顺序示例"行）

【它说了什么】给出可直接照抄的 `(mBlockIdx + blockIdx) % numBlocks` 轮转代码与 48 核下的访问时刻示例。

【官方原文】（度量入口）
> 说明 你可以通过执行如下命令行，通过msOpProf工具获取上述示例的性能数据并进行对比。
>
> ```
> msopprof ./demo
> ```
>
> 重点关注op\_summary\_\*.csv中的MTE2搬运相关指标。

【原文位置】页面末尾"说明"框

【它说了什么】官方要求用 `msopprof` 跑样例、看 `op_summary_*.csv` 的 MTE2 指标来度量这一项。

---

## 尽量一次搬运较大的数据块

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/transfer_larger_data_blocks.html

【官方原文】
> 【优先级】高
>
> 【描述】搬运不同大小的数据块时，对带宽的利用率（有效带宽/理论带宽）不一样。根据实测经验，单次搬运数据长度16KB以上时，通常能较好地发挥出带宽的最佳性能。因此对于单次搬运，应考虑尽可能的搬运较大的数据块。下图展示了某款AI处理器上实测的不同搬运数据量下带宽的变化图。
>
> 说明
>
> 测试数据与处理器型号相关，且实际测试时可能会存在略微抖动，具体带宽数值并不一定和下文的测试数据严格一致。
>
> **图1** UB->GM方向不同单次搬运数据量下实际占用带宽的变化
>
> **图2** GM->UB方向不同单次搬运数据量下实际占用带宽的变化

【原文位置】"【描述】"段 + "说明"框 + 图1/图2 标题

【它说了什么】官方称"单次搬运数据长度 16 KB 以上时，通常能较好地发挥出带宽的最佳性能"；曲线图本身是图片，正文未给数值。

---

## 高效的使用搬运API

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/efficient_transfer_api.html

【官方原文】
> 【优先级】高
>
> 说明
>
> 本文介绍的优化建议不依赖具体API。为便于理解，"优化原理"小节沿用Basic API的接口及术语进行说明；不同API下的具体实现请参见[不同API下的实现](#different_api_implementations)。
>
> ## 优化原理
>
> 【描述】在使用搬运API时，应该尽可能地通过配置搬运控制参数实现连续搬运或者固定间隔搬运，避免使用for循环，二者效率差距极大。如下图示例，图片的每一行为16KB，需要从每一行中搬运前2KB，针对这种场景，使用for循环遍历每行，每次仅能搬运**2**KB。若直接配置DataCopyParams的blockCount、blockLen、srcStride和dstStride，则可以达到一次搬完的效果，每次搬运**32**KB；参考[尽量一次搬运较大的数据块](transfer_larger_data_blocks.html)章节介绍的搬运数据量和实际带宽的关系，建议一次搬完。

【原文位置】"【优先级】"行、"说明"框、"优化原理"→"【描述】"段

【它说了什么】官方明确"避免用 for 循环逐段搬、改用 blockCount/blockLen/srcStride/dstStride 一次搬"，并称"二者效率差距极大"；给出 16 行 ×2 KB = 32 KB 一次搬的算例。

【官方原文】（Basic API 反例 / 正例）
> 【反例】
>
> 每次搬运一行的有效数据，循环提交16次DataCopy。
>
> ```cpp
> constexpr int32_t copyWidth = 2 * 1024 / sizeof(float);
> constexpr int32_t imgWidth = 16 * 1024 / sizeof(float);
> constexpr int32_t imgHeight = 16;
> for (int32_t i = 0; i < imgHeight; ++i) {
>     DataCopy(tensorIn[i * copyWidth], tensorGM[i * imgWidth], copyWidth);
> }
> ```
>
> 【正例】
>
> 通过DataCopyParams一次提交16行的搬运。
>
> ```cpp
> constexpr int32_t copyWidth = 2 * 1024 / sizeof(float);
> constexpr int32_t imgWidth = 16 * 1024 / sizeof(float);
> constexpr int32_t imgHeight = 16;
> DataCopyParams copyParams;
> copyParams.blockCount = imgHeight;
> copyParams.blockLen = copyWidth / 8; // 单位为32字节，每块有8个float。
> copyParams.srcStride = (imgWidth - copyWidth) / 8; // 源块间空隙，单位为32字节。
> copyParams.dstStride = 0; // 目的数据块连续排列。
> DataCopy(tensorIn, tensorGM, copyParams);
> ```
>
> 采用该方式时，需要注意以下事项：
>
> -   此处DataCopyParams的块长度与块间间隔以32字节为单位，不能照搬950 C API的字节步长。
> -   源、目的参数顺序为目的LocalTensor在前、源GlobalTensor在后。
> -   使用搬运结果前需通过队列或事件保证搬入完成。

【原文位置】"2.2 Basic API"小节的"【反例】/【正例】/注意事项"

【它说了什么】Basic API 下的 stride 单位是 **32 字节**、`srcStride` 是"块间空隙"而不是"块首间距"（与 C API 相反），且使用前需队列/事件同步。

---

## GM地址尽量512B对齐

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/gm_address_512b_alignment.html

【官方原文】
> 【优先级】高
>
> 【描述】由于AI处理器内部设计约束，从GM向Local Memory搬运数据时，保证GM地址512B对齐可以最有效的发挥出带宽的效率。如下图示例，展示了在512B对齐以及32B对齐情况下单核的带宽效率：搬运同等数据量，带宽差距最大的情况，32B对齐场景只能达到512B对齐场景的70%。
>
> 说明 该性能优化手段适用于如下产品型号：
>
> -   Ascend 950PR&950DT系列产品
>
> -   Atlas A2系列产品
>
> -   测试数据与处理器型号相关，且实际测试时可能会存在略微抖动，具体带宽数值并不一定和下文的测试数据严格一致。

【原文位置】"【描述】"段 + "说明"框

【它说了什么】GM 地址 512 B 对齐对带宽最有利，原文自报"带宽差距最大的情况，32B对齐场景只能达到512B对齐场景的70%"。

---

## 非对齐场景减少无效数据的搬运

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/reduce_invalid_data_transfer.html

【官方原文】
> 【优先级】中
>
> 说明 该性能优化建议适用于如下型号：
>
> -   Ascend 950PR&950DT系列产品
>
> 【描述】在非对齐数据搬运场景中，Ascend 950PR&950DT系列产品在Basic API层面提供了DataCopyPad接口，该接口支持Normal、Compact（紧凑）两种搬运模式。搬运多块非32B对齐数据块的场景下，使用Compact模式可以减少搬运的无效数据量，节省带宽。
>
> 假设需要搬运三个数据块，每块数据块大小为48B，数据类型为float类型。除了这三个48字节的数据块之外，其他所有数据均为无效数据。
>
> 【总结】通过比较可以发现，搬运多个非32B对齐的数据块时，连续排列并只在末尾补齐，可以减少无效数据量，节省带宽。

【原文位置】"说明"框、"【描述】"段、"【总结】"段

【它说了什么】`DataCopyPad` 有 `Normal` / `Compact` 两种模式；多块非 32 B 对齐时用 `Compact`（连续排列、只在末尾补齐）可少搬无效数据。原文算例：三块 48 B，`Normal` 搬 192 B 含 48 B 无效，`Compact` 搬 160 B 含 16 B 无效。

【官方原文】（Basic API 正例代码关键行）
> ```cpp
> AscendC::DataCopyPad<T, AscendC::PaddingMode::Compact>(xLocal, xGm, dataCopyParams, dataCopyPadParams);
> ```

【原文位置】"2.2 Basic API"→"【正例】"代码块末行

【它说了什么】Basic API 侧用模板参数 `PaddingMode::Compact` 切换模式，参数结构与 Normal 模式完全相同。

> ⚠️ **适用性注意（本仓事实）**：该页"说明"框把适用范围限定为 **Ascend 950PR&950DT 系列产品**；`PaddingMode::Compact` 这个模板参数在本页被写作 950 的能力，**本页未声明 910B/A2 可用**。（本仓 `AGENTS.md` §0.5 亦记有"`DataCopyPad` 长度够但基址非 32 B 对齐"已读死。）

---

## 开启Double Buffer

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/enable_double_buffer.html

【官方原文】
> 【优先级】中
>
> ## 优化原理
>
> 【描述】执行于AI Core上的指令队列主要包括如下几类：Vector（矢量）指令队列V、Cube（矩阵）指令队列M、Scalar（标量）指令队列S和搬运指令队列Memory Transfer Engine 1（MTE1）/Memory Transfer Engine 2（MTE2）/Memory Transfer Engine 3（MTE3）。不同指令队列间的相互独立性和可并行执行特性，是Double Buffer优化机制的基石。
>
> 以纯Vector计算为例，矢量计算前后的CopyIn、CopyOut过程使用搬运指令队列（MTE2/MTE3），Compute过程使用Vector指令队列（V）。不同指令队列可并行执行，意味着CopyIn、CopyOut过程和Compute过程可以并行。如下图所示，考虑一个完整的数据搬运和计算过程，CopyIn过程将数据从Global Memory（GM）搬运到Local Memory（LM），Vector计算单元完成Compute计算后，经过CopyOut过程将计算结果搬回GM。

【原文位置】"【优先级】"行 + "优化原理"→"【描述】"段

【它说了什么】Double Buffer 成立的前提是"指令队列之间可并行"：MTE2（搬入）/ V（计算）/ MTE3（搬出）分属不同队列。

【官方原文】（Ping/Pong 时序表）
> **表1** Ping/Pong Double Buffer的三个时间点
>
> | 执行阶段 | t0  | t1  | t2  |
> | --- | --- | --- | --- |
> | MTE2搬入 | 数据块0输入到Ping输入区 | 数据块1输入到Pong输入区 | 数据块2输入到Ping输入区 |
> | Vector计算 | 无   | 计算数据块0（Ping） | 计算数据块1（Pong） |
> | MTE3搬出 | 无   | 无   | 数据块0结果从Ping输出区搬出 |
>
> t2时，Ping中的输入区和输出区相互独立，因此数据块2搬入和数据块0搬出可以同时执行。
>
> 总体来说，Double Buffer是基于MTE指令队列与Vector指令队列的独立性和可并行性，通过将数据搬运与Vector计算并行执行以隐藏大部分的数据搬运时间，并降低Vector指令的等待时间，最终提高Vector单元的利用效率。

【原文位置】"表1"及其后两段

【它说了什么】Ping/Pong 交替后，搬入/计算/搬出可跨数据块重叠；原文还自报"CopyIn、Compute、CopyOut 三阶段耗时相同时 Vector 利用率仅为三分之一"（该句在图2 说明段，含"假设"二字，是定性示例，不是测量值）。

【官方原文】（**使用说明：什么时候 Double Buffer 不划算**）
> ### 使用说明
>
> 多数情况下，采用Double Buffer能有效提升Vector的利用率，缩减算子执行时间。然而，Double Buffer机制缓解Vector闲置问题，并不代表它总能带来明显的整体性能提升。例如：
>
> -   当数据搬运时间较短，而Vector计算时间较长时，由于数据搬运在整个计算过程中的时间占比较低，Double Buffer机制带来的性能收益会偏小。
> -   当原始数据较小且Vector可以一次性完成所有数据量的计算时，无法形成跨数据块的流水重叠，额外的缓冲区和同步处理可能使效果适得其反。
>
> 使用Double Buffer还需要满足以下条件：
>
> -   单核数据能够切分为至少两个数据块，使相邻数据块可以交替使用两组缓冲区。
> -   Unified Buffer（UB）能够容纳两组输入和输出缓冲区以及算子所需的其他临时数据。
> -   同一缓冲区的写入、读取和再次复用顺序能够通过相应编程方式的同步机制正确管理。
> -   缓冲区地址和数据搬运长度满足目标产品及搬运接口的对齐要求，尾块按照实际数据长度进行处理。

【原文位置】"### 使用说明"小节（两个 `-` 列表 + "使用Double Buffer还需要满足以下条件"四项）

【它说了什么】官方明说 Double Buffer **不是万灵药**：数据量小到"Vector 一次性算完"时形成不了重叠，"额外的缓冲区和同步处理可能使效果适得其反"；启用前提是单核数据能切成 ≥2 块且 UB 装得下两组。

【官方原文】（Basic API 开关就是 `InitBuffer` 的 `num`）
> 采用`TPipe/TQue`管理资源时，通过在算子类的`Init`函数中调用`InitBuffer`初始化队列，并设置内存块数量，控制是否开启Double Buffer。`num`参数设置为1时，每个队列分配一个内存块，不开启Double Buffer；设置为2时，每个队列分配两个内存块，开启Double Buffer。
>
> 采用该方式时，需要注意以下事项：
>
> -   `InitBuffer`应在算子类的`Init`函数中调用，三个参数依次表示队列、内存块数量和单个内存块的字节数。
> -   开启Double Buffer后，输入和输出队列占用的UB空间增加为原来的两倍，需要重新计算单个数据块的长度和循环次数。
> -   `Process`中的循环次数取决于Tiling切分结果。上述`round`仅用于展示开启前后的代码位置，不能作为所有算子的固定计算方式。
> -   如果尾块不能满足主块的Double Buffer切分条件，应单独处理尾块。

【原文位置】"2.2 Basic API"小节开头段 + 末尾注意事项

【它说了什么】`TQue` 的 auto-sync 由 `InitBuffer(queue, num, bytes)` 的 `num` 决定：1 = 无 Double Buffer，2 = 开；开启后 UB 占用翻倍；尾块要单独处理。

---

## 基于全局掩码复用的计算性能优化

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html

【官方原文】
> 说明 该性能优化建议适用于如下产品型号：
>
> -   Atlas A3系列产品
>
> -   Atlas A2系列产品
>
> 【优先级】高
>
> 【描述】当**连续执行多个**向量计算操作（如多次Adds、Muls等）且这些操作共享**相同的掩码配置参数**（如掩码长度、掩码值和掩码模式一致）时，存在性能优化空间。此时，若每次调用计算接口时都启用内部掩码设置（即**isSetMask=true**），将被迫重复执行一整套掩码初始化流程：包括设置掩码模式SetMaskCount、设置掩码值（SetVectorMask）、重置掩码（ResetMask）以及重置掩码模式（SetMaskNorm）。这一系列操作在硬件层面需要耗费大量cycle，尤其在高频计算中，会拖慢整体执行效率。在计算规模较小时，由于实际计算耗时短，而掩码配置的固定开销占总耗时比例较高，优化策略能显著降低相对开销，实现高比例性能提升。
>
> 【优化方案】
>
> 在这些场景中，掩码配置保持不变的情况下，遵循"**一次性全局配置，后续复用**"的核心原则：在所有连续计算操作执行之前，通过调用**SetVectorMask**接口完成**全局掩码**的一次性、完整设置mask；随后，所有后续的向量计算接口调用均应将**isSetMask**参数设置为**false**，以明确指示接口跳过内部掩码设置流程，直接**复用已预置**的全局掩码状态。

【原文位置】"说明"框、"【优先级】"行、"【描述】"段、"【优化方案】"段

【它说了什么】每条向量指令若 `isSetMask=true` 都要重复走 SetMaskCount→SetVectorMask→ResetMask→SetMaskNorm 四步；在**小计算规模**下这套固定开销占比高，官方给的写法是"全局设置一次 mask + 后续 `isSetMask=false`"。

【官方原文】（唯一的量化句）
> 理论分析：SetMaskCount、SetMask、ResetMask、SetMaskNorm四个接口，每个接口调用耗时1cycle，连续调用180次Adds计算接口，共节省4×180 = 720cycles。

【原文位置】"【优化方案】"段之后的"理论分析"一句

【它说了什么】官方自报：4 个 mask 接口各 1 cycle，故每条向量指令复用 mask 可省 4 cycle；180 次 Adds 的算例共省 720 cycle（原文数字，本文未复算）。

> **★ 与本仓的直接相关点（只陈述文档与源码事实，不做推算）**：该页"说明"框适用范围含 **Atlas A2 系列产品**；本仓向量臂每个查询都调用 `CompareScalar` + `GatherMask`（见 `AGENTS.md` §0.1 四刀分解），若这些调用的 `isSetMask` 为 true，则按本页说法每条指令都带 4 步 mask 初始化。**本仓尚未核对 `isSetMask` 实参** ⇒ 记为待核项，不作收益断言。

---

## Vector算子灵活运用Counter模式

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html

【官方原文】
> 【优先级】高
>
> 【描述】Normal模式下，通过迭代次数repeatTimes和掩码mask，控制Vector算子中矢量计算API的计算数据量；当用户想要指定API计算的总元素个数时，首先需要自行判断是否存在不同的主块和尾块，主块需要将mask设置为全部元素参与计算，并且计算主块所需迭代次数，然后根据尾块中剩余元素个数重置mask，再进行尾块的运算，在此过程中涉及大量Scalar计算。
>
> Counter模式下，用户不需要计算迭代次数以及判断是否存在尾块，将mask模式设置为Counter模式后，只需要设置mask为{0,总元素个数}，然后调用相应的API，处理逻辑更简便，减少了指令数量和Scalar计算量，同时更加高效地利用了指令单次执行的并发能力，进而提升性能。

【原文位置】"【优先级】"行 + "【描述】"两段

【它说了什么】Counter 模式把"算 repeatTimes + 主尾块两次设 mask"换成"一次 `SetMaskCount` + `SetVectorMask<...,MaskMode::COUNTER>(总元素数)`"，从而省掉标量计算。

【官方原文】（正例代码，与本仓写法最接近的一版）
> ```cpp
> AscendC::SetMaskCount();
> AscendC::SetVectorMask<DTYPE_X, AscendC::MaskMode::COUNTER>(ELE_SIZE);  // 设置counter模式mask，总共计算15000个数
> AscendC::Add<DTYPE_X, false>(zLocal, xLocal, yLocal, AscendC::MASK_PLACEHOLDER, 1, binaryParams);                // MASK_PLACEHOLDER值为0，此处为mask占位，实际mask值以SetVectorMask设置的为准
> AscendC::ResetMask();  // 还原mask值
> ```

【原文位置】"【正例】"代码块

【它说了什么】Counter 模式下一次调用即可覆盖全部元素（原例 15000 个 half），无需主/尾块两次设 mask。

---

## 选择低延迟指令，优化归约操作性能

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html

【官方原文】
> 【优先级】高
>
> ## 优化原理
>
> 指令执行延迟（Instruction Execution Latency）指的是一条指令从开始执行到完全完成（即所有操作结束，结果可用）所消耗的时间，它直接影响程序的响应速度和实时性。在延迟敏感的场景中，降低指令执行延迟是提升性能的关键。下文以归约操作为例，介绍了几种归约方案的性能对比，便于开发者在使用归约指令时，能够根据具体的数据规模和场景，选择性能更高的方案。
>
> 根据单指令性能测试数据（开发者可以自行测试）分析，ReduceRepeat等归约指令的延迟时间约为Add指令的2-5倍。因此，对于连续数据的归约操作，可以采用Add指令和ReduceRepeat指令的组合，以优化整体性能。该方案简称为**二分累加方案**，具体方案说明如下：
>
> -   二分累加：将数据一分为二，使用Add指令将两部分数据相加；将相加后的结果再次一分为二，继续使用Add指令进行累加，重复此过程。
> -   当二分累加后的数据量小于等于256Byte（ReduceRepeat一条指令一个Repeat的数据操作量），使用ReduceRepeat指令，一次执行得到归约结果。

【原文位置】"优化原理"节前两段 + 两条 `-` 列表

【它说了什么】归约类指令延迟是 Add 的 2–5 倍（原文自报）；官方推荐先用 Add 做二分累加，数据量 ≤256 B 后再用 `ReduceRepeat` 收尾。

【官方原文】（性能数据表）
> 【性能数据】
>
> 输入shape为30000，数据类型为float时，如下示例的性能数据对比如下，数据单位为cycle，通过GetSystemCycle接口获取。
>
> | 二分累加方案 | ReduceRepeat单指令操作 |
> | :--- | :--- |
> | 172 | 242 |
>
> **表1** 两次ReduceRepeat、三次ReduceDataBlock、一次ReduceDataBlock加一次ReduceRepeat，三种归约操作的性能数据（循环100次的时间总和）
>
> | 两次ReduceRepeat | 三次ReduceDataBlock | 一次ReduceDataBlock加一次ReduceRepeat |
> | :--- | :--- | :--- |
> | 13us | 13.94us | 8.44us |

【原文位置】"二分累加方案和归约类指令方案的对比"→"【性能数据】"；"ReduceDataBlock和ReduceRepeat归约方案对比"→"【性能数据】"+"表1"

【它说了什么】原文自报两组读数：30000 float 二分累加 172 cycle vs ReduceRepeat 242 cycle；256 float 循环 100 次为 13 µs / 13.94 µs / 8.44 µs（三方案）。数字全为抄录。

---

## 启用Iterate或IterateAll异步接口避免AIC/AIV同步依赖

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/enable_iterate_avoid_sync.html

【官方原文】
> 【优先级】高
>
> 【描述】在MIX场景，即AIC（AI Cube核）和AIV（AI Vector核）混合编程中，调用Matmul Iterate或者IterateAll时，AIV发送消息到AIC启动Matmul计算。若通过Iterate<true>同步方式，如[图1同步方式消息发送示意图](#fig99236286201)，每次调用都会触发一次消息发送，而通过Iterate<false>异步方式，如[图2 异步方式消息发送示意图](#fig1511392207)，仅第一次需要发送消息，后续无需发送消息，从而减少Cube与Vector核间交互，减少核间通信开销。因此，MIX场景推荐使用Iterate<false>或者IterateAll<false>异步接口（注意：使用异步接口时需要设置Workspace）。

【原文位置】"【优先级】"行 + "【描述】"段

【它说了什么】MIX 场景下同步版 `Iterate<true>` 每次迭代都发一次 AIV→AIC 消息，异步版 `Iterate<false>` 只有首次发送；官方推荐异步版，代价是必须设置 Workspace。

> ⚠️ **与本仓的关系（只陈述事实）**：本页推荐"异步 Iterate 需要设置 Workspace"，而本仓受赛题框架约束 `workspace[0] = 0`（`AGENTS.md` §3、§0.4 记 host L154-156）。本页**没有**给出"workspace=0 时如何做异步"的方案 ⇒ 本页建议对本仓**不可直接套用**，仅记录在案。

---

## 设置Kernel类型（官方 API 参考页，不在 asc.gitcode.com 树内）

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html

> 本页是 `asc.gitcode.com` 那棵实践树反复引用的 API 页（`core_count_kernel_type.html` 的"设置方法请参考设置核函数（Kernel）类型"直接跳到这里）。因为它是**判题机所用的 910beta3 手册口径**，故整页关键段落抄在此。

【官方原文】（产品支持情况）
> #### 产品支持情况
>
> | 产品  | 是否支持 |
> | :--- | :---: |
> | Atlas 350 加速卡 | √   |
> | Atlas A3 训练系列产品/Atlas A3 推理系列产品 | √   |
> | Atlas A2 训练系列产品/Atlas A2 推理系列产品 | √   |
> | Atlas 200I/500 A2 推理产品 | x   |
> | Atlas 推理系列产品AI Core | √   |
> | Atlas 推理系列产品Vector Core | x   |
> | Atlas 训练系列产品 | x   |

【原文位置】页首"产品支持情况"表

【它说了什么】`KERNEL_TASK_TYPE` 系列接口在 **Atlas A2 训练/推理系列**上支持（910B 属 A2 训练系列）。

【官方原文】（功能说明）
> #### 功能说明
>
> 用于用户自定义设置kernel类型，控制算子执行时只启动该类型的核，避免启动不需要工作的核，缩短核启动开销。

【原文位置】"功能说明"节

【它说了什么】官方对"设 Kernel 类型"的定性收益就是"避免启动不需要工作的核，缩短核启动开销"——与《设置合适的核数》页的"头开销随核数增加"同向。

【官方原文】（表2 kernel type 取值说明，逐行抄）
> 表2 kernel type取值说明
>
> | 参数  | 说明  |
> | :--- | :--- |
> | KERNEL\_TYPE\_AIV\_ONLY | 算子执行时仅启动AI Core上的Vector核：比如用户在host侧设置numBlocks为10，则会启动10个Vector核。 |
> | KERNEL\_TYPE\_AIC\_ONLY | 算子执行时仅启动AI Core上的Cube核：比如用户在host侧设置numBlocks为10，则会启动10个Cube核。 |
> | KERNEL\_TYPE\_MIX\_AIV\_1\_0 | AIC、AIV混合场景下，使用了多核控制相关指令时，设置核函数的类型为MIX AIV:AIC 1:0（带有硬同步），算子执行时仅会启动AI Core上的Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Vector核。<br><br>硬同步的概念解释如下：当不同核之间操作同一块全局内存且可能存在读后写、写后读以及写后写等数据依赖问题时，通过调用SyncAll()函数来插入同步语句来避免上述数据依赖时可能出现的数据读写错误问题。目前多核同步分为硬同步和软同步，硬同步是利用硬件自带的全核同步指令由硬件保证多核同步。 |
> | KERNEL\_TYPE\_MIX\_AIC\_1\_0 | AIC、AIV混合场景下，使用了多核控制相关指令时，设置核函数的类型为MIX AIC:AIV 1:0（带有硬同步），算子执行时仅会启动AI Core上的Cube核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核。 |
> | KERNEL\_TYPE\_MIX\_AIC\_1\_1 | AIC、AIV混合场景下，设置核函数的类型为MIX AIC:AIV 1:1，算子执行时会同时启动AI Core上的Cube核和Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核和10个Vector核。 |
> | KERNEL\_TYPE\_MIX\_AIC\_1\_2 | AIC、AIV混合场景下，设置核函数的类型为MIX AIC:AIV 1:2，算子执行时会同时启动AI Core上的Cube核和Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核和20个Vector核。 |
> | KERNEL\_TYPE\_AICORE | 算子执行时仅会启动AI Core，比如用户在host侧设置numBlocks为5，则会启动5个AI Core。 |
> | KERNEL\_TYPE\_VECTORCORE | 该参数为预留参数，当前版本暂不支持。 |
> | KERNEL\_TYPE\_MIX\_AICORE | 该参数为预留参数，当前版本暂不支持。 |
> | KERNEL\_TYPE\_MIX\_VECTOR\_CORE | 基于Ascend C开发的矢量计算相关的算子可以运行在Vector Core上，调用本接口传入该参数用于使能Vector Core。<br><br>使能Vector Core后，算子执行时会同时启动AI Core和Vector Core，用于并行计算。比如用户在host侧设置numBlocks为10，则会启动总数为10的AI Core和Vector Core。<br><br>需要注意的是，通过SetBlockDim设置核数时，需要大于AI Core的核数，否则不会启动VectorCore。 |

【原文位置】"参数说明"→"表2 kernel type取值说明"全表

【它说了什么】原文逐字钉死：**`numBlocks` 在 `AIV_ONLY` 与 `MIX_AIV_1_0` 下都直接等于"启动多少个 Vector 核"**（10 ⇒ 10 个 Vector 核）；只有 `MIX_AIC_1_1` / `MIX_AIC_1_2` 才会额外带 Cube 核（10 ⇒ 10 Cube + 10/20 Vector）。

【官方原文】（约束说明，全部四条 + 两条补充）
> #### 约束说明
>
> -   kernel type取值约束
>     -   Atlas 350 加速卡，支持KERNEL\_TYPE\_AIV\_ONLY、 KERNEL\_TYPE\_AIC\_ONLY、KERNEL\_TYPE\_MIX\_AIV\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_1、KERNEL\_TYPE\_MIX\_AIC\_1\_2。
>     -   Atlas A3 训练系列产品/Atlas A3 推理系列产品，支持KERNEL\_TYPE\_AIV\_ONLY、 KERNEL\_TYPE\_AIC\_ONLY、KERNEL\_TYPE\_MIX\_AIV\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_1、KERNEL\_TYPE\_MIX\_AIC\_1\_2。
>     -   Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持KERNEL\_TYPE\_AIV\_ONLY、 KERNEL\_TYPE\_AIC\_ONLY、KERNEL\_TYPE\_MIX\_AIV\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_0、KERNEL\_TYPE\_MIX\_AIC\_1\_1、KERNEL\_TYPE\_MIX\_AIC\_1\_2。
>     -   Atlas 推理系列产品，支持KERNEL\_TYPE\_AICORE、KERNEL\_TYPE\_MIX\_VECTOR\_CORE。
> -   **KERNEL\_TASK\_TYPE**优先级高于**KERNEL\_TASK\_TYPE\_DEFAULT**，同时设置了全局kernel type和某一个tiling key的kernel type，该tiling key的kernel type以**KERNEL\_TASK\_TYPE**设置的为准。
> -   没有设置全局默认kernel type的情况下，如果开发者只为其中的某几个tiling key设置kernel type，即部分tiling key没有设置kernel type，会导致算子kernel编译报错。
> -   当设置具体的kernel task type时，用户的算子实现需要与kernel type相匹配。比如用户设置kernel type为KERNEL\_TYPE\_MIX\_AIC\_1\_2，则算子内部实现应与核配比AIC:AIV为1:2相对应；若用户设置kernel type为KERNEL\_TYPE\_AIC\_ONLY， 则算子内部实现应该为纯cube逻辑，不应该存在vector部分的逻辑。其他的kernel type类似。
> -   **当纯cube或者纯vec算子强制设定kernel type为MIX类型时，workspace的大小不能设置为0，需要设置一个大于0的值（比如16、32等）。**
> -   使用Tiling模板编程时，需要通过ASCENDC\_TPL\_KERNEL\_TYPE\_SEL设置Kernel类型即可，无需再通过该接口进行设置，本接口不生效。

【原文位置】"约束说明"节全节

【它说了什么】

- A2/A3 支持 6 种类型（含 `AIV_ONLY`、`MIX_AIV_1_0`）；
- `KERNEL_TASK_TYPE(key,...)` 优先级高于 `KERNEL_TASK_TYPE_DEFAULT(...)`，且**未设全局默认而只给部分 key 设 = 编译报错**；
- **"纯 vec 算子强制设成 MIX 类型时，workspace 不能为 0"** —— 这条与本仓"纯 vec + `MIX_AIV_1_0` + `workspace[0]=0`"的组合直接冲突（本仓事实见 `AGENTS.md` §3/§4，非本页内容）；
- 用 Tiling 模板编程时 `ASCENDC_TPL_KERNEL_TYPE_SEL` 优先，本接口不生效（本仓使用 `ASCENDC_TPL_*` key）。

---

---

## 3.7.2 分析性能数据（**官方"头开销"量化就在这一页**）

URL: https://asc.gitcode.com/guide/operator_practice/performance_analysis/analyze_performance_data.html

【官方原文】（理论参数）
> ## 理论参数
>
> 理论性能为算子实际性能的理想目标。不同的硬件平台的硬件规格各异，理论性能可以帮助我们了解硬件的潜能，从而设定性能优化的目标。
>
> -   搬运相关流水（MTE1/MTE2/MTE3等）的理论耗时 = 搬运数据量（单位：Byte） / 理论带宽。例如：某款AI处理器的GM峰值带宽约为1.8TB/s，想要进行一次float数据类型、4096 \* 4096大小的矩阵搬运，搬运的理论耗时是sizeof(float) \* 4096 \* 4096 / 1.8TB/s = 37.28us（按照1TB =1012Byte来计算）。
>
>     说明
>
>     -   搬运指令同时存在时，会存在共享带宽的情况，并不能每条都以接近理论带宽的速率搬运数据。比如，当MTE2/MTE3同时进行GM读写时，搬运流水线的耗时应该是（MTE2搬运量 + MTE3搬运量）/ GM带宽。
>     -   搬运不同大小的数据块时，对带宽的利用率（有效带宽/理论带宽）不一样。针对每次搬运数据量较小的情况，实测性能达不到理论带宽。
>
> -   计算相关流水（Cube/Vector/Scalar等）的理论耗时 = 计算数据量（单位：Element） / 理论算力。例如：某款AI处理器对float数据类型的Vector理论峰值算力为11.06TOPS，想要进行一次32K float类型的Element单指令计算，计算的理论耗时是32K / 11.06TOPS = 0.003us （按照1K =1000来计算）。

【原文位置】"## 理论参数"节两条 `-` 列表 + 其下的"说明"子条

【它说了什么】给出了"理论耗时"的两条公式（搬运 = 字节/带宽；计算 = 元素/算力），并明确"小数据块实测达不到理论带宽"。

【官方原文】（方法二：Block Dim 判据）
> -   **方法二：通过上板Profiling分析Tiling情况**
>
>     查看上板Profiling解析后的op\_summary\_\*.csv文件分析Tiling情况。
>
>     **图3** op\_summary\_\*.csv示例
>
>     上图示例中为某款AI处理器上获取的数据，通过硬件平台可以查看该AI处理器有48个Vector核，Mul算子是一个纯Vector算子，但是有些场景没有用满所有Vector核（Block Dim < 48），造成算力浪费。那么下一步的主要优化方向为[Tiling优化](../simd_operator_optimization/tiling_strategy/tiling_strategy.html)。

【原文位置】"## 查找瓶颈"→"方法二"整条

【它说了什么】官方判定"Block Dim < 核数"即"造成算力浪费"，优化方向给的是 Tiling 优化。

【官方原文】（方法四：头开销 —— **本页最硬的一段**）
> -   **方法四：通过上板Profiling查看头开销**
>
>     头开销是算子执行计算前产生的时延，包含核启动、核取址TLB MISS、同地址访问（由于硬件限制，多核同时访问相同内存地址冲突带来额外的时延）以及变量资源初始化带来的时延。以Atlas A2系列产品为例，满核头开销约为20~21微秒。对于推理领域等本身延迟为微秒级别的算子，头开销是一个值得优化的对象。
>
>     通过**上板Profiling**数据（空核函数（Kernel）时的TaskDuration数据）可以看到每个核的启动开销耗时，继而通过**使用恰当的核数和算子核函数（Kernel）类型**等方法来不断的实践，尝试找到最优的配置，具体优化方向可以参考[头尾开销优化](../simd_operator_optimization/overhead_optimization/overhead_optimization.html)。

【原文位置】"## 查找瓶颈"→"方法四"整条

【它说了什么】官方把"头开销"的四个来源复述了一遍（含**同地址访问**），并直接给出 A2 系列的量级：**"满核头开销约为20~21微秒"**，且点名"微秒级算子"该优化这里；度量方法是"**空核函数（Kernel）时的 TaskDuration**"。

> **★ 特别提醒 (a) 的第二处官方出处**：本页把"µs 级算子要打头开销"写成了明确判断句，并给出 A2 的量化区间
> **"满核头开销约为20~21微秒"**。这是本报告找到的**唯一一处官方给出的头开销绝对量级**（原文数字，未做任何换算）。
> 它同时也是 (b) 的第三处出处（"同地址访问…带来额外的时延"）。

【官方原文】（方法一：怎么读 op_summary）
> -   **方法一：通过上板Profiling分析流水情况**
>
>     查看上板Profiling解析后的op\_summary\_\*.csv文件分析流水情况。注："\*"表示时间戳。
>
>     说明
>
>     在SIMD与SIMT混合编程场景中，由于硬件架构的固有特性，所有计算任务均以VF（Vector Function）为基本调度执行单元。因此，在Profiling数据中，SIMT和SIMD的VF整体执行时间均被统计为aiv\_vec\_time。特别地，SIMT VF执行过程中对Global Memory的读写耗时，也会被统计至aic\_vec\_time指标内。
>
>     …每条流水线的利用率理想情况下应为100%，没有达到100%的流水就可能有提升空间。上图示例中为某款AI处理器上获取的数据，可以看到Cube算子MatMulV2，Cube流水的利用率aic\_mac\_ratio在80%左右，初步判断没有充分发挥算力；MTE2流水的利用率aic\_mte2\_ratio已经在95%左右，判断MTE2是最长的流水。

【原文位置】"方法一"前两段 + "说明"框

【它说了什么】官方给出的读表口径：看 `aic_mac_ratio` / `aic_mte2_ratio` 等利用率列，"理想 100%，没到 100% 就有提升空间"，把利用率最高的那条流水判为最长流水。

> **与本仓的关系（只陈述事实，不做推算）**：本页点名的方法学是"**空核函数的 TaskDuration**"来量头开销。本仓已有的两个空核/近空核读数（`AGENTS.md` §0.1 第 2 条：`v579-bd1probe` B=1 = **3.547 µs**、`v578-nullprobe2` B=48 = **9.250 µs**，均为判题机读数）与该方法的构造一致；**本仓从未做过"空核 + 官方推荐的 Kernel 类型/核数扫"**。
> 另注：本仓 `blockDim=20`（`AGENTS.md` §0.4 host L112-114、L135-152 钳到 20），判题机 40 AIV ⇒ 按本页"方法二"的判据（`Block Dim < 核数` = 算力浪费）属于被点名的形态；但按本页"方法四"，核数增加又会抬高头开销 —— **官方在同一页里同时给了这两个方向，没有替我们做取舍**。

---

## SIMT实现InsertHashTable算子案例（**索引/桶类算子的唯一官方实践样例**）

URL: https://asc.gitcode.com/guide/operator_practice/best_practices/simt_insert_hash_table.html

【官方原文】（为什么哈希表不适合 SIMD —— 本页核心判断）
> 由于每个键值对的存储位置由计算出的哈希值决定，这些值通常是随机且离散的，加上哈希冲突的存在，导致在实际写入数据前需要进行多个条件判断，因此，哈希表不适合基于SIMD编程模型来实现。相比之下，SIMT编程中每个线程都能独立处理分支判断，并支持离散访存，因此在实现哈希表方面更具优势。

【原文位置】"## 背景知识"末段

【它说了什么】官方明说：**散列/桶这类"位置由数据决定、写入前要多次条件判断"的结构不适合 SIMD（Vector）编程模型**，更适合 SIMT（每线程独立分支 + 离散访存）。

【官方原文】（案例规模与桶结构）
> 本例实现将8\*1024个键值对插入容量为16\*1024的哈希表中，其中key为int64\_t类型数，value为长度32的float类型的Tensor。
>
> ```cpp
> struct Bucket {
>     int64_t key;           // 键
>     uint32_t state;        // key值写入状态标记
>     uint32_t flag;         // 原子操作标志位
>     float value[32];       // 值
> };
> ```

【原文位置】"## 算子实现"开头两段

【它说了什么】官方样例的桶是"AoS 结构体（key + state + flag + 32 float value）"，并给了容量与键数的具体比例（8K 键 / 16K 桶）。

【官方原文】（多线程写冲突 → 原子 CAS）
> 在多线程操作同一块内存时，资源冲突问题在所难免。当两个线程插入的key产生哈希冲突时，多个线程会尝试向桶数组的同一位置写入数据，因此需要一种机制确保仅有一个线程能够获得桶的写入权限。在CPU上，通常使用互斥锁来解决这一问题，但在SIMT架构中无法使用锁，故需通过原子操作实现无锁编程。

【原文位置】"## 算法分析"→"多线程写冲突问题"第 1 段

【它说了什么】SIMT 下没有锁，写冲突必须用原子 CAS 做无锁编程。

【官方原文】（弱内存模型 + 栅栏 + volatile）
> 当发生哈希冲突时，线程需要判断当前桶中存储的key是否与待插入的key相同，这要求当前线程能够读取其他线程写入的数据，并确保数据的完整性。SIMT基于弱内存模型（Weak Memory Model）实现，在这种模型中，线程的内存操作顺序对其他线程而言是不确定的，且Data Cache与Global Memory之间不保证一致性。这意味着一个核中的线程向Global Memory写入的数据，另一个核可能无法立即读取到，因此，当多个核操作同一块Global Memory时，需要一种机制来确保核间数据同步。
>
> …由于Data Cache与Global Memory之间不保证一致性，核0向Global Memory中写入的数据会更新到L2 Cache，但核1读取数据时，如果Data Cache命中，会直接使用Data Cache中的值，而不是从L2 Cache中获取值。因此，当需要读取其他核写入Global Memory中的数据时，应使用volatile关键字，以确保每次读取的值都是从Global Memory中获取，而不是Data Cache。

【原文位置】"## 算法分析"→"核间数据同步问题"第 1 段与末段

【它说了什么】官方给出"核 0 写 GM、核 1 读不到"的成因（弱内存模型 + DCache 不一致），规避手段是 `asc_threadfence()` 栅栏 + `volatile` 读。

【官方原文】（线性探测的代码形态）
> ```cpp
> uint32_t hash = murmur_hash_3(key);                                             // 采用MurmurHash3算法计算哈希值
> uint32_t index = hash & (capacity - 1);                                         // 通过hash得到初始位置索引
> ...
>     } else {
>         index = (index + 1) % capacity;                                     // 线性探测下一个可用桶
>     }
> ```

【原文位置】"## 算子实现"伪代码块

【它说了什么】官方样例的散列是 `murmur_hash_3` + `& (capacity-1)` 取桶 + 线性探测；**这是 SIMT API（`asc_atomic_cas` / `asc_threadfence`）路径，不是 Vector 路径**。

> ⚠️ **对本仓的适用性（只陈述事实）**：该样例整篇基于 **SIMT API**（`asc_atomic_cas`、`asc_threadfence`、每线程独立分支）。本仓 radius 内核是 **SIMD/Vector（AscendC Basic API + `TQue`）**，按本页"哈希表不适合基于SIMD编程模型来实现"的判断，**不能把本样例的桶+线性探测直接搬到 Vector 臂**。本页未给出"用 Vector 指令做分桶"的任何写法。

---

## 3.8.1 优化建议总览表（**官方权威目录，本报告的索引即按此对账**）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/optimization_summary.html

【官方原文】（全表逐字抄）
> **表1** 性能优化建议总览表
>
> | 分类  | 分类描述 | 优化建议 |
> | --- | --- | --- |
> | [Tiling策略](tiling_strategy/tiling_strategy.html) | 提供Tiling相关的优化建议，便于开发者选择合适的Tiling切分策略。 | [核间负载均衡](tiling_strategy/inter_core_load_balance.html) |
> | [头尾开销优化](overhead_optimization/overhead_optimization.html) | 提供降低算子头尾开销（算子执行计算前后产生的时延）的优化建议。 | [设置合适的核数和算子核函数（Kernel）型](overhead_optimization/core_count_kernel_type.html) |
> | [限制TilingData结构大小](overhead_optimization/limit_tiling_data_size.html) |
> | [避免TPipe在对象内创建和初始化](overhead_optimization/avoid_tpipe_init_in_object.html) |
> | [核函数（Kernel）内删除Workspace相关冗余操作](overhead_optimization/remove_workspace_redundancy.html) |
> | [设置DCI编译选项来减少算子尾开销](overhead_optimization/dci_compile_option.html) |
> | [流水编排](pipeline_scheduling/pipeline_scheduling.html) | 通过任务并行化、异步调度等方法，提升硬件资源利用率，实现更高的吞吐率。 | [开启Double Buffer](pipeline_scheduling/enable_double_buffer.html) |
> | [启用Iterate或IterateAll异步接口避免AIC/AIV同步依赖](pipeline_scheduling/enable_iterate_avoid_sync.html) |
> | [内存访问](memory_access/memory_access.html) | 通过控制搬运的数据块大小和GM地址等来实现搬运效率的最大化；通过Buffer的共享与复用、数据压缩精简、使用专用存储空间、访存调度优化等方法来减少内存占用，提升计算效率。 | [尽量一次搬运较大的数据块](memory_access/transfer_larger_data_blocks.html) |
> | [GM地址尽量512B对齐](memory_access/gm_address_512b_alignment.html) |
> | [高效的使用搬运API](memory_access/efficient_transfer_api.html) |
> | [避免同地址访问](memory_access/avoid_same_address_access.html) |
> | [设置合理的L2 CacheMode](memory_access/l2_cache_mode_config.html) |
> | [算子与高阶API共享临时Buffer](memory_access/shared_temp_buffer.html) |
> | [纯搬运类算子VECIN和VECOUT建议复用](memory_access/vecin_vecout_reuse.html) |
> | [通过缩减Tensor ShapeInfo维度，优化栈空间](memory_access/reduce_shapeinfo_optimize_stack.html) |
> | [避免Unified Buffer（UB）的bank冲突](memory_access/avoid_ub_bank_conflict/overview.html) |
> | [L2 Cache切分](memory_access/l2_cache_split.html) |
> | [矢量计算](vector_compute/vector_compute.html) | 矢量计算相关优化建议。 | [通过UB融合实现连续vector计算](vector_compute/ub_fusion_vector_compute.html) |
> | [Vector算子灵活运用Counter模式](vector_compute/vector_counter_mode.html) |
> | [基于全局掩码复用的计算性能优化](vector_compute/mask_reuse_optimization.html) |
> | [选择低延迟指令，优化归约操作性能](vector_compute/low_latency_instruction.html) |
> | [矩阵计算](matrix_compute/matrix_compute.html) | 矩阵计算相关优化建议。 | [使用hifloat8\_t实现Matmul性能优化](matrix_compute/hifloat8_matmul_optimization.html) |
> | [通过BT Buffer实现高效的bias计算](matrix_compute/bt_buffer_bias_compute.html) |
> | [通过FP Buffer存放量化参数实现高效随路量化](matrix_compute/fp_buffer_quantization.html) |
> | [通过L0C Buffer数据暂存实现高效的矩阵乘结果累加](matrix_compute/l0c_buffer_matmul_accumulate.html) |
> | [较小矩阵长驻L1 Buffer，仅分次搬运较大矩阵](matrix_compute/small_matrix_l1_buffer.html) |
> | [Matmul开启AtomicAdd选项](matrix_compute/matmul_atomic_add.html) |

【原文位置】页面唯一表格"表1 性能优化建议总览表"

【它说了什么】官方 SIMD 性能优化建议的**完整清单**：Tiling 策略 1 条、头尾开销 5 条、流水编排 2 条、内存访问 10 条、矢量计算 4 条、矩阵计算 6 条，共 **28 条**（本文对其中与本仓相关的 21 条逐页摘录）。

> ⚠️ **注意此表的官方分类口径**：官方**没有**"反例清单 / anti-pattern"独立章节，反例（`【反例】`/`【正例】`）散布在每条建议页内。本报告第 9 项要求的"反模式清单页"**在官方文档中不存在**（见文末 §缺页声明）。

---

## 3.3.3.4 多核Tiling切分·概述（**尾块/尾核/GetBlockIdx 的官方定义**）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/multi_core_tiling/overview.html

【官方原文】（切分三原则 —— 本仓最该逐字读的一段）
> 对输入数据进行切分时应遵循以下原则：
>
> 1.  以DataBlock为最小切分单位。受硬件限制，进行Unified Buffer（UB）相关的数据搬运和矢量计算时，搬运的数据长度和操作数的起始地址都需要保证32字节对齐，即以DataBlock为单位进行操作，一个DataBlock大小为32字节；输入数据不满足DataBlock大小对齐要求时，需按DataBlock大小向上对齐。
>
> 2.  充分利用UB空间。AI Core与外部存储交互时会产生性能开销，频繁地进行数据搬运会导致性能瓶颈，因此应尽可能充分利用UB空间，减少从Global Memory搬运数据的次数。
>
> 3.  均衡利用多核计算能力。AI处理器包含多个AI Core，应将计算均衡分配到各核上，充分发挥多核并行优势。

【原文位置】"对输入数据进行切分时应遵循以下原则"编号 1/2/3

【它说了什么】官方三条铁律：① **32 B（DataBlock）是最小切分单位**，长度与**起始地址**都要对齐，不对齐要"向上对齐"；② 尽量用满 UB 以减少 GM 搬运次数；③ 多核要均衡。

【官方原文】（整核 / 尾核 / 主块 / 尾块 的定义）
> -   主块：基于Local Memory可用空间确定的单个核一次处理的最大数据块。主块长度使用`mainTileLength`表示，且需要按32字节对齐。
> -   尾块：单个核内最后一个长度小于`mainTileLength`的数据块。尾块长度使用`lastTileLength`表示。
> -   整核：核间数据无法完全均分时，处理数据量较多的核。
> -   尾核：核间数据无法完全均分时，处理数据量较少的核。

【原文位置】"本章涉及如下概念"四条 `-` 列表

【它说了什么】官方术语定义：主块按 32 B 对齐；**"整核"= 数据多的一组核，"尾核"= 数据少的一组核**（这与本仓常见的"尾块"用词不同，注意区分）。

【官方原文】（切分过程与核内循环）
> 如上图所示，将长度为`totalLength`的算子输入分配到多个核上进行计算。Host侧Tiling先将输入数据量按DataBlock对齐，再按主块长度`mainTileLength`在各核上分配相同数量的主块，随后把剩余数据以DataBlock为最小单位尽量均衡地分配到各核。当剩余数据能均分到每个核时，各核处理的数据量相同；无法均分时，各核处理的数据量分为两类——处理数据量较多的整核和处理数据量较少的尾核，其中整核数量记为`formerNum`。对于单个核的计算数据，核内先处理`tileNum`个长度为`mainTileLength`的主块；如果最后剩余的数据长度不足一个主块，则通过`lastTileLength`记录尾块长度。Tiling切分完成后，上述参数被封装到Tiling结构体并通过核函数（Kernel）入口传入核函数（Kernel）侧；核函数（Kernel）侧根据`GetBlockIdx()`和Tiling参数计算当前核需处理的输入数据的Global Memory偏移，并按`tileNum`和`lastTileLength`循环完成数据搬入、计算和搬出。

【原文位置】"图 2 多核Tiling示意图"之后的整段

【它说了什么】官方的标准多核切分套路：Host 侧算好 `mainTileLength`/`tileNum`/`lastTileLength`/`formerNum`，Kernel 侧用 `GetBlockIdx()` + Tiling 参数算 GM 偏移，再按主块循环 + 尾块单独收尾。

【官方原文】（四种切分场景）
> 根据数据切分的情况，有如下几种场景：
>
> 1.  [主块均分](main_block_even_split.html)：输入数据可以按参与计算的核数和主块长度均匀切分。完成主块分配后没有剩余数据，各核处理的数据量相同，且核内只包含主块。
> 2.  [尾块均分](tail_block_even_split.html)：完成主块分配后仍有剩余数据，但剩余数据能以DataBlock为最小单位均匀分配到每个核。各核处理的数据量相同，核内除主块外还存在等长尾块。
> 3.  [尾核切分](tail_core_split.html)：完成主块分配后仍有剩余数据，但剩余数据不足以为每个核各分配一个DataBlock，只能以DataBlock为最小单位分配给部分核。获得额外DataBlock的核为整核，其余为尾核；尾核内只包含主块。
> 4.  [尾核尾块切分](tail_core_tail_block_split.html)：完成主块分配后仍有剩余数据，每个核都能分配到若干DataBlock，但仍有少量DataBlock只能分配给部分核。此时既存在处理数据量更多的整核，尾核也需要处理尾块。

【原文位置】文末四种场景编号 1–4

【它说了什么】官方把多核切分穷举成 4 种形态；**本仓的"每核 1 条或几条查询"不属于这 4 种中的任何一种**（官方这 4 种都假设"数据量远大于核数"），故本页对本仓的直接适用性有限，但其 32 B 对齐原则**无条件适用**。

---

## 3.7.1 获取性能数据（**msprof / msopprof 官方命令行**）

URL: https://asc.gitcode.com/guide/operator_practice/performance_analysis/collect_performance_data.html

【官方原文】
> 在进行性能优化之前，需要拿到准确的性能数据，了解性能现状，并根据性能现状分析下一步的优化方向。Ascend C提供了多种性能测试方法，包括上板Profiling、单算子性能仿真流水图等手段。
>
> ## 上板Profiling
>
> 如下命令行是一个算子上板性能数据采集的示例，可以根据自身的需要灵活组合配置参数。示例中--output为可选参数，用于指定收集到的性能数据的存放路径；$HOME/projects/MyApp/out/main为算子可执行文件。
>
> ```
> msopprof --output=$HOME/projects/output $HOME/projects/MyApp/out/main
> ```
>
> 如下示例则展示了部分性能数据文件的样例：
>
> **图1** PipeUtilization.csv（计算单元和搬运单元耗时占比）文件示例
>
> 详细的字段说明和性能分析工具的具体使用方法请参考《msOpProf用户指南》。

【原文位置】"## 上板Profiling"节（命令 + 产出文件说明）

【它说了什么】官方采集上板性能的唯一命令行是 `msopprof --output=<dir> <可执行文件>`，产出 `PipeUtilization.csv`（计算/搬运单元耗时占比）。本页**没有**给出算子级"发射 vs 计算"的分解口径，该口径在下一页的"方法四 头开销"里（见上文）。

【官方原文】（仿真流水图）
> ## 算子仿真流水图
>
> 算子调优工具msOpProf支持仿真环境下的性能数据采集和自动解析。使用msOpProf工具获取仿真流水图的具体方式请参考《msOpProf用户指南》。
>
> 支持以下两种可视化呈现方式：
>
> -   Chrome浏览器
>
>     在Chrome浏览器中输入`chrome://tracing`地址，并将通过msopprof simulator生成指令流水图文件（trace.json）拖到空白处打开，键盘上输入快捷键（W：放大，S：缩小，A：左移，D：右移）可进行查看。
>
> -   指令流水图支持MindStudio Insight可视化呈现，MindStudio Insight工具以时序图方式为用户提供指令在昇腾AI处理器上的运行情况，用户可通过分析时序图中的指令详情、指令执行时间、指令关联代码的调用栈及指令/流水间同步连线等信息，识别微观指令的时序优化点。

【原文位置】"## 算子仿真流水图"节

【它说了什么】仿真侧产出 `trace.json`，用 `chrome://tracing` 或 MindStudio Insight 看**逐指令时间线**（"指令执行时间""指令/流水间同步连线"）。这是官方给出的唯一能看"单条指令/单条同步"代价的工具路径。

> **对本仓的意义（只陈述事实）**：本仓**从未运行过 `msopprof`**（无本地 CANN/NPU，`build\_devlab.py ping` 恒失败，见 `AGENTS.md` §7）。本仓现有的一切"某段耗时 X µs"都来自**判题机整算子读数相减**（`v626`/`v637` 等探针包），不是 `msopprof`/`trace.json` 读数。**两者口径不同，不可互相替代。**

---

## 3.3.3.5 非对齐场景（**官方"非 32 B 对齐怎么办"全清单**）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/unaligned_scenario.html

【官方原文】（对齐要求 —— "说明"框）
> 说明 进行数据搬运和Vector计算时，对于搬运的数据长度和操作数的起始地址有如下的对齐要求：
>
> -   使用DataCopy接口进行数据搬运，搬运的数据长度和操作数在Unified Buffer（UB）上的起始地址必须保证32字节对齐。
> -   通常情况下，进行Vector计算时，操作数的起始地址必须保证32字节对齐。具体对齐要求需要查阅对应的API参考进行确认。

【原文位置】"## 数据搬运和Vector计算的对齐要求"节的"说明"框

【它说了什么】`DataCopy` 的**长度**和 **UB 侧起始地址**都必须 32 B 对齐；Vector 计算的**起始地址**通常也要 32 B 对齐。

【官方原文】（非对齐搬入 / 搬出 / 计算三个反例）
> -   **非对齐搬入**
>
>     当需要从Global拷贝11个half数值到Local时，为保证搬运的数据长度32字节对齐，使用DataCopy拷贝16个half（32B）数据到Local上，Local\[11\]~Local\[15\]被写成无效数据-1。
>
> -   **非对齐搬出**
>
>     当需要从Local拷贝11个half数值到Global时，为保证搬运的数据长度32字节对齐，使用DataCopy拷贝16个half（32B）数据到Global上，Global\[11\]~Global\[15\]被写成无效数据-1。
>
> -   **矢量计算起始地址非32字节对齐的错误示例**
>
>     矢量计算时需要保证起始地址32字节对齐，如下的示例中，从Local1\[7\]，即LocalTensor的第8个数开始计算，起始地址不满足32字节对齐，是错误示例。

【原文位置】"## 数据搬运和Vector计算的对齐要求"节三个 `-` 列表项（图1/图2/图3）

【它说了什么】非对齐的直接后果：`DataCopy` 只能按 32 B 整块搬，**多搬出去的字节会被真实写入 GM**（原文用"被写成无效数据 -1"举例）；计算侧起始地址不对齐直接是**错误用法**。

【官方原文】（首选方案：DataCopyPad）
> DataCopyPad接口提供非对齐搬运的功能，如果基于该接口支持的产品开发算子（参见产品支持情况），则可以直接使用该接口解决非对齐场景下的搬运问题。

【原文位置】"## 非对齐处理方案"第 1 段

【它说了什么】有 `DataCopyPad` 就用 `DataCopyPad`，一行解决（其精确约束见下两页）。

【官方原文】（没有 DataCopyPad 时的四条兜底）
> 搬入后，进行矢量计算时对冗余数据的处理方式有以下几种：
>
> -   **冗余数据参与计算**。一般用于elewise计算场景，冗余数据即使参与计算，也不影响最终结果
> -   **通过mask参数掩掉冗余数据**。一般用于轴归约计算等场景。…示例片段如下：
>
>     ```cpp
>     uint64_t Mask[2] = {((uint64_t)1 << 4) - 1, 0}; // 仅前4位元素参与运算
>     AscendC::ReduceMin<half>(output, input, workLocal, Mask, 1, 8);
>     ```
> -   **通过Duplicate逐行清零**。…`uint64_t mask[2] = {0b1111100000000000, 0}; // 控制16个元素中后5个元素有效`
> -   **通过Pad一次性清零**。…`AscendC::PadParams padParams = {0, 10, 0}; AscendC::Pad(outputLocal, inputLocal, padParams, tiling);`
>
> 最后，使用DataCopy对齐数据搬运接口进行数据搬出。…搬出时可以选择去除冗余数据或者带着冗余数据搬出的方式，有以下几种：
>
> -   **使用UnPad接口去除冗余数据后搬出**。待搬出的有效数据总长度满足32字节对齐时，可使用高阶API UnPad接口去除冗余数据并完整搬出。
> -   **使用GatherMask收集有效数据后搬出**。待搬出的有效数据总长度大于等于32字节时，可使用GatherMask重新收集有效数据，保证搬出的有效数据起始地址和数据长度32字节对齐。…示例片段如下：
>
>     ```cpp
>     AscendC::LocalTensor<uint16_t> bufPattern = tmpPattern.Get<uint16_t>();
>     AscendC::Duplicate<uint16_t>(bufPattern, 0, 16);
>     // 使用用户自定义模式，配置数据收集的掩码，选择3-18索引位置上的数据
>     bufPattern.SetValue(0, 0b1111111111111000); // uint16_t类型
>     bufPattern.SetValue(1, 0b0000000000000111);
>     uint32_t mask = 32;
>     uint64_t rsvdCnt = 0;
>     AscendC::GatherMask(tailLocal, outputLocal, bufPattern, true, mask, {1, 1, 8, 8}, rsvdCnt);
>     ...
>     AscendC::DataCopy(dstGlobal, outputLocal, 16);
>     AscendC::DataCopy(dstGlobal[3], tailLocal, 16); // 覆盖Global上索引3-18位置上的数据
>     ```
>

【原文位置】"## 非对齐处理方案"第 2–4 段（四条掩数据方案 + 两条搬出方案）

【它说了什么】官方**唯一一处**把 `GatherMask` 和"搬出"串起来的示例：用 `GatherMask` 收集有效数据 → 保证起始地址与长度 32 B 对齐 → `DataCopy` 搬出；**并且它仍然要一个标量 `uint64_t rsvdCnt` 接计数**（本页没有给出"用 tensor 作长度"的写法，见下页 `DataCopyPad` 的 `blockLen`）。

> **★ 回答 lead 的②（`mask → GatherMask → DataCopyPad` 惯用链）**：
> 官方在这条链上给出的**唯一**写法是 **`GatherMask` + 标量 `rsvdCnt` + 定点 `DataCopy`**（上引代码），
> **没有任何一页给出"把 `rsvdCnt` 留在 tensor 里、直接当 `DataCopyPad` 的 `blockLen`"的写法**。
> 反方向的桥是存在的：`DataCopyPad` 的 `blockLen` **可以不是 32 B 倍数**（只要求是 `sizeof(T)` 的整数倍，见下），
> 但**它的值仍然是 Host/Scalar 侧传进去的一个 `uint32_t` 立即数或标量变量**，官方文档中**不存在"由 tensor 直接充当长度"的参数形态**。
> ⇒ 这一条官方口径是：**"压实 → 长度"这一步无法完全消除标量依赖**；本文档范围内**文档未涉及**"边压实边剔除"的写法。

---

## DataCopyPad（UB -> GM 非对齐数据搬运）—— **API 参考逐字**

URL: https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_UBToGM.html

【官方原文】（功能说明）
> 该接口提供将数据从Unified Buffer（UB）非对齐搬运至Global Memory的功能。
>
> 具体支持的数据通路为（以逻辑位置TPosition表示）：
>
> -   UB -> Global Memory
>     -   VECIN -> GM
>     -   VECOUT -> GM
> -   如**图1**所示，对于32字节对齐搬运场景，从UB读取的所有数据都会搬运至Global Memory。
> -   如**图2**所示，对于非32字节对齐的场景，在读取UB数据时会填入dummy假数据，对齐到32B，搬入Global Memory时会将dummy空数据丢弃，从而实现UB到Global Memory的非对齐搬运。

【原文位置】"## 功能说明"节

【它说了什么】UB→GM 方向"非对齐"的机制是：**读 UB 时补 dummy 到 32 B，写 GM 时把 dummy 丢掉**，所以 GM 侧写入长度可以不是 32 B 倍数。

【官方原文】（表3 DataCopyExtParams —— Ascend 950 口径）
> | 参数名 | 描述  |
> | :--- | :--- |
> | blockCount | 指定该指令包含的连续传输数据块个数，数据类型为uint16\_t，取值范围：blockCount∈\[0, 65535\]。 |
> | blockLen | 指定该指令每个连续传输数据块长度，数据类型为uint32\_t，取值范围：blockLen∈\[0, \]，单位：1B。<br>**注：blockLen必须是sizeof(T)的整数倍，需要注意不要超过UB空间大小**。 |
> | srcStride | 源操作数，相邻连续数据块的间隔（即前一个数据块**结束地址**与后一个数据块**起始地址**的差值）。<br>源操作数的逻辑位置为VECIN/VECOUT，单位为dataBlock（32字节）。<br>数据类型为int64\_t，取值范围为\[0, 65535\]。 |
> | dstStride | 目的操作数，相邻连续数据块间的间隔（即前一个数据块**结束地址**与后一个数据块**起始地址**的差值）。<br>目的操作数的逻辑位置为GM，单位为字节。<br>数据类型为int64\_t，取值范围为\[0, \]。 |
> | rsv | 预留参数，当前需设置为0。 |

【原文位置】"## 参数说明"→**表3** DataCopyExtParams 结构体参数定义

【官方原文】（表4 DataCopyExtParams —— **Atlas A2 / A3 / 200I 口径，我们的机型在这一档**）
> | 参数名 | 描述  |
> | :--- | :--- |
> | blockCount | 指定该指令包含的连续传输数据块个数，数据类型为uint16\_t，取值范围：blockCount∈\[0, **4095**\]。 |
> | blockLen | 指定该指令每个连续传输数据块长度，数据类型为uint32\_t，取值范围：blockLen∈\[0, \]，单位：1B。<br>**注：blockLen必须是sizeof(T)的整数倍，需要注意不要超过UB空间大小**。 |
> | srcStride | 源操作数，相邻连续数据块的间隔…源操作数的逻辑位置为VECIN/VECOUT，单位为dataBlock（32字节）。<br>数据类型为uint32\_t，取值范围为\[0, \]。 |
> | dstStride | 目的操作数，相邻连续数据块间的间隔…目的操作数的逻辑位置为GM，单位为字节。<br>数据类型为uint32\_t，取值范围为\[0, \]。 |
> | rsv | 预留参数，当前需设置为0。 |

【原文位置】"## 参数说明"→**表4**（适用范围原文列明"Atlas A3系列产品 / Atlas A2系列产品 / Atlas 200I/500 A2推理产品"）

【官方原文】（约束说明 —— **逐字，这是 lead ③ 的答案**）
> ## 约束说明
>
> -   位于UB的源地址必须32字节对齐，位于Global Memory的目的地址必须1字节对齐。
>
> -   当DataCopyExtParams结构体参数blockCount、blockLen任意一个值为0时，该接口将被视为NOP（空操作）。该说明针对如下型号生效：
>     -   Atlas A3系列产品
>     -   Atlas A2系列产品
>     -   Ascend 950PR&950DT系列产品

【原文位置】"## 约束说明"第 1 条与第 3 条

【官方原文】（两组 blockLen 示例，用来证明"blockLen 不必 32 B 对齐"）
> -   32字节对齐场景
>
>     如**图1**所示，blockLen为64，每个连续传输数据块包含64字节；srcStride为1，源操作数的逻辑位置为VECIN/VECOUT，srcStride的单位为dataBlock（32字节），即源操作数相邻数据块之间间隔1个dataBlock；dstStride为1，目的操作数的逻辑位置为GM，dstStride的单位为字节，即目的操作数相邻数据块之间间隔1字节。
>
> -   非32字节对齐场景
>
>     如**图2**所示，blockLen为47，每个连续传输数据块包含47字节，不满足32字节对齐；…对于非32字节对齐的场景，由于UB要求32字节对齐，框架在搬出时会自动补充17字节的假数据来保证对齐，搬到Global Memory时再自动将填充的假数据丢弃掉，从而实现UB到Global Memory的非对齐搬运。

【原文位置】"## 参数说明"末尾两个场景（图1 / 图2）

【官方原文】（调用示例）
> ```cpp
> AscendC::DataCopyExtParams copyParams{1, dstTotalLength * sizeof(T), 0, 0, 0};
> AscendC::DataCopyPad(dstGlobal, srcLocal, copyParams);
> ```

【原文位置】"## 调用示例"节

【它说了什么】（本页整体）UB→GM 的 `DataCopyPad`：**UB 基址必须 32 B 对齐，GM 基址只要求 1 B 对齐**；`blockLen` 是**字节数、只要求是 `sizeof(T)` 的整数倍**（47 字节合法）；`srcStride` 单位是 **dataBlock(32 B)**、`dstStride` 单位是**字节**；A2 上 `blockCount ≤ 4095`。

---

## DataCopyPad（GM -> UB 非对齐数据搬运）—— **API 参考逐字**

URL: https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_GMToUB.html

【官方原文】（功能说明 + 填充机制）
> 该接口提供将数据从Global Memory非对齐搬运至Unified Buffer（UB）的功能，可以根据开发者的需要自行填充数据。
>
> 当每个搬运的数据块长度（blockLen）非32字节对齐时，每一个数据块都需要填充数据至32字节对齐。
>
> 特别地，针对Ascend 950PR&950DT系列产品，支持Compact模式，该模式支持单个数据块非32字节对齐，将所有数据块合并成一个连续数据块，在该数据块右侧填充数据至32字节对齐。
>
> 具体支持的数据通路为（以逻辑位置TPosition表示）：
>
> -   Global Memory -> UB
>     -   GM -> VECIN
>     -   GM -> VECOUT
>     -   GM -> VECCALC（仅Ascend 950PR&950DT系列产品支持）
>
> 填充的数据有两种配置方式：
>
> -   配置结构体DataCopyPadExtParams的参数paddingValue，此时DataCopyPadExtParams的参数isPad需要设置为true。
> -   使用寄存器配置接口SetPadValue在接口外部设置需要填充的数据，此时DataCopyPadExtParams的参数isPad需要设置为false。

【原文位置】"## 功能说明"节

【官方原文】（表3=950 口径，表4=**A2/A3 口径**；srcStride 单位字节、dstStride 单位 dataBlock —— **与 UB→GM 方向正好相反**）
> **表4** DataCopyExtParams结构体参数定义（适用：Atlas A3系列产品 / Atlas A2系列产品 / Atlas 200I/500 A2推理产品）
>
> | 参数名 | 描述  |
> | :--- | :--- |
> | blockCount | 搬运的数据块个数，数据类型为uint16\_t，取值范围：blockCount∈\[0, **4095**\]，默认值为1。 |
> | blockLen | 搬运的每个数据块长度，数据类型为uint32\_t，取值范围：blockLen∈\[0, \]，单位：1B。<br>**注：blockLen必须是sizeof(T)的整数倍，需要注意不要超过UB空间大小。** |
> | srcStride | 源操作数相邻数据块之间的间隔（即前一个数据块**结束地址**与后一个数据块**起始地址**的差值），数据类型为uint32\_t，取值范围：srcStride∈\[0, \]，单位：1B。 |
> | dstStride | 目的操作数相邻数据块之间的间隔…数据类型为uint32\_t，取值范围：dstStride∈\[0, \]，单位：dataBlock（32B）。若PaddingMode为Compact模式，该参数无效，默认值为0，取默认值即可。 |
> | rsv | 预留参数，当前需设置为0。 |

【原文位置】"## 参数说明"→**表4**（页面同时给出表3 的 Ascend 950 口径，其中 `srcStride` 为 `int64_t` 且下界 `-blockLen`，支持负 stride 重复搬运同一块）

【官方原文】（约束说明 —— 逐字）
> -   位于Global Memory的源地址必须1字节对齐，位于UB的目的地址必须32字节对齐。
> -   leftPadding、rightPadding所占字节数均不能超过32B。
> -   blockLen必须是sizeof(T)的整数倍。
> -   结构体DataCopyPadExtParams的参数paddingValue数据类型和源操作数保持一致。当数据类型为b64时，paddingValue只能设置为0。
>
> -   当DataCopyExtParams结构体参数blockCount、blockLen任意一个值为0时，该接口将被视为NOP（空操作）。

【原文位置】"## 约束说明"节前四条 + NOP 条

【官方原文】（dummy 填充的精确语义 —— 决定"尾块脏数据"长什么样）
> -   当blockLen+leftPadding+rightPadding满足32字节对齐时，若isPad为false，左右两侧填充的数据值会默认为随机值；否则为paddingValue。
> -   当blockLen+leftPadding+rightPadding不满足32字节对齐时，框架会填充一些假数据dummy，保证左右填充的数据和blockLen、假数据为32字节对齐。若leftPadding、rightPadding都为0：dummy会默认填充待搬运数据块的**第一个元素值**；若leftPadding/rightPadding不为0：isPad为false，左右两侧填充的数据值和dummy值均为随机值；否则为paddingValue。

【原文位置】"## 参数说明"末尾"参数解释"两条

【本报告整理·非官方原文】（两个方向的对照表；每一格都可回溯到上两页"约束说明"第 1 条与表 4 的"注"/"取值范围"，未做任何换算）
> | 方向 | UB 侧基址 | GM 侧基址 | `blockLen` | `srcStride` 单位 | `dstStride` 单位 | A2 上 `blockCount` 上限 |
> |---|---|---|---|---|---|---|
> | UB → GM | **必须 32 B 对齐**（`src`） | **仅需 1 B 对齐**（`dst`） | 字节数，`sizeof(T)` 整数倍（**不必 32 B 倍数**） | **dataBlock = 32 B** | **字节** | 4095 |
> | GM → UB | **必须 32 B 对齐**（`dst`） | **仅需 1 B 对齐**（`src`） | 字节数，`sizeof(T)` 整数倍（**不必 32 B 倍数**） | **字节** | **dataBlock = 32 B** | 4095 |
>
> 上表两行分别是两页"约束说明"第 1 条的逐字改写，`blockLen` 一行来自两页表 4 的"注"，`blockCount` 上限来自两页表 4 的"取值范围"。（来源：上两页 URL。）

> **★ 对本仓的直接含义（只陈述事实，不含推算）**：本仓输出 `out` 是 **int64**（题面 L279 口径），命中槽 `(idx, -1)` 共 16 B/命中。
> 按上表，**(a) 把一段任意长度的命中结果直接 `DataCopyPad` 到 `out` 的任意字节偏移处在 API 层是合法的**（GM 侧只要 1 B 对齐）；
> **(b) 但 UB 侧的源基址必须 32 B 对齐**，所以"每命中写 16 B"这种非 32 B 步长的拼接不能用 `DataCopyPad` 表达，
> 而"整段连续命中写一段"可以。本仓当前的写回是**逐槽标量 `SetValue`/GM 存**（`AGENTS.md` §0.0：≈128 次标量 GM 存/查询）。

---

## 3.8.6.1 通过Unified Buffer融合实现连续vector计算

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/ub_fusion_vector_compute.html

【官方原文】（页首优先级与说明）
> # 通过Unified Buffer融合实现连续vector计算
>
> 【优先级】高
>
> 说明
>
> 本文介绍的优化建议不依赖具体API。"优化原理"中的Exp、Abs及图示中的VECIN/VECOUT用于说明Basic API下的计算和资源流转；不同API下的具体实现请参见不同API下的实现。

【原文位置】页首标题下【优先级】行 + "说明"框

【官方原文】（原理 + 反例/正例）
> 【描述】算子实现中涉及多次vector计算，且前一次计算输出是后一次计算输入的情况下，可将前一次计算输出暂存在Unified Buffer（UB）上直接作为下一次计算的输入，不需要将前一次的计算输出从UB搬运到GM后再从GM搬运到UB。这种UB融合的方式可以减少搬入搬出次数，实现连续vector计算，提升内存使用效率。
>
> 【反例】
>
> 该算子的计算逻辑为进行Exp计算后再进行Abs计算。计算过程中先把源操作数从GM搬运到UB进行Exp计算，Exp计算完成后将Exp的结果从UB搬运到GM；再从GM中把Exp的结果搬运到UB上作为Abs计算的输入，Abs计算完成后将目的操作数结果从UB搬运到GM。整个过程从GM搬进搬出共4次。当需要进行的vector计算为n次时，从GM搬进搬出共需要2n次。
>
> 【正例】
>
> 使用UB融合方式后，在UB上进行连续vector计算时，前一次的结果可直接作为后一次计算的输入，继续在UB上进行计算，不需要中间的搬进搬出，只需在开始计算时将源操作数搬运到UB，以及全部计算结束后将最终结果从UB搬运到GM，共2次搬进搬出。

【原文位置】"## 优化原理"节：【描述】/【反例】/【正例】三段

【它说了什么】官方给出一条通用反模式：**中间结果在 GM 与 UB 之间来回搬**；正例是让中间结果留在 UB。反例与正例的差异仅在于"是否让中间结果绕 GM"。

【官方原文】（Basic API 正例的关键收尾说明）
> 采用该方式时，需要注意以下事项：
>
> -   输入、输出均为1024个float，队列空间和LocalTensor应满足计算与搬运要求。
> -   通过队列管理搬入和搬出的数据依赖。
> -   连续计算保持原例Exp后Abs的顺序，Abs原地读取并更新UB中的Exp结果。

【原文位置】"### Basic API"→【正例】之后的"采用该方式时，需要注意以下事项"

【它说了什么】Basic API（`TPipe`/`TQue`）下，"连续计算"的正确用法是**同一个 LocalTensor 原地读写**（`Abs(dstLocal, dstLocal, 1024)`），依赖由队列管理。

---

## VF性能优化（分类页）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/vf_optimization.html

【官方原文】（全页内容即 4 条目录）
> # VF性能优化
>
> -   [VF循环优化](./vf_loop_optimization.html)
> -   [指令双发优化](./dual_issue_optimization.html)
> -   [连续非对齐场景优化](./continuous_unaligned_optimization.html)
> -   [VF融合优化](./vf_fusion_optimization.html)

【原文位置】页面正文（本页唯一内容即该 4 条目录）

【它说了什么】VF 性能优化官方共 4 条：VF 循环优化、指令双发优化、连续非对齐场景优化、VF 融合优化。

---

## 指令双发优化（**官方讲"依赖链拖慢流水"最细的一页**）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/dual_issue_optimization.html

【官方原文】（双发的两个条件）
> 指令双发指的是处理器在同一个时钟周期内，能够同时发射两条指令到执行单元进行处理。这种能力需要满足以下两个条件：
>
> -   两条指令之间没有数据上的依赖关系（依赖关系指后一条指令需要使用前一条指令产生的结果）
> -   硬件中拥有足够的执行资源
>
> 这种机制可以在不改变程序逻辑的前提下，提升处理器在单位时间内的指令处理效率，是实现指令级并行的重要基础之一。

【原文位置】"## 优化原理"节开头两条 `-`

【它说了什么】双发的硬条件之一就是"两条指令之间无数据依赖"——**有依赖就不能双发**。

【官方原文】（依赖把执行队列塞满 → 无法双发 —— **本报告找到的最接近 ① 的官方量化表述**）
> [Basic API示例](#basic_vloop_example)中，VLoop-1循环16次，由于每个循环内的4条指令有数据依赖，所以执行队列的深度是64，循环内指令无法实现双发。指令基于循环展开后，64条指令并发执行顺序如下图所示，LoadAlign\_0和LoadAlign\_1没有依赖关系，可以并发执行。黑框选中的位置仅代表该4条指令有同时执行的资格，真正执行时是乱序选取其中的2条执行。
>
> 在编写算子时，开发者通常习惯于按"加载数据 → 处理计算 → 存储结果"的顺序来组织代码流程。这种写法在寄存器资源充足时运行良好，但一旦资源紧张，问题就会被放大。当多个计算指令之间会产生依赖关系，这些等待会堆积在执行队列中，导致后续指令无法及时发射。
>
> 开发者在编程时应**尽可能保证队列里存在数目充足且无依赖的并发指令**，从而高效的利用硬件双发特性。可以通过合理拆分VF循环以及手动控制循环展开等方案来提高性能。

【原文位置】"## 优化原理"节第 2–4 段

【它说了什么】官方口径：**"有数据依赖的指令串"会把等待堆在执行队列里，导致后续指令无法及时发射**；对策是"让队列里始终有足够多的无依赖并发指令"（拆分循环 / 循环展开）。

【官方原文】（寄存器超限 → 编译器插入同步指令 —— 官方认定的"同步指令严重拖慢"）
> 在同一个VF中，硬件可以同时处理的最大数据寄存器个数为32，如果超出，编译器会进行数据的换入换出并加入同步指令，严重拖慢算子的执行效率。 在同一个VF中，掩码寄存器数量上限为8个，超过8个会产生性能劣化。 在同一个VF中，地址寄存器数量上限为8个，超过8个会产生性能劣化。 在同一个VF中，读写寄存器搬入缓存寄存器、搬出缓存寄存器的数量上限均为4个，若实际使用超过4个搬入缓存寄存器或搬出缓存寄存器会直接导致编译失败。

【原文位置】"### 避免寄存器数量超限，导致执行队列中依赖指令的数量增加"节第 1 段

【它说了什么】同一个 VF 内：数据寄存器 ≤ 32、掩码寄存器 ≤ 8、地址寄存器 ≤ 8、搬入/搬出缓存寄存器各 ≤ 4；**超限时编译器会"换入换出并加入同步指令，严重拖慢"**（搬入/搬出缓存寄存器超 4 个直接编译失败）。

【官方原文】（拆分循环的代价：必须插屏障）
> 优化前：在同一轮循环内连续执行两路输入相加、六次标量加法，再写回结果。
>
> 优化后：前半段加法结束后将中间结果写入UB，第二段循环重新读取后完成余下的加法，缩短每段循环中的指令依赖链。
>
> 注意
>
> 两段循环访问同一块UB地址空间，存在写后读依赖。需要在两段之间设置存储到加载的内存屏障，确保第一段写入完成后，第二段才开始读取。

【原文位置】"### 合理拆分VF循环"节末尾"注意"框

【它说了什么】官方承认"拆循环缩短依赖链"这个手法，但**代价是要在两段之间插一次"存储→加载"屏障**（Basic API 里对应 `AscendC::Reg::LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()`，见同页【正例】代码）。

【官方原文】（循环展开的说明框 —— 官方明说不保证收益）
> 说明
>
> 循环展开通过消除指令依赖，提升指令双发能力来优化VF性能，需根据实际计算过程使用，不保证产生收益。展开时，若寄存器超出数量上限，可能会造成性能劣化或其他非预期行为。

【原文位置】"### 手动控制循环拆分"节末"说明"框

【它说了什么】官方对"循环展开"的定性：**不保证产生收益**，超寄存器上限可能变慢。

> ⚠️ **本页的适用性（只陈述事实）**：本页两种实现分别是 **C API（`asc_*`，仅 Ascend 950PR&950DT）** 与 **Basic API 的 `AscendC::Reg::*` 寄存器指令 / `__simd_vf__` VF**。
> 本仓 radius 内核走的是 **Basic API 的 `TQue`/`LocalTensor` 级接口**（`Adds`/`Muls`/`CompareScalar`/`GatherMask`），**没有**使用 `Reg::*` 寄存器指令或 `__simd_vf__`。
> ⇒ 本页的"拆分/展开"手法在本仓当前代码形态下**没有直接对应的接口**（本页未给出 `TQue` 级写法）。

---

## LocalTensor::SetValue（**官方唯一一句"不要大量使用"的量化警告**）

URL: https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/SetValue.html

【官方原文】（功能说明）
> 设置LocalTensor中的某个值。
>
> **该接口仅在LocalTensor的TPosition为VECIN/VECCALC/VECOUT时支持。**

【原文位置】"## 功能说明"节

【官方原文】（约束说明 —— 逐字，**★ 本报告最重要的一条反模式**）
> ## 约束说明
>
> 不要大量使用SetValue对LocalTensor进行赋值，会使性能下降。若需要大批量赋值，请根据实际场景选择[数据填充基础API接口](../../memory_vector_compute/data_padding/data_padding.html)或数据填充高阶API接口（[Pad](../../../adv_api/tensor_transform/Pad.html)、[Broadcast](../../../adv_api/tensor_transform/Broadcast.html)），以及在需要生成递增数列的场景，选择[Arange](../../../adv_api/index_compute/Arange.html)。

【原文位置】"## 约束说明"节（全节只有这一句）

【官方原文】（函数原型）
> ```cpp
> template <typename T1> __aicore__ inline __inout_pipe__(S)
> void SetValue(const uint32_t index, const T1 value) const
> ```

【原文位置】"## 函数原型"节

【它说了什么】官方明写：**"不要大量使用SetValue……会使性能下降"**，并给出替代品：数据填充基础API、`Pad`、`Broadcast`、`Arange`（递增数列场景）。

> **★ 与本仓的直接对照（只引用本仓既有读数，不做推算）**：本仓每个核在入口用 **224 次标量 `SetValue`** 造一张表，`AGENTS.md` §0.1 记为"**1.1 µs 的每核造表是硬地板**"。
> 官方给出的 4 个替代品里，**`Arange` 正是"生成递增数列"**——而本仓造的就是下标表（递增/等差）。本仓曾试过 4 次向量化造表（`AGENTS.md` §0.5 第 1 条：`v365 int32 Muls`、`v371 Cast`、`v370 ArithProgression<int32_t>`、`v640 CreateVecIndex+int32 Muls`），**四发全部 RE**，但**从未试过官方点名的高阶 API `Arange`**。这是"官方建议了、我们没试过"的缺口（只陈述事实，不预测收益）。

---

## LocalTensor::GetValue（**官方对"标量回读"零警告 —— 反证**）

URL: https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/GetValue.html

【官方原文】（功能说明 + 约束说明）
> 获取LocalTensor指定索引的数值。
>
> **该接口仅在LocalTensor的TPosition为VECIN/VECCALC/VECOUT时支持。**
>
> ## 约束说明
>
> 无

【原文位置】"## 功能说明"节 + "## 约束说明"节（全节只有一个"无"字）

【官方原文】（函数原型中的流水标注）
> ```cpp
> __aicore__ inline __inout_pipe__(S) PrimType GetValue(const uint32_t index) const
> ```

【原文位置】"## 函数原型"节

【它说了什么】`GetValue` 的官方约束是**"无"**——**官方 API 参考没有对它给出任何性能警告**；唯一的线索是原型上的 `__inout_pipe__(S)`，即它被标注为 **S（Scalar）流水**。

> ### ★ 回答 lead 的①（"标量-向量混合"的官方代价说法）—— **结论：文档未涉及（量化层面）**
>
> 本报告把 `simd_operator_optimization` 子树（含 VF 4 页）、`performance_analysis` 2 页、
> `simd_operator_impl` 相关页、以及 API 参考里的 `SetValue`/`GetValue` 全部读完后，**没有任何一页**
> 出现"标量-向量混合会打断/串行化矢量流水"的**直接表述**，也没有任何一页给出"scalar 依赖导致 N cycle 惩罚"的**量化数字**。
> 与之最接近的官方原文只有下面三条（全部逐字给出，**不叠加、不推断**）：
>
> 1. **`SetValue` 的"不要大量使用……会使性能下降"**（本页上一节，逐字）。
> 2. **`dual_issue_optimization` 的"这些等待会堆积在执行队列中，导致后续指令无法及时发射"**（逐字）。
> 3. **`dual_issue_optimization` 的"编译器会进行数据的换入换出并加入同步指令，严重拖慢算子的执行效率"**（逐字，限定条件是寄存器超限）。
>
> 官方推荐的**摊薄手段**（本报告能找到的全部，逐条给 URL）：
> - 让队列里保持"数目充足且无依赖的并发指令"（拆分 VF 循环 / 循环展开）——`dual_issue_optimization.html`
> - 中间结果留在 UB、不绕 GM——`ub_fusion_vector_compute.html`
> - 大批量赋值改用 `Duplicate`/`Pad`/`Broadcast`/`Arange`，不用 `SetValue` 循环——`SetValue.html`
> - 小计算规模下复用掩码、避免每次重设掩码的固定开销——`mask_reuse_optimization.html`
> - 计数器模式（Counter）替代逐 repeat 设掩码——`vector_counter_mode.html`
>
> **官方文档中不存在**："把标量判断挪出内循环""用 tensor 形式传 count 给标量侧""标量与矢量双缓冲"
> 这类针对性写法的任何一页。⇒ 这四项在本文档范围内标 **"文档未涉及"**。

---

## 附录A 抓取可靠性反证实验（**回应 `AGENTS.md` §4 第 4 条对本文档的 `[UNVERIFIED-无出处]` 降级**）

`AGENTS.md` 2026-11-25 版把《头尾开销优化》的两句话降级为 `[UNVERIFIED-无出处]`，理由逐字是：
> 「`doc-api` 反复抓不到可点开的原文（该路径返回 HTTP 200 但正文 0 字，**故意编造的路径也是 200 + 0 字** ⇒ SPA 空壳，状态码不可用）」

**本报告做了对照实验，结论与该判断相反：**

| # | 请求 URL | HTTP | 返回正文 |
|---|---|---|---|
| 1 | `.../overhead_optimization/core_count_kernel_type.html` | **200** | **有正文**，标题渲染为 `# 设置合适的核数和算子核函数（Kernel）类型`，含四条头开销来源编号列表、图1、加粗结论段、两条 `-` 列表项、页脚 `版本 master 提交 764fc683e9b2…构建于 2026/11/25 11:53:04` |
| 2 | `.../operator_practice/this_page_does_not_exist_zzz.html`（**故意编造**） | （工具层报 200） | **正文是 `404 Not Found` / `Code: NoSuchKey` / `Key: guide/operator_practice/this_page_does_not_exist_zzz.html`** |

**观察**：① 真实页面的正文**非空**，且带只有真实页才有的页脚（commit + 构建时刻）与面包屑（"3.8.3. 头尾开销优化"）；
② 编造路径**不是"200 + 0 字"**，而是返回**S3 风格的 `404 Not Found / NoSuchKey` 正文**。
⇒ 两者可判别，**"状态码不可用"这个前提不成立**（至少对本轮抓取不成立）。

**因此本报告 §3.8.3.1 摘录的两句话，其出处是抓到的真实正文，不是记忆**：
「**同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。」（第 1 节第 3 条）
「**对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**」（第 2 节加粗段，原文在 markdown 里写作 `\*\*…\*\*` 转义星号）

> **给 lead 的可复核命令**（不需要 CANN、不需要额度）：
> 直接 `web_fetch` 上面表中第 1 行 URL，看返回正文里有没有 `同地址访问冲突` 与 `微秒级别` 两个词串。
> **若有**，`AGENTS.md` §4 里那两条 `[UNVERIFIED-无出处]` 应改回官方结论；
> **若无**，请以本附录为反例，检查是不是抓取侧的并发/cookie 问题（本报告 35 次抓取 35 次成功）。

---

## 附录B 缺页声明（**官方文档里不存在的东西，逐条写明"文档未涉及"**）

按任务要求，以下 9 项在**已抓取的 35 页范围内**找不到任何对应文字，一律判定 **"文档未涉及"**。
**本报告不补写、不推断、不用记忆填。**

| # | 要找的东西 | 判定 | 已查页码 |
|---|---|---|---|
| 1 | **"反模式 / anti-pattern 清单"独立页** | **无此页**。`optimization_summary.html` 表1 的 28 条全部是"建议"，反例（`【反例】/【正例】`）**散布在各建议页内** | 索引 #1 |
| 2 | "标量-向量混合**打断/串行化**矢量流水"的**直接表述** | **无**。最接近的三条见 §3.8.6.4.2 末尾 ★ 段 | 索引 #24/31/32 |
| 3 | "scalar 依赖导致 **N cycle** 惩罚"的**量化数字** | **无任何数字** | 索引 #24/31/32 |
| 4 | "把标量判断**挪出内循环**"的写法 | **无** | 索引 #19/20/24 |
| 5 | "用 **tensor 形式**把 count 传给标量侧 / 传进 `blockLen`" | **无**。`DataCopyPad` 的 `blockLen` 是 `uint32_t` 标量参数（表2/表4） | 索引 #29/30 |
| 6 | "**边压实边剔除**"（`Compare`+`GatherMask` 同时做 `ignore_same_index`） | **无** | 索引 #28/29 |
| 7 | "**标量与矢量双缓冲** / 交错执行" | **无** | 索引 #10/11/12 |
| 8 | "`workspace` 的 `aclrtMalloc` **计入算子耗时**" | **无**。官方只说"纯 vec 强制 MIX 时 workspace 不能为 0"。本仓 `+920~1020 µs` 那条是**本仓实测**（`AGENTS.md` §3），**不是官方文档** | 索引 #33 + `remove_workspace_redundancy.html` |
| 9 | "**每核 1 条查询**"这类"数据量 < 核数"的切分范式 | **无**。官方 4 种切分场景（主块均分/尾块均分/尾核切分/尾核尾块切分）**全部假设数据量 ≫ 核数** | 索引 #27 |

---

## 可直接执行的官方建议清单

> 格式：**一句祈使句 + 出处 URL + 本仓现状**。
> "本仓现状"一栏**只引用本仓既有记载**（`AGENTS.md` 与 `ops/radius/` 里已存在的事实），**不含任何新算出来的数字**。
> `✅ 合规` = 官方要求我们已经在做；`❌ 违反` = 官方明写不该做而我们在做；`❓ 未核` = 官方有要求、我们没有可引用的核对结果。

### 一、头开销与核数（µs 级四格的总时间）

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 1 | **对整体耗时在微秒级别的算子，减少启动核数、增加单核计算量，并"通过实践尝试"确定核数。** | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html | ✅ 合规。已做 `blockDim` 四扫（16/20/24/48），20 最优、48 ⇒ 21.50 µs（`AGENTS.md` §0.5 第 2 条） |
| 2 | **手动设置算子的 Kernel 类型，不要依赖自动识别**（自动识别会按 AIC:AIV = 1:2 下发，且"可能失效"）。 | 同上 | ❌ 违反（正在改）。`AGENTS.md` §4 第 4 条 (a)：Tiling 模板编程下 `KERNEL_TASK_TYPE_DEFAULT` **不生效**，唯一通道是 `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`（`v970-tplkt` 已建待发） |
| 3 | **不要让多个核在入口访问同一地址**（"多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延"）。 | 同上（第 1 节第 3 条）；规避写法见 https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_same_address_access.html | ❌ 违反。本仓每个核在 kernel 入口 DMA 同一份点云、读同一份 TilingData（`AGENTS.md` §0.1 的 prep 段）。官方给出的规避手法是**按 `(mBlockIdx + blockIdx) % numBlocks` 轮转访问顺序**（见 §3.8.4.6 摘录） |
| 4 | **把 TilingData 结构做小**——官方称这份 GM→栈拷贝"耗时为 us 级别，在小 shape 的场景下，进行此类优化收益会更加明显"。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html | ❓ 未核。本仓 TilingData 的字节数从未单独量过；官方点名"核数不必走 TilingData，Kernel 侧用 `GetBlockNum` 取" |
| 5 | **核数不要通过 TilingData 传**，改用 `GetBlockNum()`。 | 同上（【反例】第 1 条） | ❓ 未核。见 `host L112-114`（`blockDim = min(AIV核数, m)`），是否另有字段随 TilingData 下发未核 |
| 6 | **把 TPipe 建在算子类外部**（放类内会让编译器放弃对该类 Scalar 变量的常量折叠/传播，"减少算子Scalar指令耗时"；官方自报 281 µs → 236 µs、scalar 占比 21% → 17%）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html | ❓ 未核。本仓是否用 TPipe 类成员未核 |
| 7 | **删掉 Kernel 内对 `workspace` 的冗余判空 / `SetSysWorkspace` / `GetUserWorkspace`**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html | ✅ 合规（本仓 `workspace[0]=0`，不取 user workspace） |

### 二、搬运与写回

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 8 | **一次搬运尽量大的数据块**（官方举例 16 KB）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/transfer_larger_data_blocks.html | ❓ 未核（按原文 16 KB 对照）。本仓 `NB` 默认 2048 lane，ms 档 4096 lane（`AGENTS.md` §0.4/§0.7），**未与 16 KB 逐字对照过元素字节数** |
| 9 | **用 `DataCopy` 时把 `blockCount`/`blockLen`/`srcStride`/`dstStride` 的单位搞对**（Basic API 的 stride 以 32 B 为单位）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/efficient_transfer_api.html | ✅ 合规（`AGENTS.md` §0.5 第 5 条已记"`DataCopyPad` 长度够但基址非 32 B 对齐"踩过并修） |
| 10 | **非 32 B 对齐一律改用 `DataCopyPad`**，别再靠"多搬一点再遮掉"。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/unaligned_scenario.html | ✅ 合规（本仓已用 `DataCopyPad`） |
| 11 | **写回时利用"GM 侧基址只要 1 B 对齐、`blockLen` 只要 `sizeof(T)` 整数倍"这条自由度**，把整段命中结果一次性 `DataCopyPad` 出去。 | https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_UBToGM.html | ❌ 违反。本仓现在是**逐槽标量 GM 存**（`AGENTS.md` §0.0：≈128 次标量 GM 存/查询，占 cells 臂成本 56%）。**注意**：UB 侧源基址仍须 32 B 对齐，所以"每命中 16 B 拼接"不能直接表达（见 §DataCopyPad 末尾） |
| 12 | **GM 地址尽量 512 B 对齐**（官方自报：32 B 对齐只能拿到 512 B 对齐约 70% 的带宽）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/gm_address_512b_alignment.html | ❓ 未核（输入 GM 地址由框架分配，本仓未打印过基址） |
| 13 | **中间结果留在 UB，不要绕一圈 GM 再回来**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/ub_fusion_vector_compute.html | ✅ 合规（本仓无"中间结果绕 GM"的往返） |

### 三、矢量指令与掩码

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 14 | **不要大量使用 `SetValue` 给 LocalTensor 赋值**（官方原文："会使性能下降"）。 | https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/SetValue.html | ❌ 违反。每核入口 **224 次标量 `SetValue`** 造表，`AGENTS.md` §0.1 记为"1.1 µs 的每核造表是硬地板" |
| 15 | **大批量赋值改用 `Duplicate` / `Pad` / `Broadcast`；生成递增数列用 `Arange`。** | 同上 | ❌ 部分违反。`Duplicate` 已用（`v626` 向量化预填）；**`Arange` 从未试过**——本仓四次向量化造表用的是 `Muls`/`Cast`/`ArithProgression`/`CreateVecIndex`（`AGENTS.md` §0.5 第 1 条），**没有一次是官方点名的 `Arange`** |
| 16 | **复用掩码，避免每次调用都重设掩码**（`isSetMask=true` 会强制 `SetMaskCount`→`SetVectorMask`→`ResetMask`→`SetMaskNorm`；官方称"在计算规模较小时……掩码配置的固定开销占总耗时比例较高"，并按"4 个接口各 1 cycle、180 次 Add"量化）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html | ❓ 未核。官方同页的量化是按 **180 次调用**这种"小规模、高频"场景举的——与本仓"每查询一次 `CompareScalar`+`GatherMask`"的形态同类，但我们 `isSetMask` 的**实参从未核对过** |
| 17 | **非整 repeat 的场景用 Counter 模式**（`SetMaskCount()` + `SetVectorMask<..., MaskMode::COUNTER>`），不要写死 Normal 模式。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html | ❓ 未核 |
| 18 | **归约用低延迟指令**（二分累加 + `ReduceRepeat`，长度 ≤256 B），`ReduceRepeat` 延迟约为 `Add` 的 2–5 倍。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html | ⬜ 不适用（本仓无跨 lane 归约链；`GatherMask` 的 `rsvdCnt` 是硬件顺带产出，不是 `ReduceRepeat`） |
| 19 | **保证执行队列里始终有"数目充足且无依赖"的并发指令**（"这些等待会堆积在执行队列中，导致后续指令无法及时发射"）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/dual_issue_optimization.html | ❌ 形似违反。本仓是**逐查询串行**：算术 → 掩码 → 压实 → 标量回读 → 写回，每条查询是一条长依赖链（`AGENTS.md` §0.2 "查询维仍逐查询串行"）。⚠️ 但该页手法对应 `Reg::*`/`__simd_vf__`，**本仓无此接口**（见 §3.8.6.4.2 适用性注） |
| 20 | **别让同一 VF 里的寄存器超限**（数据寄存器 ≤32、掩码 ≤8、地址 ≤8、搬入/搬出缓存各 ≤4；超限时"编译器会进行数据的换入换出并加入同步指令，严重拖慢"）。 | 同上 | ❓ 未核（Basic API 级接口看不到寄存器分配，需 `msopprof`/编译报告） |

### 四、切分与多核

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 21 | **切分以 DataBlock（32 B）为最小单位，长度与起始地址都要对齐**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/multi_core_tiling/overview.html | ✅ 合规 |
| 22 | **充分利用 UB，减少 GM 搬运次数**（官方三原则之二）。 | 同上 | ✅ 合规（`NB` 已按形状放宽到 4096，`AGENTS.md` §0.7 第 1 条） |
| 23 | **把计算均衡分配到各核**（官方三原则之三）。 | 同上 | ❓ 未核。本仓 c1 每核 ≈3.75 条查询、c2/c8 每核 1 条（`AGENTS.md` §0.3），"均衡"与否未按官方口径量过 |
| 24 | **用 `GetBlockIdx()` + Tiling 参数算 GM 偏移，按主块循环 + 尾块单独收尾**。 | 同上 | ✅ 合规 |

### 五、测量（**本仓完全缺失的一环**）

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 25 | **用 `msopprof --output=<dir> <可执行文件>` 采集上板性能**，看 `PipeUtilization.csv` 的"计算单元和搬运单元耗时占比"。 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/collect_performance_data.html | ❌ 违反（从未做过）。本机无 NPU/CANN（`AGENTS.md` §7 `build\_devlab.py ping` 恒失败）；**但千域云 910B2 可 SSH**，按 `AGENTS.md` §0.0 是可用测量台 |
| 26 | **用 `trace.json` + `chrome://tracing` 看逐指令时间线**（"指令执行时间""指令/流水间同步连线"）。 | 同上 | ❌ 违反（从未做过）。这是官方唯一能看"单条同步指令代价"的路径 |
| 27 | **用"满核空核函数"量头开销基线**（官方方法：op_summary 里的 `TaskDuration`）。官方给出参考量级：**以 Atlas A2 系列产品为例，满核头开销约为 20~21 微秒**。 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/analyze_performance_data.html | ✅ 等价做过。`v579-bd1probe`（B=1，3.547 µs）与 `v578-nullprobe2`（B=48，9.250 µs）就是本仓的空核函数探针（`AGENTS.md` §0.1 第 2 条）。⚠️ **口径不同**：我们是判题机整算子计时，不是 op_summary 的 `TaskDuration` |
| 28 | **用 `aic_mac_ratio` / `aic_mte2_ratio` 判断算子是 cube bound 还是 mte2 bound**；SIMD 算子看 `aiv_vec_time`。 | 同上（方法一） | ❌ 违反（从未做过） |

### 六、按官方"信息学"角度的三条额外提醒（都来自原文，不是我的推论）

1. **官方的所有性能对比数字，都配了"型号 + 场景"限定**（例如 DCI 页首"说明"框限定 950PR&950DT；
   `PaddingMode::Compact` 限定 950PR&950DT；掩码复用页"说明"框列 Atlas A3 + Atlas A2）。
   ⇒ 引用任何官方收益数字前，**先看那一页的说明框**。出处：各页页首"说明"框（见 §3.8.3 各页）。
2. **官方对"减代码"给过反向证据**：`avoid_tpipe_init_in_object.html` 的改造是**不改算法、只改对象放置**，
   官方自报 281 µs → 236 µs。⇒ 与 `AGENTS.md` §0.7 第 5 条"加代码就是税"方向一致（**但那是我方实测，不是同一件事**）。
3. **官方把"循环展开"明确标为"不保证产生收益"**，并要求"根据实际计算过程使用"。
   ⇒ 本仓若要照做，**必须真机验**，不能按文档推断收益。出处：`dual_issue_optimization.html`"说明"框。

---

## 全文完

- 抓取页数：**35 页**（34 页逐字摘录 + 1 页仅目录），**全部 HTTP 200，无死页**。
- 官方原文块：本报告所有 `>` 引用块均为**逐字抄录**（含原文的错别字与不通顺处，如 `ub_fusion` 页"计算输出从UB搬运到GM"与前文不一致处**保留原样**）。
- 本文**未做任何算术推算**；出现的每个数字都能在引用的原文里找到，或是本仓既有判题读数的转抄。
- 本文**未改动仓库任何既有文件**；新增文件全部在 `build/doc-perf/` 下。
