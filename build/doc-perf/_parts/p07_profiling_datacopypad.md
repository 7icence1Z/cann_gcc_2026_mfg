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
