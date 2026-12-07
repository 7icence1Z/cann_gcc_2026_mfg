# Ascend 950 RMSNorm 七种算子编程语言横向对比报告

> 评测对象：Triton-Ascend、Ascend C Basic、Ascend C Tensor API、CANNBot-DSL、CATLASS C++、CATLASS DSL、PyPTO。<br>
> PyPTO 同时展示 Tensor 标准交付和 Pro 性能对照，因此共有 7 个语言家族、8 个实现点。<br>
> 设备：Ascend950PR_9589｜CANN 9.2.0｜BuiltIn 基线：`torch_npu.npu_rms_norm`<br>
> 数据冻结：2026-09-30 仓库快照。

## 0. 执行摘要

本报告回答的不是单一的“谁最快”，而是：面对不同交付目标，应该选择哪一种算子框架，以及性能、代码规模和抽象完整性之间发生了什么交换。

| 语言/路径 | 实现类型 | LOC | 开发耗时 | V5 % | V4 % | 精度 | 实现代表性 |
|---|---|---:|---:|---:|---:|---|---:|
| Triton-Ascend | Native | 120 | 6.5h | **97.14** | 90.70 | 6/6 | **10.0** |
| Ascend C Basic | Native Low-level | 789 | 12h | **101.02** | 117.97 | 16/16 | **9.8** |
| Ascend C Tensor API | Official Interop | 852 | 12h | **101.84** | **129.95** | 16/16 | **8.2** |
| CANNBot-DSL | Native Low-level | 652 | 12.4h | **95.33** | 77.84 | 16/16 | **9.8** |
| CATLASS C++ | Hybrid Hot Path | 1053 | 14h | **101.57** | 124.72 | 16/16 + N=100000 | **4.1** |
| CATLASS DSL | Native | 2039 | 5h | 80.53 | 64.55 | 16/16 | **9.7** |
| PyPTO Tensor | Native | 195 | 10.5h（净6.5h） | 22.60 | 32.90 | 16/16 | **10.0** |
| PyPTO Pro | Native Low-level | 902 | 包含于 PyPTO 总投入 | ≈52 | — | 16/16 | **9.8** |

四条核心发现：

1. **Triton-Ascend 处在效率前沿。** 120 行即达到 BuiltIn 的 97.14%，是快速原型和一般工程交付中最均衡的选择。
2. **Ascend C Basic 和 Tensor API 用更多显式硬件管理换取性能上限。** 两者 V5 均超过 BuiltIn，Tensor API 在 decode 场景达到 129.95%。
3. **高性能数字必须与热路径归属同时阅读。** CATLASS C++ 的 101.57% 来自直接使用 `AscendC::Reg` 的 Hybrid 路径，纯 CATLASS memory-vector 路径约为 1.2%。
4. **PyPTO 清晰展示了抽象成本。** Tensor 版只有 195 行并一次通过 16/16 精度，但 3-launch MPMD 结构使 V5 仅为 22.6%；Pro 提升至约 52% 时，代码也增加到 902 行并显式管理 SPMD、UB 和寄存器。

按目标给出的选型建议：

| 使用目标 | 首选 | 需要接受的代价 |
|---|---|---|
| 最短代码快速达到可用性能 | Triton-Ascend | decode 性能余量低于 C++ 路径 |
| RMSNorm 极限性能 | Ascend C Tensor API / Basic | 代码规模和静默错误排查成本上升 |
| Python 中直接控制寄存器 | CANNBot-DSL | 依赖 raw VF 专家路径，文档和可观测性仍需完善 |
| 高层表达与自动泛化 | PyPTO Tensor | 当前 MPMD 派发结构的性能成本明显 |
| PyPTO 产品栈性能探索 | PyPTO Pro | 抽象层下降，维护成本接近低层 kernel 编程 |
| CATLASS Vector 算子评估 | 纯路径与 Hybrid 同时报告 | 单独引用 101.57% 会误判目标抽象的能力 |

## 1. 评测对象与可比性

### 1.1 比较的是不同抽象层，不只是语法

| 抽象层 | 实现 | 开发者主要责任 |
|---|---|---|
| 高层 Tensor/图表达 | PyPTO Tensor | Tile 计算图、shape 和算子组合 |
| Python kernel DSL | Triton-Ascend、CATLASS DSL | kernel 算法、tile/坐标和调度参数 |
| 低层 DSL / SPMD | CANNBot raw VF、PyPTO Pro | 显式 VF、UB 预算、grid 和行分派 |
| C++ Tensor/模板抽象 | Ascend C Tensor API、CATLASS C++ | Layout、Tile/Block/Kernel 结构及底层互操作 |
| 寄存器与硬件控制 | Ascend C Basic、AscendC Reg | GM/UB 搬运、流水、同步和寄存器算子 |

因此，报告同时展示结果、工程成本和抽象覆盖度，不用一个总分把三者压缩成唯一排名。

### 1.2 本报告能回答什么

RMSNorm 的核心步骤是逐元素平方、行归约、`rsqrt`、广播缩放和 GM↔UB 搬运。本报告可用于评价：

- Vector/Reduce 表达能力；
- GM↔UB 搬运、对齐和尾块处理；
- 多核调度、同步和流水化；
- 调试可观测性和性能调优闭环；
- 设备热路径是否真正由目标语言/API 完成。

RMSNorm 不使用 Cube/Matrix 主计算，所以这些结果**不能外推到 GEMM、卷积或 Attention 能力**。未使用 Matrix API 记为“不适用”，不扣分。

### 1.3 统一口径

- **V5 主用例**：`(8192,4096) bf16`。
- **V4 decode**：`(1,22528) bf16`。
- **性能**：实现/BuiltIn 同窗配对，多组比值取中位数；PyPTO 因 `msprof` 不可见 kernel，使用 `torch_npu.profiler` 同窗配对，不跨工具混用绝对时长。
- **精度**：CPU fp32 golden；除 Triton 初轮冻结为 6 个基础用例外，其余实现覆盖 V1–V6 + S1–S10。
- **LOC**：核心交付文件物理行数，包含注释、空行和许可证；不包含测试、golden、报告和生成物。
- **主要调优阶段**：必须同时具备瓶颈假设、实现改动、测量证据和保留/证伪/回退结论；不等同于试跑次数或 Git 提交数。

## 2. 结果差异：性能、规模与泛化

![性能总览](01_performance_overview.png)

V5 上有四个原生/官方互操实现达到 95% 目标：Triton-Ascend、Ascend C Basic、Ascend C Tensor API 和 CANNBot-DSL；CATLASS C++ 的最终值也超过 BuiltIn，但必须按 Hybrid 结果解读。C++ 路径在 V4 decode 上的优势更明显。

![开发规模与性能](02_efficiency_map.png)

开发规模与性能并不呈简单线性关系：

- PyPTO Tensor 只有 195 行，但性能主要受 3-launch MPMD 结构限制。
- CATLASS C++ 最终点性能很高，但核心计算已进入 AscendC Reg 热路径。
- CATLASS DSL 在 5 小时内完成实现和调优闭环，但为多条特化路径付出了 2039 行的维护规模。

## 3. 代码构成：框架为开发者承担了什么

![核心交付代码构成](06_code_composition.png)

代码构成按每行的主要责任唯一归类：

| 类别 | 内容 | 它反映的框架能力 |
|---|---|---|
| 核心计算 | 平方、归约、`rsqrt`、归一化与 scale | RMSNorm 数学表达是否直接 |
| 数据搬运 | load/store、GM/UB copy、view/assemble | 存储层次是否由框架托管 |
| 调度与存储管理 | block/grid、流水、同步、UB/寄存器配置 | 开发者承担的硬件管理成本 |
| 泛化与边界处理 | dtype、shape、mask、对齐、尾块与特化分派 | 动态性和泛化性的源码代价 |
| Host 与派发 | 输入校验、内存申请、kernel 选择和 launch | 集成和运行时封装成本 |
| 结构与说明 | 注释、空行、声明、模板/类结构和语法骨架 | 物理 LOC 中不直接表达运算责任的部分 |

为避免“注释多就显得算法少”，右图在计算责任占比时排除了“结构与说明”。关键衍生指标如下：

| 实现 | 物理 LOC | 可识别责任行 | 核心计算 | 搬运+调度/存储 | 泛化/边界 | Host/派发 |
|---|---:|---:|---:|---:|---:|---:|
| Triton-Ascend | 120 | 50 | 6.0% | 30.0% | 8.0% | 56.0% |
| Ascend C Basic | 789 | 269 | 10.8% | 50.9% | 2.2% | 36.1% |
| Ascend C Tensor API | 852 | 230 | 9.1% | 36.1% | 8.3% | 46.5% |
| CANNBot-DSL | 652 | 246 | 48.0% | 19.5% | 16.3% | 16.3% |
| CATLASS C++ Hybrid | 1053 | 279 | 8.2% | 44.8% | 5.0% | 41.9% |
| CATLASS DSL | 2039 | 799 | 7.0% | **74.2%** | 9.8% | 9.0% |
| PyPTO Tensor | 195 | 85 | 23.5% | 20.0% | **23.5%** | 32.9% |
| PyPTO Pro | 902 | 516 | **47.1%** | 14.9% | **28.7%** | 9.3% |

这些占比提供了三个源码层结论：

1. **CATLASS DSL 的主要代码成本是搬运、调度和存储管理。** 这与性能调优中“行常驻+双缓冲提升显著，最终受 DMA 通路限制”的证据一致。
2. **PyPTO Tensor 把硬件管理压缩在很小的总代码中，但为动态 shape、dtype 和大 N 路径保留了明显的泛化逻辑。** 它的问题不是源码写得不够低层，而是当前生成的任务图结构。
3. **PyPTO Pro 和 CANNBot raw VF 中核心计算的显式代码占比明显增加。** 这说明抽象下降后，框架将更多寄存器级运算和特化责任交还给了开发者。

本分析是**源码维护负担**，不是编译后指令占比或运行时耗时占比。单行只按主责任归类，结果可通过 [code_composition.json](code_composition.json) 回溯至文件和行号，规则由 [analyze_code_composition.py](analyze_code_composition.py) 固化。

## 4. 性能差异为什么产生

### 4.1 数据路径与热路径归属

| 实现 | GM↔UB/输入路径 | 归约与缩放 | 调度特征 | 性能含义 |
|---|---|---|---|---|
| Triton-Ascend | `tl.load/store` 整块搬运 | `tl.sum` + fp32 计算 | R=2 拼行，主/大 N 双路径 | 编译器承担大部分硬件细节 |
| Ascend C Basic | TPipe/TQue + DataCopy | `AscendC::Reg` | 显式双缓冲、事件和分核 | 直接控制换取极限性能 |
| Tensor API | Tensor copy | experimental register + `asc_reduce_sum/asc_exp` | 软件流水与 C API 同步 | Tensor 表达为主，归约能力缺口需互操作 |
| CANNBot-DSL | DSL tile 与 GM/UB 操作 | raw VF | 行对交错与坐标显式控制 | Python 外形，热路径已属专家级控制 |
| CATLASS C++ | CATLASS 四层结构 + AscendC DataCopy | `AscendC::Reg` | Tile/Block/Kernel/Device 组织 | 框架可承载算子，但最终性能不代表纯 CATLASS Vector 抽象 |
| CATLASS DSL | TLA tensor/layout | DSL vector 计算 | 多特化路径、行常驻、双缓冲 | 主提升来自搬运结构，最终受 DMA 能力限制 |
| PyPTO Tensor | Tile view/assemble | Tensor 算子图 | 3-launch MPMD | 设备任务非空转，主差距来自多 launch 任务图与派发 |
| PyPTO Pro | 显式 tile/UB 地址 | vector function | SPMD grid、行交错、寄存器常驻 | 通过降低抽象层提升产品栈性能上限 |

### 4.2 调优路径是机制证据

![主要调优阶段](03_tuning_paths.png)

| 实现 | 主要优化链 | 对性能机制的证明 |
|---|---|---|
| Triton | 42.68% → 78.9% → 97.14% | `num_warps` 和搬运粒度比算术微调更关键 |
| Basic | 83.87% → 约97% → 101.02% | memory-vector 的 scalar 开销需用 Reg API 解决 |
| Tensor API | 48.31% → 91.89% → 96.6% → 101.84% | 软件流水解决串行，bf16 pass2 融合继续减少指令 |
| CANNBot | 86.49% → 83.71% → 74.00% → 86.62% → 95.33% | v2/v3 证伪了“归约指令是主瓶颈”，行间复用才是关键 |
| CATLASS C++ | 约1.2% → 101.57% | 这是热路径切换，不是常规参数优化 |
| CATLASS DSL | 6.3% → 42.9% → 42.9% → 77.0% → 80.53% | 行常驻和双缓冲提供主收益，最终受 DSL DMA 通路限制 |
| PyPTO Tensor | 22.6% → 25.1% → 25.1% | K 配置小幅有效；native16 无性能收益且有语义偏差，因此不交付 |
| PyPTO Pro | 约29% → 31% → 45% → 约52% | VF 寄存器计算显著优于 Tile/UB 往返，最终卡在 bf16 通路 |

图中保留 CANNBot v2/v3 和 PyPTO native16 这类负结果，因为“为什么回退”本身就是评价框架可调优性的证据。

## 5. 实现代表性：最终是谁完成了热路径

| 类型 | 判定 | 处理原则 |
|---|---|---|
| Native | 计算、搬运、调度由目标 API 表达 | 不扣代表性 |
| Native Low-level | 使用本语言官方 raw/reg/pro 低层接口 | 标注专家路径，不算外部混用 |
| Official Interop | 由于目标 API 缺口，通过官方通道补少量底层 API | 按热路径占比扣分 |
| Hybrid Hot Path | 核心计算主要绕到另一套 API | 显著扣分，并披露纯路径性能 |
| External Kernel | 调用 builtin 或其他现成 kernel | 不作为该语言实现参与性能排名 |

![实现代表性](05_implementation_fidelity.png)

实现代表性由核心计算原生度 40%、数据与调度原生度 25%、写法典型性 20%、混用披露 15% 组成。Host 侧 Torch、DLPack 和 ACL 启动属于正常桥接，不扣分。

- **Triton-Ascend，Native，10.0**：核心计算全部使用 `triton.language`。
- **Ascend C Basic，Native Low-level，9.8**：TPipe/TQue、DataCopy 和 `AscendC::Reg` 均属于 Ascend C Basic 能力。
- **Ascend C Tensor API，Official Interop，8.2**：Layout、Tensor copy 和 experimental vector compute 构成主体，归约、`exp`、屏障和跨核同步使用 C API。
- **CANNBot-DSL，Native Low-level，9.8**：`@kernel/@jit` 和 `vf(mode="raw")` 都是产品栈自身接口。
- **CATLASS C++，Hybrid Hot Path，4.1**：保留 Tile/Block/Kernel/Device 四层结构，但设备热路径的计算和搬运主要使用 AscendC API。
- **CATLASS DSL，Native，9.7**：TLA kernel、tensor/layout、寄存器和 flag 都由 DSL 表达。
- **PyPTO Tensor / Pro，Native / Native Low-level，10.0 / 9.8**：两者都是 PyPTO 原生接口，但 Pro 已下降到显式 SPMD、vector function 和 UB 预算。

## 6. 六维开发体验：按评测方案统一重算

![六维开发体验热力图](04_experience_heatmap.png)

本节保留七份开发体验报告已经给出的分项分，不追溯修改主观评价；只严格使用《Ascend950 算子编程语言横向对比评测方案》第 5 节规定的权重重算总分：

```text
总分 = 环境×5% + 资料×10% + 设计实现×25%
       + 精度调试×15% + 算子调优×25% + 泛化性×20%
```

| 语言 | 环境 5% | 资料 10% | 设计实现 25% | 精度调试 15% | 算子调优 25% | 泛化性 20% | 统一总分 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Triton-Ascend | 9.5 | 8.0 | 9.0 | 8.0 | 8.5 | 9.5 | **8.75** |
| Ascend C Basic | 10.0 | 7.5 | 7.5 | 6.5 | 8.0 | 9.0 | **7.90** |
| Ascend C Tensor API | 4.0 | 5.0 | 9.0 | 4.0 | 9.0 | 9.0 | **7.60** |
| CANNBot-DSL | 7.0 | 8.0 | 8.5 | 6.0 | 6.5 | 9.0 | **7.60** |
| CATLASS C++ | 9.0 | 5.0 | 6.5 | 4.0 | 5.0 | 8.0 | **6.03** |
| CATLASS DSL | 5.5 | 7.0 | 6.0 | 5.0 | 7.0 | 7.5 | **6.48** |
| PyPTO | 5.0 | 6.5 | 8.5 | 9.0 | 5.0 | 9.5 | **7.53** |

原报告中 Tensor API 6.9、CANNBot-DSL 7.5、CATLASS C++ 5.9、PyPTO 7.0 与方案权重不一致；上表统一以分项分为输入重算。实现代表性不再乘入体验分，避免对“绕过抽象”重复扣分。

### 6.1 环境准备（5%）

评测方案关注官方 Docker/安装方式和环境复杂度。这一维权重较低，但可以揭示“能 import”与“能编译第一个 kernel”之间的差距。

| 语言 | 分数 | 获取与首次编译证据 | 主要成本 |
|---|---:|---|---|
| Triton-Ascend | 9.5 | pip 安装，有官方 Docker | torch/triton/torch_npu 依赖可能相互升级破坏版本配套 |
| Ascend C Basic | 10.0 | CANN 自带 bisheng 和头文件，cmake 约 40s | 基本零额外配置 |
| Ascend C Tensor API | 4.0 | 基础 CANN 可用 | experimental 头文件只在 devkit，新旧头文件混链排查约 1.5h |
| CANNBot-DSL | 7.0 | cp312 wheel 找到后约 10min 完成 | Python ABI 限制和分发说明不清导致长时间误判 |
| CATLASS C++ | 9.0 | 使用已有 CANN + cmake，无需 conda | CMake 环境变量和 devlib 链接顺序需手工处理 |
| CATLASS DSL | 5.5 | 主构建 21min，DSL 扩展 4min | 需构建 LLVM/编译器，子模块、镜像源和运行时依赖门槛高 |
| PyPTO | 5.0 | import 和基础自检可通过 | wheel 与 CANN 头文件失配，首个 kernel 需修改 site-packages 才能编译 |

### 6.2 资料样例（10%）

这一维同时检查 API 参考、编程/调试/调优指南、FAQ、目标算子样例和版本一致性。

| 语言 | 分数 | 有效资料 | 关键缺口 |
|---|---:|---|---|
| Triton-Ascend | 8.0 | 文档、指南、FAQ 和 LayerNorm 教程较完整 | RMSNorm 样例硬编码 fp16，不支持本评测的三 dtype + rstd |
| Ascend C Basic | 7.5 | API 参考和支持矩阵细致 | 950 Reg 高性能范式藏在内部实现头文件，官方样例不指路 |
| Ascend C Tensor API | 5.0 | Layout/Tensor 文档结构清楚 | pack、`mem_bar` 和 experimental 获取方式与实现脱节，归约能力缺口未说清 |
| CANNBot-DSL | 8.0 | RMSNorm 样例直接展示 950 raw VF 性能范式，skills 陷阱表有价值 | `tile_view`/Channel/Buffer 等核心 API 缺少正式文档页 |
| CATLASS C++ | 5.0 | Cube 领域的 GEMM/Conv/Attention 样例丰富 | 无归一化/向量算子样例，需反向阅读 OPP 和 AscendC 实现 |
| CATLASS DSL | 7.0 | API 参考完整，19 个 end-to-end 场景可拼出 RMSNorm | 坐标、flag、cast 与降低层微观语义仍需上板探针 |
| PyPTO | 6.5 | 文档覆盖面广，KB 和模型 RMSNorm 样例质量较高 | 对齐、同步、cast 和 bf16 寄存器通路约束未文档化 |

### 6.3 算子设计与实现（25%）

评测方案要求同时考察开发时间和代码量。分数仍使用各报告原评价，LOC 和总耗时则作为客观对照。

| 语言 | 分数 | LOC | 总耗时 | 设计与实现体验 |
|---|---:|---:|---:|---|
| Triton-Ascend | 9.0 | 120 | 6.5h | LayerNorm 迁移约 20min 出首版，Pythonic 单文件表达 |
| Ascend C Basic | 7.5 | 789 | 12h | memory-vector 骨架直观，达标时需将计算层切换到 Reg API |
| Ascend C Tensor API | 9.0 | 852 | 12h | Layout 代数明显简化非对齐与 tile 切分，但仍需 C API 补齐归约/同步 |
| CANNBot-DSL | 8.5 | 652 | 12.4h | Python `@kernel/@jit` 组织清晰，高性能依赖 raw VF |
| CATLASS C++ | 6.5 | 1053 | 14h | 四层模板结构清晰，Vector 算子需自建 Tile 原语并下钻 Reg API |
| CATLASS DSL | 6.0 | 2039 | 5h | 开发迅速，但多路径特化和搬运细节显著扩大交付文件 |
| PyPTO | 8.5 | Tensor 195 / Pro 902 | 10.5h（净6.5h） | Tensor 抽象最简洁；Pro 为性能下降到显式 SPMD 后代码增长 4.6倍 |

### 6.4 精度调试（15%）

这一维看的是错误如何暴露、工具能否定位根因以及排障耗时，不是最终精度通过率的重复奖励。

| 语言 | 分数 | 错误暴露与定位能力 | 决定性调试证据 |
|---|---:|---|---|
| Triton-Ascend | 8.0 | 功能错误多能编译期暴露，可查看 IR | 容差口径、尾块和 dtype 行为可通过小用例快速确认 |
| Ascend C Basic | 6.5 | 编译报错较准，运行期有 5 类静默失败 | kernel printf、受控数据、物理地址和误差比值反推 |
| Ascend C Tensor API | 4.0 | pack 语义和 MTE 对齐均可静默出错，无 VF printf | 位流微实验与强制小 UB 复现，两个深坑接近半天级 |
| CANNBot-DSL | 6.0 | `tile_view` 坐标错误两次静默跑错，device 错误无完整回栈 | 网格/元素坐标最小对照探针 |
| CATLASS C++ | 4.0 | 7 个静默深坑，硬件字段宽度与 C++ 签名不一致时无防护 | 边界二分、微实验、合成 N=100000 用例 |
| CATLASS DSL | 5.0 | 13 个问题中 6 个静默，还有设备崩溃 | MLIR dump 能区分前端正确性，降低层仍需 `micro_exp1~10` 反推 |
| PyPTO | 9.0 | Tensor/Pro 正式路径 16/16 一次通过；Pro 探针中仍有 cast/同步静默语义 | 计算图可读性高，错误信息本身对根因定位帮助有限 |

### 6.5 算子调优（25%）

评测方案将调优工具和性能调试耗时作为核心。最终 V5/V4 成绩已在结果榜单独展示，本表更关注调优闭环是否能运转。

| 语言 | 分数 | 工具与实验周期 | 调优可达性证据 |
|---|---:|---|---|
| Triton-Ascend | 8.5 | msprof、PipeUtilization、IR dump 和参数 sweep；调优/口径约 4.5h | `num_warps` 与 R=2 拼行可定量归因，最终 97.14% |
| Ascend C Basic | 8.0 | msprof 管线指标完整，R 扫描可单变量对照 | memory-vector 到 Reg API 的收益可由 scalar/MTE2 指标证明 |
| Ascend C Tensor API | 9.0 | msprof + 最小编译/位流探针，性能阶段约 3h | 串行流水→软件流水→指令融合的收益链完整 |
| CANNBot-DSL | 6.5 | msprof 可用，但共享机会话互斥使单数据点实际耗时 10–90min | 最终达标，v2/v3 负结果也能主动证伪 |
| CATLASS C++ | 5.0 | msprof 和纯/Hybrid A/B 可用 | 纯抽象路径约 1.2%，达标需切换到 AscendC Reg 热路径 |
| CATLASS DSL | 7.0 | msprof、MLIR dump、微实验和 DMA 带宽分解形成完整证据链 | 12.2倍提升后将剩余差距定位为 DMA/装载原语能力墙 |
| PyPTO | 5.0 | `msprof` 不可见，需换 `torch_npu.profiler` 并用泳道/逐算子消融 | Tensor 的 MPMD 和 Pro 的 bf16 通路结构性瓶颈可定位，但可用旋钮有限 |

### 6.6 泛化性（20%）

泛化性同时考查其他 shape/dtype/rank 的正确性、是否需要改代码或重新调优，以及 JIT/重编译成本。

| 语言 | 分数 | 冻结证据范围 | 适配方式与剩余限制 |
|---|---:|---|---|
| Triton-Ascend | 9.5 | V1–V6，6/6 | 主路径/大 N 回退自动分派；未冻结 S1–S10，因此横向证据覆盖弱于其余语言 |
| Ascend C Basic | 9.0 | V1–V6 + S1–S10，16/16 | 三 dtype 模板、主/列切分与对齐路径自动推导，新 shape 需 C++ 重编译 |
| Ascend C Tensor API | 9.0 | 16/16 | 覆盖 4D、N=1、M=1 大 N 和非对齐，无需重新调参 |
| CANNBot-DSL | 9.0 | 16/16 | shape/dtype JIT 特化 + FullLoad/ColSplit 自动路由；大质数 N 可退化为小 tile |
| CATLASS C++ | 8.0 | 16/16 + N=100000 | 运行时 tiling 覆盖三 dtype、非对齐、4D 和超大 N，但复杂分支增加维护成本 |
| CATLASS DSL | 7.5 | 16/16 | 正确性零重调；性能路径依赖每 shape 编译和多专用 kernel |
| PyPTO | 9.5 | 16/16 | Tensor 支持动态 M、任意 rank、三 dtype 和非对齐尾块；Pro 存在更多显式特化 |

六维总分只表示开发体验，不替代性能、精度、代码构成或实现代表性。其中 Triton 泛化分仅有 6 个冻结用例支撑，解读 9.5 分时应与其余语言的 16 用例覆盖区分。

## 7. 场景化选型

### 7.1 结果榜

- **V5 绝对性能**：Tensor API、CATLASS C++ Hybrid、Basic、Triton 依次位于高性能区，但 CATLASS C++ 必须带 Hybrid 标签。
- **V4 decode**：Tensor API、CATLASS C++ Hybrid 和 Basic 的优势明显扩大。
- **精度与泛化**：除 Triton 冻结用例较少外，其余实现均完成 16/16；CATLASS C++ 额外完成 N=100000 合成用例。

### 7.2 工程榜

- **最小交付规模**：Triton 120 行，PyPTO Tensor 195 行。
- **最短总开发时间**：CATLASS DSL 5h，Triton 6.5h；前者性能未达标，后者达到 97.14%。
- **高性能 C++ 交付**：Basic 和 Tensor API 都约 12h，但 Tensor API 存在能力缺口与互操作成本。

### 7.3 代表性榜

- Triton、CATLASS DSL 和 PyPTO Tensor 的热路径最能代表各自高层抽象。
- Basic、CANNBot raw VF 和 PyPTO Pro 是产品栈内的原生低层路径，性能成绩有效，但要标注专家编程层级。
- Tensor API 依赖官方 C API 互操作；CATLASS C++ 的最终高性能路径主要是 AscendC Reg，两者的性质和程度不同。

正式选型时应并列阅读这三张榜，不用唯一总分覆盖它们之间的权衡。

## 8. 限制与后续工作

1. 本次只覆盖 RMSNorm，结论不能直接替代 GEMM、卷积或 Attention 评测。
2. 共享机器上 BuiltIn 自身存在漂移，因此主体使用同窗配对比值，不将跨会话绝对时长混用。
3. PyPTO 与其他实现使用不同 profiler，只比较各自工具内的同窗比值。
4. 物理 LOC 受文件边界、注释和 Host 放置影响；代码构成补充了责任视角，但仍不等价于编译后指令。
5. 实现代表性属于基于源码热路径的审计判断，不冒充硬件测量值。
6. 后续若将 LOC 用作正式 KPI，应补充去注释 Kernel LOC、Dispatch LOC 和 Integration LOC，并由人工复核静态分类的边界行。
7. 六维总分已统一使用评测方案权重，但分项分仍继承各开发体验报告的原始判断。它解决了加权算术不一致，尚未用统一分档锚点重新打分。

## 附录 A：PyPTO Tensor 与 Pro

| 项目 | Tensor 标准交付 | Pro 性能对照 |
|---|---|---|
| 编程层级 | Tensor/tile 图编程 | 显式 SPMD + vector function |
| 核心文件 | `rmsnorm_tensor_base.py` | `rmsnorm_pro.py` |
| LOC | **195** | **902** |
| V5 | **22.6%** | **约52%** |
| 任务结构 | 3-launch MPMD | 主路径单 kernel SPMD |
| 调度 | 自动多核/图派发 | 显式 grid、block 步进 |
| 中间数据 | Tile 算子 UB↔UB 物化 | 尽量寄存器驻留 |
| 首次正确性 | 16/16，一次通过 | 16/16，一次通过 |
| 主要瓶颈 | launch 间派发空泡、Tile 物化 | bf16 寄存器 cast/store 通路缺失 |
| 推荐角色 | 正式交付、易读、泛化 | 性能上限探索、专家路径 |

Tensor 到 Pro 不是一个优化开关，而是编程模型发生变化。Tensor 的 22.6% 使用一次调用 makespan，设备侧稳定 AICore E2E 为 110.59µs、利用率 94.64%，说明设备任务并非空转，主差距来自多 launch 任务图和 Host 派发结构。Pro 证明产品栈上限高于 22.6%，也同时表明高层开发优势会随抽象下降而收缩。

## 附录 B：数据与可复现性

主要证据来自：

- 仓外输入《Ascend950 算子编程语言横向对比评测方案.docx》第 5 节规定的六维权重；
- 各语言 `2-测试报告/` 下的正式性能结果；
- 各语言 `3-开发体验报告/` 中的时间线、六维评分和关键排障动作；
- [七语言 API 错误深度复盘](../API错误深度分析/七语言API错误深度复盘与根因分析.md)；
- [原帕累托冻结数据](../横向对比帕累托图/chart_data.json)；
- PyPTO 计算图、trace、swimlane 与 2026-09-30 双窗口复验材料。

数据与生成物：

| 文件 | 用途 |
|---|---|
| [comparison_data.json](comparison_data.json) | 性能、LOC、耗时、体验分、调优路径和实现代表性 |
| [code_composition.json](code_composition.json) | 按文件和行号记录的代码责任归类 |
| [analyze_code_composition.py](analyze_code_composition.py) | 重建代码构成数据 |
| [plot_comparison.py](plot_comparison.py) | 生成全部 6 张图 |

重新生成数据和图片：

```bash
cd 横向对比综合报告
python3 analyze_code_composition.py
MPLCONFIGDIR=/tmp/rmsnorm-mpl-cache python3 plot_comparison.py
```

`analyze_code_composition.py` 保证每个核心文件的每一个物理行恰好归入一类，并校验分类总数与报告 LOC 一致。性能、精度、LOC 和耗时是仓内冻结事实；实现代表性和代码责任分类属于源码审计结果，分类理由、方法和限制已在正文中披露。
