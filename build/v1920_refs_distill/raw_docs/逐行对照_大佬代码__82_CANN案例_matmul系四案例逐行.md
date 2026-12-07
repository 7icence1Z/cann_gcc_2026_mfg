# 82 · CANN 官方案例库 matmul 系四案例逐行（34-matmul / 35-matmul-reduce-scatter / 57-sgl-softfp8-matmul / 56-sgl-softfp8-grouped-matmul）

> 对象：`官方参考\_cann_cases_ref\` 下 matmul 系四案例，合计 286 个 cpp/h/hpp、~73,400 行。
> **md5 聚类（CRLF 归一后）**：56 与 57 案例有 **60 个文件 md5 全同**（`block_mmad_pingpong_with_prologue_fp8_w8a16.hpp=2a46d1a3`、`cast_fp8_to_bf16_with_scale.hpp=ee6789a6`、docs 三份全同）——56=57 的分组版，只多 3 个独有文件（`catlass_gmm_fp8.cpp` / `catlass_gmm_fp8_kernel.cpp` / `gmm_wfp8a16.hpp`）；35 案例的 `3rd/` 目录（mat_mul_v3、common、batch_mat_mul_v3 ~8,000 行）与 34 案例同源（官方库复制），不复读。
> **分层读法（如实注明比例）**：①逐行精读 ~11,600 行（16%）：34 的 kernel 主链 9 文件全读 + host tiling 主干；35 的 kernel 全家 + mc2 公共头 + host tiling 全文；57/56 的 kernel/host/prologue/dequant/swizzle/arch 全读。②结构扫描归类 ~10,800 行（15%）：34 的 nd2nz/unaligned/sc_gm_to_l1 家族（经入口 include 与 dispatch 矩阵确认骨架）、57/56 的 catlass 底层 copy_gm_to_l1(2,067)/copy_l1_to_l0a(718)/copy_l1_to_l0b(825)/copy_l0c_to_gm(665)/block_swizzle 全文(994)/layout 库。③其余为 docs、stub、3rd 同源副本。
> 34 是**官方开源的 aclnnMatmul/MatMulV3 完整实现**（华为内部代码开源版），是"官方 Matmul 高阶 API 的标准用法"的第一手答案；18 号（qunzhongjia SwiGluCubeImpl）是"使用者视角的高阶 API 用到极限"，两者互补。

---

## 一、实现方式（每案例一节 + 架构图带行号）

### 1.1 案例 34-matmul（MatMulV3 官方开源全实现，21,242 行）

```
op_host/op_tiling/matmul_v3_tiling.cpp:41     REGISTER_TILING_TEMPLATE("MatMulV3", MatmulV3BaseTiling, 0)
  :49-94   IMPL_OP_OPTILING(MatMulV3).Tiling().TilingParse<CompileInfo>().GenSimplifiedKey
  :52-77   TilingPrepare: 平台拉 ub/l1/l0A/l0B/l0C/l2 六级缓存大小 + aicNum + supportL0c2out/supportL12BtBf16
  :70-71   btSize 三档: supportL0c2out?1024 : 0；supportL12BtBf16 再升 4096
op_host/op_tiling/matmul_v3_base_tiling.cpp:685  DoOpTiling:
  :695     GetTilingFromRepo()  —— 先查 AOE 调优库（QueryBank 二进制 tiling 仓库，:914-915）
  :699     有 bias 时 baseN=min(256, baseN)
  :702-714 MULTI_CORE_SPLIT_K 仅支持 fp32 + transA=false + transB=true + 单轮
  :717-721 无库命中 → SelectNZTiling → DoBasicTiling → OptimizeBasicKernelStepK
  :730-770 OptimizeLoadBalanceBasicKernel：baseM*baseN==128*256 && aicNum==24 && 轮次<4*核 时
           调 baseM 凑满 coreLoops 对齐（:755-758）；m∈(128,672] 时 baseM 按 16 递减不增 mCore（:765-767）
  :772-846 OptimizeBasicKernelStepK：stepKa/stepKb 8→4 的门限全部是实测经验值
           （m∈[10368,18000]/k∈[13788,19304]/m∈[320000,380000]，:793-798，注释明写"24核未验证其他核数"）
  :848-869 InitTilingData：host 侧用 matmul_tiling::MultiCoreMatmulTiling(mm_.SetAType…SetBufferSpace) 算 tiling
  :1050-1097 SetBaseBlockTiling：L0C=256KB 时 baseM=256；双转置时 256/128 对调；大 M 大 N 时按
           "sizeMLarge<sizeNLarge" 数学比较选 baseM=256/baseN=128（:1075-1083）
op_kernel/mat_mul_v3.cpp:165-297  mat_mul_v3 六维模板分派（LOADMODE×SPLITCOREMODE×FIXOPTI×MIXND2NZ×SPECIALOPT×FP32ADDMM）
  :62-115  MMV3_IMPL_CLASS 宏：按 transA/transB 四象限实例化 MatmulType<GM,format,T,isTrans> 再 Init+Process
  :172-296 if constexpr 链 = tiling_key.h 的 ASCENDC_TPL_SEL 编译期选择表（tiling_key.h:48-65 ASCENDC_TPL_ARGS_DECL
           六段位宽声明 4/8/4/4/4/4bit；:67-245 ASCENDC_TPL_SEL 按 ORIG_DTYPE_C/核型静态选分支）
op_kernel/mat_mul_base_kernel.h:24-62   MatmulBaseKernel<A,B,C,Bias,Block,MM_CFG,MM_CB>，成员 MatmulImpl mm_
  :74-76   SetSubBlockIdx(0) → mm_.Init(&tiling, pipe) → SetOrgShape
  :129-175 Process 主循环：mTile 反向遍历（:140-143 reverse=!reverse; nTileIndex=reverse?倒序:正序——L2 命中优化）
           → UpdateBlockCnt → InitBlockIndex → 错位分核 UpdateBasicIndex（base_block.h:192-203，
           nIdx 步进用 lcm(mCntUse,nCntUse) 互质错位）→ SetSingleShape/SetTensorA/SetTensorB/SetBias
           → mm_.Iterate() → mm_.GetTensorC(c, enAtomic)（:155-164）
  :171-173 收尾 PipeBarrier<PIPE_ALL>+SetAtomicNone+SetHF32(false,0)
op_kernel/mat_mul_base_block.h:71-89  MatmulBaseBlock（纯 index 计算，无 IO）
  :103-104 mTileCntL2/nTileCntL2 来自 tilingL2cacheTiling；:124-125 mCnt=每份 L2 tile 的 base 块数
  :140-158 alignedOriM/N/Ka/Kb：fp16 按 16 对齐、fp32 C0=8；转置时 16 与 C0 对齐轴互换
  :206-264 InitBlockIndex 尾块负载均衡：preCoreNum 个核多跑一轮，blockIdxStart/End 轮转起点（:209-216），
           start<end / start>end(翻转) / 相等 三段公式（:221-263）
op_kernel/mat_mul_sc_splitk_kernel.h:23-72   单核切 K 家族（MM_CFG_PRELOAD_MK/NK + IS_NKM 两种遍历序）
  :94,118  PRELOAD(4)——指令预取 4 条
  :183-223 ProcessBlockMKN：AIC 算完一批 NotifyEvent<PIPE_FIX>(AIC_SYNC_AIV_FLAG=6)，AIV WaitFlagDevLocal(6)
           后做 fp32→fp16 cast；一个 C 核配两个 V 核（:197-200 按 GetBlockIdx()%2 分半行）
  :338-359 SetParamAndExec：kIndex==0 才 SetBias，之后 ClearBias；IterateAll(cGm, atomicAddFlag)
  :566-467 workspace 对齐：workspaceGM 绕过 MAX_BLOCK_NUM*8*4B 头部后 512B 对齐（:466-467）
  :491-497 N 非 128 对齐时输出走 alignedN=64 对齐的 workspace 再 RemovePadding
op_kernel/mat_mul_deterministic_splitk_kernel.h:1256-1391  确定性 splitK 总调度（AIC/AIV 同函数分身）
  :1302-1334 AIV 侧：核号≥usedCoreNum*2 早退；InitBuffer(tmpBuf, TOTAL_UB_SIZE)；
           ReduceKInUb/ReduceKNzInUb/ReduceKInUbL2cache 三路（ND 尾列对齐/NZ 输出/L2 切分）
  :1336-1341 AIC 侧：核号超限也要发 CrossCoreSetFlag<0x2,PIPE_FIX>(AIC_SYNC_AIV_FLAG)——空核不参与但必须放行对手核
  :1342    mmOffsetGM = workspaceGM + blockIdx*singleSize*2*sizeof(float)（每核双缓冲 partial 槽）
  :449-669 MatMulMultiCoreSplitKDivide：cGlobalPing/Pong 双 workspace（:463-488），
           outIndex>1 才 WaitEvent(AIV_SYNC_AIV_FLAG+pingpong)（:604-608 前两轮不等——先灌满流水）
           isBias&&kIndex==0 ? SetBias : ClearBias（:641 注释"set bias at the first k loop"）
           IterateAll(cGlobal[offsetC], kIndex!=index)（:642，第二轮起 atomicAdd）
           NotifyEvent<PIPE_FIX>(AIC_SYNC_AIV_FLAG+pingpongEventId)（:659）
  :497-515 真正的高级用法：constexpr MatmulConfig/GetMatmulApiTiling<…>(config) 生成 MatmulApiStaticTiling
           作为 MatmulImpl 模板参数（编译期冻结 tiling），另有 NBuffer33MatmulPolicy（:511-512）
  :69-138  SplitKVectorProcess：UB 内 for j<singleCoreNum 次 Add 归约 + TPipeSetWaitFlag<MTE2_V/V_MTE2> 
           手写 pingpong（common.h:105-110 封装成模板）；尾列 AlignTo256B 重算 burst/srcGap（:24-32,79-85）
  :281-306,847-881 AllocEventID<HardEvent::MTE3_MTE2> 手动分配/ReleaseEventID 释放事件号
op_kernel/mat_mul_multi_core_splitk_kernel.h:22-47  ClearOutput：InitConstValue+TSCM(TPosition::TSCM=L1) 清零 C
  :68-72   核号超限核也要 CrossCoreSetFlag+WaitFlag(SYNC_AIC_FLAG)——全核到齐才能进 atomic GetTensorC
  :91-103  SetSingleShape→Iterate()→全核 flag→GetTensorC(c,1)（enAtomic=1 atomic 加累加）
op_kernel/mat_mul_l1_full_load.h:134-225  AL1FullLoad：A 矩阵 TPosition::TSCM（L1）常驻
  :195     InitBuffer(InQueueAL1_,1, mAligned*kaAligned*sizeof(A_T))；:196-198 Alloc→CopyInA1(Nd2Nz)→DeQue
  :211-217 SetTensorA(al1Local)（L1 tensor 直接当 A）→Iterate→GetTensorC→FreeTensor
  :63-132  CopyAL1/CopyBL1 回调：ctx.isFirst 一次性守卫（:113,126 只在首轮搬），Nd2Nz/连续/NZ 三路
op_kernel/mat_mul_cvp_base_kernel.h:172-201  MatmulCvpBaseKernel：AIV 做 ND2NZ 写 GM 双缓冲 workspace，
           AIC 通过回调 CopyA/CopyB 从 workspace 搬 L1
  :29-31   __BLOCK_LOCAL__ procNum 全局 + PP_GM=2
  :36-82   CopyAImpl：SetUserDefInfo(reinterpret_cast<uint64_t>(tilingData))（:215）+ SetSelfDefineData
           ((singleCoreTile<<32)+pingpong_gm)（:317）——把 pingpong 编进 64bit dataPtr 传给回调（:47-48 解码）
  :71-80   col==0&&row==0 时 procNum 归零并 WaitFlag(V_NOTIFY_C+pingpong)；procNum 累计到 singleCoreM*singleCoreK
           才 SetFlag(C_NOTIFY_V+pingpong)——回调内部跨核握手
  :262-265 AIC 起始先 SetFlag 两个 pingpong 位的 C_NOTIFY_V（初值放行）
  :287-290 AIV 收尾也要 WaitFlag 两个位——保证最后一次 workspace 被消费完
op_kernel/mat_mul_optimized_fixpipe_algorithm.h:33-60  MatmulBaseUnalignedNKernel：AIC 写 NZ 到 tempC workspace
           （baseSize*2*usedCoreNum），AIV 回读做 NZ2ND
  :109-153 AivProcess：1 个 AIC 配 2 个 AIV（vecM=AlignUp(singleCoreM/2,C0)，subIdx==1 拿后半行 :127-131）
           GatherMask(ub,ub,7,true,mask=N,params,rsvdCnt)（:144——pattern 7 按列抽取去 pad）
  :158-176 AicProcess：aicNeedWaitAiv 从第二轮起才等 AIV（:335 aicNeedWaitAiv ||= pingPongId——首轮流水预热）
  :225-252 Nz2NdAndGatherMask：Muls×1.0 当"带 stride 的拷贝"（srcBlkStride=2/dstBlkStride=alignedN/C0,
           每 repeat 8 行 :229-244）再 GatherMask 收拢——NZ→ND 纯向量转置
  :319-341 外层先 SetFlag(MTE3_MTE2) 两个 AIV_DB_SYNC_FLAG 位（事件号 0x2+pingpong），出循环 WaitFlag 归还
op_kernel/mat_mul_v3_common.h:60-81  官方 MatmulConfig 全家：GetMDLConfig(false,false,0,isVecND2Nz,enHf32,enBlockBias,
           enUnitFlag,enKShift,…) 逐参注释；MM_CFG_MULTI_BATCH_OUT_BATCH_BIAS=GetMMConfig<CONFIG_NORM>(batchParams)
           :105-110 TPipeSetWaitFlag<event>（FetchEventID+Set+Wait 三连封装）
           :158-164 GetCurrentBlockIdx：AIV 时 GetBlockIdx()/GetTaskRation()
           :233-381 Cast32to16V220：UB 半区 fp32→T cast 的 DB 模板（行超 UB 时逐行循环 :254-283）
op_api/aclnn_matmul.cpp:187-234  aclnnMatmulGetWorkspaceSize 固定骨架：CheckParams→空 tensor 提前返回
           →BuildRule().CheckInput→ExecMmOpWithBias/ExecBmmOp（self 1/2维、mat2 1/2/≥3维分流 :148-199）
  :393-428 GetWeightNzShape：NZ 存储形状推导（fp32 C0=8 否则 16；外轴固定 16 内轴 c0，:423-425）
  :447-459 GetTransposeAttrValue：用 viewStride 判转置（K/N=1 时"transpose=undeterminated"注释 :453）

### 1.2 案例 35-matmul-reduce-scatter（MC2 通算融合，18,647 行；3rd/ 与 34 同源不重读）

```
op_kernel/matmul_reduce_scatter.cpp:44-79  matmul_reduce_scatter<IsFullMesh,IsNd2Nz,IsBias> 四象限实例化
  :49-52   直接从 tilingGM 取 mc2InitTiling/mc2CcTiling 两个 __gm__ 指针传下去
  :54-56   KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)；GetHcclContext<HCCL_GROUP_ID_0>()
  :37-42   BiasType 特化：bf16 场景 bias 用 float
op_kernel/matmul_reduce_scatter_base.h:56-69  InitBase：workspace 第一段 gmToFloat_=workspaceGM_（C 的 fp32 缓冲）
  :72-89   Nd2NzBiasCast：workspace 分三段 cToFloatLen→nd2NzWorkLen→biasToFloat（:78-79）；
           Bias2Float 时 CastBFtoFloat + SyncAll<true>()（:81-83，注释:true=含 AIC 的全同步）
           BNd2Nz 时 MatrixBtoNZMc2 后 bGM_=gmNd2NzAddr
op_kernel/matmul_reduce_scatter_full_mesh.h:27-51  MatmulReduceScatterFullMesh 持有 Hccl<HCCL_SERVER_TYPE_AICPU>
  :59-63   hccl_.Init(contextGM, mc2InitTiling); SetCcTiling(mc2CcTiling); rankId/rankDim 从 hccl 取
  :75-98   HcclPrepare（AIC only）：先注册 ReduceScatter 通信任务 handleId_（gmToFloat→cGM, tileDataCnt,
           rankDataCnt, tileCnt 次复用 :90-91）；tailCnt>0 再注册尾块 tailHandleId_（:92-96）
  :100-130 InnerProcess：MatmulKernelReduceScatter→（尾块偏移 = tile 布局乘 tileCnt :111-114）→
           最后 for tileCnt 次 hccl_.Wait(handleId_)（:120-128）
  :229-238 MatmulKernelReduceScatter：enableL2Tile>0 走 ComputeWithL2Cache 否则 Compute
  :134-180 MatmulKernelCompute（无 L2 切分）：rank 错位分核 rank=(j+GetBlockIdx())%rankDim（:161），
           每片 mm.Compute(index)（index=rank+i*rankDim）；全 AIC CrossCoreSetFlag<0,PIPE_FIX>(EVENT_ID_6)
           自设自等 barrier（:171-172）后 hccl_.Commit(handleId)（:174）
  :182-225 ComputeWithL2Cache 版：mm.InitGlobalTensor(aWork, raOffset*rankDim, …) 整块 A/C 换址，mm 内部再切
  :240-252 HcclFinalize：CrossCore barrier → hccl_.Finalize()
common/inc/kernel/mc2_matmul_compute.h:22-53  MatmulCompute<A,B,C,Bias,SplitType>：MatmulImpl<…,CFG_MDL> 归一封装
  :108-135 Compute：block_.InitBlockIndex(index)→UpdateBlockIndex→CalcGMOffset→SetSingleShape/SetTensor…
           →Iterate→GetTensorC→**每次 GetTensorC 后 SetFlag/WaitFlag<HardEvent::FIX_M>**（:130-132，注释
           "增加M等FIX同步"——GetTensorC 的 FIX 写回与 M 指令队列的强制屏障）
  :202-218 ComputeWithL2Cache：preCoreStartIdx 轮转（:205-209），mL2/nL2 双层 tile，nTileIndex 反向遍历
common/inc/kernel/mc2_matmul_block.h:72-148  MatmulBaseBlockMC2：N>5M 时切列序（:85-87 注释"ratio of rowOrder"）；
  :96-118  InitBlockIndex/InitBlockWithoutIndex——preCore 轮转起点（index*preCoreNum%usedCoreNum），
           WithoutIndex 版用持久 preCoreStartIdx 跨调用续接（:115-118）
  :121-148 GetBlockStartIdx：start>end 翻转段/正常段两公式 + 列序重排（:144-147）
  :166-191 UpdateBlockParams：总末块/末行/末列三分支尾块
op_host/op_tiling/matmul_reduce_scatter_tiling.cpp:687-763  MatmulReduceScatterTilingFunc
  :37-40   VALID_RANK 表：A2={2,4,8} 全 mesh；A3={2,4,8,16,32} double ring
  :233-254 MC2_SpliteReduceScatter：commTurn 上限 64；fp16 按 64 元素、fp32 按 32 元素对齐切 M（:245-249）
  :323-371 GetReduceScatterFormulateTileCnt：MMPlusReduceScatter 公式化通信 tiling（shortTileAtBack 决定
           tile/tail 谁在后），tile 与尾块分别 CalcMatmulTilingReduceScatter 两套 TCubeTiling
  :565-598 CalcMatmulTilingReduceScatter：MultiCoreMatmulTiling.SetBufferSpace(512*1024,-1,-1) + 
           SetSingleShape(-1,-1,-1) 取 tiling，再 MatmulFormulaicTiling.GetCubeTiling 合并 L2 tile
  :632-685 MC2SetWorkspaceReduceScatter：workspace = nd2nzLen + gmcFloat(rankM*rankN*4B,512对齐) +
           biasLen + **16MB 通信区**（:666）；bias 仅 bf16→fp32 场景存在（:662-664）
  :617-630 SetTilingData：Mc2CcTilingConfig(groupName, opType, "ReduceScatter=level0:fullmesh|doublering")
           生成 mc2InitTiling/mc2CcTiling
  :308-321 IsDeterministic：getenv("HCCL_DETERMINISTIC") 环境变量控制（仅 A2）
op_api/aclnn_matmul_reduce_scatter.cpp:187-234  aclnn 骨架：ASCEND_MC2_DEBUG_MODE 环境变量（:75-83，
           debugMode=1 只计算不通信 / 4 只通信不计算，kernel base.h:30-31 同名常量）
  :214-220 A2 上 x2 非转置必须连续（IsTransposeLastTwoDims/IsTensorContiguous）
op_kernel/reduce_scatter_nd_to_nz.h:43-64  MatrixBtoNZMc2：AIV 干活（block_idx≥usedCoreNum 的 AIV
           也要 CrossCoreSetFlag<2,PIPE_MTE3>(3)）；AIC 侧 WaitFlag(3)→SetFlag(4)→WaitFlag(4) 两级放行
```

### 1.3 案例 57-sgl-softfp8-matmul（Catlass soft-FP8 单矩阵乘，17,564 行）

```
op_host/catlass_matmul_fp8.cpp:27-67  softfp8_w8a16_matmul host：mat2=kByte（"weight should be uint8 storing
           fp8 bits" :35），scale=[ceil(k/128),ceil(n/128)] fp32（:38,43-48）
  :64      workspace_size = 4*256*256*sizeof(dtype)*aicCoreNum（写死 4 槽 256×256）
  :69-80   OpCommand.SetCustomHandler + ACLRT_LAUNCH_KERNEL 裸发射（无 tiling 结构，shape 直接传参）
op_kernel/catlass_matmul_fp8_kernel.cpp:35-115  catlass_fp8w8a16_matmul_bfloat16_t
  :41      KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)
  :44-48   ElementPrologueB=int8_t（fp8 bit），A/B/C=bf16；groupSize=128 写死（:44）
  :66      deqScalar=1.0, deqZeroPoint=0（Params 仍保留反量化标量通道）
  :69-74   L1TileShape<256,128,256>/<128,256,256>、L0TileShape K=64——按 A/B 是否双列主序条件选择
  :84      DispatchPolicy = MmadAtlasA2PingPongWithPrologueBFP8<true>（STAGES=2, ENABLE_UNIT_FLAG）
  :88-89   PrologueB = TileCastFp8ToBf16WithScaleDequant<…, computeLen=8*1024>
  :96-114  m>n 选 Swizzle<3,0>（Zn 蛇形）否则 <3,1>（Nz）——调度器按形状一选二
utils/gemm/kernel/mm_wfp8a16.hpp:140-175  FP8W8A16Matmul::operator()<AIC>：
  :155-158 layoutBlockB={K,N}；gmOffsetB = aicoreIdx*Capacity()*STAGES——每 AIC 核独占一段 workspace B
  :163-174 for(loopIdx=GetBlockIdx(); loopIdx<coreLoops; +=GetBlockNum()) 静态分块循环，
           blockMmad(gmBlockA,layoutBlockA, gmBlockB,layoutBlockB, gmBlockC,layoutBlockC, actualBlockShape)
  :177-229 operator()<AIV>：aicoreIdx=GetBlockIdx()/GetSubBlockNum()（1 AIC : 2 AIV）；
           同一 coreLoops 循环 → blockMmad.Prologue(gmBlockPrologueB, …, gmBlockScale, layoutBlockScale,
           groupSize, actualBlockShape)（:226-227）——AIV 做 fp8→bf16 反量化写回自己的 workspace 槽
  :117-120 GetWorkspaceSize = STAGES*K*N*sizeof(ElementB)*aicoreNum（与 host 写死的 4*256*256 对上）
utils/gemm/block/block_mmad_pingpong_with_prologue_fp8_w8a16.hpp:28-152  BlockMmad 特化
  :66-88   编译期资源自检：static_assert(L1A*STAGES+L1B*STAGES<=L1_SIZE)、L0A/L0B/L0C 逐项、
           L1 与 L0 的 M/N 必须相等（:90-92）
  :108-119 FlagID 从 0 连续分配：每 stage 一对 flagCopyBFinish/flagPrologueBFinish（PROLOGUE_A 为 void 不分配）
  :121-151 AIC 构造：先把所有 stage 的 flagCopyXFinish SetFlag（初值放行 AIV :127-131）；
           l1AEventList[i]=i、l1BEventList[i]=i+STAGES 事件号分段；SetFlag(MTE1_MTE2/M_MTE1) 全部预置；
           :149 SetFlag<FIX_M>(EVENT_ID0)（非 unitFlag 模式用）
  :155-177 析构对称 WaitFlag；AIV 析构 WaitFlag 所有 flagCopyXFinish（防退出竞态）
  :221-421 operator()（AIC 主体）：首轮 GM→L1（prologue B 走 workspace：WaitFlag(flagPrologueBFinish)
           →copyGmToL1B→SetFlag(flagCopyBFinish) :248-258）；主循环 K preload（:269-311——
           下一块 L1 加载与当前 MMAD 重叠）；L0 三层循环 mPart/kPart/nPart，只在 (0,0) WaitFlag(MTE2_MTE1)、
           末块 SetFlag(MTE1_MTE2)（:336-345,361-371）；unitFlag 协议（:384-394）：k 末块且 m/k/n 全末块
           →0b11（FIX 顺带写回），否则 0b10；:413-420 copyL0CToGm(gmC,l0CTensor,layout,0b11)——
           unitFlag 模式下 FIX 写回由 0b11 触发，无显式 SetFlag(M_FIX)
  :425-484 PrologueImpl（AIV 主体）：loadAllTileScales 一次性把本块 scale 表搬 UB（:437-441）；
           k 循环内 prologueB(gmTileDstB[l1ListId*Capacity()], …, layoutTileScale, groupSize, kOffset)
           → CrossCoreSetFlag<0x02,PIPE_MTE3>(flagPrologueBFinish[l1ListId])（:477-479）
utils/gemm/tile/cast_fp8_to_bf16_with_scale.hpp:25-101  TileCastFp8ToBf16WithScaleDequant（UB 布局构造）
  :64-82   UB 五段：inputBuffer×2(COMPUTE_LENGTH int8) → outputBuffer×2(×2B bf16) → workspace×2(half)
           → tmpFp32×2(×4B float) → mask 向量 → scaleCacheBuffer
  :84-91   InitLocalMaskVec：0x4000/0x3FFF 两个 128 元 int16 常量向量（:351-361 Duplicate 生成）
  :88-91,94-101 构造 SetFlag(V_MTE2/MTE3_V)、析构 WaitFlag——事件生命周期对称
  :104-333 operator()：tileLen 与 COMPUTE_LENGTH(8K) 两档（tile 大→切片循环；tile 小→多 tile 合并一循环 :147-155）
  :197-208 DataCopyPad GM→UB(int8) + Wait/Set(MTE2_V, MTE3_V)——MTE3_V 等的是上一轮 store 完成才能覆写
  :212     Dequant(inputBuffer, workspace2, value_vector1, value_vector2, workspace, validLen)
  :215     Cast<float,half>(tmpFp32, workspace2, CAST_NONE)
  :235-266 scale 阶段乘法：scale=scaleCacheBuffer.GetValue(idx)*k256（k256=256.0f :235），
           Muls<float> 分组按 chunk≤64 步进（:257-261），repeat 参数 {1,1,rowStrideDb,rowStrideDb}
  :315-318 Cast<bfloat16_t,float>(outputBuffer, tmpFp32, CAST_RINT) + pipe_barrier(PIPE_V)
  :325-329 DataCopyPad UB→GM(bf16)（dstStride 按 tileLenRoundFp8-storeLen 分块间隔）
  :336-345 loadAllTileScales：DataCopyPad 整块 scale 表（blockCount=scaleGroupNumk）
  :365-399 Dequant 核心八连（全位运算，注释无——这是真机暗知识）：
           ①Cast<half,uint8>(dst,src,CAST_NONE,num)（:373-374）②Adds<half>(dst,dst,1024)（:377）
           ③ShiftLeft<uint16_t>(dst,dst,7)（:380）④And(workspace,dst,0x4000) ⑤And(dst,dst,0x3FFF)
           （:385-390，mask=128 每 128 元 repeat）⑥ShiftLeft(workspace,1)（:392）⑦Or(dst,workspace)（:396）
           —— (v+1024)<<7 后按 0x4000/0x3FFF 拆高低位再重组，fp8 e4m3 位域对齐到 half，纯整数流水
           一次完成；num 向上取整到 128（:372）
include/catlass/arch/cross_core_sync.hpp:18-23  MAX_REVERSE_DEPTH=15 注释："flag 被连续 set 15 次而等待核
           未反同步会导致系统冻结"——CrossCoreSetFlagWithReverse 每 15 次 set 强制一次反向 wait（:96-105）
  :26-29   FlagID 保留段：AIV 跨核 8 / AIC 跨核 9 / AIV 子块 10 / FFTS_MAX_FLAG=7
include/catlass/arch/resource.hpp:19-38  Resource：l1Buf/l0ABuf/l0BBuf/btBuf/l0CBuf/ubBuf/fpBuf 七个
           LocalTensorBuffer；**构造里 pipe.Destroy()**（注释"TPipe 初始化会插同步，与手动事件冲突"）
include/catlass/gemm/block/block_swizzle.hpp:24-125  GemmIdentityBlockSwizzle<SwizzleOffset=3,Direction>：
           Zn：tileBlockIdx=innerIdx/(3*loopsN)，块内 mIdx 按列步进、奇数 tileBlock 倒序 n（:93-95）
           —— 3×N 的蛇形 L2 友好分块；GetActualBlockShape 只在边界块收缩 M/N（:116-124）
```

### 1.4 案例 56-sgl-softfp8-grouped-matmul（=57 + 3 个独有文件）

```
utils/gemm/kernel/gmm_wfp8a16.hpp:21-23  inline __gm__ OpSystemRunCfg g_opSystemRunCfg{Catlass::L2_OFFSET}
           （全局系统配置变量，L2 偏移模式）
  :143-210 AIC 侧分组循环：currentM=groupList[i]-groupList[i-1]（前缀和差分 :169-170）；
           **startCoreIdx 跨组轮转**（:167,208：startLoopIdx=(coreIdx-startCoreIdx+coreNum)%coreNum，
           下一组从"上一组最后完成的那颗核"继续——组间无缝续接，避免边界空转）
  :201-202 A/B/C 都加 gmGroupOffsetA/C 组内偏移
  :212-301 AIV 侧镜像同构循环（:221 coreIdx=GetBlockIdx()/GetSubBlockNum()），scale 偏移按组累计
           （:297-298 (k+127)/128*(n+127)/128）；小组关 L2 cache：CeilDiv(currentM,128)==1 时
           gmPrologueB.SetL2CacheHint(CACHE_MODE_DISABLE)（:245-247）
op_host/catlass_gmm_fp8.cpp:27-91  host：mat2 [g,k,n] uint8、scale [g,ceil(K/128),ceil(N/128)]、
           groupList int64 前缀和（:40-53）；workspace 同 57 的 4*256*256*aicCoreNum（:71）
op_kernel/catlass_gmm_fp8_kernel.cpp:91-111  k>n 选 Swizzle<3,0> 否则 <3,1>（与 57 的 m>n 判据不同——
           分组场景调度器按 k/n 选向）
```

---

## 二、好在哪里（可学）

1. **34:695-919 AOE 调优仓库优先**：host tiling 先查二进制调优库（QueryBank 命中则整套 tiling 直接来自离线搜索），未命中才走公式启发式。**"公式兜底 + 离线搜索优先"是官方 tiling 的标准分层**，比纯公式档位系统高一个世代。
2. **34:140-143 / 35-compute:211-217 nTile 反向蛇形遍历**：mTile 正向、每轮 mTile 内 nTile 正反向交替（`reverse=!reverse`），让相邻轮次的 L2 footprint 交错复用，一行代码换 L2 命中率。
3. **34:base_block:192-203 互质错位分核**：`nIdx=(newBlockIdx+newBlockIdx/lcm(m,n))%n`——用 lcm 把行列两个方向都打散，避免所有核同时打同一行/列的 L2。
4. **34:base_block:206-264 尾块轮转起点**：`blockIdxStart=index*preCoreNum%usedCoreNum` 且跨 tile 用 `blockIdxEnd` 续接——尾块负载"多核多一轮"的起点每轮轮换，不用 barrier 就把长尾摊平。
5. **34:det:497-515 编译期冻结 tiling**：`constexpr MatmulConfig + GetMatmulApiTiling<…> → MatmulApiStaticTiling 作为 MatmulImpl 模板参数`——tiling 从运行时结构体变成模板常量，去掉 host-kernel 传递与运行期解析。
6. **34:det:641-642 / sc:344-358 bias 只在第一个 k 段 SetBias、后续 ClearBias + IterateAll(c, atomicAdd)**：splitK 的累加语义全部交给 IterateAll 第二参数，bias 不会重复加。
7. **34:det:1342 + 604-608 AIC/AIV 双 workspace 预热**：每核两份 partial 槽（ping-pong），`outIndex>1` 才开始等 AIV——前两轮不等待，流水先灌满再节流（与 18 号"先灌满再节流"完全同构）。
8. **57:block_mmad:108-119,248-258 每 stage 一对交叉 flag 的全双工握手**：AIC 等 `flagPrologueBFinish`（AIV 反量化完）才搬 L1，搬完 Set `flagCopyBFinish` 放行 AIV 覆写 workspace——两核之间用"stage 数组"而非单一 flag，天然支持 STAGES 深度流水。
9. **57:block_mmad:384-394 unitFlag 三态协议**：`0b00/0b10/0b11` 由 k/m/n 末块组合决定，FIX 写回由 `copyL0CToGm(…,0b11)` 触发——省掉显式 M_FIX/FIX_M 一对 flag，且写回与最后一块 mmad 无缝衔接。
10. **57:cast:365-399 纯位运算 fp8→half 反量化**：Cast(uint8→half)→Adds(+1024)→ShiftLeft(7)→And(0x4000/0x3FFF)→ShiftLeft(1)→Or，八条向量指令完成 e4m3 位域重排，无 exp 查表无浮点除法；随后 fp32 Muls 按 group 边界分块乘 scale（:235-266），×256 补偿移位系数。
11. **57:cast:147-195 tileLen 与 COMPUTE_LENGTH 的双档调度**：小 tile 多片合并一个循环（减少重复开销）、大 tile 切片（保 UB），`tileLenRoundFp8>COMPUTE_LENGTH/2` 一条判据切两路。
12. **57:cast:84-91,349-363 mask 常量向量化**：0x4000/0x3FFF 不是编译期立即数数组而是构造期 Duplicate 到 UB 的两个 128 元向量——And 直接向量执行。
13. **57:mm_wfp8a16:155-158 每 AIC 核独占 workspace B 槽**（`aicoreIdx*Capacity()*STAGES`），AIV/AIC 用同一公式算地址——无需通信就能对上槽位。
14. **56:gmm:167,208 组间核轮转续接**：`startCoreIdx=(startCoreIdx+coreLoops)%coreNum`——上一组收尾的那颗核正好下一组从头开始，组边界零空转；这是分组算子通用的"核续接"公式。
15. **56:gmm:245-247 小组关 L2**：组 M≤一个 tile 时 weight 只被读一次，SetL2CacheHint(DISABLE) 避免污染 L2；与 34:sc:280-287（"仅搬运一次的情形"注释）同一思想两处应用。
16. **35:full_mesh:75-98 通信任务前置注册**：HcclPrepare 在计算前把全部 ReduceScatter 任务注册成 handle，计算侧每 tile 只 Commit——"先注册后逐步提交"让通信调度与计算解耦。
17. **35:full_mesh:120-128 / 240-252 Wait 语义分层**：tile 级 Commit、结尾批量 Wait；Finalize 前再放一道 CrossCore barrier——通信完成度与核间同步各管各的。
18. **34:fixpipe:335 aicNeedWaitAiv 渐进握手**：第一轮 AIC 不等 AIV（流水预热），从 pingPongId 转过一圈后才开始等——与 7 同款思想在第三个场景出现，属官方惯性用法。
19. **34:tiling.cpp:60-77 平台能力采集进 CompileInfo**：ub/l1/l0A/l0B/l0C/l2 全部运行时读取（GetCoreMemSize），btSize 按 supportL0c2out/supportL12BtBf16 三档（1024/0/4096）——tiling 公式里没有写死的缓存大小。
20. **35:tiling:233-254 通信切分对齐 = 数据类型感知**：fp16 按 64 元素、fp32 按 32 元素对齐切 M（凑 128B），commTurn 上限 64 硬顶。

---

## 三、不容易想到的（需要注意）

1. **34:1337-1341 空核必须放行对手核**：核号超限的 AIC 也要 `CrossCoreSetFlag<0x2,PIPE_FIX>(AIC_SYNC_AIV_FLAG)` 再退出——CrossCore 是"全核计数"语义，任何核缺席 set/wait 都会挂死全组。34:multi_core:68-72、35:nd_to_nz:49-52 同款（连闲置 AIV 都要补 flag）。
2. **57:cross_core_sync:18-23 flag 连 set 15 次冻结**：官方库自带的 `CrossCoreFlagWithReverse`（每 15 次 set 强制反向 wait）说明**单 flag 的硬件计数深度只有 ~15**——单向多次 set 不配对 wait 会触发系统级卡死，且小 shape 测试可能不触发（官方注释原文"leading to a system freeze"）。
3. **57:resource:33-38 `pipe.Destroy()` 在构造里**：Catlass 手动管理全部事件/Buffer，TPipe 的初始化内建同步会与手动 SetFlag/WaitFlag 冲突，所以构造 Resource 时先 Destroy——**用 TPipe 但不用它的队列语义时必须 Destroy**。
4. **34:det:281-306,847-881 事件号手动分配**：高频路径用 `GetTPipePtr()->AllocEventID/ReleaseEventID` 现场分配 MTE3_MTE2 事件号（每次归约轮分配一对），而不是依赖静态 EVENT_ID0/1——事件号是稀缺资源，嵌套流水时必须手动管理。
5. **34:cvp:317+47-48 回调参数传 pingpong**：`SetSelfDefineData((singleCoreTile<<32)+pingpong_gm)` 把运行期状态编码进 64bit dataPtr，回调侧 `(dataPtr<<32)>>32` 解码——MatmulCallBackFunc 只给 tilingPtr/dataPtr 两个通道，运行期上下文要自己塞进去；配套 `SetUserDefInfo(tilingData 指针)` 让回调能反查 tiling。
6. **35:compute:130-132 每次 GetTensorC 后 FIX_M 自设自等**：官方在 MC2 计算流的每个 GetTensorC 后补 `SetFlag/WaitFlag<HardEvent::FIX_M>`——注释"增加M等FIX同步"，说明 **GetTensorC 返回≠FIX 写回完成**，紧接的 GM 读（此处是 HCCL 读 workspace）必须加 FIX_M 屏障。
7. **34:sc_splitk:87-89,111 双重早退不一致**：`Init` 在 SetAtomicNone 后才判 `GetCurrentBlockIdx()>=usedCoreNum` 早退，而 `UnAlignedInit` 在 SetAtomicNone **前**判——两个入口顺序不同但都要求 AIV 先退；Init 判的是 `GetCurrentBlockIdx`（AIV 已除 TaskRation），AIC 判的是 `GetBlockIdx`，混用会漏核。
8. **57:cast:372 num 取整到 128**：Dequant 的 And/Or 按 mask=128、repeat=num/128 执行，validLen 必须 `((num+127)/128)*128` 向上取整——尾块不取整会漏算最后一段（ UB 里留的是上轮残值）。
9. **57:cast:235 k256=256.0f**：位运算解码本身带 1/128 系数（ShiftLeft 7），scale 乘法时统一 ×256 补偿——**反量化常数不是 1 而是编码在移位里**，改 scale 语义时必须连动 k256。
10. **34:fixpipe:386-397 workspace 二段划分**：A 矩阵 NZ 化的 workspace 与 C 的 tempC workspace 共用同一块 workspaceGM，C 段起点 = `workspaceGM + baseSize*2*usedCoreNum*cDtypeSize`——一个 GM 顶针多用途时偏移要靠 baseSize 精确接力，host 算错就是写穿。
11. **35:tiling:446-449 double ring 场景 mValue 先除 2**：`args.mValue /= DOUBLE_RING_FACTOR` 在所有切分公式之前——同一 shape 在 fullmesh/doublering 下 tiling 输入就不同，复用 tiling 公式必须先过这一步。
12. **35:tiling:408-412 biasLen≠0 时 SetScheduleMode(1)**：kernel 侧 Bias2Float 有 SyncAll<true>，host 侧必须把调度模式设成"所有核同时启动"（batch mode），否则 SyncAll 语义不成立——**host 与 kernel 的同步假设必须成对**。
13. **34:base_kernel:100-114 SetOrgShape 四分支不是对称的**：只有 NZ 格式才用 alignedOriM/alignedOriN，ND 分支根本不走（缺 else 落空）——`SetOrgShape` 的第 5 参数（outN）在 splitK 里传 outNAlign（:157-163），普通 kernel 传 N（:103-113），同一 API 两种语义。
14. **56:gmm:91 / 57:kernel:96 调度器方向判据不同**：57 按 `m>n` 选 Zn/Nz，56 按 `k>n`——同一 swizzle 模板在单/分组场景的选择维度不同，不是笔误而是 L2 footprint 主轴不同。
15. **35:base:83 SyncAll<true>() 的 true**：模板参数 true = 同步含 AIC 的全核（FalseVersion 只同步 AIV 簇）——SyncAll 的模板参数不是"启用/禁用"而是"同步范围"，误用 false 会漏 AIC。
16. **34:nd_to_nz 经 3rd 目录复用**：35 的 `reduce_scatter_nd_to_nz.h:34` 直接 include `../3rd/mat_mul_v3/op_kernel/mat_mul_nd2nz.h`——官方算子间直接互抄 kernel 头文件而非抽公共库，**"复制而非链接"是官方库的现实做法**。

---

## 四、容易想错的（要避免）

### A 类：这些代码自己写坏/写死的地方（官方也会犯）

1. **34:base_tiling:730-846 两段 24 核写死**：OptimizeLoadBalanceBasicKernel/OptimizeBasicKernelStepK 的所有门限（aicNum==24、m∈[10368,18000] 等）注释明写"暂时适用于24核情况，其他核数目未验证"——**经验值优化不迁移核数，官方自己留了坑**，抄这段公式到非 24 核机器要重新标定。
2. **34:multi_core:702-714 MULTI_CORE_SPLIT_K 支持面极窄**（仅 fp32/transA=false/transB=true/单轮），且 tiling.cpp:710-713 只用 OP_TILING_CHECK 报错拦——这档在 tiling_key 里占位但条件苛刻，容易当成通用档使用。
3. **34:det:1264-1265 orderFlag 双写**：`orderNMFlag=tiling.iterateOrder; orderFlag=!tiling.iterateOrder;` 两个布尔表达同一件事，L2cache/非 L2cache 两套 ReduceKInUb 各自传参，易改一处漏一处（:1304-1328 四路分派里的组合爆炸）。
4. **57:kernel:99,109 `uint32_t coreIdx = AscendC::GetBlockIdx();` 取了没用**（两处死变量）——模板代码里留调试残迹，读者会误以为 coreIdx 参与调度。
5. **35:tiling:492-497 GetTilingKey 的 mmReduceScatterFullMesh**：if/else 两支都赋 true（:488 初始化 true，:506-511 if true→true else→false…实际 else 赋 false 但 commAlg 只可能是 FULL_MESH），三重冗余覆盖；tilingKey 的三个位实际只有 nd2nz/biasCast 在变。
6. **35:base.h:21-27 `__has_include` 两支 include 完全相同**——防御性写法失效残留。
7. **56:kernel:91-110 与 57:kernel:96-114 的 params_ 结构完全一样却 if/else 各写一份**——模板选型只差 Swizzle 一个类型参数，本可用 `using` 选择后共用一份。

### B 类：读者容易踩的坑（对着代码想当然会错）

1. **把 MatmulImpl 当黑盒就会漏同步**：`mm_.Iterate()` + `mm_.GetTensorC()` 之后马上去读 C 的 GM（尤其 HCCL/另一个核读），**必须自加 FIX_M 屏障**（35:compute:130-132 官方都补了）——高阶 API 的"完成"指指令下发完成，不是 FIX 落盘完成。
2. **以为 SetBias 每轮都要设**：splitK/多轮场景 kIndex>0 必须 ClearBias（34:det:641），否则 bias 被加 kCnt 次；反过来以为"设一次管到底"在下一批 tile 又会失效——官方的姿势是"第一个 k 段设、每批 tile 重新设、之后 ClearBias"。
3. **以为 IterateAll(workspace) 是异步的**：34:det:642 `IterateAll(cGlobal[offsetC], kIndex!=index)` 第二参数是 **enAtomic/atomicAddFlag**，不是 18 号笔记里的"async=false=同步"——同名参数在两个版本含义不同（18 号 :284-293 的 IterateAll 第二参数才是同步开关），迁移时按头文件声明核对。
4. **以为 workspace 只要够大**：34:sc:466-467 头部 `MAX_BLOCK_NUM*DEFAULT_BLOCK_LEN*sizeof(int32_t)`（100*8*4=3200B）要跳过再 512B 对齐——系统 workspace 前 16MB 被跨核同步等机制占用（35:tiling:666 的 +16MB 同理），直接把 workspaceGM 当普通缓冲用会踩到通信区。
5. **以为 fp8 要硬件支持**：57/56 证明 A2（910B）无 fp8 硬件时用 uint8 存储 + 软件位运算反量化 + bf16 GEMM 即可跑 FP8 量化模型（PR-268 原文"tested with Qwen3-MoE-30B-A3B-FP8 and DeepSeekR1-0528"）——但代价是**每 tile 权重先过一遍 GM 往返**（fp8→bf16 写 workspace→AIC 再从 workspace 搬 L1），K 大时 GM 流量翻倍，K 小组才划算。
6. **以为反量化要做浮点指数运算**：位运算八连（57:cast:373-397）证明 half 编码可用整数流水构造——想用 exp/log 表去解 fp8 是方向性错误。
7. **以为 GatherMask 只能抽行**：34:fixpipe:144 `GatherMask(ub,ub,7,true,N,params,rsvdCnt)` 用 pattern 7 + 每行 mask=N 实现**按列收拢去 pad**，配合 Muls×1.0 当带 stride 拷贝（:229-249）——GatherMask 的 pattern/参数语义比"抽行"宽得多。
8. **以为 DataCopy stride 单位一致**：57:cast:198-200 `DataCopyExtParams(blockCount, blockLen, srcGap, dstGap, 0)` 里 dstGap 单位是 block(32B)（`(tileLenRoundFp8-loadLen)*sizeof/BYTE_PER_BLK`），而 :325-327 的 MTE3 侧 dstGap 又按元素（×sizeof 不除 32）——**同一结构体两处 gap 单位不同**，抄参数前必查。
9. **以为 KERNEL_TASK_TYPE_DEFAULT 可省**：35:54 / 57:41 / 56:39 全都显式 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`——AIC:1,AIV:2 的配比声明要在 kernel 入口第一句，晚了或漏了核型判断（ASCEND_IS_AIC/AIV）全错。
10. **以为 MC2 的 B 矩阵地址要按 rank 偏移**：35:compute:59-62 注释原文"MC2的计算流中默认B矩阵不变，GM地址无需偏移"——只有 A/C 按 rank 切，B 是全量共享；把 B 也按 rank 偏移是最常见的移植错误。

---

## 五、与我方可迁移清单（官方 Matmul 用法 vs 18 号手写对照是重点）

| # | 迁移项 | 出处行号 | 收益 / 对照 18 号 |
|---|---|---|---|
| M1 | **MatmulImpl 标准调用链**：SetSubBlockIdx(0)→Init(&tiling,pipe)→SetOrgShape→循环{SetSingleShape→SetTensorA/B→SetBias→Iterate→GetTensorC}→End，收尾 PipeBarrier<PIPE_ALL>+SetAtomicNone | 34:base_kernel:66-77,129-175；18 号:150,284-293 | 18 号用 SetTail+IterateAll(workspace) 三件套；官方 BaseKernel 用 Iterate+GetTensorC 拆两步。**小矩阵/要拿回 L0C 结果用 Iterate；整块一次性写 GM 用 IterateAll**——两姿势按 shape 选，我方 swiglu 现走手写 MMAD 的路径可先试 Iterate 短链 |
| M2 | **nTile 反向蛇形 + 互质错位分核 + 尾块轮转**三件套直接抄进我方多核调度 | 34:base_kernel:140-143 + base_block:192-203,206-264 | 18 号用四槽握手摊负载；官方三招零 barrier 摊负载，可叠加 |
| M3 | **编译期冻结 tiling**（constexpr MatmulConfig→GetMatmulApiTiling→MatmulApiStaticTiling 模板参数） | 34:det:497-515 | 18 号仍用运行时 TCubeTiling；固定 shape 赛题（电力赛）可直接模板化省解析开销 |
| M4 | **splitK bias 语义**：kIndex==0 SetBias / 其余 ClearBias / IterateAll(c, atomicAdd) | 34:det:641-642 | 我方 splitK 若手写累加，此处是标准答案 |
| M5 | **AIC 写 fp32 partial 双缓冲 + AIV 2:1 归约 cast**（含 NotifyEvent<PIPE_FIX>/WaitFlagDevLocal 对 + outIndex>1 才等） | 34:det:449-669,1302-1341；sc:183-223 | 18 号 AIV 只做 epilogue；官方把"cast+归约"整段搬 AIV，AIC 纯 Cube。我方 fp32 中间结果落 GM 的场景照抄 |
| M6 | **每 stage 一对交叉 flag 的全双工 AIC↔AIV 握手**（flagCopyBFinish/flagPrologueBFinish 数组） | 57:block_mmad:108-119,248-258,477-479 | 18 号四槽握手是"同一方向 4 深度"；Catlass 是"两方向各 STAGES 深度"——做 AIC/AIV 生产者-消费者流水时此结构更对称 |
| M7 | **unitFlag 0b10/0b11 协议**：末块组合编码，FIX 写回由 0b11 触发 | 57:block_mmad:384-394,413-420 | 省 M_FIX/FIX_M 一对 flag；我方 mmad 收尾同步可减两条指令 |
| M8 | **CrossCoreFlagWithReverse（MAX_REVERSE_DEPTH=15）** | 57:cross_core_sync:18-23,96-116 | 防单向 flag 爆计数的护栏，我方所有 CrossCoreSetFlag 密集段应加同款 reverse 计数 |
| M9 | **纯位运算 fp8→half 反量化八连 + ×256 补偿 + scale 分组 Muls** | 57:cast:349-399,235-266 | soft-fp8 全套（uint8 存储 + (128,128) scale 表 + 软件反量化 + bf16 GEMM）可整体迁到我方 MoE 权重路径；k256=2^8 与 ShiftLeft(7) 的配对关系要一起抄 |
| M10 | **分组核轮转续接**（startCoreIdx=(startCoreIdx+coreLoops)%coreNum）+ 小组关 L2 | 56:gmm:167,208,245-247 | 我方 grouped 算子（gmm/grouplist 族）组边界零空转的标准公式 |
| M11 | **MC2 通算融合骨架**：Hccl Init→Prepare（注册 handle）→per-tile {Compute→全 AIC barrier→Commit}→批量 Wait→Finalize；workspace = 数据段+16MB 通信段 | 35:full_mesh:59-98,100-130,240-252；tiling:632-666 | 18 号无通信维度；我方若有 MoE dispatch/all-reduce 融合需求，此骨架是官方唯一参考实现。**GetTensorC 后必须补 FIX_M 屏障**（35:compute:130-132） |
| M12 | **workspace 三段划分协议**（cToFloatLen→nd2NzWorkLen→biasToFloat + SyncAll<true>）+ host SetScheduleMode(1) 成对 | 35:base:72-89；tiling:408-412 | host/kernel 同步假设成对改，单改一侧必挂 |
| M13 | **回调进阶用法**：SetUserDefInfo(tiling 指针) + SetSelfDefineData(64bit 编码 pingpong) + CopyA/CopyB 回调内握手 | 34:cvp:215,317,36-82 | MatmulCallBackFunc 的两个指针通道足以携带运行期状态；18 号没用回调，此用法解锁"MMAD 主循环内嵌自定义搬运" |
| M14 | **GatherMask pattern7 按列收拢 + Muls×1.0 带 stride 拷贝**做 NZ→ND | 34:fixpipe:141-153,225-252 | 我方 NZ 输出转 ND 现用手写循环，此两条向量指令组合可替换 |
| M15 | **L1 常驻（TSCM）+ 回调一次性装载**：MatmulType<TPosition::TSCM> + ctx.isFirst 守卫 | 34:l1_full_load:150-151,196-198,109-132 | B 权重可全进 L1 的场景（K,N 小）省全部重复搬运；18 号的 PackMatrix 预补齐是另一极，两者按 K·N·dtype 是否 ≤L1 容量二选一 |
| M16 | **平台能力运行时采集**（GetCoreMemSize 六级缓存 + supportL0c2out/supportL12BtBf16 三档 btSize） | 34:tiling.cpp:52-77 | 我方 tiling 常写死 UB/L1 大小，官方姿势全部读平台 |
| M17 | **空核补 flag 纪律**：所有 CrossCore 语义点上，未参与计算的核也必须 SetFlag/WaitFlag 对 | 34:det:1337-1341；multi_core:68-72；35:nd_to_nz:48-52 | 我方多核代码最易漏；把"空核放行"写进 flag 封装 |

**反向清单（不要学的）**：① base_tiling 的 24 核写死经验门限（34:730-846）不迁移；② 57/56 的 if/else 重复 params_（56:91-110）不迁移；③ GetTilingKey 冗余三连（35:488-511）不迁移；④ `__has_include` 同支复制（35:base:21-27）不迁移。

---

## 附：实测数字备忘（抄原文）

- 34:tiling.cpp:70-71：btSize = supportL0c2out ? 1024 : 0；supportL12BtBf16 ? 4096 : 1024
- 34:base_tiling:739/784：baseMNCheck=32768（注释 128*256）；aicNumCheck=24；mataCheck=16384
- 34:base_tiling:793-798："middle-m" [10368,18000]、"middle-k" [13788,19304]、"big-m" [320000,380000]
- 34:base_tiling:823-824：oriStepKValue=8 → optStepKValue=4
- 34:sc_splitk:467 / multi_core：workspace 头部 MAX_BLOCK_NUM*DEFAULT_BLOCK_LEN=100*8；512B 对齐
- 34:fixpipe:30：MM_ALIGN_SIZE=512；AIV_DB_SYNC_FLAG=0x2
- 35:tiling:53：UB_SIZE=196352；:44 CALC_ND_BASIC={6144,4096,2048}；:49 MIN_TAIL=512
- 35:tiling:666：workspace 加 16MB 通信区；:233 commTurn 上限 64；:245-249 fp16 按 64 元素 / fp32 按 32 元素对齐
- 35:base:83：SyncAll<true>()（true=含 AIC）
- 57:kernel:44 / 56:kernel:43：groupSize=128 写死；57:87 computeLen=8*1024；:64 workspace=4*256*256*sizeof(dtype)*aicCoreNum
- 57:cast:40：Alignment=256；:235 k256=256.0f；:351,357：0x4000 / 0x3FFF
- 57:cross_core_sync:23：MAX_REVERSE_DEPTH=15（"set 连续 15 次不等待会导致系统冻结"）
- 57:block_mmad:23：STAGES=2；:68-72 L1A_SIZE/L1B_SIZE 编译期断言
- 57:PR-268.md：软 FP8 已用 Qwen3-MoE-30B-A3B-FP8 与 DeepSeekR1-0528 实测
- 35:README:102,111-112：k∈[256,65535)；A2 支持 2/4/8 卡 full mesh，A3 支持 2/4/8/16/32 卡 double ring
