# 84_收官H_MoE与quant系对照注释

> 基目录：`C:\Users\大聪明\Desktop\算子库\官方参考\_cann_cases_ref\`
> 对象：MoE 系 7 案例（37/30/42/39/41/43/44）+ quant 系 4 案例（48/24/23/22），共 11 案例 ~63,000 行。
> 分层策略：每案例主 kernel + tiling + host 全文逐行，辅助文件扫描。每案例实读目标 ~3,000 行（48 大件 4,000-5,000 核心），每案例覆盖比例在小节内如实注明。
> 格式：一、实现方式 / 二、好在哪里 / 三、不容易想到的 / 四、容易想错的（要避免——两类反面分开）/ 五、横向对比表 + 迁移清单。

---

# 一、实现方式（每案例一小节带行号）

## 1.1 案例 37：moe-finalize-routing-v2（MoE 收尾加权合并）

代码总量约 10,150 行；本节实读约 2,770 行（入口 299 行全文 + common 97 行全文 + bf16 主模板 636 行全文 + membase tiling 872 行全文；fp_cutk/fp_cuth 系列、aclnn 层为扫描，覆盖率约 27%）。

### 1.1.1 算子定位

`out = skip1 + skip2 + Σ_k scale[k] * (expandedPermutedRows[srcToDst[k]] + bias[expertIdx[k]])`。输入 `expandedSrcToDstRow`（int32, N*K）给出每 token 每 expert 在 expandedPermutedRows 里的行号；dropPadMode=1/3 时被丢弃的行该值为 -1（INVALID_ROW_INDEX），输出对应行要置 0。

### 1.1.2 入口分发（op_kernel/moe_finalize_routing_v2.cpp）

- L29-L77：定义 20000~20049 共 50 个 TILING_KEY，三要素正交：dtype（fp32/fp16/bf16）× K 分支（BIG_K>256 / DB 全载 / CUTH_K2 / CUTH_K4 / CUTH 默认）× bias 有无 × 混合精度（bf16 存储但 float 计算，L66-L77 后缀 MIX_PRECISION）。
- L81-L89：kernel 入口固定签名；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 声明纯 Vector 核；`GetUserWorkspace(workspace)` 为空直接 return（L87-L89），防 host 未分配 workspace 时崩溃。
- L92-L145：fp32 分支下按 TILING_KEY 逐个实例化模板类，`MoeFinalizeRoutingV2FpCutK<float, true>` 的第二模板参数就是 ISBIASEXIST；同一份类模板以 bool 编译期消除 bias 分支。
- L200：`#if !(defined(__NPU_ARCH__) && (__NPU_ARCH__ == 3003 || __NPU_ARCH__ == 3113))` —— bf16 分支显式排除两款低端架构编译，避免不支持 bf16 指令的核也编进去。

### 1.1.3 公共宏（moe_finalize_routing_v2_common.h）

- L23-L28：`ONE_BLK_SIZE=32`（字节）、`PARALLEL_NUM=2`（K 维双路乒乓）、`INVALID_ROW_INDEX=-1`。
- L58-L76：`PROCESS_IMP()` 宏统一"尾核换 loopCount + 按 hSliceNum 展开 H 切片"的主循环骨架：`(n+1) % (hSliceNum+1) != 0` 判断是否正常 H 片，最后一片走 unnormalH（L66-L71），CopyIn/Compute/CopyOut 三段式。
- L79-L93：`COPY_IN_ENQUE()` 宏按 skip2IsNull/skip1IsNull/scalesIsNull 三个运行期标志条件 EnQue，ISBIASEXIST 编译期决定 expert 行是否入队。

### 1.1.4 主模板 MoeFinalizeRoutingV2BF16（moe_finalize_routing_v2_bf16.h）

- L25：`template <typename T, typename TS, const bool ISBIASEXIST>` —— T=存储类型，TS=scales 类型（bf16 存储时 scales 可能是 float，即"混合精度"），bias 有无编译期裁剪。
- L50-L66：队列布局：4 个 VECIN 队列（skip1/skip2/scales/expertForSourceRow）+ 1 个 VECOUT 队列；bias 和 expandedPermutedRows 用 TBuf 双缓冲（Buf0/Buf1 各一份原始 + 各一份 cast 到 float），skip1/skip2 也各备一份 cast 后的 float 缓冲 —— 全程在 float 域累加，最后一次性 Cast 回 bf16（L582，CAST_RINT）。
- L125-L141 `CkechColAlignment()`：分别检查 H*sizeof(T)、K*sizeof(TS)、K*sizeof(int32) 是否 32B 对齐，各自记 isPadH/isPadK/isPadKInt32 与右填充量 —— 三种不同 dtype 的对齐要分开算，不能共用。
- L144-L153 `InitCoreHandleParams()`：`biasInCore_ = blockIdx * normalCoreHandleNum`，`inputSkipIdx_ = biasInCore_ * H`，尾核（blockIdx+1==usedCoreNum）用 tailCoreHandleNumPerLoop。
- L156-L220 `Init()`：所有 GM 指针用 `SetGlobalBuffer` 时直接带上本核负责区间的偏移与大小（如 L167 `skip1 + inputSkipIdx_`）；buffer 大小全部按 `normalCoreHandleNumPerLoop * AlignmentProcess(H)` 预算，与 tiling 计算严格一致。可选输入（skip2/scales/bias）只在其非空时才 InitBuffer（L171-L187），省 UB。
- L223-L272 `CopyIn()`：DataCopyPad 三连——skip 用 `{curRepeatTimes, H*sizeof(T)}` 的多维 copyParams（一次搬 curRepeatTimes 行）、scales 用 K 维、expert 用 int32 K 维；右填充参数各自独立（L241/L255/L265）。
- L275-L311 `Compute()` 前半：先 Cast skip1/skip2 到 float 并 Add（L301-L310 处理四种 null 组合，两者皆空时置 `skipsAllNone_=true`，后续循环里所有 Muls/Add 全部走 0 路径）。每步 Cast 后跟 `PipeBarrier<PIPE_V>()`，最后 `PipeBarrier<PIPE_ALL>()`（L311）。
- L337-L494 `Compute()` 后半：K 维**乒乓双缓冲**核心。事件集：MTE2_S×2（EVENT_ID0/1 给 srcToDst 索引读取）、V_S×2（EVENT_ID2/3 给 scales/expert 的取值）。每个 j 迭代做"乒乓 0：读索引 GetValue → 下发 DataCopyPad → Cast → (+bias) → Muls(scale) → Add 累加到 skip1CastUb"再"乒乓 1 同款"。关键细节：
  - L350-L355：srcToDst 行号计算按 dropPadMode 分两种布局：mode 0/1 是 [K, N] 转置布局（`i + (PARALLEL_NUM*j)*totalRowNum`），mode 2/3 是 [N*K] 平铺布局（`i*K + PARALLEL_NUM*j + core 偏移`）。
  - L410：`if (expandedPermutedRowsIndexDb0 != INVALID_ROW_INDEX)` 时才 DataCopy；INVALID 且 dropPadMode=1/3 时第一次累加用 `Duplicate(skip1CastUb[rowIdx], 0.0)` 显式清零（L451-L453），其余模式跳过累加。
  - L450-L457：`initFlag_` 标记"是否为该 token 第一个有效 K 贡献"——第一路用 Muls 直接写入累加缓冲，避免先清零再加（省一次向量指令），之后 initFlag_ 翻 true。
  - L495-L575：K 为奇数时的尾路单处理（与乒乓 0 同构，直接抄一份展开）。
- L577-L583：循环外统一 WaitFlag 四个事件再 Cast 回 T；`SetFlag<HardEvent::V_MTE3>(EVENT_ID0)` 把"写完才能搬出"的依赖交给 CopyOut。
- L612-L633 `Process()`：前 loopCount-1 轮满载，最后一轮用 tailLoopBlock 处理余数行 —— 尾 loop 单独拉出来的写法保证满载轮不分支。

### 1.1.5 host 侧 tiling（moe_finalize_routing_v2_tiling_membase.cpp）

- L22-L34：常量——workspace 16MB、TRIPLE_BUFFER_V2=3（bf16→float 计算内存 ×3，注释见 L25）、H_SIZE_PER_SLICE=256、BOUND_K_V2=256（K>256 不进 UB）、ALIGNED_H=512（网络特化对齐粒度）、NETWORKSIZE2_V2=5120（H==5120 的固定网络特化）。
- L56-L101：类 `MoeFinalizeRoutingV2Membase : public MoeFinalizeRoutingTilingV2`，override 五个阶段钩子（DoGetPlatformInfo/DoGetShapeAttrsInfo/CalcOpTiling/CalcTilingKey/DoPostTiling），`IsCapable()` 返回 true 作为兜底模板；L870 `REGISTER_OPS_TILING_TEMPLATE(MoeFinalizeRoutingV2, ..., 10000)` 注册优先级 10000。
- L108-L118 `DoGetPlatformInfo()`：`GetCoreNumAiv()` + `GetCoreMemSize(UB) - RESERVED_BUFFER(1024)`（L116）——UB 预算要留 1KB 余量。
- L120-L151 `SetParamInfo()`：可选输入用 `GetOptionalInputDesc`，shape 为空（GetShapeSize()==0）即视为 null（L145-L149）——判空标准是"形状 size 为 0"而不是指针为空。
- L153-L349 `DoGetShapeAttrsInfo()`：从 expandedRowIdx 1D 长度 nk 反推 N=nk/K（L198-L212）；dropPadMode 0/2 要求 expandedX 2D、1/3 要求 3D（L215-L230）；x2 必须伴随 x1（L250-L256）；bias 存在时 expert_idx 必须存在且 E>=K（L272-L318）。逐条 OP_CHECK_IF 带清晰报错。
- L379-L427 `CutH()`（最兜底路径）：H 一次放不下时按 UB 公式切：fp 路分母是 `(1 + skip2 + 1 + unrollTimes*bias + unrollTimes + 1)` 份 alignH（L401-L403），bf16 路用 TRIPLE_BUFFER 展开（L405-L408）；切完 `hSliceNum = ceil(h/normalH)-1`、`normalCoreLoopNum = normalCoreHandleNum * (hSliceNum+1)`（L411-L415）——kernel 端 PROCESS_IMP 宏里 `(n+1)%(hSliceNum+1)` 正是配合这个。
- L429-L488 `LoadHKAndCalcTiling()`：整 H 全载路径。内存账本四项：biasAndPermutedRowsBytesSum（bias+permuted 双份 ×2）、skip1Skip2OutBytesSumPerRow、alignIntK*4、alignK*scaleSize（L441-L446）；K>256 时 K 不进账本、改为固定 256 buffer 且预算减去固定项（L453-L467）；`normalCoreHandleNumPerLoop <= 0` 返回失败交给上层降级（L468-L470）。
- L490-L545 `LoadBiasAndCalcTiling()`：bias 全载进 UB 路径，多减一项 expandedSrcToDstRow 全载（L510）；失败时 `isCanLoadAllBias_=false`（L524）。
- L547-L595 `OptimizedCutH()`：H==5120 且 fp32 的网络特化路径：normalH 取 H/2 并按 512B 对齐（L550-L551），输入按 double buffer 预算（L574-L575）。
- L597-L625 `CalcTilingData()`：**四级降级链**——OptimizedCutH（特定网络）→ LoadBiasAndCalcTiling（bias 全载）→ LoadHKAndCalcTiling（H 全载）→ CutH（兜底切 H），逐级 fallback，每级失败自然落到下一级（L605-L624）。
- L627-L800 tiling key 选择：与降级链一一对应（isOptimizedCutH_/isCanLoadAllBias_/K>256/isCanLoadH_/K==2/K==4/默认，L783-L800），每个选择器内部再按 dtype×scale dtype×bias 有无展开 —— tiling 分级决策与 kernel 模板族完全同构。
- L809-L813 `DoPostTiling()`：SaveToBuffer + SetDataSize 二连。
- L815-L840：PrintTilingData 把全部字段 OP_LOGI 打出来 —— 调试时可看。

## 1.2 案例 30：grouped-matmul-finalize-routing（GMM+反量化+finalize 融合，MIX AIC/AIV）

代码总量约 7,868 行；本节实读约 2,000 行（kernel 入口 168 行全文 + a8w8 主类 689 行全文 + a8w4 MSD 类 715 行全文 + base_tiling 420 行；infershape/aclnn 1,368 行大文件及 fallback 层为扫描，覆盖率约 25%）。

### 1.2.1 算子定位

一个 kernel 内做完整链：分组 int8/int4 GMM（Cube 核）→ 反量化（per-channel scale × per-token scale，AIV 核）→ +bias → ×logits → AtomicAdd 汇聚回 token 行（等于把 GMM 与 moe-finalize-routing 融合成一个算子）。`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`（cpp L117）：1 个 AIC 配 2 个 AIV，`GetTaskRation()` 换算 AIV 核号。

### 1.2.2 入口分发（grouped_matmul_finalize_routing.cpp）

- L34-L47 `GMMFR_A8W8_IMPL` 宏：`MT mm; if ASCEND_IS_AIC { mm.SetSubBlockIdx(0); mm.Init(&tilingData.matmulTiling, &pipe); }` —— 同一 kernel 里 AIC/AIV 走不同分支，Cube 实例只在 AIC 上 Init。
- L49-L76 `GMMFR_A8W4_IMPL`：AIV 先跑 `GMMA8W4PreProcess`（把 int8 权重拆成两个 int4 低位/高位，写 workspace），然后 `pipe.Reset(); pipe.Destroy(); pipe.Init();`（L58-L60）**销毁重建 pipe** 释放队列，再实例化 int4 matmul（aT/bT 都是 int4b_t，cT 是 half）——一段 kernel 内两阶段复用资源。
- L78-L105 `GMMFR_A8W4_L1_OPT_IMPL`：差异在 aT 用 `TPosition::TSCM + CubeFormat::NZ`（L94），X 搬进 TSCM（L1）省 DDR 带宽。
- L118-L166：tiling key 是 20 位大整数位图 `10000000000000000001UL` 量级，各位段编码：1=A8W8/11=A8W4、+10=row_index 是 int32、+100=scale 是 bf16、+1000=group_listType、+10000=sharedInputIsNone。宏展开只差几个模板参数。

### 1.2.3 A8W8 主类 QuantGroupMatmul（grouped_matmul_finalize_routing.h）

- L28-L33：A8W8 路的 matmul 签名——aT int8 ND、bT int8 **NZ**、cT int32（输出 GM int32 中间结果）、BiasT int32；`CFG_MDL` 模板模式。
- L51-L74：DataCopyPad2D 封装。关键坑位注释 L57-L58："int32→float16，为防止跨行数据进入同一 32B block，提前每行按偶数 block 对齐"——`dstStride = Ceil(dim0*sizeof(T),32) % 2`，把 dst stride 补成偶数个 32B block。
- L78：`DTYPE_OUT = combine ? float : bfloat16_t`——combine（与 finalize 融合）时输出 float 以便 AtomicAdd 精度。
- L123：`TQueBind<VECIN, VECOUT, 1> queBind` —— deterministic 路径专用"绑队列"，同一段 buffer 兼作入队出队，省一次分配。
- L162-L166：deterministic 时 mmQuantOutGm 指向 workspace 里 parallNum*baseM*baseN*sizeof(int32)*coreNum 之后的区域——host/kernel 两侧 workspace 布局公式必须逐字节一致。
- L171-L173：`coreIdx = GetBlockIdx(); if ASCEND_IS_AIV { coreIdx /= GetTaskRation(); }` —— MIX 任务下 AIV 的 blockIdx 是按 2 个 AIV/1 个 AIC 计的，要除回逻辑核号才能与 AIC 对齐分块。
- L203-L211：tmpBuff 手工分区（GetWithOffset）：dequantMiddleResult / pertokenBrcbLocal / mulsResultLocal / biasCalcLocal / sharedTmpLocal 五段复用 `tiling->ubRestBytes`，注释直接给出"依次划分中间结果"的布局图。
- L215-L227 `InitOutputWithZeros`：InitOutput 清零 output 的核间分片（按 `GetBlockNum()*GetTaskRation()` 均分再 512 对齐），用于 sharedInput 尾部未覆盖区域。
- L243-L287 `PreProcess`：sharedInput 缩放 residualScale 预写 y——combine 场景 y 里有些行没有任何 expert 贡献（被 drop），这些行等于 sharedInput*scale，先写进去，后面 AtomicAdd 直接叠加。
- L289-L335 `Process()` 主循环：
  - L307-L318：`m = groupTokensGm.GetValue(groupIdx)`（groupList 是累积/cumsum 型时减 offsetM，L312-L314）；`curBlock = coreIdx >= preCount ? coreIdx : coreIdx + tiling->coreNum`（L318）——**跨 group 的连续编号**：上一个 group 剩余的 cube 由下一 group 继续用同一套 curBlock 计数，避免核空转。
  - L321-L327：`while (curBlock < curCount) { MNBlockIdxCompute; MMCompute; VectorSync; VectorCompute; curBlock += coreNum; }` AIC/AIV 都跑同一循环，各自 ASCEND_IS_AIC/AIV 分支干活，靠 CrossCore flag 握手。
  - L328：`preCount = curCount % tiling->coreNum`。
- L337-L374 `MMCompute`（AIC）：`workSpaceOffset = singleN*singleM*(coreIdx + (cubeCount%parallNum)*coreNum)`（L352-L353）——**parallNum 深度的 workspace 环形缓冲**让 Cube 连续产出 paralle 段、Vector 异步消费；`cubeCount >= parallNum` 时才 CrossCoreWaitFlag（L355-L357）。`blockDimM==1` 时 weight 切片 `SetL2CacheHint(CACHE_MODE_DISABLE)`（L362-L364）——M 方向无复用，禁 L2 缓存防污染。`while (mm.Iterate()) { GetTensorC(mmOutGm[offset], 0, true); CrossCoreSetFlag<2,PIPE_FIX>(SYNC_AIC_TO_AIV); }` 每个 base 块出一枚 flag（L367-L371）。
- L377-L402 `VectorAtomicProcess`（AIV）：非确定性路径 `SetAtomicAdd<float>()` 后逐行按 `tokenRanksGm.GetValue(mGlobalOffset+offsetM+i)` 找目标 token 行做 GM 原子加（L388-L396）；确定性路径改为写 mmQuantOutGm 暂存区（L381-L387）。
- L405-L418 `GetOffset`：curCubeSingleM 对半分给 subBlockIdx=0/1（Vec 双核各算一半 M）。
- L421-L469 `VectorCompute`：vecBaseM = ubCalSize / alignBaseN（L432）；先 DataCopyScale/PerTokenScale，`CrossCoreWaitFlag(SYNC_AIC_TO_AIV)` 后 M 方向循环：DataCopyMMOut（2D pad 搬 int32 mm 结果）→ ComputeDequantAndActivate → VectorAtomicProcess。结尾 `CrossCoreSetFlag<2, PIPE_MTE2>(SYNC_AIV_TO_AIC)`（L468）通知 Cube 下一段 workspace 已消费完。
- L487-L525 `ComputeDequantAndActivate`：AscendDequant（高层 API，int32 × scale 广播）→ Mul(pertoken brcb) → (+bias) → Cast 出 y。scale 是 bf16 时复用 `mulsResultLocal[alignBaseN]` 区段存 cast 后 float scale（L494-L498）。
- L574-L591 `PerTokenScaleBrcb`：BroadCast<float,2,1> 把 (curBaseM,1) 广播成 (curBaseM,alignBaseN)，hasBias 时再算一份 bias*pertoken 的广播。
- L594-L619 `DataCopyPerTokenScale`：combine 时把 logits 也搬进同一 buffer 的 [alignBaseM] 区段（L607-L609），然后 `Mul(perTokenScaleInUb[alignBaseM], perTokenScaleInUb, perTokenScaleInUb[alignBaseM], curBaseM)`（L613-L615）就地算 pertoken*logits——一次搬入两份数据合一计算。
- L621-L650 / L652-L687：确定性路径。VectorSync 维护 `lowBoundM` 滑动窗口，累计 M 超过窗口就触发 FRDeterministic；FRDeterministic 里 `outRow % coreNumVec != GetBlockIdx()` 决定每核只处理自己名下的行（L662-L666），`SetAtomicAdd<DTYPE_OUT>()` 逐行加回 y，头尾 SyncAll。窗口大小 = deterWorkspaceSize / (n*sizeof(DTYPE_OUT))（L303）。

### 1.2.4 A8W4 MSD 类 GMMA8W4MSDCompute（antiquant_a8w4_msd.h）

- L29：`MM_BASE_BLOCK_OFFSET = 32768`（=128×256，即 matmul baseM*baseN，workspace 环形缓冲的单位块）。
- L123-L126：x/weight 是 `int4b_t`，scaleGm 是 `uint64_t`（int4 的 scale 按 64 元素打包），biasGm 是 float（注释 "for 8 * weight"——W4 场景 bias 已预乘 8）。
- L133-L145：withOffset==1 时 workspace 前段放 xRowSumGm（每行 X 和，供 offset 分支用），mmOut 从 xRowSumCount*sizeof(float) 之后开始——workspace 内多段布局靠 host 侧同款公式对齐。
- L146：`quantGroupSize = k / quantGroupNum`（注释"约束为整除关系"——host 校验保证，kernel 不再判）。
- L287-L332 `Process()`：`mnConfig.m = static_cast<uint32_t>(m) * 2`（L307，注释"int8 has been split in 2 int4"——预处理把 int8 权重拆高低位后 M 方向翻倍，Vector 侧再 /2 还原，L305/L446/L605 全程 `/2`）。AIC 侧先 `SyncAll<false>()`（L296-L298）。
- L334-L381 `MMCompute`（AIC）：per quantGroup 循环 K（L361-L377）：`mm.SetSingleShape(curSingleM, curSingleN, quantGroupSize)`；每段 K 段 `mm.SetQuantVector(scaleGm[...])` 启用 Cube 硬件反量化 scale；`mm.GetTensorC(mmOutGm[offset], loopK==0 ? 0 : 1, true)`——**第一段覆盖写（enQ=0），后续段累加写（enQ=1）**，K 分段累加由 FIX 单元直接完成。
- L384-L397 `CopyMMOutLocal`：`dstOffset = curVecBaseM*alignBaseN`——高位结果与低位结果在 mmOutLocal 里首尾拼放，`DataCopyPad2DA8W4` 特化版按 "2 lines int4 to 1 line int8" 搬（L392 注释）。
- L495-L512 `CastMulsAdds`：MSD（Multi-Step Dequant）核心——`RIGHT_MOVE=16.0f`（L507 注释 "right move int4 to int8"），低位结果 ×16 再加高位结果：`Add(afterProcessOutBuffer, afterProcessTempBuffer[addStartAddr], floatCalBuffer, computeSize)`，即复原 int8 值 = hi + lo*16。
- L529-L576 `ComputeDequantAndActivate`：复原后按列（每 64 float = 256B）用 `BinaryRepeatParams(1,1,1,blkStride,blkStride,0)`（L541-L548）做**列广播逐块 Add scale**——mask=64、repeat=curVecBaseM、blkStride=alignBaseN/32，一次 repeat 处理一列的 M 行；尾列单独处理（L551-L554）。withOffset 时再 Mul offsetInUb 并加 xRowSum 广播（L556-L573）。
- L602-L628：pertoken 与 logits 一并搬入后 `Mul(scaleCalBuffer, perTokenScaleLocal, perTokenScaleLocal[alignBaseM], curBaseM)` 再 BroadCast。
- L651-L713：确定性路径与 A8W8 同构，注意 mnConfig.curBlockM 全程 /2。

### 1.2.5 host 侧 base_tiling（grouped_matmul_finalize_routing_base_tiling.cpp）

- L22-L76 常量即"调优手册"：BEST_BASE_M/N/K=128/256/128；A8W4 MSD 小 M(<128)：baseM=64/baseN=512，大 M：baseM=128/baseN=256；L1Opt 用 baseM=96~128/baseN=128/baseK=512；DETER workspace 96MB/64MB 两档；UBCALSIZE=16*256；MAX_K_A8W4_MSD=18432（L49 注释："k is limited by pre process, a line of X should be able to put in UB"）。
- L77-L94 `GetInputDims`：NZ 格式从后 4 维还原 MN——`dims[0] = dim[-3]*dim[-2]; dims[1] = dim[-4]*dim[-1]`。
- L162-L172：`useL1OptKernel_` 只在非确定性 + tuningConfig 传入 + K<=2048 时开（确定性场景默认不用 L1Opt，L161 注释）。
- L219-L280 `W4A8BaseTilingProcess`：workspace = CV_PARALL_NUM*blockDim*singleN*singleM*sizeof(int32)*8 + m_*sizeof(float)；`avg_m = tuningConfig_ ?: m_/groupNum_`（L234）——用户可传 tuningConfig 覆盖 avg_m 估计；baseM/baseN 按 avg_m<128 分档（L237-L238）；`mm_.SetFixSplit(baseM, baseN, 256)` 后 `mm_.GetTiling`（L260-L261）用 MatmulTiling 库自动算。
- L350-L399 `W8A8TilingProcess`：**特定形状特化**——`n==7168||n==7680 && k==2048` 时按 avg_m∈(128,256] 交换 baseM/baseN（L359-L365，DeepSeek 形状）；tilingKey 按 rowIndex/scale dtype 逐位累加（L382-L395），与 kernel 入口位图严格对应。
- L401-L411 `OtherSettingTilingProcess`：sharedInput 空 +10000、groupListType +1000 —— 全部 tiling key 位段都由 host 填，kernel 只查。

## 1.3 案例 42：moe-init-routing-v2（MoE 路由表生成：sort→cumsum→srcToDst→gather）

代码总量约 4,496 行；本节实读约 1,600 行（kernel 入口 111 行全文 + gather_out 185 行全文 + sort_multi_core 386 行全文 + expert_token_out 320 行全文 + src_to_dst_op 172 行全文 + tiling.cpp 420 行核心段；one_core 版/fullload/mrgsort 内部/src_to_dst_with_capacity 为扫描，覆盖率约 36%）。

### 1.3.1 算子定位

输入 x[N,C]、expertIdx[N,K]，输出三件套：expandedX（按 expert 排序后的 token 堆）、expandedRowIdx（每输出行→源 token 行）、expertTokensCountOrCumsum（各 expert 计数/前缀和）。四阶段流水：**VBS（各核 UB 内 Sort32 排序）→ VMS（跨核 4 路归并）→ SortOut（单核最终归并输出双表）→ GatherOut（散拷贝 x）**。

### 1.3.2 入口（moe_init_routing_v2.cpp）

- L35-L38：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0); if (g_coreType == AIC) return;`——声明 MIX 但实际只 AIV 干活，AIC 直接 return（保证 tiling 上 SetBlockDim(aivNum) 的调度正确）。
- L51-L58：TILING_KEY 20000 = **FullLoad 单核全载特化**，整条链一次做完（x 也全进 UB），做完 `sortPipe.Destroy()` 直接 return。
- L60-L74：10001/10011（dropless 单核/多核排序）、10002/10012（droppad）→ 先跑 Sort（OneCore 或 MultiCore），随后 L76-L103 按两条不同链跑 ExpertTokenOut + SrcToDstOp（无 capacity 版）或 ExpertTokenOut + SrcToDstWithCapacity（droppad 版，capacity 路径要往 expandedX scatter 并留 -1 哨兵）。
- L105-L109：所有路径最后统一 GatherOut。**多阶段共享一个 kernel，阶段间靠 SyncAll + workspace 传递，不靠 host 多次 launch**。
- 每个 TPipe 用完即 Destroy（L66/L73/L83/L89/L96/L102/L109）——一 kernel 内多阶段各自独立分配 UB，避免串 pipe 布局冲突。

### 1.3.3 VBS/VMS 多核排序（moe_v2_sort_multi_core.h）

- L99：`ArithProgression<int32_t>(rowIdxLocal, startValue, 1, size)`——用硬件指令生成 0..size-1 的等差序列当 sort 的 value（源行号），不用循环赋值。
- L109-L113：`ReinterpretCast<float>` + `Cast(CAST_ROUND)` + `Muls(-1)`——**expert id 越小越靠前 ⇒ 转 float 取负后升序 Sort32**（Sort 只会升序，负号技巧让小 id 排前）。
- L115-L124：尾块不齐时用 mask `Duplicate(..., MIN_FP32, ...)` 把补齐区填 -FLT_MAX 保证排到最后。
- L134：`Sort<float, true>(outLocal, concatLocal, sourceRowLocal, sortedLocal, sortNum/ONE_REPEAT_SORT_NUM)`——key/value 成对排序，value 即源 token 全局行号。
- L187-L222 `OneCoreVMSProcess`：**4 路归并树**（MAX_MRGSORT_LIST=4，L73）。每轮 `loops = Ceil(listNum,4)`，整组 4 路归并 + 尾组 remainListNum 路归并；`listNum = loops; perListElements *= 4`（L213-L215）；`srcWsIndex = (srcWsIndex+1) % WORK_GM_NUM`（L216）——**双 workspace ping-pong**，归并结果写另一块 workspace，避免读写冲突。
- L231-L248 `VBSProcess`：本核先排自己的切片并写 workspaceGms[0]（L140-L147），`if (sortCoreLoops > 1)` 才进入核内归并，最后 SyncAll。
- L250-L285 `VMSProcess`：跨核归并。`while (listNum > 4)` 每轮核数收缩 4 倍（L257-L278），尾核处理 remainListNum 路，每轮 SyncAll。
- L287-L300 `SortOutProcess`：`if (blockIdx < 1)` 只有 0 号核做最终归并，MoeV2MrgsortOut 直接输出 sortedexpertIdxGm + expandDstToSrcRowGm 双表（L177），再 SyncAll。
- L346-L351：expert 统计的 init 分片：`perCoreExpert = Align(ceil(expertNum/coreNum), sizeof(int32_t))`——expertNum 维度也做多核分片 InitGlobalMemory。
- L362-L368：workspace 两块 float 区各 `Align(totalLength)*kvFactor(2)` 大小——float 排序对每元素占 key+value 两份。
- L370-L375：bufferSize 取 `max(oneLoopMaxElements*4, sortCoreLoopElements)` 向 32B 对齐 ×2 —— 归并阶段一次最多搬 4 路 × oneLoopMaxElements。

### 1.3.4 expert 计数（moe_v2_expert_token_out.h）

- L79-L106 `InitLocal`：droppad 时先把本核负责段的 expandedRowIdx 全部写 -1（"use this step SyncAll to synchronize every core data"，L85-L86 注释）——**借用本阶段已有的 SyncAll 顺带完成 -1 哨兵初始化**，省一次专门的清零 kernel。
- L115-L134 `GetExpertTokenCount`：单核串行扫描已排序 expertIdx（GetValue 逐个），`lastExpertId` 变化时把 (expertIdx, tokenCount-1) 写入计数表；expert 跨过 UB 对齐窗口（expertNumUbAlign）时滚动刷出：`while (curExpertId - firstExpertId + 1 > expertNumUbAlign)`（L122-L131）分段 CopyOut + 清零窗口。
- L152-L204 `CopyOutExpertTokensCumsum`：cumsum 输出用 **SetAtomicAdd<int32_t> + DataCopyPad** 把"相对前缀和"原子加到全局——多核各扫自己的段，前缀和天然通过原子加累出（每核只看到自己段内增量，全局累加结果正确依赖排序后全局有序 + 分段有序）。窗口外溢时用 Duplicate(累计值) 反复 AtomicAdd 填充剩余 expert（L187-L203）。
- L225-L241 `CopyOutTokenGm`：droppad 时每个核把自己的 (lastExpertId, tokenCount) 打包写 expertIdxValueGm[blockIdx*2]（workspace，L291-L292），供 capacity 路径用。
- L243-L251：SyncAll 封装单核短路 + `#ifndef __CCE_KT_TEST__`——**CPU 孪生调试（KT）下 SyncAll 不可用，所有多核同步都要这样包**（本文档多处出现该宏）。

### 1.3.5 srcToDst 散写（moe_v2_src_to_dst_op.h，droppad 无 capacity 版）

- L59-L68 `AssistInit`：从常量 GM `assist`（ASSIST_NUM 个递增模板值）DataCopy 进来后 `Adds(assistTensor, ..., blockIdx*perCoreRows)`——**用一条预置递增模板 + Add 生成 0..N 序列**，比 ArithProgression 更省（一次 Adds 得到本核偏移后的整段行号）。
- L77-L90 `Compute`：`Adds(outLocal[i*ASSIST_NUM], assistTensor, perLoopRows*progress + i*ASSIST_INDEX_NUM, ASSIST_NUM)` —— 反向表：out[i] = 本核起始行号 + i。
- L92-L108 `CopyOut`：`outOffset = inLocal.GetValue(idx)`（expandDstToSrcRow 的目标位置），把 `outLocal[idx*INT32_ONE_BLOCK_NUM]`（即目标行号 src）按 4B 一条 DataCopyPad 写 expandSrcToDstRowGm[outOffset]——**一次 Gather 语义的 scatter**，用 `blockCount=1, blockLen=4` 的 1 元素拷贝逐条散写。

### 1.3.6 GatherOut（moe_v2_gather_out.h）

- L40：`TQueBind<VECIN, VECOUT, BUFFER_NUM> inputActivationsCopyInQueue`——x 行搬进来原样搬出去（纯 copy 无计算），用 bind 队列零拷贝复用。
- L83-L126 `CopyOut`：三层循环（colLoop → row → curLoopRow）；`currentLoopStartRow = initialRow/k`（L94）——同一源 token 的 K 行在源 x 中只有一行，用"行号/k"定位源行，一个源行拷出后供连续 K 个输出行复用（L96-L121 内层 while），**利用 expandedRowIdx 有序性把 n*K 次 gather 降为 n 次读 + n*K 次写**。
- L103：`SetWaitFlag<HardEvent::MTE2_MTE3>(HardEvent::MTE2_MTE3)` 手工等待——inLocal 既要再读又要写，同一 tensor 双向依赖。
- L110：`outIndex == -1 || (dropPadMode == DROPLESS_MODE && outIndex >= activateRows)` 跳过——droppad 的 -1 哨兵和 dropless 的 activeNum 截断都在这里挡。
- L114-L119：`#ifdef __CCE_KT_TEST__` 越界兜底，注释写明"CPU 孪生调试无法使用多核同步，可能导致 index 为未初始化的脏数据"。

### 1.3.7 host tiling（moe_init_routing_v2_tiling.cpp）

- L343-L370 `DoOpTiling`：`sortLoopMaxElement = ubSize / (4*2*4) / 32 * 32`（L350-L352，每 sort 元素 4B×(key+value)×(排 32 对齐系数)）；随后依次 Tiling4VBS/VMS/SortOut/SrcToDst/SrcToDstCapacity/GatherOut 六段。
- L377-L402 `GetTilingKey`：fullLoad→20000；`totalLength <= sortLoopMaxElement` 单核否则多核；dropPadMode 0/1 再分叉；regbase 且 expertNum<=阈值时切 hist 版 key（L384）——**五维正交决策树**。`context_->SetScheduleMode(1)`（L382）设置双队列调度模式。
- L404-L421 `GetWorkspaceSize`：sort 区 totalLength*4*2*3 + scatter 区 totalLength*4*2 + expertTokenFlag aivNum*2*4 +（regbase 加 expertNum*4）+ 16MB 固定余量。
- L425：`context_->SetBlockDim(aivNum)`——MIX_AIV_1_0 下 blockDim 就是 AIV 数。
- L437-L449 `Tiling4VBSOneCoreCompute`：全部字段填满（perCore==lastCore）——tiling 结构里 9 个字段一个都不能少填，kernel 会按核号取用。
- L451-L496 `Tiling4VBSMultiCoreCompute`：**核数取 4 的幂**（`pow(4, CeilLog4(needCoreNum))`，L454）——保证归并树整除；再对齐 32 边界调整 perCoreElements（L460-L468）；do-while 循环处理 `lastCoreLastLoopElements <= 0` 的极端退化（L471-L493），每轮 perCoreElements -= 32。
- L513-L519 `Tiling4VMSMiddleCompute`：`vbs needCoreNum <= MRG_LIST_NUM(4)` 则无需中间归并（needCoreNum=0）。
- L527-L566 / L568-L623 / L625-L680：三个 scatter/gather tiling 都是"行×列双切分"模板：先算 perCoreRows，再 `rowSize + colSize < UB` 判断整载（一次 loop），否则 baseMaxCols=MAX_COLS_ONE_LOOP 按行/列双向切。GatherOut 版 UB 只用一半（L646 `ubSize/2`，因为还要 buffer 双份）。
- L682-L703 `IsFullLoad`：fullload 的条件账本——totalLength 不超单核、cols 不超上限、dropPadMode==0，且 sort+other+expert+gather 四项空间后 `remainUbAfterSort > 0`。perCoreXRows 要 +2（L697-L698 注释："Max xRows need add 2 becauseof the left and right row may be another row"——排序后相邻行可能跨界）。

## 1.4 案例 39：moe-gating-topk-softmax（MoE 门控 softmax+topK）

代码总量约 4,141 行；本节实读约 1,550 行（perf.h 828 行全文 + k_fullload.h 464 行全文 + tiling_perf 259 行全文；e_k_fullload 474 行、tiling_e_k_full_load 310 行及入口/infershape 为扫描，覆盖率约 37%）。

### 1.4.1 算子定位

输入 gating[N,E]，输出 out[N,K]（topK 权重，softmax 后）、indicesOut[N,K]（expert 索引）、sourceRowsOut[N,K]（源行号 = expertIdx + i*E 展开式）。可选 finished 标志。三个 kernel 模板：Perf（按列宽三档分档的 Sort32+MrgSort 手搓 topK）、KFullLoad（k 维循环 + SoftmaxFlashV2/TopK 高层 API）、E_KFullLoad。

### 1.4.2 Perf 模板（moe_gating_top_k_softmax_perf.h）——纯手搓低阶 topK

- L36-L41：`MERGE_UNIT=128`、`MERGE_LIST_MAX_NUM=4`、`MERGE_TWO=0b0011`、`MERGE_FOUR=0b1111`——MrgSort 的 validBit 掩码。
- L43-L48：`ColRangeEnum` 三档（<8 / 8~64 / >64）作为**模板参数**（L50 `template <typename T, ColRangeEnum colRange>`），每档对应一套 Reduce/Sub/Div 实现，编译期三份实例。
- L111-L155 `ArithProgressionPerf`：不用 ArithProgression 指令，而是手写 8 元素头 + `Adds(dst[offset], dst, diffValue*offset, BLOCK_B32_SIZE, 1, {1,1,1,1})` 的**自加展开**——一次 Adds 把前面 block 加上偏移拷到后面，O(log) 展开。注意 L115-L117 手工 `FetchEventID(S_V)` SetFlag/WaitFlag。
- L157-L172 `ComputePhase0`：把三个 GatherMask 选择 mask 预写进 patternTensor：topKValuesMask（偶位选值）、topKIndicesMask（奇位选索引）、`(1<<k)-1`（选前 k 个）。**host 端 GenValuesMask/GenIndicesMask（tiling_perf.cpp L69-L85）按 `mask=(mask<<2)|1` 生成 0b0101… 型交错位图**——Sort32 输出 key/value 交错排布，GatherMask 用这种 mask 一次抽出值和索引。
- L207-L253 `ReduceMaxFP32Perf`：三档实现。<8：SetMaskCount(COUNTER) + BlockReduceMax（计数器模式，mask 传 MASK_PLACEHOLDER）；8~64：WholeReduceMax 一次搞定；>64：先按行抽 64 元素 DataCopy（`srcStride = colBytesAlign/8 - 8`），再用 `Max(dst, dst, src[i*64], 64, curRowsNum, {repStride=8, src1RepStride=colBytesAlign/8})` 逐 repeat 折叠到 64 宽，最后两级 BlockReduceMax（64→8→1）。**>64 的行内归约 = 转置折叠思路：以 8 行为一组竖着 Max**。
- L303-L332 `SubInlineBrcFP32Perf`：`Brcb(tmpBuffer, src1, ceil(rows/8), {1,8})`——把每行 max 广播成一行 8 个，再用 `src1BlkStride=0` 的 Sub 做**行广播减**（bigger than 64 档用 repeat 参数控制跳行）。
- L365-L376 `SoftmaxFP32Perf`：四步手搓 softmax——ReduceMax→Sub(广播)→Exp→ReduceSum→Div(广播)，全部向量指令无循环展开，配合 DuplicatePadZero（L408-L422，mask 位图把尾块补 0）。
- L453-L459 `SortFP32Perf`：`Sort32(dst, src0, src1.ReinterpretCast<uint32_t>(), colAlign*curRowsNum/32)`——按 32 元素为单位排序（value+index 交错）。
- L461-L583 `MergeSortFP32Perf` 族：**块归并树**。Copy（L461-L479）把 Sort32 交错结果抽成 4 条 32-元素序列；BlockMerge（L481-L499）`MrgSort(dst, srcList, {elementLengths={8,8,8,8}, validBit=0b1111, repeatTimes})`；>512 时前 512 + 尾部分别归并再 2To1（L501-L527，MrgSort 2 路 validBit=0b0011）。colAlign<=512 时不归并直接取前 32×4。
- L585-L599 `ExtractKFP32Perf`：GatherMask 用 pattern[0]/pattern[8] 从归并结果抽 topK 值/索引；`src0RepeatStride = 32*4*2/8 = 32`（每行跨 128 元素）。
- L601-L635 `UpdateIndices`：finished 处理——`Cast(bool→half→int)` 两级 Cast（bool 按 int8 存），`Muls(col)`，Brcb 广播，`GatherMask(pattern=(1<<k)-1)` 取前 k 个，`Max(src, src, tmp, curRowsNum*k)`——**finished=1 的行 indices 全部抬到 >= col（越界哨兵）**，下游可识别。
- L637-L658 `TopKFP32PerfPhase1`：k==1 且列<=64 时直接 WholeReduceMax(ORDER_VALUE_INDEX) 一条指令出 max+index（L643-L649）——特判捷径。
- L710-L747：sourceRows 计算：每行 `ArithProgression(sourceRowsOutLocal[i*k], base+i, row, k)`（L743-L744）——源行号 = tokenIdx + j*row 的等差序列，一条指令出 K 个。
- L92-L108 `Process`：**三段流水预载**——先 CopyIn(0)+ComputePhase0，循环体内 `Compute(i) → CopyIn(i+1) → CopyOutPhase0(i)` 交错（L101-L105），CopyIn 与 Compute/CopyOut 错峰。

### 1.4.3 KFullLoad 模板（moe_gating_top_k_softmax_k_fullload.h）——高层 API 版

- L24：`template <typename T, int32_t bufferNum>`——bufferNum 由 tiling key 决定单/双缓冲。
- L52-L65：bf16 时 gatingQueue 直接按 **float 大小**分配（省 cast 中转）。
- L91-L97：E 维循环（col 太大时按 ubFormer 切）：`ComputeBF16(...)` 每段做局部 softmax+topk（保持 kAlign+curColAlign 的运行窗口），段间用 `SoftmaxFlashV2<T,true,...>` 的 **isUpdate=true 增量模式**续传 max/sum（L200-L202），`Muls(outLocal, outLocal, expMaxTensor.GetValue(0), kAlign)` 把上一段 topK 结果按 exp(新max-旧max) 修正（L206）——**分块在线 softmax + 在线 topK 重标定**。
- L194/L252：outLocal 前 kAlign 段 `Duplicate(-1)` 充当 topK 的初始 heap（TopK 输入布局 = 前 kAlign 历史结果 + 后 curColAlign 新数据）。
- L218-L221：`TopK<float, true, false, false, TopKMode::TOPK_NORMAL>(out, indices, out, indices, finishedLocal, kAlign, *topKTilingData, topKInfoData, true)` —— **in-place**：dst 与 src 是同一块 UB 的不同区段（前 kAlign 输出、后段输入）。
- L295-L298 `ComputeOutBF16`：**NaN 检测**——`(sum & 0x7f800000)==0x7f800000 && (sum & 0x7fffff)>0` 判断 softmax 和为 NaN（全 -inf 输入），此时 indices 置 0..k-1（L294 注释）；half 版掩码 0x7f80/0x7fff（L338-L339）。
- L302-L305：finished==1 时 `Duplicate(indicesOutLocal, col, k)`——把索引置为 col（越界值，同 Perf 版思路）。
- L309-L311：`Muls(outLocal, outLocal, 1.0f/softmaxSum, k)`——注意用的是倒数乘法不是除法。

### 1.4.4 host tiling perf（moe_gating_top_k_softmax_tiling_perf.cpp）

- L44：MAX_COL=1024——Perf 模板能力上限。
- L118-L124 `IsCapable`：`col<=1024 && col%8==0 && k<=8` 或 `col<8`——不满足就走 e_k/k_fullload 兜底模板。
- L126-L153 `DoOpTiling`：colBytesAlign 按 fp32 8 元素对齐（L140）、colAlign 按 32 元素对齐（L66 注释"对齐成32个数处理"，Sort32 要求）；**两套对齐粒度并存**：colBytesAlign（softmax 计算用，8 对齐）与 colAlign（topK 排序用，32 对齐）。
- L160-L197：tiling key = 列三档 × dtype 九个 key，模板参数 ColRangeEnum 与之一一对应。
- L239-L256 `calcMaxRowInUb`：**迭代逼近**找 maxRow——从 ubOuter=1 起，`isBufferSizeEnough` 不过就 ubOuter++ 直到 UB 装下（L245-L254），最坏返回 0 触发换模板。账本（L217-L237）：rowIdxOut + finished*2 + general*6（注释列明六块：输入 x 两块、输出两块、通用缓存两块）。
- L258：`REGISTER_OPS_TILING_TEMPLATE(MoeGatingTopKSoftmax, ..., 1000)`——多模板注册框架（base/e_k/k_fullload/perf 各有优先级）。

## 1.5 案例 41：moe-init-routing-quant（路由 + gather 途中做对称/非对称量化出 int8）

代码总量约 3,739 行；本节实读约 900 行（入口 82 行全文 + gather_out 316 行全文 + gather_out_small_activate_row 232 行全文 + tiling 关键段 180 行；sort 系列（与案例 42 同构）为扫描，覆盖率约 24%）。

### 1.5.1 算子定位

与 42 相同的三表链（sort→srcToDst→gather），但 GatherOut 阶段在搬运时顺带做 `int8 = round(x*scale + offset)` 静态量化（scale/offset 是标量属性，不是动态 per-token）。TILING_KEY 1/3=单核排序、2/4=多核排序、3/4 另配"小激活行"gather 版本。

### 1.5.2 入口（moe_init_routing_quant.cpp）

- L36-L38：AIC 直接 return（同 42）。L53-L63：key 1/3→SortOneCore、2/4→SortMultiCore，else return（未知 key 直接退出而不是报错——坏味道，见第四节）。
- L72-L80：key 1/2 走 MoeGatherOut（激活行大），key 3/4 走 MoeGatherOutSmallActiveRow。三阶段各自独立 TPipe（L51/L65/L71）但**本案例没有 Destroy**（对比 42 每阶段都 Destroy）——三种 pipe 同时活着占 UB。

### 1.5.3 MoeGatherOut（moe_quant_gather_out.h）

- L24：`BUFFER_NUM = 1`（对比 42 gather 的 2——quant 链多两级 cast 缓冲，UB 更紧，牺牲流水深度换空间）。
- L92-L102 `CopyInIndices`：**SPLIT_K 模式的 indices 是 K 行二维结构**——`DataCopyExtParams{kTileLength, currentLoopRows*4, (n-currentLoopRows)*4}` 一次搬 K 个行带（srcStride 跳过其他核的行段，L96-L98）。
- L105-L117 `CopyIn`：`dstStride = (Align(colsTileLength,1)*sizeof(T) - colsTileLength*sizeof(T))/32`——**int8 输出对齐导致输入侧按 int8 对齐粒度预留 UB**（Align(x,1)=x 向 1 对齐其实是恒等，这里 Align 的第二参是 dtype size，即按 int8 尺寸算）。
- L119-L151 `Compute`：三级 cast 链——bf16 输入：Cast→float→Cast→half→Muls(scale)→Adds(offset)→Cast(int32, CAST_RINT)→`SetDeqScale((half)1.0f)`→Cast(half)→Cast(int8)（L127-L136）。**中间经 int32 再回 half 再下到 int8** 是因为 half→int8 的直接 cast 会饱和溢出问题，且 `SetDeqScale(1.0)` 启用硬件 dequant 缩放通道；float 输入只需 half 一级中转（L137-L141）；half 输入直接算（L142-L146）。**scale/offset 在 half 域做**——精度敏感场景要注意（见第四节）。
- L153-L186 `CopyOut`：`SetFlag/WaitFlag<MTE2_S>`（L168-L170）保证 indicesLocal 已就位；双层循环逐行逐 K 散写，`outIndex < activateRows` 才写（L176）——dropless 的 activeRows 截断；每条写前 `SetFlag/WaitFlag<S_MTE3>`（L178-L180）——**每条 scatter 单独同步**，代价大（小激活行版本没有这么密）。
- L230-L255 `Init`：SPLIT_N（按行切核，每核负责连续 token 行，x 全量可见）/ SPLIT_K（按 expert 维切核，每核看全 x 但只处理 K 的一部分，indices 用行带 DataCopy）双模式由 splitFlag 决定 GM 窗口（L230-L242）。
- L257-L313 `Process`：四层循环（kLoop → rowLoop → colsLoop），indicesLocal 一份在多 colsLoop 复用（L277-L290），尾 loop/尾 col/尾 K 全部显式单独写一遍——**不抽象尾处理函数，直接复制粘贴**（可读性差但避免函数调用开销的取舍）。

### 1.5.4 MoeGatherOutSmallActiveRow（gather_out_small_activate_row.h）

- L25：activateRows 很小时的变体——**按"输出行"组织而不是按"输入行"组织**：每核负责一段输出，从 expandDstToSrcRow 反查源行（L142：`inputOffset = indicesLocal.GetValue(row) % n * cols + ...`，%n 把 K 维折叠回 token 维）。
- L139-L145：每次 CopyIn 前 `SetFlag/WaitFlag<MTE2_S>` + `SetFlag/WaitFlag<S_MTE2>` 成对——**读 indices 的标量访问与随后发起的 DataCopy 之间的依赖要 S_MTE2 方向的 flag**（S 结果作为拷贝参数）。
- L190-L199 `CopyOut`：输出偏移直接 `outOffset = (loop*perLoopRows+row)*cols + ...` 顺序写——不需要 scatter，走连续写，比大激活行版本的逐条 scatter 快得多。
- L156-L187 `Compute`：与大版本相同的三级 cast 链。

### 1.5.5 host tiling 关键段（moe_init_routing_quant_tiling.cpp）

- L18-L19：`SPLIT_N=0 / SPLIT_K=1`；L34：`SPLIT_K_THRESHOLD=512`（N*K 超阈值切 K 维）。
- L313-L314：`sortLoopMaxElement = (ubSize - aivNum*32) / (4*2*4) / 32 * 32`——注意分子**减 aivNum*32**（每核预留 32B 同步区，与 GetWorkspaceSize 里 coreSyncWorkspaceSize 对应，L338-L339）。
- L349-L350：`SetBlockDim(aivNum); SetScheduleMode(1);`——注释"涉及核间同步的算子必须设置 schedule_mode 为 1，独占全核"。
- L489-L546 `Tiling4GatherOutComputeSplitK`：perCoreK = ceil(k, aivNum)（K 维切核）；`while (perLoopMaxRows <= 0) { kFactor /= 2; 重算 }`（L518-L526）——**K 因子减半迭代**直到 UB 能装下，不报错而是自适应收缩。
- L556-L585 `Tiling4GatherOutComputeSplitN`：同款 kFactor 减半循环（L572-L576）；`maxColsOneLoop = min(MAX_COLS_ONE_LOOP/4, cols)`——quant 版 UB 按三份中转缓冲预算，故列上限除 4。
- L607：还有第三种 SPLIT_ACTIVATE_ROW 模式（对应 small_activate_row kernel）。

## 1.6 案例 43：moe-token-permute（token 排序重排）

代码总量约 3,657 行；本节实读约 800 行（入口 83 行全文 + index_copy 247 行全文 + index_copy_spilt_d 249 行全文 + tiling 关键段 180 行；sort 系列（与 42 同构）为扫描，覆盖率约 22%）。

### 1.6.1 算子定位

输入 tokens[N,C]、indices[N,K]（int64，可 1D/2D），先把 indices int64 排成 int32（两轮排序：第一轮按 indices 值排（MoeSortOneCore/MultiCore<int64>），第二轮**把 int64 排序结果再按 int32 排一遍**——GENRAL_OP_IMPL L35-L38 传 `sortClass2<int32_t>`，`op2.Init(sortedIndices, sortedIndices, ...)`——因为 int64 的低 32 位部分不能直接参与 Sort32），输出 permuteTokens[numOutTokens,C] 与 sortedIndices。TILING_KEY 1~8：单/多核 × SpiltD × numOutTokens 位。

### 1.6.2 入口（moe_token_permute.cpp）

- L29-L42 `GENERAL_OP_IMPL` 宏：三阶段（排序 int64 → 排序 int32 → index copy）+ 各自 pipe Destroy；indexCopyClass 的模板参数（DTYPE_TOKENS, bool）通过 `__VA_ARGS__` 透传。
- L65-L81：8 个 key 全展开，无 else 兜底（未知 key 静默跳过——同 41 的问题）。

### 1.6.3 MoeindexCopyOp（moe_index_copy.h，常规版）

- L44：`TQueBind<VECIN, VECOUT, 1> copyInQueue`——tokens 纯搬运无计算，bind 队列。
- L114-L135 `CopyOut`：双层循环（token × topK）逐条 scatter：`DataCopyPad(dstGm[indicesValue*cols], inLocal[tokensId*colsAlign], params)`——注意 src 索引用 **colsAlign**（UB 里的对齐行宽）而 dst 索引用 **cols**（真实行宽），一 一错位就会全错（常见踩坑点）。ifNumOutTokens 时 `indicesValue < numOutTokens` 才写（L122-L126）。
- L176-L194：前核/尾核双字段组（frontCore/tailCore 各自一套 loop/last 字段，offset = coreCalcNum*blockIdx 或前核总量+尾核偏移）。
- L204-L210：DataCopyExtParams 全部在 Init 里**预构造存成员**（indicesCopyParams/indicesCopyLastParams/tokenCopyParams/...，L87-L91），Process 里直接引用——避免热循环里重复构struct。
- L219-L231：主循环节奏 `CopyInIndices → SetFlag/WaitFlag(MTE2_S) → 内层 CopyIn/CopyOut ×N → FreeTensor → SetFlag/WaitFlag(S_MTE2)`——**indices 生命周期两向同步**：MTE2→S（读值前）、S→MTE2（释放后允许下一轮覆盖）。
- L232-L242：尾 loop 单独抄一遍，尾 batch 用 tokenCopyLastParams。

### 1.6.4 MoeindexCopySpiltDOp（moe_index_copy_spilt_d.h，cols 超大版）

- L94-L133 `CopyInAndOut`：单 token 拆 oneTokenMoveTimes 次搬运（每段 oneTokenOnceMove 元素），先 Alloc/EnQue/DeQue 立即取用再 scatter 到 K 个目标——**冷路径：每 token 每段都要过一遍队列**（吞吐低但 UB 只要一份段大小）。
- L100：`copyInQueue.DeQue<T>()` 直接丢弃返回值立即用——bind 队列的同步语义靠 EnQue/DeQue 配对，不靠数据实际流经。
- L227/L238：`PipeBarrier<PIPE_MTE2>()` 而不是 SetFlag/WaitFlag——MTE2 内部顺序依赖用 barrier 而非硬事件（读 indices 后马上要用值，无需 S 核介入）。
- 尾 token 段（L114-L132）与正常段重复展开。

### 1.6.5 host tiling 关键段（moe_token_permute_tiling.cpp）

- L32-L38：MAX_COLS_ONE_LOOP=16376（~16K 元素）、MAX_INDICES_NUM=512（topK 上限，L330 校验）、DATA_MOVE_ALIGN=512、SORT_LIMIT_LENGTH（L339：totalLength 超限直接报错——排序算子的硬上限，不做自适应）。
- L346-L348：`numOutTokens = (<=0) ? numOutTokens + totalLength : ...; min(totalLength); max(0)`——**Python 风格负数回绕**（-1 表示砍掉最后一行）。
- L420-L421：sortLoopMaxElement 公式与 41 完全相同（含 -aivNum*32 同步预留）。
- L550-L639 `Tiling4IndexCopyCompute`：核心是"整 token 进 UB"与"切 D"的判据——`ubLeft >= BUFFER_NUM * oneTokenBtypeSizeAlign32`（L582）装得下两份 token 就整 token 搬（onceUbTokenNums 尽量多，再算 indices 剩余空间），否则 oneTokenOnceMove 按 `FloorAlign(ubLeft/2, 512)/tokenBtypeSize` 切 D（L596）并 `tilingKey_ += SPILT_D_MODE`（L599）。`numOutTokens != n*topK` 时 `tilingKey_ += ENABLE_NUMOUTTOKENS`（L557-L559）。
- L638：`aivNum = max(aivNum, numBlocks)`——indexCopy 阶段需要的核数可以反超 SetBlockDim 的默认值（实为取大，确保足够）。

## 1.7 案例 44：moe-token-unpermute（permute 的逆操作 + probs 加权求和）

代码总量约 1,296 行（最小案例）；本节实读约 550 行（kernel.h 354 行全文 + tiling.cpp 130 行关键段 + 入口；infershape/def 为扫描，覆盖率约 43%）。

### 1.7.1 算子定位

`out[token] = Σ_k probs? probs[token*K+k] * permutedTokens[sortedIndices[token*K+k]]`——把 permute 后的 expert 输出按 sorted_indices 还原回 token 顺序并加权合并。三模板参数：T1=tokens 类型、T2=indices 类型（int32/int64）、T3=probs 类型、bool PROBS。

### 1.7.2 kernel（moe_token_unpermute.h）

- L22：`template <typename T1, typename T2, typename T3, bool PROBS>`——比 37 的 (T, TS, ISBIASEXIST) 更细，三个 dtype 独立。
- L95-L98：尾块处理直接改成员：`if (tokens_core_remain > 0 && blockIdx < remain) { tokens_core_length += 1; tokens_splited_remain += 1; }`——前 remain 个核各多一行，**用 in-place 修改 tiling 值的方式统一后续逻辑**，不用到处 if。
- L100：`hidden_splited_length_align512 = (x + 511) & ~511`——按 512B 对齐 UB buffer（一次拷 512B 粒度减少 MTE2 次数）。
- L106-L131：输入/输出的 block_offset 计算（前核多 1 行时的偏移公式），输入按 topK 行计、输出按 hidden_size 行计，两套公式。
- L195：`#pragma bisheng auto_sync parallel` **毕昇编译器自动并行 pragma**——把 `for (out_token_idx...)` 循环交给编译器自动插入同步，官方代码中很少见的写法（对比：多数案例手写 SyncAll/CrossCore flag）。
- L220-L262 `CalPartOutToken`：单 token 单 hidden 分段的累加——第一个有效 token 用 CopyTokenIn+CalFirstToken（Muls 概率），无效（idx>=numOutTokens 或 prob==0）时 `Duplicate(token_tensor0, 0)`（L243）兜底清零；后续 token 逐个 Add（L246-L259）。
- L232/L250：`needCopyIn = acl_token_idx < num_out_tokens && prob_value != 0`——**两个跳过条件**（越界哨兵 + 零概率剪枝），零概率连拷贝都省了。
- L271-L276：`if (likely((h_length*sizeof(T1)) % BLOCK_SIZE == 0)) DataCopy else DataCopyPad`——**32B 对齐走免 pad 的 DataCopy 快路径**，`likely()` 提示分支预测。
- L282-L300 `CalFirstToken`：非 float 类型 Cast 到 token_tensor0（float 累加域）；float 类型直接 `DataCopy(token_tensor0, tokensLocal, byteAlign32/4)`——**byteAlign 的 DataCopy 会多拷对齐尾巴，但后续 Muls/Add 只算 h_length 就不受影响**。
- L302-L325 `CalToken`：非 float 用第二缓冲 token_tensor1 做中转（Cast→Muls→Add），float 直接在拷入 tensor 上 Muls 后 Add——**float 路径零中转**。
- L140-L145：非 float 输入才 InitBuffer 两块 float 中转（+256B 余量在 temp_buffer0，L141）——模板参数驱动 UB 布局。
- L340-L341：`EnQue` 后立刻 `DeQue`——同一核内无实际跨核排队，纯走一遍队列同步语义保证 CopyIn 数据就绪。

### 1.7.3 host tiling（moe_token_unpermute_tiling.cpp）

- L230-L241：tiling key 位段注释直接写在源码里——第 0 位 probs 有无、1-2 位 dtype、3-4 位 probs 混合精度。
- L323-L344 `TilingCompute`：流程化七步——InputParamCheck→Init→SetCoreNum→TilingHiddenSize→SetBufferNum→ComputeRemainMemerySpace→TilingToken→SetTilingKey→SetTilingData→DebugPrint。**param 结构体贯穿全流程**，比散落成员变量清晰。
- L341：`workspaces[0] = ascendcPlatform.GetLibApiWorkSpaceSize()`——只申请库 API 需要的 workspace，不自建。

---

**MoE 系 7 案例全部完成。进入 quant 系 4 案例。**

## 2.1 案例 24：dynamic-quant（per-token 动态量化，对称/非对称 + smooth + MoE 分组版）

代码总量约 4,618 行；本节实读约 1,150 行（base.h 287 行全文 + 主模板 286 行全文 + moe 版 338 行全文 + 入口 84 行全文 + tiling 关键段 120 行；single_row/multi_row/db/large_shape 变体为扫描，覆盖率约 25%）。

### 2.1.1 算子定位

`y = int8(x * smooth / scale)`，scale 按行动态求（对称：255/|x|_max，非对称：(max-min)/255）；输出 y（int8/int4）+ scale（+offset）。7 个 kernel 模板按形状/特性分档。

### 2.1.2 基类 DynamicQuantBase（dynamic_quant_base.h）

- L23-L48 常量表：`DYNAMIC_QUANT_INT8_SCALE=255 / INT8_SYM_SCALE=127 / INT8_OFFSET=127`、int4 对应 15/7/7、`EPSINON=1e-12`、`MAX_VALUE_NUM=8`（一次处理的 scale 数 = 8 个 float = 32B）。
- L77：tempCastUb 按 `(sizeHalfLen+63)/64*64*4` 分配——**按 repeat(64 float) 对齐的中转区**。
- L88-L105 `DuplicateConst()`：对称模式下把 127.0 / 1/127.0 预 Duplicate 进 quantTemp 的四个区段（constScale/constInvScale/scaleTmp/brcbTmp，各 8 float）——**把标量常数广播成向量常量存 TBuf，热循环里直接用**（避免每行重复 Duplicate）。
- L120-L154 `InitParams()`：isAsymmetrical 由 `offset != nullptr` 判（L123-L125）——**用可选输出指针判模式**；sizeHalfLen 按 16 对齐（L139），rightPadding>0 时 isPad=true；int4 输出 outAlignLen 按 64 对齐（int4 两个一字节，L144-L148）。
- L184-L202 `GetScale/GetScaleAndOffset`：对称 `scale = 127/max`；非对称 `scale = max((max-min)/255, EPSINON)`、`offset = 127 - max/scale`——**offset 的符号约定：x*scale+offset 在 [-127,127]**。
- L204-L231 `ReduceMaxInplace(float)`：**原地归约**——`Max(src, src[64], src, 64, reps-1, {dstRepStride=8, src1RepStride=0})` 把每 64 元素块折叠进前 64 个（跨块重复 255 上限分段处理 L212-L221），尾块单独 Max（L224-L227），最后 `WholeReduceMax(src, src, mask, 1, 8, 1, 8)` 出单值。**省掉独立输出缓冲，src 既是输入又是输出**（反复自折叠）。

### 2.1.3 主模板 DynamicQuant（dynamic_quant.h）

- L46-L53：smooth 只拷一次进 smooth_buf_（TBuf，常驻 UB），整核循环复用——**smooth 是 per-channel 常量，一次 Load 全程用**。
- L56-L62：`DuplicateConst()` 在循环外调用一次；`for i < loopCnt` 用 multiRowNum 整块跑，尾块 remainRow 单独跑一次（L60-L62）。
- L148-L191 `Compute()`（对称版，逐行循环）：
  - L162-L171：Cast→(Mul smooth)→Abs→ReduceMaxInplace——注意 Abs 后直接原地归约。
  - L172-L177：`Div(temp, constScale, temp, 8)` 得 scale=127/max；V_S 事件后 GetValue；**`scaleLocal.SetValue(i, 1/scale)`——存的是倒数**（反量化用），而 Muls 用正 scale。
  - L180-L186：量化五连——`Cast(tempInt32, tempFp32, CAST_RINT)`（float→int32）→`SetDeqScale(1.0)`→`Cast(tempHalf, tempInt32, CAST_ROUND)`（int32→half）→`Cast(outLocal, tempHalf, CAST_TRUNC)`（half→int8）。**走 int32 中转再 half 再 int8 是昇腾向量指令的固定套路**（int8 直 cast 精度/溢出不可控；CAST_RINT 先四舍五入到 int，CAST_TRUNC 再降位防二次舍入）。
- L193-L242 `ComputAsymmetric`：ReduceMax/ReduceMin 两次归约→GetScaleAndOffset→`Muls(back_scale)`（注意 back_scale=1/scale，而 scaleLocal 存 scale 本身——**对称版存倒数、非对称版存正数**，反量化方向相反）→Adds(offset)→同款五连 cast。
- L244-L269 `CopyOut`：int4 时 `blockLen >>= 1`（L253-L254）——**int8 数组里装 int4，GM 侧长度减半**；scale 用 `{1, multiRow*4}` 单维拷（L261-L262）。
- L77-L102：head/tail core 的 GM 窗口公式（headCoreNum 个核处理 rowPerHeadCore 行，其余 rowPerTailCore 行），scale/offset 窗口按行数不是按元素数。

### 2.1.4 MoE 分组版 DynamicQuantMoe（dynamic_quant_moe.h）

- 新增输入 group_index（int32 累积分组表，如每 128 行换一组 smooth）。L103-L111 `GroupCopyIn`：整张 group 表一次进 UB（alignGroupNum 对齐 Pad）。
- L113-L123 `GetSmoothIndex`：从当前 smoothIndex 起线性扫 group 表找第一个 `groupNum >= realRowNum` 的组——**smooth 组切换是顺扫**（组表有序，行号单调递增），均摊 O(1)。
- L183-L195 `Compute`：每行检查 `if (groupValue < realRowNum)` 换组：FreeTensor 旧 smooth → GetSmoothIndex → SmoothCopyIn（新 smooth 立即 Alloc/DeQue 同步）→继续算——**在行级 Compute 循环里内联切换 smooth**，smoothQueue 生命周期跨行管理（L190 Free 旧、L194 DeQue 新）。
- L147：SmoothCopyIn 里 `PipeBarrier<PIPE_ALL>()`（L147）——GM 拷入后马上 Cast，跨 pipe 全屏障。
- 注意 moe 版 smoothQueue 的 buffer 按 float 分配（L68），SmoothCopyIn 里先拷 T1 到 smooth_buf_ 再 Cast——与主版 smooth_buf_ 用法相反。

### 2.1.5 入口与 tiling

- 入口 L23-L27：`KERNEL_LINKAGE` 宏——CPU 孪生调试时 kernel 改 static。
- L57-L59：`GetBlockIdx() >= coreNum` 直接 return（tiling 给的核数可能小于物理核）。
- L62-L83：8 个 TILING_KEY：0/1 常规、2/3 DB、6 large_shape、7 moe、8 moe_large_shape、10 multi_row、100 single_row。
- tiling L405-L413：**大形状判定**——`ubAvail = maxUseUbSize / ubPerRowNew`；ubAvail==0 时切行内循环（`innerLoopEle = maxUseUbSize / BF16_DB_SMOOTH_UB_SIZE / 64 * 64`，L410，按 DB 两份 smooth 预算），`innerLoopTimes/Tail` 记录行内切分。
- L432：`multiRowNumHeadCore = min(COMPARE_INT, ubAvail, rowPerHeadCore)`——一次处理的行数取 UB 可容行数与行数的小者。
- L152-L162：tiling key 决策树——groupNum>0（moe 版）→innerLoopTimes>0 再分 moe_large/moe；否则 large/常规，再按 useDb 分 db 档。

## 2.2 案例 23：dequant-swiglu-quant（反量化→SwiGLU→量化 三合一融合）

代码总量约 6,228 行；本节实读约 1,300 行（入口 415 行全文 + 主基类 700 行核心段 + tiling 关键段 60 行；static/dynamic 系列 hpp 变体与 swi_glu_tiling.h 为扫描，覆盖率约 21%）。

### 2.2.1 算子定位

`y = quant(swiglu(dequant(x, wScale) + bias, actScale))`。x 是 GMM 的 int32 输出（或 bf16/fp16 直通），weightScale per-channel、activationScale per-token、bias 可选、quantMode 0=静态（quantScale 定值/per-channel）、1=动态（现算 per-token scale）。输出 int8 y + 动态 scale。两套 kernel 族：老 SwiGluTilingData 族（key 10000~30013）与新 DequantSwigluQuantBase 族（key 100000000 系，支持 groupIndex 分组）。

### 2.2.2 入口（dequant_swiglu_quant.cpp）

- L32-L59：新族 key 编码注释——`HAS_GROUP(100000000) + QS_OFFSET(100)*QS_dtype`、bias dtype ×1000；L57-L59 `..._GR = 110000000` 是 cut-by-group 变体。
- L61-L65：签名带 groupIndex 输入（无组时 groupIndex 传的是占位）。
- L77-L232：int32 x 分支下 16+ 个 key 全展开；L161-L184 **WITHOUT_GROUP 用 TGroup=float 当"无组"哨兵**（L164 注释 "DTYPE_GROUP_INDEX == float mean have no groupIndex"），bias/quantOffset 传 nullptr。
- L362：bf16 分支同样排除 3003/3113 架构（同案例 37）。
- `GET_TILING_DATA_WITH_STRUCT(DequantSwigluQuantBaseTilingData, ...)` 与老族 `SwiGluTilingData` —— **两个不同 tiling 结构并存**（新族字段更多）。

### 2.2.3 主基类 DequantSwigluQuantBase（dequant_swiglu_quant.h）

- 模板五参：`<TXGm（int32/bf16/fp16 直通类型）, TBias, TGroup, TQuantScale, TYGm>`（TEMPLATE_DSQ_ARGS 宏，L127 展开）。
- L101：`xActQueue_ DB_BUFFER=2`——x 与 activationScale **共用一个队列**：xActLocal 一块 UB 前段放 x、后段（TBufActSclInOfs_ 偏移）放 actScale（L319-L342 CopyInXAct 两次 DataCopyPad 到同一 tensor 的不同区段，`ReinterpretCast<float>` 复用）——**一队列两数据**减少队列数。
- L155-L156：`actOffset_ = actRight * UbFactorDimy; gateOffset_ = UbFactorDimy - actOffset_`——act/gate 前后位置由 actRight 属性决定（0=act 在前，1=act 在后）。
- L159-L179 UB 账本：xActQueue 按 `(UbSingleOutSize*SWI_FACTOR + UbFactorDimx*BLOCK_ELEM)*4`（x 两倍宽 + scale 每 token 8 float）；outQueue 按 `UbSingleOutSize + UbFactorDimx*4 + 32`（y + scale 尾段）；tmpBuf2 只在 swigluMode==1 时分配（gather offset + clamp 临时）。
- L182-L212 `Process()`：组循环——speGroupType==0 时 groupIndexGm[groupIdx] 是每组行数；==1 时 `[groupIdx*2]` 是组号、`[groupIdx*2+1]` 是行数（稀疏组表）。`realDimx_<0` 保护为 0 跳过；**speGroupType==1 且遇到异常值直接 break**（L208-L210 注释）。
- L215-L228 `ProcessSingleGroup`：**核内再分块**——blockDimxFactor = ceil(realCount/maxCoreNum)，尾核拿 blockDimxTailFactor。注意这与多数算子"host 分核"不同：**组内分核在 kernel 里做**（host 只给 maxCoreNum 与组表），因为每组行数运行时才知道。
- L345-L400 `ComputeDequant`：int32 x 时：bias 先按 int32 加（L355-L363，CopyReshape 把 [1,2H] bias 复制成 [proDimsx,2H]，`{dstRepStride=2H/8, srcRepStride=0}` 广播）；再 Cast x→float；Mul weightScale（广播）；Mul activationScale（`{src0RepStride=2H/8, src1RepStride=1}` 行广播，L380-L381）；非 int32 bias 时 float 域再加 bias（L389-L398）。**顺序：int32 bias 在 int 域加（省一次 cast），float bias 在 dequant 后加**。
- L402-L443 `ComputeSwiGLU`：普通模式用 `SetMaskCount + SetVectorMask<float, COUNTER>(UbFactorDimy)` + `Copy<float,false>`（计数器 mask 的 **Copy 指令做 [proDimsx,2H]→两份 [proDimsx,H] 的跨步抽取**，dstRepStride=H/8、srcRepStride=2H/8，L419-L426）；swiglu = act * sigmoid(act)：`Muls(-1)→Exp→Adds(1)→Div→Mul(gate)`（L430-L439）。
- L594-L603 `CreateOffsetLocalTensor`：swigluMode==1（特殊 gate 交错布局）时 `ArithProgression(xOffset, 0, 8, len)` 生成 Gather 索引表（步长 8 float=2 个 gate 元素间隔）——**用 Gather 抽交错 act/gate**（L613-L614：`Gather(tmpUbF32Act, xLocalF32, xOffsetU32, 0, n)` 与 offset 基址 4 取另一路）。
- L606-L638 `SwiGluGate`：先 Mins/Maxs clamp（±clampLimit）、Adds gluBias，再 sigmoid 链——注意 gate 与 act 共用 tmpUbF32 前/后两段，xLocalF32 被征用做 sigmoid 中间量。
- L568-L591 `ComputeReduceMax`：与 24 的 ReduceMaxInplace 同款原地折叠（dstRepStride=0 折进首 64 元素）。
- L641-L699 `DynamicQuant`：三步归约（行内 ComputeReduceMax→`WholeReduceMax(…, proDimsx, srcRepStride=UbFactorDimy/64*8)` 跨行抽 64 对齐首元素→`Muls(scaleOut, ..., DYNAMIC_QUANT_FACTOR)` 得 scale=max/127）→`Brcb(outLocal, scaleOut, blockCount, {1, MASK_BLK_STRIDE})` 把 scale 广播→`Copy` 计数器展开成 [proDimsx,H]（`{1,0,H/8,1}` 行间复制同一 scale）→`Div(tmpUbF32Act, tmpUbF32Act, tmpUbF32Gate)`——**除法而不是乘倒数**（scale 已经存 scaleOut 给反量化用）。
- L663-L665：outLocal 一块 UB 前段 int8 y、后段 float scale（`outLocal[UbSingleOutSize_ * sizeof(int8_t)/sizeof(float)]`）——y 和 scale 同队列一次出。
- L702-L748 `StaticQuant`：quantIsOne 时 Muls(quantScale)+Adds(quantOffset)；per-channel 时 Copy 广播 scale 后 **Div + Add**（注意 offset 是加法语义）。
- L751-L760 `CastFloatToInt8`：与 24 同款 RINT→int32→SetDeqScale(1)→ROUND→half 链。

### 2.2.4 host tiling 关键段（dequant_swiglu_quant_tiling.cpp）

- L542-L563 `CountTilingKey`：key = HAS/NO_GROUP + QS_dtype*100 + BIAS_dtype*1000；cutGroup 条件——speGroupType 且 groupNum>=64 且 inDimx/groupNum 小（每组 token 少）→ `TILING_KEY_CUT_GROUP`，此时 maxPreCore=min(coreNum, inDimx)。
- L565-L584 `CountMaxDim` 的注释**直接给出完整 UB 账本**（x/act_scale/weight_scale/quant_scale/y/scale/tmp 七项 + 可选 bias/clamp/gather 三项 + db=2 + reserve 1024B）——文档化内存布局，值得学。

## 2.3 案例 22：dequant-rope-quant-kvcache（反量化→RoPE→量化→写 KVCache 四合一）

代码总量约 2,379 行；本节实读约 720 行（kernel.h 720 行核心段全文；入口/tiling/infershape 为扫描，覆盖率约 30%）。

### 2.3.1 算子定位

输入 QKV 拼接张量（int32 量化值或 bf16/fp16）+ cos/sin + indice（cache 写入位置）+ per-channel weightScale/bias/actScale + quantScale/Offset，输出：Q/K 反量化后做 RoPE（可选再输出 fp 版），K/V 反量化后按 per-channel quantScale/offset 量化成 int8 写入 kCache/vCache（PA 模式按 indice 散写，普通模式按 batch*cacheSeqlen 定位）。

### 2.3.2 关键实现（dequant_rope_quant_kvcache.h）

- L948-L965：队列布局——q/k/v 三个 VECIN 双缓冲队列 + cos/sin 单缓冲 + scaleK/scaleV/offsetK/offsetV/bias/ws 全部 **TBuf 常驻**（整个核生命周期只拷一次，L240-L259）+ as/indice 双缓冲 + 三组 VECOUT 双缓冲。**七件参数常驻 UB**，主循环只搬数据。
- L244-L259：int32 输入时一次性把 ws/bias 全量拷进 UB 并切片：`qWsUb = wsUb; kWsUb = wsUb[qHiddenSize]; vWsUb = wsUb[qHiddenSize+kHiddenSize]`——**一份连续 UB 三个 view**。
- L273-L274：`OFFSET_OVERRIDE` 系数——bf16/fp16 bias 时偏移按元素数×2 折算（ReinterpretCast<float> 后 4B 视角与 2B 视角错位），**用常量系数修正 view 偏移**而非单独 cast。
- L264-L268：bias 是 bf16/fp16 时先 Cast 成 float 存回同一段 UB（ReinterpretCast<float> 原地覆盖）。
- L286-L294：DataCopyExtParams 预构造——Q/K/V 三个参数的 srcStride 分别是"另两段宽度"（从拼接张量里隔段抽 Q、抽 K、抽 V，blockCount=OnceUBMaxS 行）。
- L295-L303：indice 的 blockLen 在非 PA 模式下 `min(OnceUBMaxS, batch-bOffset)`——**防止越过 batch 尾部读越界**。
- L305-L327：主循环仅 coreCalcSLoop-1 次满载 + 1 次尾载，**尾载前重新构造全套 DataCopyExtParams**（blockCount 换成 lastNum）——把"尾块"压缩到最后一轮，用参数替换而不是分支。
- L305-L337 主循环后 L332-L337：`GetTPipePtr()->ReleaseEventID<HardEvent>(...)` ——**显式归还所有事件 ID**（FetchEventID 的逆向操作），长生命周期 kernel 防事件耗尽。
- L427-L435：`if (hiddenSize > ROPE_LAST_DIM_SPLIT*oneRepeatNum || repeatStride > MAX_UINT8 || onceS > MAX_UINT8)`——**repeat 参数超 uint8 上限时降级为逐行循环**；否则用 `{1,1,repeatStride,repeatStride}` 的多维 repeat 一次 Muls 完成"整批 sin 取负"。
- L436-L439：`firstS = sCoreOffset % seqlen`、firstStepSeq/seqLoop/lastStepSeq——**cache 按 batch 边界切分**：一次搬入的 onceS 行可能横跨多个 batch 的 cache 段，写入时按 batch 段拆分（L754-L763 三段式写入：首段、整 batch 段、尾段）。
- L478-L513 RoPE 旋转：标准 rotate_half——`kOut = x[...,half:] * (-sin[..]) ; kIn = x[..., :half]*cos`（前半乘 -sin 与后半交换位置相乘），再相加。**快路径**（halfSize<=oneRepeat && kvHeadNum==1 && repeat 参数合法）用 `SetVectorMask(halfSize)` + Mul 的 repeat 维度做 [onceS] 行批量；慢路径双层 for 循环逐行逐头。sin 取负 L429 `Muls(..., -1.0, halfSize)` 逐行或 L432-L434 repeat 批量。
- L516-L522：float 计算域统一——COSTYPE 是 float 时直接 Add；否则先 Add（fp16 域）再 Cast 回 tmpBufFP32——**RoPE 在 fp16 域做（省 cast），quant 在 fp32 域做**。
- L524-L534：ifKVout 时 fp 版 K 直接输出（V_MTE3/MTE3_MTE2 手工事件对），**输出用完才 SetFlag 放行下一次复用**。
- L541-L573 K quant：per-channel 除法——快路径 `Div<float,false>(..., onceS, {1,1,1,repeatStrideF,repeatStrideF,0})` 多行一次；慢路径逐行。offset 可选 Add。
- L576-L587 int8 落地：**fp32→int16(CAST_RINT)→half(CAST_NONE)→int8(CAST_NONE) 三级链**——与 24/23 的 int32 中转不同，这里用 int16 中转（fp32 Div 后值域小，int16 够用且省一半 UB）。
- L341-L360 `copyOutcache`：PA 模式 `index>=0` 才写（负数表示该 batch 不写 cache），`vCacheGm[index*kvHeadNum*hiddenSize]` 按 indice 散写；普通模式 `(bOffset+bIndex)*cacheSeqlen + index + sIndex` 组合定位——**cache 是 [batch, cacheSeqlen, kvHeadNum*hiddenSize] 布局，写位置 = batch 基址 + indice（本 batch 起始位置）+ 段内偏移**。
- L752：`WaitFlag<MTE2_S>` 在写 cache 前才等 indice——**indice 的消费延迟到最后一刻**，与主计算重叠。

## 2.4 案例 48：quant-batch-matmul（int8/int4 批量矩阵乘 + 反量化，大件）

代码总量约 17,066 行；本节实读约 1,300 行（pertoken kernel 596 行全文 + basic_tiling 关键段 690 行；v3_tiling 1549 行、op_api quant_matmul_v3 1000+ 行、其他 kernel 变体（bf16_opt/pertoken_opt/ajb 等）为扫描，覆盖率约 8%（核心逻辑已覆盖 tiling 决策与 pertoken 主链））。

### 2.4.1 算子定位

`y = dequant(x1_int8 @ x2_int8^T + bias, scale[perTensor/perChannel], pertokenScale[perToken])`。输出 fp16/bf16/int8。支持 ND/NZ、A8W8/A8W4、perTensor/perChannel×perToken 组合、bias 四种 dtype、MC2 通信融合复用。kernel 侧是 **Cube(Iterate)→GM int32→Vector 反量化** 的典型 MTE 往返结构；host 侧 basic_tiling 是**纯标量建模的 L0/L1/L2 分级搜索**。

### 2.4.2 kernel：BmmDequantPertoken（quant_batch_matmul_v3_pertoken.h）

- L30-L31：8 参模板 `<xType, wType, fFormat, wFormat, scaleType, yType, aTrans, bTrans, isAllAiv>`；L24-L29 注释警示：**MC2（matmul_all_reduce）也复用本类，改接口要查联动文件**。
- L39-L40：`blockIdx_ /= GetTaskRation()` —— MIX 任务的 AIV 核号折算（同案例 30）。
- L43：`blockIdx_ >= usedCoreNum_ || GetSubBlockIdx() == 1` 双重短路——subblock 1 直接不干活（Cube 单 subblock 场景）。
- L77-L79：`m_ <= baseM_` 时 weight `SetL2CacheHint(CACHE_MODE_DISABLE)`——小 M 无复用，禁 L2（同 30）。**注意判的是 m 不是 n**（B 矩阵复用度取决于 M 方向遍历次数）。
- L94-L96：`singleOffset = Max(singleTimeM, baseM) * Max(singleTimeN, baseN) * sizeof(int32); mm.SetWorkspace(workSpace + blockIdx_*singleOffset, singleOffset)`——**每核独立 matmul workspace 段**，kernel 内自己切，host 只给总大小。
- L106-L122 `Process`：三维网格索引换算 `mCoreIndx = (blockIdx % divideBatchcoreNum) % mDim`（注释"必须沿着 N 轴方向输出"——batch 外轴、M 中轴、N 内轴的布局让同 batch 的核连续）；尾块 `singleCoreMUpdate` 逐维收缩。
- L124-L138：三层循环 batch×mLoops×nLoops，`MMDequantCompute(singleM, singleN)`，m/n 尾块单独算 singleM/singleN。
- L142-L151：`CMatmulType = MatmulType<TPosition::VECIN, ND, int32_t>` + 注释（L148-L149）："the tpos of ctype must be ub given by mm api when iterate<false>, but actually we can move data to gm then to ub" —— **用 VECIN 的 cT 骗过 matmul API 的落点检查，实际 mm.GetTensorC() 拿到的是 GM tensor**（ Iterate<false> 直写 GM）。
- L365-L374 `MMCompute`：`mm.SetTail(singleM, singleN, singleCoreK_); SetTensorA(xGm_[offsetA_], aTrans); ...; mm.template Iterate<false>()`——**Iterate<false>：同步模式，一次 Iterate 出完整 singleM×singleN 结果到 GM**（不走 API 内部 double buffer 的异步轮转）。
- L251-L304 `CalcOffset`：ND/NZ × trans 四种组合的 offset 公式全展开（NZ 的 m1,k1,k0,m0 / k1,m1,m0,k0 注释直接标在 case 里，L264/L270/L282/L287）——**int8 NZ 的块内布局公式是易错点**，BMM_BLOCK_NUM(16)/K0_INT8(32) 两级分块。batch 维用 `% batchA_ / % batchB_` 实现 broadcast batch（A/B batch 数不同时循环取模）。
- L306-L361 `CalcMAxisOffset/CalcNAxisOffset`：**增量式 offset 更新**——M 前进时 N 的 offset 回退（L324-L339 画了 ASCII 示意图），避免每轮重算绝对 offset；NZ 情况下 nOffset 回退量按 Align 粒度。
- L442-L537 `DequantCompute`（核心反量化）：
  - L469-L473：GM→UB 用 `DataCopyExtParams{blockCount=curAivM, blockLen=curAivN*4, srcStride=(curAicN-curAivN)*4}` ——**跨核分块下的带步长 2D 拷贝**。
  - L474-L475 / L485-L486 / L526-L533：三对 `SetFlag/WaitFlag<MTE2_V / V_MTE3>` 手工事件——**同一 TBuf（vecQueTmp_）被 AscendDequant、Mul、Cast 复用，靠手工事件保证顺序**（不走队列的自动同步，因为 TBuf 无队列语义）。
  - L480-L489：perTensor 用标量 `AscendDequant(dst, src, scaleScalar_, tmp, dequantParams)`；perChannel 先搬 scale（bf16 scale 时 AscendDequant 内部支持 16 位 scale）。
  - L495-L507：pertoken scale GM→UB→`BroadCast<float,2,1>({curAivM,computedAivN},{curAivM,1})`——**先按 8 对齐（computedAivN）广播，再按输出对齐（ubResAlignedN）消费**，两套对齐并存是 AscendDequant（32B 粒度）与 yType 输出（16 元素粒度）的粒度差所致。
  - L511-L518：`if (computedAivN == ubResAlignedN) Mul(整块) else 逐行 Mul`——**对齐相同时合并成一条 Mul**，避免逐行循环。
  - L525：`Cast(dstLocal, tmpdstLocal, CAST_RINT, ...)` 直接 float→yType（fp16/bf16 输出，非 int8）——pertoken 场景 y 是半精度，不走 int32 中转链。
  - L529-L531：`ub2GmParams.dstStride = (n_ - curAivN) * sizeof(yType)`——UB→GM 的跨块写。
- L539-L592 `DequantMOuterSplit/DequantNOuterSplit`：**iterateOrder 决定反量化遍历顺序与 Cube 输出顺序一致**——Cube 按 M 外/N 内产出 base 块时，Vector 按 M 外/N 内消费（fixpMtimes/fixpNTimes），N 外时内外层互换。这样 mm.GetTensorC() 返回的"最近一块"与 Vector 正在处理的一块空间上相邻，L2 友好。

### 2.4.3 host：basic_tiling（quant_batch_matmul_v3_basic_tiling.cpp）

- L103-L127 `DoOpTiling`：`isUbQuant_ = cDtype==BF16 || isPertoken`（输出 bf16 或 pertoken 时反量化必须在 UB 做，A8W8+fp16 输出可走 Cube 硬件随路反量化）；basic 失败返回 GRAPH_PARAM_INVALID 让上层**降级到 tbe 老模板**（L115-L117）。
- L130-L174 `IsNetBNZDecode/CanProcessNetDecode`：**网络特化白名单式判定**——增量 decode（m<=64、B 为 NZ、K%128==0）允许"多轮重复加载 A"进基本块模板，条件账本：nCnt>coreNum 时要求 `round*aFullLoad <= 96KB` 且 `(nCnt%coreNum==0 || >=coreNum/2 || 极小A)`（L167-L171，注释逐条给理由）。
- L176-L198 `IsPertokenBasicSwitchCondition`：**一组魔法数** M_LOWER=12544/N_LOWER=1280/K_LOWER=1152/K_UPPER=1536/BASE_BLOCK=682——实测收益区间定义成常量。
- L200-L242 `CheckNotFullLoadForMutliIterate`：判定"多轮迭代重复加载是否可接受"——L2 命中（总矩阵 ≤ L2*0.8）、minMN>256、`fullLoad`（minMN 与 k 对齐后大小）≤ 448KB 时，要求 `(CeilDiv(maxMN, core*base)-1)*fullLoad <= 160KB` 且内轴 128 对齐（L228-L240）——**三个经验阈值（0.8L2 / 448KB / 160KB）+ 一个对齐约束**构成完整判定。
- L289-L341 `CheckUseBasicTiling`：一串排除条件（int4 直通 true、mSizePerNpu 非连续 M 支持、L0c2Out 硬件能力、batchC==1、收益区间……），失败走老模板。
- L579-L584 `CheckCalcAndMemRatio`：**访存比公式**——`baseM*baseN/(baseM+baseN)` 越大越好（注释给出推导：原式 = (baseM*baseN*baseK)/(16*16*32)/(baseK*(baseM+baseN))）。
- L587-L612 `CheckL2Load`：**MTE2 bound 场景交换 baseM/N 的启发式**——第一轮 L2 加载量（firstL2Load = 已驻留的 M 行数*baseM + N 列数*baseN）、行列冲突（coreClash）双指标；`betterRatio = max(0.75*clash比, 1.3)`（mix 0.75 / cube 0.85 经验值，注释 L606 给了具体数字例子）。
- L616-L621 `CheckMTE1`：**"L0A 写速度是 L0B 的 2 倍……当 M,N 相近时让 baseM 更大"**（注释）——硬件不对称性进 tiling。
- L623-L633 `CheckBiasAndScale`：bias int32（BT 1024B）限制 baseN≤256（DB 时 128）；scale uint64（FB 2048B）≤512（DB 128）——**BT/FB 缓存尺寸约束**。
- L653-L670 `GetBaseK`：baseKa/baseKb 按 L0 大小算，K 候选表 K_BASE 从大到小取第一个（"K从大到小遍历，尽可能用满L0, 减少指令数，减少scalar"，L661 注释）。
- L693-L712 `IsMNSmallForMultiCores`：m,n 都为外轴时核能否用满——kSize<阈值（同地址 128B 访问冲突，注释 L699）不切。
- L714-L730 `ModifyNZBase`：**核数用满带宽的比例 0.8**（L724 注释"从带宽测试数据得来"）——newNCnt ∈ [0.8*coreNum, coreNum] 才选该 baseN。
- L782-L831 `SetBase`：**双层 baseM×baseN 网格搜索**，每层带剪枝（L801-L807 小 m 剪枝注释、L812 K≤2048 时 160/192/320 强制跳过、L818 L0C/BT/FB 约束 break），默认 128×256；每候选更新 basicMetrics（round/coreClash/firstL2Load/L1 加载量，L792-L794）。
- L833-L880 `DetermineCalcOrder`：行列优先决策——n>5m 直接 COL_FIRST；否则两种 order 都算 coreDist，col 冲突数 ≥MAX 且 >row 才放弃；**可整除布局特判 DivisibleCoreLayout**（L875）。
- L931-L959 `CalcL1Tiling`：depthA1/depthB1 按 L1 容量算，超限时砍一半（L945-L951）；stepKa/Kb = depth/DB；小 K 时 `kL1 = min(kL1, INNER_LEN_L1_MIN)`（L967-L970 注释："小k极其容易全载，导致MTE2与（MTE1/MMAD）串行，考虑拆分DB加载"）；L992-L1010 `ModifyStepKForKOuter`：**K 在高轴时减少 stepK 降搬运头开销，另一个低轴 stepK 适当增加**（对称调整）。

---

# 二、好在哪里（可学）

## 2.1 模板族工程化（37/23/30）
- **三要素正交的模板参数**：37 用 `<T, TS, ISBIASEXIST>`（存储 dtype × scale dtype × bias 有无），23 用五参 `<TXGm, TBias, TGroup, TQuantScale, TYGm>`，48 用 8 参。bias 有无用 `const bool` 编译期裁剪分支，运行期零开销（37 bf16.h L25）。
- **tiling key 位图编码**：30 用 `10000000000000000001UL` 位图（rowIndex dtype +10、scale dtype +100、groupListType +1000、sharedInputIsNone +10000），host 按位累加、kernel 按位分发（30 base_tiling L382-L395 / kernel L118-L166）。23 在源码注释里直接写位段定义（cpp L32-L59）。
- **多模板注册 + 优先级**：37/39 用 `REGISTER_OPS_TILING_TEMPLATE(..., 优先级)`（37 L870 注册 10000 兜底；39 perf 注册 1000），IsCapable 判定不满足时自动落到下一个模板。

## 2.2 降级链设计（37）
- `CalcTilingData` 四级降级：网络特化 → bias 全载 → H 全载 → 切 H 兜底（37 membase L597-L625），每级失败自然落下一级，tiling key 与级别一一对应（L783-L800）。**永不失败的兜底路径**保证算子在任何 shape 下都能跑。

## 2.3 UB 账本写法（37/39/23/43/48）
- 每块 UB 都有名字和公式：37 CutH 的分母 `(1+skip2+1+unroll*bias+unroll+1)` 逐项注释（L401-L403）；23 CountMaxDim 的注释直接列出七项+三项可选+db+reserve（tiling L565-L584）；39 的 calcMaxRowInUb 用**迭代逼近**而非闭式解（L239-L256）。
- bf16→float 计算的内存 ×3（TRIPLE_BUFFER）单独立项（37 L25/L405-L408）——cast 空间是被忽视的大头。

## 2.4 指令级优化（39/42/24/23）
- 8 元素手写头 + `Adds(dst[offset], dst, diff*offset, 8, 1, {1,1,1,1})` 自加展开生成等差数列（39 ArithProgressionPerf L111-L141）——比 ArithProgression 指令更快的 O(log) 展开。
- `ArithProgression` / `Adds(assist模板, blockIdx*perCore)` 生成索引序列（42 src_to_dst L59-L68）。
- 原地归约 ReduceMaxInplace：`Max(src, src[64], src, 64, reps-1, {dstRepStride=8})` 反复自折叠省独立缓冲（24 base L204-L231）。
- GatherMask 交错位图抽 topK 值/索引：host 端 `mask=(mask<<2)|1` 生成 0b0101 型 mask，一条 GatherMask 抽 key 一条抽 value（39 tiling L69-L85 + perf.h L596-L597）。
- 计数器 mask + `Copy<float,false>` 做 [proDimsx,2H]→[proDimsx,H] 的跨步抽取与广播复制（23 ComputeSwiGLU L417-L428、DynamicQuant L685-L691）。
- 列广播逐块 Add：`BinaryRepeatParams(1,1,1,blkStride,blkStride,0)` + mask=64 + repeat=M 行（30 a8w4 L541-L548）——per-channel scale 加到矩阵每一列。

## 2.5 流水线与乒乓（37/39/44/30）
- K 维双路乒乓 + 四组手工事件（MTE2_S×2 / V_S×2）把"读索引/取标量/搬数据"三级流水错开（37 bf16.h L337-L494）。
- 三段预载流水：`CopyIn(0) → [Compute(i) → CopyIn(i+1) → CopyOut(i)]`（39 perf.h L99-L107）。
- 43 把 DataCopyExtParams 全部在 Init 预构造存成员，热循环零构造开销（43 index_copy L204-L210）。
- workspace 环形缓冲：`workSpaceOffset = singleN*singleM*(coreIdx + (cubeCount%parallNum)*coreNum)`，Cube 连续产出 parallNum 段、Vector 异步消费（30 L352-L353；48 每核独立段 L94-L96）。

## 2.6 Mix AIC/AIV 协同（30/48）
- `KERNEL_TYPE_MIX_AIC_1_2` + `GetTaskRation()` 折算核号；AIC/AIV 跑同一个 group 循环、各自 ASCEND_IS_AIC/AIV 分支，`CrossCoreSetFlag<2, PIPE_FIX/MTE2>` 握手（30 Process L289-L335）。
- Cube 段间累加：`mm.GetTensorC(mmOutGm[offset], loopK==0 ? 0 : 1, true)`——第一段覆盖写、后续 enQ 累加（30 a8w4 L375）。
- L2CacheHint：`blockDimM==1`（无 M 复用）时禁 L2；48 判 `m_<=baseM_`（30 L362-L364、48 L77-L79）。

## 2.7 确定性支持（30）
- `deterministicFlag` 时走"workspace 暂存 + 滑动窗口 + `outRow % coreNumVec != blockIdx` 分片 + SyncAll + AtomicAdd"路径（30 VectorSync L621-L650 / FRDeterministic L652-L687），窗口大小 = deterWorkspaceSize/(n*sizeof)。

## 2.8 反面教材的自我修正
- `__CCE_KT_TEST__` 宏把 CPU 孪生调试的越界兜底和多核同步禁用全部显式标注（42 gather_out L114-L119、expert_token_out L248-L251）——**调试兼容性作为一等公民**。
- 事件 ID 用完 `ReleaseEventID` 显式归还（22 L332-L337）。

---

# 三、不容易想到的（需要注意）

## 3.1 负号排序技巧（42）
Sort32 只会升序，要让 expert id 小的排前面：`ReinterpretCast<float>` + Cast(CAST_ROUND) + `Muls(-1)`（42 sort_multi_core L109-L113）；补齐区填 `MIN_FP32`（L115-L124）。**用 float 排 int32 的位图技巧**：int32 的负号位在 float 视角恰好保持序关系（非负时）。

## 3.2 用 cumsum 表 + AtomicAdd 拼前缀和（42）
多核各扫排序后 expertIdx 的一段，每核只算"相对前缀和"，输出用 `SetAtomicAdd<int32_t>` 加到全局同一位置（42 expert_token_out L152-L204）——依赖"排序后全局有序+分段有序"，无需任何核间通信算前缀和。**顺带借用本阶段 SyncAll 完成 -1 哨兵初始化**（L79-L106）。

## 3.3 MSD 两步反量化（30）
int4 权重拆成高低两半分别 Cube 计算（预处理阶段做拆分），反量化时 `hi + lo*16` 复原（RIGHT_MOVE=16.0，30 a8w4 L507-L511）——**用 ×16 加法代替位运算**，在向量单元上无位指令可用时的等价做法。

## 3.4 在线 softmax + 在线 topK（39 k_fullload）
E 维分块时用 `SoftmaxFlashV2<T,true>`（isUpdate）续传 max/sum，上一段 topK 结果用 `Muls(out, out, exp(newMax-oldMax))` 重标定（39 L200-L206）——**分块流式 topK 的修正因子**。

## 3.5 softmax NaN 的硬件级检测（39）
`(sum & 0x7f800000)==0x7f800000 && (sum & 0x7fffff)>0` 判 NaN（全 -inf 输入时 softmax 和为 NaN），此时 indices 置 0..k-1；half 用 0x7f80/0x7fff（39 L295-L298 / L332-L341）。finished==1 时 indices 置 `col`（越界值）让下游识别（39 L302-L305、UpdateIndices L632）。

## 3.6 bias/scale 的 BT/FB 约束反哺 baseN（48）
bias int32 走 BT（1024B）时 baseN≤256（开 DB ≤128）；scale uint64 走 FB（2048B）时 baseN≤512（DB 128）（48 CheckBiasAndScale L623-L633）——**Cube 单元旁路缓存的容量直接限制分块尺寸**。

## 3.7 硬件不对称进 tiling（48）
"L0A 写速度是 L0B 的 2 倍……M,N 相近时让 baseM 更大"（48 L614-L621）；"小 K 全载会导致 MTE2 与 MTE1/MMAD 串行，要拆 DB 加载"（L967-L970）；核数带宽利用率 0.8 是实测值（L724）。**这些硬件特性不会出现在任何 API 文档里，只能从调优代码里挖**。

## 3.8 cT 的 TPosition 骗术（48）
`MatmulType<TPosition::VECIN, ND, int32_t>` 让 matmul API 认为输出在 UB，配合 `Iterate<false>` + `GetTensorC()` 实际拿 GM tensor（48 L148-L151 注释写明）——**API 约束的合法绕行**。

## 3.9 毕昇自动并行 pragma（44）
`#pragma bisheng auto_sync parallel` 让编译器给 token 循环自动插同步（44 L195）——官方代码里唯一的自动并行用例，小算子可用，复杂流水不宜。

## 3.10 两个数据一份队列（23）
x 与 activationScale 共用 xActQueue：一块 UB 前段放 x、偏移 TBufActSclInOfs_ 放 actScale，`ReinterpretCast<float>` 复用（23 CopyInXAct L319-L342）；输出同样 y+scale 同队列（L471-L473）——**减少队列数=减少管理开销**。

## 3.11 组内分核在 kernel 做（23）
groupIndex 是运行时数据，host 无法预先按组分核——kernel 里 `blockDimxFactor = ceil(realCount/maxCoreNum)` 再分（23 ProcessSingleGroup L215-L228）。**凡是分块依据在 GM 数据里，分核决策必须下沉到 kernel**。

## 3.12 CPU 孪生的坑（42）
"CPU 孪生调试无法使用多核同步，可能导致 index 为未初始化的脏数据"——所有 SyncAll 包 `#ifndef __CCE_KT_TEST__`，所有依赖同步产出的索引读取包 KT 兜底（42 gather_out L114-L119）。

---

# 四、容易想错的（要避免——两类反面分开）

## 4.1 官方代码自身的反面（代码里的坏味道/坑，学习时别照抄）

- **未知 tiling key 静默跳过**：41 入口 `else { return; }`（41 cpp L61-L63）、43 八分支无 else（43 cpp L65-L81）——key 组合错误时算子静默不出数据，排查极难。正确做法是 37 式至少覆盖兜底或 48 式 host 侧降级。
- **TPipe 忘记 Destroy**：41 三阶段 pipe 全不 Destroy（41 cpp L51/L65/L71），对比 42 每阶段 Destroy——多阶段 kernel 里 pipe 不释放会累积 UB 占用。
- **ApplyScale 的精度陷阱**：41 在 half 域做 `Muls(scale)+Adds(offset)`（41 gather_out L130-L131/L139-L140），fp32 数据先 cast 到 half 再量化，大值域有精度损失；对比 24/23/48 全部在 float 域算完才 cast。**scale 乘法应在反量化前的完整精度域做**。
- **尾块代码复制粘贴**：37 K 奇数尾路整段抄乒乓 0（bf16.h L495-L575）、39 尾 loop、41 四层循环的尾处理三层嵌套复制（L293-L310）——改一处漏一处的温床。应抽 `ProcessOneSlice(m, len)` 参数化。
- **事件语义近似使用**：43 spilt_d 用 `PipeBarrier<PIPE_MTE2>` 代替 MTE2_S 事件对（L227/L238），41 每条 scatter 都 SetFlag/WaitFlag S_MTE3（L178-L180）——前者依赖隐式顺序、后者过度同步，两种极端都不可取；正确粒度是 37/48 的"每块数据一对事件"。
- **魔法数无解释**：22 的 OFFSET_OVERRIDE（L273-L274）、39 的 12544/1280/1152/1536/682（48 basic_tiling L178-L182）、42 的 SORT32_ALIGN_ELEMENT——没有推导注释，后人不敢动。好榜样是 23/48 里"0.8 从带宽测试得来"这种带出处的注释。
- **CkechColAlignment 拼写错误**（37 bf16.h L37 "Ckech"）——官方代码也有 typo，review 别迷信。

## 4.2 我方实现容易犯的反面（对照官方代码反推的正确姿势）

- **想错 1：可选输入的判空只看指针**。官方判据是"GetOptionalInputDesc 为 null **或 GetShapeSize()==0**"（37 membase L145-L149）——graph 里 shape 为 0 的可选输入指针非空。只判指针会把空 tensor 当真输入走错分支。
- **想错 2：UB 预算忘掉 cast 空间**。bf16/fp16 输入经 float 计算时每个元素占 2×（bf16→float）甚至 3×（输入+cast+中转）空间（37 TRIPLE_BUFFER L25）。只按输入 dtype 算 UB 必然越界。
- **想错 3：DataCopy 的 src 索引用对齐行宽、dst 用真实行宽搞混**。43 scatter 时 src 用 colsAlign、dst 用 cols（43 index_copy L125）——两套行宽并存是有意的（UB 里对齐、GM 里紧凑），自己写时若统一成一个值，UB 读越位或 GM 写错位。
- **想错 4：MIX 任务的核号不做 GetTaskRation 折算**。AIV 的 GetBlockIdx() 是 2 AIV/1 AIC 计数的物理号，直接用来切 M/N 会把块切错（30 L171-L173、48 L39-L40）。
- **想错 5：int4/int8 输出的 GM blockLen 不折半**。int4 两个一字节，`copyParams.blockLen >>= 1`（24 CopyOut L253-L254）——忘折半写爆 GM。
- **想错 6：排序 value 用 int32 直接排**。Sort32 要求 key 为 float 布局，必须 ReinterpretCast+Muls(-1) 转换（42 L109-L113）；直接把 int32 当 float 排序得到的是位图顺序的乱序。
- **想错 7：NZ 偏移公式当 ND 用**。NZ 是两级分块（16×32 或 32×16），offset 公式带 Align(k,16)*Align(m,32) 类乘积（48 CalcOffset L262-L292）——直接 mOffset*k 会全错；转置与否还有 4 种变体。
- **想错 8：Cast 到 int8 一条指令直达**。官方固定三级链 float→CAST_RINT int32/int16→SetDeqScale(1)→half→int8（24 L180-L186、23 L755-L760、22 L580-L584）——**直 cast 的饱和/舍入行为不可控**（fp32→int8 直 cast 大值直接截断到 -128）。
- **想错 9：per-channel scale 广播用 Muls 标量循环**。正确姿势是 BroadCast<float,2,1>（30 L574-L591、48 L507）或计数器 mask Copy 展开（23 L685-L691）——逐元素循环慢一个量级。
- **想错 10：行号 /k 定位源 token 时忘了跨界**。42 的 gather 用 `initialRow/k` 找源行并让一个源行服务连续 K 个输出（42 L94-L96），但如果自己按"每输出行独立 gather"实现，会多做 K 倍读；同时 tiling 侧 perCoreXRows 要 +2（42 tiling L697-L698 注释）——**排序后相邻输出行的源行可能跨界**，fullload 预算少 2 行就 UB 溢出。
- **想错 11：全核 SyncAll 前有核提前 return**。分块时 `blockIdx >= needCoreNum` 的核也要走到 SyncAll（42 多处 `if (blockIdx < needCoreNum)` 只包计算、SyncAll 放外面）——把 SyncAll 放进 if 里会死锁。
- **想错 12：确定性输出用 AtomicAdd 就以为确定**。AtomicAdd 的浮点加法顺序不定，真确定性要 workspace 暂存+固定顺序分片+窗口同步（30 FRDeterministic）——**AtomicAdd 只保证值收敛不保证位级确定**。

---

# 五、横向对比表 + 与我方可迁移清单

## 5.1 MoE 全链流程图（7 案例 + 涉及的 24/23 串联）

```
[gating] 39: softmax+topK 出 (topK权重, expertIdx)
   │ out/indicesOut/sourceRowsOut
   ▼
[init-routing] 42/41: sort(expertIdx)→cumsum→srcToDst→gather
   │ expandedX(N*K,C) + expandedRowIdx  （41 版途中 int8 量化）
   ▼
[可选 dequant-quant] 24(moe版)/22/23: expert FFN 前后的量化变换
   │ 24: x*smooth→per-token scale→int8；23: GMM 输出 int32→dequant→SwiGLU→quant→int8
   ▼
[compute] 30: 分组 GMM (A8W8/A8W4) + dequant + finalize 融合
   │ 或 37 前置的 grouped-matmul（40 案例，未在本批）
   ▼
[finalize] 37: out = skip1+skip2+Σ scale_k*(expanded+expert bias)
   ▼
[permute/unpermute 对] 43/44: token 级重排与还原（独立的通用 permute 工具）
```

路由表组织核心：**expandedRowIdx（输出行→源 token，sort 产出）/ expandSrcToDstRow（源位置→输出行，scatter 产出）双表**，42 的 srcToDst 用"反向表 + 4B 散写"，37 的 finalize 按 dropPadMode 读两种布局（[K,N] 转置 or [N*K] 平铺，37 bf16.h L350-L355）——**跨算子的布局契约**是 MoE 链最容易踩的坑。

## 5.2 quant 全链流程图（4 案例）

```
[weight 量化] W8/W4 (NZ/ND)，scale per-channel (fp32/bf16/uint64打包int4)
   │
   ▼
[activation 量化] 24: per-token dynamic (对称 127/max / 非对称 (max-min)/255+offset)
   │   + smooth per-channel（moe 版按 group_index 分组切换）
   ▼
[Cube 计算] 48: int8/int4 matmul → int32 部分和（GM workspace，每核独立段）
   │   bias(int32/bf16/fp16/fp32) 随路
   ▼
[反量化] 48 kernel: AscendDequant(scale perChannel) × BroadCast(pertoken)
   │   30 MSD: int4 hi+lo*16 复原 → per-channel 列广播 → ×pertoken → ×logits
   ▼
[再量化/输出] 23: SwiGLU → per-token 动态量化 → int8 + scale
   │  22: RoPE → per-channel 量化 → int8 → 写 KVCache(PA 按 indice 散写)
   ▼
[输出] fp16/bf16/int8 + scale（反量化方向按存 scale 或 1/scale 决定）
```

## 5.3 横向对比表

| 维度 | 37 finalize | 30 gmm+finalize | 42 init-v2 | 39 gating | 41 init-quant | 43 permute | 44 unpermute | 48 qbmm | 24 dynamic-quant | 23 deq-swiglu | 22 rope-kvcache |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 任务类型 | AIV | MIX 1:2 | MIX(实 AIV) | AIV | AIV | AIV | AIV | MIX | AIV | AIV | AIV |
| 核心技巧 | K 乒乓+4事件 | workspace 环形+AtomicAdd | Sort32+归并树 | Sort32/MrgSort 手搓 topK | SPLIT_N/K 双模式 | 整 token vs 切 D | 512B 对齐+Gather | basic tiling 标量搜索 | 原地归约 | Gather 抽交错 gate | 快慢路径双实现 |
| 精度域 | float 累加 | AscendDequant fp32 | int32 序 | fp32 | half 域(⚠) | 纯搬运 | float 累加 | fp32 | fp32(⚠moe) | fp32 | fp16 RoPE+fp32 quant |
| int8 落地链 | 无 | AscendDequant | 无 | 无 | int32→half→int8 | 无 | 无 | CAST_RINT 直达 fp16 | int32→half→int8 | int32→half→int8 | int16→half→int8 |
| tiling 特点 | 四级降级链 | 魔法数分档 | 核数取 4 幂 | 迭代逼近 maxRow | kFactor 减半 | 整 token/切D 判据 | 七步流程化 | L2/冲突/访存比搜索 | 大形状切行内 | UB 账本注释 | repeat 参数上限降级 |
| 易错点 | 两种 srcToDst 布局 | workspace 公式两端一致 | 负号排序 | NaN 检测 | half 精度 | colsAlign/cols 混用 | 尾块偏移公式 | NZ 四式 offset | scale 存倒数与否按模式 | int 域 vs float 域 bias | OFFSET_OVERRIDE 视角错位 |

## 5.4 与我方可迁移清单

**直接可抄的模式**（按收益排序）：
1. 37 的**四级降级 tiling 链 + tiling key 与级别一一对应**——任何多路径算子的骨架。
2. 24 的 **ReduceMaxInplace 原地归约 + quantTemp 常量广播 TBuf**——所有 dynamic quant 类算子直接用。
3. 23 的 **x/actScale 同队列双区段 + outQueue y/scale 同队列**——减少队列管理代码。
4. 39 的 **GatherMask 交错位图抽 key/value**——所有 Sort32 后处理通用。
5. 48 的 **基础块搜索框架**（访存比公式、L2 加载量、冲突数、BT/FB 约束四指标）——matmul 类 tiling 直接套。
6. 42 的 **cumsum AtomicAdd 拼前缀和**——分布式计数统计通用。
7. 22 的 **快慢路径双实现**（repeat 参数合法性判据 `> MAX_UINT8` 降级逐行）——所有批量 repeat 指令调用处都该有。
8. 30 的 **workspace 环形缓冲**（parallNum 深度）——Cube/Vector 异步解耦通用。

**需要改造后用**：
1. 37 的 K 维乒乓 4 事件集——事件数要按自己算子的并发度重排，尾块路径抽函数。
2. 23 的组内 kernel 分核——仅当分块依据是 GM 数据时才下沉。
3. 44 的 `#pragma bisheng auto_sync parallel`——先验证工具链版本支持再上。
4. 41 的 half 域 scale——**不要迁**，统一 float 域（官方新代码也已改）。

**协议性约定（跨算子对接必查）**：
1. expandedRowIdx / srcToDstRow 双表的两种布局（[K,N] vs [N*K]）由 dropPadMode 区分（37 L350-L355）。
2. scale 的存法：对称 quant 存 1/scale（24 L177）、非对称存 scale（24 L224）、23 DynamicQuant 存 scale——**反量化侧必须与量化侧约定一致**。
3. workspace 布局公式 host/kernel 两端逐字节一致（30 L162-L166 与 tiling L223）。
