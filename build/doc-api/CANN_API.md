# CANN / Ascend C 官方 API 参考 —— 逐字摘录

> **本文件的唯一规则**：只抄原文，不推算、不外推、不下性能结论。
> 每个断言后面跟 URL；没有 URL 的句子要么删掉，要么标 `[UNVERIFIED-无出处]`。
> 摘录日期：2026-11-25。来源版本：CANN Community Edition 910beta3（`doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/`）。
> 页面抓取方式：`web_fetch` 取 HTML 本体后转文本；下表"【官方原文】"为页面正文逐字复制（表格按页面行序转写，不改措辞）。

---

## 索引表

| 页面标题 | URL | 主题 | 对我们哪条机制有关 |
|---|---|---|---|
| 设置Kernel类型 | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html | KERNEL_TASK_TYPE / KernelMetaType 枚举 | 必读①：AIV_ONLY / MIX_AIV_1_0 / MIX_AIC_1_1 / MIX_AIC_1_2 的 blockDim 计法、是否启 AIC、硬同步；**"纯 vec 算子设 MIX 时 workspace 不能为 0"的完整原文** |
| 通用说明和约束 | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0004.html | 头文件、TPosition↔物理内存、**对齐要求表**、地址重叠约束 | 必读④：UB 32 Byte 对齐的官方出处；GM 无对齐要求 |
| GatherMask | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0071.html | GatherMask 全签名 / reduceMode / src1Pattern / rsvdCnt | 必读⑥：压缩列表的入口，`rsvdCnt` 是标量输出 |
| Gather | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0092.html | Gather 三种原型（含 mask / dstRepStride） | 必读⑥：**官方只有 dstRepStride，没有 srcRepStride** |
| SyncAll | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0204.html | 软/硬同步原型、约束、性能措辞 | 必读⑧：同步前提、"软同步性能较低"、死锁条件 |
| 同步控制简介 | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0179.html | 流水类型、谁负责插同步 | 必读⑧：PIPE_V 由编译器自动同步；MTE2/MTE3 重叠需手插 |
| DataCopyPad（ISASI） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html | 非对齐搬运、DataCopyExtParams、padding 上限 32 B | 必读⑤：非 32 B 倍数边界的官方口径 |
| 基础数据搬运（DataCopy） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0103.html | DataCopyParams 三个参数单位=DataBlock(32 B)、count 向下取整、重叠要 PipeBarrier | 必读⑤ |
| GetBlockNum | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0184.html | 返回"当前任务配置的核数" | 必读② |
| GetBlockIdx | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0185.html | index 区间 `[0,numBlocks)`；AIC:AIV=1:2 时 AIV 为 `[0,2*numBlocks)` | 必读② |
| Gatherb(ISASI) | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0234.html | 按 DataBlock 粒度聚合、offset 单位字节、repeatTime 每次 8 datablock | 必读⑥ |
| SetFlag/WaitFlag(ISASI) | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0270.html | HardEvent 全枚举（含 `S_V` / `V_S`）、eventID 范围、成对约束 | 必读⑧ + lead ③ |
| 标量计算（章节目录） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0015.html | 标量 API 全列表（GetBitCount/CLZ/Cast/Nop/ByPassDCache） | lead ③：**此章没有 GetValue/SetValue 的独立页** |
| 归约计算（章节目录） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0075.html | Reduce*/WholeReduce*/BlockReduce*/RepeatReduceSum/GetReduceRepeatSumSpr | lead ③：向量里算计数可用的接口族 |
| 性能调优（asc.gitcode.com，**master 开发版，非 910beta3**） | https://asc.gitcode.com/guide/programming_guide/debug_and_tuning/performance_tuning.html | msopprof / simulator 性能采集 | ⑤：没有任何启动开销量化 |
| 头尾开销优化（910beta3 编程指南） | https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910beta3/programug/Ascendcopdevg/docs/guide/编程指南/性能优化/头尾开销优化.md | **打不开**：HTTP 200 但正文 0 字（SPA 空壳，见下"lead ⑤"） | ②/⑤：本文件无法用它作佐证 |
| 索引计算（高阶API 章节目录） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0855.html | 只有 `Arange` 与 `GetArangeMaxMinTmpSize` 两个条目 | `Arange` **在 API 参考中存在**，位于高阶API 目录下 |
| Arange | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html | 等差数列生成（高阶API）；A2/A3 支持 `int16_t/half/int32_t/float` | 造表替代方案；见下方《Arange 专章》 |
| GetArangeMaxMinTmpSize | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0857.html | Arange 所需临时空间（原文：max/min 均返回 0） | 可行性：Arange 不需要 sharedTmpBuffer |

---

## 设置Kernel类型

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html

【官方原文】

> #### 功能说明
>
> 用于用户自定义设置kernel类型，控制算子执行时只启动该类型的核，避免启动不需要工作的核，缩短核启动开销。

> #### 函数原型
>
> - 设置全局默认的kernel type，对所有的tiling key生效。
>
>   当前支持在自定义算子工程和Kernel直调工程中使用。
>
>   `KERNEL_TASK_TYPE_DEFAULT(value)`
>
> - 设置某一个具体的tiling key对应的kernel type。
>
>   当前仅支持在自定义算子工程中使用。
>
>   `KERNEL_TASK_TYPE(key, value)`

> **参数说明** —— value：设置的kernel类型，可选值范围……
>
> ```
> enum KernelMetaType {
>     KERNEL_TYPE_AIV_ONLY,
>     KERNEL_TYPE_AIC_ONLY,
>     KERNEL_TYPE_MIX_AIV_1_0,
>     KERNEL_TYPE_MIX_AIC_1_0,
>     KERNEL_TYPE_MIX_AIC_1_1,
>     KERNEL_TYPE_MIX_AIC_1_2,
>     KERNEL_TYPE_AICORE,
>     KERNEL_TYPE_VECTORCORE,
>     KERNEL_TYPE_MIX_AICORE,
>     KERNEL_TYPE_MIX_VECTOR_CORE,
>     KERNEL_TYPE_MAX
> };
> ```

> **表2 kernel type取值说明**
>
> | 参数 | 说明 |
> | :--- | :--- |
> | KERNEL_TYPE_AIV_ONLY | 算子执行时仅启动AI Core上的Vector核：比如用户在host侧设置numBlocks为10，则会启动10个Vector核。 |
> | KERNEL_TYPE_AIC_ONLY | 算子执行时仅启动AI Core上的Cube核：比如用户在host侧设置numBlocks为10，则会启动10个Cube核。 |
> | KERNEL_TYPE_MIX_AIV_1_0 | AIC、AIV混合场景下，使用了[多核控制相关指令](atlasascendc_api_07_0268.html)时，设置核函数的类型为MIX AIV:AIC 1:0（带有硬同步），算子执行时仅会启动AI Core上的Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Vector核。<br><br>硬同步的概念解释如下：当不同核之间操作同一块全局内存且可能存在读后写、写后读以及写后写等数据依赖问题时，通过调用[SyncAll()](atlasascendc_api_07_0204.html)函数来插入同步语句来避免上述数据依赖时可能出现的数据读写错误问题。目前多核同步分为硬同步和软同步，硬同步是利用硬件自带的全核同步指令由硬件保证多核同步。 |
> | KERNEL_TYPE_MIX_AIC_1_0 | AIC、AIV混合场景下，使用了[多核控制相关指令](atlasascendc_api_07_0268.html)时，设置核函数的类型为MIX AIC:AIV 1:0（带有硬同步），算子执行时仅会启动AI Core上的Cube核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核。 |
> | KERNEL_TYPE_MIX_AIC_1_1 | AIC、AIV混合场景下，设置核函数的类型为MIX AIC:AIV 1:1，算子执行时会同时启动AI Core上的Cube核和Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核和10个Vector核。 |
> | KERNEL_TYPE_MIX_AIC_1_2 | AIC、AIV混合场景下，设置核函数的类型为MIX AIC:AIV 1:2，算子执行时会同时启动AI Core上的Cube核和Vector核，比如用户在host侧设置numBlocks为10，则会启动10个Cube核和20个Vector核。 |
> | KERNEL_TYPE_AICORE | 算子执行时仅会启动AI Core，比如用户在host侧设置numBlocks为5，则会启动5个AI Core。 |
> | KERNEL_TYPE_VECTORCORE | 该参数为预留参数，当前版本暂不支持。 |
> | KERNEL_TYPE_MIX_AICORE | 该参数为预留参数，当前版本暂不支持。 |
> | KERNEL_TYPE_MIX_VECTOR_CORE | 基于Ascend C开发的矢量计算相关的算子可以运行在Vector Core上，调用本接口传入该参数用于使能Vector Core。<br><br>使能Vector Core后，算子执行时会同时启动AI Core和Vector Core，用于并行计算。比如用户在host侧设置numBlocks为10，则会启动总数为10的AI Core和Vector Core。<br><br>需要注意的是，通过SetBlockDim设置核数时，需要大于AI Core的核数，否则不会启动VectorCore。 |

> #### 约束说明
>
> - kernel type取值约束
>   - Atlas 350 加速卡，支持KERNEL_TYPE_AIV_ONLY、 KERNEL_TYPE_AIC_ONLY、KERNEL_TYPE_MIX_AIV_1_0、KERNEL_TYPE_MIX_AIC_1_0、KERNEL_TYPE_MIX_AIC_1_1、KERNEL_TYPE_MIX_AIC_1_2。
>   - Atlas A3 训练系列产品/Atlas A3 推理系列产品，支持KERNEL_TYPE_AIV_ONLY、 KERNEL_TYPE_AIC_ONLY、KERNEL_TYPE_MIX_AIV_1_0、KERNEL_TYPE_MIX_AIC_1_0、KERNEL_TYPE_MIX_AIC_1_1、KERNEL_TYPE_MIX_AIC_1_2。
>   - Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持KERNEL_TYPE_AIV_ONLY、 KERNEL_TYPE_AIC_ONLY、KERNEL_TYPE_MIX_AIV_1_0、KERNEL_TYPE_MIX_AIC_1_0、KERNEL_TYPE_MIX_AIC_1_1、KERNEL_TYPE_MIX_AIC_1_2。
>   - Atlas 推理系列产品，支持KERNEL_TYPE_AICORE、KERNEL_TYPE_MIX_VECTOR_CORE。
> - **KERNEL_TASK_TYPE**优先级高于**KERNEL_TASK_TYPE_DEFAULT**，同时设置了全局kernel type和某一个tiling key的kernel type，该tiling key的kernel type以**KERNEL_TASK_TYPE**设置的为准。
> - 没有设置全局默认kernel type的情况下，如果开发者只为其中的某几个tiling key设置kernel type，即部分tiling key没有设置kernel type，会导致算子kernel编译报错。
> - 当设置具体的kernel task type时，用户的算子实现需要与kernel type相匹配。比如用户设置kernel type为KERNEL_TYPE_MIX_AIC_1_2，则算子内部实现应与核配比AIC:AIV为1:2相对应；若用户设置kernel type为KERNEL_TYPE_AIC_ONLY， 则算子内部实现应该为纯cube逻辑，不应该存在vector部分的逻辑。其他的kernel type类似。
> - **当纯cube或者纯vec算子强制设定kernel type为MIX类型时，workspace的大小不能设置为0，需要设置一个大于0的值（比如16、32等）。**
> - 使用[Tiling模板编程] 时，需要通过ASCENDC_TPL_KERNEL_TYPE_SEL设置Kernel类型即可，无需再通过该接口进行设置，本接口不生效。

【原文位置】「功能说明」第1段；「函数原型」两个代码块；「参数说明」value 行的枚举代码块；「表2 kernel type取值说明」全表；「约束说明」第 1–5 条。调用示例中的 `numBlocks`/`SetBlockDim` 示例代码块未逐字抄（与结论无关）。

【它说了什么】Kernel 类型由 `KERNEL_TASK_TYPE_DEFAULT(value)` 或 `KERNEL_TASK_TYPE(key, value)` 设定；表2 逐个取值给出该类型下"host 侧 numBlocks 计什么核、启不启 AIC"；`MIX_AIV_1_0` / `MIX_AIC_1_0` 的说明里带"（带有硬同步）"与 `SyncAll` 的定义；约束里有一条限定"纯 cube 或纯 vec 算子强制设成 MIX 时 workspace 不能为 0"。

---

## 通用说明和约束

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0004.html

【官方原文】

> #### 逻辑位置和物理存储的映射关系
>
> Ascend C API的操作数通常为GlobalTensor和LocalTensor，Tensor数据的存储位置均使用逻辑位置（TPosition）来表达，从而隐藏了硬件架构的差异。TPosition类型包括：VECIN、VECOUT、VECCALC、A1、A2、B1、B2、CO1、CO2等，其与物理内存的映射关系如下表所示。
>
> **表1 TPosition与物理内存映射关系**
>
> | TPosition | 物理内存 |
> | :--- | :--- |
> | GM | Global Memory |
> | VECIN | Unified Buffer |
> | VECCALC | Unified Buffer |
> | VECOUT | Unified Buffer |
> | A1 | L1 Buffer |
> | A2 | L0A Buffer |
> | B1 | L1 Buffer |
> | B2 | L0B Buffer |
> | C1 | Atlas 350 加速卡，L1 Buffer。<br>Atlas 训练系列产品，Unified Buffer。<br>Atlas 推理系列产品AI Core，Unified Buffer。<br>Atlas A2 训练系列产品/Atlas A2 推理系列产品，L1 Buffer。<br>Atlas A3 训练系列产品/Atlas A3 推理系列产品，L1 Buffer。<br>Atlas 200I/500 A2 推理产品，Unified Buffer。 |
> | C2 | Atlas 350 加速卡，BiasTable Buffer。<br>Atlas 训练系列产品，L0C Buffer。<br>Atlas 推理系列产品AI Core，L0C Buffer。<br>Atlas A2 训练系列产品/Atlas A2 推理系列产品，BiasTable Buffer。<br>Atlas A3 训练系列产品/Atlas A3 推理系列产品，BiasTable Buffer。<br>Atlas 200I/500 A2 推理产品，BiasTable Buffer。 |
> | CO1 | L0C Buffer |
> | CO2 | Atlas 350 加速卡，Global Memory。<br>Atlas 训练系列产品，Unified Buffer。<br>Atlas 推理系列产品AI Core，Unified Buffer。<br>Atlas A2 训练系列产品/Atlas A2 推理系列产品，Global Memory。<br>Atlas A3 训练系列产品/Atlas A3 推理系列产品，Global Memory。<br>Atlas 200I/500 A2 推理产品，Global Memory。 |
> | TSCM | L1 Buffer |
> | SPM | Atlas 350 加速卡，Global Memory。<br>Atlas 训练系列产品，L1 Buffer。<br>Atlas 推理系列产品AI Core，L1 Buffer。<br>Atlas A2 训练系列产品/Atlas A2 推理系列产品，Global Memory。<br>Atlas A3 训练系列产品/Atlas A3 推理系列产品，Global Memory。 |
> | C2PIPE2GM | Atlas 350 加速卡，Fixpipe Buffer。<br>Atlas A2 训练系列产品/Atlas A2 推理系列产品，Fixpipe Buffer。<br>Atlas A3 训练系列产品/Atlas A3 推理系列产品，Fixpipe Buffer。 |

> #### 通用地址对齐约束
>
> AI Core上的存储单元用于存储矢量计算、矩阵计算的源操作数和目的操作数，各类存储单元的对齐要求如表2所示，因此Ascend C API操作数的起始地址对齐要求应与这些存储单元的对齐要求保持一致。**需要注意的是，如果接口中已明确说明操作数起始地址对齐要求，则以具体API中的说明为准。**
>
> **表2 不同存储单元的对齐要求**
>
> | 存储单元 | 对齐要求 |
> | :--- | :--- |
> | Global Memory | 无对齐要求。 |
> | Unified Buffer | 32Byte对齐。 |
> | L1 Buffer | 32Byte对齐。 |
> | L0A Buffer/L0B Buffer | 512Byte对齐。 |
> | L0C Buffer | 64Byte对齐。 |
> | BiasTable Buffer | 64Byte对齐。 |
> | Fixpipe Buffer | 64Byte对齐。 |

> #### 通用地址重叠约束
>
> 使用基础API的Tensor高维切分计算接口时，为了节省地址空间，开发者可以定义一个Tensor，供源操作数与目的操作数同时使用（即地址重叠）。使用时需要注意以下约束：
>
> - 单次迭代内：源操作数与目的操作数必须100%完全重叠，不支持部分重叠。
> - 多次迭代间：不支持前序迭代的目的操作数与后序迭代的源操作数重叠。例如，第N次迭代的目的操作数是第N+1次的源操作数（如下图所示）。在这种情况下，第N次迭代可能会改写覆盖源操作数的数值，导致无法得到预期结果。特别地，对于部分双目计算类的API（Add、Sub、Mul、Max、Min、AddRelu、SubRelu），当数据类型为half、int32_t、float时，支持前序迭代的目的操作数与后序迭代的源操作数重叠：仅针对目的操作数和第二个源操作数重叠的情况，且src1RepStride或者dstRepStride必须为0。
>
> 本节所述地址重叠通用约束适用于一般情况，API参考中如有额外特殊说明的，则以具体API中的说明为准。
>
> API中没有描述地址重叠约束的，视为不支持Tensor高维切分计算的地址重叠，地址重叠时计算结果可能不满足预期。

【原文位置】「逻辑位置和物理存储的映射关系」表1；「通用地址对齐约束」表2；「通用地址重叠约束」三条 + 两条注。

【它说了什么】UB 的起始地址要求 32Byte 对齐，GM 无对齐要求；VECIN/VECCALC/VECOUT 三个逻辑位置都映射到 Unified Buffer；高维切分接口的地址重叠有 100% 完全重叠 / 跨迭代不重叠的约束。

---

## GatherMask

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0071.html

【官方原文】

> #### 功能说明
>
> 以**内置固定模式**对应的二进制或者**用户自定义输入的Tensor**数值对应的二进制为gather mask（数据收集的掩码），从源操作数中选取元素写入目的操作数中。
>
> #### 函数原型
>
> - 用户自定义模式
>
> ```
> template <typename T, typename U, GatherMaskMode mode = defaultGatherMaskMode>
> __aicore__ inline void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const LocalTensor<U>& src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt)
> ```
>
> - 内置固定模式
>
> ```
> template <typename T, GatherMaskMode mode = defaultGatherMaskMode>
> __aicore__ inline void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const uint8_t src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt)
> ```

> **表1 模板参数说明**
>
> T：源操作数src0和目的操作数dst的数据类型。 …… Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型为：half/bfloat16_t/uint16_t/int16_t/float/uint32_t/int32_t
>
> U：用户自定义模式下src1Pattern的数据类型。支持的数据类型为uint8_t/uint16_t/uint32_t。
> - 当目的操作数数据类型为uint8_t/int8_t时，src1Pattern应为uint8_t数据类型。
> - 当目的操作数数据类型为b16时，src1Pattern应为uint16_t数据类型。
> - 当目的操作数数据类型为float/uint32_t/int32_t时，src1Pattern应为uint32_t数据类型。
>
> mode：预留参数，为后续功能做预留，当前提供默认值，用户无需设置该参数。

> **表2 参数说明**（src1Pattern 行逐字）
>
> src1Pattern（输入）：gather mask（数据收集的掩码），分为内置固定模式和用户自定义模式两种，根据内置固定模式对应的二进制或者用户自定义输入的Tensor数值对应的二进制从源操作数中选取元素写入目的操作数中。1为选取，0为不选取。
> - 内置固定模式：src1Pattern数据类型为uint8_t，取值范围为[1,7]，所有repeat迭代使用相同的gather mask。**不支持配置src1RepeatStride。**
>   - 1：01010101…0101 # 每个repeat取偶数索引元素
>   - 2：10101010…1010 # 每个repeat取奇数索引元素
>   - 3：00010001…0001 # 每个repeat内每四个元素取第一个元素
>   - 4：00100010…0010 # 每个repeat内每四个元素取第二个元素，
>   - 5：01000100…0100 # 每个repeat内每四个元素取第三个元素
>   - 6：10001000…1000 # 每个repeat内每四个元素取第四个元素
>   - 7：11111111...1111 # 每个repeat内取全部元素
>
>   ……Atlas A2 训练系列产品/Atlas A2 推理系列产品支持模式1-7
> - 用户自定义模式：src1Pattern数据类型为LocalTensor，迭代间间隔由src1RepeatStride决定， 迭代内src1Pattern连续消耗。
>
>   LocalTensor的起始地址需要32字节对齐。

> **表2 参数说明**（reduceMode 行逐字）
>
> reduceMode（输入）：用于选择mask参数模式，数据类型为bool，支持如下取值。
> - false：Normal模式。该模式下，每次repeat操作256Bytes数据，总的数据计算量为repeatTimes * 256Bytes。
>   - mask参数无效，建议设置为0。
>   - 按需配置repeatTimes、src0BlockStride、src0RepeatStride参数。
>   - 支持src1Pattern配置为内置固定模式或用户自定义模式。用户自定义模式下可根据实际情况配置src1RepeatStride。
> - true：Counter模式。根据mask等参数含义的不同，该模式有以下两种配置方式：
>   - 配置方式一：每次repeat操作mask个元素，总的数据计算量为repeatTimes * mask个元素。
>     - mask值配置为每一次repeat计算的元素个数。
>     - 按需配置repeatTimes、src0BlockStride、src0RepeatStride参数。
>     - 支持src1Pattern配置为内置固定模式或用户自定义模式。用户自定义模式下可根据实际情况配置src1RepeatStride。
>   - 配置方式二：总的数据计算量为mask个元素。
>     - mask配置为总的数据计算量。
>     - repeatTimes值不生效，指令的迭代次数由源操作数和mask共同决定。
>     - 按需配置src0BlockStride、src0RepeatStride参数。
>     - 支持src1Pattern配置为内置固定模式或用户自定义模式。用户自定义模式下可根据实际情况配置src1RepeatStride。
>
> ……Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持配置方式一

> **表2 参数说明**（mask、rsvdCnt 行逐字）
>
> mask（输入）：用于控制每次迭代内参与计算的元素。根据reduceMode，分为两种模式：
> - Normal模式：mask无效，建议设置为0。
> - Counter模式：取值范围[1, 2^32 – 1]。不同的版本型号Counter模式下，mask参数表示含义不同。具体配置规则参考上文reduceMode参数描述。
>
> rsvdCnt（输出）：该条指令筛选后保留下来的元素计数，对应dstLocal中有效元素个数，数据类型为uint64_t。

> **表3 GatherMaskParams结构体参数说明**
>
> | 参数名称 | 含义 |
> | :--- | :--- |
> | src0BlockStride | 用于设置src0同一迭代不同DataBlock间的地址步长（起始地址之间的间隔）。单位为DataBlock。 |
> | repeatTimes | 迭代次数。 |
> | src0RepeatStride | 用于设置src0相邻迭代间的地址步长（起始地址之间的间隔）。单位为DataBlock。 |
> | src1RepeatStride | 用于设置src1相邻迭代间的地址步长（起始地址之间的间隔）。单位为DataBlock。 |

> #### 约束说明
>
> - 操作数地址对齐要求请参见通用地址对齐约束。
> - 操作数地址重叠约束请参考通用地址重叠约束。
> - 若调用该接口前为Counter模式，在调用该接口后需要显式设置回Counter模式（接口内部执行结束后会设置为Normal模式）。

> 调用示例（用户自定义 Tensor 样例）：
>
> ```
> uint32_t mask = 70; // 每次迭代内参与计算的元素
> uint64_t rsvdCnt = 0; // 保留下来的元素个数
> // src0Local：源操作数
> // src1Local：存放数据收集的掩码的Tensor
> // dstLocal：目的操作数
> // reduceMode = true;    使用Counter模式
> // {}中的参数为：
> // src0BlockStride = 1;  单次迭代内数据间隔1个datablock，即数据连续读取和写入
> // repeatTimes = 2;      Counter模式时，仅在部分产品型号下会生效
> // src0RepeatStride = 4; 源操作数迭代间数据间隔4个datablock
> // src1RepeatStride = 0; src1迭代间数据间隔0个datablock，即原位置读取
> AscendC::GatherMask (dstLocal, src0Local, src1Local, true, mask, { 1, 2, 4, 0 }, rsvdCnt);
> ```

【原文位置】「功能说明」段；「函数原型」两个代码块；「表1」T/U/mode 三行；「表2」src1Pattern / reduceMode / mask / rsvdCnt 四行；「表3」全表；「约束说明」三条；「调用示例」第一个样例块。

【它说了什么】GatherMask 有两个重载（src1Pattern 为 Tensor / 为 uint8_t 内置模式）；mask 语义由 `reduceMode` 决定（Normal 按 256Bytes、Counter 按元素数）；`gatherMaskParams` 提供 src0BlockStride / repeatTimes / src0RepeatStride / src1RepeatStride 四个字段；筛选后的元素个数由 `rsvdCnt`（uint64_t）输出；A2/A3 支持内置模式 1–7、Counter 只支持配置方式一。

---

## Gather

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0092.html

【官方原文】

> #### 功能说明
>
> 给定输入的张量和一个地址偏移张量，本接口根据偏移地址将输入张量按元素收集到结果张量中。
>
> #### 函数原型
>
> - tensor前n个数据计算
>
> ```
> template <typename T>
> __aicore__ inline void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseOffset, const uint32_t count)
> ```
>
> - tensor高维切分计算
>   - mask逐bit模式
>
> ```
> template <typename T>
> __aicore__ inline void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseOffset, const uint64_t mask[], const uint8_t repeatTime, const uint16_t dstRepStride)
> ```
>
>   - mask连续模式
>
> ```
> template <typename T>
> __aicore__ inline void Gather(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseOffset, const uint64_t mask, const uint8_t repeatTime, const uint16_t dstRepStride)
> ```

> **表1 模板参数说明** T：操作数数据类型。……Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型为：int16_t/uint16_t/int32_t/uint32_t/float/half/bfloat16_t

> **表2 参数说明**（srcBaseOffset 行逐字）
>
> srcBaseOffset（输入）：每个元素在src中对应的地址偏移。
> 类型为LocalTensor，支持的TPosition为VECIN/VECCALC/VECOUT。
> LocalTensor的起始地址需要32字节对齐。
> 该偏移量相对于src的起始基地址而言。单位为Bytes。取值要求如下：
> - 取值应保证src元素类型位宽对齐。
> - 偏移地址后不能超出UB大小数据的范围。
> - 针对以下型号，地址偏移的取值范围：不能超出uint32_t的范围。 ……Atlas A2 / Atlas A3
> 针对以下型号，地址偏移的取值范围：当操作数为8位时，取值范围为[0, 2^16-1]；当操作数为16位时，取值范围为[0, 2^17-1]，当操作数为32位或者64位时，不能超出uint32_t的范围。 ……Atlas 200I/500 A2、Atlas 350

> **表2 参数说明**（repeatTime / dstRepStride 行逐字）
>
> repeatTime（输入）：指令迭代次数，每次迭代完成8个datablock（32Bytes）的数据收集，数据范围：repeatTime∈[0,255]。
> ……操作数为**8位**时，每次迭代完成**4个datablock**（32Bytes）的数据收集。
>
> dstRepStride（输入）：相邻迭代间的地址步长，单位是datablock（32Bytes）。

> #### 约束说明
>
> - 操作数地址对齐要求请参见通用地址对齐约束。
> - 操作数地址重叠约束请参考通用地址重叠约束。
> - 针对Atlas 350 加速卡，uint8_t/int8_t数据类型仅支持tensor前n个数据计算接口。

【原文位置】「功能说明」段；「函数原型」三个代码块（前 n 个 / mask 逐 bit / mask 连续）；「表1」；「表2」srcBaseOffset、repeatTime、dstRepStride 三行；「约束说明」三条。

【它说了什么】Gather 原型只有三个：前 n 个、mask 逐 bit、mask 连续；**原型参数表里出现的是 `dstRepStride`（目的操作数迭代间步长），没有 `srcRepStride`**；srcOffset 单位是 Bytes，且"偏移地址后不能超出UB大小数据的范围"。

---

## SyncAll

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0204.html

【官方原文】

> #### 产品支持情况
>
> | 产品 | 是否支持（软同步原型） | 是否支持（硬同步原型） |
> | :--- | :---: | :---: |
> | Atlas 350 加速卡 | √ | √ |
> | Atlas A3 训练系列产品 / Atlas A3 推理系列产品 | √ | √ |
> | Atlas A2 训练系列产品 / Atlas A2 推理系列产品 | √ | √ |
> | Atlas 200I/500 A2 推理产品 | x | x |
> | Atlas 推理系列产品 AI Core | √ | x |
> | Atlas 推理系列产品 Vector Core | x | x |
> | Atlas 训练系列产品 | √ | x |

> #### 功能说明
>
> 当不同核之间操作同一块全局内存且可能存在读后写、写后读以及写后写等数据依赖问题时，通过调用该函数来插入同步语句来避免上述数据依赖时可能出现的数据读写错误问题。目前多核同步分为硬同步和软同步，硬件同步是利用硬件自带的全核同步指令由硬件保证多核同步，软件同步是使用软件算法模拟实现。
>
> #### 函数原型
>
> - 软同步
>
> ```
> template <bool isAIVOnly = true>
> __aicore__ inline void SyncAll(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, const int32_t usedCores = 0)
> ```
>
> - 硬同步
>
> ```
> template <bool isAIVOnly = true, const SyncAllConfig& config = DEFAULT_SYNC_ALL_CONFIG>
> __aicore__ inline void SyncAll()
> ```

> **表1 模板参数说明**（isAIVOnly 行逐字）
>
> isAIVOnly：控制SyncAll作用于纯Vector算子或融合（Cube和Vector融合）算子。可选值：
> - **true**（默认值）：纯Vector算子的全核同步，仅执行Vector核的全核同步。
> - **false**：融合算子的全核同步，先分别完成Vector核和Cube核的全核同步，再执行两者之间的同步（软同步接口不支持此功能）。

> **表2 参数说明**（usedCores 行逐字）
>
> usedCores（输入）：指定多少个核之间的同步，传入数值不能超过算子调用时指定的逻辑numBlocks。此参数为默认参数，不传此参数表示全核软同步。
> 仅在软同步接口中支持，硬同步接口不支持该参数。

> #### 约束说明
>
> - gmWorkspace缓存申请的空间大小要求大于等于核数\*32Bytes，并且缓存的值需要初始化为0。目前常见的有两种初始化方式：
>   - 通过在host侧进行初始化操作，确保传入该接口时，gmWorkspace缓存已经初始化为0；
>   - 在kernel侧初始化的时候对gmWorkspace缓存初始化，需要注意的是，每个核上都需要初始化全部的gmWorkspace缓存空间。
> - ubWorkspace申请的空间大小要求大于等于核数\*32Bytes。
> - 使用该接口进行多核控制时，算子调用时指定的逻辑numBlocks必须保证不大于实际运行该算子的AI处理器核数，否则框架进行多轮调度时会插入异常同步，导致Kernel"卡死"现象。
> - SyncAll硬件同步接口内部实现中使用了CrossCoreSetFlag进行核间同步控制，所以不建议开发者同时使用CrossCoreSetFlag和SyncAll硬件同步接口，否则会有flagID冲突的风险。SyncAll硬件同步接口flagId占用范围为[11-14]。
> - **在分离模式下，建议使用硬同步接口而非软同步接口。软同步接口仅适用于纯Vector场景，且性能较低。** 使用硬同步接口时，需根据场景设置Kernel类型：
>   - 在纯Vector/Cube场景下，需设置Kernel类型为KERNEL_TYPE_MIX_AIV_1_0或KERNEL_TYPE_MIX_AIC_1_0。
>   - 对于Vector和Cube混合场景，需根据实际情况灵活配置Kernel类型。
> - 使用该接口时，建议开启batchmode模式，使算子独占全部所需核资源，否则可能因满足以下条件导致死锁：
>   - 多流并发场景（≥2条执行流）。
>   - ≥2个算子并发执行。
>   - 所有并发算子的核数总和超过物理核数。
>   - ≥2个并发算子使用了核间同步功能。
>
>   具体而言，在多流场景下，某条流的核间同步算子虽分配到n个物理核，但可能仅有n-m个核先被调度执行，而其余m个核因被其他流的核间同步算子抢占而尚未启动。先启动的n-m个核执行到核间同步时等待剩余m核完成，而剩余m核因被其他流的核间同步算子占用而无法释放，形成死锁。

【原文位置】「产品支持情况」全表；「功能说明」段；「函数原型」软/硬两个代码块；「表1」isAIVOnly 行；「表2」usedCores 行；「约束说明」第 1–6 条。

【它说了什么】SyncAll 有软/硬两套原型（硬同步不接 workspace 参数）；硬同步要求把 Kernel 类型设成 `KERNAL_TYPE_MIX_AIV_1_0` / `MIX_AIC_1_0`；文档明确写"软同步接口仅适用于纯 Vector 场景，且性能较低"，并给出 4 条死锁触发条件与 workspace ≥ 核数×32Bytes 的要求。

---

## 同步控制简介

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0179.html

【官方原文】

> 开发者可以使用同步控制接口来自行完成同步控制。需要注意的是，通常情况下，开发者基于TPipe编程范式进行编程时不需要关注同步，编程模型帮助开发者完成了同步控制；使用编程模型和范式是我们推荐的编程方式，自行同步控制可能会带来一定的编程复杂度，不建议开发者使用。

> #### 硬件流水类型
>
> **表1 指令流水类型和相关说明**
>
> | 流水类型 | 含义 |
> | :--- | :--- |
> | PIPE_S | 标量流水线，使用Tensor GetValue函数时为此流水 |
> | PIPE_V | 矢量计算流水及部分硬件架构下的L0C Buffer->UB数据搬运流水 |
> | PIPE_M | 矩阵计算流水 |
> | PIPE_MTE1 | L1 Buffer ->L0A Buffer、L1 Buffer->L0B Buffer数据搬运流水 |
> | PIPE_MTE2 | GM->L1 Buffer、GM->UB等数据搬运流水 |
> | PIPE_MTE3 | UB->GM等数据搬运流水 |
> | PIPE_FIX | L0C Buffer->GM、L0C Buffer ->L1等数据搬运流水 |

> #### 同步控制分类
>
> 对上述并行流水的同步控制分为两种：
>
> - 多流水同步：通过TQueSync的SetFlag/WaitFlag或者SetFlag/WaitFlag(ISASI)接口进行不同流水线间的同步控制。
>   - SetFlag：当前序指令的所有读写操作都完成之后，当前指令开始执行，并将硬件中的对应标志位设置为1。
>   - WaitFlag：当执行到该指令时，如果发现对应标志位为0，该队列的后续指令将一直被阻塞；如果发现对应标志位为1，则将对应标志位设置为0，同时后续指令开始执行。
> - 单流水同步：通过PipeBarrier(ISASI)完成同一流水线内的同步控制，用于在同一流水线内部约束执行顺序。其作用是，保证前序指令中所有数据的读写工作全部完成，后序指令才能执行。

> #### 什么时候需要开发者手动插入同步
>
> - Vector计算单元
>   - 单流水同步：PIPE_V由编译器自动完成同步插入，PIPE_MTE2/PIPE_MTE3在搬运地址有重叠的情况下需要开发者插入同步（具体示例请参考注意事项）。
>   - 多流水同步：PIPE_V、PIPE_MTE2、PIPE_MTE3、PIPE_S之间的多流水同步，都是双向的，如下图所示，黄色线条表示的同步由编译器自动完成同步插入，剩余的同步由Ascend C框架完成。例外情况：使用涉及标量计算的原子操作接口（如AtomicAdd）时，如果标量计算单元和搬运单元（MTE2/MTE3）在读写GM时存在数据依赖，开发者需要根据实际情况插入同步。详细内容参见具体的API说明。
> - Cube计算单元
>
>   Cube侧所有流水同步都由Ascend C框架完成，不需要算子开发者插入同步。
>
>   上文描述的编译器自动完成同步插入强依赖于LocalTensor间依赖关系，部分场景下需要开发者手动完成同步，具体的约束说明请参考《毕昇编译器》。

【原文位置】第 1 段；「硬件流水类型」表1；「同步控制分类」两条；「什么时候需要开发者手动插入同步」Vector/Cube 两节。

【它说了什么】PIPE_V 内的同步由编译器自动插入；PIPE_MTE2/PIPE_MTE3 在"搬运地址有重叠"时要开发者自己插同步；Cube 侧同步全由框架完成；PipeBarrier 是单流水同步，SetFlag/WaitFlag 是多流水同步。

---

## DataCopyPad（ISASI）

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html

【官方原文】

> #### 功能说明
>
> 该接口提供数据非对齐搬运的功能，其中从Global Memory搬运数据至Local Memory时，可以根据开发者的需要自行填充数据。

> #### 表1 不同产品型号对函数原型的支持度
>
> （原文以表格列出 GM→LM、LM→GM、LM→LM 三类通路、以及"通过 VECIN/VECOUT → GM → TSCM 中转"的 LM→LM 通路，各自支持的函数原型。此处只登记原文表格存在，不转抄合并后的结论。）

> blockLen * blockCount + leftPadding + rightPadding 满足32字节对齐，isPad为false，左右两侧填充的数据值会默认为随机值，否则为paddingValue

> dstStride的单位为DataBlock（32字节），目的操作数相邻数据块之间紧密排列，不会填充数据

> #### 约束说明
>
> leftPadding、rightPadding的字节数均不能超过32字节。

> #### 调用示例
>
> ```cpp
> AscendC::DataCopyExtParams copyParams{1, 20 * sizeof(half), 0, 0, 0};
> AscendC::DataCopyPadExtParams<half> padParams{true, 0, 2, 0};
> ```
>
> 结果示例：`[1 2 3 ... 20]`

【原文位置】「功能说明」段；「表1 不同产品型号对函数原型的支持度」；「参数说明」表 2 中 blockLen/blockCount/dstStride 三行的说明；「约束说明」第 1 条；「调用示例」代码块与结果示例。

【它说了什么】DataCopyPad 的用途是"数据非对齐搬运"，GM→LM 方向可以自行填充；文档明确 `dstStride` 单位是 32 字节 DataBlock，且"目的操作数相邻数据块之间紧密排列，不会填充数据"；左右 padding 各不得超过 32 字节；填充值默认随机，除非给出 paddingValue。

---

## 基础数据搬运（DataCopy）

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0103.html

【官方原文】

> #### 功能说明
>
> 提供基础的数据搬运能力，数据在传输过程中保持原始格式和内容不变，支持连续和非连续的数据搬运。

> #### 表2 参数说明（dst 行）
>
> LocalTensor位于C2时，起始地址要求64B对齐；LocalTensor位于C2PIPE2GM时，起始地址要求128B对齐；其他情况均要求32字节对齐。
>
> GlobalTensor的起始地址要求按照对应数据类型所占字节数对齐。

> #### 表2 参数说明（src 行）
>
> LocalTensor的起始地址要求32字节对齐。
>
> GlobalTensor的起始地址要求按照对应数据类型所占字节数对齐。

> #### 表2 参数说明（count 行）
>
> 参与搬运的元素个数。
>
> 说明：
>
> count \* sizeof(T)需要32字节对齐，若不对齐，搬运量将对32字节做向下取整。

> #### 表3 DataCopyParams结构体参数定义
>
> | 参数名称 | 含义 |
> | :--- | :--- |
> | blockCount | 待搬运的连续传输数据块个数。uint16_t类型，取值范围：blockCount∈[1, 4095]。 |
> | blockLen | 待搬运的每个连续传输数据块长度，单位为DataBlock（32字节）。uint16_t类型，取值范围：blockLen∈[1, 65535]。 |
> | srcGap | 源操作数相邻连续数据块的间隔（前面一个数据块的尾与后面数据块的头的间隔），单位为DataBlock（32字节）。uint16_t类型，srcGap不要超出该数据类型的取值范围。 |
> | dstGap | 目的操作数相邻连续数据块间的间隔（前面一个数据块的尾与后面数据块的头的间隔），单位为DataBlock（32字节）。uint16_t类型，dstGap不要超出该数据类型的取值范围。 |

> #### 约束说明
>
> - 如果需要执行多个DataCopy指令，且DataCopy的目的地址存在重叠，需要通过调用PipeBarrier(ISASI)来插入同步指令，保证多个DataCopy指令的串行化，防止出现异常数据。如下图左侧示意图，执行两个DataCopy指令，搬运的目的GM地址存在重叠，两条搬运指令之间需要通过调用PipeBarrier<PIPE_MTE3>()添加MTE3搬出流水的同步；如下图右侧示意图所示，搬运的目的地址Unified Buffer存在重叠，两条搬运指令之间需要调用PipeBarrier<PIPE_MTE2>()添加MTE2搬入流水的同步。

【原文位置】「功能说明」段；「表2 参数说明」dst/src/count 三行；「表3 DataCopyParams结构体参数定义」四行；「约束说明」第 1 条。

【它说了什么】`count` 版原型的搬运量按 32 字节向下取整；`DataCopyParams` 版的三个长度/间隔参数**全部以 32 字节 DataBlock 为单位**，`blockCount` 上限 4095、`blockLen` 上限 65535；目的地址重叠的多次 DataCopy 之间要按 GM/UB 分别插 `PipeBarrier<PIPE_MTE3>` / `<PIPE_MTE2>`。

---

## GetBlockNum

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0184.html

【官方原文】

> #### 功能说明
>
> 获取当前任务配置的核数，用于代码内部的多核逻辑控制等。

> #### 函数原型
>
> ```cpp
> __aicore__ inline int64_t GetBlockNum()
> ```

> #### 返回值说明
>
> 当前任务配置的核数。

> #### 约束说明
>
> 无。

> #### 调用示例
>
> ```cpp
> blockNum = AscendC::GetBlockNum(); // 获取核总数
> perBlockSize = srcDataSize / blockNum; // 每个核平分处理相同个数
> blockIdx = AscendC::GetBlockIdx(); // 获取当前工作的核ID
> ```

【原文位置】「功能说明」段；「函数原型」代码块；「返回值说明」段；「约束说明」段；「调用示例」代码块。

【它说了什么】GetBlockNum 返回"当前任务配置的核数"，返回类型 int64_t，约束说明写"无"；官方示例把 `srcDataSize / blockNum` 当作每核均分量的写法给出（示例用途）。

---

## GetBlockIdx

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0185.html

【官方原文】

> #### 功能说明
>
> 获取当前核的index，用于代码内部的多核逻辑控制及多核偏移量计算等。

> #### 返回值说明
>
> - GetBlockIdx返回当前核的索引，index的范围为\[0, numBlocks)。numBlocks由用户使用<<<>>>调用时配置，numBlocks数量可以通过GetBlockNum获取。
> - 同时启动AIC和AIV的场景，在AIV、AIC上调用GetBlockIdx的取值范围不同：
>   - 当AIC和AIV比例为1:2时，AIC上取值范围为\[0, numBlocks)，AIV上取值范围为\[0, 2 \* numBlocks)；
>   - 当AIC和AIV比例为1:1时，AIC上取值范围为\[0, numBlocks)，AIV上取值范围为\[0, numBlocks)。
>   - 分离模式下，可以通过GetTaskRatio获取AI Core上AIC与AIV的比例。

> #### 约束说明
>
> GetBlockIdx为一个系统内置函数，返回当前核的index。

【原文位置】「功能说明」段；「返回值说明」第 1–2 条（含两个子条）；「约束说明」段。

【它说了什么】GetBlockIdx 的取值区间是 `[0, numBlocks)`，而"同时启动 AIC 和 AIV"时 AIV 上的区间会变成 `[0, 2 * numBlocks)`（1:2 比例）；这段是文档里**唯一**直接写 AIC:AIV 索引区间关系的地方，本页没有提到 `blockDim` 与物理核数的换算。

---

## 逐条回复 lead 的五个查证点（2026-11-25）

> 本节只做两件事：把原文指到具体页面具体段落；指不到的就写"文档未涉及"。全程不推算。

### ① 《设置Kernel类型》「约束说明」的完整上下文（workspace 那条）

该页「约束说明」共 **6 个顶层条目**（第 1 条带 4 个子条），已在本文件《设置Kernel类型》一节逐字抄录。逐字再贴关键三条：

> - 没有设置全局默认kernel type的情况下，如果开发者只为其中的某几个tiling key设置kernel type，即部分tiling key没有设置kernel type，会导致算子kernel编译报错。

> - 当设置具体的kernel task type时，用户的算子实现需要与kernel type相匹配。比如用户设置kernel type为KERNEL_TYPE_MIX_AIC_1_2，则算子内部实现应与核配比AIC:AIV为1:2相对应；若用户设置kernel type为KERNEL_TYPE_AIC_ONLY， 则算子内部实现应该为纯cube逻辑，不应该存在vector部分的逻辑。其他的kernel type类似。

> - **当纯cube或者纯vec算子强制设定kernel type为MIX类型时，workspace的大小不能设置为0，需要设置一个大于0的值（比如16、32等）。**

**是禁止还是建议？（只陈述页面上有什么）**

- 措辞是"不能设置为0"，且给了替换动作"需要设置一个大于0的值（比如16、32等）" ⇒ 属于**约束条目**（该区块标题就是"约束说明"），不是"建议/推荐"。
- 同一「约束说明」区块里，**唯一**明确写了后果的是第 3 条（"会导致算子kernel编译报错"）；workspace 这一条**没有**写任何后果——没有报错、没有"结果不可预期"、没有错误码。同页全文也没有出现错误码。
- 该页没有"违反本条会怎样"的说明 ⇒ 就"后果"而言：**文档未涉及**（不可据本页断定会报错，也不可断定只是浪费）。

【原文位置】`atlasascendc_api_07_0218.html` →「约束说明」第 3、4、5 条（顶层第 3/4/5 个 bullet）。

### ② `blockDim` / `numBlocks` 与核数的关系

- 表2（`表2 kernel type取值说明`）共 **10 行**，已在本文件《设置Kernel类型》一节**逐行逐字**抄录，含每行的"numBlocks 为 10 ⇒ 启动 N 个什么核"。其中带"**（带有硬同步）**"字样的是 `KERNEL_TYPE_MIX_AIV_1_0` 与 `KERNEL_TYPE_MIX_AIC_1_0` 两行；原文条件从句是"使用了多核控制相关指令时"。
- 该页**没有**出现 `blockDim` 这个词（表2 的举例一律用"用户在host侧设置numBlocks"）⇒ "blockDim 与 numBlocks 如何换算"在本页**文档未涉及**。
- 与"索引区间"有关的原文只在《GetBlockIdx》：`当AIC和AIV比例为1:2时，AIC上取值范围为[0, numBlocks)，AIV上取值范围为[0, 2 * numBlocks)`；`当AIC和AIV比例为1:1时…[0, numBlocks)`。
- 该页「产品支持情况」表里，`Atlas 200I/500 A2 推理产品` 与 `Atlas 训练系列产品` 对《设置Kernel类型》标的是 **x**；`Atlas A2 训练系列产品/Atlas A2 推理系列产品` 标 **√**，且其「kernel type取值约束」子条列出 A2 支持 `AIV_ONLY / AIC_ONLY / MIX_AIV_1_0 / MIX_AIC_1_0 / MIX_AIC_1_1 / MIX_AIC_1_2` 六个取值。
- **《头尾开销优化》整页抓不到正文**（状态见 ⑤）⇒ 「头开销随使用的核数增加而增加」「同地址访问冲突」这两句**本文件没有任何可点开的原文出处**，不得当作官方原文引用。此项目前只能标 `[UNVERIFIED-无出处]`。

### ③ 标量读回（V→S）的成本与正确用法

可点开的原文只有以下四条事实，**没有任何一条给出代价或推荐写法**：

> **PIPE_S** | 标量流水线，使用Tensor GetValue函数时为此流水

（出处：`atlasascendc_api_07_0179.html`《同步控制简介》表1 指令流水类型和相关说明）

> enum class HardEvent : uint8_t {
>     // 名称（源流水\_目标流水），例如MTE2\_V，代表PIPE\_MTE2为源流水，PIPE\_V为目标流水。标识从PIPE\_MTE2到PIPE\_V的同步，PIPE\_V等待PIPE\_MTE2。
>     …
>     S\_V
>     V\_S
>     S\_MTE2
>     MTE2\_S
>     …

（出处：`atlasascendc_api_07_0270.html`《SetFlag/WaitFlag(ISASI)》同步类型说明代码块；`S_V`、`V_S`、`S_MTE2`、`MTE2_S`、`S_MTE3`、`MTE3_S`、`FIX_S`、`M_S` 等标量相关事件均在枚举内）

> 如DataCopy需要等待SetValue执行完成后才能执行，需要插入PIPE\_S到PIPE\_MTE3的同步。
>
> ```cpp
> dstLocal.SetValue(0, 0);
> int32_t eventIDSToMTE3 = static_cast<int32_t>(GetTPipePtr()->FetchEventID(AscendC::HardEvent::S_MTE3));
> AscendC::SetFlag<AscendC::HardEvent::S_MTE3>(eventIDSToMTE3);
> AscendC::WaitFlag<AscendC::HardEvent::S_MTE3>(eventIDSToMTE3);
> AscendC::DataCopy(dstGlobal, dstLocal, dataSize);
> ```

（出处：同上页「调用示例」）

> - SetFlag/WaitFlag必须成对出现。
> - 在基于TPipe和TQue编程场景中，禁止用户在使用SetFlag和WaitFlag时自行指定eventID，容易与框架同步事件冲突，导致卡死问题。
> - 在静态Tensor编程场景中，事件的类型和事件ID由开发者自行管理，但需要注意事件ID不能使用6和7（可能与内部使用的事件ID出现冲突，进而出现未定义行为）。

（出处：同上页「约束说明」三条）

**明确"文档未涉及"的部分**：910beta3 API 参考内**没有**任何一句写"标量读取向量结果会造成流水停顿""GetValue 需要等待 PIPE_V""每查询一次 V→S 有固定开销""应整批取回计数"这一类口径，也**没有**把 `rsvdCnt` 换掉的推荐写法。

**官方一定范围内的替代接口（只列名字，不推论性能）**：`atlasascendc_api_07_0075.html`《归约计算》章节目录里有 `ReduceMax / ReduceMin / ReduceSum / WholeReduceMax / WholeReduceMin / WholeReduceSum / BlockReduceMax / BlockReduceMin / BlockReduceSum / PairReduceSum / RepeatReduceSum / GetReduceRepeatSumSpr(ISASI) / GetReduceRepeatMaxMinSpr(ISASI)`。文档**没有**说明它们可以替代 `GatherMask` 的 `rsvdCnt`。

### ④ `GatherMask` 的完整签名族 / `Gather` / `Gatherb`

`atlasascendc_api_07_0071.html`《GatherMask》「函数原型」**只有两条**，两条都以 `uint64_t& rsvdCnt` 结尾：

> ```cpp
> // 用户自定义模式
> template <typename T, typename U, GatherMaskMode mode = defaultGatherMaskMode>
> __aicore__ inline void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const LocalTensor<U>& src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt)
> ```

> ```cpp
> // 内置固定模式
> template <typename T, GatherMaskMode mode = defaultGatherMaskMode>
> __aicore__ inline void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const uint8_t src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt)
> ```

⇒ **不存在"不以标量 `rsvdCnt` 输出结果"的形态**；两种原型的差别只在 `src1Pattern` 是 `LocalTensor<U>`（自定义）还是 `uint8_t`（内置固定模式）。

`atlasascendc_api_07_0234.html`《Gatherb(ISASI)》参数表逐字：

> | 参数名称 | 输入/输出 | 含义 |
> | :--- | :--- | :--- |
> | dst | 输出 | 目的操作数。类型为LocalTensor，支持的TPosition为VECIN/VECCALC/VECOUT。LocalTensor的起始地址需要32字节对齐。 |
> | src | 输入 | 源操作数。类型为LocalTensor，支持的TPosition为VECIN/VECCALC/VECOUT。LocalTensor的起始地址需要32字节对齐。源操作数的数据类型需要与目的操作数保持一致。 |
> | offset | 输入 | 每个datablock在源操作数中对应的地址偏移。类型为LocalTensor，支持的TPosition为VECIN/VECCALC/VECOUT。LocalTensor的起始地址需要32字节对齐。该偏移量是相对于src的基地址而言的。每个元素值要大于等于0，单位为字节；且需要保证偏移后的地址满足32字节对齐。 |
> | repeatTime | 输入 | 重复迭代次数，每次迭代完成8个datablock的数据收集，数据范围：repeatTime∈（0,255\]。 |
> | repeatParams | 输入 | 用于控制指令迭代的相关参数。类型为GatherRepeatParams…其中dstBlkStride、dstRepStride支持用户配置… |

> #### 功能说明
>
> 给定一个输入的张量和一个地址偏移张量，本接口根据偏移地址按照DataBlock的粒度将输入张量收集到结果张量中。

> #### 约束说明
>
> 无

> | 参数名称 | 含义 |
> | :--- | :--- |
> | dstBlkStride | 单次迭代内，矢量目的操作数不同datablock间的地址步长。 |
> | dstRepStride | 相邻迭代间，矢量目的操作数相同datablock间的地址步长。 |
> | blockNumber | 预留参数。为后续的功能做保留，开发者暂时无需关注，使用默认值即可。 |
> | src0BlkStride / src1BlkStride / src0RepStride / src1RepStride / repeatStrideMode / strideSizeMode | （原文该 6 行"含义"列为空） |

【原文位置】`07_0234`：「功能说明」「函数原型」「表1 模板参数说明」（A2 只支持 `uint16_t/uint32_t`）「表2 参数说明」「表3 GatherRepeatParams结构体参数说明」「约束说明」「调用示例」。

【它说了什么】Gatherb 按 **DataBlock（32 字节）粒度**聚合，offset 是**字节**偏移且必须 32 字节对齐，`repeatTime` 每次迭代收 8 个 datablock；可配的只有目的侧的 `dstBlkStride`/`dstRepStride`；（原文示例的 offset 是递减序列 `[224 192 160 128 96 64 32 0]`）。A2 上模板参数 T 只支持 `uint16_t/uint32_t`。

`Gather` 见本文件《Gather》一节（`atlasascendc_api_07_0092.html`）：三种原型，只有 `dstRepStride`，没有 `srcRepStride`。

### ⑤ "一次调用的固定开销由什么决定"

- 910beta3 API 参考里唯一相关的一句（定性、无数字）：

> 用于用户自定义设置kernel类型，控制算子执行时只启动该类型的核，避免启动不需要工作的核，缩短核启动开销。

（出处：`atlasascendc_api_07_0218.html`「功能说明」）

- 其余全部**文档未涉及**：《设置Kernel类型》全页没有 cycle / µs / ns 任何数字；也没有把启动开销归因到"task type / 核数 / tiling 结构 / workspace malloc"任一项的量化说明。
- 《头尾开销优化》**抓不到正文**，实测记录（可复核）：
  - `https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910beta3/programug/Ascendcopdevg/docs/guide/编程指南/性能优化/头尾开销优化.md` → **HTTP 200，正文 0 字**。
  - 对照：同前缀下一条**故意编造**的路径（非真实页）同样返回 **HTTP 200、0 字** ⇒ 该前缀是客户端渲染空壳，**状态码无法区分页面是否存在**，因此"页面存在但抓不到"与"页面不存在"都只是 HTTP 200。不能据此声称该页有/没有某段文字。
  - `https://www.hiascend.com/doc_center/source/.../programug/...md` 直链 → S3 `AccessDenied`。
  - `https://r.jina.ai/` 渲染该 SPA → **工具超时 30 s，无内容**。
  - asc.gitcode.com 的《性能调优》（master 开发版）→ 只有 msopprof / simulator 采集字段说明，**无**启动开销量化。
- 硬件参数（AIV 核数 / 每核向量宽度 / UB 容量 / GM 带宽）：本批 API 页**逐页都没有**，每页只有"产品支持情况"√/x 表 ⇒ **文档未涉及**（就本批页面而言）。

---

## Arange 专章

> 本节回答 lead 2026-11-25 的 7 个问题。来源版本：**CANN Community Edition 910beta3**。
> **首要结论：`Arange` 在官方 API 参考里真实存在，不是笔误。** 目录位置 = `高阶API` → `索引计算`。
> 目录页逐字：`Arange`（`atlasascendc_api_07_0856.html`）与 `GetArangeMaxMinTmpSize`（`atlasascendc_api_07_0857.html`），
> 父主题 = `高阶API`（`atlasascendc_api_07_0489.html`）；`高阶API` 页的条目列表里 `索引计算` 指向 `atlasascendc_api_07_0855.html`。

### 1. 完整函数原型（该页只列了 1 条，无重载）

URL: https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html

【官方原文】

> ```cpp
> template <typename T>
> __aicore__ inline void Arange(const LocalTensor<T>& dst, const T firstValue, const T diffValue, const int32_t count)
> ```

【原文位置】「函数原型」代码块（全页**仅此一条**，无"通过 sharedTmpBuffer 传入"之类的第二形态）。

【它说了什么】返回类型 `void`；1 个模板参数 `T`；参数顺序是 `dst, firstValue, diffValue, count`；`firstValue`/`diffValue` 的类型都是 `T` 本身（不是 float），`count` 是 `int32_t`。

【对我们的含义】要造 `int32_t` 表必须写 `Arange<int32_t>(...)`，且首值与步长都必须先**以 `T` 类型**给出（示例里用的是 `static_cast<T>(firstValue_)`）。

### 2. 能不能直接生成 `int32_t` 的表？—— 能，官方类型表里逐字有 `int32_t`

【官方原文】（「约束说明」→「支持的数据类型」子条）

> - 支持的数据类型
>
>   Atlas 350 加速卡，支持的数据类型为：int16\_t、half、int32\_t、float、int64\_t。
>
>   Atlas A3 训练系列产品 / Atlas A3 推理系列产品 ，支持的数据类型为：int16\_t、half、int32\_t、float。
>
>   Atlas A2 训练系列产品 / Atlas A2 推理系列产品 ，支持的数据类型为：int16\_t、half、int32\_t、float。
>
>   Atlas 推理系列产品 AI Core，支持的数据类型为：int16\_t、half、int32\_t、float。

【原文位置】「约束说明」第 2 条（顶层）下的 4 个子条。

【它说了什么】A2 / A3 / Atlas 推理系列 AI Core 都支持 `int16_t、half、int32_t、float` 四种；只有 Atlas 350 多一个 `int64_t`。**`uint32_t` / `uint16_t` / `bfloat16_t` 不在任何一条列表里。**

【对我们的含义】就"类型是否被支持"这一项而言，**不需要配一次 `Cast`**；`int32_t` 是官方明写的受支持类型。但注意：这是**文档声明**，本页没有任何 `int32_t` 实例化的真机用例（见第 6 条），我们自己的四次 RE 也只证明"别的四个接口在本内核里不行"。

### 3. `firstValue` / `diffValue` / `count` 的语义与单位

【官方原文】（「表2 接口参数说明」）

> | 参数名 | 输入/输出 | 描述 |
> | :--- | :--- | :--- |
> | dst | 输出 | 目的操作数。dst的大小应大于等于count \* sizeof(T)。类型为LocalTensor，支持的TPosition为VECIN/VECCALC/VECOUT。 |
> | firstValue | 输入 | 等差数列的首个元素值。 |
> | diffValue | 输入 | 等差数列元素之间的差值，应大于等于0。 |
> | count | 输入 | 等差数列的长度。count>0。 |

【原文位置】「表2 接口参数说明」四行。

【它说了什么】三者的定义分别是"首个元素值 / 元素之间的差值 / 长度"，全部以**元素**计（页面没有出现"字节"字样）；`diffValue` 原文限定"**应大于等于0**"，`count` 原文限定"**>0**"。

【对我们的含义】① 页面**没有**"步长必须是整数"或"必须是 2 的幂"这类约束——「约束说明」全页只有两条（ND 格式、类型列表），见下条；② **`diffValue` 必须 ≥0 是一条硬性文字约束**，负步长（递减数列）在这页上只有 `Gatherb` 示例那种递减 offset，`Arange` 页面**没有**递减用例。

### 4. 对齐与长度约束 —— 页面只写了 ND 格式与 dst 容量

【官方原文】

> #### 约束说明
>
> - 当前仅支持ND格式的输入，不支持其他格式。

【原文位置】「约束说明」第 1 条（顶层；第 2 条即上文"支持的数据类型"）。

【它说了什么】全页「约束说明」**只有这两条**。关于对齐与上限，页面**没有**任何文字：`count` 是否必须 32 B 倍数 → **文档未涉及**；目的 UB 地址是否必须 32 B 对齐 → **文档未涉及**；最大长度上限 → **文档未涉及**（对照：`Gatherb` 页明写 `repeatTime∈（0,255]`、`offset` 页明写"需要保证偏移后的地址满足32字节对齐"，本页没有对应句子）。唯一与容量有关的是表2 的 `dst的大小应大于等于count * sizeof(T)`。

### 5. 属于哪一层 API / 头文件 / 前置条件

- **层级（有原文）**：`高阶API` → `索引计算` → `Arange`；页面末尾「父主题：索引计算」（`atlasascendc_api_07_0855.html`），该页「父主题：高阶API」（`atlasascendc_api_07_0489.html`）。
- **头文件**：本页**没有**"头文件"章节、也没有 `#include` 字样 → **文档未涉及**。
- **前置条件**：本页**没有**"必须在 TPipe 初始化之后"之类的话 → **文档未涉及**。可用间接原文看"要不要临时空间"：

> #### 功能说明
>
> 用于获取Arange Tiling参数：Arange接口能完成计算所需最大临时空间大小max和最小临时空间大小min。
>
> 由于Arange接口内部不需要用到临时空间，max和min均返回0。

（出处：`atlasascendc_api_07_0857.html`「功能说明」，即《GetArangeMaxMinTmpSize》）

> ![note] GetArithProgressionMaxMinTmpSize接口废弃，并将在后续版本移除，请不要使用该接口。请使用GetArangeMaxMinTmpSize接口。

（出处：同上页「函数原型」上方的 NOTE 图标文字；注意原文说的是**这个 TmpSize 接口**废弃，措辞未直接说 `ArithProgression` 计算接口本身废弃 —— 我不做延伸。）

【它说了什么】Arange 内部不需要临时空间，max/min 都返回 0；旧的 `GetArithProgressionMaxMinTmpSize` 被标注废弃并指向 `GetArangeMaxMinTmpSize`。

### 6. 官方示例代码（原文照抄）与"有没有 int32 成功用例"

【官方原文】（「调用示例」）

> ```cpp
> // dst：输出Tensor
> // firstValue_：等差数列首个元素值
> // diffValue_：等差数列的公差
> // count_：等差数列的长度
> AscendC::Arange<T>(dst, static_cast<T>(firstValue_), static_cast<T>(diffValue_), count_);
> ```

> 完整样例请参考[Arange样例](https://gitcode.com/cann/asc-devkit/tree/9.1.0-beta.3/examples/01_simd_cpp_api/03_libraries/06_index/arange)。

【原文位置】「调用示例」代码块与紧随其后的一行外链。

【它说了什么】页面给出的示例是**模板形式**（`Arange<T>`），没有把 `T` 实例化成 `int32_t`。

【诚实标注】**我没有打开上面那个 gitcode 外部样例**（该页只给目录链接，未内嵌源码）⇒ 我**不能**声称"官方有 `int32_t` 目的 tensor 的成功用例"。目前"支持 int32"的唯一依据是第 2 条的类型列表，属于**文档声明**。

### 7. `Pad` / `Broadcast` 能不能表达"等差递增数列" —— 不能

- `Pad`：功能说明只说"对height \* width的二维Tensor在width方向上pad到32B对齐…最后两列冗余数据可以被填充成设定的值"（`atlasascendc_api_07_0856` 同级的 `atlasascendc_api_07_0849.html`）⇒ 填的是**一个常量**，不能产生逐元素不同的等差数列。
- `Broadcast`：功能说明「将输入按照输出shape进行广播」，示例 `(2,1)` → `(2,16)` 输出是**同一列复制 16 份**（`atlasascendc_api_07_0853.html`）⇒ 值是重复的，不能产生等差。

### 8. ⚠️ 与我们四次 RE 直接相关的一条原文：`Arange` 自己内部就是 `SetValue` + `Adds`

【官方原文】

> #### 实现原理
>
> 以float类型，ND格式，firstValue和diffValue输入Scalar为例，描述Arange高阶API内部算法框图，如下图所示。
>
> 计算过程分为如下几步，均在Vector上进行：
>
> 1. 等差数列长度8以内步骤：按照firstValue和diffValue的值，使用SetValue实现等差数列扩充，扩充长度最大为8，如果等差数列长度小于8，算法结束；
> 2. 等差数列长度8至64的步骤：对第一步中的等差数列结果使用Adds进行扩充，最大循环7次扩充至64，如果等差数列长度小于64，算法结束；
> 3. 等差数列长度64以上的步骤：对第二步中的等差数列结果使用Adds进行扩充，不断循环直至达到等差数列长度为止。

【原文位置】「实现原理」段与其中的编号 1–3 步。

【它说了什么】文档自己说明：前 8 个元素**用 `SetValue` 逐个写**，之后用 `Adds` 反复**翻倍**扩到 64，再继续 `Adds` 循环到目标长度。全程在 Vector 上。

【对我们的含义】（只陈述事实，不推算收益）它**不是**一条"绕过 SetValue"的路，而是把"8 次 `SetValue` + 若干次 `Adds`"包成一个高阶 API。若要评估它是否比我们现在的 224 次标量 `SetValue` 便宜，**必须有真机读数**；文档只给了算法结构，没给任何时间/周期数字 ⇒ **收益文档未涉及**。另需注意它内部用到 `Adds`（`int32_t` 的向量加减在本内核里是 v365/v640 的 RE 现场），这一点是"风险是否相同"的关键未知项，**没有文档可依据**。

---

`ARANGE-VERDICT: 可用 | 官方 A2/A3「支持的数据类型」逐字含 int32_t，原型仅一条且 dst 只需 count*sizeof(T)；但同页「实现原理」写明内部仍是 SetValue 填前 8 个再用 Adds 翻倍 | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html`

<!-- APPEND-HERE -->
