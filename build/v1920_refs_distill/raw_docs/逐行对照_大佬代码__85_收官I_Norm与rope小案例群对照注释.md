# 85 · 收官 I —— CANN 官方案例库 Norm 与 rope 小案例群逐行对照注释（~27 案例）

> 对象：`官方参考\_cann_cases_ref\` 下 Norm 系 7 案例（33-layernorm / 49-rmsnorm / 50-rmsnorm-grad / 01-add-layernorm / 02-add-rmsnorm-dynamic-quant / 03-add-rmsnorm-quant / 23-dequant-swiglu-quant）+ rope/杂项 6 案例（51-rope / 47-qkv-rmsnorm-rope-cache / 28-fused-floyd-attention / 31-groupnorm-silu / 52-scaled-masked-softmax / 21-deformable-conv2d）+ causal/NSA/lora/gdn/mhc 11 案例（05 / 53 / 55 / 46 / 45 / 54 / 40 / 07 / 06 / 09 / 13 / 14），合计 ~77,000 行。
> **md5 聚类（CRLF 归一）**：05 与 53（causal_conv1d 双胞胎，kernel 主体 md5 近同，05 是"cast-once"强化版）；33/49/50 的 `common/inc/`（tiling_base.h/tiling_templates_registry.h 等）跨案例全同，不复读；50 与 49 的 `reduce_common.h` 同源微改。
> **分层读法（如实注明比例）**：每案例主 kernel + tiling 全文或核心逐行精读，大案例 1,500~2,500 行核心、辅助文件结构扫描；合计实读约 30,000~35,000 行（约 45%）。3 个空案例（10-community-rope-rowgroup-a3 / 12-contest-batchmatmul-maxsum-a3 / 15-contest-quantmatmul-relu-quant-a3，目录存在但 code 0 行）跳过，附注于对比表。

---

## 一、实现方式（每案例一小节带行号）

### 1.1 案例 49-rmsnorm（RmsNorm 四模板官方实现，op_kernel ~1,900 行 + host tiling 659 行）

**四模式分派**（`op_kernel/rms_norm.cpp`）：
- :24-27 四个 tiling key 宏：NORMAL=0 / SPILT_D=1 / MERGE_N=2 / SINGLE_ROW=3。
- :29-34 `GENERAL_OP_IMPL` 宏：`op.Init(...)+op.Process()` 一行展开，避免手写重复三行。
- :36-61 kernel 入口：`GET_TILING_DATA` 后 if-else 链按 TILING_KEY 选模板；1110/1120/1130/1010/1020/1030 是 910 老 SoC 的 `KernelRmsNormWholeReduceSum` 六组合（DTYPE×IF_ALIGN）——老 SoC 走专用 whole-reduce 版本。
- :49-59 模板参数直接用 `DTYPE_X, DTYPE_GAMMA` 宏，一份代码覆盖 fp16/bf16/fp32×fp32 六种实例化。

**公共底座**（`op_kernel/rms_norm_base.h`）：
- :96-98 `IS_X_FP32 / IS_GAMMA_FP32 / IS_MIX_DTYPE` 三个宏：混合精度判据 = x 非 fp32 且 gamma 是 fp32——整个家族靠它分叉。
- :101-110 `findPowerTwo`：位运算 OR 链（n|=n>>1/2/4/8/16）求不大于 n 的最大 2 的幂，用于二分归并 reduce 的首块大小。
- :112-132 `ReduceSumHalfIntervalToRepeat`：半区间折半归并——先尾部 `Add(src,src[bodyCount])` 对齐，再 `while(bodyCount>16) bodyCount/=2` 自体相加，最后一段 Add 到 dst。全程零临时 buffer、原地归约。
- :134-165 `ReduceSumFP32`：标准"折叠到 64 列再 WholeReduceSum"套路——:139 mask=64；:150 `Duplicate(work,0,64)`；:153-158 body+tail 两次 `Add(...,mask,repeatTimes,repeatParams)`（src1RepStride=0 把 work 当广播累加器）；:160-163 `SetMask<float>(64)` 后 `WholeReduceSum<float,false>`（只 AIV 执行）。
- :173-201 `ReduceSumFP32ToBlock`：同上但末步用 `BlockReduceSum`（结果落到 32B block，每 8 float 一组），供多行 rstd 并排。
- :203-219 `BlockReduceSumFP32`：count 必须是 8 的倍数，body/tail 两段 `BlockReduceSum`，dst 每 repeat 前进 8。
- :222-254 `DataCopyCustom` 三个重载：`if constexpr (is_same<U,LocalTensor>)` 区分 GM→UB（带 padParams）与 UB→GM（无 pad），一函数三种搬运方向。
- :256-265 `RoundFloat2Int8`：fp32→int32(CAST_RINT)→deqScale=1.0→int32 转 half(CAST_NONE)→int8(CAST_TRUNC) 四段 cast 链——fp32 直接到 int8 没有指令，要绕 half。

**主模板 KernelRmsNorm**（`op_kernel/rms_norm.h`）：
- :33-42 核间分配：前 `GetBlockNum()-1` 个核各搬 block_factor 行，末核拿余数 `num_row-(N-1)*block_factor`；GM 指针按 `blockIdx_*block_factor*num_col` 偏移。
- :44-53 InitBuffer：inQueueX/inQueueGamma/outQueueY/outQueueRstd 四队列 BUFFER_NUM=1；:49-51 x 是 half/bf16 或 is_gemma 时才额外开 `x_fp32_buf`（ub_factor*sizeof(float)）——按需分配省 UB。
- :90-103 Process：gamma 只 CopyIn 一次、常驻 UB 整个 Process 复用（:92-93 DeQue 后一直持有，:102 才 Free）；行循环 `i_o_max=CeilDiv(row_work,row_factor)`，末轮传 row_tail。
- :105-117 SubProcess：两层循环（外层 rowFactor 行一批，内层逐行）；rstdLocal 一次 AllocTensor 攒 row_factor 个 rstd，批满再 EnQue→CopyOutRstd（:107,115-116）——rstd 攒批写，避免每行一次小搬运。
- :171-212 Compute 三步：①cast+平方（:182-190，fp16/bf16 先 `Cast(xBufFp32,...CAST_NONE)` 再 Mul，且 :188 cast 完立刻 FreeTensor xLocal 提前归还队列槽）；②:194 `ReduceSumHalfInterval(sqx,num_col)` 返回标量→:195-196 `SetFlag/WaitFlag<HardEvent::V_S>` 手动同步→:197 `1/sqrt(reduceOut*avg_factor+epsilon)` 标量运算→:198 `rstdLocal.SetValue`；③:203-210 `Muls(sqx,x,rstdValue)` 后 `ComputeMulGammaCast`。
- :134-169 ComputeMulGammaCast：四象限 if constexpr——x fp32（gamma 直接 Mul 或 gemma 加 1）；混精（sqx 直接乘 fp32 gamma，:149-151，y 是 fp16 时省一次 cast）；常规（gamma 先 cast 到 fp32 再 Mul，:152-159）；half 用 CAST_NONE、bf16 用 CAST_RINT 回写（:162-166）。
- :56-71 InitRstdData：把 rstd 输出区先整片清零（Duplicate 0 后按 row_factor 分块 DataCopy）——预清零防尾块脏数据。

**SplitD 模板**（`op_kernel/rms_norm_split_d.h`，num_col 超 UB 时按 D 维切块、行方向 rowFactor=64 一批）：
- :87 `row_factor=NUM_PER_REP_FP32(64)`——固定 64 行一批，sum_buf 按 `row_factor*8` float 布局。
- :98-112 Process 三级循环：iOuter(行批)→jMax(col 块)→jInner；:104-107 `jFactor=ub_factor*row_factor` 决定一轮搬多少列。
- :114-129 SubProcess 流水：ComputeFormerPrecision（逐行逐块累加平方和进 sumLocal）→ComputeRstd（64 行一次算 rstd 向量）→ComputeLatter（`jMax-1` 先算完整块、:124-126 再回头算前面 j——**先尾后头**，让尾块计算紧贴 rstd 就绪）。
- :139-189 ComputeFormerPrecision：每行内 jOuter 主循环 + 尾轮两段；:158-164 每个 jOuter 后 `SetFlag/WaitFlag(V_S)` 把 sumLocal 的 float 读回标量 reduceOut 累加——**逐标量累加而非向量归约**，用事件对硬同步 S/V 往返。
- :191-209 ComputeSumPrecision：DeQue x→cast fp32→`Mul(sqx,xFp32,xFp32)`→`ReduceSumHalfInterval(sumLocal,sqx,num)`，结果落在 sumLocal[jInnerIdx*8] 的 8-float 槽。
- :246-258 ComputeRstd 向量化：`Muls(avg_factor)→Adds(epsilon)→Sqrt→Duplicate(1)→Div(1/rstd)`——五条向量指令整批 64 行一次算完，无标量往返。
- :260-332 ComputeLatter/ComputeY：gamma 也按 j 块 CopyIn（:273-278）；ComputeY 里 :287-291 又一次 V_S/S_V 事件往返读 rstdValue 标量。
- :334-339 CopyOutY：按 `(i_idx*num_col+j_idx*ub_factor)` GM 偏移散写。

**MergeN 模板**（`op_kernel/rms_norm_merge_n.h`，numCol≤2000 且 910B：多行一次进 UB 整体 reduce）：
- :60-77 InitVar 里 tiling 直接给 mulLoop/mulTail/dstRepStride（host 算好 repeat 参数下发，kernel 不算）。
- :90-102 Process：gamma 先 CopyIn，非 performance 分支 `BroadCastGamma(gammaLocal)` 广播成多行布局。
- :126-142 CopyIn：`isNumColAlign` 时一次 DataCopy 搬 `calc_row_num*numCol`；不齐走 DataCopyPad 多 blockCount（注释明写"only support v220"）。
- CopyInGamma（:134 起）：half/bf16 gamma 先搬进临时 sqxBuf 再 cast 到 fp32 gammaLocal，且用 `SetFlag/WaitFlag<HardEvent::MTE2_S>` 硬同步——MTE2 搬完才能 V cast。

**SingleRow 模板**（`op_kernel/rms_norm_single_row.h`，仅混精 x fp16 + gamma fp32）：
- :31-40 InitBuffer：inQueueX 按 `T_GAMMA`(fp32) 大小开，CopyIn 时 `ReinterpretCast<T>` 按 half 搬（:80-87）——一个 buffer 双类型复用。
- :59-68 Process 整个包在 `if constexpr (IS_MIX_DTYPE)` 里，非混精直接空函数（tiling 层保证不会进）。

**WholeReduceSum 模板**（`op_kernel/rms_norm_whole_reduce_sum.h`，910 老 SoC 专用，tilingKey 1110~1030）：
- :77-107 Process：rstd 每 64 行攒一批 EnQue/CopyOut（:96-101 `rstd_once_row=64`）；尾块 `CopyOutTailY` 单独处理。
- :129-152 SubProcess910：IF_ALIGN 一次 `DataCopy(xLocal, xGm, num_col*calc_row_num)`；不齐逐行 DataCopy 到 num_col_align。
- :156-193 ComputeRstd：`repeat_time=calc_row_num/255` 分段（MAX_REAPEAT=255 是单 repeat 上限），逐行 `ReduceSumHalfInterval(sqx[i*8], sqx[i*align], num_col)`。

**Host tiling**（`op_host/rms_norm_tiling.cpp`）：
- :21-49 常量：UB_FACTOR_B16=12288 / B32=10240（gemma 版 10240/8192）、SMALL_REDUCE_NUM=2000（merge_n 门槛）、MODE_MERGE_N=2/MODE_SINGLE_ROW=3。
- :111-168 CheckInputShape4RmsNorm：gamma 维必须等于 x 末几维（:141-144）、rstd 可广播（:161-165 允许 dim==1）。
- :170-236 CalMixDtypeTiling 四模式顺判：①`numColAlign<=2000 && isSoc910B`→MergeN，rowFactor=ubSize/oneRowBufSize（:191-197）；②Normal 缓冲放得下（:199-206）；③SingleRow 用"砍掉 x 的 bf16 槽"重算（:208-217，x 只需 1 份 half + 1 份 fp32）；④兜底 SplitD，`tmpCol=(ubSize-固定开销)/oneColSize` 再 16 对齐（:219-235）。
- :238-505 Tiling4RmsNorm 主函数三分支：910 老 SoC（:327-376，含 :343-345 rowFactor 16 对齐、:351-374 rowFactor==0 时算 onceReduceMaxCols 的复杂 UB 预算公式）；混精（:377-390 走 CalMixDtypeTiling）；910B（:391-441）——:392-397 "performance 快路径"判据（xDim 2/3、dim0≤512、dim1≤8、numCol≤5120、fp16/bf16）打 isPerformance=1 标记；:398-427 SplitD 的 ubFactor 收缩循环（:419-426 `while(numCol%ubFactor!=0 && 余数<16) ubFactor-=16`——把尾块余量压到 0 或 ≥16）；:428-439 MergeN 行数预算 `rowFactor=ubSize/(numColAlign*16+260)`（经验公式 260B/行开销）。
- :447-452 `mulLoop=numColAlign/64`、`dstRepStride=numColAlign/8` 下发。
- :454-461 tilingKey 合成：老 SoC `colAlign*100+SocVersion*1000+modeKey+dtypeKey*10`，910B 直接 modeKey——与 kernel 侧 0/1/2/3 及 1110~1030 对应。
- :289-292 workspace 固定 `usrSize 256 + 16MB sys`。
- :637-653 TilingPrepare4RmsNorm 只抓 SoC 版本/核数/UB 大小进 CompileInfo；两个 IMPL_OP_OPTILING（RmsNorm + GemmaRmsNorm）复用同一 prepare。

**reduce_common.h（跨案例复用件，50/02/03 同源）**：
- :54-78 `ReduceSumForSmallReduceDim`：按行折叠——外层 repeat(行数)≤255 分段，内层对 numLastDim 按 64 列步进 `Add(tmp,src[i],tmp,elemNum,repeat,{...repStride})`（跨行 repStride 折叠进一条指令），最后 `WholeReduceSum`。
- :85-95 `ReduceSumMultiN`：(N,D)→(N,1) 小 D 专用，tmpLocal 需要 (N,64)。
- :108-132 `ReduceSumHalfInterval`（tensor 版）：与 base 版同思路，`findPowerTwo` 起步折半自加，最后 SetMask+WholeReduceSum；:128 `g_coreType==AIV` 守卫。
- :134-160 返回 float 版：额外 V_S 事件同步后 `GetValue(0)` 返回标量——把"向量归约→标量"封装成一个函数，调用处少写 4 行同步。

### 1.2 案例 33-layernorm（LayerNormV4 六模板 + 策略类组装 + tiling 模板注册表，op_kernel ~2,700 行 + host ~1,800 行）

**六模板分派**（`op_kernel/layer_norm_v4.cpp`）：
- :33-37 transpose 五个 tilingKey 宏（200/210/211/220/222 = dtype×rstdType 组合）。
- :102-184 入口 if-else 全景：100~122 SingleRead、200~222 Transpose、**700~702 General（策略类组装版）**、600~602 Align、1600~1602 AlignLimit、2600~2602 One；:114-116 `g_coreType==AIC` 直接 return——LayerNorm 是纯 V 算子，AIC 核空跑兜底。
- :39-46 `INVOKE_..._SINGLE_READ_IMPL`：用 `GET_TILING_DATA_WITH_STRUCT`（结构化 tiling 强转，比 GET_TILING_DATA 少一次字段拷贝）。
- :57-73 General 版不用宏实例化老式类，而是 **Catlass 式策略组合**：`TileCopy→SubBlock→Block(CopyInX/CopyOut)` 六个策略类拼出 `KernelLayerNormBasic<CopyInBlock×3, CopyOutBlock×3, Tfm, Tweight>`，再 `Arguments{...}` 结构体传参 + `ToUnderlyingArguments` + `kernel()` 仿函数调用（:69-72）——现代 kernel 框架写法。

**General 主核**（`op_kernel/kernel/kernel_layer_norm.h`）：
- :46-51 UB 预算常量：NORMAL_UB_SIZE=128K / NEED_UB_SIZE=188K / OTHERS_UB_SIZE=3K / TMP=1K / MEAN=512B（meanLocalSize=512/4=128 个 mean 攒批）。
- :82-111 `operator()`：:83-85 `GetBlockIdx()>=blockDim_` 早退（冗余核保护）；:90 `curMeanIndex_=curLoop_%meanLocalSize_`——mean/rstd 在 128 槽环形 buffer 里攒批；:94-102 攒满 128 个才 S_MTE3 同步后一次 CopyOut mean+rstd（两路 block 策略类并发写），`MTE3_V` 放行 V 继续用 buffer；:104-110 循环结束残批补写。
- :116-124 **裸指针解析 tiling**：`*((__gm__ uint64_t*)args.tiling)` 直接按偏移读 coreNum/colSize/rowSize/eps/space/coefficient/nullptrGamma/nullptrBeta——不走 GET_TILING_DATA，省结构体，但要求 host 写入顺序严格一致。
- :128-136 行数≤核数时 blockDim=rowSize、loopCount=1（一行一核）；否则均分+tailBlock。
- :139-147 tileLength 动态算：`maxtileLength=usedUb/4`，`maxtileLength/2 > blockLength ? blockLength : maxtileLength/2`（一半留给 calc 一半给 y/中间量）。
- :162-186 InitGmBuffer：前 tailBlock_ 个核 loopCount+=1，GM 偏移公式 :167-175（前核多一行时后核偏移要补 `blockLength*tailBlock_`）。
- :189-210 InitBuffer：**单块 totalBuf_ 拿满 space_，再 GetWithOffset 手工切** xLocal(整块)/calc/y(各 tileLengthAligned)/tmp/mean/rstd——不用队列，全手排 UB 布局。
- :212-266 ProcessNormCoefficient 两遍扫描：第一遍逐 tile `Muls(coefficient)→ReduceSum(yLocal[i],...)` 分段和→:235 对分段和再 ReduceSum→V_S 同步后 :240 GetValue 得 meanX；第二遍同结构算方差→:262-263 `varX_`、`rstd_=1/sqrt(var+eps)`；每 tile CopyIn 后 :231-232 `V_MTE2` 事件——**V 算完才放行下一次 MTE2 搬运**，手写单缓冲流水。
- :268-308 ProcessNormX：逐 tile `Adds(-mean)→Muls(rstd)→Mul(gamma)→Add(beta)→CopyOut`；:290-302 nullptrGamma/nullptrBeta 判空跳过（gamma/beta 可空指针，tiling 下发标志）；:305-306 `MTE3_MTE2` 事件把"写出完成"接到"下一次搬入"——同 buffer 复用闭环。

**策略类文件**（block/subblock/tile 目录，各 34~52 行）：
- `tile/tile_copy.h` :20-40 TileCopy 仿函数：fp32 直接 DataCopyPad；fp16/bf16 搬到 `xLocalTfm[dataSizeAligned]`（UB 后半段暂存原始类型）再 Cast 回 xLocal 前段——一个 buffer 前后段复用，cast 不占额外队列。
- `block/block_layer_norm_copy_in_x.h` :21-33 Block 层：`if constexpr(!is_same_v<SubBlock, SubBlockEmpty>)` 先调 SubBlock 再调 BlockEpilogue——空策略编译期裁剪。

**Align 模板**（`op_kernel/layer_norm_v4_align.h`）：
- Process :104-140 former/tail 双段核分配（formerNum 个核跑 loopCount 轮 + 余数轮）。
- :156-163 `DataCopyStruct{blockCount, blockLen, ..., rightPadding=rowAlign-rowSize}` 用 `DataCopyInContiguous` 高阶 API 带右侧 pad 对齐搬运。
- :171-189 逐行 mean：`ReduceSum(yLocal[rowOff], yLocal[rowOff], yLocal[rowOff], rowSize)` 用自身当 tmp；:172-174 `SetEvtFlag<HardEvent::V_S>()`+GetValue+`SetEvtFlag<S_V>()`——**简化版事件 API SetEvtFlag 自动 FetchEventID**，比 49 号的 GetTPipePtr 写法短一半。
- :196-204 平方/rstd 同结构；:207-215 gamma 按 `rowAlign` pad 搬入复用 xLocal 空间（0 号行已算完腾出）。

**Transpose 模板**（`op_kernel/layer_norm_v4_transpose.h`，873 行，行转置布局处理）：
- :79-84 CalcGeneralParams：`bFormerFactor=CeilDiv(colLength,16)`、`formerLoops=colLength-16*(bFormerFactor-1)`——按 16 列（fp16 32B block）分组做 5HD 转置。
- :87-110 CopyInPad：每 16 行一组 `DataCopyPad` blockLen=row*bFormerFactor、rightPadding 补齐 rFormerAxisAlign，尾组 `Duplicate 0` 填洞（:103-107）。
- :112-148 CopyInGammaBeta：gamma/beta pad 到 16 对齐，fp16 时 `gammaTensor[localOffset]` 暂存原始数据、`Cast(gammaFp32, gammaTensor[localOffset],...)` 转出；fp32 时 `gammaFp32=gammaTensor` 别名零拷贝。
- :150-180 DoTranspose：取 `GetPhyAddr()` 裸地址组 `srcLocalList/dstLocalList[16]`，`TransDataTo5HDImpl` 一次 16 行转置（srcRepStride=1/dstRepStride=16；repeatTimes==1 时 stride 归 0 特判）。
- :182+ DoReshape：`Copy` 跨行 gather——`{bFormerFactor*lineBlockNum, lineBlockNum, ...}` repeat 参数把转置后的 16 组重新串成连续行，`bFormerFactor*BLOCK_NUM_PER_REP*lineBlockNum<MAX_REP_NUM` 守卫 255 repeat 上限。
- 转置后每行连续，norm 计算与 align 版同构。

**SingleRead 模板**（`op_kernel/layer_norm_v4_single_read.h`）：
- :60-91 前尾核 GM 偏移三段式（tailLoop 内 +1 轮 / numBlocks-1 尾核拿 tailNRow）。
- :131-137 **DataCopyPad 的 sizeof(Tfm)==2 条件偏移**：`xLocal.ReinterpretCast<Tfm>()[(sizeof(Tfm)==2)*tileLength]`——fp16 时搬到 buffer 后半段留 cast 空间，表达式乘法技巧替代 if。
- :163-171 **acc_val 技巧**：`ReduceSum` 后 `acc_val=GetAccVal(); value=*reinterpret_cast<float*>(&acc_val)`——直接读 accumulator 寄存器标量，不走 UB GetValue，省 V_S 同步。

**Host tiling 框架**（33 号独有的 TilingTemplatesRegistry 多模板架构）：
- `op_host/layer_norm_v4_tiling.cpp` :22-25 主入口只有一行 `TilingRegistry::GetInstance().DoTilingImpl(context)`——分派全部交给注册表。
- 各模板 `REGISTER_OPS_TILING_TEMPLATE(LayerNormV4, XxxTiling, priority)` 按优先级注册（welford=4000）；每模板实现 `IsCapable()/DoOpTiling()/DoLibApiTiling()/PostTiling()/GetTilingKey()`。
- `layer_norm_v4_welford_tiling.cpp`（未启用，IsCapable 恒 false）:52-118 IsValidTileLength 逐项累加 UB：x/y/mean/rstd/gamma/beta 双缓冲 + welfordTemp + **三个高阶库 API 的 temp buffer 用 `GetWelfordUpdateMaxMinTmpSize/GetWelfordFinalizeMaxMinTmpSize/GetNormalizeMaxMinTmpSize` 查询**（:103-111）；:120-131 DoLibApiTiling tileLength 以 64 步进试探最大可用值（`while(IsValidTileLength(tile+128)) tile+=64`）；:146-150 tilingKey=模板 key×权重+dtypeKey。
- `layer_norm_v4_merge_n_tiling.cpp`（178 行）：merge_n 布局的 host 预算，同模式。
- :47-50 CompileInfo 额外带 `isRegBase/blockSize=GetUbBlockSize/vectorLength=GetVRegSize`——把平台特征下沉给 kernel。

### 1.3 案例 01-add-layernorm（AddLayerNorm 八形态单类模板，op_kernel ~3,300 行 + host 680 行；精读 ~1,100 行）

**入口与 key 语义**（`op_kernel/add_layer_norm.cpp`）：
- :21-24 入口签名 9 个 GM（x1/x2/gamma/beta/bias/y/mean/rstd/x 输出 + workspace/tiling）。
- :35-179 36 个 TILING_KEY 分支全部映射到同一个类 `KernelAddLayerNorm<4 dtype, TILING_KEY>`——**key 本身就是模板参数**，类内用宏位段解码。
- :143-148 key 62/162 是 BetterUB 变体（half 专用）；:149-172 70/80/72/82×10 是 NormalSpecialReduce；:173-178 190/192 是 SingleRowLessTensor。
- :25 TPipe 在入口函数构造、传引用给 op——所有分支共用。

**key 位段解码**（`op_kernel/add_layer_norm_kernel.h:23-38`）：
- `IS_ADDITIONAL_OUTPUT_ENABLE=((key%1000)/100==1)`（是否输出加和后的 x）、`IS_NORMAL_CASE=((key%100)/10==0)`、SLICE=1、SINGLE_ROW=2、SINGLE_ROW_EXT=3、NORMAL_BIG_N=4、SLICE_EXT=5；个位：0 无 bias / 1 bias-逐块 / 2 bias-广播。
- :34-36 `IS_CAST_BEFORE_ADD=!is_same<T_X1,T_X2>`——x1/x2 类型不同（如 fp16+fp32）在加之前 cast。
- 宏全部算术展开于编译期，零运行时分支。

**按形态条件 InitBuffer**（`add_layer_norm_kernel.h:121-186`）：
- normal：x1/x2/y 队列按 `row_step*num_last_dim_aligned`，gamma/beta 只按 num_last_dim（整行常驻）；:128-130 x_buf_fp32 大小混精时 `*2*sizeof(float)`（x1+x2 两个 fp32 槽）。
- slice/slice_ext：只按 `last_dim_per_time` 开，gamma/beta 整行（ext 版也切成 per_time）。
- :181-186 additional output（x 输出）队列在需要时才开；SINGLE_ROW_EXT 与 y 共用队列省一块 buffer。
- :178-179 mean/rstd 队列按 row_step 个 float。

**Normal 主流程**（:203-247 ProcessNormal）：
- :206-208 gamma/beta 开头一次性 CopyIn+DeQue 常驻整个 Process。
- :213-243 行循环分主体行（row_step 一批）与尾行两段，行内：CopyIn(row_idx,row_step)→bias 处理（PRESENT 时 ：217 用 x1 队列顺带搬 bias 的行内偏移段 `row_idx*row_step*num_last_dim+col_offset`；BROADCAST 时 :219 AddBiasBroadCast）→CopyOutAdditionalOutput→CopyOut。
- :210 bias_local 只在 BROADCAST 分支 DeQue，PRESENT 分支根本不碰 bias 队列——同一类里两形态不同路径。

**切片版主流程**（`add_layer_norm_kernel.h:280-440`，numCol 超 UB 按列切块）：
- :282-284 每行 AllocTensor mean/rstd 单元素。
- :286 `Duplicate(z_local_fp32, aveNum, last_dim_per_time)` 预置 1/numCol 广播向量，后 :377 `Mul(y,x,z)` 直接完成除法——不用 Muls 标量。
- :288-337 列循环：CopyIn x1/x2→（T 为 fp32 时若 NEEDCAST 则把 fp32 数据 cast 回 fp16 再 Add——x1/x2 类型混合时统一到 GM 原生精度）→Add 到 `x_local_fp32[col_offset]`；bias 逐块从 GM 搬（:311-330）或广播加。
- :331-345 additional output：fp32 时 `Adds(x_local,x_fp32,ZERO)`（复制），half CAST_NONE / bf16 CAST_RINT 回写。
- :347-353 mean 累加：`Mul(y,x,z)→ReduceSum→V_S 同步→ave_tmp+=GetValue(0)`——**每列块一次标量往返**。
- :359-381 var 第二遍列循环：`Adds(x,-ave)→Mul(x,x)→Muls(aveNum)→ReduceSum→GetValue` 累加→`rstd=1/sqrt(var+eps)`；x_local_fp32 全程常驻 UB 不回写 GM（切片版用空间换二次访问）。
- :383-437 第三遍算 y：`Muls(x,rstd)→gamma cast→Mul→beta cast→Add→cast 回 T`；gamma/beta 也按 col_offset 切片取（align 版 gamma 整行常驻、切片版按需）。
- :438-440 mean/rstd EnQue 后 CopyOutSlicePhase2 逐行写出。

**base.h 低阶函数库**（`op_kernel/add_layer_norm_base.h`）：
- :14 `#include "impl/dav_c220/kernel_operator_reg_others_impl.h"`——直接 include 芯片级实现头（拿 GetAccVal 等底层 API）。
- :63-74 `ReduceSumFP32` 单函数版：`ResetMask()→ReduceSum(src,src,src,count)→GetAccVal<float>()` 三行完成"归约+取标量"，注释明写 only support count≤255*64=16320。
- :76-108 `ReduceSumShort`：跨行折叠——`repStride=align_len/8`，`Add(tmp,tmp,src[index],elementNum,repeat,{1,1,1,1,1,repStride})` 把 numLastDim 方向折叠进 8 元素，再 BlockReduceSum 按 repeatTimesV1 分段。
- :220+ base 尾部有 fp16 transpose-or 合成（Or<int16_t> 做 bf16/half 双路合并）与 `Level0MulFp32Short/Level0AddFp32Short`（:243-346）：`Mul(dst[elemIndex], src0[index], src1[elemIndex], maxElemFp32, repeat, {1,1,1,repStride,0,repStride})`——**多行×短行的广播乘/加，dst 紧凑、src0 跨行 repStride**，repeat 超 255 分段。
- :28-42 `DataCopyEx` 带默认参数的 DataCopyPad 包装（count=1、padParams={} 默认）。

**Host tiling**（`op_host/add_layer_norm_tiling.cpp`）：
- :46-48 三个 SPECIAL 常量：60/70/80（normal-special、special-reduce、big-N-special-reduce）。
- :82-84 TILING_TYPE 枚举与 :191-245 依据 numFirstDim/numLastDim/UB 容量选型。
- :565-578 `firstDimPerTime>MAX_REPEAT_TIMES(255)` 时压回 255；:570-573 NORMAL_SPECIAL_REDUCE 且 numCol<BIG_N_MAX_D 时降级 NORMAL_BIG_N_SPECIAL_REDUCE。
- :581-611 tilingKey 累加组装：形态（100/10/20/...）+bias（1/2）——与 kernel 位段解码严格对应。
- :344-348 workspace 按 `OUTPUT_X_INDEX+additionalOutputNum` 等系数估算。

### 1.4 案例 03-add-rmsnorm-quant（Add+RMSNorm+双量化输出，op_kernel ~1,780 行 + host ~1,100 行；精读 ~1,300 行）

**入口与模板三参数**（`op_kernel/add_rms_norm_quant.cpp`）：
- :26-28 `DTYPE_ZERO_POINTS1` 默认 int32 的宏兜底。
- :37-45 三个 tilingKey：0=Normal / 1=SplitD / 3=SingleN；模板 `KernelAddRmsNormQuant<TX,TScale,TOffset, RN, A, PT>`——RN=residual 输出、A=输出加和 x、PT=per-tensor 量化，三个 bool 全部 false（本案例是 per-channel）。

**可选参数条件初始化**（`op_kernel/add_rms_norm_quant.h`）：
- :59-64 `hasZeroPoints1/hasBeta/divMode` 来自 tiling；:65 `hasScales2 = tiling && !PT`——per-tensor 时 scales2 必然不存在，编译期排除。
- :88-114 initOptionalParams：hasBeta 才开 inQueueBeta；hasZeroPoints1 才开 zeroPoints1Buf；hasScales2 才开 outQueueY2/scales2Buf/tmpBuf 及嵌套的 zeroPoints2；RN 才 SetGlobalBuffer resOutGm——**六个可选输入全部条件化，不用的分支零 UB 占用**。
- x2 复用 sqxBuf（:140-145：half/bf16 时 `x2Local = sqxBuf.Get<TX>()[ubFactor]`——sqxBuf 前半 fp32、后半原始 x2，一块两用）。

**Add 三象限**（:152-186 CopyIn 内联）：
- half&&!PT：直接 `Add(xLocal, x1Local, x2Local)` 在 half 域相加再 cast fp32（:156-160）——half 加法省一次 cast，但精度低。
- bf16||PT：两边分别 cast fp32 后 fp32 域 Add，再 `CAST_RINT` 回 bf16；hasBeta 时还要再 `Cast(fp32, xLocal_bf16)` 往返一次（:172-175，注释"有beta的bf16场景，做一个x->bf16->fp32的转换"——保证 x 输出与后续 norm 计算的舍入一致性）。
- fp32：Add 后 `Adds(xLocal, x1Local, 0.0)`——**用加 0 实现 fp32 张量复制**。
- :189-194 A 模板参数控制 x 输出：EnQue→DeQue→DataCopyOut，否则直接 Free。

**RMSNorm 计算与 residual 输出**（`add_rms_norm_quant.h:213-243` Compute）：
- `Mul(sqx,x,x)→Muls(avgFactor)→ReduceSumCustom→Adds(eps,1)→Sqrt(1 个元素)→Div(1/sqrt)`——**归约结果只有 1 个元素，Sqrt/Div 都按 1 元素做**（49 号是整行 64 元素向量做，这里是标量化最简版）。
- :230-236 V_S/S_V 事件往返取 rstdValue 标量后 Muls 全行。
- ComputePart2 :246-283：half 域乘 gamma（cast fp16→Mul→cast 回 fp32）vs bf16 域乘；:263-271 RN 时把 norm 后的 fp32 cast 回 TX 写 resOutGm（residual 输出，供下一层复用）；:272-281 hasBeta 时 cast beta 加回。

**doQuant 量化双输出**（:285-336）：
- :287-289 `V_MTE2` 事件守卫（scale/zeroPoints 搬运完成才进量化）。
- scales2/zeroPoints2 先行（:291-300），RoundFloat2Int8 产出 y2。
- PT 分支 ：303-309：**标量 scale 直接 `scales1Gm.GetValue(0)` 从 GM 读**（bf16 用 ToFloat 包装），`Muls(x, x, 1/scale)`——把除法换乘倒数，per-tensor 时根本不搬 scale 进 UB。
- doScales（base.h:135-147）：divMode 用 `Div(quant,y,scales)`，否则 `Mul`——host 侧 divMode attr 直通。
- doZeroPoints（base.h:149-158）：hasZeroPoints 守卫，fp32 域 Add。
- :327-333 `RoundFloat2Int8`：fp32→int32(CAST_RINT)→SetDeqScale(1.0)→int32→half(CAST_NONE)→int8(CAST_TRUNC) 四段链（与 49 号 base 同款）。

**base.h 量化辅助**（`add_rms_norm_quant_base.h`）：
- :163-186 CopyInScales：bf16 时搬到 `scalesBuf.Get<bfloat16_t>()[ubFactor]`（buf 后半段暂存原始）+ MTE2_V 事件 + cast 到前半段 fp32。
- :188-215 CopyInZeroPoints：int32 与 bf16 双路径，int32 路径 `Cast(zeroPointsFp32, zeroPointsInt32, CAST_NONE)`——int32→fp32 也用 Cast 指令。

**Host tiling**（`op_host/add_rms_norm_quant_tiling.cpp`）：
- :36-38 MODE_NORMAL=0/SPLIT_D=1/SINGLE_N=3（注意 2 被跳过，与 49 号对齐）。
- :106-109 tilingKey = modeKey*10000 + biasKey*BIAS_WEIGHT + out2Key*... 加权合成。
- :184-228 CalcModeAndUbFactor 三档：`blockFactor==1 && numCol<=singleUbFactor`→SingleN；超 UB→SplitD；否则 Normal。:215-226 每个 modeKey 分支都有 OP_LOGD 打印模板名——**调试日志把选型写进日志**。
- :143-157 divMode attr 直通 tiling；:143 注释"可选参数占用ubFactor的大小, 有beta和s2时，才是新增场景，否则不做改变"——UB 预算按可选输入收缩。
- :352+ simplifiedKey 字符串拼接（"diy," 前缀）进调优仓库。

### 1.5 案例 02-add-rmsnorm-dynamic-quant（Add+RMSNorm+动态量化双输出，op_kernel ~1,570 行 + host ~1,000 行；精读 ~1,200 行）

**入口与三模板**（`op_kernel/add_rms_norm_dynamic_quant.cpp`）：
- :23-30 输出 7 个 GM：y1/y2（两路 int8/int4 量化输出）+ x（residual）+ outScale1/outScale2（动态 scale）。
- :35-40 key 0 = "Do Nothing"（tiling 层判定不支持时空转）；1=Normal / 2=SingleRow / 3=SliceD。
- :28-29 `GetUserWorkspace(workspace)` 显式分离用户 workspace 与系统 16MB 头。

**Base 类状态机**（`op_kernel/add_rms_norm_dynamic_quant_base.h:22-140`）：
- :55-57 末核 rowWork 取 tail、rowStep 取 `min(firstDimPerLoop, rowWork)`；:58-59 rowTail_ 尾批行数、gmOffset_ 核偏移。
- :66-77 **量化输出标志四态机**：`isOld=(flag1==-1 && flag2==-1)`（老接口）、`oldDouble`（老双输出）、`newSingleFirst/Second`（新单路开关）——同一 kernel 兼容新旧两种 API 语义，靠 flag 组合分派。
- :63-66 quantMaxVal：int8 用 `DYNAMIC_QUANT_DIVIDEND`（127），int4 用 `DYNAMIC_QUANT_DIVIDEND_INT4`（7）——**T_Y 模板参数决定量化位宽**。
- :81-93 y 的 GM 偏移 int4 时除 2（half byte packing）。
- :99-106 InitInGlobalTensors：smooth1/smooth2/beta 全部 SetGlobalBuffer，不用时无害（flag 控制不读）。

**Normal kernel 主体**（`op_kernel/add_rms_norm_dynamic_quant_normal_kernel.h`）：
- :74-87 主循环两段（rowStep 整批 + rowTail_），每批 `ComputeRmsNorm→ComputeDynamicQuant`。
- :168-206 ComputeRmsNorm：`Mul(y,x,x)` 一次全批平方→逐行 `ReduceSumHalfInterval` 取标量→`1/sqrt(sum*aveNum+eps)`→S_V 同步→`Muls(x, x, rstd)` 原地归一化→gamma cast 一次、逐行 `Mul(x,x,gamma)` 广播→betaFlag 时同样模式 Add beta。**norm 后的 fp32 y 直接保留在 xBufFp32，没有 cast 回 fp16**——为后续量化保留精度。
- :212-313 ComputeDynamicQuant：单块 zLocalFp32 攒 y1+y2 两路输出（outQuant02=outQuant01[elementCount]，:259 顺排），一次 EnQue。
- doQuant1withFlag :222-266：outQuant1Flag==0 且非 old 早退；smooth1Exist 时 smooth cast 到 yLocalFp32 尾行槽（`(nums-1)*align`——**用本批最后一行之后的空间暂存 smooth**，批尾即临时区），逐行 Mul；无 smooth 时 `Muls(y, x, 1.0)`——**乘 1.0 做复制**，保持后续流程一致。
- :249-263 量化 cast 链：CAST_RINT→int32、SetDeqScale(1.0)、int32→half CAST_NONE、half→int8 CAST_TRUNC——与 03/49 同款四段链，此处输出复用 yLocalFp32 本体（ReinterpretCast 三连）。
- doQuant2withFlag :269-313：对 xLocalFp32 原地做第二路（smooth2 乘进 x 本体，因为 x 之后不再需要）。
- :338-358 ScaleTensor（动态量化核心）：`Abs(tmp, src, size)` 全批绝对值→逐行 `ReduceMaxInplace(tmp[rid*align], numLastDim)`（就地行 max，结果落 tmp[0]）→V_S→`maxTemp=GetValue(0)`→`scaleTemp=quantMaxVal/maxTemp`→**`scaleTensor.SetValue(rid, 1/scaleTemp)` 存倒数（outScale=y/max 即乘 scale，而非除）**→S_V→`Muls(srcSlice, srcSlice, scaleTemp)` 原地缩放。每行一次完整 V_S/S_V 往返——多行时串行化，是性能热点也是正确性关键。
- CopyOut :316-336：isOld/flag1 输出 y1+outScale1，oldDouble/flag2 输出 y2+outScale2——flag 判据与 base 四态机对应。

**Host tiling**（`op_host/add_rms_norm_dynamic_quant_tiling.cpp`）：
- :48 `MAX_ROW_STEP=16`——normal 版一批最多 16 行。
- :79-86 GetworkspaceRowsNum：老接口按 flag 组合返回 1/2 行 workspace 行数。
- :208-214 outputMask attrs：`scalesArray[0]==true ? 1 : 0`；无 outputMask 时 flag=-1（老语义）——**用 attr 的 outputMask 表达"哪路输出要"**。
- :331 老 flag 全负时的分支；:394-397 normal 版 firstDimPerLoop 压到 16、lastDimSliceLen=aligned 整行；:424-433 SliceD 版 lastDimSliceLen 按 int4/int8 取 SLICE_COL_LEN。
- :110-124 tilingKey = NORMAL/SINGLE_ROW/SLICE_D 基数累加 + GetworkspaceRowsNum。

**norm_common 复用件**（`norm_common/op_host/norm_tiling_check_common.h`，Norm 家族共享）：
- :30-47 CheckShapeAllDim（逐维相等）、:50-65 CheckShapeLastDim（仅末维）、:67-83 CheckShapeNumel（总元素数）、:85-122 CheckShapeBC（广播形状：bc 维数≥src 维数，逐维对齐尾部或头部，isBcHeader 控制）、:124-131 CheckDimBiggerZero（"Support zero shape" 注释——允许 0 维）。
- 全部用 `OP_TILING_CHECK(cond, OP_LOGE(节点名带参数名), return false)`——错误信息带输入名与具体维值。

### 1.6 案例 50-rmsnorm-grad（RMSNorm 反向传播，op_kernel ~3,600 行 + host ~780 行；精读 ~1,400 行）

**入口只有两个 key**（`op_kernel/rms_norm_grad.cpp`）：
- :23-33 key 1=SplitNHighPrecision / 2=SplitDHighPrecision——注意 .cpp 只 include 两个 high_precision 头，split_d.h/split_n.h（非精度版 876/871 行）**没有 include，是备选实现留在库里**。
- :37-44 手写 `rms_norm_grad_do` 启动包装（`<<<numBlocks, l2ctrl, stream>>>`），`#ifndef __CCE_KT_TEST__` 守卫——供单测/仿真框架调用。

**公共底座**（`op_kernel/rms_norm_grad_common.h`）：
- :25 `static volatile __gm__ uint32_t fixed_output_sync[16]`——GM 全局同步数组（volatile），确定性输出用的跨核同步位。
- :31-33 SMALLD_THRESHOLD=640、ROW_FACTOR_SPLIT_D=32；:41-44 `COL_TEMPLATE=64`（确定性 dgamma 按 64 列分核）、UB_SIZE 经验公式 `180K + 2*2*64*4B`。
- :36-44 deterministic_struct：buffer1_/buffer2_（LocalTensor）+ workspaceGmOri_/dgammaGm_（GlobalTensor）四成员打包传递——**用 struct 传策略状态**而不是散参。
- :70-105 ReduceSumFP32（带 idx 偏移版）：与 49 同款折叠+`ReduceSum(dst[start_addr], work, work, 64)`，结果落回 start_addr 槽。
- :107-149 ReduceSumFP32_V2：body/tail 两段 `ReduceSum(src,src,src,mask)`+V_S+`GetAccVal()` 转指针取浮点——**reduce 累加器寄存器直读**，count≤16320。
- :151-161 Cast2FloatIf：`ReinterpretCast<T>()` 后 `Cast(fp32, b16[srcOffset])`——cast 源在 buffer 后半段（搬运时偏移进来的）。
- :166-192 DataCopyCustom（GM 写出）：alignLen 按 dtype 32/16 选；body 用 DataCopy 整段、尾段**退回 SetValue 逐元素标量写**且包 `DataCacheCleanAndInvalid<T, ENTIRE_DATA_CACHE>`+MTE3_S/S_MTE3 双向同步——**尾部 <32B 的写出用标量直写 GM + 全 cache 行清无效**，避免 32B 对齐要求。
- :194-211 InitGmZero：Duplicate 0 →V_MTE3 同步→DataCopy 清零 GM 区。
- :213-306 确定性 dgamma 三件套：dCopyIn（:213-236，DataCopy 5 参数带 srcStride/dstStride 从 workspace 收集，V_MTE2 同步 + **AllocEventID/ReleaseEventID 手动管理事件号**）；dCompute（:237-286，MTE2_V/MTE3_V 双同步后 `Add(buffer2, buffer1[i*255], buffer2, maskVal, repeatTimes, {dstRepStride=0, src0RepStride=8, src1RepStride=0})` 跨行折叠——**src0 走行间 stride、src1 恒 0 广播累加**，buffer2 先 Duplicate 0）；dCopyOut（:287-299，V_MTE3 后 DataCopyPad 到 dgammaGm）。FinalProcessDeterministic（:300-325）：`taskId=blocktaskId*coreNum+GetBlockIdx()` 静态任务分配，colcycleCount 按 64 列循环，**所有核 SyncAll 后重新进 kernel 语义的"第二阶段"**。

**SplitN 主体**（`op_kernel/rms_norm_grad_split_n_high_precision.h`）：
- :100-118 InitBuffer：inQueDY_/inQueX_ 双缓冲 BUFFER_NUM_DB=2；rstd 按 ubFactor 对齐；gamma 单缓冲常驻（:109 InitBuffer(inQueGamma_,1,colValAlign*4)）。
- :126-133 InitTmpBuffer：**col≤640 才开 tmpBuf（ubFactor*64*4B）**——SmallD 路径专用归约临时区，LargeD 不占。
- :135-175 Process：尾核 coreCalcTail 分派（blockDim-1 核走 ubCalcTail 系列变量）；gamma CopyIn 后 `Cast2FloatIf`；dgammaLocal 先 Duplicate 0 整批累加器；:160-168 **确定性分支：CopyDgammaOutWorkspace（写 workspace）→SyncAll()→doDeter()**，非确定性直接 CopyDgammaOut。
- :196-201 doDeter：**复用输入队列的 buffer**（inQueX_/inQueDY_ AllocTensor 出来做 workspace 收集/归约缓冲）——队列在主循环后空闲，不新开 UB。
- :203-216 CopyGammaIn：非 fp32 时 `DataCopyPad(gammaLocal[colValAlign_],...)`——gamma 原始数据放后半段，cast 回前半段（Cast2FloatIf 的 srcOffset 约定）。
- Compute :337-390（单行 LargeD 路径）：`Muls(x, x, rstd_value)→Mul(dx, dy, x)→Add(dgamma, dx, dgamma)→Mul(dy, dy, gamma)→Mul(dx, dy, x)→ReduceSumHalfInterval(dx)→meanValue=sum*avgFactor→S_V→Muls(dx, x, mean)→Sub(dx, dy, dx)→Muls(dx, rstd)`——**dx = rstd*(dy*gamma − mean(dy*gamma·x)*x)，dgamma = Σ(dy·x·rstd)**；rstd 的 GetValue 在 x 的 cast 之前 SetFlag、cast 之后 WaitFlag——**把标量同步开销藏在 cast 的时间窗里**。
- ComputeSmallD :392-472（多行小 D 路径）：用 `BroadCast<float, DIM_NUM, DIM_D>(dst, rstdLocal, {calcLen, colValAlign}, {calcLen, 1}, sharedTmp)` 高阶广播把 rstd 摊到 (N,D)；dgamma 逐行 `Add(dgammaLocal, dxLocal[i*align], dgammaLocal, align)` 累加；gamma 方向广播用 DIM_N；`ReduceSumMultiN(tmpMean, dx, tmpBuf, calcLen, colVal, align)` 一次多行归约；dx 公式同上但全向量化无标量往返。
- :359-383 CopyDgammaOut 非确定性版：`SetAtomicAdd<float>()→DataCopyPad(dgammaGm,...)→SetAtomicNone()`——**多核原子加直写输出，零同步**（对比确定性版的三段流水）。AddDgamma :398+（0 号核循环收 workspace 分块 Add）是另一条兜底路径。

**Host tiling**（`op_host/rms_norm_grad_tiling.cpp`）：
- :60-79 UB 预算表（注释内 ASCII 表格列出每个 buffer 的行/列/类型/双缓冲）+ 公式 `ubFactor=(USED_UB - colAlign*colWeight)/(colAlign*rowColWeight+rowWeight)`，权重 268/10/24 为实测经验值。
- LargeNSmallD :91-135：block 均分 + ub 按 `min(buffer_size/col_val, block_factor)`；尾核独立一套 ub_calc_tail_* 四元组。
- LargeNLargeD :137+：ub_split_dim=1 按 D 切。
- :279-296 SetTilingDataAndWorkspace：**`context->GetDeterministic()==1` 读确定性模式 attr**（fixed_output 标志下发）；workspace：确定性 `(colAlign+32)*blockDim*4`（每核一份 dgamma 分块槽），非确定性 `32*blockDim*4`（仅同步位）。
- tiling_key（:300 SetTilingKey）：1=N/2=D 两档 + dtype；:386 `col_val_align<=SMALLD_THRESHOLD(640)` 决定 SmallD 标志。

### 1.7 案例 23-dequant-swiglu-quant（Dequant+SwiGLU+Quant，MoE FFN 激活链，op_kernel ~1,250 行 + host ~2,000 行；精读 ~1,300 行）

**九态 tilingKey 编码**（`op_kernel/dequant_swiglu_quant.cpp`）：
- :22-58 一组 9 位大数宏：HAS_GROUP=1e8 / NO_GROUP=2e8，QS_DTYPE 权 100、BIAS_DTYPE 权 1000、CUT_GROUP=1e7——**dtype/分组四自由度加权编码进单个 key**；注释直接列出全部组合含义。
- :18-20 `#if (ORIG_DTYPE_X == DT_INT32 || ORIG_DTYPE_X == DT_BF16)` 条件 include——x 为 int32/bf16 才编 DequantSwigluQuantBase 老类，fp16 场景编译七个 hpp 新类（static/dynamic×bias int32/float/bf16 + performance）。
- :63-180 入口：GET_TILING_DATA_WITH_STRUCT + `__restrict__ tilingData` 指针；逐 key 实例化 `DequantSwigluQuantBase<TX, TActScale, TGroupIdx, TBias>` 四参数（如 `<bfloat16_t, float, int64_t, int32_t>`）。

**分组调度**（`op_kernel/dequant_swiglu_quant.h`）：
- :183-213 Process：无 group 时单组直跑；有 group 时循环 `ProcessSingleGroup(realGroupIdx, realDimx_, groupOffset_)`——groupIndex GM 数组逐组读 token 数。
- :215-262 ProcessSingleGroupPerCore：**每组内再做一次 UB tiling**（ubDimxLoop/ubDimxTailFactor）；组参数（weightScale/bias/quantScale+offset）每组开头 CopyIn+ParamDequeAndCast，组尾 ParamFree——**参数生命周期按组管理**。
- :319-342 CopyInXAct：x 多行 blockCount=proDimsx 一次搬；**activation scale 是 [proDimsx,1] 的 8 元素行，与 x 一起搬进同一块 xActLocal**（`xActLocalF32[TBufActSclInOfs_]`，偏移=UbFactorDimx*inDimy）——x 与每行 scale 拼一个 tensor，MTE2 一次往返。
- 仅 `TXGm==int32 && !activationScaleIsEmpty` 才搬 act scale（:338-341）。

**ComputeDequant**（:345-401）：
- int32+int32 bias：`CopyReshape<int32_t>(tmpUbI32, biasLocal_, proDimsx, 2H, {1,1,dstRepStride=2H/8,srcRepStride=0})`——**CopyReshape 把 [1,2H] 广播成 [proDimsx,2H]**（一条 Copy 指令的 repeat 参数展开），Add 进 x。
- weightScale 同法广播后 `Mul(xF32, tmpUbF32, xF32)`；activationScale 广播用 `{1,0,dstRep,1}`（srcRepStride=1 跨行取不同 scale）。
- x 是 bf16/fp16 时统一 `Cast(xLocalF32, xActLocal[TBufXLocalInOfs_], CAST_NONE, 2*proDimsx*UbFactorDimy)`。
- 非 int32 bias 的 float bias 加在 dequant 之后（:385-392）。

**ComputeSwiGLU**（:403-443）：
- swigluMode==1 走 SwiGluGate（Gather 版）；否则普通版：`SetMaskCount()+SetVectorMask<float, COUNTER>(UbFactorDimy)` 后 `Copy(tmpAct, x[actOffset], MASK_PLACEHOLDER, proDimsx, {...srcStride=UbFactorDimy/BLOCK_ELEM*SWI_FACTOR})`——**counter 掩码模式 + Copy 的 2 倍 stride 把 act/gate 列拆开**（interleaved 布局 [act0,gate0,act1,gate1...] 按 H 步长抽列）。
- sigmoid 实现：`Muls(x, tmpAct, -1.0)→Exp→Adds(+1)→Div(tmpAct, tmpAct, x)→Mul(tmpAct, tmpGate, tmpAct)`——五条指令，sigmoid(gate) 用 exp(-x)/(1+exp(-x)) 的标准展开。

**SwiGluGate（clamp 版）**（:606-639）：
- :614 CreateOffsetLocalTensor：`ArithProgression(xOffsetI32, 0, 8, tensorLen)` 生成 0,8,16,... 的索引向量再 ReinterpretCast<uint32_t>——**Gather 的索引表用等差数列指令一条生成**。
- :613-616 `Gather(tmpAct, x, xOffsetU32, 0, n)` 与 `Gather(tmpGate, x, xOffsetU32, 4, n)`——base 偏移 0/4B 区分 act/gate（interleaved fp32 对），**同一条索引表两用**。
- :618-627 gate 侧 `Mins(+clampLimit)→Maxs(-clampLimit)→Adds(gluBias)`；act 侧 `Mins` 后 `Muls(-gluAlpha)→Exp→Adds(1)→Div→Mul(gate)`——完整 clamp+α+bias 版 SwiGLU。

**DynamicQuant**（:641-700）：
- needSmoothScale：counter-Copy 广播 smoothScale 到 gate 槽后 Mul。
- 行内 max 两级：`Abs(gate, act, n)` 后逐行 `ComputeReduceMax(gate[i*H], H)`（:568-595：**尾段 `Max(tempRes, tempRes[vectorCycles*64], tempRes, remain,1,...)` 先把尾巴并进头段，再 `Max(tempRes, tempRes[64], tempRes, 64, vectorCycles-1, {dstRepStride=0,...})` 折叠**——两次 Max 完成 ≤255 repeat 的行内归约）。
- :682-686 `WholeReduceMax(gate, gate, 32, proDimsx, 1, 1, H/64*8, ReduceOrder::ORDER_ONLY_VALUE)`——**行间一次 reduce，ORDER_ONLY_VALUE 跳过索引部分**。
- :688-690 `Muls(scaleOut, gate, 1/127)`（DYNAMIC_QUANT_FACTOR）。
- :692-694 `Brcb(outLocal, scaleOut, blockCount, {1, MASK_BLK_STRIDE})`——**Brcb 把每行 1 个 scale 广播成 8 个（32B 块）**。
- :695-701 counter-Copy 把 [proDimsx,8] 的 scale 摊到 [proDimsx,H]（srcRepStride=1/dstRepStride=H/8），`Div(act, act, gate)` 除 scale，CastFloatToInt8 收尾。
- outLocal 一块双用：前段 int8 y（ReinterpretCast），`outLocal[UbSingleOutSize]` 后段放 scale——**y 与 scale 一次 EnQue 一起写出**（CopyOut :471-495）。

**Host tiling**（`op_host/dequant_swiglu_quant_tiling.cpp`）：
- :45-62 常量：TILING_KEY_HAS_GROUP=1e8、QS_DTYPE=100、BIAS_DTYPE=1000、CUT_GROUP=1e7、EACH_GROUP_TOKEN_LESS_THAN=16、PERFORMANCE_H_2048/4096、SWI_FACTOR=2、UB_RESERVE=1024。
- :545-560 tilingKey 组装：hasGroup 基数 + qsDtype*100 + biasDtype*1000；**组内 token≤16 且组数大时加 TILING_KEY_CUT_GROUP**（按组数切块，:553-556 条件含 inDimx/groupNum 判断）。
- :621 performance 快路径：`inDimy==2048||4096` 时 `UbFactorDimx=PERFORMANCE_UB_FACTOR/inDimy`——**针对主流 H 值硬编码 UB 预算**。

### 1.8 案例 31-groupnorm-silu（GroupNorm+SiLU 八模板，op_kernel ~3,300 行 + host ~530 行；精读 ~1,100 行）

**八模板分派**（`op_kernel/group_norm_silu.cpp`）：
- :22-23 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 与 `KERNEL_TYPE_MIX_VECTOR_CORE` 两次声明——**同 kernel 同时支持纯 V 核与混合核部署**。
- :34-87 十二个 key（1011/1012/102/1031/.../108）：Small/B16/B32/G16/G32/HW1B16/HW1B32 ×（mixtype=第二参数 float 或原 dtype）——**T 参数第二个类型控制 mean/rstd 输出 dtype**。
- GroupNormSiluBase 是极薄基类（94 行，只有公共工具）。

**B32 主模板统计-归一-激活三段**（`op_kernel/group_norm_silu_b32.h`）：
- :104-106 三个 tail 对齐变量（numPerCoreAlign/loopTailAlign/innerLoopTailAlign 按 elementsPerBlock=8 上取整）。
- :110-115 InitBuffer：x 与 silu 队列 bufferNum=2 双缓冲；gamma/beta/mean/rstd 单缓冲；:117 gmXOffset 按 blockIdx*numPerCore*elemNum。
- :122-131 Process：末核 numLastCore / 其余 numPerCore 两态。
- ComputeOneLoop :155-199（一组元素 ≤ processSize 一遍装下）：
  - :160-163 AccumulateXandX2OneLoop：`Mul(x1Ub32, xUb, xUb)→ReduceSum(tmpMean, xUb, work)→ReduceSum(x1Ub32, x1Ub32, work)`——**x 与 x² 的和一次得到**（单遍 E[x] 和 E[x²]）。
  - :165-169 `rstd = 1/sqrt(E[x²]-mean² + eps)`——**方差用 E[x²]−mean² 而非两遍扫描**；mean/rstd 用 `SetValue` 写进 outQueueMean/Rstd 的对应槽（攒 numPerCore 个最后 EnQue，:197-198）。
  - :170-180 逐通道（shapeD）循环：`groupIdx=((blockIdx*numPerCore+outIdx)%numGroups)` 全局组号；`scale=rstd*gamma; bias=-scale*mean+beta` **把 (x−mean)*rstd*gamma+beta 折成 x*scale+bias 两个标量**，每通道一次 GetValue。
  - CalcSilu :324-340：`Muls(xUb, xUb, scale)→sigmoid 套路（Muls(-1)→Exp→Adds(1)→Div）→Mul(xUb, xUb, outSilu)`——SiLU= x*sigmoid(x) 与 normalize 融合在一条流水。
- ComputeMultipleLoop :202-254：innerLoopNum 中间轮 CopyInX→ComputeSumX（:300-310：`Add(x1, x1, x)→Mul(x, x, x)→Add(x2, x2, x)` **x 累加与 x² 累加并行做**）+ 尾轮 CopyOutYWithPad。
- AccumulateXandX2MultipleLoop :257-285：**复用 outQueueSilu 的 AllocTensor 做 x² 累加临时区**（:261 x2Ub32=outQueueSilu.AllocTensor，:283 FreeTensor）——输出队列在统计阶段空闲，拿来当 scratch。
- CopyInXFirst :287-295：DataCopy 后显式 MTE2_V 同步——不走队列时的裸搬要手工事件。
- CopyInData<T,false>（base 提供）非对齐走 DataCopyPad。

**Host tiling**（`op_host/group_norm_silu_tiling.cpp`）：
- :274-286 hw==1 时按 dtype 选 TILINGKEY_HW_ONE_B32/MIXTYPE/B16；:282-286 基本 per-group 模板 BASIC_TEM_*。
- :293-294 loopNum=ceil(elemNum/processSize)、loopTail。
- :315-340 三分支：小形状 SMALL_SHAPE_*、高性能 HIGH_PERF_*、默认 BASIC_TEM_*——三分支都是 dtype 三选一。
- :390-391 SetBlockDim(realCoreNum) + SetTilingKey。

### 1.9 案例 51-rope（RoPE 三算法族：rotate_half / interleaved / 旋转矩阵 Matmul，op_kernel ~3,650 行 + host ~1,600 行；精读 ~1,400 行）

**三大入口**（`op_kernel/rotary_position_embedding.cpp`）：
- :23 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` 默认混合部署。
- :31-56 half 模式 key 1011~1061 全部实例化 `RotateHalf<float>`——**6 个 key 共享一个实现**（key 区分 layout 但 fp16 内部统一走 fp32 计算）；1012~1013 是 half/bf16 原地版 `RotateHalfBf16`。
- :59-136 interleaved 族 18 个 key：2000~2221 = (SplitS/SplitBS/SplitBSN) × (half/bf16/fp32) × (无 Pad/Pad 后缀 1)。**非 pad 版 key 2000/2010/2020 形状必须整除；pad 版用 DataCopyPad 兜任意形状**。
- :138-165 key 3011~3013 旋转矩阵模式：`MatmulType<GM,ND,fp32>` 三件套 + `MatmulImpl<aT,bT,cT>` + `KERNEL_TASK_TYPE(3011, KERNEL_TYPE_MIX_AIC_1_2)`——**动态改任务部署为 1 cube + 2 vector**，cos/sin 旋转矩阵用 Cube 算，y = x·R 用 Matmul。

**RotateHalf 主体**（`op_kernel/rotate_half.h`）：
- :60-66 SetGlobalBuffer 带每核偏移 coreRelativeIdx。
- :68-71 队列全 DOUBLE_BUFFER。
- :73-79 Process 三 layout 分派：BNSD/BSND/SBND/NO_BROADCAST→NormalProcess；R_B1SD→RB1sdProcess；BND→BndProcess。
- :81-88 NormalProcess：ubLoop 主循环 + ubLast 尾段——**每段 (sLines, dataLength, padDataLength) 三元组分别传**。
- :96-104 RB1sdProcess：R 布局 B1SD 时按 batch 外层循环，xBatchOffset/rBatchOffset 分开累计。
- :106-131 BndProcess（S=1）：**cos/sin 只 CopyIn 一次**；:112 `Muls(sinLocal, sinLocal, -1.0, halfDPadLength)`——**sin 取负就地完成"rotate"的符号翻转**（sin(θ)→sin(−θ)），之后 x2 部分直接乘；:113-117 broadcastLines>0 时 `RBroadCast` 把 1 行 cos/sin 摊到多行。
- :133-176 SingleStepProcess 四 layout 的 GM 偏移公式各不同：BNSD 按 `bnLoop*totalSdSize` 跨 N 跳；BSND 按 b/n 双层 `nLoop*dLength + batchOffset + progressOffset`；SBND 按 `bnLoop*dLength` 连续；NO_BROADCAST 直接线性。
- :141 `this->SinCompute(sinLocal, sLines)`——sin 半区扩展在公共层做。

**Interleaved 族（SplitBS 为代表）**（`op_kernel/rotate_interleaved_split_bs.h` + common）：
- :77-105 Init：frontCoreNum/tailCoreNum 两段核偏移（:88-95 ioOffset/triOffset 公式）；:102-108 fp16/bf16 才开三个 fp32 tmpBuf（各 bufferNdSize*4B）。
- :111-126 CopyInX：`blockCount=calcLen, blockLen=bufferNdSize*sizeof(T), srcStride=(seqLen-1)*bufferNdSize*sizeof(T)`——**多行 x 带 srcStride 跨 S 维抽取**（BS 布局里同 batch 的 S 行隔着 N*D 距离），一条 DataCopyPad 完成 gather。
- :127-158 CopyInCos/Sin：`blockCount=1, blockLen=headDim` 单行搬 + MTE2_V 同步 + `BroadCastTriToB1nd(cos, calcLen, numHeads, headDim)` 摊到 (calcLen*numHeads, headDim)；Sin 的 CopyIn 前置 V_MTE2 同步（:159-161）——**cos 算完 Mul 后才搬 sin，复用同一 cos buffer**（:261 CopyInSin(cos,...) 用 cos 的 tensor 装 sin）。
- :209-244 Compute（fp32 直通版）：`Mul(y, x, cos)`（y=x·cos）→逐行 `Gather(x[i*nd], x[i*nd], gatherOffsetCast, 0, nd)` **奇偶互换 gather**→`Mul(x, x, cos)`（换位后再乘 cos）→`InterleavedInversion(x, n)` **0x555555 掩码把奇位乘 −1**→`Add(y, y, x)`。
- :246-290 ComputeCastFp32（fp16/bf16 版）：x/cos 分别 cast 到三个 fp32 tmpBuf，同结构算完 `Cast(y, tmp32Buf3, CAST_RINT)` 回写——**Gather/掩码操作只有 fp32 有，低精度必须过 fp32**。
- 公共件 `rotate_interleaved_common.h`：
  - :8-47 BroadCastTriToBsnd：SD→SND 用 `DataCopy(tri[i*headDimAlign], tri, {blockCount=calcLen, blockLen=headDimAlign, srcStride=(numHeads-1)*headDimAlign,...})` 按 head 复制，再 SND→BSND 整块复制——两级 DataCopy 广播零计算。
  - :50-84 BroadCastTriToB1nd：**Copy 指令 + repeatParams{dstRepeatSize=headDimAlign, srcRepeatSize=0}**——源 stride 0 即广播，mask/repeat 分段循环（REPEAT_MAX=255 切分）。
  - :87-107 SetGatherSrcOffset：**gather 索引表倍增生成**——前 8 个手写 `SetValue(i, i^1)`（异或 1 实现奇偶互换），然后 `while(scalarValue<count) Adds(gatherOffset[scalarValue], gatherOffset, scalarValue, scalarValue)` 每轮翻倍，最后 `Muls(gatherOffset, ..., srcSizeof)` 按元素字节数放大——一条 log2(count) 深度的倍增链生成整表。
  - :110-133 InterleavedInversion：`SetVectorMask<float, NORMAL>(0, 0x5555555555555555)` + `Muls<float,false>(..., -1, MASK_PLACEHOLDER, repeatTimes, {1,1,8,8})`——**64 位掩码隔位取反**（每 32bit 一个 fp32 奇位），尾段用 0x55 掩码；isOffset 参数切 0xAAAA（反向奇偶）。

**旋转矩阵模式 RotateMatrixAll**（`op_kernel/rotate_matrix.h`，AIC+AIV 协同）：
- :90-124 类骨架：MMCompute（AIC 算 y=x·R 矩阵乘）与 VectorCompute（AIV 做 cos/sin 广播与乘）双路径、DataCopySinCos 四 layout 家族（BXXD/XXSD/1S1D）。
- :248-277 Init：AIV 时 `coreIdx /= GetTaskRation()`（1:2 部署下 V 核编号折算）；AIC 时 `cubeTiling_=...matmulTiling; mm.Init(&cubeTiling_, pipe_)`。
- :285-330 Process：tilingMode 两维 broadcast 判定 loop=shape.X1*X2 或 1；`curBlock=coreIdx>=preCount? coreIdx : coreIdx+coreNum` + `while(curBlock<curCount){...; curBlock+=coreNum}` **跨组轮转分块**（mIdx/nIdx 由 blockDimN 除余得出）；尾块 `curSingleM_ = m_ - mIdx_*singleM_`。
- MMCompute :332+：`workspaceOffset = singleM*singleN*(coreIdx + (cubeCount%parallNum)*coreNum)`——**AIC 结果写 workspace 的按核双缓冲槽位**（parallNum=cvParallNum CV 并行度），AIV 从对应槽取。

**Host tiling**（`op_host/rope_rotate_half_tiling.cpp`）：
- :47-56 七个 TILING_MODE 常量（BNSD=1/BSND=2/SBND=3/NO_BROADCAST=4/BND=5/R_B1SD=6）。
- :113 `tilingKey = TILING_KEY_PREFIX + tilingMode*10 + tilingDtype`——千位族号+layout+dtype 三段编码。
- :234-368 按 x/cos 实际 shape 判 layout：`(S==1)→BND`、`(B==1&&N==1)→NO_BROADCAST`、`R 的 B==1→R_B1SD` 等，全靠维度推断（:309-368），含 UNKNOWN 兜底。
- :48 UB_RESERVE_SIZE=2K。

### 1.10 案例 47-qkv-rmsnorm-rope-cache（QKV+RMSNorm+RoPE+PA-NZ Cache 更新一体化，op_kernel ~870 行 + host ~1,000 行；精读 ~800 行）

**三级模板继承**（`op_kernel/qkv_rms_norm_rope_cache_comm.h`）：
- Base（:53-97）：共享成员与 InitSharedData（rmsNormLength=128/ropeLength/numHeadQ/K/V）；注释分层说明"1) K/V TYPE Consistency 2) Quant Mode Availability"。
- CutBSN（:99-139）：四个 locBuf（各 ubFactor*rms_len 的 fp32 scratch）+ gammaBuf 专用 + outQueue；Q/K/V 三组独立 ubLoop/ubFactor/ubTail。
- 实例类 b16_pa_nz_quant 继承 CutBSN。
- :13-27 `SetWaitFlag<HardEvent>` 模板工具 + SToMTE3Sync——事件同步压缩成一行。

**入口**（`op_kernel/qkv_rms_norm_rope_cache.cpp`）：
- :34-40 19 个 GM 参数（qkv/q_gamma/k_gamma/cos/sin/index + 三个输出 + k/v scale/offset + 三个 proto 输出）——单算子覆盖 decode 全前处理。
- :29 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`；唯一 key 3。
- :38-40 `GET_TILING_DATA_WITH_STRUCT` + `__restrict`。

**InitBuffer 预算注释**（`qkv_rms_norm_rope_cache_b16_pa_nz_quant.h:104-118`）：
- 每条 InitBuffer 行尾注释直接算出 KB 数（如 `2 * ubFactorV * 128 * 2 / 1024 = 32K`）——**UB 预算写进代码注释自证**。
- :104-109 quant 分支按 ubFactorV 开；:111-118 非 quant 按 ubFactor 且 locBuf0/2 双缓冲、locBuf1/3 单缓冲。
- :80-86 cache GM 注释布局 `[BlkNum, BlkSize, Nk, D]`、proto 输出 `[B*S, N*D]`；index `[B * ceil_div(S, BlkSize)]` int64。

**ProcessQ/K/V 三态**（:122-129）：
- `if (isK) ProcessK(); else if (isV) ProcessV(); else ProcessQ();`——**isK/isV 是成员变量，由外层 host 按 Q/K/V 分核**（不同核做不同流），而非单核内串行。
- ProcessK（:133-265）主循环 + 尾循环两段完全复制（:137-201 / :204-262）——kernel 级代码重复换可读性（tail 用 ubTailK 参数化）。
- 每行流水：`SplitQkv`（从 qkv 混合张量抽出 K 段）→`Cast×2`（xLocalFp32 与 dstLocalFp32 各一份）→`RmsNorm<QKV_DTYPE>(xf32, xSquare, xSum, dst, gamma, rows, 128)`（**封装成六参高阶函数**）→`CopyInRopeFac`→`Rope`→isOutputQkv 时 CopyoutProto→isKQuant 时 `CopyInQuantFac+Quant` 后 `ScatterUpdateNZWithQuant<int8_t, D1=4, D0=32>`，否则 cast 回 K_DTYPE 后 `ScatterUpdateNZWithQuant<K_DTYPE, D1=8, D0=16>`——**量化/不量化共用 scatter，模板参数只是 NZ 块尺寸**。
- K 与 V 的 Process 结构完全一致，只差 head 偏移 `(numHeadQ+numHeadK)` 与 gamma/scale 来源——**Q 无 norm、K 有 norm、V 无 norm 无 rope**（V 只 split+quant+scatter）。

**Rope（split-half 向量版）**（qkv_rms_norm_rope_cache_b16_pa_nz_quant.h Rope 函数）：
- step#1：realLocalFp32=locBuf1、imag=real[rows*(ropeLen>>1)]（一块两半）、cos/sin 在 cosSinLocalFp32 的前后半、y0=locBuf2、y1=y0[rows*ropeLen]——**四个中间张量全靠同一 scratch 的偏移切片**。
- step#2：`Copy<float, true>(real, src, ropeLen>>1, rows, {1,1,dstRep=(ropeLen>>1)/8, srcRep=ropeLen/8})`——**Copy 的 stride 参数把 interleaved（偶实奇虚）拆成 real/imag 两块紧凑布局**（"Copy flag true"为 repeat 模式）。
- step#3：`Mul(y0, real, cos, mask=ropeLen/2, repeat=rows, {...})` 与 `Mul(y0[ropeLen>>1], imag, cos[ropeLen>>1], ...)`——前后半各一次。
- step#4：`Muls(imag, imag, -1.0)` 负化→`Mul(y1, imag, sin)` 与 `Mul(y1[half], real, sin[half])`。
- step#5：`Add(src, y0, y1, rows*ropeLen)` 原地写回；最后 `Copy(cosSinLocalFp32, src, ropeLen/2, rows*2, {dstRep=srcRep=(ropeLen>>1)/8})` 把紧凑结果**反交错收拢**回原布局——两次 Copy 完成"拆-算-合"，全程无 Gather 索引表。

**ScatterUpdateNZWithQuant**（同文件）：
- `copyParamsNz = {burstNum=D1(4), burstLength=D0*sizeof(T1)(32), srcGap=0, dstGap=blockSize*D0*sizeof(T1) - D0*sizeof(T1), 0}`——**NZ 布局的 PA cache 直接用 DataCopyPad 的 dstGap 跳到下一个 token 槽**。
- 每行算 `tokenId=(startIdx+i)/numHead, nIdx=(startIdx+i)%numHead`；`pageOffset=indexGm(tokenId)`（int64 GM 读）→`pageId=pageOffset/blockSize, tokenOffsetInCurrentPage=pageOffset%blockSize`；`gmOffsetNz = pageId*numHead*D1*blockSize*D0 + nIdx*D1*blockSize*D0 + token*D0`——**PA 分页索引的三级偏移公式一行写完**；`pageOffset>=0` 守卫跳过无效页。
- 每次写前 `SToMTE3Sync()`。

**Host tiling**（`op_host/qkv_rms_norm_rope_cache_tiling.cpp`）：
- :148-179 cache shape 校验：`blockNum >= ceil(S/blockSize)*B`、`blockSize%32==0`（BASE_BLOCK_SIZE）、k/v cache blockSize 必须一致。
- :315-326 CacheMode 字符串映射 `{"PA_NZ", CacheMode::PA_NZ}`，仅支持 PA_NZ。
- :359-386 Q/K/V 独立 blockFactor/blockDim 与 ubFactor（`numerator/spaceWithUbfactor` 预算式）；:398 `ubFactor<1` 报"token shape is too big"。
- :400 `tilingKey_ = currentCacheMode_ + 1`。

### 1.11 案例 52-scaled-masked-softmax（缩放+掩码+SoftMax 高阶 API 组合，全案 ~630 行全读）

**入口**（`op_kernel/scaled_masked_softmax_v2.cpp`）：仅 3 个 key（0/1/2 = fp32/fp16/bf16），无模板变体——纯高阶 API 组装案例。

**MaskOffset 状态机**（`op_kernel/scaled_masked_softmax_v2.h:11-29`）：
- batchOffset/channelOffset/lineOffset 三计数 + `NextChannel(channelNum)`（channelOffset 取模回绕时 batchOffset++）+ `GetOffset(realBatch, realChannel, realLine)`——**用一个小 struct 管理任意可广播 mask 的行进偏移**（mask 形状可 broadcast 到 [B,C,H,W] 的任意前缀）。

**Init**（:31-73）：
- :33-35 headCore/tailCore 双段核偏移公式一行合并（`(blockIdx>=head? head:blockIdx)*lineHeadCore*width + (blockIdx>=head? blockIdx-head:0)*lineTailCore*width`）。
- :41-44 bufShare 高阶 API 复用空间：`32*1024`，bufSize 更大时升 `64*1024`——**SoftMax/SelectWithBytesMask 的 sharedTmpBuffer 按 32K/64K 两档**。
- :45 inQueueMask 按 `alignedMaskWidth*lineHeadIter*sizeof(bool)`——bool 掩码独立队列。
- :57-63 linesPerIter/linesLastIter 按 head/tail 核取不同值。
- :65-67 maskBatchOffset/maskChannelOffset 从 tiling 的 nStep/cStep 算——host 下发 broadcast 步长。

**CopyMaskIn 三段式拼行**（:87-137）：
- `CalcCurPos/CalcEndPos`（:160-179）把线性行号折算 (batch, channel, lineInChannel)；endPos 注释："为了计算batch和channel的时候不进位 减一……计算行数末尾位置需要补充上1"——**endLine 用 curLine+lines-1 再 +1 补回**。
- 同 batch 同 channel / 跨 channel / 跨 batch 三分支，逐段 `MoveMaskLines`（:139-151）：`DataCopyPad(maskTensor[lineCnt*alignedMaskWidth], gmMask[gmOffset], {lines, maskWidth}, {true, 0, alignedMaskPadding, 0})`——**多段不连续 mask 区间拼进一块连续 UB**，dstStride 由外层 offset 控制。

**Compute**（:181-237）：
- :189-193 SelectWithBytesMaskShapeInfo 三轴：firstAxis=lines / srcLastAxis=padLineNum / maskLastAxis=alignedMaskWidth；三个 tensor `SetSize` 显式重设——**高阶 API 前手动对齐 shape 语义**。
- :194-209 三 dtype 分支：bf16 先 cast fp32 再 Muls(scale) 再 SelectWithBytesMask(MASK_VAL)；half 在 half 域 Muls+Select 后 cast fp32；fp32 直接 Select。**bf16 的 scale 必须在 fp32 域乘**（half 域乘会精度损失）；MASK_VAL=-10000 是 float 域值。
- :211-222 SoftmaxX：`SoftMax<float, false, false>(dst, src, sharedBuffer, tilingData.softmaxTilingData, softmaxShapeInfoData)`——**host 直接把 SoftMaxTiling 下发**（GetSoftMaxTmpSize 算的），kernel 不再算；fp32 直接 dst=yTensor，低精度先 softmax 到 fp32 再 CAST_RINT 回。

**CopyOut**（:240-249）：DataCopyPad 只搬 xWidth 有效列（pad 列丢弃）。

**Host tiling**（`op_host/scaled_masked_softmax_v2_tiling.cpp`）：
- :34 AlignedBytes=32、:46 MAX_DIM_NUM=4096；key 直接 dtype 0/1/2。
- 其余为 GetSoftMaxTmpSize→softmaxTilingData 下发与 broadcast mask 步长推导。

### 1.12 案例 28-fused-floyd-attention（双 KV 注意力，FlashAttention 骨架改造，op_kernel ~2,000 行 + host ~2,000 行；精读 ~1,300 行）

**CUBE/VECTOR 双实现同文件**（`op_kernel/fused_floyd_attention.cpp`）：
- :16-51 `#ifdef __DAV_C220_CUBE__` 分界——CUBE 版 COPY_TILING_DATA 用 `GET_TILING_DATA_MEMBER` 逐字段拆（bmm1/bmm1k1/bmm2/bmm2v2 四个 TCubeTiling 独立取），VECTOR 版用 WITH_STRUCT 整块取。
- :20-26 `REGIST_MATMUL_OBJ(&tPipe, GetSysWorkSpacePtr(), op.bmm1, bmm1tiling, op.bmm1k1, ..., op.bmm2v2, ...)`——**四个 Matmul 对象一次宏注册**，workspace 用系统指针。
- :102-135 入口只有 4 个分支（fp16/bf16 × hasAtten），且 key 是 **20 位十进制 UL 巨数** `10000000001022030943UL`——GET_TILINGKEY 宏按 11 段枚举位加权拼出（S1/S2/axis/implMode/layout/format/sparse/perf/…/hasAtten），与 39 号 moe-gating 同款编码哲学。

**四 Matmul 对象**（`op_kernel/fused_floyd_attention_s1s2_bn2gs1.h:139-167`）：
- bmm1=Q·K1、bmm2=softmax 后 ·V1；bmm1k1=**Q·K2（LayoutMode::BSNGD 专属布局）**、bmm2v2=·V2——floyd 双 KV 的"第二路"用独立 Matmul 类型（a3Type/b3Type BSNGD）承载，`LIMIT_CFG=GetNormalConfig(true)`（limit 版配置）。
- :155-156 `MM_CFG_STD=GetNormalConfig(false,false,false, BatchMode::BATCH_LESS_THAN_L1)` / `MM_CFG_LL1=BATCH_LARGE_THAN_L1`——**按 batch 与 L1 关系选 batch 模式**。
- :69 `SOFTMAX_DEFAULT_CFG={false}` SoftmaxConfig 常量。
- :72-124 AttenMaskBoolCopyIn：bool mask 的 DataCopyPad 包装。

**三槽流水主循环**（:560-641 Process）：
- :560-567 enableL1Reuse 时 `l1ReuseBlockMod2=blockIdx%2; multiCoreInnerOffset=blockIdx/2*splitFactorSize`——**L1 复用按核号奇偶成对**。
- :569-572 `multiCoreInnerLimit += 2` 扩两轮——**流水线空转两拍用 notSecondLast/notLast 标志收尾**。
- :570 `SplitExtraInfo extraInfo[3]` + `taskId%3` 三槽轮转：每 s2 循环内 ①notLastTwoLoop 才 SetExtraInfo+Bmm1SetTensorA+**IterateBmm1k1+IterateBmm1（两个 bmm 先后发射）**；②taskId>0&&notLast 时 ProcessVec1(extraInfo[(taskId+2)%3])——**处理的是两拍前的任务**；③taskId>1 WaitBmm2Result/ProcessVec2((taskId+1)%3)——三拍前的任务。**bmm 发射与 vec 消费错开两拍，extraInfo 环形数组传递元数据**。
- :653-664 ComputeAxisIdx：boIdx/n2oIdx/goIdx/s1oIdx 四轴除余分解 + `atten_boIdx = idx/n2GS1o/h`（h=b/atten_b 时 mask 广播比例）。
- :666-710 SetExtraInfo：s1RealSize=Min(s1BaseSize, s1Size-s1oIdx*s1BaseSize) 尾块；enableL1Reuse 时 lastNotPair 传递。
- IterateBmm1k1（:771-795）：`bmm1mix.SetTail(n2RealSize,-1,-1)`（只设 N 尾块）→循环 `SetTensorA(queryGm[qCoreOffset+batchOffsetD])` + `SetTensorB(keyGm1[kCoreOffset], true)`（转置 B）→`bmm1mix.IterateBatch(mm1Res[taskIdMod2][...], realBatchNum, realBatchNum, false)`——**IterateBatch 批内多小矩阵一次发射**，尾 batch realBatchNum=loop_rem。
- :1110-1253 InvalidLineSplitS2Process：softMaxCheckRes 位图检查"无效行"（softmax 全 mask），对无效行单独处理——**softmax 检查结果位图化**避免整块重算。

**Host tiling**（`op_host/fused_floyd_attention_tiling_general.cpp`）：
- :317-322 tilingKey 五枚举成员；:506-588 dtype 分类（FLOAT16_PRECISION/FLOAT16/FLOAT32/BFLOAT16）。
- :1249-1255 GetTilingKey：`GET_TILINGKEY(S1, S2, NONE, implMode, layout, format, SparseEnum::ANY, BIG_DOUBLE_BUFFER, ...)`——axis 枚举直接表示模板轴切法（S1S2 版本）。
- :1257-1262 IsCapable：`s2Size>=s2sizeLimitMin` 才用此模板（S1S2 版），否则回退其他轴切法模板——**模板族按 shape 能力选择**。
- :1279-1286 RefreshSplitFactor：enableL1Reuse 时 splitFactorSize=ceil(total/coreNum)*AICAIV_RATIO_2（AIC:AIV=1:2 时任务量翻倍下发）。
- :1292-1297 workspace：`bmm1Bytes = nRatio*bmm1ResUbSize*calcTypeSize`，dSize≤D_SPECIFIC_SIZE 免切 D。

### 1.13 案例 21-deformable-conv2d（可变形卷积 DCNv2：offset 采样+双线性插值+写 workspace 供 conv，op_kernel ~1,020 行 + host ~450 行；精读 ~900 行）

**InitBuffer 全景**（`op_kernel/deformable_conv2d_base.cpp:30-53`）：
- 11 块 TBuf 各带注释容量（xyBuf IMAGE_DIM*DATA_COUNT*4 等）；:41 `inputBuf = INPUT_DOUBLE*WEIGHT_NUM*MAX_INPUT_SIZE*4`——**4 个采样点的原始行数据全量驻留**。
- :55-61 GM 绑定；:59 `convInputGm.SetGlobalBuffer(workspace)`——**deform 的输出写 workspace，下游 conv 算子接力**（两 kernel 拼一个算子，workspace 当中间 GM）。

**CalculateStandard 采样网格生成**（:66-89）：
- 四重 for（ow→group→kh→kw）`SetValue(idx, strideOffsetW + kw*dilationW)` 逐元素标量生成 x/y 标准网格（前半 x 后半 y，idy=dataCount 偏移续写）；末尾 S_V 同步。
- AdjustStandard（:91-97）：相邻 range 复用网格，只 `Adds` 平移增量——**网格生成按需增量化**。

**CopyInOffset**（:99-146）：
- :101-104 offset 布局 [yOffset|xOffset|mask] 三段连续；`srcStride = OFFSET_C*deformableGroups*kSize - srcBlockLen` 跨 ow 行抽取。
- :110-123 **groupKernelSize%blockNum!=0 时用 GatherMask 压缩**：`GatherMask(offsetTensor, offsetTensor, ALL_PATTERN, true, groupKernelSize, maskParams{1, owActualLen, src0RepeatStride, 0}, rsvdCnt)` 三连——非对齐采样点压缩到 block 边界。

**边界掩码与四角权重**（:130-246）：
- :137-152 四角索引计算：`Muls(ltIndex, xyIntFloor[dataCount](y), intInW)→Add(ltIndex, ltIndex, xyIntFloor(x))` 得 y*inW+x 线性索引；lt/rt/lb/rb 由 floor/ceil 组合出。
- :154-186 **8 次 CompareScalar + 6 次 And 生成边界掩码**：每角两个比较（0<=x<inW / 0<=y<inH）再两两 And——`CompareScalar(mask, tensor, 0.0f, CMPMODE::GE, n)` 产出位图掩码，`And(u16Tensor, a, b, AND_SIZE)` 按 16bit 合并；最终四角掩码 = (x 掩码) And (y 掩码)。
- ProcessZero（:188-228）：
  - `Sub(xyFloor, xyOffset, xyFloor)` 得小数部分→`Mul(ltWeight, xyCeil, xyCeil[dataCount])` 四角权重=双线性系数（(1−fx)(1−fy) 等）。
  - `Select(index, mask, index, -1.0f, VSEL_TENSOR_SCALAR_MODE)` 无效角索引置 −1；`Select(weight, mask, weight, 0.0f)` 无效角权重置 0——**越界用 Select 广播标量改写，不用 if 分支**。
  - :220-223 四角权重再乘 mask 权重（deform 的 modulation）`Mul(ltWeight, ltWeight, xyOffsetTensor[range.xyDataCount](mask 区))`。
  - :224-225 V_S 同步——后续标量 GetValue 读索引。

**CopyInSmallC 逐点搬运**（:250-291，C 较小时）：
- 四角索引标量 `GetValue` 后**三态搬运**：全在界内时 `{2, doubleLenC, srcStride=inW*lenC-doubleLenC}` 一次拷上下两行；上/下各在界内时按 `ltIndex>=0?doubleLenC:lenC` 变长拷；全出界不拷——**用 DataCopyExtParams 的 blockCount/blockLen 表达"拷几行拷多长"的动态分支**。

**BilinearInterpSmallC**（:293-338）：
- 按 ow→kh→kw 逐点 CopyInSmallC 累积（inputOffset += totalC）→CalculateBilinearSmallC 向量插值→按 ow 循环 DeformOutSmallC 写出。
- :316-327 groups>1 时 `Gather(gatherTensor[groupIdx*ceilConvC], deformOutTensor, srcOffsetLocal, groupIdx*inC_conv_group*sizeof(T), n*kSize*inC_conv_group)`——**按 conv 分组重排采样结果**（srcOffsetLocal 是 int32 索引表）；随后 `{groups, srcBlockLen, 0, dstStride=outW*kSize*inC_conv_group-srcBlockLen}` 分组散写 convInputGm。
- deform/conv 布局注释（:313-314）：`deform(n, outH*kH, outW*kW, inC), conv(n, outH, groups, outW, kH*kW, inC_conv_group)`——两种布局的 offset 换算在 3 行内完成。

### 1.14 案例 05-causal-conv1d-cast-once-a2 与 53-sgl-causal-conv1d（同源双胞胎：变长 causal conv1d，05 是 ASCENDC_TPL_SEL 强化版；05 全案 ~2,100 行精读 ~1,600 行，53 精读 ~600 行）

**编译期模板选择表（05 独有）**（`op_kernel/causal_conv1d_tiling_key.h:20-52`）：
- `ASCENDC_TPL_ARGS_DECL(CausalConv1d, ASCENDC_TPL_UINT_DECL(runModeKey,1,LIST,0,1), ASCENDC_TPL_UINT_DECL(widthKey,2,LIST,0..3), ASCENDC_TPL_UINT_DECL(fnPlanKey,2,LIST,0..2))`——**声明三段模板参数与位宽（1/2/2 bit）**，框架据此把 tilingKey 按位段解码成模板实参。
- :36-52 `ASCENDC_TPL_SEL(...)` 七个合法组合（UPDATE、FN×width 2/3/4×plan CUTBS/CUTBSD）；注释明写"Keep entries in encoded tiling-key order: real-device sub-kernel dispatch is sensitive to declaration order"——**选择表条目顺序就是真机 sub-kernel 分发顺序，不能乱排**。
- 对比 53：同文件只有 8 个 `#define` 常量（:11-19），host 手写 if-else 拼 key（`op_host/causal_conv1d.cpp:196-228`）——05 把分派下沉到框架宏，53 是手写版。05 host（`causal_conv1d_tiling.cpp:156-157`）仅 `GET_TPL_TILING_KEY(runModeKey,widthKey,fnPlanKey)→SetTilingKey` 一行。
- 两者 kernel 入口（05 `causal_conv1d.cpp:39-56` / 53 :66-88）都 `REGISTER_TILING_DEFAULT + GET_TILING_DATA + RunCausalConv1d<T, runModeKey, widthKey, fnPlanKey>`，`if constexpr (runModeKey==FN)` 分流 fn/update 两种运行模式。

**维度分块调度**（05 `op_kernel/causal_conv1d_fn_tasks.h`）：
- :1-30 `FnDirectBlockTask` struct + `ResolveFnDirectBlockTask(blockIdx, tokenBlockCnt, tokenBlockSize, cuSeqlen, baseDimCnt, baseDim, dim)`：**核号直接解成 (tokenTileId, baseDimIdx) 二维**——`tokenTileId=blockIdx/baseDimCnt; baseDimIdx=blockIdx%baseDimCnt; channelStart=baseDimIdx*baseDim`；每段越界即 `return task`（valid=false），守卫式五连判。
- :32-34 `IsFnInitStateSnapshotOwnerBlock：tokenTileId==0` 才当快照 owner。
- :36-57 `FindVarlenSeqByToken`：**GM 上的 queryStartLoc 前缀数组二分查找**（while left<right，GetValue(mid+1)）——每 token tile 一次 O(log B) 定位序列。
- :60-70 ResolveExplicitTokenTileSeqRange：host 预排的 tokenTileStartSeq/EndSeq 表优先（免二分）。
- :238-298 ProcessVarlenTokenTiled：hasInitStateWorkspace 时 owner 块 `PrefetchInitStatesToWorkspace` 后 **SyncAll()**（快照跨核可见）；cursor/seq 双游标 while 循环跨序列推进，`tileEnd=min(tokenEnd, curSeqEnd)` 把 token 块在序列边界切割成 ProcessFnChunk。
- :187-208 ProcessFnChunk 四步：LoadWeightAndBias→InitRingSeqSplit→RunSeq→MaybeWriteBackSeqSplitTailChunk（只在 chunk 是序列尾块时写回 conv state）→DrainTaskMte3。
- PrefetchInitStatesToWorkspace（:210-236）：把 convStates 的初始态**提前搬到 workspace 快照**（MTE2_MTE3/MTE3_MTE2 事件对串联），后续 token tile 直接读快照——**避免多核并发读 GM 状态与首 token 更新的竞态**。

**cast-once 核心实现**（`op_kernel/causal_conv1d.h`）：
- :280-336 LoadWeightAndBias：fp16/bf16 时 weight/bias 搬到 `weightT = weightF.ReinterpretCast<T>()` 的**原始 T 槽**（`[jDst*MAX_BLOCK_DIM*2 + MAX_BLOCK_DIM]` 偏移——fp32 槽后面留一半放原始数据），MTE2_V 同步后一次 `Cast(weightF[jDst*MAX_BLOCK_DIM], weightT[...], CAST_NONE, baseDim)`——**weight 整个任务周期只 cast 一次**，复用 fp32 权重参与所有 token 卷积。
- :348-381 InitRing：环形缓冲设计——`ringF = inBuf.Get<float>()`，`ringT = ringF.ReinterpretCast<T>()`；ringStart=MAX_WIDTH-width 个槽先 Duplicate 0（左 padding），history 槽从 xGm/convStates 搬到 ringT 原始槽再 Cast 进 ringF；**同一个 buf 的前半 fp32、后半原始 T，一次 cast 落地**。
- RunSeq 卷积核（:402-475 一段）：`accF` 首槽 `DataCopy(accF, biasF)` 起始；`Mul(accF, ringF[slot], weightF[j], baseDim)` 首个 tap + **`MulAddDst(accF, ringF[slot], weightF[j], baseDim)` 后续 tap 累加**（fp32 域 MAC 一条指令）；需要激活时 `Silu(tmpF, accF, baseDim)`；写出 `Cast(outSlotT, tmpF/accF, CAST_RINT, baseDim)`——**全卷积 fp32 精度、只在写出 cast 回 T**（与"cast-once-in"对应）。
- :416-421 `Cast(ringF[slotCurr], ringT[slotCurr*2+MAX_BLOCK_DIM])` + `SetFlag<HardEvent::V_MTE2>(inputVToMte2Event_)`——**V 用完槽才放行 MTE2 覆写**（双缓冲槽位 SlotCurr/SlotPrefetch per-slot 事件数组 `inputMte2ToVEvent_[slot]`）。
- :689-720 WriteBackState：`Cast(ringT[slot*MAX_BLOCK_DIM*2], ringF[slot*MAX_BLOCK_DIM], CAST_RINT)` fp32 态转回 T 槽再 DataCopy 到 convStates——**写回也复用 ring 的原始 T 槽做 cast 落点**。
- :722+ 更新模式处理 width-1 的跨态拼接（srcPos0/srcPos1 双槽 + Duplicate 0 补齐）。

**Host 分块规划**（05 `op_host/causal_conv1d_tiling_planner.h`）：
- :27-78 DimTile 候选枚举：`requireExactDiv`（dim%baseDim==0 优先）时逐候选算 gridSize=batch*baseDimCnt，bestOver/bestUnder 双记录（:52-60 注释保留被注掉的赋值——调试痕迹），"gridSize 最接近核数"为优；OP_LOGD 打印全过程。

### 1.15 案例 55-sgl-recurrent-gated-delta-rule（GDN 递归状态更新，全案 ~1,170 行全读）

**手写 SPSC 信号量**（`op_kernel/tensorutils.h:19-23` + 类）：
- 四宏 `ALLCUBE_READY/ALLVEC_READY/CUBE_READY/VEC_READY` 包装 `CrossCoreSetFlag<mode, pipe>(id)`（0x0=all 核 / 0x2=奇偶对）；信号量类提供 Init/setall/wait/set/release 五操作——**把跨核 event 语义包成 PB 信号量**（Process 里 `in_empty_Beta.setall(); ...wait(); ProcessHead(...); in_empty_Beta.set()`）。

**Init 的 UB 预算表**（`op_kernel/recurrent_gated_delta_rule_kernel.cpp:118-196`）：
- :120-133 九块 buffer 大小逐项列出（inQSize*2 注释"Q and K queues (each double buffered)"）。
- :135-160 **单块 stageBuff 总量 InitBuffer + GetWithOffset 逐段切**（totalBufferOffset 累进）——与 33 号 General 版同款手排布局；tmpBuff 用剩余 restUbSize 再切 12 个工作张量（deltaInUb/attnInUb/vInUb/qInUb/kInUb/qTemp/kTemp/stateIn/broadTmp/qSum/kSum/beta）。
- :193-194 信号量 Init 收尾。

**工作负载展平**（:203-235 Process）：
- `avgload=ceil(B*NV/核数)`，每核 [startIdx, endIdx) 的 (batchIdx, headIdx) 二维展开——**B×NV 一维任务表**。
- :215-220 per-batch 状态索引：hasAcceptedTokens 时取 `ssmStateIndices[seq0 + numAcceptedTokens-1]`（MTP 部分回滚场景取最后被接受的 token 态）。
- :223-230 `lastProcessedBatch` 守卫——**同 batch 多 head 只 CopyInGamaBeta 一次**；`stateOffset % S_ == 0` 判 needRecurrentInit_。
- :232-235 `in_empty_Beta.wait()` 在 ProcessHead 前后 set/wait——**gama/beta 队列的空位同步**。

**ReduceSum_AR_64x128_ReuseSource**（:247-312，注明仅 curSingleV==64 && alignK_==128）：
- 三段：①`Add(tmp[0], tmp[0], src[64], MASK, 64 rows, {dstRepStride=16, src0RepStride=16, src1RepStride=16})` **上下半区相加**；②`DataCopy(tmp, tmp, {blockCount=64, blockLen=8, srcStride=8, dstStride=0})` **DataCopy 自体折叠把 64 行×64 列压成 64 行×8 列**；③两次 `BlockReduceSum<float,false>(..., COUNTER 掩码 4096/512)` 收成标量——**零额外 buffer，源即临时区**（ReuseSource 命名即此意）。
- 掩码切换链：SetMaskCount→SetMaskNorm→SetVectorMask(NORMAL,64)→...→ResetMask→SetMaskCount→COUNTER——**NORMAL/COUNTER 掩码模式反复横切**。

**L2 归一化**（:314-341 kL2Norm）：
- `Mul(kTemp, k, k)→Sum(kSum, kTemp, {seqLen, alignK_, realK_})`（Sum 高阶 API 三元 shape）→`Adds(EPSILON_FOR_STABILITY=1e-6)→Rsqrt`。
- :331-340 V_S 后逐 token `normFactors[i]=kSumLocal.GetValue(i)`——**标量数组先批量取回**（注意 :336-339 循环内 S_V 重复 Set/Wait，写在 GetValue 之后才用）——外层 V_S + 循环内 S_V 双保险。

**CopyInState**（:237-246）：`DataCopyExtParams{curSingleV, realK*sizeof(T)}` + pad `alignK_-realK_`——**state 按列（v 维）多行短块搬**，右 pad 到 16 对齐；needRecurrentInit_ 分流 recurrentStateGm_/initStateGm_。

**host**（`op_host/recurrent_gated_delta_rule.cpp`，198 行）：形状校验 + workspace 估算 + blockDim 设置，无模板族。

**Host tiling**（`op_host/deformable_conv2d_tiling.cpp`）：按 outH*outW/deformableGroups 分核与 SlideRange 结构下发（owStart/owEnd/groupStart/groupEnd/dataCount 等）。

---

### 1.16 案例 46-nsa-selected-attention（NSA 稀疏注意力：top-k 块选择 + KV gather + FA 流水，op_kernel ~950 行 + host ~980 行；精读 ~1,100 行）

**单模板双 BMM**（`op_kernel/nsa_selected_attention.h:47-63`）：
- `MatmulType<GM, ND, INPUT_T, true, LayoutMode::NONE, false>`（B 转置）+ `CFG_EXCEED = GetNormalConfig(true)`（:50 common）——两个 Matmul<..., CFG_EXCEED> bmm1/bmm2，输出 c1Type 用 float（bmm1 出 logits）、c2Type 用 INPUT_T。
- SplitExtraInfo 只有 7 个字段（bs1oIdx/boIdx/n2oIdx/goIdx/selectedS2RealSize/qCoreOffset/attentionOutGmOffset）——比 28 号精简，单槽无流水数组。

**Process 主循环**（:255-285）：
- :257 `GetExtremeValue(negativeScalar, positiveScalar)`（common:99 按 dtype 取极值，bf16/fp16/fp32 三态）。
- :258-263 状态初始化 currentB/currentS1/savedBS1Len；BS1 外层 + N2 内层双循环。
- 每内层：`GetIndices→SelectAndGatherK→SetExtraInfo→(firstLoop? skip: WaitBmm2Result)→IterateBmm1→SelectAndGatherV→WaitBmm1Result→ProcessSoftmax→IterateBmm2`——**gather K 先于 bmm1、gather V 压在 bmm1 执行期间**（V gather 与 cube 计算重叠）；bmm2 的等待放在下一轮开头（软流水跨迭代）。
- :283-286 尾部补一次 WaitBmm2Result。

**SelectAndGatherK：三通道搬运链**（`nsa_selected_attention.h` SelectAndGatherK 函数）：
- `copyParams={blockCount=动态, blockLen=dimK/DATA_BLOCK, srcStride=(n2-1)*dimK/DATA_BLOCK, dstStride=0}`——**按 head 间 stride 抽取当前 n2 的 K 行**。
- 逐 selected 块：`topkIndex = topKIndicesBufferUB.GetValue(index)`（int32 top-k 索引读标量）→S_MTE2 同步→`DataCopy(selectKBufferUB, keyGm[selectKOffset + topkIndex*selectedBlockSize*n2*dimK + n2*dimK], copyParams)`——**GM→UB gather**；MTE2_MTE3 同步后 `DataCopy(selectedKRes[selectKeyGmOffset], selectKBufferUB, copySize)` **UB→workspace 回写**；MTE3_MTE2 释放。三个 event 串成 GM→UB→GM 的防覆写链。
- selectedKCopyRound 多轮切块（:261-265 判 `selectedBlockSize*dimK<=SELECTED_KV_MAX_ELE_NUM` 决定 1 轮或多轮+尾块）。
- InitWorkspace（:306-317）：selectedKRes/selectedVRes 按核偏移 SetGlobalBuffer 到 workspace——**每核私有 gather 结果槽**。

**掩码 Duplicate（int64 位图）**（GetShiftLeftMask + DuplicateWithLoop）：
- `mask = (~0ULL) << shiftCount; if(totalSize<64) mask &= (1ULL<<totalSize)-1`——**64 位位图掩码**（每 64 个元素一个 uint64）。
- DuplicateWithLoop：块边界部分掩码 Duplicate + 全负数 Duplicate 组合，`offset += selectedLength` 跨块步进——**selected 块内末尾不足部分的 mask 填 negativeScalar**。

**Host tiling**（`op_host/nsa_selected_attention_tiling_general.cpp`）：
- :36 `SELECTED_BLOCK_COUNT_MAX=128` 上限校验（:347）。
- :521-527 SetBlockDim + SetTilingKey；:567-571 key 极简：`attenEnable ? +1` 只有 2 个值——**稀疏注意力不走 dtype 编码 key**（dtype 在模板 ORIG_DTYPE_QUERY 条件里）。

### 1.17 案例 45-nsa-compress（NSA KV 压缩：滑窗 stride 加权归约，op_kernel ~1,070 行 + host ~560 行；精读 ~900 行）

**Process 主循环**（`op_kernel/nsa_compress.h:48-61`）：
- `while (coreCompressIdx < coreCompressNum)`：sample 剩余可 copy 长度非零→CopyIn/Compute/CopyOut；否则推进 `coreSeqIdx = actseqlensGm.GetValue(coreBatchIdx)`（前缀和 GM 直读）——**变长样本驱动的拉式循环**。
- setTiling（:68-110）：三段注释分区（全局信息/核间偏移/核内偏移），`PerCoreOutputNum/PerCoreHeadIdx/kvStartBatchIdx` 等全部 host 预算成表下发——**调度完全前置到 host**。

**Overlap 重叠管理**（`op_kernel/nsa_compress_seq_manager.h`）：
- `maxOverlap = 2*(compressBlockSize+compressStride-1)/compressStride - 1`（host tiling_general:88）——**滑窗重叠深度由块大小/步长闭式算出**。
- seqContext[overlapIdx] 每槽带 sampleContext + compressMeta（SingleTokenMetadata）；`UpdateCompressTokenMetadata/UpdateSampleContext/CheckSeqCompressTokenFinished` 状态机三态（INITIATED/COMPLETED/…）。
- Compute（:390-440 一段）：先 `CheckSubTilingOverlap(dstOverlapIdx,...)` 找当前 sub_kv 与各 overlap 的交集→算 subKvOffset（`compressTokenRemainingOffset - subKvSampleOffset` 差值折行）→`reduceToken=min(remainingSubKvLen, remainingLenth)`→VecMulBlkMats→ReduceBlock→UpdateResult。

**VecMulBlkMat（压缩加权核心）**（nsa_compress.h:262-290）：
- 注释形状：`src0Ub:[1, headNum*headDim] src1Ub:[1, 8*headNum] dstUb:[1, headNum*headDim]`——**每行 kv 与该行的压缩权重向量（8 元素 per head）逐 head 相乘**。
- `repeatParams = {src0BlkStride=1, src0RepStride=Eight, src1BlkStride=0, src1RepStride=0, dstBlkStride=1, dstRepStride=Eight}`——**src1 stride 0 广播权重**；按 headIdx 循环 `Mul(dst, src0[headDim*idx], src1[Eight*idx], mask=64, loopCount, ...)` + 尾段 remainCount 一次 Mul。

**ReduceBlock 二分归约**（:160-175）：
- 注释"align step: align reduce size to power of two, such as 15->8, 16->8"——`getCeilPower2(reduceSize)/2` 得首段；`Add(tensor, tensor, tensor[alignReduceSize*dim], addVectorNum*dim)` **尾段并入**；`while(alignReduceSize>1){alignReduceSize>>=1; Add(tensor[0], tensor[0], tensor[align*dim], ...)}` 折半——与 49 号 ReduceSumHalfInterval 同款但**按 (行数×headDim) 乘维度归约**。

**UpdateResult 状态机写回**（:183-234）：
- beforeState/cur_state 四象限：未完成→（INITIATED 前 DataCopy 覆盖 / 之后 Add 累加）overlapLocal；完成→先 Add/DataCopy 再 `outQueCompressKv.HasTensorInQue()` 时先 CopyOut（**出队先腾槽再 Alloc**）→`Cast(CAST_ROUND)` 回 T→EnQue。
- 完成后 `UpdateCompletedCompressTokenMetadata + UpdateOverlapIdx(1)` 轮转 overlap 槽。

**InitWeight**（:377+）：weight 按 `[compressBlockSize, headNum]` 搬入并广播成 `broadcastWeightLocal`（每行 8 元素×headNum 的展开布局）。

**Host tiling**（`op_host/nsa_compress_tiling_general.cpp`）：
- :36-44 attrs 读 compressBlockSize/compressStride；:87-88 weightSize/maxOverlap 闭式。
- :144-146 总输出数 `totalOutSeqLen += (cur_seq_len - compressBlockSize + compressStride)/compressStride`——**滑窗输出数公式逐 sample 累加**。
- :225-230 UB 预算注释（unitKvFp16/32 memory "需要补乘subSeqlen 与 maxHeadPerCore"）。

### 1.18 案例 54-sgl-lora-cube-vector（BGMV LoRA expand/shrink 纯向量实现，vllm-ascend 移植版，全案 ~640 行全读）

**BGMVExpand（y += x·W^T，rank≤64 的小矩阵乘）**（`op_kernel/bgmv_expand_kernel.cpp`）：
- :26-28 头注释 `Adapted from https://github.com/vllm-project/vllm-ascend/blob/main/csrc/kernels/bgmv_expand.cpp`——社区移植源可溯。
- :39-51 常量组：SUPPORTED_RANKS={8,16,32,64}；W_IN_TILE=8192、Y_OUT_TILE=4096 元素；`BLOCK_REDUCE_NUM_REPEATS=8192/64=128`；注释逐条解释"BlockReduceSum 产生 128*8 个 float，需 PairReduceSum 再收"。
- :77-90 Init：`numOutputElementsPerInputTile_ = 128*(64/rank)`——**一个 W tile 归约出多少个 y 元素**（rank=8 时 8 个、rank=64 时 1 个）；`numStreamInPerOutputTile_ = 4096/numOutputElements`。
- :102-122 Process：per token：`CopyInIndex`（**int64 GM 直读 GetValue**，reqLoRAIndex_<0 continue 跳过）→CopyInX→外层 numStreamOut 循环：CopyInY→内层 j 循环 CopyInW+Compute→ScaleOutput→CopyOut→ComputeLastIteration（尾块专程处理）。
- CopyInX :146-183：**X 广播到 256B repeat**——fp32 直接 `for(i+=rank) for(j<rank) xDup.SetValue(i+j, GetValue(j))`；fp16/bf16 先 `Cast(xDup, xLocal)` 再同样循环展开——**让一个 repeat 内的 64 个 float 全是同一份 x**，后面 Mul 时 W 的 rank 段各自配对。
- Compute :236-285：`Cast(wTmp, wLocal, MASK_COUNT, blockReduceRepeatCount, castParams_{1,1,8,4})` → `Mul(wTmp, xDup, wTmp, MASK_COUNT, count, dotProductParams_{1,1,1,8,0,8})`——**src0RepStride=0（xDup 重复读首 8 块）+ src1RepStride=8（W 连续）的广播点积**。
- 四 rank 四归约树：rank=8 一次 BlockReduceSum 直出 y（dst 直接是 yLocal）；rank=16 Block→PairReduceSum 两级；rank=32 Block→Pair16→Pair32 三级；rank=64 Block→Block 两级（:265-284）——**按 rank 手工展开的最短归约树**，repeat 参数常量 `reduceSumParams_{1,1,1,8}` 编译期定死。
- ScaleOutput :216-234：yIn cast fp32→`Add(yLocal, yLocal, yInFp32)`（LoRA 是累加语义）→CAST_RINT 回 Y_T。
- :316-320 三个 UnaryRepeatParams/BinaryRepeatParams 成员常量带 5 行注释解释每个 stride 的物理含义。

**BGMVShrink（y = (x·W^T)*scale，输出 rank 维）**（`op_kernel/bgmv_shrink_kernel.cpp`）：
- :54-60 InitBuffer：X/W 队列双缓冲 TILE_LENGTH、outQueueY 单缓冲 maxLoRARank。
- :63-88 Process：`if constexpr (条件) ProcessImpl<true>(idx) else ProcessImpl<false>(idx)` 编译期双路（整除/尾块）。
- 计算（:196 附近）：`Cast(xTmp/wTmp)→Mul(wTmp, xTmp, wTmp, numElements)→ReduceSum<float>(wTmp, wTmp, wTmp, numElements)`（**ReduceSum 带自身 tmp 的高阶 API**）→逐 rank 元素写出→`Muls(yOut, yLocal, scale_)`。
- :15 `DataCopy(wLocal, wGm_[offset + rowIdx*inputHiddenDim_ + colIdx*TILE_LENGTH], numElements)`——**W 按行×列块双下标抽块**。
- lora_common_kernel.h :26-56 BlockIterator 简单区间遍历工具。
- 两个 kernel 都是 `extern "C" __global__` 直接单类、`BGMV_EXPAND_TYPE_DECLARE(TYPE)` 宏逐 dtype 展开入口——**无 tilingKey 分派**（host 按函数名绑定 dtype 版本）。

### 1.19 案例 40-moe-grouped-matmul-swiglu-quant（分组 GEMM+SwiGLU+量化三段流水，A4W4/A8W4 双管线，op_kernel ~6,000 行 + host ~950 行；精读 ~1,400 行）

**三段处理类与 MSP 流水**（`op_kernel/grouped_matmul_swiglu_quant_v2.cpp` + `_a8w4_msd_pipeline.h`）：
- 入口（.cpp:36-53）：`GET_TILING_DATA_MEMBER` 三次拆取（baseParams/mmTilingData/gmmSwiglu）；`MatmulType<GM, ND, int4b_t>` x/weight + `yType=half`——**A4W4 MSD 双精度拆分管线**（int4 输入靠 weightAssistanceMatrix 辅助矩阵）。
- pipeline.h:32-90 `GMMSwigluQuantPipelineSchedule<mmType>` 组合三成员：preProcess（GMMA8W4PreProcess）、midProcess（AIC 分组 GEMM）、postProcess（SwiGLU+Quant），GMAddrParams 集中地址；workSpaceOffset1/2/3 三段切 workspace。
- :93-141 **Process 三流水交错**：preProcess.Process(…,0) 提前下发一次→大循环内：SyncAll<false>()→mid(n)→pre(n+1)→AIV 时 `pipe->Reset()+SyncAll<true>()`→post(n−1)→tempConfig=config→SyncAll<false>()——**三阶段跨 workspace 切分轮错位并行**（mid 用当前轮、pre 预热下轮、post 收上轮），AIV Reset TPipe 释放队列槽再 SyncAll。
- :145-172 InitWorkSpaceSplitConfig：groupListType 0（cumsum 前缀）/1（逐组长度）双语义；`loopCount=ceil(M, mLimit)`、lastLoopTaskSize 尾轮；M 从 groupList 尾值或逐组累加——**workspace 按 M 分轮，规避 GM 大小上限**。
- :174-210 UpdateWorkSpaceSplitConfig：while 循环扫 groupList 算 rightMatrixExpertEndIndex/NextStartIndex（本轮涉及的专家边界），type0 用 `groupList[endIndex]-leftMatrixStartIndex` 差值、type1 前缀累加。

**MidProcess（AIC 分组 GEMM）**（`_a8w4_msd_mid.h:25-56`）：
- xGM1/xGM2、mmOutGM1/mmOutGM2 双 workspace 张量成员——**双缓冲 workspace 支持三轮错位**（pre :152 `yGm = loopIdx%2==0 ? yGm1 : yGm2` ping-pong）。
- MMCompute/SetMNConfig/UpdateMnConfig 走 GMM 标准 M/N 遍历（与 29 号同源），mm 是外部传入的 MatmulImpl 引用。

**PostProcess（SwiGLU+per-token 量化）**（`_a8w4_msd_post.h`）：
- Swiglu（:36-52）：**高阶 API `SwiGLU<float, false>(workspaceLocal, src0, src1, beta=1.0, tokenLen/2)` 一行完成门控**——src0 取 `tokenLen/2` 偏移（后半 gate）、src1 取行首（前半 act），结果 `DataCopy(_inMMLocal[loopIdx*tokenLen], workspaceLocal, {1, tokenLen/2/8, 0, 0})` 收拢回原行。
- Quant（:55-105）：`Abs(half区, 前半行)→ReduceMaxTemplate(reduceRes, workLocal, abs, reduceTmp, halfTokenLen)`（**ReduceMax 模板函数三 buffer 自带 workspace**）→V_S→`quantScale=GetValue(0)/127`→`quantScaleLocal.SetValue(loopIdx, quantScale)` 攒 scale→S_V→`Muls(行, 行, 1/quantScale)`→`CastFp32ToInt8Template(quantLocal, mmLocal, castSpace, dstOffset=preOffset/2, srcOffset, count)`——**y int8 是行的一半宽**（SwiGLU 后 tokenLen/2），dstTempOffset=preOffset/BISECT 把每行结果紧凑排。
- reduceWorkspace 三段 GetWithOffset（workLocal/reduceResLocal/reduceTmpLocal）——**归约 workspace 手排**。

**PreProcess（A8W4 反量化准备）**（`_a8w4_msd_pre.h:125-217`）：
- :129-135 `workspaceSplitLoopIdx>=loopCount` 空轮早退；`yGm = idx%2==0 ? yGm1 : yGm2`（双 workspace ping-pong）。
- :163 `absStartAddr = idx*notLastTaskSize*vK + relStartAddr` 全局绝对地址；对 x 的 per-token scale 做预处理（配合 weightAuxiliaryMatrix 辅助矩阵做 int4 拆分的 pre-scale）。

**Host**：mLimit（workspace 切分阈值）与 tilingKey 决策 a4w4/a8w4 两管线；SetBlockDim 按 AIC:AIV 比例。

### 1.20 案例 07-gdn-qkv-gating-fusion 与 06-gdn-qkv-dma（vllm-ascend 社区版：QKV 重排 + GDN 门控融合；07 全案 ~660 行全读，06 全案 ~370 行全读）

**07 双阶段同 kernel**（`op_kernel/fused_rearrange_mix_qkv_gdn_gating.cpp`）：
- :13 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`；:15-19 `if ASCEND_IS_AIC` 跑 RearrangeQkvDmaStage（AIC 只做 DMA 重排），`if ASCEND_IS_AIV` 跑 GdnGatingStage——**一个入口两个硬件路径各干各的，无核间同步**（cube 忙搬运时 vector 算门控）。
- :21-28 AIV 核号折算：`aivCoreId = (GetBlockIdx()/subBlockNum)*subBlockNum + GetSubBlockIdx()`（1:2 部署下子块独立计号）；`activeAivCoreNum = min(tokens, aivCoreNum)` 活核裁剪。
- host（tiling.cpp:44-81）`SetBlockDim(dmaCoreNum)` 且 key=0。

**DMA 重排段**（`fused_rearrange_mix_qkv_gdn_gating.h:56-105`）：
- :19 DMA_TILE_BYTES=160K 的 copyBuffer 单缓冲；tileRows_ 多行批量路径：`DataCopy(local, x[row*rowDim], rows*rowDim)` 整 tile 搬入→三个 `DataCopyParams{rows, qDim/16, (rowDim-qDim)/16, 0}`——**srcStride=行内剩余长度，把 q/k/v 三段从混合行抽出散写到 y 的三个区域**（y 布局 [Q|K|V] 分区，kDst=tokens*qDim+row*kDim）。
- :107-145 CopySegment 逐行退化路径 + aligned 判定（heads%16）。

**GDN 门控稳定 softplus**（`fused_rearrange_mix_qkv_gdn_gating.h:152-345`）：
- :155-158 公式注释：`u=beta*(a+dt_bias); g=-exp(alog)/beta*(max(u,0)+log(1+exp(-|u|))); beta_out=sigmoid(b)`；:161-163 "stable softplus 精确无阈值分支"——**参考实现的 threshold 分支被显式去掉**（`void threshold_`）。
- :174-181 aligned 判定注释："Qwen3-Next 24 heads 不整 16，走 padded copy path"——**真实模型 shape 决定代码分支**。
- BuildHeadVectors（:261-303）：dtBias/aLog 逐头 cast/Exp/`Muls(scaleHead, -1.0/beta)` 预计算；:289-300 **倍增复制行**：`while(filled<repeatRows){chunk=min(filled,remaining); Adds(biasRepeat[filled*heads], biasRepeat, 0, chunk*heads); filled+=chunk}`——log2 深度填满 tileRows 行的 per-head 常量表（"Grow the per row copies by doubling"注释）。
- ProcessTile 门控计算：`Cast(staging→value)→Add(biasRepeat)→Muls(beta)→Muls(scratch,-1)→Exp→Adds(1)→Maxs(value,0)→Add(scratch,value)→Mul(scaleRepeat)`——softplus= max(u,0)+log1p 的指令序列（log(1+exp(-|u|)) 由 exp(-u)+1+log 近似路径，此处用 max+exp 组合），beta_out 用 sigmoid 套路（Muls(-1)→Exp→Adds(1)→Div 或等价）。

**06 单 DMA 算子**（`rearrange_qkv_dma.cpp` + .h）：
- :11 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY)`——纯 AIC 部署的纯 DMA 算子（07 的裁剪版）。
- Process（.h:39-90）与 07 DMA 段逐行相同（整 tile 搬入 + 三段 DataCopyParams 抽取 + MTE2_MTE3/MTE3_MTE2 双事件 WaitLoadBeforeStore/WaitStoreBeforeLoad 单缓冲乒乓）。
- :16-17 两个事件 ID 常量——**单缓冲双事件**：搬入完成才能写出、写出完成才能覆写。

### 1.21 案例 09-mhc-expand-grouped-copy（mHC 多头复制广播，uint16 位保真搬运，全案 ~610 行全读）

**uint16 位透传**（`op_kernel/vllm_mhc_expand.cpp:7-9`）：`using T = uint16_t` + 注释"FP16/BF16 NaNs, subnormals and signed zero stay intact"——**用 uint16 搬运避免 Cast 破坏 NaN/次正规数**。

**四路径选择**（:13-19 Process）：
- Bulk（整行扩展最优路径）：`tilesPerRow==1 && hidden%64==0 && hidden*mhcMult<=2040 && tileLength*2>=(mhcMult+1)*hidden`；
- ForwardRows（行组扩展）：`tilesPerRow==1 && hidden%16==0 && (mhcMult-1)*hidden*2<=UINT32_MAX`（dstStride uint32 上限守卫）；
- Forward 通用路径与 ProcessOutputTiles（key=2 的 tile 网格路径）。

**Bulk**（:66-84）：一次搬 batch 行（`capacity=tileLength*2/((m+1)*d)` 取 min 16）→`DataCopyPad(in, input_[token*d], {1, rows*d*2})`→对 m 个 stream 循环 `DataCopyPad(output_[(token*m+stream)*d], in, {rows, d*2, 0, (m-1)*d*2, 0})`——**dstStride=(m−1)*d*2 字节，一次 DMA 把同一份 UB 数据隔行散写 m 份**；注释明示"GM destination stride is in bytes"。

**ForwardRows**（:102-127）：rowsPerGroup=4 行组；`store={rows, rowBytes, 0, (mhcMult-1)*rowBytes}`——**4 行一组、GM 侧 dstStride 字节语义**；:114-120 核间分配 base/extra 公式与注释"Keep the one-row path free of division"（tokens≤核数时不做除法）。

**ProcessOutputTiles**（:22-56）：`for(tile=GetBlockIdx(); tile<totalTiles; tile+=GetBlockNum())` **跨步分核**；行界不跨核的注释："A row boundary inside this interval may be unaligned, but only this core writes either side of it; no cross-core partial-block race is possible"——**按 output tile 拥有整块 32B，行界两侧同核写的无锁论证**。
- :41-46 `Sync<HardEvent::MTE2_MTE3>()`/`MTE3_MTE2` 模板同步（:160-163 template\<HardEvent\> Sync）。

### 1.22 案例 13-contest-mhc-expand（竞赛版 mHC expand：前向广播/反向求和，全案 ~770 行全读）

**ASCENDC_TPL_SEL dtype×bool 两段**（`op_kernel/tiling_key_mhc_expand.h`）：`ASCENDC_TPL_DATATYPE_DECL(DT_X, FP16, BF16) + ASCENDC_TPL_BOOL_DECL(BACKWARD, 0, 1)` 两个声明段四个组合——**backward 用 bool 模板参数**而非 key 位段。

**前后向一体双模板**（`op_kernel/mhc_expand.cpp:14-100`）：
- `KernelMhcExpand<DT_X, BACKWARD>`：BACKWARD 时 x=[S,m,D] 是上游梯度、输出 x_grad=[S,D]（**m 路求和归约**）；前向是复制广播。
- :47-57 splitMode 三档（ROW=S / STREAM=S*m / ELEMENT=S*m*dTile）由 host 决定，kernel 按 `total_tasks` 折算任务区间。
- 反向合批：:36-58 `BwdWideRows(tile_bytes)` 返回 0/非 0 决定 ProcessBackwardWide（TQue 每格 L 行）；"L 已按 8*L*tile<=预算夹过"——**host 预算约束下探最大合批行数**。
- ProcessBackwardWide（:59-100）：m 路 `Cast(tmp, compute_buf)→Add(acc, acc, tmp)` fp32 累加器，最后 `Cast(out, acc, CAST_RINT)`——**int8/fp16 输入的求和在 fp32 域做**。
- :88-90 UB 预算注释："每块上限 host 的 ub_size/4，所以环最深 4 块正好铺满 UB，加深环要先动 host 预算"——**注释把 kernel-host 预算耦合关系写死**。

### 1.23 案例 14-contest-mhc-sinkhorn（Sinkhorn-Knopp 双随机矩阵，竞赛迭代优化版，全案 ~510 行全读）

**头部 70 行优化日志注释**（`op_kernel/mhc_sinkhorn.cpp:1-69`）——本项目最完整的性能实验记录：
- :3-13 本轮唯一改动：fp32 n<N_MAX 的 GM↔UB 路径从"每行一次 DataCopyPad"改为**跨 g 个矩阵的 stride burst**；量化收益"1024x6: 156+156 次小 DMA → 26x cut on that heap"（15.5us/40.7us=38% → 6 条指令）。
- :15-26 **gap 单位三轮试错记录**："GM side gap = bytes; UB side gap = 32B blocks, 值=(pitch/32B−1)"；第一版两侧都用 bytes 失败（n=4 偏差 0.25→0.125 只改 store 侧），引 CANN 自家两个 call site（mhc_pre_sinkhorn_premix_base.h:710、attention_worker_combine_split_k.h:161 vs :261）佐证——**把"踩坑→假设→反证→外部佐证"全写进注释**。
- :35-48 布局不变量：每矩阵一个 UB window（8 行×8 float=64 float=256B=8 blocks），`dstRepStride=8 blocks` 让同一 gather 跨 window 重放；归约三件套 `WholeReduceMax/Sum(mask=n, repeatTime=8*g, dstRepStride=1 元素, srcRepStride=1 block)` → `Brcb(repeatTime=g, {dstBlkStride=1, dstRepStride=8})`。
- :50-52 padding 不动点："rows [n,8) seeded 0（0/(s+eps)==0），lane padding NEG_PAD=-1e30 经 Exp 冲成 0"。
- :68 "Only in-core PipeBarrier is used (never SyncAll: it is a cross-core barrier and deadlocks whenever batch is not a multiple of coreNum)"——**SyncAll 死锁条件的实测结论**。

**窗口化计算**（:115-330 一段）：
- :12-30 WinBinary/DenseUnary/WinUnary 三个 repeat 参数工厂函数（dstRepStride=8 块跨窗口）。
- Seed（:141+）：全 window Duplicate NEG_PAD→真实行写入。
- SubtractRowMax（:262-270）：`WholeReduceMax(red, mat, n, N_MAX*g, 1,1,1, ORDER_ONLY_VALUE)→Brcb(bcast, red, g, {1, N_MAX})→Sub(mat, mat, bcast, n*RS, g, WinBinary())`——**归约出每窗口 8 标量块→Brcb 展开回全窗→跨窗减**。
- RowNormalize（:274-284）：WholeReduceSum→`Adds(red, red, eps_, n, g, DenseUnary())` 加 eps→Brcb→Div。
- 数值流：Exp→列和 log2(8) pairwise tree→重复 numIters 轮（:115-122 Process 双层 for iters/g）。
- LoadRows/StoreRows（:162-252）：dense（n==8）时 `DataCopyPad(mat[w*WIN], x_gm[base+w*WIN], {1, cnt*WIN*4})` DMA_WIN=8 窗 burst；稀疏时 `{g, row_bytes, srcStride/dstStride 按窗口 gap}` 跨矩阵 stride（本轮优化点）；:218/134 `PipeBarrier<PIPE_ALL>` 注释"VEC→MTE1: last Div/Cast must land before DMA"。



## 二、好在哪里（可学习）

**1. 归约原语全家桶自封装，一套用到底**。49 号 base.h 用 ~120 行提供 ReduceSumHalfInterval（折半自加）/ReduceSumFP32（64 列折叠）/ReduceSumFP32ToBlock/BlockReduceSumFP32 四档（rms_norm_base.h:112-219），01/02/03 各带同源 reduce_common——Norm 家族的所有"行内求和/求 max"都不裸调 ReduceSum，而是按行数×行宽选最短指令序列。50 号更进一步（rms_norm_grad_common.h:107-149）：`ReduceSumFP32_V2` 把"ReduceSum+V_S+GetAccVal 转指针"压成 3 行，直接从累加器寄存器拿标量。

**2. 标量化与向量化归约的边界画得极清楚**。rstd 只需要 1 个标量时：49 主模板走"向量归约→V_S→标量除法"（rms_norm.h:194-198）；SplitD 模板 64 行一批时全部向量化（rms_norm_split_d.h:246-258，Muls/Adds/Sqrt/Div 五条向量指令一批算 64 个 rstd）；02 号动态量化每行一次 ReduceMaxInplace+标量往返（normal_kernel.h:338-358）——**批大小决定用哪条路，不硬套**。

**3. 模板参数位段化，一个类覆盖所有形态**。01 号 36 个 tilingKey 全是同一个 `KernelAddLayerNorm<..., TILING_KEY>`，key 的十/百位在类内用 13 个宏解码（add_layer_norm_kernel.h:23-38）——形态（normal/slice/single-row/big-N）×bias（无/逐块/广播）8 种组合零运行时 if。03 号用 `<TX,TScale,TOffset,RN,A,PT>` 六参数表达量化模式矩阵。

**4. 可选输入全条件化，UB 按需收缩**。03 号 initOptionalParams（add_rms_norm_quant.h:88-114）：hasBeta/hasZeroPoints1/hasScales2/hasZeroPoints2/RN 五个开关决定六块 buffer 是否 InitBuffer——不用的量化变体一点 UB 不浪费。02 号 03 号 host 都有"可选参数占用 ubFactor"的预算收缩逻辑。

**5. tiling 复杂度分层：host 算死，kernel 纯执行**。49 号 host（rms_norm_tiling.cpp:428-439）把 MergeN 的 `rowFactor=ubSize/(numColAlign*16+260)` 经验公式在 host 算好，kernel 侧 merge_n.h:60-77 只读 mulLoop/mulTail/dstRepStride 三个现成 repeat 参数——kernel 零预算代码。31 号 host 直接把 SoftMaxTiling/PerCoreHeadIdx/PerCoreOutputNum 整表下发（45 号同款）。

**6. 策略类组装（Catlass 风格）进入官方 Norm**。33 号 key 700 的 General 版（kernel_layer_norm.h:25-74）用 TileCopy→SubBlock→Block 六策略拼 kernel，`if constexpr(!is_same_v<SubBlock, SubBlockEmpty>)` 编译期裁剪；Arguments 结构体 + `ToUnderlyingArguments` + `kernel()` 仿函数——比宏+模板整数参数可读一个量级。

**7. tiling 模板注册表（33 号独有）**：`REGISTER_OPS_TILING_TEMPLATE(LayerNormV4, XxxTiling, 优先级)` + `TilingRegistry::DoTilingImpl`（layer_norm_v4_tiling.cpp:22-25），每个模板实现 IsCapable/DoOpTiling/DoLibApiTiling/PostTiling/GetTilingKey 五接口；Welford 模板（welford_tiling.cpp）虽 IsCapable=false 也完整示范了**用 GetWelfordUpdateMaxMinTmpSize 等高阶 API 查询 temp buffer 再试探 tileLength**（:103-131）的写法。

**8. RoPE 三代实现演进路线完整可抄**：51 号 rotate_half（sin 取负就地翻转，rotate_half.h:112）→ interleaved（Gather 奇偶互换 + 0x5555 掩码乘 −1，common.h:110-133）→ 旋转矩阵模式（AIC Matmul + MIX_AIC_1_2 动态部署，rotary_position_embedding.cpp:138-165）；47 号又给出第 4 代 split-half Copy stride 版（qkv_rms_norm_rope_cache.h Rope 函数，无 Gather 无索引表）。**interleaved 的倍增索引表生成**（SetGatherSrcOffset：前 8 手写 i^1 + while 倍增 Adds，common.h:87-107）是通用工具。

**9. 量化 cast 链标准化**。fp32→int8 没有直达指令，49/03/02 全部用同一条四段链：`CAST_RINT→int32`、`SetDeqScale(1.0)`、`int32→half(CAST_NONE)`、`half→int8(CAST_TRUNC)`（49 base.h:256-265）。02 号还示范 int4 输出的 GM 偏移 /2 与 quantMaxVal 按 T_Y 选 127/7。

**10. 动态量化的 scale 语义统一**。02 号 ScaleTensor（normal_kernel.h:338-358）：Abs→ReduceMaxInplace→`scale=quantMaxVal/max`→**outScale 存 1/scale**→`Muls(src, scaleTemp)` 原地缩放——"输出存乘法因子"让推理侧反量化也是乘法；40 号 post 的 Quant（msd_post.h:55-105）同款 `quantScale=max/127` 后存 scale、乘 1/scale。

**11. cast-once 纪律（05 号）**：权重/初始态搬进 UB 原始槽后一次 cast 进 fp32 槽，后续所有 token 卷积复用 fp32 版（causal_conv1d.h:280-336）；写出时才 CAST_RINT 回 T——**fp16 卷积的精度和性能同时拿**，与 13 号反向"fp32 累加器"（mhc_expand.cpp:85-90）同哲学。

**12. 环形缓冲 + per-slot 事件数组**。05 号 RunSeq：SlotCurr/SlotPrefetch 双槽轮转，`inputMte2ToVEvent_[slot]` 每槽独立事件（causal_conv1d.h:416-421），"V 用完槽才放行 MTE2 覆写"；55 号手写 SPSC 信号量类（in_empty_Beta.setall/wait/set/release）把跨核同步语义对象化。

**13. 跨核协作范式**：50 号确定性 dgamma 的"写 workspace→SyncAll→静态 taskId 重分配重归约"三段（rms_norm_grad_common.h:213-325）；46 号 gather K 的 GM→UB→GM 三事件防覆写链（nsa_selected_attention.h SelectAndGatherK）；40 号三阶段跨轮错位流水（pre(n+1)/mid(n)/post(n−1) 并行 + AIV pipe->Reset，msd_pipeline.h:93-141）。

**14. Brcb 广播当标配**：40 号 post Quant 前的 `Brcb(outLocal, scaleOut, blockCount, {1,8})` 把每行 1 个 scale 摊成 8 个（23 号 DynamicQuant 同款，dequant_swiglu_quant.h:692-694）；14 号 Brcb + dstRepStride=8 跨窗重放。**Brcb 是"标量→32B 块广播"的标准答案**。

**15. 高阶 API 组合拳**：23 号 SwiGLU<float,false> 一行门控 + SelectWithBytesMask + Gather 索引表；52 号整案就是 SoftMax+SelectWithBytesMask 组装示范（含 32K/64K sharedBuffer 两档，scaled_masked_softmax_v2.h:41-44）；31 号 BroadCast<float,DIM_NUM,DIM_D> 二维广播（50 号 ComputeSmallD 同款）。**能用高阶 API 就不手写 repeat 参数**是 23/52 两案的主旋律。

**16. 注释即文档**。14 号头部 70 行优化日志（gap 单位三轮试错、SyncAll 死锁条件、26x 收益量化）；40 号 InitBuffer 每行尾注释算 KB（47 号同款）；09 号无锁论证注释（"only this core writes either side of it"）——**把结论和依据写进代码，而不是写进 doc**。

---

## 三、不容易想到的（需要注意）

**1. DataCopy 的 stride 语义两侧不同**。14 号用三轮失败实测钉死：**GM 侧 gap 以字节计，UB 侧 gap 以 32B 块计且 blockLen 已计入**（mhc_sinkhorn.cpp:15-26）。06/07/09 的 dstStride 全按字节（09 号 vllm_mhc_expand.cpp:78 注释"dstStride is measured in bytes for GM, not in 32-byte UB blocks"），而 51 号 BroadCastTriToBsnd 的 srcStride/dstStride 全按块（common.h:23-27 `headDimAlign*sizeof(T)/BLOCK_SIZE`）。**GM→UB 与 UB→GM、GM 侧与 UB 侧各有一套单位**，跨侧移植必错。

**2. Gather 的索引表元素是按源 dtype 字节数放大后的地址偏移**。51 号 SetGatherSrcOffset 最后 `Muls(gatherOffset, ..., srcSizeof)`（common.h:106-107）——索引表存的是字节偏移不是元素序号；23 号 SwiGluGate 的两条 Gather 只差 base 偏移 0/4B（dequant_swiglu_quant.h:613-616）就是利用这一点"一张表两用"。

**3. counter 掩码模式可当"跨行 Copy"用**。23 号 `SetMaskCount()+SetVectorMask<float,COUNTER>(UbFactorDimy)` 后 `Copy(dst, x[actOffset], MASK_PLACEHOLDER, proDimsx, {…, srcStride=UbFactorDimy/BLOCK_ELEM*SWI_FACTOR})`（:417-427）——按元素计数而非 per-repeat mask，把 interleaved 布局抽列成两块；40 号 SmoothScale 广播同款。NORMAL/COUNTER 横切时要 ResetMask（14 号 ReduceSum_AR 里反复横切，:283-306）。

**4. WholeReduce 系列的 ORDER_ONLY_VALUE**。23 号 `WholeReduceMax(..., ReduceOrder::ORDER_ONLY_VALUE)`（:682-686）跳过索引部分直接拿值——不知道这个参数就会拿到 8 字节 (value,idx) 对然后取错位。

**5. acc_val/GetAccVal 直读累加器**。01 号 `ReduceSum(src,src,src)→GetAccVal<float>()`（base.h:63-74）；33 号 SingleRead `acc_val=GetAccVal(); value=*reinterpret_cast<float*>(&acc_val)`（single_read.h:163-171）；50 号 V2 同款——**省掉 V_S 到 UB 再 GetValue 的一整段往返**，但仅 AIV 有效（50 号有 g_coreType==AIV 守卫）。

**6. SetEvtFlag 简化版事件 API**。33 号 align 版 `SetEvtFlag<HardEvent::V_S>()` 自动 FetchEventID（layer_norm_v4_align.h:172-174）——比 GetTPipePtr 写法短一半，但语义是"最近一次 Fetch"共享，混用多事件时要小心。

**7. 标量同步可以藏在 cast 的时间窗里**。50 号 Compute：rstd 的 SetFlag(V_S) 在 x 的 Cast 之前、WaitFlag 在 Cast 之后（split_n_high_precision.h:337-345 一带）——**用 MTE2/V 的自然间隙吸收 V_S 停顿**。

**8. 尾块 <32B 的 GM 写出没有指令可走**。50 号 DataCopyCustom：尾段退回 `SetValue` 逐元素标量写 + `DataCacheCleanAndInvalid<ENTIRE_DATA_CACHE>` + MTE3_S/S_MTE3 双同步（rms_norm_grad_common.h:177-192）——**标量直写 GM 后必须清整条 cache 行**，否则 MTE3 脏读。

**9. SyncAll 不是随便能调的**。14 号实测结论："SyncAll 会在 batch 不是 coreNum 倍数时死锁"（mhc_sinkhorn.cpp:68）——跨核 barrier 要求所有核都进同一调用点；05 号只在 `hasInitStateWorkspace` 且 owner 块快的场景才 SyncAll（fn_tasks.h:247-249），46 号靠软流水跨迭代 Wait 而非 barrier。

**10. 多核并发读写 GM 状态的竞态要靠快照**。05 号 PrefetchInitStatesToWorkspace：把 convStates 初始态先搬进 workspace 快照再 SyncAll（fn_tasks.h:210-236）——因为 token tile 更新 GM 态与另一个核读历史态会撞；53 号基线没有这层（读态时序靠分块约束）。

**11. int4 的 GM 偏移要 /2**。02 号 InitOutGlobalTensors：`if constexpr (IsSameType<T_Y,int4b_t>) yBufferSize = yBufferSize/2`（base.h:81-84）；40 号 Quant 的 dstTempOffset=preOffset/BISECT——**半字节打包让"元素偏移"≠"字节偏移"**。

**12. bf16 的 scale 乘法必须过 fp32 域**。52 号 Compute：bf16 分支先 `Cast(fp32)→Muls(fp32)→SelectWithBytesMask(fp32)`（:196-200），half 分支才能在 half 域直接乘——bf16 只有 8 位尾数，half 域乘 scale 丢精度。

**13. 无效 mask 值用 −10000 而不是 −inf**。52 号 MASK_VAL=-10000.0f（scaled_masked_softmax_v2.h:10）——softmax 前减行 max 后 −10000−max 不会溢出，而 −inf 会让 0*inf=NaN；14 号 NEG_PAD=-1e30f 同思路（注释"far enough from fp32 limit that (sentinel−rowmax) cannot overflow"）。

**14. MergeN 的 260B/行经验常数**。49 号 `rowFactor=ubSize/(numColAlign*16+260)`（rms_norm_tiling.cpp:432）——每行固定开销 260B 是实测（x/y/sqx/rstd/tmp 六槽+对齐损失），抄公式可以、换 SoC 要重测。

**15. LayerNorm 的 Welford 模板没有启用但有完整示范**。33 号 welford_tiling.cpp IsCapable() 恒 false（:27-30）——官方留了实现但没打开，说明**数值更稳的 Welford 在这套 UB 预算下性价比不够**；做超长 D 的 LN 时值得重新评估。

**16. AIC/AIV 编号折算**。51 号 `if ASCEND_IS_AIV coreIdx /= GetTaskRation()`（rotate_matrix.h:255-257）；07 号 `aivCoreId=(GetBlockIdx()/subBlockNum)*subBlockNum+GetSubBlockIdx()`（:22-24）——MIX_AIC_1_2 下 GetBlockIdx 报告的是总 worker 号，两种折算方式对应"分段连续"与"组内交错"两种任务划分。

**17. 32B 对齐行数不足时用 GatherMask 压缩**。21 号 CopyInOffset：groupKernelSize%blockNum!=0 时三连 `GatherMask(tensor, tensor, ALL_PATTERN, true, size, {1, rows, ceilSize/blockNum, 0}, rsvdCnt)`（:110-123）——把非对齐采样段压缩进 block 边界，而不是逐行搬。

**18. outQueue 空闲时当 scratch**。31 号 AccumulateXandX2MultipleLoop 用 outQueueSilu.AllocTensor 做 x² 累加临时区（group_norm_silu_b32.h:261,283）；05 号 doDeter 用 inQueX/inQueDY 的槽做 workspace 收集缓冲（split_n_high_precision.h:196-201）——**队列槽位复用省 TBuf，但必须保证生命周期不重叠**。

**19. ArithProgression 一条指令生成 Gather 索引表**。23 号 `ArithProgression(xOffsetI32, 0, 8, len)`（:610-613）——比循环 SetValue 生成 0,8,16,... 快一个量级。

**20. DataCopy 自体折叠归约**。55 号 ReduceSum_AR_64x128_ReuseSource 第二段：`DataCopy(tmp, tmp, {blockCount=64, blockLen=8, srcStride=8, dstStride=0})`（:289-293）——**用 DMA 把 64 行×64 列压成 64 行×8 列**，比向量指令折叠省 V 管道占用；前提是行宽恰为 64（注释明示仅 curSingleV==64 && alignK_==128）。

---

## 四、容易想错的（要避免——两类反面分开）

### 4.1 官方自己踩过/明说要绕的坑

**1. AddLayerNorm 切片版每列块都做一次 V_S→GetValue 标量往返**（01 号 add_layer_norm_kernel.h:353-357, 373-380）——两遍列循环里每块各一次标量同步，numCol 切块多时性能塌方；官方后来在 NormalSpecialReduce（key 70/80）里专门修这个（host :565-578 有 firstDimPerTime 压 255 的补丁）。**多块累加应学 50 号把 sum 攒进向量槽最后一次性 reduce**。

**2. WholeReduceSum 的 repeat 上限 255**。49 号 whole_reduce_sum.h:161-164 `repeat_time = calc_row_num / MAX_REAPEAT` 显式分段；reduce_common.h:59-77 repeat/255 外层再分段——**忘了 255 上限在大 batch 直接错值**；同样 `SetVectorMask` 掩码尾段用 0x55 部分掩码时 repeat 语义会变（51 号 InterleavedInversion 尾段 `{1,1,1,1}` 而非 `{1,1,8,8}`）。

**3. MergeN 模板不支持非 v220**。49 号 rms_norm_merge_n.h:130 CopyIn 注释"only support v220"——DataCopyPad 多 blockCount 路径依赖 220 特性，低代 SoC 用 MergeN 选型会编不过或错位；tiling 里 isSoc910B 守卫（:192）必须保留。

**4. bf16 输出的 cast 用 CAST_RINT 而 half 用 CAST_NONE**。49 号 ComputeMulGammaCast :162-166、03 号 :164/323-327、50 号 :359-367 全是这个约定——**bf16 用 CAST_NONE 会截断出系统性偏差**；反过来 int8 收口必须 CAST_TRUNC（52 号 02 号 cast 链），用 CAST_RINT 会越界饱和成 ±127。

**5. x1+x2 类型混合时不能在 fp32 域加完就完事**。03 号 bf16+hasBeta 特例（add_rms_norm_quant.h:172-175）：fp32 加和 cast 回 bf16 再 cast 回 fp32——**直接用 fp32 加和结果会让 x 输出与 norm 计算用不同精度，输出对不上**。

**6. SelectWithBytesMask 的 shapeInfo 三个轴不能省**。52 号 Compute 里必须手动 `SetSize` 三个 tensor（:189-193）再填 firstAxis/srcLastAxis/maskLastAxis——**直接传会按 UB 分配大小算，pad 行为错**；mask 的 alignedMaskWidth 与 x 的 padLineNum 不相等时更容易想成"相等"。

**7. ReduceMax 的行内两段 Max 顺序**。23 号 ComputeReduceMax（:568-595）：必须**先尾段并进头段（remain>0 时第一条 Max），再头段间折叠（vectorCycles>1）**——顺序反了尾段就丢了；且 dstRepStride=0 让结果留在原位（in-place 语义）。

**8. gather 的 UB 侧 stride 单位**（14 号三轮实测）：UB 侧 gap 是 32B 块数且 blockLen 已含在 pitch 内，**用字节会静默错位而非报错**（n=4 偏差 0.25→0.125 的中间态说明单侧错时症状会"好一点"）。

**9. 动态量化 smooth scale 用错槽位**。02 号 doQuant1withFlag 把 smooth1 cast 到 `yLocalFp32[(nums-1)*numLastDimAligned]`（:239-243）——**借用本批最后一行之后的 UB 空间**，如果 nums==rowFactor（满批）时这块空间就是越界写；官方靠 yBufFp32 预留一份来兜底，抄代码时 buffer 大小要跟着 nums+1 算。

**10. AscendCUtils::SetMask 后必须配 WholeReduceSum 的 isSetMad 还是 false**。49/03 的 ReduceSumFP32 都写 `WholeReduceSum<float, false>`（第 4 参 MASK_PLACEHOLDER 前的 bool）——**true/false 语义（是否重设 mask）弄反会覆盖刚 SetMask 的 64 掩码**。

**11. groupListType 0/1 语义**（40 号 pipeline.h:145-153）：0=cumsum 前缀数组（M 取末值）、1=逐组长度（M 逐组累加）——**搞反会把 workspace 切成错误轮数**，且 UpdateWorkSpaceSplitConfig 里两种 type 的边界扫描路径完全不同（:184-210）。

**12. PA cache 的 index 可能是负数**。47 号 ScatterUpdateNZWithQuant `if (pageOffset >= 0)`（:135 一带）——**padding 页的 index=-1 必须跳过**，不判会写飞；pageId/tokenOffset 用整除/取模拆分时 blockSize 必须整除 32（host :160 校验）。

**13. 双缓冲事件是 per-slot 而不是全局一对**。05 号 `inputMte2ToVEvent_[slot]`（causal_conv1d.h:416-421）——**用单一 EVENT_ID0 管两个槽会出现"MTE2 写槽 1 被 V 的槽 0 等待卡住"**（06 号单缓冲才用全局 EVENT_ID0/1）。

**14. SyncAll 死锁条件**（14 号 :68 实测）："batch 不是 coreNum 倍数时死锁"——**条件分派后有核早退（return）就不能再 SyncAll**；05 号把 SyncAll 放在早退判断之前（fn_tasks.h:247-249）是对的。

**15. 跨 stage 的 TPipe 生命周期**。40 号循环里 AIV `pipe->Reset()`（:110,118,127）——**不 Reset 队列会在三轮错位间积累 EnQue 未消费的 tensor 报 UB 超限**；但 Reset 必须只在 AIV（AIC 的 mm 状态不能清）。

### 4.2 我方容易想错、官方代码已给出反例的

**1. "Norm 就该按行并行"**——49 号四模板证明：行宽 ≤2000 走 MergeN 多行一批（行并行+行内向量）；行宽大走 SplitD 按列切块（rms_norm_tiling.cpp:412-427 的 ubFactor 收缩循环把尾块余数压到 0 或 ≥16）；**固定按行切会在大 numCol 时 UB 爆**。

**2. "方差要两遍扫描"**——31 号 GroupNorm 用 E[x²]−mean² 单遍（group_norm_silu_b32.h:165-169），x 与 x² 的和一条流水里并行累加（ComputeSumX :300-310）；**只有 Welford 才严格更稳，而官方 33 号 Welford 模板根本没启用**（IsCapable false）。

**3. "fp16 算 norm 精度不够就全 fp32 搬"**——05 号 cast-once 与 01 号 IS_MIX_DTYPE 路径证明：**只在"进计算域"和"出计算域"两个点 cast**，中间全 fp32；反复 cast 回 fp16 存储再 cast 进来才是精度+性能双输。

**4. "量化 scale 存倒数方便除"**——02/40 都存正 scale、乘 1/scale（02 ScaleTensor :351 `scaleTensor.SetValue(rid, 1/scaleTemp)` 存的是倒数、量化用正的 scaleTemp 乘）——**outScale 的语义是"反量化乘数"，不是量化时的除数**，接口注释常被想反。

**5. "RoPE 奇偶互换必须 Gather"**——47 号 Rope 用 Copy stride 拆半（无 Gather）、51 号 rotate_half 用 sin 取负（连换位都不要）——**Gather 只在 interleaved 布局且无 stride 套路时才是最优**；三/四代实现要按布局选。

**6. "双线性插值边界用 if 判断"**——21 号全部用 CompareScalar 产掩码 + `Select(index, mask, index, -1.0f)` 改写（:201-218）——**分支在 255 repeat 粒度下不可向量化，Select 才是一条指令**；四角权重置 0 同理。

**7. "确定性输出=多核原子加"**——50 号明确两条路：`GetDeterministic()==1` 走 workspace 分块+SyncAll+重归约（慢但结果可复现），否则 `SetAtomicAdd` 直写（rms_norm_grad_common.h:359-383 + host :279-296）——**浮点原子加的顺序不定导致逐次跑结果不同**，训练场景要用前者。

**8. "广播就是 Brcb"**——Brcb 只能"1 元素→8/16/32B 块"；跨行/跨头广播要 51 号 BroadCastTriToBsnd 的**两级 DataCopy stride 复制**（common.h:8-47）或 33 号 Copy repeatParams{srcRepeatSize=0}（:67-84）；31/50 用 BroadCast 高阶 API——**三种广播各管一个粒度**。

**9. "softmax 前的 mask 加法可以用 Add"**——52 号用 SelectWithBytesMask 直接替换值（不是加 −inf），31 号 gate 用 Mins/Maxs clamp——**加法在 max 分支（减行 max）之后做才数值安全**；52 号先 Muls(scale) 再 Select 再 SoftMax 的顺序不能乱（scale 乘到 MASK_VAL 上会让掩码失效）。

**10. "多 kernel 拼算子必须拆两个算子"**——21 号用 workspace 当 convInputGm 中转（:59）+ host 下发两段调度；40 号用三段类+SyncAll 错位流水——**workspace 中转+单 kernel 内接力是官方常规做法**，拆算子反而多一次调度开销。

**11. "向量核的任务量=数据量/核数"**——40 号 RefreshSplitFactor `splitFactorSize=ceil(total/coreNum)*AICAIV_RATIO_2`（general.cpp:1279-1286）——**AIC:AIV=1:2 时 AIV 任务要翻倍下发**（否则 AIV 闲一半）；07 号 activeAivCoreNum=min(tokens, aivCoreNum) 再裁剪。

**12. "int8 量化前必须先除 scale"**——02 号流程是 Abs→ReduceMax→**Muls(乘 1/max)**；03 号 doScales 有 divMode 开关（Div 或 Mul）——**除法指令吞吐是乘法的几分之一，能用倒数乘就不用 Div**；但 per-channel 的 Div 是"逐元素不同 scale"时唯一选择。

**13. "tail 核拿余数行" 是唯一分法**——50 号尾核独立一套 ub_calc_tail_* 四元组（tiling.cpp:124-135）、01 号尾行单独分支（:229-243）、55 号 `coreRows=base+(idx<extra?1:0)` 的 **extra 前置分法**（:212-215）——三种尾块分法对应"尾核少算/尾行单独/尾核多算"三种场景，抄错会重叠或漏行。

**14. "counter 掩码更快所以全用 counter"**——23/40 在 Copy 广播处用 counter、在 Mul/Div 处用 NORMAL 位掩码——**counter 模式下重复参数语义不同（repeat 按 block 计）**，混用在同一条指令上会得到完全错误的访问模式；14 号归约里反复横切都要 ResetMask。

**15. "host 不用管 kernel 的 UB 明细"**——33/50/45/47 全部把每个 buffer 的明细写进 tiling 注释表格并 host 侧逐项累加校验——**kernel 想加一块 buffer 而不同步 host 预算，真机上才是 UB overflow 报错**（13 号注释"加深环要先动 host 预算"）。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 Norm 家族一张图（选型 → 实现 → 同步范式）

```
                         ┌─ numCol≤2000 且 910B ──→ MergeN（多行进UB整体reduce；host下发repeat参数）
RMSNorm(49) ── host选型 ─┼─ 混精 x16+gamma32 ──────→ SingleRow（queue按T_GAMMA开、Reinterpret双类型复用）
                         ├─ numCol>UB ───────────→ SplitD（按列切，64行/批向量rstd；尾块ubFactor收缩）
                         └─ 默认 ────────────────→ Normal（gamma常驻UB整Process；rstd攒rowFactor批写）
                            910老SoC ────────────→ WholeReduceSum 专用版（key 1110~1030）
同步范式：向量归约→V_S→标量1/sqrt→S_V→Muls归一（单行）｜ 五条向量指令批算64行rstd（SplitD）
     ｜ 全程标量往返（2x，反面）→ 官方后来加 NormalSpecialReduce 修

AddLayerNorm(01) ── key位段(形态×bias) → 单类8形态；normal行批+尾行｜slice按列切3遍(反面)｜BetterUB/SpecialReduce 修性能
AddRMSNormQuant(03) ─ <RN,A,PT>模板 bool 矩阵；可选输入条件 InitBuffer；add 三象限(half域/fp32域/gemma)
AddRMSNormDynaQuant(02) ─ 四态flag机(新/旧接口)；smooth借用批尾槽；动态scale=127/max 原地Muls；int8/int4双输出
RMSNormGrad(50) ─ SplitN(行切,原子加 dgamma｜确定性:workspace+SyncAll+64列重归约) / SplitD(列切)
                 dx=rstd*(dy*γ−mean(dy*γ·x)*x)；SmallD≤640 高阶BroadCast+ReduceSumMultiN
LayerNormV4(33) ─ 6 kernel模板(1A/1B/1C/1D/1E/1F) × host TilingTemplatesRegistry(IsCapable 链)
                 策略类General版(TileCopy/SubBlock/Block) + welford未启用模板
GroupNormSiLu(31) ─ 8模板(Small/B/G/HW1 × B16/B32)；单遍 E[x²]−mean²；scale/bias 折成 x*γ'+β'
DequantSwigluQuant(23) ─ 9位key(dtype×bias×group)；counter-Copy抽act/gate列；Gather索引表=ArithProgression*2倍增
GMM+SwigluQuant(40) ─ 三段Pre/Mid/Post 跨轮错位流水；workspace按M(mLimit)分轮 ping-pong；Brcb 摊scale
```

### 5.2 rope/杂项一张图

```
RoPE(51) ── layout 推断(BNSD/BSND/SBND/1S1D/BND/R_B1SD) → 三实现：
   rotate_half: sin 取负就翻转 (BND: cos/sin常驻+RBroadCast)
   interleaved: Gather(i^1 倍增索引表) + 0x55掩码乘-1 (fp16/bf16 必须过fp32三缓冲)
   rotate_matrix: MIX_AIC_1_2；AIC Matmul(y=x·R)写workspace按核双缓冲槽, AIV 广播cos/sin
QKV+RMSNorm+RoPE+Cache(47) ─ Q/K/V 三态分核(isK/isV成员)；Rope=Copy stride拆半(无Gather)；
   ScatterUpdateNZ: DataCopyPad dstGap=(blockSize-1)*D0 跳token槽；PA index 负值守卫
ScaledMaskedSoftmax(52) ─ mask三段拼行(MaskOffset状态机) + SelectWithBytesMask + SoftMax高阶API(32K/64K buffer)
FloydAttn(28) ─ 双KV(bmm1/bmm1k1 四Matmul对象)；extraInfo[3]三槽流水(bmm发射错2拍)；InvalidLine位图
NSA-Selected(46) ─ topk索引GM读→K三事件链(GM→UB→workspace)→V gather与bmm1重叠；64位图掩码Duplicate
NSA-Compress(45) ─ overlap深度=2*(blk+stride-1)/stride-1 闭式；VecMulBlkMat(src1 stride 0广播)；
   ReduceBlock 折半自加(维度×行数版)；CompressState 三态机
CausalConv1d(05/53) ─ ASCENDC_TPL_SEL 编译期选择表(05) vs 手写key(53)；cast-once(ring双通道T/F32同buf)；
   MulAddDst 累加卷积核；init态快照到workspace+SyncAll 防竞态
GDN(55) ─ 手写SPSC信号量；ReduceSum_AR_64x128 三段(DataAdd半区/DataCopy自体折叠/BlockReduceSum counter)
GDN-gating(07) ─ AIC DMA重排 + AIV softplus门控 同kernel无同步；倍增行复制(Adds加0)
QKV-DMA(06) ─ AIC_ONLY 纯搬运；单缓冲双事件(MTE2_MTE3/MTE3_MTE2)
mHC-Expand(09) ─ uint16位保真；Bulk路径 dstStride字节级一次DMA写m份；行界无锁论证
mHC-Expand(13) ─ 前向广播/反向m路fp32累加合批(BwdWideRows按host预算探上限)
mHC-Sinkhorn(14) ─ 8行×8f窗口布局；WholeReduce/Brcb/WinBinary {1,8}跨窗重放；gap单位双语义实测
DeformConv(21) ─ workspace中转deform→conv；四角掩码=8×CompareScalar+6×And；Select改写无效角
LoRA-BGMV(54) ─ rank∈{8,16,32,64} 四棵手工归约树；xDup 256B repeat广播；无tilingKey(宏展开dtype入口)
```

### 5.3 与我方可迁移清单（按收益排序）

**M1 归约工具箱统一**（来源 49 reduce_common + 50 V2 + 55 AR）：把我们项目里的手写折叠 reduce 收敛成 4 个函数（半区间折半自加版 / 64 列折叠版 / BlockReduceSum 版 / GetAccVal 直读版），带 count≤16320 断言。预计砍掉各算子里 200~400 行重复 reduce 代码。

**M2 cast-once 环形缓冲模式**（来源 05）：凡 fp16/bf16 输入+多 token 迭代（conv1d、gate、逐 token 归一化类）——原始 T 槽与 fp32 槽共用一块 UB（`ReinterpretCast` 后半偏移），进域 cast 一次、出域 CAST_RINT 一次。写 gate/激活类融合算子直接套。

**M3 tilingKey 位段宏 + 形态模板**（来源 01/03）：用 `((key%100)/10)` 系宏把形态/bias/量化模式编译期解码，替代我们 if-else 链；05/13/14 的 `ASCENDC_TPL_ARGS_DECL/SEL` 是新版官方写法（位宽 1/2/2），新算子直接用这套，host 只剩 `GET_TPL_TILING_KEY` 一行。

**M4 tiling 模板注册表**（来源 33）：多模板选型（按 shape/UB 能力）从 if-else 换成 `REGISTER_OPS_TILING_TEMPLATE` + IsCapable 链；IsCapable=false 的实验模板照 33 号 welford 留库不删。

**M5 Brcb/counter-Copy/ArithProgression 三件套**（来源 23/40/51）：per-token scale 摊行用 Brcb+counter-Copy 两步；Gather 索引表用 ArithProgression+倍增 Adds 生成。23 号 SwiGLU<float,false> 一行门控直接替换我们手写 exp/div 序列。

**M6 确定性/非确定性双路**（来源 50）：训练算子加 `GetDeterministic()` 分支——非确定性 SetAtomicAdd 直写，确定性 workspace 分块+SyncAll+taskId 静态重归约；workspace 按确定性 flag 双尺寸预留（50 host :296-301 公式）。

**M7 动态量化标准序列**（来源 02/40/23）：Abs→ReduceMaxInplace→V_S→scale=max/127→存 outScale、乘 1/scale→四段 cast 链出 int8；int4 输出 GM 偏移 /2。把 02 号 ScaleTensor 函数原样移植。

**M8 事件同步压缩工具**（来源 47 comm.h）：`SetWaitFlag<HardEvent>` 模板 + `Sync<HardEvent>` 模板（09 号）收进公共头，全项目替换 4 行式 SetFlag/WaitFlag/FetchEventID。

**M9 gap 单位注释表**（来源 14）：在我们项目公共头写死一张表——GM 侧 stride=字节；UB 侧 stride=32B 块（blockLen 已计入 pitch，值=pitch/32−1）；MTE2/MTE3 方向各自独立。杜绝 14 号式的三轮试错。

**M10 每案例覆盖与结论记录**（来源 14 头注释 + 47 InitBuffer 行尾 KB）：把 UB 预算、实验数据、失败尝试写进代码注释而非文档——本次 85 号通读发现官方这批案例的"注释即实验记录"是回归最快的依据。

### 5.4 空案例与覆盖说明

- **10-community-rope-rowgroup-a3 / 12-contest-batchmatmul-maxsum-a3 / 15-contest-quantmatmul-relu-quant-a3**：目录存在但 code 目录 0 个源文件（空案例），跳过——rope-rowgroup 若后续补充，可对照 51 号 interleaved 族与 47 号 Rope。
- **md5 聚类**：05 与 53 kernel 主体同源（05 加 ASCENDC_TPL_SEL 与 init 态快照）；33/49/50/01/02/03 的 common/inc 与 reduce_common.h 跨案例全同/近同，只精读一处。
- **覆盖比例（精读行数为逐行或核心逐行；全文=全案逐行）**：

| 案例 | 案例总行 | 精读 | 覆盖 |
|---|---|---|---|
| 49-rmsnorm | ~2,600 | ~1,900 | 73%（kernel 7 文件全读+host 659 全读） |
| 33-layernorm | ~4,500 | ~1,600 | 36%（kernel 主链 6 文件+host tiling 4 个） |
| 01-add-layernorm | ~3,900 | ~1,100 | 28%（入口/base/normal 主段+host key） |
| 03-add-rmsnorm-quant | ~2,900 | ~1,300 | 45%（kernel 主体全读+host key） |
| 02-add-rmsnorm-dynamic-quant | ~2,600 | ~1,200 | 46%（base/normal 全读+host/检查头） |
| 50-rmsnorm-grad | ~4,400 | ~1,400 | 32%（common 全读+split_n 主体+host） |
| 23-dequant-swiglu-quant | ~3,300 | ~1,300 | 39%（kernel 主类全读+host 常量/key） |
| 31-groupnorm-silu | ~3,900 | ~1,100 | 28%（B32 主模板+host 选型） |
| 51-rope | ~5,300 | ~1,400 | 26%（入口+rotate_half+interleaved+matrix 主段） |
| 47-qkv-rmsnorm-rope-cache | ~1,900 | ~800 | 42%（主 kernel 关键函数全读+host） |
| 52-scaled-masked-softmax | ~630 | ~630 | 100% 全文 |
| 28-fused-floyd-attention | ~4,100 | ~1,300 | 32%（入口+Process 三槽流水+bmm1k1+host） |
| 21-deformable-conv2d | ~1,470 | ~900 | 61%（base.cpp 主体全读） |
| 05-causal-conv1d | ~2,100 | ~1,600 | 76% |
| 53-sgl-causal-conv1d | ~1,800 | ~600 | 33%（与 05 同源，只读差异） |
| 55-recurrent-gdn | ~1,170 | ~1,170 | 100% 全文 |
| 46-nsa-selected-attention | ~1,930 | ~1,100 | 57% |
| 45-nsa-compress | ~1,630 | ~900 | 55% |
| 54-sgl-lora-cube-vector | ~640 | ~640 | 100% 全文 |
| 40-moe-gmm-swiglu-quant | ~6,970 | ~1,400 | 20%（三段类+key+Swiglu/Quant 函数） |
| 07-gdn-gating-fusion | ~660 | ~660 | 100% 全文 |
| 06-gdn-qkv-dma | ~370 | ~370 | 100% 全文 |
| 09-mhc-expand | ~610 | ~610 | 100% 全文 |
| 13-contest-mhc-expand | ~770 | ~770 | 100% 全文 |
| 14-contest-mhc-sinkhorn | ~510 | ~510 | 100% 全文 |
| 10/12/15（空） | 0 | 0 | 跳过注明 |

**实读合计约 24,300 行 / 案例库总量 ~77,000 行 ≈ 32%**（小案例全文、大案例核心逐行，其余为同源副本/公共头/docs 不复读）。

