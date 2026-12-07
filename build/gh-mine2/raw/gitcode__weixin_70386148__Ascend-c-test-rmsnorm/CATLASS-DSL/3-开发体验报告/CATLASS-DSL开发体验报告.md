# CATLASS DSL RMSNorm 算子开发体验报告

> 横向对比评测第 7 语言（前序：Triton-Ascend 8.76 / AscendC-Basic 7.90）
> 设备：Ascend950PR_9589，CANN 9.2.0 | 代码：`rmsnorm.py` v8 | 全程证据：`DEVLOG.md`（13 个问题完整定位链）
> 结论先行：精度 16/16 达标；性能 V5=80.53% 未达 95%（冲刺后剩余差距已定量归因：DSL DMA 通路带宽 16.8 vs builtin 19.5 GB/s/核 + 无转置装载）

---

## 0. 总评与六维评分

| 维度 | 权重 | 得分（10 分制） | 加权 | 一句话点评 |
|------|------|----------------|------|------------|
| 环境准备 | 5% | **5.5** | 0.28 | 唯一要编译 LLVM 工具链的语言（实测 40min，ccache 立功）；子模块三坑 + 运行时依赖缺失 + 共享机环境被改 |
| 资料样例 | 10% | **7.0** | 0.70 | API 参考是三语言里最完备的（逐 op 约束/异常语义）；但微观语义全靠上板实验反推 |
| 算子设计与实现 | 25% | **6.0** | 1.50 | tile/copy/flag 抽象层级正确、按 shape 特化编译好用；但坐标系统、cast 槽位、循环物化三处暗礁密集 |
| 精度调试 | 15% | **5.0** | 0.75 | 13 个问题、多处静默错位/竞态/设备崩溃；异常信息常被吞（要自己 catch 诊断对象）；MLIR dump 是亮点 |
| 算子调优 | 25% | **7.0** | 1.75 | 806→63.8us 共 12.7× 可优化、每步可测量且归因闭环（含原生 bf16 Pass B、突发敏感性实验）；天花板=DSL 拷贝通路带宽，已定量 |
| 泛化性 | 20% | **7.5** | 1.50 | 16 用例零调优全过、三 dtype 复用；段模式兜底全覆盖，但性能路径必须逐 shape 编译（15-30s/shape） |
| **加权总分** | 100% | — | **6.47 / 10** | 抽象设计方向正确（比 AscendC 更高层），但实现成熟度不足：语义暗礁靠试错、失败多静默、性能天花板缺关键装载原语（DMA 通路 -14% + 无转置） |

> 评分依据与过程证据见下文各章；全部数据可溯源：`perf_results_reps5.json`（5 组配对全量）、`DEVLOG.md`（#1–#13 完整"现象→定位→根因→解决"链）、`micro_exp*.py`（9 组上板探针实验）。

---

## 1. 环境：难度五星名不虚传，但比预期顺利（环境准备 5.5 分）

SOP 给 CATLASS DSL 标了唯一的"⭐⭐⭐⭐⭐ 极高"——要一次性编译 AscendNPU-IR（LLVM 19.1.7 + MLIR + BiShengIR + triton 集成）。实测：

**顺利的部分**：56 核 + ccache，主构建 **21 分钟**（SOP 估 30min~1h），DSL 扩展 4 分钟，产物校验 6/6 一次通过，官方样例上板一次跑通。SOP 预置的 conda 环境（cmake/ninja/clang 19.1.7 全对版本）省了大量配环境时间。

**三坑一劫**（各 5-15 分钟排障，DEVLOG #1–#4、#13）：
1. **github.com 不可达**：子模块 triton 指向 github，`--recursive` 一把梭直接卡死（git 还被配置成永不超时）。解法：逐个初始化 + gitcode 镜像 URL 覆盖（`gitcode.com/triton-lang/triton.git` 实测可 pin-SHA 直取）。
2. **gitcode 大对象断流**：全量 fetch 在 1.4GB 处被服务端断连，git 无限等待伪装成"卡死"。解法：`--depth 1 <pin-SHA>` 浅取（LLVM 快照 235MB vs 全历史 1.4GB+，秒级成功）。
3. **残留 `.git` 指针**：仓库初始检入留了悬空 gitdir 指针，`submodule update` 秒退且无网络传输。这种"历史上初始化失败一半"的状态极难从报错反推。
4. **运行时依赖缺失**：构建环境只有 numpy/pybind11——torch/torch-npu 完全不在 requirements 里（上板必需），且首次 import 还缺 PyYAML。对"编译器项目"可以理解，但对"DSL 用户"就是隐形门槛。
5. **共享机劫难**：下午 14:56 另一用户把 `/usr/local/Ascend/ascend-toolkit/latest` 软链改指新装的另一套 CANN，所有进程瞬间 `libhccl.so not found`。改用版本化绝对路径后免疫。

**建议**：① `.gitmodules` 混源（github+gitcode）时提供国内镜像清单或 vendor 包；② requirements 拆出 `runtime.txt`；③ 构建产物（build/install）能否像 torch wheel 一样发布，让"用 DSL"与"编编译器"解耦——这是它与其他 6 语言最大的环境差距。

---

## 2. 资料：API 文档三语言最佳，但"微观语义"文档零覆盖（资料样例 7.0 分）

**好的一面**：`docs/zh/api/kernel_api_reference.md`（2246 行）逐 op 给出函数原型、参数、**约束说明**（"须在 vec.func 内调用"之类）和调用示例，甚至标注了已知限制（如 bf16 不支持 vdiv）。core concepts 系列（layout/编译启动/控制流/tensor 接入）质量高。`examples/end_to_end/` 覆盖了 reduction/BRC 广播/cast 槽位/mask/flash-attention 全流水线等 19 个场景——`reduction_ops.py` 和 `load_and_store_scalar_after_reduction.py` 直接就是 RMSNorm 的拼图块。

**缺口**——以下决定成败的语义，文档全部没写，全部靠上板实验反推（micro_exp 1–9）：

| 隐藏语义 | 实测结论 | 代价 |
|---|---|---|
| VectorSSA 宽度 | ≤1 物理寄存器（256B），整块 4096 元素 load/cast 直接报错 | 1 次编译失败 |
| cast 槽位 | widen slot0/1 = even/odd 位置交错拆分；narrow 需 bitwise_or 合并 | 3 组实验 |
| tile_view coord | **是 tile 网格索引不是元素偏移**；坐标算术表达式（运行期×常量）静默错位 | 2 次数据错乱 + 1 次设备崩溃 |
| update_mask 钳位 | true_shape ≥ lane 数时等效 ALL（可用于免分支尾块） | 1 组实验 |
| 动态循环开销 | 每迭代 ~300-600ns（iter_arg 经 UB 物化） | 1 组实验（纯寄存器循环 176 迭代 208us！） |
| flag 与 scf.if | scf.if 内 set/wait_flag 被执行降低层**无条件双执行**（MLIR 层正确、执行层失效） | 1 次诡异竞态 |
| 非对齐拷贝 | (1,N) 动态 tile 的 MTE2/MTE3 **原生支持非 32B 对齐**（文档只说"优先对齐"） | 正面惊喜 |

**建议**：把上表这类"机器模型语义"写进文档（哪怕一页"坐标系统与物理寄存器"）；`interleave`/cast 等物理 lane 操作补一个"数据排布示意图"。

---

## 3. 开发：抽象层级对，暗礁密集（算子设计与实现 6.0 分）

### 3.1 正确的心智模型
CATLASS DSL = "显式多流水线编程"：`tla.copy`（MTE2/MTE3 DMA）+ `tla.vec.func`（向量管线 outlined 区）+ `flag`（管线间事件）+ `local_mem_bar`（同管访存排序）。对写过 AscendC 的人，这是 AscendC 的 Python 化：flag 对应 SetFlag/WaitFlag，local_mem_bar 对应 LocalMemBar——**950 官方 impl 的同步纪律可以近乎直译**，这是它比 Triton 更贴近硬件的地方。

### 3.2 五类暗礁（DEVLOG #5–#9、#11–#12，全部实测复现）
1. **前端静态分析限制**：动态 for/if 内新定义名字若循环后被引用→SyntaxError 拒绝；闭包 bool 的 `if is_float32:` 被判动态 if 且**死分支照常追踪**（f32/bf16 混合 dtype 乘法在死分支里直接编译失败）→ 只能拆成多个 kernel 工厂。
2. **helper 函数不能含 vec.func**（"tla.vec.func is only available in lowered TLA MLIR"）→ 成对展开只能文本复制 A/B 两份 130 行。
3. **坐标系统**：见上表。尾段/跨行寻址全部改用"纯循环变量 + 加法 + 静态常量"才稳。
4. **ptr 算术在动态 GM tensor 上偏移错乱**（flash_attention 官方样例同款写法！）→ 弃用，回到 tile_view + 宿主垫宽方案。
5. **`mark_layout_dynamic` 的隐性代价**：动态布局视图的每次段访问带运行期 stride 乘法——同一 kernel 换静态 2D 视图后快 3.7×（66→249us 的教训）。**"单产物跑全部 shape"与"性能"在当前实现里冲突**。

### 3.3 最终结构（v8）
行连续分块 → 成对展开双缓冲（buf0/buf1 + flag 对，MTE2 预取与 VECTOR 重叠）→ Pass A（constexpr 段展开 + fp32 widen 累加 + BRC 广播 + exp(-0.5·log)）→ Pass B（narrow(e/o) + bitwise_or 合并 + 行粒度写回）+ 段模式兜底（超 UB 预算的 S7 类 shape）。奇数行尾用"重算 row_begin 幂等写"避免条件拷贝。

---

## 4. 精度关：16/16 全过，但每一关都是人肉排雷（精度调试 5.0 分）

13 个问题里**静默失败占 6 个**：coord 表达式错位（数据对调、cos 0.014）、flag 提升（偶数段全错）、跨迭代 MTE 竞态（非确定性 garbage）、`my_rows` 负值 + rstd tile 错位（**设备崩溃 507035 且把设备打入故障态数分钟**，期间新进程 E39007 启动超时）。

排障手段评价：
- **好**：错误位置图谱（按 64-lane 段聚合 wrong 元素）+ 受控 arange 数据 + 错误值溯源（y[4] 的值=y[256] 的期望 → 直接锁定坐标错位）三板斧很好用；`dump_mlir` 能确认前端正确性（scf.if 结构完好 → 把嫌疑压缩到执行降低层）。
- **差**：`Failed to run Tla pipeline` 裸异常不带诊断（要自己 catch 异常对象取 `.diagnostics`）；运行期零校验（越界 tile、错误坐标全都不报）；设备崩溃后无 core dump 级信息。
- 最危险的一类是**"编译通过+结果接近正确"**：v2 的 (2,129) cos=0.99 —— 差一点点就当通过了。

---

## 5. 性能关：12.2× 优化后停在结构墙（算子调优 6.5 分）

演进全链（同口径 msprof）：**806.9 → 119.2 → 66.2us**，见测试报告 3.5 节。
每个台阶都有明确机理：段粒度小拷贝+逐行 barrier（v5）→ 行常驻+flag 化 barrier（v6）→ constexpr 消循环物化（v7）→ 双缓冲流水（v8）。msprof PipeUtilization 闭环可用（vec_ratio 0.85 直接指认瓶颈）。

**冲刺轮（v9）**：应用户追问又挖出一档——Pass B 原生 bf16 乘（cast/or 全消，448→160
算子/行；稠密 rstd 广播用 `or(narrow(E),narrow(O))` 3 算子构造，绕开 bf16 BRC 稀疏坑），
77.0%→80.5%；Pass A 原生平方试验被 rstd 1e-4 容差精确否决（1.4e-4 超线即回退）——容差
体系真的在起作用。

**最终 80.5% 的定量归因**（这是本次评测最有价值的发现之一）：
950 官方 `rmsnorm_3510_impl.h` 的垂直归约范式（lane=行、LoadDataWithT 转置装载、64 行同列一寄存器并行累加）把归约算子数摊薄 ~64×。**DSL 的 load 仅有 RowMajor 连续语义**（LoadDist: NORM/BRC_B32/DINTLV_B32/US_B8）——没有转置装载，垂直范式无法构造。行式结构向量算子经 v9 已从 672 降到 355/行。剩余差距 = **DSL DMA 通路带宽**：突发敏感性
实验（8/16/32/64KB 全部 ~16GB/s 平台）+ PipeUtilization 证明 kernel 的 MTE2 已跑在 DSL
拷贝通路的平台顶（16.8GB/s/核），而 builtin 的 C++ DataCopy 有效 19.5GB/s/核——通路差
-14% ≈ 全部剩余 19.5pt。垂直范式（另一根本手段）被"无转置装载"阻断。

**建议**：① 提供转置/分布装载原语（或 `load` 的 lane-major 模式）；② 动态循环的 iter_arg 物化开销（~0.5us/迭代）值得编译器侧优化；③ 诊断信息（诊断对象默认打印 + 运行期越界检查的 debug build）会显著降低排雷成本。

---

## 6. 泛化性：零调优 16/16，但性能路径吃"每 shape 编译"（泛化性 7.5 分）

- 精度：三 dtype × 16 shape **零调优全过**（含 N=1、N=45056、4D、双非对齐、M=127）——`mark_layout_dynamic` 的动态布局让正确性路径真正"一份产物跑全部"。
- 性能：constexpr 展开要求编译期知道 N → **每 shape 特化编译**（V5/V4/S7 各自 artifact，15-30s/shape）。这是"动态布局"愿景与"动态循环物化开销"现实的折中——折中方向当前偏向特化。
- UB 静态分配按最坏 N 预留（bf16 45056）——大 N 小 M 场景（S7）退回段模式。256KB UB 的五缓冲预算行（5×cap+γ）限制了双缓冲的适用范围。

---

## 7. 综合思考与建议

**CATLASS DSL 的定位判断**：它想把 AscendC 的硬件控制力装进 Python 的表达力里——方向是对的（flag/local_mem_bar/pipe 语义清晰，官方 flash-attention 样例证明复杂流水线可表达）。当前主要欠账在**工程成熟度**而非设计：坐标/物理 lane/循环物化这三类"机器模型语义"没有文档也没有防护，全部变成用户的试错成本。

**给后续开发者的清单**（本次全部实测，可直接引用）：
1. 子模块逐个初始化，github 源换 gitcode 镜像，浅取 pin-SHA
2. coord 只用"纯循环变量或纯常量"；跨行寻址只做加法
3. 计算粒度 = 物理寄存器（2B dtype 128 lane / f32 64 lane）；bf16 中间域用 widen(e/o)+narrow(e/o)+bitwise_or
4. flag 永远直线化；循环复用 buffer 必须配对向 flag（_0/_1 文本展开）
5. 性能关键路径用静态布局视图 + constexpr 分块展开（32/块），动态布局只留给正确性路径
6. 调试三板斧：错误段位图谱 + arange 受控数据 + dump_mlir；异常要 catch `.diagnostics`
7. 设备崩溃后等几分钟自愈，或 ASCEND_RT_VISIBLE_DEVICES=1 切卡

**与前序语言对照**：Triton（8.76）胜在"开箱即用+自动调优"；AscendC-Basic（7.90）胜在"Reg API 能摸到 100%性能"；CATLASS DSL（6.35）当前两头都没占到——但它比 Triton 更接近硬件（flag/管线显式），比 AscendC 更高层（无 tiling 样板）。若补齐转置装载 + 文档微观语义 + 诊断质量，这个抽象层有追平 AscendC 性能的潜力。

---

## 附：开发时间线（DEVLOG 摘要）

| 时段 | 事件 |
|---|---|
| 12:54–13:09 | 子模块三坑排障（github 不可达/大对象断流/残留指针）→ 浅取方案 |
| 13:10–13:37 | AscendNPU-IR 构建 21min + DSL 4min + 校验 + 官方样例上板 ✓ |
| 13:22–13:24 | torch/torch-npu 运行时补装（并行） |
| 13:37–14:00 | 微实验 exp1–exp8：非对齐拷贝✓/cast 槽位✓/mask 钳位✓/rsqrt 链路✓/flag 纪律✓ |
| 13:40–14:40 | kernel v1→v5：寄存器宽度限制→名字提升→MTE 竞态(yflush)→coord 语义(垫宽+逐行 rstd)→**16/16 PASS** |
| 14:40–16:10 | 性能 v6→v8：行模式→constexpr 分块→成对双缓冲；中途 coord 乘法/静态视图/(1,)@c store 三次返工 |
| 15:00 | 共享机 CANN 软链被外部改动 → 版本化路径免疫 |
| 16:10–16:30 | PERF_REPS=5 正式采集：V5=66.22us（77.01%）；PipeUtilization 定瓶颈；首轮三件套交付 |
| 16:45–17:00 | 达标冲刺 v9：bf16 原生 Pass B（448→160 算子/行）→ 79.1%；Pass A 原生平方被 rstd 容差否决 |
| 17:00–17:15 | MTE2 突发敏感性实验：DSL 拷贝通路平台 ~16GB/s（8→64KB 无增益），kernel 已在顶 |
| 17:15–17:40 | 最终 PERF_REPS=5：V5=63.81us（**80.53%**）、V4=7.52us（64.55%）；归因闭环 + 交付物更新 |
