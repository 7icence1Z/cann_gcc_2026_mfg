# CATLASS C++（模板库）RMSNorm 算子开发体验报告

> 交付件 3 / 3：算子开发体验报告
> 负责人：孙游阳｜算子：RMSNorm（带 rstd 输出）｜语言：CATLASS C++（C/C++ 模板）
> 设备：Ascend950PR_9589｜CANN 9.2.0｜catlass 仓（gitcode.com/cann/catlass，CATLASS_ARCH=3510）
> 开发日期：2026-09-17/18（净投入约 14h）
> 同口径对照：Triton-Ascend 8.76 / AscendC-Basic 7.90 / PyPTO 7.4 / CANNBot-DSL 7.5
> 全过程证据：开发目录 `CATLASS-CPP-rmsnorm/`（DEVLOG.md 含逐问题记录，附录收录）

---

## 1. 六维评分与总评

| 维度 | 权重 | 评分(10) | 简评 |
|---|---|---|---|
| 环境准备 | 5% | 9 | 无需 conda，cmake + `-DCATLASS_ARCH=3510` 即用；需注意 ASCEND_HOME_PATH 需从 ENV 读入 cmake 变量、devlib 链接目录须先于 add_executable |
| 资料样例 | 10% | 5 | 文档仅覆盖 GEMM/Conv/Attention 范式；**无任何归一化/向量算子样例，950（3510）架构组 28 个样例全为 Cube 系**；需自行从 opp 生产代码 + 官方 impl 头文件逆向 API 语义 |
| 算子设计与实现 | 25% | 6.5 | 四层抽象（Tile/Block/Kernel/Device）结构清晰、模板组装优雅；但向量算子需自建全部 Tile 原语（拷贝/归约/缩放），实际代码量 ≈ AscendC-Basic 轮 |
| 精度调试 | 15% | 4 | **7 个静默失败深坑**（详见 §3），其中 4 个源于"API 签名 int32 ≠ 硬件 8bit 字段"类陷阱；无运行时防呆，全靠微实验二分 |
| 算子调优 | 25% | 5 | Tile 层默认绑定 memory-vector API，950 上性能天花板极低（实测 1/89）；必须下钻 Reg API 才可达标——抽象层在关键路径上"断了" |
| 泛化性 | 20% | 8 | 模板 + 运行时 tiling 一套代码覆盖三 dtype/任意 shape/非对齐/4D/超大 N，16/16 免调优全过 |
| **加权总分** | | **5.9** | |

## 2. 开发旅程（时间线）

### 2.1 调研（2h）
- 样例勘察：examples 80+ 全为 matmul/conv/attention；`17_gemv_aiv` 是唯一 AIV 向量四层样例（但绑死 Arch::AtlasA2 与 A2 事件范式）。
- **关键预研**：读 `$ASCEND_HOME/impl/adv_api/detail/normalization/rmsnorm/rmsnorm_3510_impl.h`（Reg API 性能范式）+ `opp/.../vector_common.h`（RowSum tree-fold）+ `opp/.../qkv_rms_norm_rope_cache_*.h`（Brcb 广播、Sqrt/Div）——**CATLASS 文档不覆盖的 API 语义全部靠这些逆向**。

### 2.2 v1：纯 CATLASS 范式（memory-vector Tile，4.5h 达精度全过）
四层结构 + 双缓冲事件流（BlockGemv 范式）+ 主路径/列切分双路径。精度 22/22。
**性能 4810us ≈ builtin 1/89** —— 每 tile ~67 次 memory-vector 调用（fold + 广播乘）× 32 tiles，撞 VF 兼容层标量开销。

### 2.3 v2：Tile 层下钻 Reg API（3h）
蓝本 = AscendC-Basic 轮 v2（同设备 101% 实证）。每 tile 单次 `__simd_vf__` 调用。精度 22/22。
（性能正式成绩见测试报告；共享设备干扰下的对照：mine 497us vs Basic 参考二进制同窗 559us。）

### 2.4 调优实验（1h，干扰环境下）
R/blocks 扫描 → 每行 ~3.7us、完美并行扩展；Resource 精简/x-y 分离槽均无变化。

## 3. 深坑清单（精度调试 15% 维度的核心证据）

| # | 现象 | 根因 | 定位手段 | 修复 |
|---|---|---|---|---|
| 1 | N≥2048 归约全错 | `BinaryRepeatParams.repStride` 为 **uint8**（接口签名看不出），pitch/8=512→0 | N 边界二分（1536✓/2048✗）+ 读 kernel_struct_binary.h | 逐行平坦对半折叠（stride 恒 8/16） |
| 2 | 同边界 WRS 也错 | `WholeReduceSum.srcRepStride` 签名 int32，**Reg 层 LoadAlign 编码 8bit 截断** | 同上 + 读 dav_3510 reduce impl | 逐行 WRS（repeat=1, stride=0） |
| 3 | fp32 大 N sum=inf | Block 对 fp32 仍分配 b16 专用 f32T → **UB 溢出**（GetBufferByByte 无越界检查） | --rows 1 对照 + 手算 UB 布局 | 按 dtype 条件分配，统一预算公式 |
| 4 | 非对齐 N 残留污染 | `DataCopyPad` 仅对非 32B burst 尾补零，**对齐 burst 时 rightPadding 不生效**（读 CopyGmToUbufAlignV2 + 全 1 数据三跑对比） | 推断 sum 反推 pad 内容 | Duplicate 显式补零 + 分区不相交 |
| 5 | S5 y=x·γ（rstd 丢失） | 广播 Mul repeat=valid/64=256 → **uint8 repeatTime 截断为 0，静默 no-op** | y 与 x·γ 精确相等实锤 | BroadcastMul 分段（每段 128） |
| 6 | S5(512 行) rstd+y 双错 | 列切分**多行 rstdT[0] 跨行竞态**（V 覆写 vs 上行 MTE3 4B 写出未栅栏） | 8 行✓/512 行✗的 M 维二分 | 行首 Wait MTE3_MTE2 + ctor 种子 |
| 7 | S7/N=100k chunk≥1 全坏 | **`__ubuf__` 指针算术**：普通指针 +off 再 cast 错位（先 cast 再加才对） | 12-chunk 合成用例列分布 + off=0 强制对照 | 先 cast 后加 |
| 附 | 间歇"挂死" | **共卡排队**（非 kernel bug）——12s timeout 挂/120s timeout 12.8s 完成 | ps 查他人 msprof；长 timeout 复测 | 判定纪律：挂死先排除环境 |

**模式总结**：7 坑中 4 个（#1/#2/#5/#7）是"**C++ 签名诚实、硬件语义不诚实**"——参数声明 int32/指针，硬件字段实际 8bit/特殊地址空间，无编译期 static_assert、无运行时检查，错即静默。这类陷阱在 AscendC-Basic 轮已遇 5 个（mask 语义、LocalMemBar 上下文等），CATLASS 轮又添 4 个新变体——**横向看，950 向量 API 的"静默失败面"是跨语言共性问题，CATLASS 未提供额外防护**。

## 4. 与其他语言对比（同算子、同协议）

| 维度 | CATLASS C++ | AscendC-Basic | Triton-Ascend |
|---|---|---|---|
| 环境复杂度 | 低（cmake 直用） | 低 | 中（pip/conda） |
| 向量算子样例 | **无** | 有（入门级） | 有（教程） |
| 归约原语 | 需自建（memory-vector 层不可用/Reg 层需手工） | Reg API 直用 | `tl.sum` 一行 |
| 精度调试坑数 | 7 | 5 | 2 |
| 达标路径 | memory-vector 天花板 1/89 → **必须下钻 Reg API** | v1 84% → v2 Reg API 101% | 一次到位 |
| 最终性能 | **V5 101.57% / V4 124.72%** | 101.02% / 117.97% | 8.76/10 相对分 |
| 代码量（核心） | ~700 行（tile 300 + block 250 + kernel/host 150） | ~790 行单文件 | ~150 行 |

**CATLASS 的独特价值**在 Cube 域（GEMM 模板/调度器/双缓冲范式久经考验）；对 RMSNorm 这类 vector/memory-bound 算子，四层骨架可用但**计算层必须绕过库抽象直写 Reg API**——此时 CATLASS 提供的实际增益主要是工程结构（Kernel/Device 启动范式、tiling 传递约定），而非算力抽象。

## 5. 给 CATLASS 的改进建议（按痛感排序）

1. **950 向量算子范式空白**：无任何 3510 向量样例；建议补一个 normalization/elementwise 的 950 AIV 样例（含 Reg API Tile 写法）。
2. **参数位宽防呆**：repStride/repeatTime 等 uint8 字段应在 C++ 侧 static_assert 或 debug 检查（当前签名 int32 完全误导）。
3. **`__ubuf__` 指针算术陷阱**：`GetPhyAddr()+off` 再 cast 的错位应文档化或提供安全 helper。
4. **Arch::Resource 对 AIV-only kernel 的开销**：默认构造 7 个 Cube 域 buffer，建议提供 AIV 特化。
5. **DataCopyPad 语义**：rightPadding 的实际行为（仅 32B 缺口）与文档直觉不符，建议明示。
6. 事件编排（SetFlag/WaitFlag 原语）建议提供 TQue 之外的轻量官方封装（当前 gemv 范式直接照抄在 950 上无样例背书）。

## 6. 结语

CATLASS C++ 的模板工程与 GEMM 领域深度值得肯定，四层结构也让 kernel/host 边界清晰；但以"独立完成一个 950 向量算子并达标"为标准，它当前更像"GEMM 专用库 + 通用骨架"：向量计算层要靠开发者自带 Reg API 知识，静默陷阱密度与裸写 AscendC 相当。**若目标语言选型包含大量 vector/memory-bound 算子，CATLASS C++ 不应是默认选择；若以 GEMM/Attention 为主，其 Cube 域资产无可替代。**


---

# 附录：DEVLOG 全文（逐问题时间线证据）

# DEVLOG — CATLASS C++ RMSNorm 开发日志

> 项目：Ascend950 算子编程语言横向对比 — RMSNorm × CATLASS C++（第 5 语言）
> 环境：CANN 9.2.0 / ccec(bisheng clang 15) / Ascend950PR_9589 ×2 / dav-3510 / UB=248KB / vecLen=256B
> 参照：评测方案 docx（V1–V6 + S1–S10、容差、msprof 口径）；catlass 仓 @ /data/s50064388/catlass

---

## 2026-09-17

### 0. 调研与设计（约 2h）

- **环境核查**：SOP §4.6 已验证（`-DCATLASS_ARCH=3510`）；本机 /dev/davinci0,1 在位；catlass 仓 154M 未建 build。
- **样例勘察**：CATLASS 80+ examples 全为 matmul/conv/attention，无 RMSNorm/归一化类样例；
  EXAMPLE_ASCEND950 列表（3510 架构组）28 个样例亦全为 Cube 系 —— **950 上无任何 AIV 向量算子范式**。
  骨架选定 `17_gemv_aiv`（AtlasA2 的 AIV 向量四层样例：Tile/Block/Kernel/Device + 双缓冲事件流）。
- **官方 950 实现精读**：`rmsnorm_3510_impl.h` = Reg API（LoadAlign/垂直累加/ReduceSum/ln-exp rsqrt/BRC 广播/LocalMemBar）。
  **CATLASS Tile 层只封装 memory-vector API（Mul/Add/WholeReduceSum/Cast/Brcb...），不暴露 Reg API** → 与
  AscendC-Basic 轮 v1（83.87%，scalar pipe 0.387）同层，存在性能天花板风险。策略：v1 纯 CATLASS 范式先测，
  <95% 则 v2 仅 Tile 计算层下钻 Reg API（Block/Kernel/Device 结构保留）。
- **3510 生产代码交叉验证**（关键 API 语义取证）：
  - `opp/.../common/vector_common.h RowSum`：行归约 = 二分 tree-fold Add（repStride=pitch/8 blocks）+ `WholeReduceSum(dst,src,64,rows,1,1,pitch/8)`，**dst 紧凑**（dstRepStride=1 在 3510 为逐元素）。
  - `opp/.../qkv_rms_norm_rope_cache_b16_pa_nz_quant.h RmsNorm`：rstd 广播 = `Brcb(dst,src,ceil(R/8),{1,8})` 每标量 8 份 + 逐行 Mul `{src1Blk=0, src1Rep=0}`；rsqrt 用 Sqrt+Div。
  - `SetFlag/WaitFlag` 语义：`<Producer_Consumer>`，aicore 上下文 Set 在源 pipe 排空后触发 → 软件流水须"先预取再等计算"（gemv 范式）。
- **设计**（v1，纯 CATLASS 四层）：
  - Tile：RowsCopyGmToUb（n==pitch 走多块 DataCopy，否则 DataCopyPad 补零——对齐但 n<pitch 时 pad 残留会污染归约，必须补零）、TileRowSum（fold+WRS）、TileRstd（Muls/Adds/Rsqrt）、TileRmsScale（Brcb+逐行广播 Mul+gamma Mul）。
  - Block：主路径 R 行整行驻留，slotT 输入/输出共用双槽（b16: 12RP+4P；fp32 同公式）；软件流水 MTE2(i+1)∥V(i)∥MTE3(i-1)；gamma 常驻。列切分：单行 x 常驻 + chunk 流水两遍（pass1 acc64 累加，pass2 缩放写出）。
  - Kernel：host tiling（UB_BUDGET=246K），AIV 特化，行块连续切分（Basic 轮同映射）；Device adapter KernelAdapter 启动。
  - rstd 写出用 DataCopyPad（rows*4B 非 32B 倍数，DataCopy 会向下取整丢数据）。
  - CLI 与 Basic 轮一致 → 测试三件套零改动复用。

### 1. 工程搭建与首次编译（约 0.5h）

- 独立工程 `/data/s50064388/CATLASS-CPP-rmsnorm/`（CMakeLists 仿 examples 目录裁剪：ASC 语言 + catlass/include + 同链接库）。
- 编译问题仅 3 类（均 5 分钟内解决）：`PIPE_V` 是全局枚举非 AscendC:: 成员；platform 头 `<tiling/platform/platform_ascendc.h>`；`ASCEND_HOME_PATH` 需从 ENV 读入 cmake 变量（catlass 根 CMakeLists 同款）+ ascend_hal 的 link_directories 须在 add_executable 之前。**一次链接通过。**

### 2. v1 调试史（约 5h——4 个真 bug + 2 个竞态 + 1 个环境鸟龙）

**Bug-1 BinaryRepeatParams.repStride 为 uint8（≤255）**：初版 fold 用行距 stride=pitch/8，pitch=4096 时 512→0 截断，N≥2048 全错（rstd=0/garbage）。
**修复**：改逐行平坦对半折叠（dst[i] += src[v/2+i]，stride 恒 8/16 block 与 pitch 无关）；pitch 取整到 128 保证 128-elt 配对不跨行；v≡192(mod 256) 的孤儿 64-elt 尾块先折入首块。

**Bug-2 WRS srcRepStride 硬件字段同样 8bit**：多行 WRS 的跨行 stride=pitch/8 ≥256 截断（N≥2048 错）。接口签名是 int32 但 Reg 层 LoadAlign 编码截断——**签名不等于硬件能力**。
**修复**：逐行 WRS（repeat=1, stride=0），R≤8 次调用开销可忽略。

**Bug-3 UB 溢出（静默）**：Block 对 fp32 仍分配 cast 工作区 f32T、chunk 路径对 b16 仍分配 w2——实际占用 16RP+4P 超出 host tiling 预算 12RP+4P，gammaT/x2T 越过 248KB UB 边界 → 读到越界内存 → sum=inf。**Resource.ubBuf.GetBufferByByte 无任何越界检查**（与 Basic 轮 Bug-5 同型：InitBuffer 不查返回值）。
**修复**：按 dtype 条件分配（fp32 免 f32T、b16 免 w2、fp32 免 yCT），预算公式 12RP+4P 对 b16/fp32 统一成立。

**Bug-4 DataCopyPad 补零语义**：读 `CopyGmToUbufAlignV2` 源码 + 实测确认——**HW 只对非 32B 对齐 burst 的尾部补零，对齐 burst 时 rightPadding 完全不生效**；且 MTE 尾 burst 写 [n, align32(n)) 与 V 写 pad 区若重叠则跨 pipe 竞态（N=8193 全错的根因）。
**修复**：分区无竞态化——DataCopyPad(MTE2) 写 [0, align32(n))（rightPadding 仅填 32B 缺口，≤7 elt，Basic 轮实证用法），Duplicate(V) 写 [align32(n), pitch)，两区不相交。

**Bug-5 广播 Mul repeatTime 截断**：列切分 pass2 的广播 Mul repeat=valid/64，valid=16384 时 256 → **uint8 repeatTime 截断为 0，Mul 静默变 no-op**（S5 y=x·gamma、cosine 0.03）。repeatTime 与 repStride 同为 uint8。
**修复**：BroadcastMul 分段（每段 128 repeats；brc 的 blk/rep stride 全 0 天然可分段）。

**Bug-6 列切分多行 rstdT[0] 跨行竞态**：行 r+1 的 WRS 覆写 rstdT[0]（V）vs 行 r 的 rstd 4B 写出（MTE3 未排空）。单行/块（M≤64）不触发，M=512（8 行/块）触发（S5 rstd+y 双错）。
**修复**：行首 `WaitFlag<MTE3_MTE2>(cOutEvent)` 等上一行 rstd 写出排空 + 构造器种子一次。

**环境鸟龙（约 3h 沉没成本，教训最深刻）**：S6 首次 600s 超时后陷入"间歇性挂死"泥潭——M≥17 挂、加 printf/标记后消失、甚至**空 kernel 都 10/10 挂**、生产同款相邻 Set+Wait 也挂……最终发现：**本机是共享设备，其他用户的 PyPTO/softmax/msprof 任务在抢 device 0/1**（npu-smi 不可用导致无法直观看到占用）。12s timeout"挂死"的进程用 120s timeout 全部 12.8s 完成——**纯排队延迟**。
**判定手段**：`ps aux | grep msprof`（17 个他人 msprof 进程）；长 timeout 复测。**SOP 的"禁止共卡"条款反向应验：不仅性能采集要独占，功能调试的挂死判定也必须先排除共卡排队。**

### 4. v1 性能基线（约 0.5h）

- **V5 = 4810us vs builtin 51.87us ≈ 1.2%（9.4% 比值）**——调用密集型 memory-vector fold（每 tile ~67 次 VF 兼容层调用 × 32 tiles/块）撞上标量开销天花板，与 AscendC-Basic 轮 v1（83.87%）相比更差一个量级（fold 调用数远多于逐行 ReduceSum）。
- PipeUtilization: scalar 0.05, vec 0.58, **mte2 0.64**（builtin 0.947）。
- 结论：按预案进入 v2（Tile 层下钻 Reg API，Block/Kernel/Device 结构保留）——**CATLASS 向量抽象的 memory-vector 层在 950 上不适合归约类算子**，此为重要评测结论。

### 5. v2：Reg API Tile 层（约 3h）

- 结构：主路径每 tile **单次 `__simd_vf__` 调用**（RmsNormRowsVF: 逐行垂直累加 + Reg::ReduceSum + ln/exp rsqrt + DIST_FIRST_ELEMENT_B32 存 rstd + LocalMemBar + DIST_BRC_B32 广播 + y 缩放）；列切分 pass1=ComputeSumRowVF（整行一次，kSeg=64 周期性归约）、pass2=逐 chunk ComputeYChunkVF（rstd 标量入参 + Duplicate 广播）。
- 拷贝层保留 v1 的 DataCopy/DataCopyPad + 显式补零（32B 语义教训）。
- VF 函数蓝本 = AscendC-Basic 轮 v2（同设备 101% 实证），5 个深度 bug 的约定全部继承（LocalMemBar 上下文、mode 常量函数内 static、尾块 mask 语义、寄存器活期、标量传递）。
- 修正案：
  - **Bug-7 `__ubuf__` 指针算术**：`(T*)GetPhyAddr() + off`（先普通加法再 cast）错位——必须先 cast 成 `__ubuf__ T*` 再加。S7（多 chunk）chunk≥1 全坏、单 chunk 用例全好的根因；N=100000（12 chunk）实证定位（off=0 强制后 chunk1 内容精确等于 x[0:]·rstd·γ[1:]）。
  - Resource 精简（去掉 Cube 域 L1/L0 的 7×InitBuffer）——无性能变化，保留（更干净）。
  - x/y 分离双槽（曾怀疑同址 store→load 保守串行化）——无性能变化，保留（与 TQue 范式一致）。
- **精度：V1–V6 6/6 + S1–S10 16/16 全 PASS**（22/22）。

### 6. v2 性能与设备环境问题（进行中）

- 首测（负载中）：V5 = 499us（10.4%）、V4 = 44us。R 扫描（1/4/8）→ 每 tile 开销仅 ~1.3us；blocks 扫描（8/16/32/64）→ **完美 1/blocks 反比**，每行 ~3.7us。
- **关键对照：AscendC-Basic 轮的二进制（三天前实测 53.78us=101%）现在同机复测 559us**——设备当前因多用户共卡（load 47：yg DTS 全量、xzh softmax、shx prof5b 等）处于 ~10x 干扰态；而 builtin（L2 命中，BW 2588>1331GB/s）对 DDR 争用免疫。
- 已挂探针脚本（Basic 二进制 6-launch 中位数 <80us 判定安静），等待空窗做同会话配对正式采集。
- 当前可信推断：同干扰条件下 mine(497) < Basic(559)，即 v2 至少不劣于已证 101% 的参照实现；真实比值待安静设备。

### 7. 性能采集受阻与自动化守候（03:30 状态）

- 共享设备整夜被多用户评测任务占用（yg DTS 全量@dev0、opencode 会话 flock@dev1 至 03:36、n84434144/c00975592/l00276378 各 campaign；load 8~63）。
- 共跑膨胀实证：Basic 参照二进制安静真值 53.78us → 干扰窗 559.62us（10.3x）；builtin L2 命中免疫（51.4us）。
- **同窗三联测**：mine 498.19us < Basic 参照 559.62us（快 12.3%）→ 安静态投影 ≈ 47.9us ≈ builtin 的 107~113%。
- 已部署自动链：探针脚本（两级判定：wall<5s 预筛 + msprof 实测 <80us 确认）→ 触发 PERF_REPS=5 正式采集 → perf_results_reps5.json。
- 09:05 device0 空闲（Basic 参照 51.19us 恢复）→ 正式采集。
- **首跑崩于 builtin rep3**：msprof 偶发输出 Task Duration='NA'，解析无容错 → 修补后重跑。
- **正式成绩（PERF_REPS=5，device0，10:19）**：
  - V5: **mine 51.27us vs builtin 52.08us = 101.57% ≥ 95% PASS**
  - V4: **mine 3.92us vs builtin 4.89us = 124.72%（反超）**
  - Pipe: scalar 0.061 < builtin 0.132；mte2 0.871 ≈ builtin 0.931
  - 注：首跑 V5 rep1 曾现 85us 冷启动中位（同窗口 builtin rep1 98.35us 同现象），5 组中位数协议天然剔除。
- 最终：精度 22/22 + 性能 V5 101.57% + V4 124.72%，全部达标。
