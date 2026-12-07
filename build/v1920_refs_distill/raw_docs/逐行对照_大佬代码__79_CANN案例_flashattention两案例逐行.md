# 79 号：CANN 官方案例库 FlashAttention 两案例逐行对照（26 反向 grad / 27 正向 score）

> 对象：`官方参考/_cann_cases_ref/26-flash-attention-grad`（49,301 行）与 `27-flash-attention-score`（24,667 行）。
> 性质：CANN 官方最优实现（非竞赛提交），Ascend 950（arch32）+ Atlas A2 双架构。
> 阅读方式：md5 聚类确认两案例 `common/include/kernel/{pse.h, dropmask.h, util.h}` 三件公共头 md5 完全一致（pse=3a1a0fd3…, dropmask=0c120ee3…, util=e8d616b8…），只读一份；源文件 CRLF 行尾且注释含 UTF-8 NBSP（od 实测 `302 240`）。单次 Read≤900 行分层读：两案例入口 cpp 全文、27 主 kernel s1s2_bn2gs1.h 全文（2545 行）、26 入口全文 + sameAB 主 kernel 关键函数段 + sfmg 全文、27 host tiling 基类与基本块求解段、两份设计文档。**实际逐行读约 8,300 行 / 代码约 59,000 行，覆盖比例约 14%（核心文件 27 侧 100% 入口+主 kernel+common+pse，26 侧 100% 入口+sfmg、sameAB 约 40% 关键函数），未读部分如实标注（26 的 s1s2_bn2 / ngs1s2_bn / bngs1s2_b / basic / det 五个平行模板与 5025 行 grad_tiling.h 仅目录级归类）**。

---

## 一、实现方式

### 1.1 案例 27：FlashAttentionScore（FA 正向 score）

**总体架构（带行号架构图）**

```
flash_attention_score.cpp:379   KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)  ← AIC:AIV = 1:2 固定核比
flash_attention_score.cpp:380-383  template<uint8_t KernelTypeKey, UB0, UB1, Block, …, dTemplateSize>  ← 20 个模板参数全由 tiling key 编译期特化
├─ :397-415   KernelTypeKey==1 → FlashAttentionScoreEmptyTensor（空 tensor 直通，按 dtype 3 分支）
├─ :418-451   UB0==3&&UB1==9&&Block==9&&Layout==4 → TND sameAB 模板（FlashAttentionVarLenScoreSameAB）
├─ :454-469   UB0==3&&UB1==4&&Block==9&&Layout==4 → TND 模板（FlashAttentionVarLenScore，needL1Carry 分支 :353-357）
├─ :472-503   sameAB 模板（FlashAttentionScoreS1s2Bn2gs1SameAB，MatmulPolicy==1 时走 UNSPLITK+TSCM :476-478）
├─ :506-539   s1s2 模板（FlashAttentionScoreS1s2Bn2gs1 泛化模板，Bmm1Format ND/NZ 两分支）
├─ :542-623   S1 模板（FlashAttentionScoreS1Bn2gs1，Bmm2Source>0 时输出 TPosition::TSCM :549）
└─ :626-680   B 模板（FlashAttentionScoreBn2gs1s2B，多核切 B，BSNGD/SBNGD/BNGS1S2 三 layout）

入口宏内的两个通用前置（:151-377 VECTOR 实现）:
  :164-168  needDropMaskOp → 先跑 FlashAttentionScoreDropMaskAdapter 单独 pass，然后 tPipe.Reset() 重开主算子
  :126/153-158  COPY_TILING_DATA → GET_TILING_DATA_MEMBER 只取 bmm1/bmm2 两块 TCubeTiling（AIC 侧省 scalar 带宽）
```

**主 kernel `flash_attention_score_s1s2_bn2gs1.h`（2545 行，逐段）：**

```
:29-63    struct SplitExtraInfo —— 单个任务的全部上下文（s2Start/End/LoopCount、boIdx/n2oIdx/goIdx/s1oIdx、
          taskIdMod2、s1RealSize/s2RealSize/s2AlignedSize、vec1/vec2 S1BaseSize、softmaxMaxOffset），
          配合 :785 extraInfo[3] 构成三缓冲流水
:65-78    GetMmCfg(enableL1Reuse)：enableL1Reuse → CFG_IBSHARE_EXCEED，否则 CFG_EXCEED；编译期常量传给 Matmul
:98-119   Matmul 声明：bmm1(ND in, ND out)+bmm1Nz(NZ out)+bmm2；:108-118 用 AscendC::Conditional 在
          "T≠INPUT_T 且 LAYOUT_TND" 时把 bmm2 换成 NZ 版（反向依赖 NZ 结果直接进 Cube）
:121-176  保护方法声明区（IterateBmm1/SetExtraInfo/ProcessVec1/SoftMaxCompute/…）
:208-219  TBuf 资源：maskTBufPing/Pong、pseTBuf、stage1PingBuf/stage1PongBuf、stage2TBuf、
          softmaxSumBuf[2]、softmaxExpBuf[2]、softmaxMaxBuf、commonTBuf、softmaxTempBuf
:221-226  GlobalTensor 数组形态：mm1Res[2]/mm2Res[2]/vec2Res[2]/stage1Res[2] —— 全部 GM 双缓冲
:378-382  InitInput: if ASCEND_IS_AIV blockIdx=GetBlockIdx() else blockIdx=GetBlockIdx()*2
          （AIC 与 AIV 共用一套编号，cube 核乘 2 对齐到自己的两个 vector 核）
:415-437  workspace 总布局计算：mm1ResultSize=s1Base*s2Base；mmNRatioOffset=CeilDiv(mm1*nRatio,128)*128*sizeof(T)
          （:416，nRatio 份拼接后 128 对齐）；NZ 格式/FP32 输入各加 1~2 份偏移（:424-435）
:444-467  逐核切 workspace：每核 totalOffset，内部依次 mm1Res[2]→stage1Res[2]→mm2Res[2]→vec2Res[2]→pseAlibi
:468-471  half 时 negativeIntScalar 换 FP16 最小值（common.h:59 =0xFBFF）
:499-528  InitBuffer 定尺寸：stage1Size=8*1024、stage1AttenSize=9*1024、stage1PongSize=35*1024(NZ 场景)、
          stage2Size=64*128、maskTBufPongSize=16*1024；softmax 侧 5 个 buffer 均为 s1BaseSize*4*softmaxReduceSize
:521-523  softmaxReduceSize==1（m,1 布局）时额外 softmaxTempBuf=s1Base*32
:531-645  ComputeConstexpr：预乘轴积 s1D/gS1D/n2GS1S2/… 约 40 个（省核内乘法）；:586-617 三种 layout 分别定
          mm1Ka1/mm1Kb1/mm2Kb 步长；:623-644 填 pseInfo/dropMaskInfo
:648-694  GetS1LoopRange：TND 用 tiling 预算好的 sparseStartIdx[blockIdx] 分段（负载均衡在 host 算好）；
          enableL1Reuse 时 AIV0/AIV1 交替——0 核取 [bIdx, bIdx+2)、1 核取 [bIdx-1, bIdx+1)（:666-682）
:696-765  GetS2LoopRange：CAUSAL→s2EndIdx=min((s1oIdx+1)*s1Base,s2)（:704-705）；
          BAND→s2Start=max(s1o*s1Base-s1SparseValidSize,0)（:713-716）；
          PREFIX→s2End=max(s1Base*(s1o+1)-s1+s2, prefixN[boIdx])（:727-729）；
          :743-748 L1Reuse 配对时若本核 s2 循环数≠配对核，直接把 s2EndIdx 拉齐到 nextS2EndIdx（多算换配对）；
          :749-754 BAND 整行无效时兜底"至少算一个基本块"（s2EndIdx=128）
:767-968  Process 主循环：
          :785  SplitExtraInfo extraInfo[3] —— 三缓冲
          :787  event MTE3_MTE2 提前取好
          :789-900  enableL1Reuse 分支：bngIdx 外循环+needFakePair（:809-811 奇数尾块 realS1EndIdx++ 补空循环保 AIV0/AIV1 配对）
          :902-967  普通分支：multiCoreInnerLimit += 2（:905）尾刷两拍；
          每拍内（:926-965）固定序：
            WaitBmm1Result(extraInfo[(taskId+2)%3])   ← 等 2 拍前的 bmm1
            SetExtraInfo+IterateBmm1(taskId%3)        ← 发当前 bmm1（Cube）
            ProcessVec1((taskId+2)%3)+SetFlag MTE3_MTE2 ← 处理 2 拍前的 softmax（Vector）
            WaitBmm2Result()                          ← 等 1 拍前的 bmm2
            WaitFlag+IterateBmm2((taskId+2)%3)        ← 发 2 拍前的 bmm2（P@V）
            ProcessVec2((taskId+1)%3)                 ← 处理 1 拍前的累加输出
          → Cube 与 Vector 各错开 2 拍，同一条流水内 bmm1/vec1/bmm2/vec2 四级并行
:986-994  ComputeAxisIdx：boIdx=idx/n2GS1o、n2oIdx=idx%…/gS1o、goIdx、s1oIdx——一维任务号还原多维轴
:1000-1011  WaitBmm1Result = bmm1.WaitIterateAll()+bmm1.End()
:1043     s1RealSize=Min(s1BaseSize, s1Size - s1oIdx*s1BaseSize)
:1054-1077  ComputeBmm1Tail：s2 尾块 s2RealSize+Align 对齐尺寸；:1064 vec1S1BaseSize=Min(1024/s2AlignedSize*8, s1RealSize)
          （8KB UB 基本块反推 S1 切片）；:1067-1071 vec2S1BaseSize=1024/dSizeAlign16*8（仅 d>64 时启用分片）；
          :1072-1076 NZ 格式 s2RealSize%64!=0 时 needNz2Nd=1（尾部走 NZ→ND 转置）
:1085-1107  IterateBmm1：SetOrgShape(s1Real,mm1Kb,mm1Ka1,mm1Kb1,s2Real)→SetTensorA/B→IterateAll<false>(mm1Res[taskIdMod2])
:1117-1219  Bmm1SetTensorA/B：四种 layout 各自 b/n2/g/s1/s2 偏移公式，:1217 SetTensorB(keyGm[kCoreOffset], true) 转置，
          :1218 SetTail(s1Real,s2Real,dSize) 尾块裁剪
:1251-1517  ProcessVec1（softmax 主链）：
          :1281-1284  realSplitN 循环，尾片 vec1S1RealSize=剩余
          :1301  GetBmm1Result：GM→UB（DataCopy2D 或 DataCopyPad）
          :1310  Muls(stage1PingTensor, actualUseTensor, scale) —— 先乘 scale
          :1336-1354  pseType==INNER 时 PseSlopeCopyIn/PseCompute（pse.h 核内生成 alibi）
          :1356-1360  pseType==OUTER_ADD_MUL 时改为"先 add pse 再 mul scale"（两种公式序）
          :1361-1405  attenMask：SelectWithBytesMask 置 negativeFloatScalar；PREFIX 场景 :1388-1398
          把 causal 三角 mask 与 prefix 矩形 mask 用 And() 在 UB 内合并（uint16 reinterpret 折半算子数）
          :1414-1438  CopyInDropMask
          :1440  SoftMaxCompute
          :1442-1455  ComputeDropMask（softmax 之后做 dropout）
          :1465-1499  T≠INPUT_T（fp16/bf16 输入）时 Cast fp32→INPUT_T 再 DataCopy 出去；
          :1468 stage1CastTensor 取自 maskTBufPong / :1470 取自 pseTBuf —— 可选输入的 buffer 在没用时借给 cast 当临时！
          :1480  DataCopy(stage1Res[taskIdMod2][loopIdx*vec1S1BaseSize*s2AlignedSize], …) → bmm2 的 A 矩阵
          :1505-1515  ReleaseEventID 逐个归还
:1567-1673  ComputeAttenMaskOffset（压缩 mask 偏移）：LEFT_UP/RIGHT_DOWN delta=s1-s2；
          BAND :1591-1598 transPreTokens=s1-Max(s2-pre,0)，且 attenMaskOffsetPre 存成员供第二次 mask 复用；
          PREFIX :1617-1626 prefixN>… 时算矩形部分 offset
:1679-1730  GetAttenMaskComputeMode：delta 判定整块全被 mask/全不被 mask → NO_NEED_COMPUTE_MODE 整块跳过计算；
          PREFIX :1713-1725 用 intersectionX 把块三分为 CAUSAL_OR_NEXT_ONLY/PREFIX_N_COMPUTE/PREFIX_COMPUTE
:1736-1761  ComputeOffsetForNoCompress：attenMaskBN2GS1S2/BS1S2/S1S2/TT 四种真实 shape 偏移
:1767-1812  GetBmm1Result：s2 对齐时 DataCopy2D；否则 DataCopyPad，:1797-1803 rightPadding>32B 时
          rightPadding-=blockSize 且 dstStride=1（一次 Pad 跨 block 的拆分技巧）
:1818-1838  ComputeAttenMask：maskType==0 → Select(src,src,negScalar,mask)（被 mask 置 -inf），
          maskType==1 → Select(src,negScalar,src,mask)（操作数换序实现"反选"）
:1919-2101  SoftMaxCompute：
          :1937-1946  sink 支持：s2LoopCount==0 时 sumUb 置 1.0、maxUb 置 sinkGm 标量值（S_V 事件同步标量读）
          :1955-1992  首块（无历史 max/sum）：SoftmaxFlashV2<T,false,true,…>
          :1993-2026  后续块：SoftmaxFlashV2<T,true,true,…>（带历史 max/sum 更新，在线 softmax）
          :1956/1994  IsBasicBlockInSoftMax(vec1S1RealSize,s2RealSize)（common.h:143 M%8 && K%64）选 basic 分支
          :2028-2060  AA_INVALID_LINE_HIGH_PRECISION：TND 且 s2Size>1024 时 InvalidLineSplitS2Process 分块判无效行
          :2062-2100  尾块时 softmaxMax/Sum 写回 GM；softmaxReduceSize==1 时先 Brcb 展开（:2083 {1,8} 步进）
          tndSoftmaxOut==1 时按 TND 布局算 offset（:2064-2069）并用 {s1Real,1,0,n2G-1} 的 DataCopyParams 跨 n2G 写
:2116-2156  IterateBmm2：SetTensorA(stage1Res[P]) + SetTensorB(valueGm) + SetTail(s1Real,d2Size,s2Real)→IterateAll(mm2Res)
:2162-2264  ProcessVec2（输出在线累加）：
          :2175  vec2LoopLimit=CeilDiv(s1RealSize, vec2S1BaseSize)
          :2238-2244  s2LoopCount==0 → 直接拷入；否则 Bmm2ResultMul（乘 exp）+PipeBarrier+Add
          :2246-2249  末块 → Bmm2ResultDiv（除 sum）+Bmm2DataCopyOut+SoftmaxDataCopyOut
          :2253-2261  非末块 → 中间结果写 vec2Res[multiCoreInnerIdxMod2]（按轮次双缓冲）
:2266-2306  Bmm2ResultMul：BinaryRepeatParams src0BlkStride=0 实现 exp 向量按行广播乘；
          :2283-2286  注释"s1长度可能超255限制，改成双重循环"，d2Align16/repeatMaxSize 分段
:2308-2353  Bmm2ResultDiv：Div 除以 sumUb 广播（src1BlkStride=0）
:2355-2441  Bmm2DataCopyOut：Cast fp32→INPUT_T（:2367-2371）；:2381-2384 fp32 且对齐差≥32B 时 srcStride=1 跳过填充；
          :2393-2422  四种 layout 的输出偏移/dstStride；:2426-2440  dstStride>65535（uint16 上限）时退化为逐行 DataCopyPad 循环
:2443-2480  SoftmaxDataCopyOut：softmaxSum 写回，TND 时 vec2GmS1Offset 按 *8*n2G 跨头排布
:2482-2543  NdToNz：手动 vcopy 转置，:2497 注释"dstStride=vec1S1RealSize+1 防止 bank 冲突"
```

**关键公共件（common.h 295 行 / pse.h 488 行，两案例同源）：**

```
common.h:50-53   四种 MatmulConfig 常量（EXCEED/IBSHARE/MDL/DIS_UNIT_FLAG）
common.h:58-61   NEGATIVE_MIN_VAULE_FP32=0xFF7FFFFF / FP16=0xFBFF、POSITIVE_MAX 同理（位模式即标量）
common.h:143-146 IsBasicBlockInSoftMax：M%8==0 && K%64==0（SoftmaxFlashV2 basic 分支门槛）
common.h:148-171 softMaxCheckRes uint16 位图：hasInvalidLine/Update/IsIncludeInvalidLine
common.h:189-205 DataCopy2D：32B 对齐走 DataCopy+srcStride，否则 DataCopyPad+padding
common.h:207-215 ComputeOffsetForCausal：delta<=0 → Min(-delta,s1BaseSize)；else Min(delta,s2BaseSize)*attenMaskS2Size
                 —— 压缩 mask 只存 2048 行三角形，靠 delta 映射
common.h:217-228 ComputeOffsetForPrefixRectangle：2048*2048+1024/delta 偏移（矩形部分紧贴三角存储）
common.h:231-293 NzToNd：两段式——GM→UB 时 dstStride=1（块间隔防 bank 冲突，:234 注释），
                 再 vcopy 二级转置 [S2/16, S1*16+8]→[S1, S2/16,16]（:258 注释）
pse.h:34-40      PseTypeEnum：0/1=outer(add/mul 次序)，2/3=inner(核内生成 alibi mul-add/sqrt)
pse.h:142-172    BroadcastAdd：src1RepStride=0 广播；:147 注释"单步数据量须<256B 否则分段循环"
pse.h:227-272    PseAlibiComputeOffset：1024 行压缩 alibi 的 m/k 行列映射（TND 与非 TND 两套）
pse.h:274-287    NeedPseAlibiCompute：整块落在纯 mask 区则跳过（Alibi 只算下三角）
pse.h:322-365    PseSlopeCopyIn：只搬一行基序列，然后核内 Adds(posShift)→Abs→Muls(-slope)→(Sqrt)
                 —— O(S1*S2) 的 alibi 矩阵压成 O(S2) 存储+O(S1*S2) 向量指令
pse.h:466-487    PseInnerAlibiCreate：Init 阶段 CreateVecIndex 生成 [-0,-1,…,-1023] 写入每核 workspace，
                 之后所有任务直接 DataCopy 读——生成一次反复使用
```

**host tiling（flash_attention_score_tiling_general.cpp 4559 行，读基类+求解段）：**

```
:31-131   常量区：BMM_SOFTMAX_RATIO=4（:50）、UB_BASIC_LIMIT_SIZE=8*1024（:98）、
          L1REUSE 系列阈值（:101-112）、SORA_TND_CASE_T1=10000（:75）、COF[8]={256…1024}（:74）
:304-311  TilingKey 位域：splitS1/splitS2/splitD 各1bit、dtype2bit、layout2bit、sparse2bit、reserved23bit
:554-557  GetNRatio()=BMM_SOFTMAX_RATIO=4（nRatio：bmm1 单次发射 s2 方向 ×4 基本块，CV 交互摊薄）
:1814-1860  CalcS1S2BasicBlock：外层从小 s1 起步逐步加大，内层从大到小试 s2，
          :1830-1834  dropmask bug 规避：s2BasicBlock<=32 或尾块<=32 时 continue（官方自己标注 "drop mask bug workaround"）
          :1851-1858  择优：s2 相同取更大 s1，s2 变小立即 break（贪心一次通过，不全局搜索）
:1872-1884  CalcMaxS1BasicBlockSize：ub/dtype/(16*X + D*Y + (expNum+2)*alignUnit) 闭式上界
:1886-1905  CalcMaxS2BasicBlockSize：splitD==0 时 (ub - s1*(expNum+2)*32 - s1*D*Y*dtype)/(s1*X*dtype) 反解
:1907-1929  IsBasicBlockInSoftMax(host 侧)：末轴≤2048 且 %64==0，前轴乘积 %8==0
:1931-1960  SetCoreParams：:1954 s1Vec2BaseSize=8*1024*2/(alignedD*dtypeBytes) 向下取整"保证数据量不超32K"（:1953 注释）
:1978-1989  SetMultiCoreParams：totalSize=B*N2*G*S1Outer；splitFactorSize=CeilDiv(total,aivUsed)
:2002-2039  PostTiling：CalcTschBlockDim(coreNum,aicNum,aivNum)；dropMask workspace 按真实 B*S1*S2 补 512 对齐；
          pseAlibi workspace 每核一份（:2030-2032 AlignUp(S2*S1*2,512)*coreNum）
:2041-2059  SetBmm1TilingInput：CType 用 TPosition::VECCALC（bmm1 结果落 L0C 由 Vector 消费）
:2076-2086  sameAB 特化：baseK>=singleCoreK 且 depthA1==2 时 depthA1 强改 3（防 L1 覆盖冲突）；
          UNSPLITK 策略：baseK=AlignUp(d/2,16)（注释"D>128 时 L0 DB 开启受限，tiling 里切小 baseK，搬运仍不切K"）+ dbL0C=2
:2190-2200  InitSparseValidArray（prefix 场景逐 s1 块有效长度）
```

### 1.2 案例 26：FlashAttentionScoreGrad（FA 反向）

**六步计算链（docs/FAG算子设计介绍.md:7-14 原文）**：重算 p=Softmax(Mask(QKᵀ+pse)*scale) → dp=Dropout(dy·Vᵀ) → ds=p*(dp−SoftmaxGrad(dy,atten_in)) → dq=ds·key*scale → dk=dsᵀ·query*scale → dv=Dropout(p)ᵀ·dy。

```
flash_attention_score_grad.cpp:488-499  模板参数 20 个（UB0/UB1/Block/IsSameAB/DataType/Layout/Sparse/MatmulCfg/
                                        Mm12IsNZOut/Mm345IsNZOut/HasDropOut/HasPse/HasAttenMask/EnableL1Reuse/
                                        TNDS1Pingpong/S1S2DTemplate/IsDeterministic/HasRope）
:501        KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)
:508-526    空 tensor 直通（EmptyTensor）
:528-536    mm12Format/mm345Format 编译期定 ND/NZ；mock_layout：Layout 0↔2 互换（:533-536，
            BNGSD/BSNGD 内部轴序与 tiling key 轴序错位——偏移交换，模板代码不变）
:538-649    fp16 分支：UB0==4&&UB1==3&&Block==4&&IsSameAB → sameAB(:539-542)；==0 → s1s2(:543)；
            Block==1 → bn2(:546)；UB0==9&&UB1==9&&Block==1 → bn(:586)；Block==0 → b(:614)；Block==9 → basic(:645)/basic det(:642)
:651-835    bf16 分支（多出 S1TemplateType 5/4/1/3/2 → NotAligned30/Aligned32/Aligned48/NotAligned60/Aligned64 的
            额外 tiling key 映射 :751-769，注释"BSNGD bfloat16_t exists extra 5 TilingKey which should be dealed"）
:837-901    fp32 分支（只有 s1s2/bn2/bn/b 四个模板，:897-899 fp32 全部 NotAligned）

三段式主宏 INVOKE_FAG_GENERAL_S1S2_BN2GS1S2_IMPL（:59-92）：
  ① FlashAttentionScoreGradPre（:67-71）：Init→Process→SyncALLCores→pipeIn.Destroy()
     —— workspace 清零(dq/dk/dv fp32 区)+dropout mask 位图→bool 展开（pre.h:245-266 DataCopyPad 搬入/搬出）
  ② 主体 FlashAttentionScoreGradS1s2Bn2gs1s2（:73-84）：REGIST_MATMUL_OBJ(mm1,mm3,mm4 三 matmul)→Init→Process→SyncALLCores
  ③ FlashAttentionScoreGradPost（:86-91）：Muls scale（post.h:396-402 needMuls 分支）+Cast 回 INPUT_T
sameAB 变体（:209-244 INVOKE_FAG_GENERAL_S1S2_BN2GS1S2_SAMEAB_IMPL）多两个阶段：
  :218-226  if ASCEND_IS_AIV → FlashAttentionScoreGradSfmg 独立算 SoftmaxGradFront(dsink 场景)，AIC 不参与
  :155/197  op.ProcessFirstMM() 先发第一块 MM1 再 op.InitBuffer —— Cube 与 Vector 的 UB 分配解耦
  :139-146  sfmg 也只在 AIV 上跑（if ASCEND_IS_AIV）
```

**sameAB 主 kernel `flash_attention_score_grad_s1s2_bn2gs1s2_sab.h`（4310 行，关键段）：**

```
:113-285   类声明：Cube 侧手写 0 级接口（CopyGmToL1/LoadDataAToL0/Cube1Mmad/Cube1Compute :248-282），
           Vector 侧 NZCopyIn/NZ2ND/ND2NZ（:228-233）
:439-448   常量：BNGSD/SBNGD/BSNGD/TND=0-3；SYNC_MODE2=2；
           SYNC_V1_C2_FLAG[3]={4,5,6}（Vector→Cube2）、SYNC_C1_V1_FLAG[3]={1,2,3}（Cube1→Vector）、
           SYNC_C2_V1_FLAG[3]={7,8,9}（Cube2→Vector）——三组 CrossCore 标志各留 3 个槽防 ping-pong 竞争
:529-535   UB 布局图（注释即地图）：T2Begin=0 / T1Begin=33K / BoolBegin=50K / T2BlockBegin=58K /
           U8Begin=66K / DbBegin=74K；:553 TOTAL_SIZE=189*1024（UB 190K 上限下留 1K 余量）
:555-556   MMAD_BASE_SIZE=128、S_BASE_SIZE=512、S_SPLITT_SIZE=256
:574-794   Init：:604-611 AIV 时 cCubeBlockIdx=blockIdx/2、cSubIdx=blockIdx%2；AIC 时 cBlockIdx=cubeIdx*2
           （一个 cube 核的输出被自己名下两个 vector 核均分，cSubIdx 定上下半）
           :614-618 if ASCEND_IS_AIC 才 mm1/mm3/mm4.Init —— matmul 对象 AIC 独占
           :620-623 coreNum/2=cubeCoreNum、coreNum/3=vecBlockNum（按算力配比分母）
           :664-675 dropBitMode=s2%8==0；TND 时逐 batch 校验 seqS2Len%8（:671-674，一个不齐全算子退 boolMode）
           :694-695 syncGlobal=workspace 前 64K 同步区，InitOutput 清零
           :726-731 mm1/mm2 workspace 每 cube 核双缓冲（GM_DOUBLE_BUFFER=2）
           :733-740 dropWorkSpaceGm 取 mm2 地址、mulWorkSpaceGm 取 mm1 地址 —— 三类中间结果地址复用（不同阶段不同解释）
           :752-775 IS_DTM（确定性）时再挂 dq/dk/dv(+rope) DTM workspace 链式 512 对齐偏移
:797-836   InitBuffer：AIV 才 InitBuffer(unifiedBuffer,189K)；:810-823 pseShapeType 2/3/4→0、5→2、6→3 的
           编码压缩映射 + pseEncodeType==0x11 判 alibi 核内生成；:831 复用 T1Begin 16K 当 PseInnerAlibiCreate 缓冲
           :835 SyncAll()（注释"保证清零完成"）—— pre 阶段与主阶段的全局栅栏
:839-1013  InitTscmBuffer（L1 自主管理）：DTemplate==Aligned128 时 InitBuffer(queryBufL1, 512*128*2) 等
           手工管理 L1，Cube 侧不再走 matmul 高阶自动调度
:1015-1200 UpdateIndex/CalcValidBlock：核间任务分配——blockId=-1 表示本核无任务（静默跳过全部计算）
:1200-1361 CopyGmToL1/LoadDataAToL0/LoadDataBToL0/Cube1Mmad/Cube1CopyOut/Cube1Compute：
           纯 0 级 API 手写 Q@Kᵀ：GM→L1(Nd2Nz)→L0A/L0B(LoadData2d 转置/非转置两版 :319-336)→Mmad→Fixpipe 出 L0C
:1362-1688 ComputeMM1（Cube1 阶段 = dp=dy·Vᵀ + s=Q·Kᵀ 两连发）：
           :1369-1409 四 layout 偏移；:1416-1420 specify_for_v_*：d≠value_d（MLA）时 offset 与 stride 按
           value_d 重标定（offset/d*value_d）
           :1422-1434 m/n 按 128 切（MMAD_BASE_SIZE），尾块单独算
           :1440-1478 DTemplate==Aligned64 分支：手动 CopyGmToL1(dxL1Tensor)→mm1.SetTensorA/B→SetTail→
           Iterate<false>→GetTensorC(mm1WorkspaceGm[pingpongIdx*cubeBaseMN+…])（先 dy@Vᵀ 后 :1481-1517 Q@Kᵀ）
           :1518-1537 Aligned128 分支：直接调 Cube1Compute(queryGm,keyGm,mm2Wsp,d)→Cube1Compute(dxGm,valueGm,mm1Wsp,value_d)，
           外围 6 个 M_MTE1/FIX_M 事件成对 Set/Wait —— L1 自主管理版的完整同步网
           :1537-1663 Aligned192 分支：d 按 dSplitSize=d/2 循环，:1593 mm1.template Iterate<false>(atomicAddFlag)
           —— d 维分段累加进同一块 L0C（atomicAddFlag=段序!=0），:1586-1594
           :1664-1687 默认分支（高阶 API）：IterateAll<false>(mm1WorkspaceGm[pingpongIdx*cubeBaseMN]) 两次；
           :1679-1686 HAS_ROPE 时第三发 Q_Rope@K_Ropeᵀ，IterateAll<false>(…, true) 累加进 mm2 workspace
:1691-1865 DTMComputeMMDqkv（确定性版 dq/dk/dv 计算）
:1866-2429 ComputeMMDqkv（Cube2 阶段：ds·K=dq、dsᵀ·Q=dk、pᵀ·dy=dv 三连发）
:2805-3135 GetIndex/CalcDkvReduce/CalckvReduce/CalcDqReduce：多核累加规约（kv 方向跨 s2o 块的 GM 累加）
:3135-3168 ComputeVecAdd：确定性场景 SyncAll 后向量核做分段和
:3169-3183 ProcessFirstMM：只做 CalcValidBlock→AIC ComputeMM1→CrossCoreSetFlag(SYNC_C1_V1_FLAG[taskId])
           —— 先给 Vector 喂第一块，主循环再启动，消除流水冷启动
:3186-3291 Process 主循环（C/V 手写流水）：
           :3194-3196 startOffset=cBlockIdx/2*2*512（软同步 workspace 偏移）+ GroupBarrier<MTE3_MODE>
           :3201-3203 while(!CalcValidBlock) —— 核内自旋等任务号
           :3206-3209 AIV 先 CrossCoreWaitFlag(SYNC_C1_V1_FLAG[taskId%2]) 等 Cube1
           :3211-3216 AIC ComputeMM1 + SetFlag —— Cube1 发射
           :3217-3221 AIV ComputeVec(dbParam) + SetFlag(SYNC_V1_C2_FLAG) —— Vector 消费 MM1
           :3224-3238 AIC CrossCoreWaitFlag(SYNC_V1_C2_FLAG) → ComputeMMDqkv → 尾块补发 SYNC_C2_V1_FLAG(:3235-3237)
           :3249-3272 IS_DTM 分支：CrossCoreWaitFlag(SYNC_C2_V1_FLAG)→DTMComputeMMDqkv→SetFlag；
           :3265-3271 taskId>1 时 SyncAll()→ComputeVecAdd→SyncAll()（确定性两道全核栅栏）
           :3275-3277 blockStartIdx==-1 时 extraLoopNum--（排空 in-flight 的三缓冲）
:3294-3316 UpdateToken：sparse 7/8 模式 bIdx≠bandIdx 时 actualCalcS1Token=INT32_MAX+s1-s2、
           actualCalcS2Token=0-s1+s2（右下角基准换算成左上角公式）
:3340-3369 CalcAttenMaskOffsetForPrefixCompressMode：注释画出压缩 prefix mask 形状图
           （三角形=Causal 区 + 矩形=AllMask 区，s1+N<=S2 等效 RightDownCausal）
:4174-4303 ComputeVec（Vector 主阶段）：
           :4179-4190 s2VecSize 上限 VEC_S2_LEN=256；NZ 输出时 <512 特判拆两半（:4182-4189）
           :4192-4195 s2AlignFactor：有 mask/dropout 时 32B 对齐（=32），否则 16
           :4197-4199 s1VecSize=baseMN/AlignUp(s2VecSize,s2AlignFactor)，上限 128
           :4234-4252 sfmgOffset 按 TND/常规两套；:4245-4252 halfLoop=循环总量对半 → vecLoopStart/End 按
           cSubIdx 分半 —— 同一 cube 核的两个 vector 核各处理一半循环
           :4258-4283 主循环 SubGrapA(softmaxGrad+ds 计算)+SubGrapB(dp 计算) 每次循环 Alloc/Release 两个事件
           :4286-4302 sink 场景 dsinkSumLocal 经 localDsink.SetValue→DataCopyPad 写 dsinksumWorkSpaceGm
:4305-4310 SyncALLCores=SyncAll()
```

**独立子模块：**

```
vec_sfmg.h（293 行全文，VectorSoftmaxGrad —— dsink 前置）:
:101-126   buffer 预算：input 24K*2 + cast 48K*2 + out=CeilDiv(48K,dAlign)*8 + tmp=40K-out
:107-118   单核计算量 normalCoreSize=CeilDiv(t1*n1,coreNum)，单 loop nBurst=24K/4/dAlign，首尾核差值单独算
:154-202   CopyInSfmg：TND 下按 (b,n1,s) 三层"借轴"推进——当前 S 不够借 N，N 用完借 B（:183-192）
:204-291   Process：cast(dy)→cast(attenIn)→SoftmaxGradFront<float,bool(isBasicBlock)>
           （:273 basic 门槛 nBurst%8==0 && dAlign%64==0，对应 SFMG_HIGH_PERF_N/D_FACTOR 8/64 :37-38）→DataCopy 出 (s1,8) sum
           :206 PipeBarrier<PIPE_ALL>（注释"去掉 pre 和 sfmg 之间的 SyncALL，这里需要增加 pipeALL"）

flash_attention_score_grad_pre.h（829 行，结构扫描）:
:21-28     FlashAttentionScoreGradPre<T1,T2,TILING,INIT_OUTPUT,HAS_ROPE>：dq/dk/dv workspace 清零+dropout 位图展开
:245-266   DataCopyPad(drop_maskGm→inputTensor)→ComputeDropMask→DataCopyPad(maskWorkSpaceGm)
:281/561   对 SameAb / S1s2Bn2gs1s2 两套 tiling 结构各一份模板特化（代码几乎重复——官方也未消除该重复）

flash_attention_score_grad_post.h（2175 行，结构扫描）:
:396-402   needMuls 时 Muls(scale)；多 layout × ND/NZ × rope 的排列组合展开成 8+ 处重复分支
:1118+     InitIndex：TND 下 startIdx→(b,g,s) 反查
```

**与正向的关键差异表：**

| 维度 | 27 正向 score | 26 反向 grad |
|---|---|---|
| matmul 个数 | bmm1+bmm2（QKᵀ、PV） | mm1+mm2(mm3/mm4 三四个：dyVᵀ、QKᵀ 重算、dsK、dsᵀQ、pᵀdy) |
| 中间态 | P 存 GM（stage1Res），max/sum 出 GM 供反向 | 重算 P（无 GM 存储），max/sum 从正向输出读入 |
| 阶段结构 | 单 kernel 内四级流水（bmm1→vec1→bmm2→vec2） | Pre 清零 → 主体 → Post scale/cast 三 kernel 串行 + sameAB 的 SFMG 第四阶段 |
| 同步 | 单核内 event（MTE2_V/V_MTE3 等） | 加 CrossCoreSetFlag/WaitFlag 三组标志 + SyncAll 全核栅栏 |
| 确定性 | 不涉及（天然确定） | DTM 模板 + SyncAll+ComputeVecAdd 分段和 |

---

## 二、好在哪里（可学）

1. **三缓冲流水状态机**（27:s785-968）：`extraInfo[3]` + `taskId%3`，同一循环体内"发 bmm1(本拍)/处理 vec1(2拍前)/发 bmm2(2拍前)/处理 vec2(1拍前)"四件事固定排序，Cube、Vector、MTE3 三条硬件流水同时不闲。比教科书 double buffer 多一级，恰好覆盖"vec1 依赖 bmm1、bmm2 依赖 vec1、vec2 依赖 bmm2"的三级依赖链。反向 sameAB 把同样的手法升级成跨核版本（26:s3186-3291，CrossCore 标志 + taskId%2 槽位轮换）。
2. **尾刷两拍**（27:s905 `multiCoreInnerLimit += 2` 与 :823-828 的 notSecondLast/notLast）：循环故意多跑两拍空转，让流水里最后两块任务有机会被 vec1/vec2 消费掉，避免"最后一块只发了 bmm1 没人算"的尾巴。这是三缓冲流水的标配配套，很多自研实现会漏。
3. **压缩 mask 的 delta 映射**（27:s1591-1598 + common.h:207-228）：atten_mask 只存 2048×2048 三角+矩形，核内用 `delta=s1Offset-s2Offset` 一行公式定位，BAND 模式的 `attenMaskOffsetPre` 存成员变量供第二次 mask 操作复用（:1597 注释"save offset value for the 2nd mask operation"）。O(S²) 存储 → O(1) 计算。
4. **mask 全无效/全有效块跳算**（27:s1679-1730 GetAttenMaskComputeMode）：causalOrNextFactor>=0 直接 NO_NEED_COMPUTE_MODE，整块连 mask 搬入都省掉；PREFIX 再用 intersectionX 把边界块三分。因果注意力的上三角几乎一半块可以这么省。
5. **alibi 核内生成**（pse.h:322-365, 466-487）：1024 行 alibi 只存一行基序列，Init 时 `CreateVecIndex` 生成 [-0..-1023] 写入每核 workspace（生成一次全算子复用），运行时 `Adds(posShift)+Abs+Muls(-slope)+Sqrt` 四条指令在 UB 内拼出任意 (s1,s2) 块的 alibi 值。省掉 O(S1*S2) 的 pse GM 带宽。
6. **可选输入 buffer 借用**（27:s1465-1471）：没有 pse 时 pseTBuf 借给 fp32→fp16 的 Cast 临时；没有 dropout 时 maskTBufPong 借给 Cast。UB 紧张时这类"可选输入区复用"能省 16-32K。
7. **紧凑的三核分工**（26:s604-611）：`AIV: cCubeBlockIdx=blockIdx/2, cSubIdx=blockIdx%2; AIC: cBlockIdx=blockIdx*2`。一个 Cube 核的 CV 基本块输出，由它名下两个 Vector 核用 cSubIdx 各取一半（26:s4251-4252 halfLoop 对半切循环），CV 间零额外搬运。
8. **地址复用降 workspace**（26:s733-740）：dropWorkSpaceGm 与 mm2WorkspaceGm 同地址、mulWorkSpaceGm 与 mm1WorkspaceGm 同地址——dropout 展开区和 mul 区只在特定阶段存活，直接声明为 mm 区的别名。
9. **d 维分段原子累加**（26:s1586-1594）：D=192 超出 L0C 单次能力时 `Iterate<false>(atomicAddFlag)` 在同一块 L0C 上分段累加，避免 d 拆多次写 GM。配合 :1416-1420 的 `specify_for_v`（d≠value_d 时 stride 换算）支撑 MLA 的 Dq=192/Dv=128 场景。
10. **host 闭式基本块求解**（27:s1872-1905）：不用搜索遍历 UB 组合，`ub/dtype/(16*X + D*Y + (expNum+2)*alignUnit)` 一步算出 s1 上界再反解 s2，:1851-1858 只做一次贪心择优。快且可解释。
11. **workspace 分区的 512/128 双对齐纪律**（27:s416-466、26:s748-750）：CV 交接区 `CeilDiv(x,128)*128*sizeof(T)`，GM 侧 `CeilDiv(x,512)*512`，全文件无一处裸 `+x`——这是官方能跑通 L1Reuse/多核共享 workspace 的地基。
12. **同一 kernel 文件内多 layout 用 `if constexpr` 零开销分支**（27:s586-617、26:s1369-1409）：BSH/SBH/BNSD/TND 四套偏移公式共存，编译期裁剪，运行时无 switch。

---

## 三、不容易想到的（需要注意）

1. **L1Reuse 配对会让"多算"而非"少算"**（27:s743-748）：AIV0/AIV1 配对执行时，若两核的 s2 循环数不同，官方直接把 s2EndIdx 拉长到配对核的 nextS2EndIdx——为了保流水对称，宁可多算无效区。直觉上会以为复用是为了省，实际配对约束优先。
2. **配对核的 sparseStartIdx 是交叉取段**（27:s666-682）：0 核取 `[sparseStartIdx[b], sparseStartIdx[b+2])`、1 核取 `[b-1, b+1)`——L1 复用要求相邻两个 Vector 核算同一 Block 的相邻 s1 块，host 端分段粒度要按"对"来规划。
3. **bmm1 的 CType 是 VECCALC 而非 GM**（27 host :2047 `SetCType(TPosition::VECCALC,…)`）：本模板里 matmul 结果经 L0C 由 Vector 直接接力（高阶 API 内部处理），tiling 层就要写对，否则 GetTensorC 落 GM 白跑一趟带宽。
4. **softmax 求和缓冲按轮次双缓冲**（27:s1930 `softmaxSumBuf[extraInfo.multiCoreInnerIdxMod2]`）：sum 的生命周期跨 bmm2 累加（三缓冲的 1 拍前），而 exp 只活 1 拍——所以 sum 按 multiCore 轮次双份、exp 按 taskId 单双份，两套下标不同。搞混会静默数据竞争。
5. **`taskId>=1` 与 `taskId>0` 混用的边界差**（27:s927 vs :946）：WaitBmm1 用 `>=1`，ProcessVec1/IterateBmm2 用 `>0`——语义相同但源码不一致，改流水序时极易改错一处。
6. **DataCopyPad 的 rightPadding 跨 32B 块要拆两次**（27:s1797-1803）：pad 量>blockSize 时官方减去 blockSize 并把 dstStride 置 1——因为 UB 写入按 32B 块计，pad 跨块时 dstStride 语义不同。直接设大 padding 会静默写飞。
7. **dstStride 是 uint16_t**（27:s2425-2440 注释"dataCopyParams.dstStride 类型定义 uint16_t，65535 是其最大值"）：BSH 大 n2*g 场景输出跨行 stride 会爆，官方退化为逐行 DataCopyPad 循环。自己写大概率想不到这个上限。
8. **dropout 的 bitMode 依赖 s2%8==0**（26:s664-675）：TND 时逐 batch 校验 `seqS2Len%8`，任何一 batch 不齐全算子退 boolMode（GM 里预展开，带宽×8）。这是反向特有的约束，正向没这条。
9. **sameAB 的 depthA1 补丁**（27 host :2076-2079）：`baseK>=singleCoreK && depthA1==2 → 强改 3`——高阶 matmul 在 K 不切分时 L1 双缓冲深度不够会自覆盖，官方用 +1 深度绕过。这是 matmul tiling 生成器的一个隐性行为，文档不写。
10. **UNSPLITK 策略下 baseK 语义分裂**（27 host :2081-2086）：注释明说"D>128，L0 DB 开启受限，tiling 里把 baseK 切小，在 MatmulPolicy 中仍然按照不切 K 搬运"+ `dbL0C=2`——tiling 参数与运行策略解耦，baseK 数值不再代表实际 K 切分。照抄 baseK 值推理性能会算错。
11. **mock_layout 的轴序换位**（26:s533-536）：Layout 0→2、2→0 编译期互换——BNGSD/BSNGD 的 tiling key 编码顺序与模板内部轴序错位，靠入口处换位对齐，模板代码零改动。若直接按 key 猜 layout 会读错代码。
12. **SyncAll 出现在三个位置、含义各不同**（26:s70/83/835/3266/3270/3290）：pre 后一次（清零可见）、主体后一次（dq/dk/dv 就绪）、确定性分支每 taskId 一次（分段和栅栏）。漏一处就是概率性错值，且错在确定性场景必须错。
13. **跨核同步标志要留 3 个槽**（26:s446-448）：`SYNC_V1_C2_FLAG[3]={4,5,6}` 等——三缓冲流水下同一组标志会被 in-flight 的三拍任务并发使用，槽位按 taskId%3 轮换。用单标志+取模 2 会在三缓冲深度下死锁或错序。
14. **fp32 输入额外要等 MTE3→MTE2**（27:s1296-1300）：FP32 场景 stage1Res 与 bmm1Res 不共用 workspace（:431-435 加了 2 份偏移），vec1 循环里还要显式 Set/Wait MTE3_MTE2 等上一轮输出搬完——fp16 下这段同步不存在，照抄 fp16 代码到 fp32 会数据竞争。
15. **SoftmaxFlashV2 的首块/后续块模板参数不同**（27:s1955-2026）：首块 `<T,false,true,…>`（无历史 max/sum 入参），后续 `<T,true,true,…>`。库 API 靠模板参数切换在线更新语义，传错静默算出错误 softmax 而非报错。
16. **sink 的实现藏在 softmax 首块**（27:s1937-1946）：sumUb 置 1.0、maxUb 置 sink 标量值（经 S_V 事件同步标量读），把 sink 当"第 0 个虚拟 token"融入在线 softmax，不占额外块。

---

## 四、容易想错的（要避免）

### 4.1 官方自己写坏/绕过的（原样抄会继承问题）

1. **dropmask 的基本块 bug 规避**（27 host :1829-1834，注释原文 "drop mask bug workaround"）：s2BasicBlock≤32 或尾块≤32 时直接跳过该候选。官方没有修 dropmask 库函数，靠 tiling 侧绕。复用官方 dropmask.h 时要意识到这个雷还在。
2. **pre/post 模板三份近重复**（26 pre.h:281/561、post.h:717+）：SameAb 与 S1s2 两套 tiling 结构各复制一份几乎相同的实现（pre.h:558 注释自认 "EXACT the same with … except for class name"）。官方没抽公共基类——抄结构时值得合并，抄代码时别漏改一份。
3. **`taskId>=1` 与 `taskId>0` 不一致**（27:s927/:946，见三.5）：等价但易误导，属于官方源码可读性债。
4. **bf16 的 5 个孤儿 tiling key 靠 if 链兜底**（26:s751-769）：注释"BSNGD bfloat16_t exists extra 5 TilingKey which should be dealed"——模板映射表与 tiling key 生成器没有单一事实源，新增 key 时两条都要改，漏一条运行时静默走 NotAligned 慢路径。
5. **IsBasicBlockInSoftMax host/kernel 两份实现阈值不同**（27 host :1907-1929 vs kernel common.h:143-146）：host 版还检查 lastAxis≤2048，kernel 版只查 M%8/K%64。两端判定不一致时，kernel 会按非 basic 路径跑而 host 以为开了 basic。

### 4.2 读者容易踩的坑（实现同类算子时）

1. **在线 softmax 的 sum/max 下标用错轮次**（见三.4）：sum 用 multiCoreInnerIdxMod2、exp 用 taskIdMod2，两套取模对象不同——照"统一 taskIdMod2"改写必然踩多核累加竞争。
2. **以为 sparse 只要跳块就行**：官方在 BAND 整行无效时兜底"至少算一个基本块"（27:s749-754）并在 AA_INVALID_LINE_HIGH_PRECISION 里对全无效行做 AdjustSoftMaxRes 修复（:1881-1911，sum→positiveFloat、max 校正）——softmax 全 -inf 行会产生 NaN，跳过块必须配 max/sum 修正，两者缺一不可。
3. **以为 dp=dy·Vᵀ 里 V 直接转置可用**：MLA 场景 d≠value_d，26:s1416-1420 的 specify_for_v 四个量（offset×2/stride×2）都要按 value_d 重算，漏一个 stride 就越界读。
4. **反向以为不需要重算 P**：官方重算 QKᵀ（26 ComputeMM1 第二发）而不存正向 P——存 P 的 GM 带宽比一次 matmul 重算贵（S² × dtype vs S×D×2）。若自己实现反向缓存 P 会 workspace 爆炸。
5. **以为 scale 只乘一次**：正向在 softmax 前 Muls（27:s1310/1358，两种 pseType 时序不同），反向在 Post 阶段 Muls（post.h:396-402）——dq/dk 乘、dv 不乘。把 scale 挪进 Cube 累加里会算出 scale²。
6. **以为 CrossCore 同步一个标志对就够**（见三.13）：三缓冲深度下必须 3 槽轮换。
7. **以为 workspace 对齐 32B 就够**：CV 交接与多核共享区官方一律 512（GM）/128（CV 块）对齐（见二.11），低于此会在 L1Reuse 或 cross-core 场景偶发错位。
8. **以为 pse 要整块 GM 搬入**：inner 类型官方核内生成（见二.5），outer 类型才 DataCopy；两类在 PseCopyIn 里同一入口分叉（pse.h:403-434）。
9. **以为尾块可以用 DataCopy 直接写**：非对齐尾块全部走 DataCopyPad，且 pad 跨 32B 块要按三.6 拆分；直接 DataCopy 非对齐长度是未定义行为。
10. **以为确定性计算只是"关 atomicAdd"**：官方 DTM 是完整一套（任务重排 + DTMComputeMMDqkv + 两道 SyncAll + ComputeVecAdd 分段和，26:s3249-3272），换算核间累加顺序本身就是模板级改动。
11. **以为 vec2 的 Mul 广播可以直接用标量接口**：官方用 BinaryRepeatParams.src0BlkStride=0 向量广播（27:s2278-2281）配 repeatMaxSize 分段双循环（:2283-2286 注释"s1长度可能超255限制"）——repeatTimes 上限 255 是硬约束。
12. **以为 softmaxMax/Sum 输出布局与 attentionOut 一致**：TND 下 tndSoftmaxOut==1 时 max/sum 按 (T,8,n2G) 跨头排（27:s2064-2069/2451-2455），与主输出的 (T,n2G,8) 不同——反向读入时两套 offset 公式并存（26:s4234-4242 sfmgOffset vs dropMaskInfo.bSSOffset）。

---

## 五、与我方可迁移清单

FA 是大模型核心算子，重点吸收"Cube 矩阵乘 + softmax 在线归约"的组合手法：

| # | 迁移项 | 官方出处 | 迁移到我方场景的动作 |
|---|---|---|---|
| 1 | 三缓冲流水状态机（extraInfo[3]+taskId%3 四级固定序） | 27:s785-968 | 我方 FA/FFN 融合算子的"matmul→softmax→matmul"链直接套用；先画依赖图确认级数，再定缓冲深度 |
| 2 | 尾刷两拍（limit+=2 + notSecondLast/notLast） | 27:s905,823-828 | 任何多级流水循环标配；我方 v154 若有流水尾巴性能损失即补此招 |
| 3 | 压缩 mask 的 delta 一行映射 + OffsetPre 复用 | 27:s1591-1598；common.h:207-228 | 我方 mask 相关算子从"整 mask 搬入"改为 2048 行压缩 + delta 定位，省 O(S²) 带宽 |
| 4 | 块级 mask 跳算（NO_NEED_COMPUTE_MODE 三分法） | 27:s1679-1730 | causal/band/prefix 场景先判块级有效性再决定搬不搬 mask；必须配套全无效行 max/sum 修正（:1881-1911） |
| 5 | alibi 核内生成（一行基序列+Adds/Abs/Muls/Sqrt） | pse.h:322-365,466-487 | 我方 rope/alibi 类位置编码全部可换此法；Init 期生成一次存 workspace，任务期零搬运 |
| 6 | 在线 softmax 首块/后续块双模板参数 | 27:s1955-2026 | SoftmaxFlashV2<false/true> 的语义切换要写进我方封装，禁止运行期 if 绕过（模板参数才是零开销） |
| 7 | vec 广播乘的三件套（src0BlkStride=0 + repeatMaxSize 分段 + 255 上限双循环） | 27:s2270-2306 | 所有"按行标量乘矩阵"场景的标准件；repeatTimes≤255 约束要显式断言 |
| 8 | CV 核 1:2 分工 + cSubIdx 半分循环 | 26:s604-611,4251-4252 | AIC_1_2 任务模型下 Cube 输出均分两个 Vector 核；GROUP_BARRIER 用 cSubIdx 区分上下半 |
| 9 | 跨核三组标志×3 槽轮换（C1V1/V1C2/C2V1） | 26:s446-448,3186-3291 | 我方 sameAB 型跨核流水直接抄标志编号方案；槽位数=流水缓冲深度 |
| 10 | d 维分段 Iterate<false>(atomicAddFlag) L0C 累加 | 26:s1586-1594 | D 超过单次 L0C 能力（>128）时用；比 d 拆多次写 GM 省一轮往返 |
| 11 | specify_for_v 的 d≠value_d stride 重标定 | 26:s1416-1420 | MLA 类 Dq≠Dv 场景的 offset/stride 换算公式直接复用（offset/d*value_d） |
| 12 | host 闭式基本块求解（一次贪心，非搜索） | 27:s1814-1905 | 我方 tiling 求解从枚举改闭式上界+贪心；保留 dropmask 类已知 bug 的规避注释 |
| 13 | 可选输入 UB 区借用作 Cast 临时 | 27:s1465-1471 | UB 预算紧张的模板通用省法；借用时注意与该输入自身的 MTE2 同步配对 |
| 14 | workspace 三级对齐纪律（GM 512 / CV 块 128 / 核内 32） | 27:s415-466；26:s748-750 | 我方所有融合算子 workspace 分区函数统一收口成 Align512/Align128 帮助函数 |
| 15 | Pre→主体→Post 三 kernel 串行 + SyncALLCores 栅栏 | 26:s59-92 | 反向类"需清零/需后处理 scale"的算子模板结构；清零放 Pre 避免主 kernel 里做原子初始化 |
| 16 | 确定性计算完整套路（重排核间累加序+双 SyncAll+分段和） | 26:s3249-3272 | 需要确定性输出的算子按此全套实现，不能只关 atomicAdd |
| 17 | sink 当第 0 个虚拟 token 融入在线 softmax | 27:s1937-1946 | sink/初始注意力场景零额外块开销的实现范式 |
| 18 | NzToNd 两段转置（块间隔 dstStride=1 防 bank 冲突 + vcopy 二级） | common.h:231-293 | 所有 NZ→ND 转置的 UB 内标准做法；bank 冲突注释点（dstStride+1）要保留 |
| 19 | dstStride uint16 上限的逐行退化路径 | 27:s2425-2440 | 大 stride 输出必配的兜底分支；我方封装里加 assert(stride<=65535)+fallback |
| 20 | mock_layout 编译期轴序换位 | 26:s533-536 | tiling key 轴序与模板轴序不一致时的零成本对齐法，避免为两种 layout 写两份模板 |

**一句话总结**：官方案例的价值不在单点技巧，而在"流水深度与同步槽位严格成套"（三缓冲↔3 槽标志↔尾刷两拍）和"存储换计算的四个极致"（压缩 mask、核内 alibi、重算 P、地址复用）——我方迁移时必须整套搬，拆单条用会在同步或对齐上踩回官方已经踩过的坑。

---

### 阅读覆盖声明

- 全文逐行：27 入口（683）、27 主 kernel s1s2_bn2gs1.h（2545）、27 common.h（295）、27/26 公共 pse.h（488）、26 入口（904）、26 vec_sfmg.h（293）、26 设计文档（405）、27 README（201）。
- 关键段逐行：27 tiling_general.cpp 基类+求解段（约 1340 行）、26 sameAB sab.h 六个关键函数段（约 1130 行）、26 pre.h/post.h 结构扫描。
- 目录级归类未逐行：26 的 s1s2_bn2.h（4000）/ ngs1s2_bn.h（1632）/ bngs1s2_b.h（1590）/ s1s2_bn2gs1s2.h（2816）/ basic/det 模板、26 grad_tiling.h（5025）、27 的 TND/var_len/s1/b 四个平行模板、27 tiling_general.cpp 其余模板特化段、op_api 层、两案例 aclnn 文档。这些文件与已读主模板共享同一套流水/同步骨架（已由设计文档与入口分发逻辑确认），差异主要在切分轴组合。
