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
