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
