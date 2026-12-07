# PyPTO RMSNorm 算子开发体验报告

> 交付件 3 / 3：算子开发体验报告
> 算子：RMSNorm（带 rstd 输出）｜语言：PyPTO（Tensor API + Pro SPMD）
> 设备：Ascend950PR_9589｜CANN 9.2.0｜pypto/pypto_pro 0.2.1｜conda：sunyy_pypto
> 开发日期：2026-09-16（单日完成：环境阻塞 → Tensor 实现 → Pro 实现 → 三阶段性能优化）
> 完整过程证据：`DEVLOG.md`（时间戳 + 现象→定位手段→根因→解决）

---

## 0. 总评与六维评分

PyPTO 是本次横向对比（Triton 8.76 / AscendC-Basic 7.90 / PyPTO）中**抽象层级最高**的语言：
Python 全栈、tile 语义、隐式同步、自动多核。它把"写出正确的 RMSNorm"这件事做到了极致——
两套实现（Tensor/Pro）精度都是 **16/16 一次通过、零数值调试迭代**（对比 AscendC 轮的多轮掩码/
对齐/同步排障）。但性能上限受制于运行时表达力：**Tensor 模式 MPMD 逐 tile 派发 + tile 算子
UB↔UB 往返**、**Pro 模式 bf16 寄存器通路缺失**，V5 最终配对中位 75.0us ≈ builtin 49%（最优会话 59%，安静窗折算 44%），四阶段优化+旋钮全量核对穷尽后
判定为语言结构性上限。一句话：**正确性一行到位，性能天花板提前撞到。**

| 维度 | 得分 | 一句话 |
|------|------|--------|
| 环境准备 | **5.0** | wheel 与 CANN 头文件内部失配要手改 site-packages 才能编译任何 kernel |
| 资料样例 | **6.5** | 文档面覆盖广、KB 样例质量高，但关键约束（对齐/同步/cast 语义）文档全空白，只能逆向 |
| 算子设计与实现 | **8.5** | tile 抽象 + 自动多核，双路径实现一天成型，边界用例零调试 |
| 精度调试 | **9.0** | 唯一数值坑（同 dtype cast 取整）有确定性表现；16/16 一次通过 |
| 算子调优 | **5.0** | 四阶段优化+官方旋钮目录全量核对后 49%：调度开销/UB 往返/寄存器通路三个结构性限制；TRV=4 迭代有效 |
| 泛化性 | **9.5** | 动态 M、任意 rank、三种 dtype、非对齐尾块全部免调优直跑 |
| **加权总分** | **7.0** | 正确性与泛化性满分级别；性能上限与调试黑盒是硬伤 |

---

## 1. 环境：能跑通"Hello World"不等于能用（5.0 分）

- **P0 阻塞①（wheel 失配）**：环境自检（import + torch_npu 基本计算）全绿，但**首个 tile kernel
  JIT 编译即失败**：pypto 0.2.1 wheel 自带 `transcendental.h` 调用 `pto::TMULA`，而 CANN 9.2.0
  指令集实名 `TMULADDDST`——wheel 按更新版 CANN 头文件构建，与随附 CANN 内部不一致。
  修复=手工 sed 补丁 site-packages（2 处）。**"环境就绪"检查不含任何 kernel 编译，是假阴性**。
- **P0 阻塞②（msprof 不可见）**：pypto 私有 runtime（libtile_fwk）绕过 msprof op 拦截层，被测
  kernel 完全不可采集；且**两工具对同一 kernel 读数差 1.55x**（msprof replay 51.6us vs profiler
  warm 33.2us），性能协议被迫单侧换工具并做交叉验证。
- 共享机器的争抢（其他用户 msprof 任务期间整机劣化 10x、轻度争抢漂移 +20%）与 1 号卡慢 10x
  属环境侧不可控项，但 pypto 无任何设备状态可见性工具辅助排查。

> 对比：AscendC 轮工具链（cmake + bisheng）一次配通；PyPTO 的"开箱即用"承诺在第一个 kernel
> 处破功，且修复手段（改安装目录）对普通用户不可接受。

## 2. 资料：样例优秀，语义文档缺位（6.5 分）

- **加分项**：`.devkit` 本地文档 + gym 多模型样例 + pypto-pro-op-kb 已验证样例（带 Gate A 精度门、
  PipeUtilization/GM 带宽基线、PROVENANCE 头）质量很高；KB 的 `norm_softmax_rms_l2` 在本机复现
  标称 3.85TB/s，为性能可达性提供了锚点。
- **减分项**：以下**硬约束文档零记载**，全部靠 static_assert 报错逆向或微实验探明——
  1. tile 紧凑维 ×dtype 字节的 32B 对齐（DN 归约 tile → TR 必须为 8 的倍数）
  2. 裸 tile 跨流水线无同步（KB 样例"恰好"全用 group 规避，但从未说明为什么）
  3. `pl.cast` 同 dtype 会取整（数值炸弹，无任何警示）
  4. bf16 寄存器通路三个阻塞点（astype ONE 全零 / bf16 store 跨步）
  5. vf 标量参数必须类型注解（否则行循环静默退化为单次迭代）
  6. a5 的 TROWSUM tmp 参数被忽略 vs a2a3 会写（同名 API 跨 arch 语义不同，文档未区分）

## 3. 开发：一天双实现，正确性体验极佳（8.5 分）

- **Tensor API（3h 到 16/16）**：pypto 的 tile 语义接近 NumPy 心智模型，`view(valid_shape)` /
  `sum(-1)` / 广播二元算子直译数学公式；M 动态不触发重编。唯一的坑是编译期问题（[1,1] 广播
  标量化爆炸 6.6MB cpp），不是数值问题。
- **Pro SPMD（4h 到 16/16）**：显式 tile group + mutex + `pl.range(cid, nt, nb)` 跨块步进，接近
  CUDA grid-stride loop 心智模型；auto_mutex 把 MTE2/V/MTE3 的信号量同步完全托管——
  **只要 tile 都在 group 里，同步就是对的**。
- **vf 寄存器层（2h）**：`@pl.vector_function` + vf.* 是亮点设计（load→计算链→store 驻留寄存器），
  但 bf16 通路缺失后实际可用域收窄为 fp32。

## 4. 精度：16/16 一次通过，但探坑过程代价高昂（9.0 分）

最终两套实现精度测试**零调试迭代**通过（AscendC 轮为此付出多轮）。但"一次通过"背后是 Pro 版
开发中**三个独立根因叠加的全错**（DEVLOG §4.2，~90min 定位）：

1. **cast 同 dtype 取整**（最难的一个）：fp32→fp32 的 TCVT 按 RoundMode 取整（0.0156→0），
   rstd 呈精确的 rsqrt(j(j+1)+0.5) 模式。定位靠"受控微实验逐算子消融 + dump cast 输出"——
   每个算子单独验证的笨办法，因为 cast 的错误**没有报错、没有 NaN、模式还极其规则**。
2. **裸 tile 跨 pipe 竞态**：`pl.mul` 结果 0/1/NaN 乱跳——读生成代码才发现 group tile 有
   get_buf/rls_buf 包裹而裸 tile 完全裸奔。**语言把最危险的同步问题藏进了"tile 是否在 group 里"
   这个没有任何文档强调的细节**。
3. **UB 地址布局算术 bug**（自身错误，但暴露放大器）：fp32 组用 sz_in 做间距 → 双缓冲互相踩踏；
   fp32 时 sz_f==sz_in 掩盖、单 tile 只用 buffer[0] 掩盖——**错误只在 16bit×多 tile×特定规模组合
   下显形**，消融实验（换分散地址立即全对）才锁定。

> 体验结论：错误表现全是"静默错误数据"，报错信息几乎不参与定位；幸而生成代码可读性极好
> （kernel.cpp 人能逐行审），逆向工程链路通畅。

## 5. 性能：三阶段穷尽，45% 判定为结构性上限（4.5 分）

**阶段一 Tensor API（158us = 29%）**：17 变体调优矩阵（unroll/nbuf/sched/hoist…）系统性收敛；
逐 tile MPMD 派发 + 中间量每 tile 物化 UB 是运行时模型决定的天花板。官方 performance.md 的
"增大 root function"理论得到实验佐证（unroll 16 甜点位），但量级不够。

**阶段二 Pro tile 列切分（107.8us = 32%）**：vec util 0.989 饱和——tile 算子 UB↔UB 往返
（每算子内部 vlds+vop+vsts）使有效 ~7 个向量趟的指令量约为 builtin 寄存器垂直融合的 3 倍。

**阶段三 Pro vf 寄存器计算（TRV=2：36% → TRV=4：49%）**：fp32 域整行驻留 + 2 行交错双累加链（ILP×2，
119→74.5us）。**bf16 输入无法走寄存器通路**（astype ONE 全零、bf16 reg store 跨步散布，
三阻塞点全部探针实测），只能在 UB 域两端 cast——保留 2 个 tile 趟 + 寄存器域 ~10 指令/64 元素，
对齐 builtin 需 ~8 指令/128 元素，差距 ~2x 与实测 45%（安静窗口）吻合。

**阶段四 TRV=4 与旋钮全量核对（49%）**：官方 optimization_catalog（S-1~S-21）逐项核对——
vf_options/sg_set_tunevf_mode 同窗配对实测零效果（75.37 vs 75.38us）、PipelineConfig
流水变换读 `_validate.py` 确认强制 cube/vector 交替（纯 vector 不适用）、合图/nbuffer/
stitch/Mix 均为 Tensor 前端 MPMD 旋钮（Pro SPMD 不适用）。真正有效的是自查发现
**UB 预算公式把双缓冲误算为 4×**——平反了从未被测过的 TRV=4（4 行交错 ILP×4 + 每 tile
开销减半），同窗配对快 13~18%（vf2 87~93 → vf4 72~77us）。

**关键佐证**：KB 官方样例本机复现 3.85TB/s（fp32、无 gamma、无 rstd 输出的最简形态）——
证明模式可达；本算子多出的 bf16 cast 往返 + gamma 第二乘 + rstd 输出即差距构成。

## 6. 泛化性：本轮最佳（9.5 分）

动态 M 免重编（DYNAMIC 维）、任意 rank（host 展平）、三 dtype、非 32B 对齐尾块（N=8193/7777/1/
255）、M=1 超大 N（45056）、4D 输入、全零行除零保护——**16 用例免调优直跑全过**。路径自动
路由（vf/列切分按 UB 预算）对调用方完全透明。这是三语言中泛化性体验最好的。

## 7. 综合思考与建议

1. **文档补齐"沉默契约"**：对齐/同步/cast 语义/bf16 通路限制应进官方文档的约束章节，
   而不是让用户从 static_assert 和静默错数逆向。
2. **修 bf16 寄存器通路**（astype ONE、store 分布）：这是 16bit 推理算子走 vf 高速路径的钥匙，
   修复后 RMSNorm 类算子有望显著接近 builtin。
3. **诊断能力**：pypto_compile 失败时直接给出 make 的真实错误（而非 ret=512）；考虑提供
   kernel 级设备状态/带宽自检，缓解共享环境排查成本。
4. **工具互认**：msprof 对 pypto kernel 不可见 + 两工具 1.55x 读数差，使性能对比协议成本很高；
   建议 runtime 与 profiler 子系统对齐。
5. **runtime 隔离性**：实测外部 pypto 任务使本进程 pypto kernel 时长膨胀 +23% 而 torch_npu
   kernel 多数不受影响——私有 runtime 调度资源疑似跨进程共享，多租户场景下 pypto 性能
   不可复现；建议增加进程级隔离或 QoS 保障。
6. **性能旋钮的可达性**：官方调优目录（optimization_catalog）质量高但挂在 pypto-op-perf-tune
   技能仓深处，主文档无引用；且旋钮几乎全部面向 Tensor 前端，Pro SPMD 用户可用的仅
   vf_options/tunevf（实测对本 kernel 零效果）——Pro 侧性能调优手段目前基本只有
   「改 kernel 结构」一途，建议补齐 Pro 侧调度/预取旋钮。
5. **定位体验最好的部分**：生成代码可读（逆向通畅）、JIT 缓存按签名命中快、M 动态免重编、
   Python 全栈调试生态——这些是实打实的生产力。

## 附：开发时间线（DEVLOG 摘要）

| 时段 | 事项 | 耗时 |
|------|------|------|
| 09:30–09:55 | 规划侦察（API 能力核查/KB 勘察/决策点） | 25min |
| 09:55–10:05 | P0：wheel 头文件失配（TMULA）定位+补丁 | 10min |
| 10:05–11:10 | Tensor 主路径/大N路径打通（[1,1] 广播标量化 6.6MB cpp 调优） | 65min |
| 11:10–11:40 | Tensor 精度 16/16 一次通过 | 30min |
| 11:40–13:30 | Tensor 性能：msprof 不可见协议改造 + 17 变体矩阵 → 158us（29%） | 110min |
| 14:30–15:30 | Pro：TR 对齐编译失败 + 三根因数值全错（cast 取整/裸 tile 竞态/地址踩踏） | 60min+90min |
| 15:30–17:30 | Pro 性能：tile 列切分 107.8 → vf bf16 通路受阻 → fp32 域 vf + 2 行交错 | 120min |
| 19:00–20:15 | 旋钮全量核对（零适用）+ UB 公式 bug 平反 TRV=4（49%）+ 同进程三路配对协议 | 75min |
| 全天 | 环境事件：0 号卡超时/1 号卡慢 10x/两轮 msprof 争抢，性能测量反复重测 | ~40min 损耗 |

总计约 10.5 小时（含 ~4h 环境/协议/争抢损耗），净开发 ~6.5h。
