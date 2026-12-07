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
