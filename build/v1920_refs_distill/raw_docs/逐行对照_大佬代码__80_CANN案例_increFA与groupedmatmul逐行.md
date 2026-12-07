# 80 · CANN 官方案例库：32-incre-flash-attention 与 29-grouped-matmul 逐行对照

> 对象：`官方参考/_cann_cases_ref/32-incre-flash-attention`（45,634 行）与 `29-grouped-matmul`（30,737 行），官方最优实现。
> 精读范围（单次 Read ≤900 行逐行）：grouped-matmul 读 op_kernel 主链 6 文件（grouped_matmul.cpp 538 / .h 550 / utils.h 325 / quant_mixcore.h 551 / tiling_key.h 353 / antiquant_a16w8_msd.h 前 400 行）+ op_tiling/grouped_matmul_tiling.cpp 2,110 行全量；IFA 读入口 2 文件 + arch32 主分派（前 900 + 尾 116 行）+ arch32/incre_flash_attention_split_Bbn2s2_Us2.h 主链约 1,700 行（类定义/InitTilingData/InitBuffers/Bmm1/Bmm2/Vec1/Vec2/Process/FlashDecode/SysPrefix 全段）+ op_host/incre_flash_attention_tiling.cpp 约 2,100 行（PreProcess/Split 族/CalcInnerSize/CalcWorkSpace/GenTilingKey/RunBigKernelTiling 全段）。**精读合计约 10,700 行，占两库核心代码（去 prompt_flash_attention 附带件/文档/测试）约 55%**；未逐行部分为 preload/preload_dd/preload_mla/paged_attention 四个变体 kernel、allvec_new、ifa_service_matmul_full_quant、infershape/def/aclnn API 与 docs——变体与主模板共享同一调度骨架（已由主模板+arch32 分派表确认为同一族，不影响架构结论）。
> 两个案例文件均为 LF 无需 md5 聚类；各目录内无重复副本。所有行号均为原文行号，实测数字抄原文。

---

## 一、实现方式

### 1.1 29-grouped-matmul：分组矩阵乘（MoE 专家 GEMM 官方参考实现）

**架构图（带行号）**

```
kernel 入口 grouped_matmul.cpp:353-537（11 个模板参数 = 5 dtype + 2 transpose + groupListType
│              + 静态tiling开关 + A8W4/A16W8模板 + AIV:AIC比 + 定轴搬移开关）
│
├─ 编译期 dtype 宏分派 grouped_matmul_utils.h:22-63
│    GMM_QUANT_BF16/FLOAT16(A8W8O16) · GMM_QUANT_INT8/INT32(A8W8O8/32)
│    GMM_A4W4 · GMM_ANTI_QUANT(A16W8/A16W4) · GMM_ANTI_QUANT_A8W4_MSD · GMM_FLOAT
│
├─ 调度层 GMMProcess（grouped_matmul.h:110-280）
│    Init :152-170   blockIdx→coreIdx（GetTaskRation 换算 :156-159）
│    Process :247-280
│      for groupIdx in [0,groupNum):
│        UpdateMnConfig :232-244（w/x/y/scale 各组基址累加；NZ 用 AlignUp16(k)*AlignUp16(n) :235）
│        GetSplitValueFromGroupList :utils.h:248-262（cumsum: offset-preOffset；count 型直取）
│        SetMNConfig :179-230（groupType 0=切M→m=splitValue, k/n 从 nList/kList 取；
│                              2=切K→k=splitValue；-1=不切→m/k/n 全从列表）
│        blockDimM/N = Ceil(m/singleM) × Ceil(n/singleN) :263-264
│        跨组连续核间调度 :266-276
│          curBlock = coreIdx>=count ? coreIdx : coreIdx+coreNum   ← 不让核在组边界空转
│          while(curBlock<curCount) { MNBlockIdxCompute :86-105; MMCompute; VectorCompute;
│                                      curBlock += coreNum }
│          count = curCount % coreNum
│      WaitPreTaskEnd :255 / SetNextTaskStart :279（与前置 pre-tiling kernel 握手）
│    变体 GMMGroupMSparseProcess :284-343（groupList=[e,2]，逐 (groupIdx,splitValue) 跳跃遍历，
│      wBaseOffset 直接用 nAxisBaseOffset 定位 :316-322）
│
├─ 对角线分块序 MNBlockIdxCompute :86-105
│    blockDimM<=5（thresholdDimM :26）→ 行主序 :89-90
│    否则 8×8 超块内对角扫描（thresholdBlockNum=8 :23），mIdx/nIdx 用 LCM 折算 :99-103
│
├─ 计算层 GMMCompute（grouped_matmul.h:348-546）
│    MMCompute :502-546：subBlockIdx!=0 直接 return :503-505（双核片只留主片算 MM）
│      tailN/curSingleM/N 尾块裁剪 :506-514
│      tensorList 寻址 GetTensorAddr :utils.h:239-246（GM 头部 uint64 地址表 *dataAddr>>3）
│      mm.SetOrgShape/SetSingleShape/SetTensorA/B :522-525
│      GMM_QUANT_INT8 时 mm.SetQuantVector(scaleGm[tailN]) :526-533（Cube 内置反量化）
│      blockDimM==1 时 weight 关 L2 cache 提示 :492-496（weight 无复用收益，让 L2 给 X/Y）
│      mm.IterateAll<sync> :544
│
├─ A8W8O16 量化主模板 GMMQuantMixCoreCompute（grouped_matmul_quant_mixcore.h:32-546）
│    CV 分深 4 流水（PIPELINE_NUM=4 :26），Cube/Vector 都在 1:1 或 1:2 双核上跑：
│    MMCompute :176-215（AIC）
│      while(mm.Iterate()) {
│        workSpaceOffset = baseN*baseM*(coreIdx + (cubeNum%4)*coreNum)  :202-203 ← 4 深轮转槽
│        cubeNum>=4 时 CrossCoreWaitFlag(SYNC_AIV_AIC_FLAG) :207-209 ← 限流，Vector 消费一格才写一格
│        mm.GetTensorC(workspace槽) :210; CrossCoreSetFlag(SYNC_AIC_AIV_FLAG) :211 }
│    VectorCompute :218-246（AIV）
│      nDim = Ceil(curSingleN, baseN) :224
│      逐 baseN 块 Dequant :241；每块 CrossCoreSetFlag(SYNC_AIV_AIC_FLAG) 还槽 :243
│    PostCompute :167-173：AIC 收尾时把剩余未消费的槽等完（Min(cubeNum,4) 次 WaitFlag）
│    Dequant :332-379：vecBaseM = ubCalSize/alignBaseN :327；taskRation 分给双 Vector 子片
│      （vecCount % taskRation != subBlockIdx 则跳过 :359-361）
│      DataCopyPad2D 搬 MM 输出 → AscendDequant(perchannel scale) :368/263
│      → PerTokenQuant 行乘 :269-274 → 激活(FASTGELU/RELU/SILU/GELU_TANH :392-406)
│      → Cast 输出（BF16 用 CAST_RINT、FP16 用 CAST_NONE :282-286）
│    PerTokenQuant :294-316：FP32_PER_REPEAT=64 为一个 repeat，行内 repeatStride = alignBaseN*4/32
│    UB 布局：SetPerTokenQuantStaticBuffer :409-454（vecIn/vecOut 各 2 深 ubCalSize，
│      factor 0/2/3 档偏移复用 dequantMiddleResult/sharedTmp/mulsResult/pertokenBrcb/actResult）
│    isBiasEpilogue_ :123-125：bias=bf16 且 scale=fp32/bf16 时 bias 不能进 Cube epilogue，
│      延迟到 Vector 侧 PerTokenQuant 后逐行 Add :310-315
│
├─ A16W8 MSD 模板（antiquant_a16w8_msd.h:23-400+）：伪量化"两步法"
│    STEP=2（:25）：把 fp16 A 拆成高低 int8 两半，2 次 int8 MM 逼近 fp16 MM
│    Process :190-234：PreProcess 先给 Vector 预算出最多 12 组（PREPROCESS_MAX_GROUP :26）
│      的 A 预处理块 :151-174；AIC 在组边界等 SYNC_AIV_AIC_FLAG :211-215
│    singleN 启发式 :132-134：n>=2048 且 n/k>=2 → singleN=1024*Ceil(n/4,1024)
│    TailProcess :177-187：POST_SKIP_ITER_NUM=3 的流水尾专用收尾循环
│
├─ Host tiling grouped_matmul_tiling.cpp（2,110 行全量）
│    TilingGMM 总入口 :2035-2065：A8W4 先试专路 → A16W4 MSD 白名单试专路 → 通用 RunFusionKernelTiling
│    形状/分组解析 Init :422-489（split M/K/NO_SPLIT × 单/多 tensor 九宫格路由 :241-280）
│    base 分档 CalMMTiling :1441-1513
│      baseN：A16W8MSD 且 n>=2048 → BEST_BASEN_MSD；A8W8 单组+调优区间 → BEST_BASEN_QUANT_ONE_GROUP；
│              A4W4 按每组 token>64 分 256/128；切 K 大 M 场景 256/128/64 :1468-1480
│      baseK = L0B/2 / (baseN*dtypeSize) 再 16 对齐 :1482-1486（double buffer 占半 L0B）
│      baseM = min(L0A/2/(baseK*dtypeSize), L0C/(baseN*4)) :1490-1497
│    L1 精算 CalcStepKaKb :1323-1366（预留 bias 4B、A8W8 unitFlag 8B；stepKa/Kb 互除取整对齐）
│    FullLoadK :1298-1321：K 全载 L1 分档（depthA1=K/baseK，iterateOrder=1，singleN=FULL_K_SINGLE_N）
│    TryFullLoadA :595-613 + DynamicTilingSingleN :637-662：先动态 singleN（任务数/核数利用率
│      ≥0.95 EFFECTIVE_TASK_RATIO :64），再试 baseM 全载 A，不行则缩 baseM（+MIN_BASE_M=16 防不均 :655）
│    FindBestSingleNPertoken :720-743：最小化尾圈核数 lastCycleCoreNum
│    FindBestUsedCoreNumOneGroup :745-755：单组任务≤3 圈且余量过半 → 收缩 usedCoreNum
│    IsOutputDisableL2Cache :620-635：输出矩阵 > L2 才关输出 L2（注释 615-618 三条原则：
│      输出默认驻 L2 会挤掉输入命中率/下游算子/超出 L2 时可关）
│    AIV:AIC 比决策 GMMSetTplTilingKey :1045-1102
│      A4W4/antiquantPerformance → 1:2；A8W8：定轴搬移白名单 IsFixedAxisMoveCondition :1022-1039
│      （K∈{2048,7168},N∈{7168,4096},group=4,m∈[128,512]）→ fixedAxis；GELU 或 K≤1024‖K≥2048
│      且 token≥128（IsAivAicRatioTwoRequired :999-1020）→ 1:2；int8/int32 输出 → CUBE_ONLY
│    静态 tiling API 分档 StaticTilingProcess :779-829：A8W8+s-s-s+无bias+无激活+无pretiling+
│      typeM+形状与静态值全等（CheckTilingMatchStaticValue :810-829）→ 编译期 constexpr tiling
│    UB 分块档位 GMMSetUbDivideBlk :1260-1272（按 dtype/量化模式分 6 套 UB_DIVIDE/IO/ALIGN 常量）
│    GMMCalUbSize :913-963：ubCalSize = ubSize/ubDivideBlkNum 对齐；ubBaseN/BK/M 反推
│    workspace：CV 4 深 → 4*baseM*baseN*coreNum*4B :758-777；A8W4 高性能路径另有 workspace 布局 :1823-1834
│
└─ 模板参数声明框架 tiling_key.h:120-352
     ASCENDC_TPL_ARGS_DECL：框架按 dtype 组合预编译出 keylist，每 key 一份 kernel 静态副本；
     groupListType CUMSUM/COUNT/SPARSEM :30-32；A8W4 六种 kernel 模板 :34-39；
     AIV_AIC_RATIO CUBE_ONLY/1/2 :46-48
```

### 1.2 32-incre-flash-attention：增量 FA（decode/QS≤16 场景，含 PA/FD/MLA/伪量化）

**架构图（带行号）**

```
入口 incre_flash_attention.cpp:27-56（extern C 薄壳 → incre_flash_attention_FIAS_arch32）
│
├─ arch32 主分派 incre_flash_attention_arch32.h:194-2016
│    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2) :207
│    巨型 TILING_KEY_IS 分派表 :216-2014（dtype组合 × BNSD/BSH/TND × PA/FD/SHAPREFIX
│      × C1V2/C1V1/CALL/VALL × ATB，数百 key；逐 key 选模板类+模板参数）
│    四大模板族：
│      IncreFlashAttentionAttenSplitBbn2s2Us2  → C1V2/C1V1（GENERAL_OP_IMPL :53-63）
│      IncreFlashAttentionAttenPreload         → CALL（NO_KFC :76-85）
│      IncreFlashAttentionAttenAllVecNew       → VALL 纯 Vector（ALL_VEC :65-74）
│      IncreFlashAttentionAttenPreloadMla      → MLA（:110-121）
│    PREFIX 变体 INVOKE_IFA_GENERAL_OP_IMPL_PREFIX :34-51：
│      先算 shared prefix → SyncAll :46 → 再算用户 prompt 部分 → ProcessSysPrefixCombine :50
│    CUBE 分核小 tiling：__DAV_C220_CUBE__ 时 COPY_TILING_DATA 只取 bmm1/bmm2 TCubeTiling
│      :146-155（AIC 侧不解析全量 tiling data，省 V→C 广播带宽）
│
├─ 主模板 IncreFlashAttentionAttenSplitBbn2s2Us2（split_Bbn2s2_Us2.h:37-4207）
│    编译期常量判型 :84-94：ANTIQUANT=Q/KV 异 dtype；QUANT=int8/int8；
│      POST_QUANT=OUT int8；KVINT4；ANTIQUANT_PER_CHANNEL/TOKEN/CHANNEL_TOKEN 三模式 :78-81
│    Matmul 定义 :378-398：
│      PA 场景 → CFG_MDL_EXCEED_INIT_CALLBACK + bmm1CopyB1/bmm2CopyB1 回调 :382-397
│      非 PA   → CFG_MDL_EXCEED_INIT / CFG_NORM_EXCEED_INIT
│    PA 的 B 矩阵回调 bmm1CopyB1 :137-261 / bmm2CopyB1 :263-376
│      参数打包 64B GM 槽：bIdx/n2Idx/s2BatchOffset/keyAddr 高32/低32/blocktableAddr 高低/
│      slidingFlag/beginOffset（bmm1 :2488-2498；DataCopy 不支持 64 位拷贝 → 高低 32 拆分 :166-176）
│      S_MTE3/MTE3_S 事件对把 UB 数据落 GM 再给 Cube 读 :2500-2508
│      mm.SetSelfDefineData(callBackDataPtr) :2510
│      回调内逐 block table 项拼 B 矩阵：blockIdOffset=seq/blockSize :208-212，
│      尾块裁剪 currentCopyRowCnt=blockSize-offsetInBlock :214-217，
│      bmm1BaseN==blockSize 时整块直拷 :237-239，否则 K 方向 stepKb 次小拷 :241-255
│    UB 预算（注释即预算表 :448-469）
│      inputQue1 32K / inputQue2 16K / outputQue1 32K / outputQue2 8K
│      tmpBuff1 32K + tmpBuff2 32K + tmpBuff3 2K
│      常驻：antiqScale/Offset 4K×2、qAmax/softmaxResAmax/qRowSum/softmaxResRowSum 各 2K+256B、
│      softmaxMax/Exp/Sum 2K×3、PA 回调数据 64B×2
│    Process :3705-3763
│      AIV 且 tmpBlockIdx>=usedCoreNum 直接跳过 :3707
│      for bn2Idx: GetBN2id→GetActualSeqLen→CalculateSUnitSize→ComputeKVPaddingBeginOffset
│        →CalcBN2Offset/Params→UpdateInnerLoopCond :3710-3723
│      curActSeqLenIsZero → continue :3725-3727
│      softmaxMax=-2e38 / softmaxSum=0 初始化 :3730-3731
│      ANTIQUANT 时 QueryPreProcess（Q→int8 量化写 workspace，MSD 前置）:3734-3741
│      for sInnerLoopIdx: CalcSInnerOffsetAndParams → SInnerLoopFunc :3748-3753
│      FLASH_DECODE：SyncAll → FlashDecodeCompute :3756-3762
│    SInnerLoopFunc :3686-3703（增量 FA 主心跳，单轮 s2 块）：
│      SetMMOrgShape → Bmm1Compute → ProcessVec1(softmax) → Bmm2Compute → ProcessVec2
│    Bmm1ComputeCommon :2483-2524
│      SetTail(msdIterNum*gSize, actualSInner, headDim) :2520（GQA 时 M=msdIterNum*gSize）
│      IterateAll<false> + WaitIterateAll + End :2521-2523（全量迭代完再返回，确定性同步）
│    ProcessVec1Inner :3137-3187
│      gSplitSize = 32K/alignSInner，再 min(gSize) :3139-3142
│      逐块 DealBmm1ResBaseBlock / DealAntiq…（per-channel/per-token/混合三分支 :3150-3160）
│      最后一轮写 LSE（FLASH_DECODE→ComputeLogSumExpAndCopyToGm :3172-3178；
│        否则 SoftmaxLseCopyOut :3182-3185）
│    SoftmaxFlashV2Compute :2679-2690：SoftmaxFlashV2<...,true,...>（resume=true），
│      max/sum 常驻 softmaxMaxUb/SumUb 跨轮续算——增量 KV 的 softmax 状态机
│    DealBmm2ResBaseBlock :3210+：sInnerLoopIdx>0 时读回上一轮 vec2ResGm 按 exp(max_new-max_old)
│      重标定合并（running combine，3236-3247+）
│    Bmm2ComputeCommon :2559-2604：KVINT4 且 sInner 奇数时 K+1 补齐 :2592-2597
│    FlashDecodeCombine :2340-2410
│      FlashDecodeCompute :2377-2410：bIdx=blockIdx/kvHeadNum :2379-2380（FD 阶段换分核轴）
│        actualCombineLoopSize = Ceil(curSeq, sInnerLoopSize) :2398
│      CombineSplitKVRes :2340-2375：gSplitSize = min(16K/(8*splitKVNum), 32K/headDimVAlign)
│        双约束取小 :2343-2347；CopyLseIn→ComputeScaleValue→ReduceFinalRes→CopyFinalResOut
│      LSE 合并公式（SysPrefixLseToScales :3885-3924）：Max→Sub(lseMax1-2/tmpMax)→Exp→
│        Mul(lseSum,exp)→Add(两路 sum)→Div 归一；softmaxLseFlag 时 Log+Add 回写 :3916-3923
│    SysPrefix（系统共享前缀）两遍式 :34-51 + :3765-3788：
│      第一遍 prefix（batchSizeQ 批循环算完）→ SyncAll → 第二遍 prompt → 合并时按
│      lse 权重线性组合两路 atten :3846-3882
│
├─ Host tiling incre_flash_attention_tiling.cpp（4,153 行，精读约 2,100）
│    GetNpuInfo :115-145：cvRatio 只允许 1:1/1:2 :137-140
│    SetCoreNum :97-113：balance/CUBE_VIEW_MM 系 → coreNum=aic；其余 → aiv
│    L2 cache 分档 SetL2CacheFlag :336-376：kvSize*typeSize*2 ≥ L2*1.2 → 关 L2（1.2 系数 :367-368）
│    伪量化迭代数分档 SetQuantFlag :657-675：
│      int4 → KVINT4_ITER_NUM；int8 高精度 → HIGH_PRECISION_ITER_NUM / 高性能 → ITER_NUM
│    sInnerSize 三大分档 CalcInnerSize :2580-2656（注释 2582-2589 即设计依据）：
│      非 GQA → 8192；GQA 非伪量化 → 8192（cube 发大块减通信）；GQA 伪量化 → 1024
│      （cube 发小块让 vector 被 mte2 掩盖）；workspace≤32MB 约束下按 g/5 分 8192/4096/2048 :2610-2612；
│      rope → 512；PA blockSize 不整除时向下取整到 blockSize 倍数 :2633-2637
│    分核三模式 Split :1920-1940
│      balanceFD（MLA 大 seq 白名单 :238-278 三组 shape 白名单）→ SplitBalancedFd :2161-2234
│      balance → SplitBalanced :2236-2298
│      常规 → SplitUnbalanced :2300-2335（amla 3buf gMax=512；gqaMtp gMax=128/256 :2304-2306；
│        MLA G 轴切分 :2316-2322）→ IsFlashDecode 则 SplitBNS，否则 SplitBN :2337-2371
│    线段负载模型 GetSeqTilingInfo :1976-2012：每个 batch 负载=s1Outer×s2Outer×n2，
│      总负载/核数=avgS2Length :2007-2009
│    均衡切核 SplitBalancedForEachHead :2086-2116：逐 (b,s1,s2) 线段累加，
│      accum+1 ≥ (currCore+1)*avg 且还有核 → EndSplitForCurrentCore 封核 :2057-2061；
│      只有切在 S2 中间才 kvSplitPart+1（涉及规约）:2034-2036
│    FD vector 侧再均衡 SplitFDMLa :2118-2159：负载上限动态重算
│      loadThr = 剩余负载/剩余核数 :2148，剩余空间装不下一半归约块就换核 :2143
│    稀疏感知分核 SplitBN :2337-2371：actualLenDims>1 且 bn>coreNum 且 seq 不全同 →
│      InitSparseValidArray + SetSparseStartIdx :2359-2367（按实际 seq 长度分核）
│    空 tensor 保底 GetEstimatedLoad :2373-2380（空 batch 计 1，防止被分核优化掉）；
│      ZeroTensorProcess :846-857：sMax=0 → seqSize=1024 占位防 tiling 异常（:849-853 注释）
│    preload 档 GetPreLoadNumAndActCoreNum :2735-2750：CUBE_VIEW_MM=4 / DD=6 / MLA=2
│    workspace CalcWorkSpaceForBmmAll :2752-2783：全部按 preloadNum × actCoreNum 倍乘
│    CalcNumBlocks :3451-3475：C1V1 → aiv=aic=usedCore；否则 aiv=Align(used,2)、aic=(aiv+1)/2 :3466-3469
│    GenTilingKey :3387-3449：modeVal*10^16 + perfMode*10^15 + 10 位组合键 :3436-3444
│    RunBigKernelTiling :3656-3692 主流程；tiling 下沉检测 :3664-3668
│      （actualSeq tensor 存在但 data 指针为空 → isWorkspace=true 下沉）
│
└─ KV cache 增量更新机制（本算子的本质约束）
     KV cache 由框架侧（PA block table）维护，IFA 只做"读端"：
     · 每 sInner 轮只读一段新增 KV（sInnerLoopIdx*singleProcessSInnerSize 起步，Bmm1 :2490）
     · softmax 状态（max/sum）常驻 UB 跨轮续算（Process :3730-3731 初始化一次，
       SoftmaxFlashV2 resume=true :2687-2689），输出侧用 exp(max_new-max_old) 重标定（:3236+）
     · FD（S2 多核）时状态落 GM（lseSumFdGm/lseMaxFdGm :438-439），SyncAll 后按 LSE 合并
       （CombineSplitKVRes :2340-2375）
     · PA 模式 KV 不连续 → B 矩阵回调逐 block 拼装（bmm1CopyB1 :137-261）
```

---

## 二、好在哪里（可学）

### grouped-matmul（G1-G10）

- **G1｜跨组连续核间调度，组边界不空转**（grouped_matmul.h:266-276）：`curBlock = coreIdx >= count ? coreIdx : coreIdx + coreNum; ... curBlock += coreNum; count = curCount % coreNum`。把所有组的分块串成一条全局编号流，核号对全局块数取模推进——上一组剩下的核直接接下一组的第一块。我方 gmm_quant 是每组独立分核，组间小组的核全部空转，这一处 4 行代码是性价比最高的迁移项。
- **G2｜对角线分块序 + 8×8 超块**（grouped_matmul.h:86-105，thresholdBlockNum=8 :23、thresholdDimM=5 :26）：大 blockDim 时按 8×8 超块内对角扫描 mIdx/nIdx（用 LCM :101-102 折算），均衡 L2 命中与冲突；小场景退行主序。注意这是在 kernel 侧逐块即时算的，host 只给 blockDim。
- **G3｜CV 4 深轮转槽流水**（quant_mixcore.h:26, 200-212, 232-244）：`workSpaceOffset = baseM*baseN*(coreIdx + (cubeNum%4)*coreNum)`——4 个 GM 槽轮转，AIC 写满 4 格才 WaitFlag 限流，Vector 每消费一格 SetFlag 还槽；PostCompute :167-173 把收尾未消费的槽等完。不依赖 SyncAll、跨核并行度打满，是 Cube↔Vector 经 workspace 耦合的标准解。
- **G4｜任务利用率驱动的动态 singleN**（tiling.cpp:557-593, 64）：枚举 singleN ∈ [baseN, maxN] 步长 baseN，取 `curTaskNum/AlignUp(curTaskNum,aicNum) ≥ 0.95`（EFFECTIVE_TASK_RATIO :64，注释 :55-63 给出 DSKV3/Qwen3/30B 各机型的实测依据）的第一个解——用"尾圈核利用率"这一单一指标把多目标问题变成一维搜索。
- **G5｜L1 满载分档链**（tiling.cpp:1298-1321 FullLoadK + 595-613 TryFullLoadA + 637-662）：三步贪心——先试 K 全载（depthA1=K/baseK），不行试 A 全载，再不行缩 baseM（+16 防不均 :655）。每步都有明确的容量不等式（:1308-1311、:607）。
- **G6｜静态 tiling API 七条件门控**（tiling.cpp:779-829）：A8W8+s-s-s+无bias+无激活+无pretiling+typeM+tiling 值与静态常量全等（:810-829）才走 constexpr 编译期 tiling（kernel 侧 grouped_matmul.cpp:85-110 的 `GetGmmMatmulApiTiling` 全 constexpr 化）。把"能冻结的都冻结"做到极致，同时严格白名单防止误入。
- **G7｜输出 L2 关闭的三条原则**（tiling.cpp:615-618 注释 + 620-635）：输出默认驻 L2 会挤掉输入命中率→输出超 L2 或下游不依赖时才关；kernel 侧配套 blockDimM==1 时 weight 关 L2（grouped_matmul.h:492-496）。两处 `SetL2CacheHint(CACHE_MODE_DISABLE)` 都有量化依据。
- **G8｜tensorList 的 GM 地址表寻址**（grouped_matmul_utils.h:239-246）：输入 tensorList 实际是 GM 上的 uint64 地址数组，`*dataAddr>>3` 定位后按 index 取址——分组算子传 N 份 tensor 的标准协议，host 无需逐组拷贝地址到 tiling data。
- **G9｜bias epilogue 按 dtype 组合降级**（quant_mixcore.h:123-125, 310-315）：`isBiasEpilogue_ = bias是bf16 && scale是fp32/bf16` 时 bias 无法进 Cube epilogue，自动改走 Vector 侧逐行 Add，host/kernel 用同一个 constexpr 判定（kernel 侧 groupd_matmul.h:453-458 同步判断）。dtype 组合驱动的行为分叉全部编译期决定。
- **G10｜编译期模板参数框架**（tiling_key.h:120-174 + kernel :351-537）：host 声明 11 维模板参数空间，框架按 dtype 组合预编译 kernel 副本集合；kernel 侧全部 `if constexpr` 静态分派，零运行期开销。我方 950 手写模板选择 if-else 链可直接套这个框架。

### incre-flash-attention（I1-I10）

- **I1｜sInnerSize 三大分档 + 设计依据注释**（tiling.cpp:2580-2656）：非 GQA 8192 / GQA 非伪量化 8192（cube 发大块减通信）/ GQA 伪量化 1024（cube 发小块让 vector 被 mte2 掩盖）/ workspace 32MB 约束下按 g/5 分 8192/4096/2048 三档。注释 :2582-2589 把每一档的带宽-算力推理写全——分档不是拍脑袋而是流水失衡方向分析。
- **I2｜softmax 状态机跨轮续算**（split_Bbn2s2_Us2.h:3730-3731 + 2679-2690 + 3236+）：softmaxMax/Sum 常驻 UB 初始化一次，每轮 SoftmaxFlashV2 resume 模式续算；Bmm2 结果逐轮按 exp(max_new-max_old) 重标定合并。增量 KV 场景"只算新增段"的核心机制——不需要重算历史 softmax。
- **I3｜负载均衡分核的线段模型**（tiling.cpp:1976-2012 + 2086-2116）：把 (b, s1Outer, s2Outer, n2) 全展开成线段序列，累加到 `(currCore+1)*avg` 就封核；线段长度真实反映计算量（不是 bn 均分）。只切在 S2 中间才计规约份数 :2034-2036，规约成本显式建模。
- **I4｜FD vector 侧负载再均衡**（tiling.cpp:2118-2159）：规约任务按"剩余空间装不下一半归约块就换核"分配，且每换核后**动态重算负载上限** `loadThr = 剩余负载/剩余核数` :2148——贪心+重算，比静态均分均衡得多。
- **I5｜PA 的 B 矩阵回调协议**（split_Bbn2s2_Us2.h:137-261 + 2483-2510）：PA 场景 K/V 不连续，官方不把 KV 搬到连续 buffer，而是给 Matmul 传 CFG_MDL_EXCEED_INIT_CALLBACK 回调，在回调里逐 block table 项拼 B 矩阵（ND2NZ 直进 L1）；参数打包 64B GM 槽、64 位地址拆高低 32 位（:166-176 注释明说 DataCopy 不支持 64 位）。零拷贝接入 PA 的标准协议。
- **I6｜UB 预算注释表**（split_Bbn2s2_Us2.h:448-469）：每个 queue/tbuf 后面直接标字节数（32K/16K/8K/4K/2K+256B），常驻 vs 轮转分明。总预算一眼可查，改动时不会超 UB。我方所有 kernel 的 InitBuffer 都应带这种注释。
- **I7｜LSE 合并的数值稳定公式**（:3885-3924）：Max→Sub→Exp→Mul→Add→Div 全链在 fp32 UB 上做；softmaxLseFlag 时补 Log+Add 输出 lse。FD/SysPrefix/Vec2 running-combine 三处共用同一公式族。
- **I8｜Cube 侧 tiling 瘦身**（arch32.h:146-155）：`__DAV_C220_CUBE__` 时 AIC 只解析 bmm1/bmm2 两个 TCubeTiling，不广播全量 tiling data——混合核架构下按核裁剪 tiling 解析量。
- **I9｜tiling 下沉检测**（tiling.cpp:3664-3668）：actualSeq tensor 存在但 data 指针为空 → 自动切 workspace 下沉模式，且下沉时 sInnerSize 基块不按真实 seq 修改（:2641-2645 注释解释了 workspace 大小不一致的坑）。host/kernel 分阶段约束一致性的完整处理。
- **I10｜空 tensor 三重保底**（tiling.cpp:846-857 ZeroTensorProcess seqSize=1024 占位、:2373-2380 空 batch 计 1 负载、split_Bbn2s2_Us2.h:3725-3727 curActSeqLenIsZero 跳过）：host 用占位值防 tiling 崩，kernel 用真实长度跳过——"host 假算、kernel 真跳"的分工模式。

---

## 三、不容易想到的（需要注意）

### grouped-matmul（N1-N8）

- **N1｜`count = curCount % coreNum` 的语义**（grouped_matmul.h:276）：count 不是累计块数而是"进入下一组时的全局块号 mod 核数"，配合 :267 的 `curBlock = coreIdx>=count ? coreIdx : coreIdx+coreNum` 实现跨组连续调度。漏掉取模会让组边界所有核空转一轮。
- **N2｜NZ 权重偏移要对 16×16 分形对齐**（grouped_matmul.h:234-235, 317-319）：`wBaseOffset += AlignUp<16>(k) * AlignUp<16>(n)`，不是 k*n。NZ 格式 last two dim 是 16 分形，两组之间偏移必须按分形体积累加；SetWOffset :465-474 还分 transB/NZ/ND 三种步长。
- **N3｜subBlockIdx!=0 直接 return 让 MM 只算一份**（grouped_matmul.h:503-505）：AIC 双核片共享 L0，MM 由主片发射即可；但 Vector 侧 taskRation 分片仍要双片都跑（quant_mixcore.h:359-361 的 `vecCount % taskRation != subBlockIdx` 跳过法）。两个方向的"分片责任"完全不同。
- **N4｜per-token 量化的行乘用 repeat 步长技巧**（quant_mixcore.h:294-316）：`repeatStride = alignBaseN*sizeof(float)/32`，每 repeat 处理 64 个 fp32（FP32_PER_REPEAT :28），行间用 repeatStride 跳行、行内用 64 元素推进——一条 Mul 指令完成 M×N 的逐行广播乘，不用 GatherMask/Brcb 逐元素。
- **N5｜静态 tiling 匹配是"值全等"而非"范围判断"**（tiling.cpp:810-829）：depthA1/stepKa/dbL0A/…九个值逐一与编译期常量比对，base 组合必须恰为 128/256/128。动态 tiling 的输出要"恰好撞上"静态配置才走快路，否则回落——门槛极严但快路收益大。
- **N6｜A8W4 MSD 与 A16W4 MSD 是两套完全不同的拆分**：A8W4 把 fp16 拆 2 份 int8（MSD_STEP=2），A16W4 反而走"逐 group 量化 group=32 + m≤16"的白名单路（tiling.cpp:1582-1626：`kSize/antiquantGroupNum==32 && avgM<=16 && transposeWeight && !hasBias`）。伪量化的最优拆法随 A 侧 dtype 翻转，不能想当然迁移。
- **N7｜定轴搬移是 shape 白名单驱动的旁路**（tiling.cpp:1022-1039 + kernel grouped_matmul.cpp:440-456）：K∈{2048,7168}、N∈{7168,4096}、group=4、m∈[128,512] 才启用 Catlass 定轴搬移路径，且要 `tPipe.Destroy()` 后换 API 体系。官方对极限 shape 的态度是"白名单专用内核"，而非万能模板调参。
- **N8｜双 Vector 的开启条件带负区间**（tiling.cpp:65-67 注释）：小 K（≤1024）或大 K（≥2048）开双 vector 有收益，**中 K 反而因 MTE2 带宽争抢劣化**；单专家 token<128 时 cube 算力不满，开 2 vector 也会劣化（:71-72）。AIV:AIC 比不是越大越好。

### incre-flash-attention（N9-N16）

- **N9｜PA 回调参数要经过 GM 中转而非直接传指针**（split_Bbn2s2_Us2.h:2500-2508）：回调参数（bIdx/地址/s2 偏移）在 Vector 侧打包进 64B UB，经 S_MTE3→MTE3_S 事件对落 GM，再 `SetSelfDefineData(gmPtr)` 给 Cube 读。因为回调执行在 Cube 侧、参数准备在 Vector 侧，两边内存视图不同，必须走 GM+事件同步；64 位地址还要拆高低 32 位（:166-176）。
- **N10｜KVINT4 的 sInner 奇偶补齐**（:2592-2597）：int4 两元素一字节，Bmm2 的 K（=sInner）为奇数时 +1 补齐，否则 SetTail 直接报错。int4 的所有对齐都按 `KVINT4_BYTE_BLOCK` 双倍处理（host :503-505, 511-512）。
- **N11｜FD 合并的 gSplitSize 是双约束取小**（:2343-2347）：`min(16K/(8*splitKVNum), 32K/headDimVAlign)`——LSE 尺寸随 splitKVNum 增大、accumOut 尺寸随 headDim 增大，两个 UB 瓶颈独立计算后取 min，再 clamp 到 gSize。单看任何一个都会 UB 溢出。
- **N12｜PA 分核数量不是核数均分而是 sparse-aware**（tiling.cpp:2354-2367）：`actualLenDims>1 且 bn>coreNum 且 seq 不全同` 才走 SetSparseStartIdx 按 seq 长度加权分核；全同 seq 或单长度时退回 V0 均分。负载感知分核有前提条件，不是默认开启。
- **N13｜prefix 两遍式要 SyncAll 中转 workspace**（arch32.h:46 注释）：`SyncAll(); /* workspace改为每个核单独使用即可去掉此处同步 */`——官方自己标注了这是一个可优化点：共享 workspace 导致的两遍式全局同步，改成每核独立 workspace 即可消除。反面：架构级同步成本要在设计期算清。
- **N14｜antiquant per-channel 优化舍弃 offset 后 LSE 要补回**（:3974-3982 + 2423-2431 + 2446-2454）：MSD 快路里 offset 项被吸收进预处理，输出的 softmaxMax 少了 `qRowSum*scale` 项，输出 lse 时必须 `Muls(qRowSumUb, scale); Add(softmaxMaxUb, qRowSumUb)` 补回——三处（FA/FD/SysPrefix）都要补，漏一处 lse 就错。数学优化动了中间量，所有对外承诺（lse）都要回溯修正。
- **N15｜balance 模式的核数语义翻转**（tiling.cpp:97-113）：balance/CUBE_VIEW_MM 系 coreNum=aic，普通模式 coreNum=aiv——同一个 coreNum 字段在不同 perfMode 下指不同核种，下游 CalcNumBlocks :3458-3469 再换算回去。字段多义必须集中换算，散落各处必错。
- **N16｜bf16 输出用 CAST_RINT、fp16 用 CAST_ROUND/CAST_NONE**（split_Bbn2s2_Us2.h:3933-3937 + quant_mixcore.h:283-286）：两个官方库都体现同一规则——bf16 走四舍六入五成双（CAST_RINT），fp16 走 CAST_ROUND。混用会造成 last-bit 级精度漂移且难复现。

---

## 四、容易想错的（要避免）

### A 类：官方代码自己标注/设计上就有的坑（抄它时别连坑一起抄）

- **A1｜巨型 TILING_KEY 分派表不可维护**（arch32.h:216-2014）：约 1,800 行 if-elif 全展开枚举 dtype×layout×PA×FD×C1V1×SHAPREFIX 组合，每加一个正交维度行数翻倍。grouped-matmul 的 ASCENDC_TPL_ARGS_DECL 框架（tiling_key.h:120-174）证明官方自己也有结构化解法——IFA 这份是历史包袱形态，学协议不学表。
- **A2｜prompt_flash_attention_tiling.cpp 6,209 行塞进同一案例目录**：IFA 案例捆绑了 PFA 全套 tiling，二者共享 FIA 框架但输入形状语义完全不同（PFA 是 prefill S1>1）。复用代码时若按目录整体引入会把 PFA 的 s1 假设带进 IFA。
- **A3｜`KERNEL_TASK_TYPE_DEFAULT` 写了两次**（arch32.h:207 与 :214）：同一入口连续两行相同的任务类型声明，是历史合并残留。任务类型声明应只在入口一处。
- **A4｜POST_SKIP_ITER_NUM=3 的流水尾是隐式协议**（antiquant_a16w8_msd.h:29, 177-187）：TailProcess 假设 MM 流水正好滞后 3 拍，改流水深度（PRE_LOAD 等）必须同步改这个魔数，且无编译期联动。魔数流水参数要和 preload 档位同源定义。
- **A5｜`GET_TILING_DATA_MEMBER_ADDR` 用 offsetof 黑魔法**（grouped_matmul_utils.h:94-97）：`(size_t)(&((tilingType*)0)->member)` 空指针求偏移——依赖 tiling 结构体布局与 GM 二进制严格一致，加成员不重编译就会静默读错位。CONST_TILING 分支 :83-92 才是安全形态。
- **A6｜FindBestSingleN 只对 NZ 格式开放动态分块**（tiling.cpp:581-584）：ND 格式直接 `return baseN_`，注释"暂时只NZ格式开启动态分块"。想迁移动态 singleN 到 ND 场景要自己补 ND 的步长约束（NZ 的 CeilDiv(maxN,i) 恰好满足 baseN 整除，ND 不满足）。
- **A7｜A8W4 perchannel 路径直接 `return ge::GRAPH_PARAM_INVALID; // continue A8W8`**（tiling.cpp:1950-1951）：用错误码当控制流信号，外层 :2047-2052 靠 `!= GRAPH_PARAM_INVALID` 判断是否回落——错误码被赋予第二语义，新增中间状态就会误路由。
- **A8｜IFA 的 `incre_flash_attention_tiling_check.cpp` 1,967 行校验与 tiling 主体耦合**：校验函数与分档逻辑分散两文件，新增分档容易漏校验。官方自己也在演进（tiling_impl.h 单独抽 518 行），说明这种规模的单文件 tiling 已到维护极限。

### B 类：读者容易想错的坑（从代码反推常见误解）

- **B1｜以为 group 到核是静态映射**。实际每核每组的块集合是运行期按 `curBlock` 全局推进的（G1），同一核跨组处理的块数不同。host 只给 coreNum，核间负载均衡完全靠这个全局编号协议——把 group 静态绑核必然失衡。
- **B2｜以为不等长组要 padding 对齐**。实际官方零 padding：splitValue 直读 grouplist（cumsum 型 :utils.h:253-256），`m<=0||k<=0||n<=0` 的组直接 continue（grouped_matmul.h:260-262），偏移量 UpdateMnConfig 按真实 k/n 累加。不等长组的正确姿势是"逐组重算偏移+跳过空组"，不是补零。
- **B3｜以为 CV 流水要 SyncAll 同步**。quant_mixcore 用 CrossCore flag + 4 深槽限流（G3），全程无 SyncAll；SyncAll 只在 SetScheduleMode(1) 批模式模板（tiling.cpp:1099-1101）和 kernel 结尾出现。想当然加 SyncAll 会把 4 深流水串行化。
- **B4｜以为 Bmm1 的 M 维是 gSize**。GQA 时是 `msdIterNum*gSize`（:2520），伪量化把 Q 拆 msdIterNum 份后 M 膨胀；host 侧 mmResUbSize 也按 `msdIterNum` 倍乘（host :2683）。漏 msdIterNum 会 UB 溢出。
- **B5｜以为 softmax 每轮重算**。增量 FA 的正确形态是 resume 状态机（I2），max/sum 跨轮复用；重算历史段的 softmax 不仅慢还会因重新 max 引入数值不一致。
- **B6｜以为 FD 合并就是简单加权平均**。正确公式是 LSE 域合并（I7）：先 Max 再 Exp 再归一，直接对 attenOut 加权平均在 max 差异大时会数值溢出。
- **B7｜以为 tiling key 就是几个 dtype 位**。IFA 的 key 有 10^16 量级的 mode/perfMode 大段偏移（host :3436-3444），低 10 位才是组合键；自己造 key 不留高位段位，后续加模式就得重编全量。
- **B8｜以为 PA 场景先把 KV 拼连续再 MM**。官方零拷贝回调（I5）证明不用拼；把 KV 预拼连续 buffer 既耗 workspace 又多一次带宽，回调协议才是标准解。
- **B9｜以为 antiquant 的 QueryPreProcess 是预处理优化**。它是 MSD 必要步骤：Q 必须先量化成 int8（写 workspace :2017-2110），否则 int8 MM 的 A 侧无法输入。"优化"和"正确性前提"要分清，跳过 QueryPreProcess 不是慢而是错。
- **B10｜以为 workspace 大小只跟 base 块相关**。IFA workspace = preloadNum × actCoreNum × 各级中间量（host :2752-2783），FD 还要加 splitKVNum 份 accumOut；sInnerSize 改一档，workspace 可能翻倍——改 tiling 前先过 CalcWorkSpace。

---

## 五、与我方可迁移清单（grouped-matmul ↔ 电力赛 gmm_quant、eigh grouped 系对照）

| # | 迁移项 | 官方出处 | 对照我方现状 | 动作 |
|---|--------|----------|--------------|------|
| T1 | 跨组连续核间调度（全局块号 mod 推进） | grouped_matmul.h:266-276 | gmm_quant 每组独立 `for(group)` 分核，小组核空转 | 把组间块调度改成全局 curBlock 流，4 行改造，MoE 专家数多时收益最大 |
| T2 | CV 4 深轮转槽 + CrossCore 限流 | quant_mixcore.h:26,200-212,232-244 | gmm_quant Cube/Vector 单槽同步，流水断档 | workspace 切 4 槽（offset=baseM*baseN*(coreIdx+(n%4)*coreNum)），AIC 写满 4 格才等 |
| T3 | per-token 行乘 repeat 步长技巧 | quant_mixcore.h:294-316 | 我方 per-token 用 Brcb 广播后逐元素 Mul | 改 64 元素/repeat + repeatStride 跳行，一条指令替代广播链 |
| T4 | 动态 singleN 按 0.95 利用率搜索 | tiling.cpp:557-593 | eigh 系分档用固定档位表（分档位数有限） | 引入"尾圈利用率"指标一维搜索；eigh 分档、gmm_quant singleN 都适用 |
| T5 | tensorList GM 地址表协议 | grouped_matmul_utils.h:239-246 | 我方多 tensor 输入走 host 拷贝地址进 tiling data | 改 GM uint64 地址表 + `*dataAddr>>3` 寻址，host 侧零拷贝 |
| T6 | 输出/weight 的 L2 关闭量化判据 | tiling.cpp:615-635; grouped_matmul.h:492-496 | 我方无 L2 cache hint 逻辑 | 三条原则照抄：输出超 L2 才关；blockDimM==1 时 weight 关；下游依赖输出时别关 |
| T7 | PA 风格 B 矩阵回调（零拷贝非连续输入） | split_Bbn2s2_Us2.h:137-261,382-397 | eigh/gmm 均假设 B 连续；电力赛 gmm 遇到非连续权重 | CFG_MDL_EXCEED_INIT_CALLBACK + 64B 参数槽 + 64 位地址拆高低 32 位协议整套照搬 |
| T8 | softmax 状态机 resume + exp 重标定合并 | split_Bbn2s2_Us2.h:3730-3731,2679-2690,3236+ | 我方 eigh 无 softmax；gmm_swiglu 有 per-token 激活 | 长序列/分块归约的通用"跨块状态机"模式可迁到任何 running 归约 |
| T9 | sInnerSize 按流水失衡方向分档 + 注释依据 | tiling.cpp:2580-2656 | 我方 tiling 分档有档位无依据注释 | 分档表必须带"cube 发大块 vs 发小块"的失衡推理（伪量化 →小块让 vector 被 mte2 掩盖） |
| T10 | 负载均衡线段分核 + 动态负载上限重算 | tiling.cpp:1976-2159 | eigh 大档 4 块均分；gmm 稀疏 seq 无感知 | 线段累进封核 + `剩余负载/剩余核数` 动态重算，两处都可套 |
| T11 | 静态 tiling 七条件门控 | tiling.cpp:779-829 | 我方全动态 tiling，host 解析开销每核重复 | 高频固定 shape 场景加 constexpr 快路，门槛按"值全等"白名单 |
| T12 | bias epilogue dtype 组合降级 | quant_mixcore.h:123-125,310-315 | 我方 gmm_quant bias 处理按运行期分支 | 改 `constexpr isBiasEpilogue_` 编译期分叉，host/kernel 共用同一判定 |
| T13 | 空 tensor 三重保底（host 占位/kernel 跳过/负载计 1） | tiling.cpp:846-857,2373-2380; kernel:3725-3727 | 我方空 tensor 曾直接崩 tiling | 三层分工照抄：host 假算占位、kernel 真跳、分核时空组计 1 防优化掉 |
| T14 | bf16 CAST_RINT / fp16 CAST_ROUND 的舍入规范 | split_Bbn2s2_Us2.h:3933-3937; quant_mixcore.h:283-286 | 我方 Cast 模式未统一 | 全库统一：bf16→CAST_RINT，fp16→CAST_ROUND/CAST_NONE |
| T15 | UB 预算注释表（每个 InitBuffer 标字节） | split_Bbn2s2_Us2.h:448-469 | 我方 InitBuffer 无预算标注 | 审查式补注释：常驻/轮转分明，总量可一眼核对 |
| T16 | 编译期模板参数框架替代 if-else 分派 | tiling_key.h:120-174 | 我方 kernel 入口手写模板选择链 | 迁 ASCENDC_TPL_ARGS_DECL 声明式框架，新增维度不再指数展开 |

**对照结论**：grouped-matmul 的核心竞争力在"跨组调度协议"（G1/G2/T1）与"CV 槽流水"（G3/T2）——正是我方 gmm_quant 电力赛实现最缺的两块；IFA 的核心竞争力在"增量状态机"（I2/T8）与"负载均衡分核"（I3/I4/T10）——eigh 族的大档分块与 gmm 的稀疏 seq 场景可直接套用。反面教材（A1 巨型分派表、A7 错误码当控制流）提醒：框架化（T16）要趁早。
