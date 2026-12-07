# Ascend C Basic API RMSNorm 算子开发体验报告

> 交付件 3 / 3：算子开发体验报告
> 负责人：孙游阳｜算子：RMSNorm（带 rstd 输出）｜语言：Ascend C Basic API（C/C++）
> 设备：Ascend950PR_9589｜CANN 9.2.0｜bisheng (dav-3510)
> 开发日期：2026-09-14（全天，净投入约 12h）
> 同口径对照：Triton-Ascend 版（同人同机同测试协议，总分 8.76/10）
> 全过程证据：开发目录 `AscendC-Basic-rmsnorm/`（DEVLOG.md 含逐问题记录）

---

## 0. 总评与六维评分

| 维度 | 权重 | 得分（10 分制） | 加权 | 一句话点评 |
|------|------|----------------|------|------------|
| 环境准备 | 5% | **10** | 0.50 | CANN 装好即用，cmake 40s 出可执行文件，7 种语言里唯一零配置 |
| 资料样例 | 10% | **7.5** | 0.75 | API 参考完备可仲裁；但 950 的性能写法藏在"内部头文件"里，样例与文档都不指路 |
| 算子设计与实现 | 25% | **7.5** | 1.88 | memory-vector 写起来直观但性能天花板低；真正的性能路径（Reg API）要自己发现 |
| 精度调试 | 15% | **6.5** | 0.98 | 编译器报错定位准；但运行期静默失败（block 被杀/UB 溢出零报错）全靠人肉插桩 |
| 算子调优 | 25% | **8.0** | 2.00 | msprof 数据闭环能打通、最终反超 BuiltIn；但"哪个 API 快"没有文档只有源码 |
| 泛化性 | 20% | **9.0** | 1.80 | shape 全自动推导，16 用例零调优全过；C++ 模板天然三 dtype 复用 |
| **加权总分** | 100% | — | **7.90 / 10** | 上限很高（最终 101% 反超 BuiltIn），代价是每一个坑都要自己挖出来——文档不指路，失败不报错 |

> 评分依据与过程证据见下文各章。所有数据可溯源：`perf_results_reps5.json`（5 组配对全量数据）、`DEVLOG.md`（v1→v2 全部 7 个 bug 的定位过程）。

---

## 1. 环境：满分，无可挑剔（环境准备 10 分）

CANN 9.2.0 自带 bisheng 编译器与全部头文件，`source set_env.sh` 后 cmake 三条命令 40 秒出可执行文件，无 conda、无 pip、无版本对齐问题——对比 Triton（torch/triton 版本暗坑）和 CATLASS DSL（要自编译 LLVM），Basic API 是 7 种语言里唯一"零配置"的。

唯一小遗憾：`npu-smi` 不在 PATH（性能采集时设备信息记录需兜底，与 Triton 版同款问题，非本语言范畴）。

## 2. 资料：参考完备，但"性能路径"不指路（资料样例 7.5 分）

**好的方面**：
- `asc-devkit/docs/zh/api/SIMD-API/` 本地文档按产品分列支持矩阵（950/A3/A2/…），约束说明细到对齐字节、tmp buffer 计算公式，本次开发中 ReduceSum dst 对齐、DataCopy 32B 截断、DataCopyPad 补零语义等关键结论都直接来自文档
- 函数原型/参数/调用示例三段式齐全，配合本地样例（`03_basic_api/`、`04_advanced_api/`）基本能查到用法

**三个真实的坑**：
1. **RAG 在线文档与本机 CANN 版本错位**——在线库返回 9.0.0-beta1/A2A3 口径，与 950 本地文档的产品支持表冲突（如高阶 ReduceSum 的 pattern 支持）。结论：**必须以本地 asc-devkit 文档为准**
2. **文档歧义要靠样例仲裁**：DataCopyPad 多块搬运的 srcStride，文档说"块间隔"，官方 reducemax 样例却按"整块 pitch"赋值——两说矛盾。最终选择规避（非对齐一律单块 per-row 拷贝），不赌语义
3. **最大的问题：950 的性能写法不在文档里**。memory-vector API 与 Reg API 的性能差异（本项目 17%）、`Reg::LocalMemBar` 的上下文约束、垂直累加范式——这些都在 `$ASCEND_HOME/impl/adv_api/detail/**` 的"内部头文件"（打开有 pragma warning）里。**官方样例没有一条指路"950 上应该用 Reg API 写热点"**

## 3. 开发：直观版到性能版是一次"换引擎"（算子设计与实现 7.5 分）

### 3.1 v1：memory-vector 版，写起来最顺（1.5h 到精度全对）

TPipe/TQue + DataCopy + Cast/Mul/ReduceSum/Muls 的组合非常直观，CopyIn→Compute→CopyOut 三段式 20 分钟就能搭出来。编译器体验好：报错带模板推导链，`gmAt` 绑死类模板 T 的 8 条错误一次看懂，修复后**一次编译通过**。

第一个 bug 是自己的：`inQueueGamma` 忘了 InitBuffer，未初始化队列的 AllocTensor 返回 UB 基址 0x0，与 inQueueX 槽 0 同址互踩。特征很典型——**rstd 全对、y 全错**（归约没用到 gamma），微实验（gamma=1、x=arange）发现输出恰为 `x²·rstd`，kernel printf 打印物理地址实锤同址。修复一行，6/6 PASS。

### 3.2 v1 性能基线敲响警钟：83.87%

msprof PipeUtilization 给出了清晰证据：scalar_ratio **0.387**（BuiltIn 0.118）。翻文档发现一行小字：950 上 memory-vector `ReduceSum`"通过 VF 调用 Reg 矢量计算 API 实现兼容"——兼容层就是标量开销的来源，加上逐行 ReduceSum+GetValue+Muls 的调用模式，标量管道被吃掉三分之一。

### 3.3 转折点：去读官方实现源码

`impl/adv_api/detail/normalization/rmsnorm/rmsnorm_3510_impl.h` 给出了标准答案：官方在 950 上用 **Reg 寄存器矢量 API**——`LoadAlign(DIST_UNPACK_B16/DIST_BRC_B32)`、寄存器内垂直累加、一次 `Reg::ReduceSum`、`exp(-0.5·ln(x))` 当 rsqrt、相位间 `LocalMemBar`。计算层整体换引擎（搬运层 TPipe/TQue 不变），这就是 v2。

**体验小结**：Reg API 也是 Basic API（`basic_api/reg_vector_compute`），但两者之间没有任何"何时用哪个"的指引。如果没去翻 impl 源码，这个 17% 就永远留在那里。

## 4. 精度关：五个静默失败，每个都要人肉定位（精度调试 6.5 分）

v2 的 Reg 版一次性引入了本日最难缠的 6 个 bug（1 个编译期 + 5 个运行期静默失败）。静默类的共同特征：kernel 不报错、不挂起、正常返回，输出全零或垃圾；有的还会因为内存踩踏让"死亡点"在代码里漂移，极像 race。定位三板斧：kernel printf（AIV 侧输出到 stdout）、微实验（受控数据 + 小 shape）、物理地址打印。

| # | Bug | 现象 | 定位手段 | 根因 |
|---|-----|------|---------|------|
| 1 | 命名空间常量多趟编译差异 | LnSpecificMode 初始化编译错误（bool vs LnAlgo） | 对照官方写法 | 同一头文件在 aicore/VF 两个编译趟的宏上下文不同，命名空间级常量解析到不同变体；**函数内 static constexpr 才稳定**（官方同款写法） |
| 2 | LocalMemBar 上下文 | block 静默死亡，输出全零 | probe 二分隔离 | `Reg::LocalMemBar` 在 `__aicore__` 上下文调用会杀死 block；**只能在 `__simd_vf__` 内调用**——任何文档都没写 |
| 3 | masked Add 清零累加器 | V3 全行 rstd 偏大 2.8x，var 比值 0.147≈8/64 | 误差量化反推 | 带 mask 的 `Reg::Add` 会把 dst 未选中 lane 清零，跨 repeat 累加器被破坏；尾块 Add 必须用 maskFull（Mul 先把尾后 lane 置零，加零无害） |
| 4 | VF 超长寄存器活期 | 大 N（>256 repeat）block 死亡 | aN 阈值扫描 | 累加器/rstd 广播寄存器跨数百 repeat 存活即崩；每 64 repeat 周期性 ReduceSum / 重载广播解决 |
| 5 | chunked 路径 UB 溢出 | 死点漂移的"幽灵 race" | 逐段插桩 + 地址审计 | 重构后全量 gamma 队列（90KB）仍在 chunked 分支分配，总分配 340KB > 248KB UB；**InitBuffer 溢出不报错**，队列互相踩踏 |
| 6 | 跨 VF 可见性 | 各 chunk 完成、rstd 落盘正确，y 全零 | 反推 implied-rstd≈0 | sum VF 存的 rstd 在下一个 VF 调用的 BRC 加载中读到旧值；改为 aicore 侧 V_S 读出标量作参数传入 + Duplicate 广播 |

每一类都"有解"，但没有任何工具提示你解在哪个方向——如果对硬件执行模型没有心智模型，这类问题几乎不可定位。**这是本语言最大的体验成本。**

好消息：一旦修对，精度表现极好——rstd 误差 1e-7 量级（V2 溢出用例 5.8e-10），V4 与 golden bit-exact，16/16 全过。

## 5. 性能关：从 83.87% 到 101.02%（算子调优 8.0 分）

调优路径清晰可复现：

1. **基线**（v1 memory-vector）：64.71us / 83.87%，PipeUtilization 指认 scalar 瓶颈
2. **换 Reg API**（v2）：64.71 → ~56us（**-13%**），scalar_ratio 0.387→0.088（低于 BuiltIn 的 0.117），mte2_ratio 0.912 ≈ BuiltIn 0.940——**双方都 MTE2 饱和**，memory-bound 终态
3. **R 扫描**（每迭代行数）：3/4/6/7 → 57.77/55.95/56.33/56.93，**R=4 固化默认**（30 launch 中位数单变量对照）
4. **正式采集**（5 组配对中位数）：**53.78us = 101.02%**，逐组 95.1%~107.8%，达标且反超

意外之喜：**V4 decode 对照 117.97%**（4.12 vs 4.86us）——寄存器计算免掉 fp32 UB 工作区后，22528 的单行整体驻留，反而比 BuiltIn 的分块方案更快。

工具链评价：msprof 的 PipeUtilization/Task Duration 数据质量高、口径干净（kernel replay 的 device 侧时间），配对采集协议能消掉跨进程双峰——这套"数据驱动调优闭环"与 Triton 版同款可用。扣分项：调试期最需要的"block 是否存活/UB 是否溢出"没有零成本探针（kernel printf + 地址打印是自救手段）；rowsHint 绕过预算钳制导致 UB 溢出也是扫描时才暴露（已修复为统一钳制）。

## 6. 泛化性：C++ 模板 + 自动 tiling 的红利（泛化性 9.0 分）

- **16/16 零调优**：V1–V6 + S1–S10（奇数 M、N=1、小 N、4D、双非对齐、超大 N 强制列切分……）全部直跑通过，kernel 内部按 shape 自动推导路径（主路径 R / 列切分 / 对齐分支），调用方零感知
- 三 dtype 一个模板覆盖（half/bfloat16_t/float），fp32 特化自动跳过 Cast
- 与 Triton 版（9.5 分）的小差距：新增 shape 需重编译（C++ 天然属性），但换来的确定性交付——同一二进制对任意 M×N 行为可预期

## 7. 综合思考与建议

**给后来者的建议（按优先级）**：
1. **先读 `$ASCEND_HOME/impl/adv_api/detail/**` 里目标算子的 `*_3510_impl.h` 再动手**——950 的性能范式（Reg API、垂直累加、BRC 广播、LocalMemBar 位置）全在那里，能省掉本日一半的弯路
2. memory-vector API 适合搭骨架（搬运、对齐、边角逻辑），**热点计算直接上 Reg API**，两者可分层共存
3. 建"微实验 + kernel printf + 地址打印"的调试肌肉记忆；每次改动只动一个变量
4. 命名空间级 constexpr / mode 常量在多趟编译下不可信，一律函数内声明

**给平台/文档的建议**：
1. 在 Basic API 文档首页明示 memory-vector 与 Reg API 的分层定位与性能差异数据（本次实测 17%），并给出选择指引
2. `Reg::LocalMemBar` 的上下文约束、masked Add 的 dst 清零语义、VF 长活期限制——这三条应进文档"约束说明"
3. 运行期失败建议至少给一个可观测信号：block 异常终止 / InitBuffer 溢出 / UB 越界，任何一个能报错都能把调试时间砍半
4. DataCopyPad 多块 stride 的两处表述（文档 vs 样例）需要统一

**横向对比小结（同人同机同协议，个人体验）**：
- vs **Triton-Ascend（8.76）**：Triton 赢在"第一版快、坑有提示、调优直觉延续 CUDA 习惯"；Basic API 赢在"环境零配置、性能上限更高（101% vs 97% 反超 BuiltIn）、泛化确定性"。**开发效率 Triton 优，极致性能与工程可控性 Basic API 优**
- 12h vs Triton 的 ~8h：多出的 4h 几乎全部花在静默失败定位上——这部分是文档/工具可改善的空间，而非语言本身的复杂度

---

## 附：开发时间线（DEVLOG 摘要）

| 时段 | 阶段 | 关键动作 / 结果 |
|---|---|---|
| ~2.5h | 调研与设计 | 评测口径确认；官方样例/文档勘察（ReduceSum 无 bf16、DataCopy 32B 截断、DataCopyPad 补零、多块 stride 歧义规避）；确定分层设计 |
| ~2h | v1 编码 + 精度 | memory-vector 版一次编译通过；4/6 → 微实验实锤 `x²·rstd` → kernel printf 打印地址发现 inQueueGamma 未 InitBuffer 与 x 槽同址 → 6/6 PASS |
| ~1h | v1 性能基线 | msprof 64.71us / 83.87%；PipeUtilization 指认 scalar_ratio 0.387（950 上 ReduceSum 走 VF 兼容层） |
| ~0.5h | 转折点 | 读 `impl/adv_api/detail/normalization/rmsnorm/rmsnorm_3510_impl.h`，锁定 950 性能范式（Reg API / 垂直累加 / BRC 广播 / Ln·Exp rsqrt / VF 内 LocalMemBar） |
| ~4h | v2 重写 + 调试 | 计算层换 Reg 引擎；连过 6 关：命名空间常量多趟编译差异（编译期）→ LocalMemBar 上下文静默杀 block → masked Add 清零累加器（var 比值 8/64 反推）→ VF 超长活期（每 64 repeat 归约）→ chunked 路径 UB 溢出幽灵 bug（死点漂移）→ 跨 VF 存储→加载可见性（rstd 改标量入参） |
| ~1.5h | 调优 + 正式采集 | R 扫描（3/4/6/7 → 定 R=4）；PERF_REPS=5 配对采集：**V5 101.02% 达标反超、V4 117.97%** |
| ~1h | 测试工具链 | gen_data / golden / test_precision / test_performance / perf_builtin_runner（冻结协议，后续语言复用） |
| **~12h** | 合计 | 对照 Triton 版 ~8h，多出耗时几乎全部花在静默失败定位 |

> 完整逐问题记录（含每步插桩输出与定位推理）见本地工程目录 `AscendC-Basic-rmsnorm/DEVLOG.md`。
