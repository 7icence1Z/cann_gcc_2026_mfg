# 81 · CANN 官方案例 quant 与 moe 三案例逐行对照（67 / 11 / 36）

> 对象：`官方参考/_cann_cases_ref/` 下三个官方最优实现
> 1. `67-weight-quant-batch-matmul`（共 27,441 行）
> 2. `11-community-w8a8-fused-moe-a2-pr-13426`（共 26,624 行，其中 Catlass 库与 release notes 占大头）
> 3. `36-moe-dispatch-combine`（共 19,614 行）
>
> **读取策略与覆盖比例（如实注明）**：按"主 kernel → tiling/host → 辅助头"分层通读。
> - 67 号：逐行读 kernel 入口/tiling key/anti_quant/MSD split-K 全文/custom 全文/fixpipe 前段/host 主 tiling 与 MSD tiling ≈ 7,100 行（≈26%），工具头、custom_nz 系列、aclnn host 未逐行。
> - 11 号：逐行读 PR 文档/DispatchFFNCombine 入口/主 kernel 全文/fullload_dynamic_quant 全文 ≈ 2,100 行（代码部分 ≈20%），Catlass 库（copy_gm_to_l1 等）与 unpermute/sort 系列未逐行。
> - 36 号：逐行读 window_layout/moe_distribute_base/dispatch_v2 kernel 全文/combine_v2 kernel 全文 ≈ 3,400 行（≈17%），ops2 变体（layered/low_latency）、host tiling 大文件未逐行。
>
> 所有行号均为该案例源文件真实行号；实测数字一律抄自原文（含 PR-13426.md 与 README）。

---

## 一、实现方式（每案例一节 + 架构图带行号）

### 案例 67：WeightQuantBatchMatmulV2 —— 权重量化批矩阵乘（一个算子，九套模板家族）

#### 1.1 总体架构

```
op_kernel/weight_quant_batch_matmul_v2.cpp:131  __global__ weight_quant_batch_matmul_v2(...)
 │  按 ORIG_DTYPE_ANTIQUANT_SCALE / ORIG_DTYPE_Y / FORMAT_WEIGHT 三层宏分流：
 ├─ [22-25]  scale 为 uint64/int64 → fixpipe 方案（L0C 直出，纯 AIC）
 ├─ [166]    Y=int8 → CUSTOM 反量化 + Cube 内输出量化（WQBMMV2_SUB_ALGO_CUSTOM_ANTIQUANT, 167-174）
 └─ [175-370] 其余（fp16/bf16 输出）→
      ├─ ND weight：Custom / MsdMultiCore / MsdSplitK / MsdGroup / MixSplitK（177-273）
      └─ NZ weight：WeightNz / MsdMultiCore-NZ / MsdSplitK-NZ / MsdGroup-NZ / CustomNzSplitk（275-369）
每分支是一个 if constexpr 精确匹配 tiling key 的 20 个模板位（tiling_key.h:86-178 ASCENDC_TPL_ARGS_DECL）
```

**20 位模板 tiling key**（`weight_quant_batch_matmul_v2_kernel_tiling_key.h:86-178`）依次编码：SOC 大类/小类、伪量化场景、算法大类（VECTOR_ANTIQUANT / MULTI_SCALE_DEQUANT / FIXPIPE_ANTIQUANT / CUSTOM，:27-30）、算法小类（SERIAL/GENERAL_PARALLEL/SPLIT_K_CUSTOM/CUSTOM_ANTIQUANT/MSD_MULTI_CORE=6/MSD_GROUP=7/WEIGHT_NZ=8/MIX_SPLIT_K=9/ANTI_REG=10，:37-45）、innerPrecise、fixp 模板自定义（A_NORMAL_LOAD / A_SINGLE_M_SINGLE_K_FULL_LOAD，:50-51）、反量化类型（NONE/PER_TENSOR/PER_CHANNEL/PER_GROUP/MX，:53-57）、量化类型（:59-63）、Extra 模板（MSD_GENERAL=1/HIGH_PRECISION=2/NOT_USED=3，:65-67）、FullLoadMode（:69-74）、batch（:76-78）。**用编译期常量匹配代替运行时分支**——host tiling 生成 key，kernel 侧每个 `if constexpr` 只有一个分支被实例化。

#### 1.2 四条量化路径

**路径 A：Custom（vector 反量化 weight → cache 到 workspace → Cube 用反量化后的权重）**
- `weight_quant_batch_matmul_v2_custom.h:134-156 ProcessVector()`：AIV 按 `cubeNLoopIdx` 外层循环、`vecBlockDimN` 内层分核，做 `WeightCopyInAndCast → AntiQuantCompute → WeightCopyOut`（:189-200），反量化结果写 workspace 的 weight cache；cache 分 `WEIGHT_CACHE_COUNT` 块轮询（:148-149）。
- `:260-302 ProcessCube()`：AIC 侧 `mmObj.IterateAll(yGlobal_[cOffset])`（:287），B 指针指向 cache（`weightCache_[(cubeNLoopIdx % WEIGHT_CACHE_COUNT) * ...]`，:313）。
- **输出量化在 Cube 内完成**：`SetMatmulParams:332-338`，yType==int8 时 per-tensor 用 `mmObj.SetQuantScalar(quantScaleValue)`，per-channel 用 `mmObj.SetQuantVector(quantScaleGlobal_[nOffset])`——L0C→GM 时硬件 inline 乘 scale，不落 fp32。
- AIV 与 AIC 握手："vector计算需要领先cube一拍"（:196 注释），NotifyCube/WaitForCube 错拍两行（:249-254）。

**路径 B：MSD（Multi-Scale Dequant，A 矩阵动态量化，int8/int4 权重直接进 Cube）——本案例的精华**
- `weight_quant_batch_matmul_v2_msd_split_k.h:551-558 Process()`：`if ASCEND_IS_AIV → ProcessVector(); else ProcessCube()`，AIV/AIC 同体类，靠 workspace 上的 aUnfold / cUnfold 两个中转区接力。
- **AIV 预处理（PreProcess :830-864）**：任务按 `kBlockNum_ * mBlockNum` 分核、优先 k 方向（:843 注释），每块做三件事：
  1. `ComputeSumA`（:930-944，仅 hasAntiQuantOffset 时）：把 A 逐行求和存 `reduceSumWorkspaceGm_`（per-channel :1041-1043；per-group 用 BlockReduceSum 两级归约 + Brcb 展开 :973-996）；
  2. `ComputeMaxA`（:1080-1098）：`Abs → 偶数轮折叠 Max/尾块 Copy（ComputeMaxAOnce :1192-1212 / ProcessReduceTail :1221-1237）→ BlockReduceMax → Brcb`（:1168-1176），存 `reduceMaxWorkspaceGm_`；
  3. `UnfoldAMatrix`（:1245-1271）：**多尺度残差量化**——循环 `multiScaleTimes_` 份（int8 为 2、int4 为 3，:505-515），第 0 份 `A/maxA`，第 i 份 `A - 上份反推值`（TransToWType :1323-1331 `Sub`），各自 `Muls(multiFactor) → Cast(CAST_ROUND) → Cast(half) → Cast(int8)`（:1336-1358），按 `kIdx * aUnfoldSizeWtype_ + (mIdx*v1BaseM + unfoldATimes*mSize)*v1BaseK` 展开写入 workspace。
  - 量化因子：int8 `{127, 254}`、int4 `{7.49, 14.98, 14.98}`（:505-512）；还原除数 `divFactors_`：HighPrecise 时 `{1/127, 1/(127*254), 1/(127*254²)}`，HighPerformance 时 `{1/127, 1/254, 1/254²}`（:532-539）。
- **AIC（ProcessCube :712-748）**：B 预载 BL1PreLoad（经验值 10 次，:1437-1439）、A 按 GroupPack 一次全载（perGroup 时 CopyInAL1 :1647-1655）、`mmObj.Iterate → GetTensorC(cUnfoldGlobal_[...])` 直接把 L0C int32 部分和写 workspace（:1593-1604）。A/B L1 排布按 mte1 bank conflict 规避："bl1Ping, al1Ping, 剩余空间，al1Pong, bl1Pong"（:778-783 注释）。
- **AIV 后处理（PostProcess :580-619）**：按 N/M 分核，`ComputeOffsetMn`（scale*offset 修正项，MulAddDst 到 cF32Tensor_，SumMaxMul :1801-1834）→ `ProcessC1C2`（把 multiScaleTimes_ 份 int32 部分和按 divFactors 加权合成，per-channel :2204-2231、per-group 高精度 :2007-2044 + fp16 快速 Axpy 路径 :2090-2118）→ 乘 antiquantScale、乘 aMax（MulAddDst :1978-1997）→ bias 加法（:2286-2310）→ `Cast(CAST_ROUND) → DataCopyPad2D` 写 y（:2312-2323）。
- **AIV↔AIC 同步**：`vectorToCubeSyncCycle_` 默认 8/4，按 workspace 32MB 反算（:517-530，注释明言"硬件同步寄存器最多可连续 set16 次...防止卡死"上限 clamp 到 8）；cube 每轮 `CrossCoreSetFlag(SYNC_AIC_ONLY_ALL_FLAG)/WaitFlag`（:734-738），AIV 每轮对偶等待（:647-652、662-665）。

**路径 C：Fixpipe（scale 为 uint64 → L1→BT→fixpipe 直出，纯 AIC 无 AIV）**
- 入口 `weight_quant_batch_matmul_v2.cpp:145-165`：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY)` + `if ASCEND_IS_AIC`，仅命中 `TRANS_A==0 && TRANS_B==1 && PER_CHANNEL && !IS_WEIGHT_NZ` 一支。
- `fixpipe/weight_quant_batch_matmul_v2_fixpipe.h:272-321 Process()`：LoadDiag（**对角阵先载 L0B**，:274-276）→ A/weight/scale/offset 全部 GM→L1（InitBuffer :230-265 给出精确的 512K L1 分段布局：weightS8Ping 0-64k / … / aF16Ping 131-256k / … / weightF16 Ping 384-448k / Pong 448-512k）→ Stage1（weight int8 + 对角阵 mmad 出 (w+offset) 行）、Stage2（A fp16 与之 mmad）两阶段流水（taskId_ 奇偶乒乓 :302-320）。
- 基本块固定 `n*k = 32*256`（:159-161 注释），基本块维持不变以走满 fixpipe 硬件通路。

**路径 D：WeightNZ / CustomNzSplitK / MsdGroup / MixSplitK**：NZ 权重专用的 vector 反量化 + split-K 变体，与路径 A/B 同构，仅在 L1 排布与 K 切分上不同（tiling key :464-643 各自独立分支），此处从略。

#### 1.3 Host tiling 如何选路

- `tiling.cpp:189-226 GetInputs()`：**由 scale 形状自动推导量化粒度**——scale shapeSize==1 → PER_TENSOR；groupSize>0 → PER_GROUP；否则 PER_CHANNEL；quantScale 同理（:216-225）。
- `ConfigureReuseScenarios :228-248`：A16F8 per-tensor **复用 per-channel 逻辑**；int32 packed weight 修正为 int4（`INT4_IN_INT32_NUMS=8`，:34）；fp32 weight 修正为 fp4（PTA 图模式在线编译）。
- `tiling_msd.cpp:94-168 IsCapable()` 给出 MSD 的**准入边界（实测规格注释）**：
  - 通用：不允许 trans_a / int8 out / int64 scale；
  - per-channel：`m<=64 (MSD_M_LIMIT:33)、k,n 对齐 32；int4 必须 trans_b 且 n>=2*m`；int8 时 `splitKFlag_ = k>13696(MSD_PERCHANNEL_MAX_K:34) || n>32000(MSD_PERCHANNEL_MAX_N:35)`；
  - per-group：仅 int4 非 trans_b，groupSize 限 64/128，`m <= groupSize/8`，k 整除 groupSize，n 对齐 64。
- `DoMSDGeneralOpTiling :238-300`：k/n 差距 ≥30 倍时 k 切 4 份（经验值，:241-245 注释）；`singleNSize = 16MB / (kBlockNum*order_*m*sizeof(int32))` 向下 256 对齐（:257-258，"C1C2 在 workspace 上多份，避免同步开销引起的性能裂化"）；单核 K 上限 12*1024（:249-250，UB 切分决定）；`v1BaseM = min(8, 12*1024/singleCoreK)`（"前处理一次最多处理 8 行"，:280）。
- workspace 固定 64MB（`GetWorkspaceSize:491`）；A2 (DAV_2201) 因 kernel 用 SyncAll() 强制 `SetScheduleMode(1)`（PostTiling :82-85）。
- 白名单微调：`MM_PRELOAD_TIME_MAP`（:39-42）对 6 个实测 shape 指定 BL1 预载 1~3 次；`MSD_HIGH_PRECISION_LIST`（:44-47）只收录 llama3-70B 的 `{36, 8192, 1280}` 一档进高精度模板。
- blockdim：`usedAivNum = cubeBlockDimM*N * 2`（AIV 是 AIC 两倍），`CalcTclBlockDim(max(usedAivNum, blkDim_))`（PostTiling :74-78）。

```
案例 67 架构图（带行号）
x(fp16/bf16) ──┐
weight(int8/int4)──┤
scale/offset ──────┤
      ┌────────────┴───────────────┐
      │ op_host tiling             │ tiling.cpp:189-226 推导 QuantType
      │  ├ CheckPara:987-1032      │ tiling_msd.cpp:106-168 MSD 准入
      │  └ GetTilingKey:404-482    │ 20 位 key → 九选一模板
      └────────────┬───────────────┘
   CUSTOM | MSD_SPLITK | MSD_MULTI | MSD_GROUP | FIXPIPE | WEIGHT_NZ | MIX_SPLITK
      │                                              │
 [A] AIV: 反量化 weight→ws cache     [B] AIV: maxA/sumA→ws (:930/:1080)
     custom.h:151-200                     AIV: A 多尺度量化→aUnfold (:1245-1271)
     AIC: IterateAll+SetQuantScalar      AIC: A(int8)xW(int8)→cUnfold int32 (:1593-1604)
     custom.h:287/:332-338               AIV: c1c2 合成+scale*max+offset+bias (:1891-1997/:2284-2323)
                                          同步: vectorToCubeSyncCycle_(:517-530)
```

### 案例 11：dispatch_ffn_combine —— W8A8 融合 MoE（dispatch+GMM1+SwiGLU 量化+GMM2+combine+unpermute 六合一）

#### 2.1 总体架构（Catlass 框架 + HCCL window 直连）

```
op_kernel/dispatch_ffn_combine_kernel.hpp
 AIC: operator()<AIC> :226-231 = GMM1 → CrossCoreWaitFlag(SYNCFLAGV2C=10) → GMM2
 AIV: operator()<AIV> :237-239 = DispatchAndCombine(:818-1000)
   ├ ApplyXActiveMask(:370-409)          非 active token 的 expertIdx 写成 expertNum 剔除
   ├ moe_init_routing_quant_v2(:827-832) 排序 + 动态量化（fullload 版），写 shmem 的 offsetA / perTokenScale
   ├ TaggedTokenPerExpertGatherAndGetSumPreRank(:665-756)  带 magic 高字节的跨卡 count 发布/确认
   ├ GetCumsumForMMAIV(:412-442, core0)  EP×expertPerRank 行前缀和 → cumsumMM
   ├ CopyGMToGMPerToken 循环(:867-913)   按组从各 rank peermem 拉 int8 token + scale（dispatch）
   ├ blockEpilogue1(SwiGLU 量化) x2 段(:946-980)  GMM1 产出→Dequant+SwiGLU+PerToken 量化→GMM2 输入
   ├ CombineV1(:1003-1044) 或 CombineV2(:1047-1106)  按 m*topK<=4096 分支(:264-266)
   └ KernelMoeTokenUnpermute(:995-999)   还原输出（带 probs 加权, true 模板参数）
```

- **通信层**：`utils/hccl_shmem.hpp` 提供两套后端——编译宏 `HCCL_COMM` 时走 `AscendC::Hccl`（`shmem.initHccl(params.mc2InitTiling)`，:243-247），否则走 `initShmem(symmetricPtr,...)`（仿真/单机）。peermem 布局在 `PeermemInfo(:1164-1180)`：offsetA 占 `SegmentSize()/3`（对齐 512），perTokenScale 1MB，offsetD 其余，**tokenPerExpert count 矩阵独占最后 2MB**（:1178）。
- **count 发布防陈旧（本 PR 的核心修复）**：`INGRESS_READY_MAGIC = 0x4D000000U` + 高字节掩码（:62-66，注释："Unlike the old nonzero marker, this makes the next wave safe without clearing the matrix"）——发布端 `Adds(+MAGIC)`（:694-698），消费端按 cache line 轮询 `(observed & MASK) == MAGIC`（:706-720），读完后 `Adds(-MAGIC)` 归一（:727-731），复用 window 不再需要整矩阵清零。
- **GMM1 分组矩阵乘（:445-546）**：逐专家组 `groupIdx`，`currentM` 取 `cumsumMM((EP-1)*expertPerRank+groupIdx)` 且对 `maxOutputSize` 截断（:465-470）；小 M 时 `gmB1.SetL2CacheHint(CACHE_MODE_DISABLE)`（:476-478，小问题不占 L2）；轮转起点 `startLoopIdx = ((coreIdx < startCoreIdx)?(coreIdx+coreNum):coreIdx) - startCoreIdx`（:487，**跨组负载体移**，避免每组都从核 0 开始）；每 `epilogueGranularity` 组提前 Finalize 通知 SwiGLU（:518-525），AIV 按粒度分两波反量化，缩短首波等待。
- **GMM2（:549-646）**：`n2=k, k2=n/2`（SwiGLU 后半宽，:181-182）；B2 scale 每 expert 一组（:620 注释）。
- **工作区排布 WorkspaceInfo(:1109-1162)**：expandedRowIdx → cumsumMM（EP²*expertPerRank int32）→ perTokenScale×2 → tokenPerExpert → C/C2 共用（int32 部分和区与 fp16 区先后复用同一地址，:1147-1149）→ A/permutation 区（maxOutputSize×k int8）→ sumBeforeRank → softFlag。offset 全部顺序累加无对齐间隙（除 256 对齐 m*topK）。
- **combine 两条路**：`isCombineV1 = !(m*topK <= 4096)`（:264-266）——小 batch（decode）走 CombineV1（专家组间 flag 逐组 SyncAll，:1008-1011），大 batch（prefill）走 CombineV2（AIC 主循环调度 + AIV 子核按 16 行块做 epilogue，:1068-1101）。两版都按 `preSumBeforeRank`（每个目的 rank 在源端各专家组前的累计行号，:742-753 计算）把结果写进**对端 peermem 的 offsetD**，最后一跳 unpermute 只读本卡。

**实测数字（抄自 docs/PR-13426.md）**
- :25-32 表格：Qwen3-30B-A3B-W8A8 TP2/EP2，eager 模式 462x256 QPS8：吞吐 **+15.91%**、TPOT **-14.62%**；graph 模式 462x256 QPS8：吞吐 -3.71%、TPOT +3.48%（graph 模式本身吞吐已提升 29-349%，:34）。
- :36：质量方面 GSM8K 4699 token 上 mean NLL 1.405828→1.434388（+0.028560，perplexity +2.90%），64 题 61→60 正确——PR 明确"disclosed as a small movement, not claimed as statistical equivalence"。
- :47-51 DeepSeek-V4 精确 shape TP8/EP8 微基准：4 tokens/rank 单层 1059.55us→468.04us（**-55.83%**），7 tokens/rank 1044.09us→467.20us（-55.25%）；修正后的实测混合节省约 **554us/MoE 层**（:55），但占 TPOT 上限仅 1.93%（:57-58），服务级结论仍是 INSUFFICIENT_EVIDENCE（:65-67）——**官方把"算子收益"与"服务收益"严格分账**。

#### 2.2 动态量化细节（moe_v2_fullload_dynamic_quant.h）

- 小规模时排序与量化全载单核（`totalLength = n*k`，:339）：`Sort()` 指令排序用 **"专家 id 取负 + MIN_FP32 填尾"** 的技巧把降序改升序（:100-114），再对 `(dst→src)` 排一次得到 expandedRowIdx（:141-158）——**两次 Sort 指令替代 radix 双 pass**。
- `Compute(:221-260)`：`Abs → ReduceMax → maxValue = max/127.0f（:244）→ Div → CAST_TRUNC 到 half → CAST_ROUND 到 int8`（先 trunc 后 round 是为了把 fp32→int8 的大值饱和行为收敛）；scale 直接写在 int8 输出尾部 `outLocal[cols_].ReinterpretCast<float>()`（:226），**int8 数据与 per-token scale 同缓冲、一次 MTE3 搬出**。
- `CopyOutXQuant1H(:263-309)`：按 `(startXRow..endXRow)/k_` 复用同一行 token 的量化结果写到该 token 的全部 topk 目的行——**一行只量化一次**，跳过 `outIndex == -1 || dropless 越界`（:299）。

### 案例 36：moe_distribute_dispatch_v2 / moe_distribute_combine_v2 —— MC2 通信原语级 dispatch/combine

#### 3.1 总体架构

```
dispatch (ops/op_kernel/moe_distribute_dispatch_v2.h:1500-1513 Process, 全 AIV)
  AlltoAllDispatch(:894-938)
    ├ TokenActiveMaskCal(:722-744) / ExpertActiveMaskCal(:806-822)
    │   bool mask→half Cast→Sum / CompareScalar+GatherMask 挑有效 (token, expert) 索引
    ├ ZeroComputeExpertMaskCal(:874-887)   expertId >= moeExpertNum 的"零计算专家"再筛一遍
    ├ SendToSharedExpert(:578-627)  后段核负责；目的 = 共享专家组内卡
    └ SendToMoeExpert(:655-719)     前段核负责；每写一条都 CalTokenSendExpertCnt(:630-652)
                                    算出该 token 在本目的专家窗口内的第几行（窗口内紧凑排布）
  SetStatus(:941-983)     每核把 (flag=1.0f, cnt) 8-int32 行 DataCopy 到对端 win 状态区
  WaitDispatch(:1157-1202) 自旋读对端状态行 → ReduceSum 到目标值；
                           超时 50000us( TIMEOUT_DETECTION_THRESHOLD:24 ) 触发 TimeOutDetection 探针
  LocalWindowCopy(:1257-1332) 按各核前缀和把 win 数据展开到 expandXOut/expandIdx/dynamicScales
  (可选) AllGatherSetStatusAndWait(:1335-1367) + AllgatherProcessOut(:1370-1425)  TP=2 场景

combine (ops/op_kernel/moe_distribute_combine_v2.h:1285-1296 Process, 全 AIV)
  ReduceScatterTrans(:766-800)      TP=2 时先把对端该份分核写入自己 win
  SetWaitTpStatusAndDisPatch(:806-841)  TP 状态握手 → ExpertAlltoAllDispatchCopyAdd(:844-877)
      逐 (rank,token,topk) 三元组取回 token，错位发送（loop+epRankId_ 取模 :860 注释"错位发送"）
      写 1.0f 状态行到对端状态区（每 token×(K+shared) 一行）
  LocalWindowCopy(:1159-1282)  按 token 分核：WaitDispatch(token) → 累加
      ProcessMoeExpert(:1128-1156)/ProcessCopyExpert(:1107-1124)/ProcessConstantExpert(:1053-1103)
      共享专家附加 :1245-1264 / hasSharedExpertX 直加 :1265-1273 → Cast 写出
```

- **窗口地址系统**：`moe_distribute_base.h:190-242 HcclOpParam` 是 HCCL 原始上下文（windowsIn/windowsOut/windowsExp 数组、remoteRes 按 rank 下标直达对端 window，:460-475）。`A3WindowLayout::window_layout.h:11-81` 用 static_assert 锁死 A3 hybrid 部署的窗口分区（notify-dispatch 102MB / normal combine 状态 4MB / ll 元数据 48*512B / ll state 512KB / 数据区从 kDataOffset 起），legacy 布局（:47-74）与新布局并存，由 `isHybridDeployment_` 切换。
- **ping-pong 半窗防死锁**：dispatch 用 `winDataSizeOffset_ = dataState_*(totalWinSize/2) + axisMaxBS_*(axisK_+sharedExpertNum_)*hSizeAlignCombine`（dispatch :436-438——**combine 用前半，dispatch 用后半**，同一次调用里两域不同偏移），combine 用 `dataState_*(totalWinSize/2)`（combine :480-481）。`InitWinState` 在本卡状态区记录 dataState（:337-340 dispatch / :416-419 combine）。
- **状态区协议**：每 32B 一格，`[0]=flag(1.0f) [1]=count`（dispatch SetStatus :947-949 注释"第一个元素为 flag 位，第二个为发送 token 数"）；combine 侧每个 token×(K+shared) 一行（:871-875），WaitDispatch 用浮点求和等 `±0.5` 容差（:991-993，`minTarget/maxTarget` 防浮点误差）。
- **超时探针**：双方都在等满 `TIMEOUT_DETECTION_THRESHOLD=50000us` 后向所有 rank 的 timeout probe 位写 8 个 float（dispatch :1124-1139 / combine :1012-1025），供外部 dump 定位死锁卡。
- **量化的位置（与案例 11 相反）**：**dispatch 发送端做动态量化**——`QuantProcess(:1008-1057)`：Cast fp32 →（可选 smooth scale Mul）→ Abs+ReduceMaxInplace(:987-1005，原地折叠 Max) → `dynamicScale = 127.0f/max` → Muls → CAST_RINT int32 → half → CAST_TRUNC int8，并把 `1.0f/dynamicScale` 写在 token 尾部（:1056）；combine 接收端 `Int8DequantProcess(:1032-1049)` Brcb 还原。**int8 走通信域节省一半带宽**；combine 的 topk 聚合在 fp32 域做（:1150-1154），只有最终写出才 CAST_RINT。
- **TP=2 快路径**：`tpGatherRankId_ = 1 - tpRankId_`（dispatch :361），dispatch 直接把 token 写进对端 TP win（AllgatherProcessOut 取回）；combine 的 ReduceScatterTrans 把对端那份读回加和（:766-800），TP 域只支持 2（:813 注释"当前适配按 tpWorldSize_==2 来写"）。
- **弹性伸缩**：`elasticInfo` 前缀 `[isScalingDown, epWorldSize, sharedRankNum, moeNum, rankList...]`（:279-301），scale-down 时 rank 映射整体经查表重定向（dispatch :687-689、combine :866-868 等处）。
- **特殊专家**：combine 端把 expert_id 空间切成 moe / zero / copy / const 四段（:1230-1243），零专家跳过、拷贝专家直接读 oriX、常量专家算 `alpha1*x + alpha2*v`（:1092-1096）。

---

## 二、好在哪里（可学，逐条带行号）

**共性 1 · 编译期模板选择消灭运行时分支（67）**
- 67 `kernel_tiling_key.h:86-178` 用 `ASCENDC_TPL_ARGS_DECL/ASCENDC_TPL_SEL` 把 20 个决策位编进 tiling key；kernel 入口 67 `v2.cpp:127-371` 全是 `if constexpr`，编译后每个 key 只保留一条路径。运行开销为零、代码可读性靠位段名（`WQBMMV2_ALGO_*` 等宏）而非裸数字。我们的大 if-else 算子族应整体改造成这种"host 出 key + kernel 精确匹配"模式。

**共性 2 · 量化落点的系统化拆分（67 vs 36 的互补设计）**
- 67 MSD 把"动态量化 A"放在 vector 侧、把还原放回 vector 侧（split_k :830-864 / :1891-1997），Cube 全程只算 int8×int8，L0C 直接吐 int32 部分和（:1593-1604）——精度损失与算力解耦。
- 36 把"量化"放在通信发送端（dispatch :1008-1057）、反量化放在接收端（combine :1032-1049），通信流量减半。
- 两者合起来就是"**量化发生在带宽贵的那一跳之前**"：67 的带宽贵跳是 HBM→L1 的 A 矩阵，36 的带宽贵跳是跨卡 window。我们做推理图编排时应先画数据流带宽热图再决定量化位置。

**共性 3 · 跨核/跨域同步全部显式建模（67/36/11）**
- 67 `vectorToCubeSyncCycle_`（:517-530）：同步周期按 workspace 容量反算并 clamp 到 8，注释直接写出"硬件同步寄存器最多可连续 set16 次，防卡死"——把同步开销当作可调参数而不是常数。
- 36 状态行协议（32B flag+cnt）、浮点求和等齐（combine :991-1009）、±0.5 容差处理浮点不确定性，等待与清状态都在同一函数里成对出现（:1027-1029）。
- 11 `CrossCoreSetFlag/WaitFlag` 按组计数（`syncgmmIdx / CROSS_CORE_FLAG_MAX_SET_COUNT`，:491-494、:536-539），8 个 flag 槽循环复用，避免 set 次数溢出。

**共性 4 · workspace 地址算术全部"一函数说了算"**
- 67 `InitGlobalTensor(:362-394)`：reduceMax/reduceSum/aUnfold/cUnfold 顺序累加对齐 512；11 `WorkspaceInfo(:1127-1161)` 与 `PeermemInfo(:1173-1180)`；36 用窗口常量 `expertPerSizeOnWin_/hAlignWinSize_`（dispatch :383-386）。三处都是**偏移只在一处定义、其他地方引用成员**，不存在散落的魔数偏移。这可以直接抄进我们的多缓冲算子骨架。

**共性 5 · 66 号公式复用：ReduceMax/ReduceSum 的手写折叠**
- 36 `ReduceMaxInplace(:987-1005)`：`Max(src, src[64], src, 64, reps-1)` 自折叠 + 尾块单独一次 Max + WholeReduceMax 收尾，无临时 buffer、无第二次读。
- 67 `ComputeSumAOnce/ComputeMaxAOnce(:1050-1072/:1189-1212)`：乒乓双 buffer 折半归约，尾块用 `Copy<float,false>` 搬齐（ProcessReduceTail :1221-1237）。
- 遇到"行内归约"不要直接调用整体 ReduceMax——这两处是标准范式。

**共性 6 · 实测 shape 白名单微调**
- 67 `MM_PRELOAD_TIME_MAP(:39-42)` 与 `MSD_HIGH_PRECISION_LIST(:44-47)`：对 6 个真实模型 shape（如 `{16, 8192, 7168}`）指定预载次数 1-3 与高精度模板。**主流模型的 shape 是稳定的**，为它们建"经验值表"比通用启发式更有效，且不污染通用路径。

**共性 7 · 负载均衡的跨组轮转（11）**
- 11 `GMM1:487 / GMM2:597 / CombineV2:1068`：`startLoopIdx = ((coreIdx < startCoreIdx) ? (coreIdx + coreNum) : coreIdx) - startCoreIdx; startCoreIdx = (startCoreIdx + coreLoops) % coreNum`——每组专家的分块任务不从 0 号核重新开始，而是接着上一组的余量轮转。不增加任何开销就能抹平专家间 token 数差异。

**共性 8 · 小任务关 L2 cache（11）**
- 11 `:476-478 / :583-585`：`currentM <= L1TileShape::M` 时 `SetL2CacheHint(CACHE_MODE_DISABLE)`——单块就走完的 matmul，缓存 B 矩阵只会把别的专家的数据挤出去。

**共性 9 · 通信计数复用窗口免清零（11 的 PR 主题）**
- 11 `:62-66 INGRESS_READY_MAGIC`：用高字节 magic 标记"已发布"而非"非零"，消费端归一还原（:694-731）。**窗口复用场景下不整块清零**，节省一次全矩阵 MTE3，同时杜绝上一波残留 count 误判就绪。这是分布式流水里通用的"tagged publication"模式，值得原样搬用。

**共性 10 · 超时可观测性（36）**
- 36 dispatch :1179-1194 / combine :998-1026：等待循环内累计 `GetSystemCycle()/CYCLES_PER_US`，超 50ms 主动向所有 rank 的探针位写 8 float——死锁时能从任何一张卡 dump 出"谁没到齐"。我们做多卡算子必须带这套自证机制。

---

## 三、不容易想到的（需要注意）

1. **MSD 的量化因子不是 127 一路乘到底（67 :505-542）**。int8 用 `{127, 254}`（第二份是残差乘 254 ≈ 第一份精度的 2 倍补偿）、int4 用 `{7.49, 14.98, 14.98}` 且 `multiScaleTimes_=3`；还原除数 HighPrecise 与 HighPerformance 不同（`{1/127, 1/(127*254), ...}` vs `{1/127, 1/254, ...}`）。想当然套 `A/max*127` 会在第二、三尺度上系统性偏大。
2. **sumA/maxA 是按 k 块存储的、per-group 时布局完全不同（67 :990-996 / :1131-1137）**。gmOffset 乘的是 `groupNum_` 与 `CeilDiv(v1BaseK, groupSize)`，per-channel 又是 `kIdx*mSize`——后处理 CopyInSumMax 的两种取法（:675-704）必须与写侧严格一致。想统一成一种布局必错。
3. **硬件同步寄存器连 set 有上限（67 :528-529 注释）**。`vectorToCubeSyncCycle_` 上限 8 不是性能选择而是防"set 次数过多导致卡死"。我们写的流水若每轮 CrossCoreSetFlag 超过 16 次不复位，会以极隐蔽的方式挂死。
4. **brcb 一次只能处理 8 个 block（67 :1035 注释）**，所以所有 Brcb 的 repeatTimes 都要 `CeilAlign(m, 8)`。以及 int4 的 unpack 偏移：67 `aUnfoldSizeWtype_ = aUnfoldSizeS8_ << 1`（:509-515），int4 展开后实际字节寻址全要 `>>1`（BL1DmaCopy :1480-1484、CopyInAL1 :1665-1671）。
5. **per-group 场景 A 矩阵在 L1 的排布是 GroupPack 整体载入、全核共享（67 :1647-1655）**：`kIdx=0`、`l1BaseKa = realGroupPack_*groupSize`，所有核载同一份——不是按核切 K，而是按 groupPack 切 K（tiling_msd `groupPack = groupSize==128?8:16` 保证 `groupPack*groupSize=1024`，:319）。这与 per-channel split-K 的切法完全不同。
6. **exp 负数排序技巧（11 :100-114）**：Sort 指令固定降序，把 expertIdx 转 fp32 取负、尾块填 MIN_FP32，排完再取负回来。同时 rowIdx 的还原还要再排一次（:141-158）。不知道这一点的人会自己写 radix 排序多花三天。
7. **peermem 布局是硬约定的（11 :1174-1179）**：tokenPerExpert 独占 `SegmentSize()-2MB` 起，改布局必须所有 rank 同步改，否则读到的就是对端数据区的脏数据。legacy A3 布局注释（36 window_layout.h:47-74）更直白："Legacy layout is safe only when normal and V2 low-latency operators are never deployed against the same HCCL window"——**布局兼容性是部署级约束，不是算子级**。
8. **combine 的等待状态是 per-token×(K+shared) 一行、按 32B 写（36 :871-875）**，总量 = BS*(K+shared)*32B，大 prefill 时状态区写入量不可忽视；dispatch 侧却只有 expertNum 行。两边粒度不对称是协议设计使然（dispatch 聚合、combine 逐 token），不要"顺手统一"。
9. **tp=2 硬编码要看见（36 :361 `tpGatherRankId_ = 1 - tpRankId_`、:813 注释）**。官方 TP 域 quick path 只适配了 2，泛化要重写 ReduceScatterTrans。抄代码时把 `1 - tpRankId_` 当通用写法是隐患。
10. **catlass 的 `GemmShape<128,256,512>` L1 tile 与 `MmadAtlasA2PreloadAsyncFixpipe`（11 :202/211-217）**：K=512 的 int8 L1 tile 远大于常规 fp16 的 256——int8 的 L1 密度翻倍允许更大的 K 步，preload 策略因此不同。做 int8 GEMM 直接沿用 fp16 tile 尺寸会低估 L1 容量。
11. **71 号公式外推：`currentM` 截断要区分 `>=` 与 `>`（11 :465-470 与 :573-577）**。GMM1 写的是 `preCurrentmSum + currentM >= maxOutputSize` 时截到 `maxOutputSize - preCurrentmSum`，GMM2 是 `>`。两处语义不同（等于时 GMM1 归零、GMM2 保留），改动一处前必须核对自己是"满窗丢弃"还是"满窗保留"。
12. **零计算专家剪枝是 bitwise AND（36 :850-860）**：新的零专家 mask 用 uint16 与既有 gatherMask `And` 后再 GatherMask 一次。因为 expert mask 与 token mask 可能叠加，直接覆盖会丢掉前面 token 级筛选的结果。

---

## 四、容易想错的（要避免）

### 4.1 反面 A：官方代码里那些"看着别扭但必须这样"的点（照抄时别"修复"掉）

1. **`preloadTimes >= 10` 的魔数（67 :1437-1439 注释"经验值，预载入次数保持10次即可"）**。看起来该改成循环全量预载——不要改，这是冷启动掩盖延迟与 MTE 带宽占用的平衡点。
2. **GMM1 中 `syncLoopIdx` 按 epilogueGranularity 提前 Finalize（11 :518-525）**，而 GMM2 只等一次 `SYNCFLAGV2C`（:599-601）。SwiGLU 分两波与 GMM1/GMM2 交错是刻意的，统一成"一次大同步"会拉长关键路径。
3. **CombineV1/V2 两个版本并存且阈值只有一行（11 :264-266）**。想只留 V2 省代码——不行：decode（m*topK≤4096）场景 V2 的 AIC 调度开销压不住收益。
4. **36 状态清理由消费端执行（combine WaitDispatch :1027-1029 读满即写 0）**，而 dispatch 的 `WaitDispatchClearStatus(:1142-1154)` 也是自清。想改成"发送端下一轮覆盖即可"——不行：等待循环是自旋读求和，脏 flag 会被误读为就绪。配套的 `DataCacheCleanAndInvalid(...CACHELINE_OUT)`（:1366 等）也必须保留，否则对端读不到新值。
5. **67 MSD workspace 固定 64MB（tiling_msd :491）**，不按 shape 精算。看起来浪费——这是换取"singleNSize 由 workspace 反算"（:257）这一简单公式，动态精算反而引入 capacity 约束分支。
6. **`&` 取余必须加括号（11 :2058 注释"使用&对2进行取余比较，运算符优先级需加括号"）**——官方也在这踩过坑，注释专门留了提示。
7. **`isCombineV1` 的名字误导**：V1 是"每专家组间 SyncAll 的老路径"，V2 才是流水化版本，但小 batch 反而选 V1。不要按版本号直觉清理。
8. **36 dispatch `sendToMoeExpTokenCnt_` 与 `activeMaskBsCnt_` 初值都先设成无 mask 值（:896-897）再被 mask 计算覆盖**——直接把变量初始化为 0 再赋值会导致 `activeMaskBsCnt_==0` 提前 return 分支（:905-907）误触发。
9. **67 `ComputeMaxA` 先 Abs 再折叠（:1085-1090）与 ComputeSumA 不 Abs（:1008）不对称**，别"统一"——sum 需要带符号（offset 修正项可为负），max 必须无符号。
10. **窗口 ping-pong 半区分配：dispatch 从后半开始（`+ axisMaxBS_*(axisK_+sharedExpertNum_)*hSizeAlignCombine`，36 :436-438）**，combine 从前半开始（:480-481）。想成"两边都用前半省内存"——dispatch 与 combine 是异步重叠执行的，必须分区。

### 4.2 反面 B：不看官方代码自己写大概率犯的错（踩坑预警）

1. **动态量化忘记 per-token scale 与 int8 数据"尾随存放"的收益**：36 `floatLocalTemp.SetValue(hOutSizeAlign_/sizeof(float), 1.0f/dynamicScale)`（:1056）与 11 `outLocal[cols_].ReinterpretCast<float>()`（:226）都是把 scale 塞进同一输出缓冲一次搬出。自己写往往把 scale 单独一次 DataCopyPad，多一次 MTE3 往返。
2. **还原残差量化时忽略 divFactors 的三层结构**（67 :532-539）：直接按 `c1/127 + c2/254` 合成，漏掉 `HighPrecise` 时第二层是 `1/(127*254)` 的复合系数，误差直接超阈值。
3. **跨卡等待用 int32 flag 自增**：36 全部用 float 1.0f 求和等待（combine :991-1009）——int32 自增跨 cache line 有对齐与扩展性问题，且浮点和可以容忍 `±0.5` 容差统一处理"部分到达"。
4. **`DataCopy` 到远端 window 后不 `DataCacheCleanAndInvalid(CACHELINE_OUT)`**（36 :1027-1029/:1366）：本卡 cache 里的新值不回写，对端永远读旧值，症状是"偶发组合不就绪挂死"，极难定位。
5. **把 expandIdx 三元组当作普通索引数组**：36 :32 `EXPAND_IDX_INFO=3`（rank/token/topk），combine 靠它重放（:862-865）。自己设计时只存 dst_row_idx，就丢失了"combine 侧无权重排、纯按三元组重放"的能力。
6. **Sort 排序结果直接当 rowIdx 用**（对照 11 :117-158）：Sort 指令输出 value 与 index 两路，忘记对 index 再排一次就得到的是"目的→源"而非"源→目的"，gather 方向整个反掉。
7. **NZ 权重的 dstNzC0Stride 忘了按 16 对齐补齐**（67 :1770-1771："NZ trans，n分核后可能搬移不满一个分形，dst需要补齐到16上对齐"），尾块写穿下一分形。
8. **per-channel 复用 per-group 代码**：67 tiling 显式把 A16F8 per-tensor 改写为 per-channel（tiling.cpp :229-233 "A16F8场景per-tensor复用per-channel逻辑"），因为 per-tensor 的 scale 广播模式与 per-channel 相同；反向（per-channel 塞进 per-group 代码）则不行，groupSize==0 与 >0 的 repeat 参数完全两套（anti_quant.h :426-455）。
9. **反量化 scale/offset 的对齐假设**：anti_quant.h 中 scale 的 `src1RepStride = 1`（:92，广播）、`src1RepStride = realGroupCount`（:158，全载）两套 stride 由 `scaleKFull` 决定。自己写常按单一 stride 处理，per-group 尾组直接越界读。
10. **认为 tiling key 位越多越好**：67 的 20 位里有一批 `PLACEHOLDER_0..5`（:79-84）——保留位也是协议的一部分，host/kernel 必须同版本；私自增删位会导致老 tiling 缓存命中错模板（op_cache_tiling 机制下尤其隐蔽）。
11. **多核写共享 count 时逐核原子加**：36 用"每核把 sumOfRecvCnt 重复写 workCoreNum 份再 DataCopy 分隔 stride"（dispatch SyncCntOnCore :1089-1100，`DataCopyParams{workCoreNum, 1, 0, 15}` dstStride=15），一次 MTE3 完成全核分发——比 atomicAdd 循环快一个量级，也避免原子序问题。
12. **window 大小校验只查本端**：36 CheckWindowSize 同时核对 tiling 里记录的 totalWinSize 与 HCCL 上下文实际 winSize（dispatch :318-320），不一致即 fail——通信域配置漂移（如另一个算子改了 hcclwinsize）能在第一时间报错而不是挂死。

---

## 五、与我方可迁移清单（量化融合与 MoE 调度）

> 量化融合与 MoE 调度是当下大模型推理两大主题。以下按"可直接抄 / 需改造 / 借思想"三级列出，行号可回查。

### A. 可直接抄（结构级）

| # | 内容 | 来源行号 | 迁移点 |
|---|------|---------|--------|
| A1 | 20 位编译期 tiling key + kernel 侧 `if constexpr` 精确匹配 | 67 tiling_key.h:86-178, v2.cpp:127-371 | 我们的算子族模板分发 |
| A2 | scale/offset 形状 → QuantType 自动推导（shapeSize==1→per-tensor 等） | 67 tiling.cpp:189-226, 457-505 | 免去用户传枚举 |
| A3 | `AntiQuant` 广播反量化库（per-channel/per-group × trans/not-trans 四象限，BinaryRepeatParams 三套 stride） | 67 anti_quant.h:49-457 | 任何 WxA16 算子的公共底座 |
| A4 | ReduceMaxInplace 原地折叠归约 | 36 :987-1005 | 行内 max 取代两遍扫描 |
| A5 | 窗口 ping-pong 半区 + dataState 记录/切换 | 36 dispatch :436-438 / combine :480-481 | 任何复用 HCCL window 的流水 |
| A6 | 超时探针（50000us 阈值 + 全 rank 广播探针位） | 36 dispatch :1124-1139 / combine :1012-1025 | 多卡算子排障标配 |
| A7 | 每核 sum 重复写 n 份 + stride 分隔一次分发 | 36 :1089-1100 | 替代 atomicAdd 汇聚 |
| A8 | tagged publication（magic 高字节 + 发布/归一对） | 11 :62-66, 694-731 | 窗口复用免清零 |

### B. 需按我们 shape 改造

| # | 内容 | 来源行号 | 改造点 |
|---|------|---------|--------|
| B1 | MSD 多尺度残差量化（因子表、multiScaleTimes、divFactors 双精度档） | 67 :505-542, :1245-1358 | 按我们 H 尺寸重算 v1BaseK=12K 上限与 `singleNSize=16MB/(...)`（:249-262） |
| B2 | MSD 准入边界（m≤64、k>13696 或 n>32000 切 splitK 等） | 67 tiling_msd.cpp:94-168 | 用我们实测吞吐重标定边界值 |
| B3 | 实测 shape 白名单（预载次数表 + 高精度表） | 67 :39-47 | 换成我们目标模型的 6-10 个 shape |
| B4 | c1c2 乒乓合成 + `vectorToCubeSyncCycle_` 容量反算 | 67 :517-530, :1907-1931 | 同步周期随 workspace 预算调整 |
| B5 | W8A8 六合一 pipeline（dispatch→GMM1→SwiGLU quant→GMM2→combine→unpermute） | 11 :226-239, :818-1000 | 先抄 CombineV1（decode）路径，CombineV2 后补 |
| B6 | epilogueGranularity 分波反量化 | 11 :269-272, :518-525, :897-980 | 粒度按我们 expertPerRank 调 |

### C. 借思想（重写实现）

| # | 思想 | 出处 |
|---|------|------|
| C1 | "量化放在带宽贵的那一跳之前"（通信前量化 / L1 载入前残差量化） | 36 dispatch :1008-1057 ↔ 67 MSD |
| C2 | 跨组轮转负载均衡（startCoreIdx 递推） | 11 :487, :533, :638 |
| C3 | 排序 = Sort 指令 + 取负技巧 + 二次排序还原 | 11 :97-162 |
| C4 | 小任务关 L2 cache hint | 11 :476-478 |
| C5 | 通信计数协议分层：dispatch 聚合行 / combine 逐 token 行，粒度不对称是设计而非冗余 | 36 dispatch :947-949 ↔ combine :871-875 |
| C6 | 官方把"算子级收益"与"服务级收益"分账汇报（PR 中 operator −55% vs server INSUFFICIENT_EVIDENCE） | 11 docs/PR-13426.md:47-67 |
| C7 | 窗口布局用常量 + static_assert 锁死，legacy/新布局并存开关 | 36 window_layout.h:11-86 |
| C8 | 弹性伸缩统一入口（elasticInfo 前缀 + rank 重映射查表） | 36 dispatch :279-301 |

### 优先落地建议

1. **先抄 A3+A4+B4**：把我们的 W8A8 GEMM 反量化底座换成 anti_quant.h 四象限库 + 原地归约，收益面最大、风险最小。
2. **再做 B5 的 decode 路径**（CombineV1 + fullload dynamic quant），我们 decode 的 m*topK 通常远小于 4096，正好落在官方验证过的象限。
3. **MSD（B1/B2）仅对 m≤64 的 decode GEMM 试点**：这是官方明确划界的场景，别直接套到 prefill。
4. **多卡排障三件套（A6+A7+C7）先于性能优化上线**：没有超时探针和窗口布局 assert，后面所有调度优化都不可调试。

---

*文档由子代理 k81 产出；行号核对基准：2026-11-17 快照。读取明细见 00_阅读台账.md 追加节。*
