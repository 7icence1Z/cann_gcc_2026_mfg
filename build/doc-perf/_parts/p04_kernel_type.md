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
