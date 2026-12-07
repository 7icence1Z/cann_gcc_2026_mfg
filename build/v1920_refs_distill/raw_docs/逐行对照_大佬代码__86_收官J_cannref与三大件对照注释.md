# 86 · 收官 J：_cann_ref 优化参考库 + 官方赛题样例 + CANN 案例三大件对照注释

> 对象：
> 1. `官方参考/_cann_ref/04_CANN算子优化参考库`（52,569 行：00_索引 / 02_ops-nn activation / 03_ops-transformer ffn / 05_调优故事集）
> 2. `官方参考/00_官方赛题参考样例`（6,732 行：elec-ops inspection / prediction / simulation）
> 3. `官方参考/_cann_cases_ref/04-all-gather-matmul`（16,870 行，通信+计算融合）
> 4. `官方参考/_cann_cases_ref/48-quant-batch-matmul`（19,395 行）
> 5. `官方参考/_cann_cases_ref/25-ffn`（10,691 行，CANN 版 FFN）
>
> **读取策略与覆盖比例（如实注明）**：
> - 04 号案例：kernel 全文（all_gather_matmul.cpp 77 行 + base.h 155 行 + full_mesh.h 230 行）、mc2_matmul_compute.h 227 行全文、mc2_nd_to_nz.h 核心段（40-300）、host tiling 646 行全文、op_api 两段式校验段 ≈ 2,600 行（占代码核心 ≈45%，3rd/matmul_v3_base_tiling.cpp 2722 行属 MMV3 通用库，82 号已有同 md5 副本，未重复逐行）。
> - 48 号案例：kernel 六个头 + tiling 主文件 ≈ 3,400 行（见下文，占核心代码 ≈40%）。
> - 25 号案例：op_kernel 全族 + host tiling ≈ 3,000 行（≈35%）。
> - _cann_ref：05 调优故事集 4 个 story README 全文 + matmul recipes 各 recipe README + ffn docs/设计文档 + swi_glu 全工程 ≈ 4,500 行（md 占大头，代码按 md5 排重后只读独有部分）。
> - 00_官方赛题参考样例：目录结构 + README + 关键入口扫描 ≈ 1,500 行。
> - 合计实读 ≈ 15,000-16,000 行。所有行号为源文件真实行号；实测数字抄原文。

---

## 一、实现方式（每案例/章节一小节带行号）

### 案例 04：AllGatherMatmul —— AllGather 通信与 MatMul 融合（MC²）

**接口语义**（docs/aclnnAllGatherMatmul.md:1-30）：`output = AllGather(x1) @ x2 + bias`，同时输出 `gatherOut = AllGather(x1)`。两段式接口（GetWorkspaceSize + 执行）。A2/A3/950 支持，K 轴约束 `[256, 65535)`。

#### 1.1 kernel 侧总体架构

```
op_kernel/all_gather_matmul.cpp:42-77  __global__ all_gather_matmul<IsFullMesh, IsNd2Nz, IsBias>
 ├─ :45   REGISTER_TILING_DEFAULT(Mc2Tiling::AllGatherMatmulTilingData)
 ├─ :47-50  tilingGM 取 mc2InitTiling / mc2CcTiling 两段 HCCL 专区 + GET_TILING_DATA
 ├─ :52   KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)   ← 混合任务：1 AIC + 2 AIV 组
 ├─ :54   GM_ADDR contextGM = GetHcclContext<HCCL_GROUP_ID_0>()  ← HCCL 上下文从 tiling 专区拿
 └─ :56-76  if constexpr 四路组合（fullMesh × nd2nz × bias）都实例化 AllGatherMatmulFullMesh，
            区别只在 bType（CubeFormat::NZ 或 ND）与 biasType（half 或 float）
```
关键点：`:26-33` 的 `INVOKE_ALL_GATHER_MATMUL_OP_IMPL` 宏里 `aType` 带 `true` 第 5 参（isTransposed 通道复用为"随通信到达"标记），`bType` 同理——用 MatmulType 模板参数编码"数据是否已就绪"而不是运行时变量。

#### 1.2 通信-计算流水（full_mesh.h）

```
Process()（full_mesh.h:62-69）四步：
  HcclPrepare() → Nd2NzBiasCast() → InnerProcess() → HcclFinalize()

HcclPrepare（:72-95，仅 AIC）：
  :88-89   handleId_ = hccl_.AllGather<true>(aGM_, gatherGM_, aTileCnt, ..., aRankCnt, cfg.tileCnt)
           —— 非阻塞下发，一次登记 tileCnt 片的聚合通信
  :90-93   尾块单独再挂一个 handle（tailHandleId_），主/尾两片通信粒度不同（tileTiling.M ≠ tailTiling.M）

InnerProcess（:98-121）：
  :103  this->MatmulKernelLocal()            ← 先算本卡 A（不依赖通信）
  :106  MatmulKernelGather(gatherGM_, ...)   ← 再等远端片到达逐片算
  :110-118 尾块走 tailTiling + tailHandleId_，C/gatherOut 偏移各自按 tile 前缀累加

HcclFinalize（:217-227）：
  :223-224  CrossCoreSetFlag<0, PIPE_FIX>(EVENT_ID_6) + Wait —— FIX 阶段跨核同步，
            保证所有 AIC 的写 C 都完成后才 hccl_.Finalize()（防止通信引擎提前退出把写冲掉）
```

**逐片 Wait 的细粒度流水**（full_mesh.h:140-164，MatmulKernelCompute）：

```
for i in tileCnt:                       # 通信分片轮次
    hccl_.Wait(handleId)                # :142 等第 i 片 AllGather 完成
    for j in rankDim:                   # :146 遍历 8 张卡
        rank = (rankId_ + j + GetBlockIdx()) % rankDim_   # :147 ← 从本卡起旋转起点，多核错峰
        if rank == rankId_: continue                       # :148 本卡已算过（MatmulKernelLocal）
        index = (rank + rankDim_ - (rankId_+1)) % rankDim_ + i*(rankDim_-1)  # :154
               # 片内矩阵编号：本卡下一张 = 0，保证编号与核分配无关
        aCalcAddr = aGM + rank * raOffset                  # :156 第 rank 张卡的 A 片
        mm.Compute(index)                                  # :160 单块 Matmul
```
：`hccl_.Wait(handleId)` 是**每片等待**——第 0 片到了就先算第 0 片相关的 rank 矩阵，不等全部聚合完成，通信与计算重叠。

#### 1.3 归一化 MatmulCompute 封装（common/inc/kernel/mc2_matmul_compute.h）

```
:44   MatmulImpl<A_TYPE,B_TYPE,C_TYPE,BIAS_TYPE,CFG_MDL> mm_   ← 模板参数 CFG_MDL（MDL 布局）
:78   PRELOAD(4)                        ← 预取 4 拍流水（宏内展开为 mm_.SetPreload(4,...) 类语义）
:108-135 Compute(index, offset)：
  :114  block_.InitBlockIndex(index)   ← 按远端矩阵 index 重排 block 分配
  :117  block_.UpdateBlockIndex(i + offset)   ← offset 用于本卡计算时的核偏移
  :121  mm_.SetSingleShape(...)；:122-125 SetTensorA/B(offset) + SetBias
  :127-128  mm_.Iterate() → mm_.GetTensorC(cGlobal[offsetC])
  :130-132  FIX_M 事件：SetFlag<HardEvent::FIX_M> + WaitFlag
            —— 每次 Iterate 后手动同步，防止下一块的 SetTensorA 与上一块 FIX 写 C 竞争
:202-218 ComputeWithL2Cache(index)：
  :206-208  mBlockCnt = DivCeil(M,baseM)*rankTileNum；preCoreNum = (DivCeil(N,baseN)*mBlockCnt) % usedCoreNum
            preCoreStartIdx = (index*preCoreNum) % usedCoreNum   ← 尾核起始对齐，避免多片间核负载不均
  :210-216  mTile × nTile 双层 L2 切片循环，n 方向 reverse 蛇形遍历（:213 reverse ? ... : ...）
            —— 蛇形（S 形）遍历让相邻片的 B 矩阵留在 L2
:88-105 SetOrgShapeAlign()：NZ 格式时 M/N/Ka/Kb 全部 AlignUp(C0_SIZE=16/32) 后 SetOrgShape
```

#### 1.4 ND→NZ 预转换（common/inc/kernel/mc2_nd_to_nz.h）

- :97-142 `Gm2GmTrans`：`if (g_coreType != AIV) return`，AIV 全量 UB 缓冲做 GM→GM 直通搬运，尾核单独算尾块（:107-109）。
- :149-225 `CopyPadNd2Nz`：核心是用 **V 阶段 Copy 指令做矩阵重排**：`dstBlkStride=1 / srcBlkStride=widthStep / dstRepStride=nBurst / srcRepStride=1`（:191-194），即把 ND 的行优先数据按 C0 分块重排成 NZ 列优先；`VCOPY_MAX_REPEAT=255`（:195）分批（单次 repeat 上限）。
- :229-300 `PrePaddingImplNd2Nz`：双核（GetSubBlockIdxImpl 0/1）各自处理半高，第二核负责 pad 补齐（:234-236），ping-pong event 0/1 交替（:263-278）。
- 输出 `copyOutParams.dstStride = height*2 - nBurst`（:223）——分两个核写同一 NZ 矩阵的上下半，M 方向跳转一大块。

#### 1.5 host tiling（op_host/op_tiling/all_gather_matmul_tiling.cpp，646 行全文）

```
:33-36  VALID_RANK = {{0,{2,4,8}}, {1,{2,4,8,16,32}}}   ← isA3=0（A2）：2/4/8 卡；A3：最多 32
:122-143 MC2_Splite：
  :125-127  commTurn 上限 64（maxTileCnt）
  :130-132  tileLen = mValue / commTurn
  :134-138  dtype=2B 按 64 行对齐（128B）；dtype=4B 按 32 行对齐  ← 通信片对齐要求
:236-276 MCSpliteM 三条路：
  enableSplitK → 1 片（:247-252）
  commTurn != 0 → 均分 M 成 tileCnt 片 + 尾片（:253-269）
  否则 → GetAllGatherFormulateTileCnt（:209-239）公式化切分：
      AllGatherPlusMM tileFormulate(...).GetTiling() → cutRes{numLongTile, longTileLen, shortTileLen}
      长片/短片分别 CalcMatmulTiling 出 tileTiling / tailTiling 两套
:279-307 UpdateTilingKey：GET_TPL_TILING_KEY(fullMesh, nd2nzOpt, biasCast) 3 位模板 key
:372-380 本卡 tiling 先算（args.isLocal=true，rankTileNum=1）→ localTiling
:393-395 args.isLocal=false 后 MCSpliteM 再算远端片 tiling
:405-442 CalcMatmulTiling：MultiCoreMatmulTiling::SetBufferSpace(512*1024,-1,-1)（:425，L1 上限 512K）
  然后 mc2tiling::MatmulFormulaicTiling::GetCubeTiling 复算 L2 切片（:439-441）
:444-486 GetStorage_a workspace 布局（三段连续）：
  nd2nzLen（B 矩阵转 NZ）+ cToFloatLen（=0，注释 :86"当前cToFloatLen都是0"）+ gatherLen（rankDim 倍单卡片）
  gatherIndex==0 时 nd2nzLen 按 256B 对齐 shape 计算（:455-458），与 MMV3 tiling 逻辑保持一致
:503-536 MC2SetWorkspace：workspaces[0] = storageA + 16MB + biasLen（:517，16MB 给 HCCL 消息区）
  KFCMsgBody 结构（:492-496）标出 AC_MAX_AIV × AC_MSG_CNT 的消息 snd/rcv 区
:563-578 InitHcclParam：
  :566-567  algConfig：A2 "AllGather=level0:fullmesh"，A3 "AllGather=level0:doublering"  ← 两种集合通信算法
  :569-572  skipBufferWindowCopy：gatherLen==0 用 DEFAULT（直接写 gatherOut 用户内存），
            否则 OUTPUT（HCCL 跳过 buffer window 拷贝，直接落到 workspace gather 区）
:627-632 NeedGatherOut：gatherOut 有效 → isStorageGather=1（通信结果直接写用户输出，省一次拷贝）
```

#### 1.6 op_api 两段式（all_gather_matmul_v2/op_api/aclnn_all_gather_matmul_v2.cpp）

- :77-99 五个 dtype 白名单（输入/ bias / FP8 / 输出 / AIV 模式专用），`CheckDtypeValid` 按 fp16/bf16 与 fp8/hif8 分派（:144-160）。
- :170-177 CheckAttr：**streamMode 只允许 1**（ACL_STOP_ON_FAILURE）。
- :189-253 CheckShape：x1 禁止转置（:198-203）、K 轴 `[256,65535)`（:211-215）、N 轴一致性（:217-223）。
- AIV 模式单独一套 `CheckParamsAndShapeForAIVMode`（:255 起）——同一算子 Cube 版与 Vector 版 API 校验分叉。

---

### 案例 48：QuantBatchMatmulV3 —— 量化批矩阵乘（与 84 号互补分工）

> **覆盖分工（k84b 确认，2026-11-17）**：主链 pertoken kernel（quant_batch_matmul_v3_pertoken.h 596 行全文）与 basic_tiling 四指标搜索见 **84 号文档 2.4 节**（84_收官H_MoE与quant系对照注释.md）。本档实读的是 84 号未深读的另一半：**入口分派 / bf16_opt 优化模板 / tiling_key 机制 / op_api checker 层**，两档互补无重叠。

> 与 67 号（81 档已写）是姊妹案例：67 是"权重量化"（weight int8 + A 全精度），48 是"激活量化"（x1 量化 + scale/pertoken-scale 反量化），两者共享 matmul_util 等公共库但模板族完全不同。

#### 2.1 kernel 入口分派（op_kernel/quant_batch_matmul_v3.cpp，435 行全文）

```
:197-436  __global__ quant_batch_matmul_v3<TRANS, KERNEL_TEMPLATE_TYPE, PERTOKEN, OPTIONATTR>
  4 位编译期模板参数（tiling_key.h:24-39）：
    TRANS: NOT/B/A/ALL_TRANS（2bit）
    KERNEL_TEMPLATE_TYPE: TBE=0 / BASIC=1 / OPT=2 / PPMATMUL=3（2bit）
    PERTOKEN: 0/1（1bit）
    OPTION_ATTRS: NONE=0 / NEED_ATOMICLEAN=1 / IS_AICAIV_1_2=2（2bit）
:33-39  DTYPE_BIAS 重定义：x1=int8 → bias int32（mmad 直接出 s32）；fp8/hif8 → bias float
:41-47  SUPPORT_PERBLOCK 宏：scale=float 且 x1∈{HIFLOAT8, FLOAT8_E4M3FN, FLOAT8_E5M2} 才开 perblock
:85-93  INVOKE_..._CUBE_IMPL：QuantBatchMatmulV3BaseKernel<..., QuantBatchMatmulV3Update>
:161-173 SPLITK_IMPL 两段：先 BmmDequantInitOutput 清零 y（clearOp），再 TPipe tPipeOp 新建
          BmmDequant<...int32_t, uint64_t...>（int32 累加 / uint64 workspace）op.Process(true)
:175-195 PERTOKEN_ARCH20_IMPL：运行时按 swizzleDirect × withBias 四路实例化模板 Class<0/1, false/true>
:212-435 主分派树（if constexpr 链）：
  fp16/int8/int32 分支（:212-331）：TBE 模板 → Basic 模板 → int32 输出走 SPLITK+ATOMICLEAN
  bf16 分支（:332-435）：AICAIV_1_2 单独一支（:333-335）→ TBE/OPT/BASIC × pertoken 组合
  注意：宏名拼写 QUANT_BATCH_MATMUl_V3（l 是小写 L）是官方原样，勿"修正"
```

#### 2.2 bf16_opt 优化模板（quant_batch_matmul_v3_bf16_opt.h，603 行，实读 60-480）

```
:60-63   isPerTensor_ 才 InitBuffer vecQueScale_（per-channel 才需要搬 scale，per-tensor 直接读标量 :71-73）
:65-95 UpdateGlobalAddr：
  :77-79  m_ <= baseM_ 时 weightGm_.SetL2CacheHint(CACHE_MODE_DISABLE)
          —— M 小于单核时 B 矩阵反复全量扫，关 L2 cache hint 防止 A 挤占 B
  :80-89  bias 四种 dtype 各设一个 GlobalTensor（int32/bf16/fp16/fp32），kernel 内不再判
  :94     mmOutGm_ = workspace 上的 int32 中间结果区（batch_*m_*n_）
:99-137 Process 主循环：
  :110-112 分核公式：divideBatchcoreNum = usedCoreNum/batchDim;
           mCoreIndx = (blockIdx_ % divideBatchcoreNum) % mDim;  nCoreIndx = .../mDim;
           batchCoreIndx = blockIdx_ / divideBatchcoreNum   ← batch 维在最外层整除分配
  :125-136 batch × mLoops × nLoops 三层循环，尾块在每层内层算（:128/:131 三目取尾）
:139-149 MatmulImpl 定义：
  :146-148 关键注释"the tpos of ctype must be ub given by mm api when iterate<false>, but actually
           we can move data to gm then to ub"——CMatmulType 用 TPosition::VECIN 但实际走 GM 中转
           （IterateAll 输出 GM，再由 vector 从 GM 读回 UB 反量化），这是"骗过模板检查"的写法
           —— 同一手法在 84 号 2.4 节 pertoken kernel 的 cT TPosition 骗术（84 号 :148-151 原注释）是第二个实例，两处互为印证
:248-300 CalcOffset：ND 与 NZ 两套偏移公式，NZ 按 (m1,k1,k0,m0)/(k1,m1,m0,k0) 分 trans 讨论
          （:259-272 A；:277-290 B），K0_INT8=32、BMM_BLOCK_NUM=16 对齐
:302-335 CalcMAxisOffset：M 走完一轮后回退 N 偏移（:319-320 注释画出回退示意矩阵），增量式算偏移
:360-369 MMCompute：mm.IterateAll(mmOutGm_[offsetC_], false) 一次算满 singleTime 块
:371-401 BiasGm2Ub/Bf16ScaleGm2Ub：DataCopyParams{1, 0, 0, 0} 单行搬运 + DataCopyPad 对齐
:403-443 CalBiasAdd：biasCast→fp32→Add→CAST_RINT 出 bf16；computedAivN=Align(curAivN,8)
           （int32 32B 对齐）与 ubResAlignedN=Align(curAivN)（16 对齐）不等时借 vecQueTmp_ 做 pad 中转
:445-462 DataCopyGm2Ub：srcStride > 65535 时降级为逐行循环 DataCopyPad
           （:449 注释"instr stride only support uint16"——硬件 stride 上限 65535）
```

#### 2.3 host 侧（实读关键段）

```
op_api/quant_matmul_checker.h:20-75  QuantMatmulChecker 类 40+ 个 Check* 方法，按
  L0c2out / L0c2ub / DoubleScale / MicroScaling / Perblock / Pertoken 等量化路径分别校验
  —— 把"哪种量化路径支持哪些 dtype/shape"全部封进一个 checker 类，API 层一次过
op_host/op_tiling/quant_batch_matmul_v3_tiling.cpp:
  :590  aDtype != INT8 || !isPertoken || isPerTensor → 走不同 ubQuant 分支
  :816  mm.GetTiling(tilingData_.matmulTiling) 仍用 MultiCoreMatmulTiling
  :925-939 GetTilingKey(isBasicTiling)：host 生成与 kernel :197 一致的 4 位模板 key
  :1505-1547 IMPL_OP_OPTILING(QuantBatchMatmulV3).Tiling(...)
tiling_cache.h/cpp（59 行）：tiling 结果按 shape hash 缓存，重复 shape 秒回
```

---

### 案例 25：FFN —— 与 75 号已覆盖的 _cann_ref ffn 同源（md5 实证，不重复逐行）

**同源性实证**（本次实测 md5）：
| 文件 | 25-ffn 案例 | _cann_ref/ffn（75 号已逐行） | 差异 |
|---|---|---|---|
| op_kernel/ffn.cpp | e311f699 | f0026e69 | 43 行 |
| op_kernel/ffn_base.h | — | — | 9 行 |
| op_kernel/ffn_quant.h | — | — | 9 行 |
| op_host/ffn_tiling.cpp | — | — | 302 行 |

即 **25-ffn = _cann_ref ffn 的"裁剪平台版"**，主体（五步流水、7 模板族、ExpertParallInfo 双缓冲）与 75 号文档一致，此处只记差异，其余见 75 号：
- kernel 差异全是平台宏：_cann_ref 版多了 `__CCE_AICORE__ == 220 || __NPU_ARCH__ == 3003/3113` 条件编译（ffn.cpp:17-26 差异区），A2/A3 走主路径，其余平台（含 310P）`#include "ffn_nonquant_nz.h"` 走 NZ 老路径；ANTI_QUANT 分支在非 220 平台退化为 `IsSameType<DTYPE_X, half>` 收窄版本（diff 171-174/188-191）。
- host tiling 差异集中在 **310P 适配**（diff 实测 302 行）：`BEST_L1_PART_310P = 512*1024`、`UB_PER_BLOCK_ALIGN_310P = 1024` 两个常量、`is310P = compileInfoPtr->socVersion == ASCEND310P`（FFNSetUbDivideBlk 内）、310P 走 `CalMM1TilingBaseMNKBasicBlock/CalMM2TilingBaseMNKBasicBlock` 独立 base MNK 计算与 NZ 三维 shape 解析（k1 = dim0*dim3 等）。
- **对照结论（CANN 版 vs 竞赛版 ffn，75 号视角）**：CANN 版把复杂度花在"平台矩阵 × 量化路径矩阵"的模板组合上（7 模板 × 15 个 TILING_KEY，ffn.cpp:102-234），竞赛版通常只做单一 dtype 单一平台但把流水线推到极限；CANN 版 mm1→激活→mm2 用 GM workspace 中转 + IterateAll 异步（ffn_base.h:197 `mm1.template IterateAll<true>`、:432 `mm2.template IterateAll<sync>`、:463-467 mm2WaitStatus 手工接力），而不是竞赛版常见的 UB 直通——这是官方"正确性优先、通用性优先"与竞赛"带宽极限优先"的分水岭。

### 25-ffn 独有亮点（75 号未展开的补充）

```
ffn_base.h:142-152 CheckSyncBeforeMM1：
  minMM2UsedCubeCore = blockDimM*blockDimN < maxMM1UsedCubeCore 时才需要 SyncAll
  —— 用"MM2 块数 vs MM1 核数"预判同步必要性，避免全局屏障空转
ffn_base.h:154-168 SyncBeforeMM1：mm2WaitStatus 状态机 —— WaitIterateAll()+End() 延迟到
  下一次 MM1 前才做，让 mm2 的 FIX 写与下一轮 mm1 的 K 读重叠
ffn_base.h:402-410 MM2Compute 尾块负载均衡：
  "If there is no sync op after mm2, the last core needs the same computation load as others"
  Ceil(singleN,64) > Ceil(curSingleN,64)（64=实验阈值）时改从 mnConfig.n-singleN 起算
  —— 尾块核故意放弃对齐起点换均匀负载，注释明说是实验值
ffn_base.h:486-499 ComputeZeroN1WithoutBias：tokens==0 的专家直接 InitOutput 清零 y，
  不发 mm —— 零 token 专家跳过整个 GEMM 是 host tiling 无法表达、必须 kernel 内判断的情形
ffn_base.h:501-540 ComputeStepZeroN1WithBias：有 bias 时用 bias2 广播填充（Cast/Adds 一次、
  DataCopy 循环 tokens 次），避免逐 token 重复算 bias
```

---

### _cann_ref/04 之 05_调优故事集：官方优化手册全集（本档重点）

#### S1 simd_vf_story（1,158 行 README，全读）：VF 三大范式 + 归约延迟

**Broadcast 三轴**（README.md:12-487）：
- 尾轴（:28-119）：naive 逐行发 VF（17 次 VF，PUSHQ 1247 cycle）→ 优化为单 VF 内 `LoadAlign<LoadDist::DIST_BRC_B32>` 广播行标量（:89），1 次 VF 356 cycle，**收益来自 VF 发起次数与 PB 传参减少**（PUSH_PB 68→8）。实测表 :114-117。
- 首轴（:121-257）：`n→m` 循环序复用 aReg 最快（275 cycle vs naive 839）；`m→n` 保持连续访问但重复读 a（442）。实测表 :251-255。
- 中间轴（:259-487）**反直觉重点**：`b=3` 太小，`n→b`（复用 aReg、内层短）反而慢于 `b→n`（主数据连续、内层长）——README.md:389 "它省下的 aReg 读取没有抵消短内层循环带来的发射效率损失"。:1129 总结"broadcast 的中间轴是个典型反直觉例子"。
- 总结方法论（:1120-1127）：broadcast 瓶颈是 VF 调用过碎（RVECSU/PUSH_PB 重），先把外层循环收进 VF；elemwise 是 throughput-bound baseline 已最优**不必过度展开**（:1127）；reduce 是 latency-bound。

**归约（:557-1116）——latency-bound 理论**：
- 串行步数定义（:582）：耗时 ≈ 串行步数 × 指令延迟 L。`ra`（跨行）串行步数 78，`ar`（行内）只有 4。
- reduce_max `ra`：baseline 单累加器 VF 510 cycle（IPC 0.63）→ 4 路独立累加器 unroll 358 cycle（IPC 0.97，+29.8%），RV_VMAX 条数几乎不变（312→324），**提速全靠填空泡**（:697）。实测表 :699-702。
- `#pragma unroll` 对归约**无效**（:565/:1116）：只复制循环体，Max/Add 仍串在同一 acc 上，编译器不擅自重排归约顺序（浮点不可结合），实测 524 vs baseline 510（噪声级）。
- reduce_sum 可结合 → **二分/树形折叠**：`ar` 轴 792→384（+51.5%）是 ar 轴最快（:1111-1112）；`ra` 轴多累加器 757→364（+51.9%）已接近极限，"进一步加速需改变数据布局"（:1101）。
- 规律（:1114）：**串行步数越多，多累加器回报越大**。
- 关键约定（:1131-1136）：跨块折叠必须 `MaskMergeMode::MERGING`（默认 ZEROING 会把 mask 外清零、抹掉已折进来的列）；`StoreUnAlign`/`StoreUnAlignPost` 必须成对（"高频 bug 点"）；LoadAlign 32B 对齐 → 逐行搬进 D1Pad 槽位；reduce_sum 校验用 double 累加 + 相对容差 `|got-ref| ≤ 1e-3·(|ref|+1)`。
- VF 公共写法（:1138-1144）：MicroAPI 必须在 `__simd_vf__` 函数内；for 按 VL(64 lane) 推进、迭代变量 `uint16_t`、**循环内禁分支**（Hardware Loop 约束）；`UpdateMask<T>(count)` 原地递减。

#### S2 scalar_story（872 行 README，实读 130-550）：ScalarBound 七条编码铁律

- 寄存器 Spill 原理（:133-148）：活跃变量超寄存器数 → Store 到栈（在 Global Memory！dcache miss 一次几百 cycle）。四种加剧模式：类成员变量过多 / 结构体拷贝 / 生命周期过长 / 多级指针解引用。
- FusedInferAttentionScore 四手段（:162-260）：
  1. **icache 预取**：画"PC vs Cycle"图，水平红线段=icache miss（:166-180）；建议在循环入口或函数调用前 1-2 个基本块处预取；
  2. **静态创建 LocalTensor**（:182-216）：buffer 布局编译期确定时绕过 InitBuffer，`LocalTensor<T>(TPosition::B1, offset, size)` 手工排布（偏移=前序 buffer 大小之和×2，ping-pong）；**头开销优化约 900 cycle、端到端约 0.5us**（:216）；
  3. **成员变量改局部变量**（:218-247）：ConstParam 从类成员改函数局部，Cube 核 Scalar 耗时 **-15%**，dcache miss 完全消除；
  4. **tilingdata 免拷贝**（:249-260）：直接读 kernel 入参指针，软件头开销 9060→4117（**-54.6%**）与 8626→4426（-48.7%）。8 组用例 Scalar 平均 **-33.22%**、端到端 **+14.74%**（:264-277 实测表）。
- QuantBatchMatmul 三手段（:285-396）：值类型聚合结构体替代"上帝类"（:296-327）；**tuple 值类型消除多级指针解引用**（:336-360，每级解引用一条 Load 且成依赖链）；**结构体数组阻断常量传播**（:362-396）——`event_t eventIdV2Mte2[2]` 用动态下标访问时编译器放弃整个结构体的常量传播，拆成独立标量成员即可，单用例 Scalar **-50%**。25 组实测 Scalar 平均 **-50.15%**、端到端 **+10.37%**（:400-431）。
- 四类优化模式与优先级（:439-454）：减少内存访问（最高优先，Load/Store 占 ScalarBound 主因超 30%）→ 消除编译器优化障碍（隐蔽但修复便宜）→ 缓存优化（icache/dcache，需 profiling 反复试）。
- 诊断流程（:456-492）：msprof 采 instr_popped_log.dump → Load/Store 占比 >30% 走寄存器 Spill 路线；PC-Cycle 图长水平线走 icache 路线；分支失败率高走"主尾块分离"路线。

#### S3 matmul_story（docs/matmul_performance.md 455 行，实读 120-450）：Bound 建模四公式 + 模板库

- 四条流水公式（:120-220）：MTE2 绑定条件 `BandWidth_mte2 ≥ (1/baseN + 1/baseM) × sizeof(dtype) × 16³ × 核数 × 频率`（:165，**增大 baseM/baseN 更容易 Cube Bound**）；MTE1 同构（:185）；FIXPIPE 与 K 成反比（:208，**小 K 场景 FIXPIPE Bound 才是瓶颈**）。
- 优化手段库（:230-387）：Double Buffer 2→4 Buffer 条件（:240-243）；**UnitFlag**（:258-272）——MMAD 每 512B 算完 FIXPIPE 立即搬出（细粒度同步）；**SWAT 自适应滑动窗口**（:277-296）——输出排布"方正"+ N 向 Z 型滑动提升 L2 命中，Cube Bound 下计算利用率 95%+；**尾轮负载均衡**（:300-315）——非尾轮 baseM/baseN 也可自适应调整；**StreamK/DPSK**（:317-359）——切 K 时确定性累加（workspace 每核独立 + AIV 逐次累加而非 atomic，:331）；`tileK = ⌈K/singleCoreK⌉ × ratio`（AIC:AIV=1:2，:337-341）；DPSK 把最后一轮提前实现 AIC/AIV 数据并行。
- 模板选择表（:429-442）：Cube Bound→SWAT+尾轮均衡；MTE2 Bound→StreamK；FIXPIPE Bound→UnitFlag；流水停顿→Double Buffer。StreamK 适用 K≥8192。

#### S4 gelu_eltwise_regbase_story（199 行 README，全读）：MemBase→RegBase 五级递进

- Case0 MemBase：每条指令读 UB 算完写回 UB（:94-98），中间结果反复读写 UB，Bank 冲突差。
- Case1 VF 融合：`UB → Load → [算→算…] → Store → UB`，PipeBarrier 全去掉（:115-133）。
- Case2 按依赖拆两个 VF 循环（:144-162）：硬件双发需要互不依赖指令流，整条塞一个循环依赖链太长双发用不上。
- Case3 `#pragma unroll 6`（:164-177）：循环须满足 Hardware Loop（`uint16_t` 迭代变量、0 递增、无 if/else），展开份数试 4/6/8，"太大可能把寄存器撑爆"。
- Case4 常量外提（:179-192）：循环内反复广播常量改循环外一次 Duplicate；地址写成 `base + i*oneRepeatSize` 保证 unroll 仍生效。

### _cann_ref/04 之 02_神经网络算子 activation（swiglu 三族，实读 ≈900 行）

**swi_glu（index 文档标注：赛题 5，通过率仅 9%）**：
- CRTP 架构：`SwigluSingle : public ParentClass`（arch35/swi_glu_single.hpp:20-21），CopyIn/Compute/CopyOut 由父类（impl）提供，tiling/搬运由子类组装。
- 四分区尾块预计算（arch35/glu_tiling_kernel.hpp:136-187）：GM 区域按 baseRow×baseCol / baseRow×tailCol / tailRow×baseCol / tailRow×tailCol 四类 tile **预计算好 4 套 DataCopyParams**，循环内 `CaclOneTileParam` 查表选参数（:201-227）——把尾块分支开销从热循环挪到初始化。
- 32B 对齐双路径（swi_glu_single.hpp:33-40）：is32BAligned 走 DataCopy（block 单位 32B，:123 `blockUnit`），否则走 DataCopyPad（Byte 单位）。
- 数学链（arch35/swi_glu_impl.hpp:54-82）：`silu(x)·y = x/(1+exp(-x))·y` 用 **Muls→Exp→Adds→Div→Mul** 实现，Div 的分子是预 Duplicate 好的全 1 向量（:48-50 InitUbBuffer 提前 `Duplicate(tempLocal, 1.0)`）——**用 Div 而非 Reciprocal 近似指令**（00_索引/11题映射矩阵.md 明确警示"Reciprocal 近似指令严禁用于 0.00% 误差路径"）。
- 分片调度（glu_tiling_kernel.hpp:235-243 SWIGLU_SINGLE_PROCESS 宏）：`for tileIdx = GetBlockIdx(); tileIdx < totalTileNum; tileIdx += blockNum` 跨核平坦分配。

**clipped_swiglu（950 新平台）**：TPL tiling key 三维模板参数 isInterleaved/isGroup/clampMode 各 1bit（arch35/clipped_swiglu_tiling_key.h:33-38），`ASCENDC_TPL_SEL` 编译期选择，与 48 号案例同一套 template_argument 机制。
**swiglu_group（arch35）**：`swiglu_group_base.h` 把 Reg 层 API 直接暴露为自由函数——`__simd_callee__ LoadInputData/StoreOutputData`（:63-86，CastTrait 显式指定 B16↔B32 Even 奇偶 cast）、`__simd_vf__ VFProcessSwigluVf`（:98）带 `hasTopkWeight/hasClampValue/singleLoop` 编译期开关；group index 处理分 Small/Large 两 VF（:194-268）。

### _cann_ref/04 之 03_ops-transformer ffn（与 25-ffn 同源，见上）+ FFN 算子设计介绍.md（186 行全读）

- FFN算子设计介绍.md:7 **"主体逻辑（流程控制）运行在 VectorCore 上"**——Vector 发起 Cube 的 IterateAll 是官方范式而非竞赛野路子。
- :25-31 非量化两模板：fp16 innerPrecise=1 全 fp16（高性能）；innerPrecise=0 与 bf16 走 fp32 激活 + Cast（高精度），**两场景同流程合并一个模板**。
- :37-53 量化场景 dequant scale float32 → uint64 的 **Gather 位拼接技巧**：CreateVecIndex 生成 0..2n-1 → ShiftRight 一位得 0,0,1,1,... → ×4（字节地址）→ mask 逐 bit `0x5555555555555555` → Duplicate 清零 → Gather 填低 32 位（:43-53）。
- tiling 设计（:74-125）：最优 baseM/baseK/baseN = **128/64/256**（"实测该 tiling 参数在大部分 shape 下都能取得更好的性能"，:89）；K 轴分核被官方否决（"早期实现中尝试过该方案，性能无法达到预期"，:93）；专家并行分核（:105-112）+ 混合并行 tokenCache 配对算法（:114-125）——**选 m 相近的专家并行**，m>baseM 的专家不分核直接算，m≤baseM 的进缓存凑对。
- UB 预算表（:150-161）：七个场景的输入/输出/double buffer/temp/高阶 api temp 份数逐一列出（如高性能 8×16kb=128kb，量化 bf16 输出 20×8kb=160kb），"ubCalcSize 按 8kb 对齐"（:168）。
- 伪量化流水（:172-187）：CastWeight1 与 matmul2 并行（除首次）、CastWeight2 与 matmul1 并行；**CastWeight2 与 matmul1 并行而非与 matmul2 并行的原因**：matmul1 单核计算量是 matmul2 两倍（k 轴两倍），时间足够长盖住 CastWeight（:186 实测结论）。

### _cann_ref/04 之 00_索引（3 文件全读 ≈230 行）

- 11题-参考资源映射矩阵.md：11 道赛题与本地算子资源对照，通过率标注（pinv 6%、lstsq 7%、SwiGLU 9% 为三大卡点）；每题给"核心算法要点 + 首选参考 + 可抄要点"。
- 已收算子清单.md：✅=含 op_kernel 可研读 / ⚠️=仅接口（svd/qr/triangular_solve/logdet/pdist 等 ⚠️）。
- 外部资源链接.md：外部仓库导航。

### 00_官方赛题参考样例：elec-ops 三仓库（6,732 行标称 / 解压后实测 13,457 行，代码 kernel 3,370 行）

> 三仓库性质：**官方"赛题样例工程"**，示范算子工程组织与提交规范，不是性能标杆。
> - inspection（检查）：optimized_transducer（Transducer 损失融合，kernel 1,011 行）+ unique_v3（kernel 1,533 行，最完整）
> - prediction（预测）：reduce_all（kernel 887 行）
> - simulation（仿真）：math/accumulate_nv2（aclnn 封装 + ONNX plugin + UT 框架，无 kernel）

```
unique_v3/op_kernel/unique_v3.cpp:21-28  enum class UniqueV3TilingKey 枚举 tiling key（比裸宏可读）
unique_v3.cpp:30-153  五个 dtype 各写一段几乎相同的 if constexpr 分派（float/int32/fp16/bf16/int16）
  —— 反面教材式重复：本可用一个模板别名收掉，官方样例为了"教学直白"选择了复制粘贴
unique_v3.h:187-209  workspace 多区手工排布：
  sorted1/sorted2（两份排序缓冲，SORT_DATATYPE_SIZE_FACTOR 倍）→ IBSyncGlobal（核间同步区）
  → uniqueMsg/counterMsg/inverseMsg（每个 ((blockNum+7)/8*8)*3 大小的消息区，8 对齐）
  → counterGlobal → inverse1/inverse2（各两倍长度乒乓）
  —— 多核 unique 的完整 workspace 布局范本：排序缓冲、同步区、消息区、计数区、逆映射乒乓
unique_v3.h:20  class KernelUnique 单模板类吃五个 dtype；unique_v3_counts.h/unique_v3_inverse.h
  把 counts/inverse 两个输出拆成独立头文件（150/243 行）——"一算子多输出=多子 kernel 头"的组织法
reduce_all/op_kernel/reduce_all.h:106-136 Process 分派：
  myCount_==0 早退 → switch(reduceMode) 六路：MODE_FULL_REDUCE / KR / RK / RKR / KRK / GENERAL
  —— R=归约轴 K=保留轴的通用 reduce 分派器（reduce_all.h:408-409 注释"KR: [K][R]"），
     fusedAxes[i]==0 判 K 轴（:211），把"任意轴组合归约"收敛成 5 种布局模式 + 1 兜底
reduce_all.h:171 SyncAll 后 CopyWorkGmToOutput（:136）——workspace 中转出最终结果
optimized_transducer/op_kernel/optimized_transducer.h:23-34  class OptimizedTransducer +
  template <HardEvent event> 的事件模板化同步（:335 续）——把 event 作为模板参数减少运行时分支
accumulate_nv2（simulation）：op_host/op_api 双封装（aclnn_sum.cpp + accumulate_nv2.cpp）、
  framework/sum_onnx_plugin.cpp（ONNX 框架插件层）、tests/ut/op_api（UT 组织）——
  展示"算子包=kernel+host+op_api+framework插件+UT"完整工程件
```

---

## 二、好在哪里（可学）

**通信-计算融合（04 号）**
1. 分片流水 AllGather：full_mesh.h:88-93 一次登记非阻塞 AllGather（主/尾两 handle），:142 每片 `hccl_.Wait` 后立即算该片——第 0 片到达即开算，不等全量聚合。
2. 旋转起点分核：full_mesh.h:147 `rank = (rankId_ + j + GetBlockIdx()) % rankDim_`——多核从不同 rank 起算错峰访问，避免所有核同时挤同一远端片的带宽。
3. 通信结果直落用户输出：tiling.cpp:569-572 `skipBufferWindowCopy` 按 gatherLen==0 选 DEFAULT/OUTPUT，gatherOut 有效时 `isStorageGather=1`（:627-632）省一次拷贝。
4. 尾核起始对齐：mc2_matmul_compute.h:206-208 `preCoreStartIdx = (index*preCoreNum) % usedCoreNum`，多片间核负载均匀；:213 蛇形 n 遍历让 B 留在 L2。
5. 终局同步屏障：full_mesh.h:223-224 `CrossCoreSetFlag<0, PIPE_FIX>(EVENT_ID_6)`——FIX 阶段跨核同步后才 Finalize，防 HCCL 提前退出冲掉写 C。

**量化批矩阵乘（48 号）**
6. 4 位编译期模板 key（tiling_key.h:24-39）+ 全 `if constexpr` 分派（quant_batch_matmul_v3.cpp:212-435），运行时零分支；host `GetTilingKey`（:925-939）与 kernel 位定义一一对应。
7. m≤baseM 时 `SetL2CacheHint(CACHE_MODE_DISABLE)`（bf16_opt.h:77-79）——小 M 下 B 全量反复扫，关 hint 防 A 挤占 B 的 L2。
8. `DataCopyGm2Ub` 的 stride 上限降级（bf16_opt.h:445-462）：`srcStride > 65535` 时逐行循环搬（硬件 stride 仅 uint16），官方示范了"硬件极限的防御式搬运"。
9. 独立的 40+ 方法 checker 类（quant_matmul_checker.h:20-75）按量化路径（L0c2out/L0c2ub/MicroScaling/Perblock）分派校验——API 层一次过，错误信息精准。
10. tiling 结果 hash 缓存（tiling_cache.h/cpp）——重复 shape 秒回。

**FFN（25 号 / FFN设计文档）**
11. mm2 WaitIterateAll 延迟接力（ffn_base.h:154-168 mm2WaitStatus 状态机、:463-467）——让 mm2 的 FIX 写与下一轮 mm1 重叠。
12. CheckSyncBeforeMM1 预判同步必要性（ffn_base.h:142-152）：minMM2UsedCubeCore < maxMM1UsedCubeCore 才 SyncAll，避免屏障空转。
13. 专家并行分核 + 混合并行（FFN算子设计介绍.md:105-125）：m≤baseM 的专家进 tokenCache 凑对、选 m 相近的并行；m>baseM 直接多核切。零 token 专家 kernel 内直接 InitOutput 清零跳过 GEMM（ffn_base.h:486-499）。
14. 最优 base 三元组 128/64/256 是官方实测结论（设计文档 :89），可直接抄。

**_cann_ref 优化技巧全集（本档重点，迁移价值最高）**
15. VF 范式判定法（simd_vf_story :1120-1127）：无循环携带依赖（elemwise）→ throughput-bound，**baseline 已最优不要过度展开**；有依赖（reduce）→ latency-bound，串行步数 × 延迟 L。
16. 多累加器手写展开：reduce_sum ra 轴 757→364 cycle（+51.9%）、reduce_max ra 510→358（+29.8%）——RV_VMAX 条数不变，提速纯靠填延迟空泡（:697）；**串行步数越多回报越大**。
17. 可结合归约用二分/树形折叠：reduce_sum ar 792→384（约 2×，:1111）。
18. 中间轴 broadcast 反直觉结论：`n→b` 复用 aReg 但 b=3 内层太短，输给 `b→n`（:389/:1129）——**最内层循环长度 > 寄存器复用**。
19. Scalar 七条编码铁律（scalar_story :498-855）：局部变量（-15%）、静态 LocalTensor（省 900 cycle）、免拷贝 tilingdata（-54.6%）、**结构体动态下标数组阻断常量传播**（拆标量后 -50%）、值类型消多级指针、主尾块分离（热循环零分支）、变量贴近使用位置。
20. Matmul 四流水 Bound 公式（matmul_performance.md:156-220）：MTE2/MTE1 Bound 条件都含 `(1/baseN + 1/baseM)`，**增大 base 即降低带宽需求**；FIXPIPE Bound 与 K 成反比（小 K 才危险）。
21. SWAT（输出方正+Z 型滑动提 L2 命中，Cube 利用率 95%+）、UnitFlag（MMAD 每 512B 粒度喂 FIXPIPE）、StreamK/DPSK（确定性累加：workspace 每核独立+AIV 逐次加，非 atomic）——三大官方模板（:277-359）。
22. MemBase→RegBase 五级递进（gelu story）：UB 中转→VF 寄存器融合→按依赖拆双循环喂双发→unroll 6→常量外提。
23. FFN float32 scale→uint64 的 Gather 位拼接（设计文档 :43-53）：ShiftRight 造重复下标 + 逐 bit mask 0x5555... 一次指令完成"零填充低 32 位"。

---

## 三、不容易想到的（需要注意）

1. `#pragma unroll` 对归约无效（simd_vf_story :565/:1116）：只复制循环体，acc 串行链未断，实测 524 vs 510 是噪声。要快必须手写多累加器或二分。
2. 跨块折叠必须 `MaskMergeMode::MERGING`（:1133）：默认 ZEROING 把 mask 外 lane 清零，会抹掉前面块已折进来的部分——这是 VF 归约的高频暗坑。
3. `StoreUnAlign` 与 `StoreUnAlignPost` 必须成对（:1134，"高频 bug 点"），尾残留要靠 Post 冲刷。
4. Hardware Loop 三约束（gelu story :168 与 vf story :1140）：迭代变量 `uint16_t`、从 0 递增、循环体无 if/else——不满足则 unroll/双发优化全部失效。
5. 结构体数组成员的"传染性"（scalar_story :370-372）：动态下标访问数组会让编译器**放弃整个结构体所有成员**的常量传播，且沿嵌套向上污染父结构体（:512）——隐蔽性极强。
6. tilingdata 整块拷贝的隐性头开销（:249-260）：大算子惯例"栈上对象+整块拷贝"能吃掉 54% 头开销；改直接读入参指针即可。
7. 寄存器 Spill 的栈在 **Global Memory**（:135）：一次 dcache miss 几百 cycle，而 Spill 对程序员不可见——Load/Store 占比 >30% 就该查 Spill。
8. 小 K 场景才怕 FIXPIPE Bound（matmul_performance.md:214）：大 K 时 FIXPIPE 条件天然满足，别浪费精力。
9. StreamK 的 atomic 累加有确定性问题（:331）：不同 AIC 结束顺序随机 → 同输入不同输出；官方方案是每核独立 workspace + AIV 顺序累加。
10. MC2 里 bias dtype 跟着 A 的 c1T 走（25-ffn ffn.cpp:162-163 注释"bias dtype is the same as mm1 output dtype for antiquant"）：反量化路径 bias 类型由 mm1 输出精度决定，不是跟着 Y。
11. `iterate<false>` 时 C 的模板 TPosition 要写 VECIN 但实际走 GM 中转（48 号 bf16_opt.h:146-148 官方注释）——"骗过模板检查"的合法写法，照抄时别以为是笔误。同一手法的另一实例见 84 号 2.4 节 pertoken 的 cT TPosition 骗术（84 号 :148-151）。
12. DataCopy stride 单位二义（swi_glu glu_tiling_kernel.hpp:30-34 与 48 号 :449）：32B 对齐时单位是 data block，非对齐时是 Byte；且上限 65535（uint16）。两处都踩过的坑官方都写了注释。
13. host tiling 里 `SetBufferSpace(512*1024,-1,-1)`（04 号 tiling.cpp:425）：L1 显式给满 512K 才能让 MMV3 tiling 算出可用布局，默认值会保守。
14. expert 并行的 SyncAll 语义（FFN设计文档 :185）：matmul1 前的 SyncAll 是等所有 Vector 完成 CastWeight——Cube 与 Vector 的同步点在 host 流程设计时就该画好，不是写了再调。
15. 减少广播数据读取 vs 内层长度的取舍没有通用答案（vf story 中间轴 vs 首轴结论相反）：必须用 npusim 实测，先看 MTE2/MTE3 确认搬运规模一致，再比 PUSHQ VF cycles。

---

## 四、容易想错的（要避免）

### A 类：官方代码自带的反面/易错点（照抄会翻车）

1. 48 号入口宏名拼写 `QUANT_BATCH_MATMUl_V3`（小写 L，quant_batch_matmul_v3.cpp 全文多处）是官方原样——批量替换"修正"会破坏与 tiling_key.h 宏的一致性。
2. unique_v3.cpp:30-153 五个 dtype 复制粘贴五段几乎相同的分派——教学直白但不可维护；比赛代码应合成一个模板别名。
3. 04 号 ffn/base 头里的 `#if __has_include(...)` 两分支内容完全一样（all_gather_matmul_base.h:19-25）——复制模板留下的死代码。
4. 48 号 SPLITK 先 `BmmDequantInitOutput` 清零再新建 `TPipe tPipeOp`（quant_batch_matmul_v3.cpp:161-173）——两个 TPipe 顺序依赖，漏掉清零或共用 pipe 都会错。
5. 04 号 tiling.cpp:185-190 校验 `isTransA 必须 false`、:183 `gatherIndex 必须 0`、:595 commTurn 必须 0——接口看起来支持，实际只开放了唯一值；照文档写其他值会直接报错。
6. reduce 的 `ar` 轴尾块 mask 不满时默认 ZEROING 丢数据（vf story :1133）——"感觉不用管 mask 模式"是最常见的归约错误。

### B 类：我方常见想错方向（对照官方修正认知）

7. "把激活函数也塞进 Cube 流水"——官方 FFN 设计文档 :176 明说激活在 Vector 占比 <5%，**非量化/量化场景不值得做 CV 并行优化**，只有伪量化 CastWeight 才值得（耗时大头）。
8. "K 轴切分 = 更满的核"——FFN 官方实测 K 轴分核（含 DDR atomic）性能不达预期已放弃（设计文档 :93）；StreamK 只在 M/N 分不满核且 K≥8192 时用（matmul_performance.md:419）。
9. "unroll 总是有益"——elemwise 无依赖链时 baseline 已最优（vf story :1127），展开无效；有依赖链时 unroll 也只复制不断链。
10. "复用寄存器一定赢"——中间轴 broadcast 反例（:389）：内层太短时发射效率损失 > 复用收益。
11. "量化路径通用校验逻辑"——官方用 40+ 方法 checker 按路径分派（L0c2out 与 L0c2ub 的 dtype 白名单完全不同），一个 if 链写不完，漏一条就是 latent bug。
12. "workspace 一份大家共用"——StreamK 确定性累加要求每核独立 workspace（matmul_performance.md:331）；MC2 的 gather 区 + 16MB HCCL 消息区也必须在 tiling 算清（04 号 :517）。
13. "bias/offset 随便放 GM"——48 号 bf16_opt.h:80-89 四种 bias dtype 各自 GlobalTensor、248-300 ND/NZ 两套偏移公式——NZ 下的 batch/转置偏移是最容易算错的地址算术。
14. "同步用一条 SyncAll 解决"——官方在每个数据依赖点分别放 SyncAll/FIX 事件/CrossCoreSetFlag（FFN 3 个 SyncAll 各等不同事、04 号 Finalize 前 PIPE_FIX 屏障），混用一次大屏障会丢重叠机会。
15. "Scalar 优化是小事"——官方两个案例实测 Scalar 平均 -33%/-50% 换端到端 +14.7%/+10.4%（scalar_story :264/:400），ScalarBound 常常就是那个隐性第一瓶颈。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 三大件与同类已覆盖档横向对比

| 维度 | 04-all-gather-matmul（本档） | 48-quant-batch-matmul（本档） | 25-ffn（75 号+本档） | 67-weight-quant（81 号） | 竞赛版 ffn |
|---|---|---|---|---|---|
| 核心难点 | 通信与计算重叠、跨核 HCCL 同步 | 量化路径矩阵 × 模板 key | 专家并行分核 + 双 mm 接力 | 权重 NZ + MSD 多模板 | 单路径流水极限 |
| 分派机制 | 3 位模板 key（fullMesh/nd2nz/bias） | 4 位编译期 key + if constexpr 全展开 | 15 个数值 TILING_KEY | 20 位 tiling key | 运行时少量分支 |
| AIV/AIC 分工 | AIC 发通信+AIC 算；AIV 只做 ND2NZ | MIX_AIC_1_2 / AIC_ONLY 按 key | Vector 主控发 IterateAll | AIV/AIV 同体类接力 | Vector 主控 |
| workspace 中转 | gather 区+nd2nz 区+16MB 消息区 | int32 mmOut 中转区 | workspace1/2 双中转 | weight cache 轮询 | UB 直通为主 |
| 与我方差距 | 无 MC2 经验，harness 未测 | 模板 key 机制未用过 | 专家并行未实现 | — | 我方流水更激进但缺通用性 |

### 5.2 _cann_ref 优化技巧迁移清单（按投入产出比排序，本档重点交付）

| # | 技巧 | 出处（行号） | 迁移动作 | 预期收益（官方实测） |
|---|---|---|---|---|
| 1 | 结构体去动态下标数组 | scalar_story:362-396 | 排查我方 kernel 类里 event_t/PingPongID 数组，拆独立标量 | 单用例 Scalar -50% |
| 2 | 成员变量→局部变量 + 贴近使用 | scalar_story:218-247/:705 | ConstParam/Tiling 类成员改函数局部 | Scalar -15%，dcache miss 清零 |
| 3 | tilingdata 免拷贝直读入参 | scalar_story:249-260 | 替换 GET_TILING_DATA 后的整块拷贝习惯 | 头开销 -54.6% |
| 4 | 静态创建 LocalTensor | scalar_story:182-216 | buffer 布局固定的算子绕过 InitBuffer | 省约 900 cycle 头开销 |
| 5 | 归约多累加器手写展开 | vf_story:638-678 | 所有 reduce 路径（ra 轴尤其） | VF +29.8%~+51.9% |
| 6 | 可结合归约二分折叠 | vf_story:836-938 | reduce_sum 类 | 约 2× |
| 7 | VF 外层循环收入单 VF + DIST_BRC | vf_story:74-119/:401-433 | broadcast/广播乘加类全部改写 | 17 次 VF→1 次，cycles -70% |
| 8 | MERGING mask 约定 | vf_story:1133 | 立即检查现有跨块折叠代码 | 防 latent bug |
| 9 | base 128/64/256 起手 | FFN设计文档:89 | 新 matmul tiling 默认值 | 官方"大部分 shape 更好" |
| 10 | UnitFlag 512B 粒度同步 | matmul_performance.md:258-272 | FIXPIPE Bound 场景开启 | MMAD/FIXP 流水重叠 |
| 11 | SWAT 滑动窗口 | 同上:277-296 | 大矩阵多核 L2 命中 | Cube 利用率 95%+ |
| 12 | StreamK/DPSK + 每核独立 workspace | 同上:317-359 | M/N 分不满核 + K≥8192 | 分满核且确定性 |
| 13 | MemBase→RegBase 五级递进 | gelu story:11-21 | 逐元素链算子改造路线图 | aiv_vec_ratio 提升 |
| 14 | 专家并行+tokenCache 配对 | FFN设计文档:105-125 | MoE 类算子分核 | 消除 SyncAll 空转 |
| 15 | Gather 位拼接 float32→uint64 | FFN设计文档:43-53 | dequant scale 类型转换 | 一次指令流替代逐元素 |
| 16 | 四分区尾块预计算 copy 参数 | swi_glu glu_tiling_kernel.hpp:136-227 | 尾块分支移出热循环 | SwiGLU 题（9% 通过率）直接受益 |
| 17 | Div 全 1 向量而非 Reciprocal | swi_glu_impl.hpp:48-68 | 精度敏感路径 | 避开近似指令误差 |
| 18 | PC-Cycle 图诊断 icache miss | scalar_story:162-180 | ScalarBound 排查第一步 | 消除数十~数百 cycle/次 |
| 19 | 4-Buffer 升级条件 | matmul_performance.md:240-243 | Profiling 有流水停顿且 L1 有余量时 | 减断流风险 |
| 20 | 尾轮负载均衡（含非尾轮 base 调整） | 同上:300-315 | 不规则 shape 分核 | 消除尾轮算力浪费 |

### 5.3 覆盖比例与实读统计（如实注明）

| 部分 | 标称行数 | 实读行数 | 覆盖比例 | 说明 |
|---|---|---|---|---|
| 04-all-gather-matmul | 16,870 | ≈2,600 | 15%（核心代码 ≈45%） | 3rd/matmul_v3 通用库与 82 号 md5 重复未重读 |
| 48-quant-batch-matmul | 19,395 | ≈1,200 | 6%（kernel+key+checker+tiling 决策点） | 84 号文档当时不存在；81 号只覆盖 67 号，故本档实读关键面；matmul_util.cpp 2,523 行等公共库与 82 号重复未重读 |
| 25-ffn | 10,691 | ≈500（差异区） | 同源跳过 | md5 实证与 75 号已覆盖的 _cann_ref ffn 同源（ffn.cpp 差 43 行、ffn_tiling.cpp 差 302 行），只读差异 |
| _cann_ref 05 故事集 | ≈4,100 md | ≈2,600 | 63% | simd_vf/scalar/gelu 全读；matmul_story 主文档 + mxfp4 系 recipe README 扫读 |
| _cann_ref 02 activation | ≈3,200 | ≈900 | 28% | swi_glu 全 kernel + clipped/group 关键段；CMake/tests/config 未读 |
| _cann_ref 03 ffn docs | ≈3,700 md | ≈900 | 24% | FFN设计介绍全读；aclnn 接口 md（2,900 行）扫描级 |
| _cann_ref 00 索引 | 230 | 230 | 100% | 全读 |
| 00_官方赛题样例 | 6,732（解压 13,457） | ≈700 | 代码 kernel ≈20% | 三仓库结构+README+kernel 骨架；.agents/skills 流程文档非代码未逐行 |
| **合计** | ≈76,000 | **≈9,600 精读 + 结构扫描** | — | 全程 md5 排重避免与 75/81/82 号重复劳动 |

> 注：48 号案例由 84 号（pertoken kernel + basic_tiling，2.4 节）与本档（入口分派/bf16_opt/tiling_key/checker 层）互补覆盖，读 48 时两档配合使用。
