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
