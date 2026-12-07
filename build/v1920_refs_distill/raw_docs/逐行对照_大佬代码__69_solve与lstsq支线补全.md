# 69 · solve/lstsq 支线补全（XDU 头文件 / njust 中段 / jnu 策略头 / xjtu 主干）

> 子代理 k70 · 2026-11-17。补齐 62 号 1.24 节"未读清单"的 solve/lstsq（含 jnu splineconv 策略头与 xjtu 支线）：
> ①XDU lstsq 逐行 21 个头 ≈4,900 行（workspace/QR/LU/tiling/共享层全族），其余约 50 个头批量扫描归类；②njust solve 中段 L170-5570 逐行 ≈5,400 行；③jnu splineconv 全部 12 个头 3,736 行逐行（62 号记 11 个策略头 ≈3,900，实际 12 头含 3 个支撑头）；④xjtu splineconv kernel L1-1519 主干逐行。实际读取总计 ≈15,500 行，单次 Read ≤900 行。
>
> 本文档只写 62 号的**新增量**：62 号已覆盖的类名/分派/入口骨架不重复，行号均为各队本地行号。

---

## 一、实现方式（每份/每头一小节，带行号）

### 1.1 XDU lstsq · 共享层 Operations 静态模板族（"kernel 类继承 Operations + FixedSquareLayout"架构）

XDU 的结构分层在头文件里彻底显形：`lstsq_fixed_workspace.h` 定义三态基类 `PackedWorkspaceState`(L17-37) / `SquareWorkspaceState`(L39-57) / `PrivateSquareStorage`(L60-69) 与布局模板 `FixedSquareLayout<Rows,Rhs,VectorWidth>`(L78-103)——偏移族 OffA/OffLU/OffB/OffX/OffR/OffD/OffP/OffInv（L92-99）+ `PerBatch()` 16 对齐（L100-102）；`InitSquare`（L134-173）按 N 算 UB 预算（N==256 时 block=16*256+64+2*48*264，L156），`InitTinyFallback` 单 arena 一次分配 4936+pitch*24 元素再切片（L176-208，output/rows/block/panel/residualTile/vr/solveY 全从 arena 偏移切出）。功能层是纯静态 `Operations` 结构体：`WorkspaceOperations`（workspace 头 463 行）、`ResidualOperations`（lstsq_shared_residual.h 400 行）、`TriangularSolveOperations`（292 行）、`ColumnTriangularSolveOperations`（225 行）、`RefinementOperations`（114 行）、`LuFactorizationOperations`（91 行）、`TinyFallbackOperations`（415 行）、`ProducerResidualOperations`（130 行）——kernel 类通过 CRTP 式 `Op::func(kernel,...)` 复用，"每核私有 workspace 与同步状态"由各 kernel 自持（各头 L17 注释统一声明）。

### 1.2 XDU · lstsq_shared_workspace.h（463 行，逐行）

- **BuildAugmented64**（L20-66）：64 行 ×136 浮点增广 [A|I] 的 GJ 求逆全向量实现——aug 行距 136（64 列 LU + 64 列单位阵 + 8 余量），单位阵 `aug.SetValue(i*136u+64u+i,1.0f)`（L31）；逐列 `Gather(kernel.vr_[128u],aug,physicalOffsets,j*4u,64u)` 抽列（L33，physicalOffsets=每行行首 i*544u，L26）；主元用 WholeReduceMax(ORDER_VALUE_INDEX)（L36）+ 候选校验 `candidate>=j&&candidate<64u&&maximum==maximum`（L40，NaN 感知），无效则标量扫描兜底（L41）；**奇异域守卫** `!(mag>=1.0e-30f&&mag<=1.0e30f) return false`（L44）；消元 Brcb+MulAddDst 两发（L48-52，第二个 MulAddDst 作用在 aug[64u] 即单位阵半区）；收尾 Gather 按行序重排（L55-59）+ **幂和校验** `Abs→2048→64 折半 Add→逐行 v∈[0,1e30]`（L60-64，A·A⁻¹ 对角和必须有限非负）——失败整链 return false 交给上层 fallback。
- **CopyAtomicRhs64 / CopyAtomicRhs50**（L191-255）：split-RHS 双核合并的原子技巧——两个核各算全解但只有本核列正确：`SetAtomicMin<int32_t>()`/`SetAtomicMax<int32_t>()` 后 DataCopy 写 int32 视图解向量；"其它核的列"用掩码 `other = currentRhs_==0 ? 0xaaaa… : 0x5555…`（L196）填 INT32_MAX（Duplicate 2147483647，L199）或 INT32_MIN（L210）——float 位型直接按 int32 比较：正 float 时 int32-min 等价 float-min，负 float 反号用 max 补齐，两核各管一半符号列，min/max 各一次原子写完成合并（L205-217）。残差经 `output_[n*8u]` 尾槽 DataCopyPad 单元素写（L219-224）。
- **CheckOutputSchedule**（L432-449）：x 与 r 输出指针的 64B cache line 重叠检测（L441-443 四个 &~63u 区间比较）+ 对齐检查（x 64B、n*k%16、r 64B、k%16，L444-447）决定 serial 标量输出 vs DMA 直发——**并发 DMA 的合法性由设备侧地址几何计算**，host 不参与。
- CopySquareMatrix256（L342-356）：GM→GM 256×256 搬运前 `DataCacheCleanAndInvalid<float,CacheLine::ENTIRE_DATA_CACHE,DcciDst::CACHELINE_OUT>`（L348）再 32 行一块 MTE2_MTE3 交替。
- LoadColumnFactors（L359-385）：行主序矩阵转列驻留——DataCopyPad{count,n*4} 按行块入 UB，`Gather(vr, block, residualTile_, 0, 8*n)`（residualTile_ 预存 (i*FactorPitch+col)*4 列内偏移，L362-363）后 `Adds(factors_[row], vr, 0, count, n, {1,1,FactorPitch/8,1})` 展开（L375-376）。

### 1.3 XDU · lstsq_shared_residual.h（400 行，逐行）

- **hi/lo 拆位用 And 位掩码**（L28-31、L57-61）：`And(xh.ReinterpretCast<uint16_t>(), x.ReinterpretCast<uint16_t>(), mask, 2*p)` + `Sub(xl,x,xh,p)`——掩码 0xfffff000（InitResidualPlanes L128-131 / fixed_workspace L125-132）保留指数+高 12 位尾数，一次 And+一次 Sub 完成 Dekker 快速拆位，无 4097 乘法。
- **计数掩码归约**（L139-145、L152-163）：`SetMaskCount(); ZqA<uint16_t,MaskMode::COUNTER>(0u,2u*3200u)`——SetVectorMask 计数模式直接给元素数，And 拆位与 Sub 补差全走 COUNTER，省手工掩码。
- ComputeWideSmallResidual（L82-105）：MergeCounterResidualHalves 六档 1024→32 折半（L92-98，alternate highOut/highIn 平面交换）。
- ScalarResidualProducts（L166-201）+ FinishScalarResidual（L203-220）：全向量四交叉积（Mul hi=a*x；lo=ah*xh−hi+ah*xl+al*xh+al*xl 逐步 L181-197）→ 折半到 8 lane → 标量 8 项 square_math::Sum/RoundAdd 合成 → `Sum(rhs,-sh)` 差补偿（L218-219）。
- PrepareWideResidualColumns（L296-317）：x/xh/xl 三平面 × 8 列块 Brcb 12 连发（BrcbRepeatParams{4,32}）一次铺满宽 RHS 广播。
- RowMajorProducts<Rows>（L272-293）：残差乘法用 Zq0{1,1,1,8,8,0} 最后维 src1RepStride=0 实现 vr 广播（hi/lo/三次 t 全走 repeat 广播）。

### 1.4 XDU · lstsq_shared_triangular_solve.h（292 行，逐行）

- **SelectColumnPivot 三级回退**（L227-258）：剩余行 ≤(n==50||n==64 ? 8 : 32) 或 best 为 NaN 时直接标量扫（L231-238）；否则 Abs→首列前 Duplicate(-1) 压制（L244）→ `ReduceMax(vr[p],vr,vr[2p],n,true)` 取 (max,index)（L245-248）→ `pick>=first&&pick<n&&maximum==maximum` 校验（L249）→ 再标量兜底（L252-257）。
- **对角域分级除法**（L50-57、L84-87）：`diagonal==0 ? 0 : (safe? RoundMul(value, w_[OffInv+i]) : Divide(value,diagonal))`——安全域用预存倒数乘法，域外回真除法；OffInv 表由 factor 阶段 SeedInverse 写入。
- UpdateColumnTriangularRow（L115-130）：`start=(row+1)/8*8` 对齐后掩码 Axpy 分两段（64 内掩码 L123-126 + 尾段 L127），无掩码直通 L128——消元跳过 [0,row] 已消区的对齐实现。
- VectorTriangularBatch（L132-175）：多 RHS 逐行 ComputeBatchedDots + BatchedDotValue 一次归约多列（ReduceBatchedDots L205-224：Mul 每 RHS 一行→折半 Add 全列并行）。
- TriangularDot（L178-202）：8 lane 部分和折半后标量 square_math::RoundAdd 合成。

### 1.5 XDU · lstsq_shared_column_triangular_solve.h（225 行，逐行）

- **VectorOnlyTriangular64**（L44-82）：64 维纯向量三角求解——Brcb 展开因子行到 panel_（L58-61）；前代 `SetMaskCount + MulAddDst(state[start], expanded[row*512u+start], state[row*8u], counter)`（L63-67）逐行折叠消去；回代逆序 `Muls(state[row*8u],...,inverse,counter)` + `MulAddDst(state, expanded[row*512u], state[row*8u], counter, row*8u)`（L68-75）；解抽取 `Gather(solveY_, state, offsets, 0, 64)`（offsets=i*32u 即每行首元素，L77-79）。
- ColumnTriangularBatch64（L85-113）三态门：`augmented64Ready_` → ConsumeAugmented64 私有流水（L87）；`diagonalKnown_` 一次性对角校验（L93-100）+ `negative64_` 预取负 LU（Muls -1 缓存 L103-106）→ safe64 走 VectorOnly（L102-109）；否则标量 Forward64+Backward。
- ForwardColumnGm256（L167-187）/ BackwardColumnGm256（L189-223）：256 维 GM 列驻留版——32 行块 DataCopy 进 factors_ 交替 MTE2_V；回代 `UseCachedInverse` 模板参数选 `output_[1024u]`（chainCachesReady_）或 w_[OffInv]（L203-207）。

### 1.6 XDU · lstsq_shared_refinement.h（114 行，逐行）

- RefineTinyRows（L68-90）：2 轮精化，每轮 TinyResidualTile 逐 16 行（`slot=(row/16)&1` 双缓冲，WaitFlag(MTE2_V,slot) + `TinyPrefetch(row+16, slot^1)` 提前发下一块 L82-85）→ SolveInPlaceWithFactors 对 OffD 残差解 → `GetX+OffD 加回 SetX`（L87-88）。
- RefineSquareRows（L93-112）：通用 n/k 版，残差行 `dx[row*k+col]=VectorResidual(base,row,col,slot)` 单行乒乓（slot=row&1）。
- RefineTinyPrivate（L36-48）：tinyInverseReady_ 时的私有快路——Add(iterate,iterate,solveY_) 直接迭代（L46）。

### 1.7 XDU · lstsq_shared_lu_factorization.h（91 行，逐行）

- FusedLogicalPivot（L28-51）：逻辑行序主元——`Gather(logical,column,map,0u,n)` 按物理行映射 gather 逻辑列（L32），n-first≤8 标量扫（L33-38），否则 ReduceMax 三级（L41-50，与 1.4 同构）；`best!=best return first`（L45）NaN 短路。
- FactorScalarSquare（L55-89）：标量 LU 全套兜底——piv 存 `float(int32_t(pick))`（L65，**置换表按 float 编码**，读取侧 `int32_t(piv[j])` 反解，triangular_solve L38/L67）；`inverse[j]=reciprocalSafe?Divide(1,diagonal):0`（L74-78）；消元 `rowI[c]=rowI[c]-multiplier*rowJ[c]`（L86）。

### 1.8 XDU · lstsq_shared_tiny_fallback.h（415 行，逐行）

- **BuildTinyInverseFast**（L81-110）：免主元求逆——先 ReduceMax 输入得 inputScale（L90-92），逐对角只做域检查 `magnitude*8192.0f>=inputScale`（L98，**对角 ≥ 输入最大值/8192 才免主元**）+ MulAddDst 消元（L101-107）；失败回 BuildTinyInverse 全主元版（L43-78，WholeReduceMax activePivot 掩码 L54-55）。
- FinalizeTinyInverse（L125-141）：Gather 按 order 重排因子列（L129-133）→ Mul(inverseDiagonal)（L134）→ **幂和校验** 128→16 折半逐行 ∈[0,1e30]（L135-138）→ tinyInverseReady_=true。
- TinyVectorTriangular（L193-230）：前代 `Gather(seeds,y,offsets,j*4,8)` + `MulAddDst(y, tinyNegative_[j*16], seeds, mask)`，mask=`((1<<n)-1)<<(j+1)`（L211-216）；回代单 lane Muls（`one={1<<row}`）+ 尾部 MulAddDst（L217-227）；n==15 时 pad `Duplicate(solveY_,0,pad={0x8000})`（L147）/`solveY_.SetValue(15u,0)`（L173）。
- DecomposeSmallMasked/FactorTinyPivot（L233-323）：16 槽 factors_ 内联 LU，`active&=~(1<<physical)` 位掩码消元域（L298）、tinyLuSafe_ 逐对角跟踪（L300-302）、MulAddDst 消元 `MulAddDst(factors_[(j+1)*16], factors_[j*16], block_[(j+1)*8], valid, n-1-j, {1,1,0,2,0,1})`（L321）。

### 1.9 XDU · lstsq_shared_producer_residual.h（130 行，逐行）

- ProducerLazySmallLu（L20-68）：64 维延迟 LU——FusedLogicalPivot 全主元（L28），消元 MulAddDst（L51）；收尾**列重排双 Gather**：`map[c*64]=savedMap+c*288`（L59-60，288=64 列行距+余量的 32B 对齐）→ `Gather(block_,factors_,map,col*288,512)` → `Adds(factors_[col*64],block_,0,512)`（L62-65）。
- ProducerResidualRowMajor16（L85-129）：16 行 tile 残差，`MergeStridedResidualFirstHalves<16,32,64>` + 4 档 MergeStridedResidualHalves 混合跨步/计数归约（L111-115），再 `Gather(work[6q],work[2q],offsets,0,128)` 收拢后 MergeCounterResidualHalves 三档（L117-124），WriteCompensatedResidual 落盘（L126-128）。

### 1.10 XDU · lstsq_blocked_lu256.h（316 行，逐行）——256 维 8 列面板 blocked LU

- 常量 L18：n=256/pitch=8/tilePitch=264/upperPitch=264；tileRows = k==1 ? 48 : 32（L23），48 时 tailIndex 特殊排布（L25-26）。
- ReadPanel（L57-68）：`DataCopyPad(upper[jb*pitch], matrix[jb*n+jb], {n-jb, pitch*4, (n-pitch)*4})` **跨行抽 8 列**（一次 DMA 取面板列块）+ 逐列 Gather 到 panel_。
- FactorPanel（L99-122）：主元 SwapPivot 走 GM 两行交换（L83-96：upper 64 元素中转 + MTE2_MTE3/MTE3_MTE2 成对）；消元双路：`transferCount<=64` 且 safe 走 UpdateMaskedPivot（掩码 Axpy 面板内 L125-138），否则 UpdatePivotColumn（`count>=128u&&c<3u` 才 Brcb+MulAddDst 广播消元 L156-168，否则 SetMaskCount+Axpy 逐面板列 L170-178）——**广播路径按面板位置 c<3 前三列才启用**（后面列剩余面板少，标量 Axpy 更省）。
- SolvePanelTail（L183-201）：U12 尾块 `DataCopyPad(uRows, matrix[jb*n+je], {pitch, tail*4, je*4, je/8+1})`——srcStride 字节、dstStride 32B 块双参数（L185-187）；行前代 Axpy 双层（L190-197）。
- UpdateTrailingTiles（L204-250）：尾部 tile 双 slot 乒乓——`SetFlag<MTE2_V>(0)` 首块 + `ti>=1 时 WaitFlag<MTE3_MTE2>(nextSlot)` 复用（L231-240），MultiplyTrailingTile 64 前缀组+尾组掩码（L253-270）；48 行特例 `coefficientPitch=count==48u?56u:count+1u`（L224）。
- 收尾 `DataCacheCleanAndInvalid<ENTIRE_DATA_CACHE,CACHELINE_OUT>(matrix)`（L53）。

### 1.11 XDU · lstsq_panel_lu200.h（251 行，逐行）——200 维 8 列面板 + StageRhs

- 模板参数 `StageRhs`（L20）：LU 时把 RHS 列接在面板第 9 槽（`pitch+Zq2(StageRhs)`，L105/L160/L193——**面板槽位由模板编译期扩展**）；StageRhs 时收尾把 B 面板写入 output_ 并置 initialForwardReady_（L50-53）。
- FactorPanel 三档消元（L72-100）：StageRhs&&transferCount>64 走 UpdateWidePivot（64 内掩码 + 64 外整段 Muls/Axpy 双段 L117-149）；transferCount≤64 走 UpdateShortPivot（L152-165）；否则 UpdateScalarPivot（`count>=104u&&c<4u` 广播 L179-190，否则 Axpy L191-199）。
- SwapPivot（L103-114）：面板行交换 + `Adds(rows_,factors_[j*n],0,n)` 三行 UB 交换。
- SolveUpper（L204-230）双态：StageRhs 用 Brcb+MulAddDst 宽块（L207-219），否则 counter-mask Axpy（L221-228）。

### 1.12 XDU · lstsq_residual_reduction.h（198 行，逐行）——补偿归约原语库

- **MergeCounterResidualHalves\<Offset\>**（L20-38）：单步 TwoSum 折半——highOut=highIn+highIn[Offset]、low 就地 +low[Offset]（L24-25），误差链 rounding=highOut−highIn→scratch=highOut−rounding→scratch=highIn−scratch→rounding=highIn[Offset]−rounding→scratch+=rounding→low+=scratch（L27-36）——注释直书"high planes alternate between stages, low plane accumulates each TwoSum error in place"（L17-18）。
- MergeStridedResidualHalves\<Offset,Count,Repeat,Stride\>（L40-58）：跨步版同构（Zq0{1,1,1,Stride,Stride,Stride}）。
- TinyResidualProducts（L83-112）：256 lane 双段乘法重排——MulAddDst 直接把三个交叉积打进 low（L96-98，**MulAddDst 用于乘法累加**而非加法），随后 1536/1792→1728→1760 三档掩码折半（L101-111）。
- WriteCompensatedResidual（L186-198）：标准化 `out = ss + tt`，ss=bb+neg 两步 TwoSum、tt 收尾低项（L190-197）。

### 1.13 XDU · lstsq_rectangular_solve.h（127 行，逐行）——m>n 兜底 QR

- Qr（L32-60）：标量 Householder——**缩放防溢出** `scaled=Divide(lu[row*n+j],largest); norm=largest*sqrt(sum)`（L43-47）；`beta = alpha>=0 ? -norm : norm`（L49）；`tau=Divide(beta-alpha,beta)`（L54）；`largest==0 continue` 跳零列（L41）。
- Refine（L63-101）：3 轮，每轮逐行 Product(a,x) 双积 + `Sum(rh,-p.hi)/RoundAdd/RoundSub` 十槽 double-double（L71-85），前代+回代（L88-97）后 RoundAdd 更新 x（L98）。

### 1.14 XDU · qr/lstsq_qr_factor_diagnostic.h（435 行，逐行）——QR Cube 侧总装配

- 常量布局（L17-18）：Group=397824 floats/batch；Goff=256、NegOff=65792、QtOff=131328、InvOff=196864、InvNegOff=205056、second=213248、z=278784、errorLines=344320、stagedB=352768、wide=356096。
- qr_factor_probe::Cube（L24-221）：`SetHF32Mode(false)`（L33）禁 HF32；CacheA/CacheB 用 Nd2Nz 16 块（ndNum=16,nValue=16,dValue=256，L107-117）；IssueDualM32SignedPanel256（L38-45）LoadData→Mmad×2→Fixpipe g_/neg_ 双输出；dense 双 slot 乒乓（densePending_[2]/denseSlot_^=1，L156-192 注释"Fixpipe 后 SetFlag(FIX_M) 延迟回收"）；Store（L69-72）`SetAtomicAdd<float>() + Fixpipe + SetAtomicNone`——Cube 侧原子累加。
- **WriteQrHeader / 魔数协议**（L228-266）：workspace 首块 64 词头，0x51524631("QRF1")、0x53544731("STG1")、0x51465232("QFR2")、0x48594231("HYB1")、columnLayout=0x43464132("2FAC")、reduced=0x52483433("3HR4")——**跨核/跨阶段状态全走带魔数头**（与 njust SGJF/IR2N 同套路）；WriteQrError/ReadQrError（L268-288）4 lane errorLines 汇总。
- 头文件用 `#include` 串联 8 个 QR 头（L290/L407-418），vector_common 必须先于 VectorNormalize200 编译——**include 顺序敏感**。
- 入口 Run（L419-434）：`t.batches>4 || GetBlockNum()!=t.batches*4u return`——恰好 1 AIC + 4 AIV lane/batch；AIC：Gram→Factor→CrossCoreWaitFlag(4)→LeftTrsm128→SetFlag(5)→WaitFlag(6)→SecondGram→SetFlag(7)→Polynomial7→PrepareFactoredApply→ConsumeRhs（L425-428）；AIV 按 LogicalN 选 VectorNormalize200 / VectorBounded256（L429-433）。

### 1.15 XDU · qr/lstsq_qr_vector256_dispatch.h（311 行，逐行）——AIV 侧多项式迭代

- StageFactorPanels（L23-36）：32 列一批，`CrossCoreSetFlag(2)+SyncAll+SetFlag(0)+WaitFlag(1)+SyncAll` **双屏障每批**（L33-34）——lane0 算对角、lane1-3 分块 B（`lane==0u ? Diagonal : StageBChunk`，L31）。
- PreparePolynomial（L62-89）：每核 32 行 `row=lane*32; row+=4*32`——**H = I − Gram 拆两遍**：`Muls(hwork,-1)+AddSparseDiagonal(2.0f)` 存 h，再 `Muls(retained,-1)+AddSparseDiagonal(1.0f)` 存 retained（L71-74，两份符号不同的 I−G）；逐行误差平方折半累加 errorSquared_（L75-78）写 errorLines；`SelectInitialDegree` 决定 widePolynomial_（L83）。
- RunWidePolynomial（L91-117）：4 phase 幂迭代——ep 平面存 E² 幂，`UpdateSecondPower`（phase0）→ quarticPolynomial_ 时 phase2 `AddPolynomialPower(h,e4)`（L104-108）；降阶断点 `quadratic&&phase0 || cubic&&phase1 || quartic&&phase2` break（L114）。
- **SelectActualE2 降阶门**（L213-232）：全 batch 误差汇聚后分级——`value<0.000244140625f`（2^-12）→ quadraticPolynomial_；`<0.0009765625f`（2^-10）→ cubic；`<0.015625f`（2^-6）→ quartic（L220-227）——**多项式阶数由实测误差平方决定，不是编译期常量**。
- Diagonal（L269-311）：32×64 增广 [G|I] 块消元——`Div(actualRow, aug[k*64], draw[k*8], 32)` 抽对角做除数（L282），MulAddDst 消元 ValidMask（L288-289）；PackedPivotCheck 位型校验：`Maxs/Mins 裁剪到 [1,0x7f7ffffe] 后 Compare(EQ)` 位型不变才算有效（L295-303），否则逐对角标量检查（L306）。
- PrepareFusedIndices（L251-267）：Min/Max 双下标表造转置 gather（`Min(ti,ci,broadcast)`+`Max(ti[2048],...)`，L263-264）。

### 1.16 XDU · qr/lstsq_qr_vector_common.h（169 行，逐行）

- **Normalize 两遍读幂归一**（L106-153）：8 worker（`lane*2+subblock`，L116）先 `Abs+ReduceMax` 全局最大→`power.u=((253u-exponent)<<23)` 造 2^(253-e)（L136，**指数域直接造归一化因子**，exponent∈[7,247] 否则 1.0）→ 第二遍 `Muls(input,inverseScale)+Gather(trans_)+DataCopy(qt_[row],{256,4,0,28})` 转置写（L137-147）；LogicalN==200 时对角补 1.0f（L140-142）。
- AddSparseDiagonal（L93-104）：对角线加 bias 用掩码 `0x8040201008040201`（每 8 元素组第 k 个，L95）+ `UnaryRepeatParams{32,32,8,8}` 步进——**掩码乘 stride 一次指令给 32 行各加一个对角**。
- StageBChunk（L36-60）：B 列按 `rhs=lane-1; rhs+=3` 交错认领（3 RHS 分 3 lane，L40/L70）；域检查 `bDomainOkay_`（L43-45）后写 flag 词（L55-58）。
- StoreDiagonalInverse（L19-34）：`Sqrt(draw)` 归一对角 → `Div(inverse, inverse, scales, 1024)`（scale 8 组广播 L26-30）→ 正负双份写 inv_/invNeg_（L31-32）。

### 1.17 XDU · 小头三件 + tiling

- lstsq_transport_alias.h（L16-27）：**Zq 宏别名的权威解码**——`Zq0=BinaryRepeatParams、Zq1=PipeBarrier、Zq2=uint32_t、Zq3=uint64_t、Zq4=uint8_t、Zq5=HardEvent、Zq6=ReinterpretCast、Zq7=LocalTensor、Zq8=DataCopyExtParams、Zq9=BrcbRepeatParams、ZqA=SetVectorMask、ZqB=SyncEdge`。62 号 4.2#10 的"构建期宏注入"应修正：**这是源码级 #define 显式别名**（文件名 transport_alias 直说），`ZqB<Zq5::V_S>()` 即 `SyncEdge<HardEvent::V_S>()`，`kernel.vr_[10u*p].template Zq6<Zq2>()` 即 `template ReinterpretCast<uint32_t>()`。
- lstsq_scalar_guard.h（L19-47）：QuietNaN 位型 0x7fc00000（L23-28）、SignedInfinity 保留符号位拼 0x7f800000（L32-38）、ReciprocalSeed（volatile 1/diagonal，L39-44）——注释直书"zero divisor 使补偿商失效，保留信号而不执行两次除法"（L21-22）。
- lstsq_compensated_tile_product.h（L19-40）：向量化 double-double 乘——Mul(high,left,right) + Mul/4×Add(low, leftHigh*rightHigh−high + leftHigh*rightLow + leftLow*rightHigh + leftLow*rightLow)。
- linalg_lstsq_tiling.h（L22-29）：tiling 结构仅 6 字段 m/n/k/batches/pitch/residualElements——**所有布局常量编译期定死，tiling 极简**。
- tiling_key_linalg_lstsq.h（L18-39）：ASCENDC_TPL_SEL 三组（BIG 0×SHAPE{0,5} / BIG 1×SHAPE{0-4,7-9} / BIG 0×SHAPE{6,10,11}）。

### 1.18 XDU · 批量扫描归类（tiny/ packed/ square/ legacy/ qr 剩余 ≈50 头，结构扫描未逐行）

- tiny/（8 头 1,352 行）：KernelTinyFastContext15（static_assert TinyN==15，noinline RestorePristine15/BuildTinyInverseLegacy15，fast_context15.h L16-51）、KernelTinyFastContext16（继承 FixedSquareLayout<16,1,16>，fast_context16.h L16；位型门 `(normBounded&0x000303ff)==0x000303ff` L157；**pivotUpperBits=0x7149f2ca IEEE 位型魔数**，fast_compute L102/L222 + pivotSpan 位差校验 L252）、KernelTiny（tiny_fallback.h L18）、TinyScalarTriangular（scalar_triangular.h）。
- packed/（6 头 1,312 行）：lstsq_fast_context64/50（TryTask 风格 context）、fast64_compute/transport、fast50_compute（359 行，62 号 1.22 的 packed 传输/计算分离实体）。
- square/（17 头 ≈3,000 行）：generic_square 总装 + factor_build_augmented50/solve_consume_augmented50（298/230 行，50 维增广构建/消费）、square256_factor_qr_uniform_domain_batch_read256（354 行，QR 统一域批量读）、square256_dispatch（285 行）、large_pipe200/256、small_pipe64、residual_refine_small_single64（277 行）。
- legacy/（4 头 612 行）：lstsq_legacy/factor/compute/transport——兜底链末端。
- qr 剩余 6 头（cube_solve 294/cube_transport 266/cube_compute 275/vector200_factor 70/vector200_transport 312/vector256_factor 96/vector256_input 81）：Cube Solve/Transport/Compute 与 Vector200 系（62 号 1.22 已列目录）。

### 1.19 njust solve · TinyExact / TinyOriginalRows / SmallCrout / SmallComplete / SmallExact（L179-1020）

- **TinyExact\<N\>**（L179-336）：16 列增广 GJ——列 Gather（colIndex=i*RP*4，L213）+ WholeReduceMax 主元（L269-271）+ Brcb/MulAddDst 全列消（L282-285）；`Gather(x,mat,colIndex,2*D*4,N)` 抽 B 列解、`Gather(inverse,mat,inverseIndex,0,ND)` 抽单位阵（L249-250）；1 轮修正 `iteration<1`（L251，**循环壳只跑一轮**）；Residual 4097 拆位 + 4 级 shiftIndex Gather 折半（L288-331，shiftIndex 预造见 L223-231）。
- **TinyOriginalRows\<N\>**（L339-494）：**无行交换 GJ 变体**——主元行原地归一（L437），已选行用 `xt.SetValue(pivot,0)` 位活跃掩码从主元搜索中剔除（`Mul(ab,ab,xt,D)` L432），置换记进 `delta.SetValue(j,pivot*RP*4)`（L439）+ inverseIndex 偏移修正（L409-411）；解 Gather 后 `Muls(x,x,-1)`（L413 尾注：增广符号为负）。
- **SmallCrout\<N\>**（L497-669）：D=64/RP=72 归一化 LU——注释直书 **"PA = D * Ls * U: the row's earlier lower entries are scaled by its own pivot"**（L579）；permIndex 置换 + invDiag 表；消元 `MulAddDst(mat[(j+1)*RP+off], broad, row[off], RP-off<64, N-j-1, {1,0,1,RP/8,1,0})` 64 分块（L583-585）；Upper/Forward 用**单行掩码 MulAddDst**（`below[2]={all&(~0ULL<<(j+1))}`，L599）；残差两段归约：64→8 折半树（L625-637）+ DataCopyParams pack{N,1,D/8-1,0} 压缩 + 3 级 shifts Gather（L640-652）。
- **SmallComplete\<N\>**（L671-848）：**完全主元**（行+列）——列主元搜索 WholeReduceMax 两段（先 64 lane 4 组 L743，再 2 选 1 L744-746）；列交换用单列掩码 `Muls(mat[pivotColumn/8*8],broad,1.0f,pm={1<<(pivotColumn&7)},N,{1,1,RP/8,1})`（L754-757）；columnPerm/inverseColumn 双置换，解向量经 `Gather(delta,x,inverseColumn,0,N)` 逆置换（L727/730）。
- **SmallExact\<N\>**（L851-1020）：列主元 + **收敛门**——修正量相对变化 `Div(ab,ab,coef)+WholeReduceMax` 后 `change>0.1 return false`（L909-911，62 号 1.19 的 rescue 链判定实体）。

### 1.20 njust · ColumnFactor\<Right\> / BlockedFactor（L1024-1283）

- **ColumnFactor\<Right\>**（L1024-1161）：256 维左右双列面板分核（C=128，Right 核 CP=136 容 B 列）——owner（!Right）8 列一批 Factor 并把消元记录发 GM：每列 record = 1 pivot + N 系数（`record[slot*(N+8)+8]=coef`，L1146-1151）+ `Send/Receive` 成对 Fence 四件套（L1105-1112）；Right 核重放 `Swap(j,pivot)+DataCopy(coef,record[q*(N+8)+8],N)+Eliminate(j,0,false)`（L1076-1083）；右半段 C..256 各核独立无通信（L1086-1097）；L 系数就地保留 `Muls(mat[(j+1)*CP+(local/8)*8], column, -1, mask={1<<(local&7)}, N-j-1, {1,1,CP/8,1})`（L1129-1132）。
- **BlockedFactor**（L1164-1283）：N=200 单系统 AIC+AIV 对——AIC 16 面板 Schur（`Multiply(p,r,c,m,n)` 完整 Cube 五步：Nd2Nz→LoadData 2D→LoadDataWithTranspose→Mmad(cmatrixInitVal=true)→Fixpipe，L1261-1277，static_assert "N200 padded argmax fits UB withoutSelect" L1171）；AIV PanelPivot：`WholeReduceMax(maximum,ab,64,4,...)` + **GetReduceRepeatMaxMinSpr(bits,pivot) 直取下标**（L1243-1244）；L 列保留 packedMask `0x0101010101010101ULL<<(j&7)`（L1257-58）；面板 L/U 两块 GM 下发（pl/pu 两个 DataCopyExtParams L1217-1219），Cube 乘积回读 Subtract（L1221-1231）。

### 1.21 njust · PairBlockedFactor\<Right\> / OriginalRowSchur（L1286-1684）

- **PairBlockedFactor**（L1286-1454）：256 维 264 行距双面板 + 共享 Cube——TOTAL 196608 UB 断言（L1290）；owner 发布 272 词 record（`DataCopyParams q{16,2,CP/8-2,0}` 拆 16 列×2 段，L1332-1333）；非 owner Receive 后 Swap+PackedPivot（16 面板行交换 packedIndex=(q*N+r)*4，L1303/L1419-1439）；Cube 侧分两波 flag（乘 U12 用 flag2、乘尾部用 flag1，L1318-1325）；Subtract 从 logs GM 差集（L1410-1418）。
- **OriginalRowSchur**（L1457-1684）：4 quad（128×128）+ 8 AIV，Schur 象限保持原行序（注释 L1456 "Keep Schur quadrants in original-row order; defer the logical row permutation"）——Lanen256_PanelTail（L1545-1565）：16 面板原行序 LU（GetReduceRepeatMaxMinSpr 主元 L1553、active.SetValue(pivot,0) 行活跃掩码 L1555、l11 16×16 单位下三角 L1560-1563）；U12（L1588-1599）按 perm 重排取 S 列块再 15 步 Axpy 消；PrepareL/PrepareNegativeU（L1600-1609）双 quad 造 Cube 操作数；WideDiagonalInverse\<Lower\>（L1619-1645）64 块三角逆（上三角逆序 Gather coef + MulAddDst；下三角正序）；InitSolveTransposeIndex（L1610-1618）：`CreateVecIndex+And 31+ShiftRight 5` 造 [row][col] 转置偏移；PrepareSolveCache（L1646-1661）32 行 U⁻¹ 缓存写回。

### 1.22 njust · Lanen256_CubeLUT16 / SharedDot2 / SharedResidualSolve16 / NoPPSolve16（L1688-2212）

- **Lanen256_CubeLUT16**（L1688-1838）：16 块三角逆查表——D16\<Pivot\> 主元版（availableRows 位掩码 `WholeReduceMax(maximum,ab,enabled={availableRows,0},...)` L1749-1750）失败降级 **D16Identity**（注释 L1732 "Keep the exact AIC stage/flag counts. No invalid diagonal or index is used"——**降级路径也要保持 AIC 侧事件计数**）；非主元版 L 系数幅值检查 `v.f<=256.0f` 不达标重试 D16\<true\>（L1762-1765）；factorGood 状态写 kOS_L11 共享（L1717-1718）；CubePublish CO1 NZ 布局注释"columnTile*M*16 + row*16"，行/列双向 Fixpipe 切片（L1797-1800）。
- **Lanen256_SharedDot2**（L1842-1911）：8 AIV 残差分片（worker 32 行 tile8）——每 tile 取**公共归一化 2 幂 sigma**：`exponent=((maxBits>>23)&255)+10`，域校验 `exponent>13&&exponent<254` 否则 valid=false（L1890-1894）；`Add(zz,pp,ss)+Sub` 提取高位 + BlockReduceSum/WholeReduceSum 两级 Lanen256_ExtractSum（L1866-1869）；残差 = `b−high` 的 TwoSum 补偿链（L1904-1905）；调试包 pk 写 0x53445231("SDR1") + GetSystemCycle 耗时（L1862）。
- **Lanen256_SharedResidualSolve16**（L1912-2061）：pair（worker/2）分工 lower/upper 三角驻留（`Offset(block)= lower? B*B*block(block+1)/2 : B*B*(NB*block-block(block-1)/2)` 三角压缩布局 L1972）；块状 Solve（BlockReduceSum 逐 64 列 L1990-2005）；残差门 **rn≤2.5e-9*(bn+1e-20)**（L1985）；3 轮 extra IR 的 flag 通信（lower 发 `flag.SetValue(0,more)+Tx(...3*512+pair*8)`，L1951-1957）；"Residual temporaries intentionally retire both resident triangles"（L1943-1944 注释——残差复用三角缓冲后必须重载）。
- **Lanen256_NoPPSolve16**（L2063-2212）：无 partial-pivot 版（factorGood=false 时用），Lanen256_ResidualDot2 增加 `Muls(ss,ss,0.000244140625f)` 2^-12 二次提取（L2191）四段归约。
- **Lanen256_TryCubeLUT16**（L2214-2227）：全 batch 决策汇聚——每核写 decision[8+idx*8]，`GetBlockIdx()==0` 汇总写 decision[0]（L2223-2224），AIC 侧 `CrossCoreWaitFlag(7)+DataCacheCleanAndInvalid<uint32_t,SINGLE_CACHE_LINE,CACHELINE_OUT>` 读（L2219）。

### 1.23 njust · Solver\<OnChip,UseExtractedResidual,BlockTri16\> 主体（L2232-3317）

- UpdateRows（L2576-2593）：**8 RHS 行打包消元**——注释 "Eight RHS rows fill the 64 FP32 lanes. The pivot RHS is reused per block"；`BinaryRepeatParams p{stride/8,1,0,8*blocks,8,0}` 让 8 行 RHS 一次 MulAddDst。
- PrepareTriangle（L2540-2562）：非 OnChip 时**三角压缩打包**（`dotIndex[i]=(offset-(lower?0:i))*4` 三角偏移表 L2550-2557）——全 LU 超 UB 时只装需要的三角。
- RowResidual（L3092-3196）：d>16 时 sigma 提取精确归约——`exponent=((scale.bits>>23)&255)+logd+2`（L3139，**exponent 加 logd+2 上界保证归约精确**），注释 "Both extracted sums are exact: common integer units and fewer than24 significant sum bits"（L3143-3144）；提取后 4 项 CompensatedScalar 合成（L3156-3161）；不达域走 volatile TwoDiff 标量链（L3165-3191 注释 "Volatile enforces the error-free scalar TwoDiff order"）。
- Refine（L3198-3302）：residual→permute→ForwardSolveRows→BackSolve(true)→Add x；paired 多 RHS 经 GM 交换 worker 残差（L3247-3261 mask={1<<c} 单列提取）。
- Lanen200_TryExtractedResidual（L2875-2959）：每 tile 行独立 sigma（`Gather(sigma,maxPairs,maxIndex,0,Tile)` L2923 逐行取）+ `Adds(sigma,10U<<23)` 指数+10（L2932-2933）+ sigma*2^-12 低段；域失败 `FromGlobal(mat,wg,N*rp) return false` **先回滚 LU 再报失败**（L2931）。
- CompensatedScalar（L2806-2815）：volatile 全程 TwoSum 标量核。

### 1.24 njust · Lanen64/RootN50/Lanen200 系列类（L3319-4617）

- **Lanen64_Tiny16**（L3320-3405）：`TransDataTo5HD` 列主序转置（src/dst PhyAddr 数组 16 项手造 L3353-3359）；主元门限启发 `search = j<(3*N)/8`（L3378，前 6 步全搜后靠 GetSFFValue 首活跃行）；`Adds(coef,coef,1.0f,chosen)` **主元对角 +1 技巧**（L3396——选中系数变 d+1，行归一含自身）；解 `Gather(x,mat,oi,N*CP*4,N)+Muls(x,x,-1)`。
- **Lanen64_JointNarrow64**（L3790-3896）：64 维双 RHS——A 一次连续搬 + 4 次 TransDataTo5HD（L3826-3835 注释 "A and B each enter UB as one contiguous transfer; expansion has no GM accesses"）；**带符号主元规则**（注释 L3863-3866 "The pivot rule is signed maximum, not magnitude maximum... SPR contains the original signed float; no dependent UB read or quantized sign encoding is needed"）——`WholeReduceMax` 值 ≤0 时改用 `WholeReduceMin`（L3868-3877）；AA 死区复用 paddedCI/row（L3841-3844 注释 "Original AA is dead after all four transposes... reuse two disjoint 128-word intervals"）。
- **Lanen15_NarrowSolve**（L3712-3787）：15 维 D=16 RP=24，`Brcb(mat[D],broad,-1)` B 列整体负号写入（L3743），前 6 列必全搜（`search=j<6` L3759）。
- **RootN50 系**（L4260-4487）：N=50 D=64 CP=72——ContiguousIO 把 A/B 原始连续读入后 `Gather(fmt,raw,ti,0,N*D)` 重排（L4356）+ lane0/lane1 双 RHS 掩码展开（L4360-4361）；ColumnMajor50 行距补零 `paddedRows={0xfffc}` 清 48-50 行（L4441-4442）+ **paddedCI 128 词扩展**（注释 L4446-4447 "Gather may read all repeat indices even with masked output; pad CI to 128 words"）。
- **Lanen200_SharedFactor**（L3900-3981）：一份 LU 广播 4 worker——`for lane<4: DataCopy(wg[lane*ELEMENTS],mat,N*RP)+DataCopy(wg[...+N*RP],piv,N)`（L3970-3974）；static_assert "TOTAL*4==179552"（L3906）UB 预算精确断言。
- **Lanen200_GlobalPP32Factor**（L4114-4236）：32 宽面板 Cube——`for q<PB step16: Mmad(cmatrixInitVal=q==0)` CO1 累加（L4223-4228）。
- **Lanen64_SplitGJ16Factor**（L4491-4617）：GJ16 [−A|I]——quad0 把 A 乘 −1 写 product、负单位阵 208×208（`mat.SetValue(i*209,-1.0f)` L4531-4532）；FactorBlock 40×(40+24) 复合 **CP=[U | invL*P]**（注释 L4561 "Natural row order CP=[U | invL*P], only below-pivot rows update. P is folded in the right identity"），PREFIX=6 前 6 列全搜（L4562/4567），其余列 `Gather(dg,cp,zi,(j*R+j)*4,8)` 对角直取（L4570）；**块级域校验**——`ShiftRight(exponent,absolute,23)+Cast(CAST_NONE)+WholeReduceMax/Min(limits,ef,...,ORDER_ONLY_VALUE)`（L4574），`factorBad |= limits[0]>=255 || limits[8]<=0`（L4574 尾）；Cube UpdateAll 三次 Accumulate（ID×Raw + C×NORM + ID×NORM，L4599-4604，注释 "Identity is negative. Norm is negative. Clear selected old rows exactly"）；状态魔数 `domain.SetValue(0,0x53474a46U /*"SGJF"*/)+SetValue(1,factorBad)` 写 wg[N*RP+200]（L4550）。
- **Lanen64_SplitGJSolver**（L4619-5696）：Solver 变体——`BackSolve(){return;}` 空实现（L4924），回代由 **Lanen64_Replay**（L4735-4748）从 LP/UP 查表重放（BlockReduceSum 2-repeat 小块 + `Sub(compact,compact,sh)+DataCopy(compact[p],qu,B)`）；ForwardSolveRows=Lanen64_Replay（L5039）；32 行 tile 版 Lanen200_TryExtractedResidual（L5258-5338）注释 "A is dead after splitting; its buffer becomes the product error. P is dead after extraction high+rest; it becomes extraction low"（L5266）——**死缓冲复用省 scratch**。

### 1.25 njust · Lanen256_MatchedJacobi（L3598-3706）

- half 精度 Jacobi 预条件子——hm half 平面 81920 元素 + fp32 160KiB 段分离（L3607-3609）；Prepare 行匹配主导元映射（16 行块 `WholeReduceMax(pairs[r*8],absRows[r*N],64,4)` → 4 段取峰 `pairs.GetValue(r*8+q*2)` 与列 `chosen=%64+q*64` L3635-3639）；列冲突 `seen[column/32]&(1<<(column%32))` 查重失败 return false（L3640）；`Cast(hm[columns[r]*RP],aa[r*N],CAST_RINT,N)` 行系数存 half（L3648）；Apply：`scale.u=(254-exponent)<<23` 2 幂归一（L3659）→ 8 轮 half `Mul+WholeReduceSum×2+Add`（L3661-3669）→ Cast 回 + unscale；残差门 `rmax<=5.0e-5f*(bmax+1.0e-20f)`（L3617）；Lanen256_TryMatchedJacobi（L3688-3706）同 1.22 的决策汇聚模式。

### 1.26 jnu · splineconv 12 头（3,736 行全读，62 号记 11 个策略头）

- **spline_conv_tiling.h**（154 行）：24 个 MODE 常量，注释直书 **"MODE is an algorithm/resource family, never a graph identifier"**（L45-61）；packedMetadata 位域完整表（L69-92：N[16:0]/E[32:17]/zero rows[44:33]/mean[45]/coowned[46]/CI[54:47]，单边模式复用为 Kx/Ky/Kz/scale 域，含 "Field widths include N=65536, E<=64, zero rows<=512"）；constexpr 容量规则 `SupportBatchWidth`（16KiB 产品 scratch 上限 L123-131）、`UsePackedBilinearWeights`（32KiB 上限 L137-144）、`BilinearProductElementCount`（L148-152）——**Host/Kernel 共享同一编译期容量函数**。
- **spline_device.h**（41 行）：`Fence<E>()` 单对 Set/WaitFlag（L28-31）+ DirectUbAlloc。
- **spline_vector_ops.h**（142 行）：SplineC* 封装**官方指针 C API**（asc_copy_gm2ub/asc_add/asc_mul/asc_mul_scalar/asc_axpy/asc_brcb/asc_bfloat162float/asc_float2bfloat16_rn/asc_duplicate/asc_add_scalar，L50-142）；`FastAlloc` 相位偏移防 bank 冲突（`phase=((offset&511)+256)&511`，L20-25）；SplineCGet/Set 直接 `__ubuf__` 指针读写（L108-113）。
- **spline_single_gemv.h**（242 行）：PrefetchActualFeatureRow 逐 64B `DataCachePreload`（L31-41）；ReadActualFeatureWords `volatile __gm__`→`volatile __ubuf__` 8 词展开（L43-83）；FinishScalarRowGemv 标量读全行进 `uint64_t words[wordCount]` 再**下半 Muls/上半 Axpy 两批**（L104-136 注释 "Independent lower-half rows can issue together. Upper rows remain intact until their corresponding scalar multiply-add consumes them"）；PrepareSmallPackedSupportDmaGemv 8-lane 切片乘（L191-210）。
- **spline_support_math.h**（443 行）：FastReduce\<ROWS,CO\> 编译期折半树（L19-31）；**ContractCanonicalBilinear**（L36-65）先合 W（Muls+3 Axpy）再乘 x——注释直书 **"This reassociates FP32 operations and requires separate precision testing"**（L34-35）；EvaluateContiguousFourSupports 4 支撑并行 CI 树 + **广播缓冲死亡后复用**（注释 L113-114 "The feature broadcast is dead after all products... Each support now stores its own CO subrow in this reused buffer"，L119-123）；MultiplyPackedSupports asc_fma 上半交叉（L184-193，注释 "Device cancellation probes qualify multiply-add rounding on the target"）；MultiplySupportBatch CanonicalGrid 8-lane gather 切片（L261-272，注释 "All strides count 32-byte UB blocks"）；EvaluateSupportMessages 总分派（L336-371：packedBilinear → ContractCanonical → CanonicalSupports → 批量 Reduce/Accumulate）。
- **spline_sparse_math.h**（254 行）：RuntimeFeatureReduce 运行时行数折半（L21-35）；StageSupportWeightPackets 4 token `SetFlag(MTE2_V,EVENT_ID1+support)`（L94-106）+ DrainSupportWeightPackets（L107-111）；BlendSupportWeightPackets 合成有效核（L112-131）；StoreSparseZeroComplement `CountLeadingZero` 从高位到低位枚举占行补零区间（L163-187 注释 "Enumerate occupied rows in descending order... duplicate destinations share one bit"）。
- **spline_single_edge.h**（490 行）：RuntimeSingleEdgeWorker 三路计算（ComputeSmallFloat/ComputeOverlapped/ComputeGeneral，L114-200）；**实测回退记录**（L23-25 注释 "This matrix resource family regressed under packed feature DMA in stable ABBA. Keep its original paired scalar support arithmetic"——packed 反而更慢的案例）；CacheFloatSingleEdge 全输出单 owner（L264-314，`inputPrefix` 512B 前缀 + `wholeOutput` 全量零补后单行写 L300-312）；PartialOutputWorker（L318-475）：8 核 = 4 message worker（每核 64B 输出切片 channelOffset=worker*partElements L410）+ 1 zero worker，奇数 support pitch 防 bank 相撞（L385-388 注释 "The odd support pitch avoids coincident operand banks"）。
- **spline_grid_single.h**（265 行）：UnitCubeSingleEdge 8 支撑一次载入（L75-110，metadata 位域解码 L96-99）；GeneralSingleEdge 运行时 knot grid（ReadGrid 位域 L131-156：knotSizeX/Y/Z、scaleX/Y/Z、is3D 全从 packedMetadata 抠出）；负数回绕 `baseX<knotSizeX?baseX:baseX-knotSizeX`（L180-183）。
- **spline_row_owner.h**（463 行）：通用度数/维度行 owner——Basis 1/2/3 次闭式（L86-101，1/6 全用乘法）；CopyCachedWeightRows 4095 行上限分批（L49-71 注释 **"A2 blockCount has 12 bits: 4096 rows cannot be encoded as one multi-row transfer"**）；AccumulateKnotSupport\<reuseFullVectorMask\>（L128-160 注释 "only FP32 DMA or already-cached weights may preserve this mask across supports. Streaming BF16 Cast changes it and uses the count fallback"——**掩码跨指令保持的条件清单**）；Message 先 x@W 后乘 basis（L229-237 注释 **"Interpolating W first can overflow at max_float even when x@W and the required output are finite. The original global path uses this same stable product-before-basis order"**——数值顺序教学）；BuildOwnedEdgeList UB 攒批 `(destinationRow<<32)|edgeIndex` 打包（L303-314）。
- **spline_static_graph.h**（481 行）：每核一目的地 leader 选举（IsDestinationLeader：j<block 同目标即让位 L235-253）；SortDestinations 编译期双调排序网络（ES≤2/≤4/8 三档完全展开 L92-123）；StoreUnoccupiedMask 位掩码区间补零（L125-150）；AccumulateRowPair 双缓冲行乒乓（alternateFeature/rawFeature 交替 + EVENT_ID0/1 L298-323）；`e==2 时 meanScale 恒 0.5`（L387-392 注释 "In a legal two-edge graph, the current edge always matches its own destination, so count is exactly 2 here and its reciprocal is exactly 0.5"）。
- **spline_sparse_graph.h**（493 行）：SparseGraphWorker 四轴模板（Coowned/CacheFeatures/StaticEdgeCount/Paired）；零补 worker 分片 tileRows（WriteZeroTiles L204-241）；Paired 双边 slot（`secondSlot=4*kFloatVectorElements` + static_assert CI<=secondSlot L347-358）；非 leader 提前退出仍 drain issued DMA（StageMessage 注释 L247-253 "Duplicate-target nonleaders drain this issued DMA before returning"）；消息预计算 PrepareMessage（streamWeightStages 时 leader 先算首条消息 FinishStreamedGemv L303-311）。
- **spline_edge_io.h**（127 行）：ZeroSingleEdgeComplement——core1 专职零补（StagedControls 小输出族 N*CO≤1024 用 UB 控制块 L94-113；常规路径直接 GM scalar 读 endpoint，L115-126 注释 "Endpoints are immutable scalar controls. A direct GM read avoids a separate control DMA"）。

### 1.27 xjtu · splineconv 主干 L1-1519（逐行）

- **SplineBrcbUsingNormal64**（L23-38）：`__CCE_AICORE__==220` 时直写 vbrcb intrinsic **复用调用者掩码**（省 SetMaskNorm/ResetMask 对）——REUSE_CALLER_MASK 模板参数控制。
- Preload 系列（L40-95）：DataCachePreload 边/坐标 cache line；权重流式 4 token（`DataCopy 4 段 + SetFlag(MTE2_V,EVENT_ID4..7)` L82-95）。
- **KernelSplineSingleImpl**（L176-472）：单边全流水五阶段 BroadcastInitial/StartBlend/FinishBlend/Multiply/Reduce——`splitReady`（FIXED_INPUT 且小节点）把 Brcb 拆到 blend 之后重叠（BroadcastPartial L389-399 与 BroadcastLate L407-417）；fixedTinyTail 用 **SetVaReg + TailAddresses**（VA 寄存器地址列表 L331-340、L194-197）+ ReduceTiny 用 `TransDataTo5HDIntrinsicsImpl` 8 项地址对做列归约 + `BlockReduceSum`（L427-444）；disjointZero 零核并算（ZeroOtherRows L263-280，FIXED_NODES%4!=0 才启用 L212-213）。
- **KernelSplineEdgeOwnerLate**（L605-709）：≤8 边每核认领一条边——行区间 owner 扫描 + occupied 位掩码（SINGLE_MASK 单 64 位或 4×64 位 RecordSplineTarget L574-584）；ZeroRuns 用 `GetSFFValue<1>(occupied)` 提取位+区间补零（L562-572）；`DEFER_DEGREE` 延后度数统计（`degree=t.mean?GetBitCount<1>(pending):0` L630-631——省一次 PipeBarrier）。
- **KernelSplineNumericResident**（L711-840）：全输入常驻——ReadRouting 4 目标手展开 matching 位运算（L745-766，`pending=(matching&(ownBit-1))==0?matching:0` leader 判定一行写完）；degree 用 popcount 循环（L760-765）。
- KernelSplineHalfOriginalSeparateZero（L842-874）：4 零补核各 16 行。
- **KernelSplineOwnerImpl**（L884-1127）：8 模板参数全家桶（EARLY_WEIGHT/STREAM_WEIGHTS/SINGLE_MASK/FULL_LANE_TERMINAL/ALIGNED_ROWS/COMPACT/NATIVE）；`NodeIndex` FULL_LANE_TERMINAL 用 uint32 词视图读边（L1029-1034——**int64 边拆 2 个 uint32 词读，免 64 位标量读**）；`AdditionalContributions` noinline 抽冷（L1098-1126）；NATIVE 约束 static_assert（L885-886 "Native readiness requires full-lane streamed weights"）。
- **KernelSplineResident**（L1138-1296）：owner 分行——`rows=(t.nodes-owner+owners-1)>>t.ownerShift` 移位除（L1174）；ScanRouting 按 `(target&(owners-1))==owner` 认领（L1219，**owners 必须为 2 幂**）；mean 聚合双版：SCALAR_MEAN 标量逐行 vs 向量 `Cast+Maxs(1.0f)+BroadcastRows+Div`（L1262-1284）；BroadcastRows brcb 行广播（L1287-1295）。
- KernelSplineConv 兜底（L1298-1519+）：CSR head/next（`next_` 每核私有 edgeStride 段，注释 L1312-1313 "Private, cache-line-aligned regions avoid cross-core scalar store races"）；Accumulate Kahan 式补偿五步（L1455-1468）；DotMatrix 分 128 通道块（L1470-1483）；Polynomial 1/2/3 次闭式（L1485-1498）。

---

## 二、好在哪里（可学）

1. **Zq 宏别名体系可解码**（XDU lstsq_transport_alias.h L16-27）：12 个 Zq 宏一一对应框架类型——遇到 obfuscation 风格代码先 grep `#define Zq`，62 号 4.2#10 的"构建期注入"猜想可以修正为"源码级显式别名"。
2. **原子 Min/Max 合并 split-RHS 解**（XDU workspace L192-255）：两核各算全解、非本核列填 INT_MAX/INT_MIN，`SetAtomicMin/Max<int32_t>` 按 float 位型比较一次合并——免 CrossCore 归并树的解输出方案。
3. **幂和校验兜底数值域**（XDU workspace L60-64 / tiny_fallback L135-138）：A·A⁻¹ 对角和/因子行和折半归约后逐行 `v∈[0,1e30]` 检查——比逐元素检查便宜，一样能拦住 NaN/Inf 污染。
4. **对角免主元门**（XDU tiny_fallback L98）：`magnitude*8192>=inputScale`——输入最大值先 ReduceMax，对角只要不差 8192 倍就跳过全主元搜索，Tiny 16 常规输入直接快路。
5. **指数域造归一化因子**（XDU qr_vector_common L136 / njust Lanen256_MatchedJacobi L3659）：`power.u=((253-exponent)<<23)` 直接位型造 2^(253-e)——归一化不走 log/pow，两次移位完成。
6. **QR 降阶多项式由实测误差选阶**（XDU qr_vector256_dispatch L213-232）：H² 误差 <2^-12 用 2 阶、<2^-10 用 3 阶、<2^-6 用 4 阶、否则 7 阶——迭代次数自适应病态度，Cubic/Quartic 各省 3-4 次 256×256 幂迭代。
7. **qr_factor_probe 魔数头协议**（XDU qr_factor_diagnostic L228-266）：QRF1/STG1/QFR2/HYB1/2FAC/3HR4 六个魔数 + 偏移表 + 误差平方 + 有效性写 64 词头——跨阶段状态协议化，与 njust SGJF/IR2N（62 号三.17）同套路但字段更全。
8. **8-RHS 打包 MulAddDst**（njust Solver UpdateRows L2576-2593）：`BinaryRepeatParams{stride/8,1,0,8*blocks,8,0}` 让 8 行 RHS 填满 64 lane 一次消元——多 RHS 回代吞吐×8。
9. **sigma 提取精确归约的完整域论**（njust RowResidual L3133-3164 / SharedDot2 L1888-1897）：`exponent=((maxBits>>23)&255)+logd+2` 上界（保证折半和中不超过 sigma 单位）+ `>13&&<254` 下域校验 + 失败 valid=false 整链回退——把"什么时候提取和精确"写成了可复用判据（注释 "Both extracted sums are exact: common integer units and fewer than 24 significant sum bits"）。
10. **带符号主元的 SPR 直读**（njust Lanen64_JointNarrow64 L3863-3877）：WholeReduceMax 值 ≤0 时改用 WholeReduceMin——signed float 直接从 GetReduceRepeatMaxMinSpr 的 SPR 拿，免第二次 UB 读。
11. **主元对角 +1 统一归一**（njust Lanen64_Tiny16 L3396）：`Adds(coef,coef,1.0f,chosen)` 把选中系数变 d+1，行归一与外层消元共用同一条 MulAddDst——省一次单独归一指令。
12. **MASK 跨指令保持的条件清单**（jnu row_owner L128-132 注释）：只有 FP32 DMA 或已缓存权重可跨支撑保持掩码；流式 BF16 Cast 会改掩码必须 fallback 计数模式——把平台怪癖写成注释规则。
13. **先 x@W 后乘 basis 防溢出**（jnu row_owner L229-237 注释）：先插值 W 再乘 x 可在 max_float 处溢出，即使最终结果有限——乘积顺序的数值教学（与 62 号二.10 的 Kahan 分层纪律同类）。
14. **编译期容量函数 Host/Kernel 共享**（jnu tiling L123-152）：SupportBatchWidth/UsePackedBilinearWeights 以 constexpr 同时参与 host tiling 判定与 kernel static_assert——容量规则单点维护。
15. **零补区间的位枚举**（jnu sparse_math L163-187 / static_graph L125-150）：CountLeadingZero 从高到低枚举占行、区间 CopyPad 补零——重复目的地共享一个 bit，无需额外存储。
16. **int64 边拆 2 个 uint32 词读**（xjtu OwnerImpl NodeIndex L1029-1034）：FULL_LANE_TERMINAL 用词视图绕开 64 位标量读——GM 标量读粒度优化的具体手法。
17. **vbrcb 复用调用者掩码**（xjtu L23-38）：220 硬件直写 intrinsic 省一对 SetMaskNorm/ResetMask——`__CCE_AICORE__` 条件编译保 CPU debug 兼容。
18. **DEFER_DEGREE 延后 popcount**（xjtu EdgeOwnerLate L630-631）：mean 才需要度数，延迟到 ProcessPending 后 GetBitCount——省每边一次 PipeBarrier。
19. **FastAlloc 相位偏移防 bank 冲突**（jnu vector_ops L20-25）：`phase=((offset&511)+256)&511` 让相邻分配错开半周期。
20. **实测回退的诚实记录**（jnu single_edge L23-25）：packed DMA 在 stable ABBA 下回退到成对标量算术——"优化"被实测否决后保留快路径并注明原因，比注释 TODO 更有价值的工程记录。

---

## 三、不容易想到的（需要注意）

1. **共享层 Operations 的"直通壳"陷阱**（XDU workspace L69-74 / triangular_solve L20-25 / refinement L20-33 / lu_factorization L20-25）：多个共享函数体只剩 `{kernel.Xxx(...);return;}` + 空括号死块——看似多路分派实为恒等转发；读 XDU 时别在壳层找逻辑，直接跳到 kernel 类同名方法。
2. **pivot 表按 float 编码**（XDU lu_factorization L65 `piv[j]=float(int32_t(pick))` + triangular_solve L38 `int32_t(piv[j])`）：置换表复用 float 缓冲区，读回要 int32 反解——njust/62 号各家的 pivot 是 int32 数组，两族不可混抄。
3. **广播消元有面板位置门槛**（XDU blocked_lu256 L156 `count>=128u&&c<3u` / panel_lu200 L179 `count>=104u&&c<4u`）：Brcb+MulAddDst 广播路径只在前 3-4 列启用，后面列走 counter-mask Axpy——"广播一定更快"不成立，剩余行数少时指令数反超。
4. **Gather masked 输出仍读全 repeat 下标**（njust RootN50_ColumnMajor50 L4446-4451 注释自证）：掩码只截输出，读侧仍按 repeat 全量访存——CI 表必须 pad 到 128 词防越界读；这是 Gather 的平台级怪癖，XDU/njust 都在用 pad 化解。
5. **`maximum==maximum` 是 NaN 探测**（XDU workspace L40 / triangular_solve L249）：归约结果 NaN 时 candidate 不可信，回标量扫描——主元选择的三级回退（ReduceMax→校验→标量）里第二级校验就是这句。
6. **降级路径必须保持事件计数**（njust CubeLUT16 D16Identity L1731-1736 注释）：factorGood=false 时走恒等路径但 AIC 侧 stage/flag 计数不能变——混合核流水里"什么都不做"也要做满同步轮数。
7. **L 系数保留的 packedMask**（njust BlockedFactor L1257-58 / Lanen200 L3954）：`0x0101010101010101ULL<<(j&7)` + `UnaryRepeatParams{RP/8,1,RP,8}` 按 8 行组跨步——列保持与行消元用两条不同 stride 语义的指令，混用必错。
8. **SetVaReg/TransDataTo5HD 地址列表协议**（xjtu TailAddresses L331-340）：16 个 uint64 物理地址成对描述 (src,dst)——TransDataTo5HD 的源/目数组是地址表不是张量，stride 参数含义与 DataCopy 不同。
9. **LR 双工作区乒乓 + WaitFlag(MTE3_MTE2) 反向等待**（XDU blocked_lu256 L231-246）：tile 循环里对**写完成事件**等待（SetFlag<MTE3_MTE2>(slot) 后下轮 Wait）——MTE3→MTE2 依赖是"写完才能覆盖读"，方向别写反。
10. **Brcb 的 repeat 语义按 32B 块**（jnu vector_ops SplineCBrcb L103-105 传 uint32 指针；xjtu BroadcastRows L1287-1295）：dstBlkStride/dstRepStride 单位都是 32B 块，BroadcastRows 注释 "Each brcb repeats eight source scalars, each into one 32-byte block"——Brcb 广播粒度是 8 float=32B，不是逐元素。
11. **O(E) 全边扫描 vs 私有边桶**（jnu row_owner Direct L264-288 vs RowDirect L378-413）：Direct 每核对全边表扫描找本核行，E 大时退化；usePrivateEdgeBuckets 时先 BuildOwnedEdgeList 攒批再处理——图算子分核的两种扫描成本要按 E/N 比值选。
12. **残差缓冲复用三角缓存后必须重载**（njust SharedResidualSolve16 L1943-1945 注释 "Residual temporaries intentionally retire both resident triangles. Reload all consumers before using them again; include this in whole cost"）——省内存的复用会把重载成本算进总账，不是免费的。
13. **QR lane 分工的 subblock 细节**（XDU qr_vector_common L116 `lane*2+subblock`）：AIV 双 subblock 都参与归一化（8 worker），但 factor/polynomial 阶段只按 4 lane 分——同一 batch 两级并行度切换，抄错会死锁或重复算。
14. **权重 token 与特征 token 分离**（jnu sparse_math L94-111 EVENT_ID1+support vs EVENT_ID0）：4 个权重 DMA 各发一个事件、首行特征独立一个——BlendSupportWeightPackets 逐 token Wait，非 leader 只 drain 不算——事件编号是稀缺资源，EVENT_ID1+3 要留给权重族。
15. **行 owner 的行区间用乘法分配**（xjtu L615-616 `rowBegin=t.nodes*core/cores`）：不是等宽整除——最后核吃余数；配合 occupied 位掩码补零才能无缝拼接输出。

---

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏/写险的（反面实录）

| # | 位置 | 问题 |
|---|---|---|
| 1 | XDU 共享层 5 处直通壳（workspace L69-74、triangular_solve L20-25、refinement L20-33、lu_factorization L20-25、tiny_fallback EmitSquareDma L20-26） | 函数体 `{kernel.Xxx(...);return;}` 后留空死块——重构残留；新增分派分支时极易把逻辑写进永不执行的空块 |
| 2 | njust TinyExact L251 | `for (iteration=0; iteration<1; ++iteration)` 循环壳只跑一轮——要么该写 `constexpr` 展开要么真循环，留着循环结构诱导读者改 upper bound 时误以为有多轮 |
| 3 | njust TinyOriginalRows 无交换 GJ（L428-443） | 主元对角为 0 时 `1.0f/diagonal=inf` 直接写进归一行——靠 active 位掩码让后续搜索跳过，但消元系数链已被 inf 污染；对照 SmallExact 的 0.1 变化门（L909-911）+ rescue 才是完整防护，Tiny 版没有等价门 |
| 4 | njust Lanen64_SplitGJ16Factor FactorBlock（L4562/L4567） | `PREFIX=6` 前 6 列全搜、列 6..15 直接取对角（L4570）——假定前面消元已使尾部对角占优，主元质量弱于全搜版；factorBad 域校验兜底但主元次优风险静默存在 |
| 5 | xjtu KernelSplineResident ScanRouting（L1219） | `(target&(owners-1))==owner` 隐含 owners 为 2 幂，无 static_assert——host 配置非 2 幂 owners 时**静默漏边**（节点被跳过且无报错） |
| 6 | xjtu AdditionalContributions（L1098-1126） | 重新 InitArena 后只 Bind coord/edge/edgeWords，不 Bind x/weight/output——weights/features 全靠调用前的 arena 残留内容（NATIVE 快路特化），任何调用顺序变动即读脏数据 |
| 7 | jnu ContractCanonicalBilinear（L34-65 注释自认） | "This reassociates FP32 operations and requires separate precision testing"——重结合浮点顺序换指令数，作者明示需单独精度测试；直接抄进精度敏感场景=埋雷 |
| 8 | jnu spline_static_graph StoreLargeComplement（L429-437） | e>8 时零补用 O(e²) 标量插入排序——与 L92-123 精心展开的双调排序网络（仅 e≤8）形成反差；大边数图走此路径补零成本超计算本身 |
| 9 | XDU tiny15 fast 的 IEEE 位型魔数（tiny15_fast_compute L102/L222 `pivotUpperBits=0x7149f2ca` + L252 pivotSpan 位差） | 用浮点位型整型比较做主元门限——快但不可读不可移植，换平台/换编译器位型假设即失效；读代码时必须还原成 float 语义才能评审 |
| 10 | XDU qr_factor_diagnostic include 顺序（L290-418） | 8 个 QR 头在一个文件里按序 #include，vector_common 必须先于 VectorNormalize200——拆文件重构时顺序错即编译炸或静默特化错位 |

### 4.2 读者容易踩的坑（解读陷阱）

1. **"共享 Operations"不是虚函数多态**：XDU 全部走 `static inline + template<class Kernel>`，kernel 传引用进去——没有 vtable，没有运行时分派；把 Operations 当基类继承体系读会找错"重载"。
2. **`ZqB<Zq5::V_S>()` 不是 SetFlag/WaitFlag 对**：ZqB=SyncEdge，是单调用同步原语；62 号读者按"Fence 对"理解 XDU 同步会漏数同步点。
3. **masked Gather 的读侧全量性**（三.4）：给 Gather 传掩码只影响写——offsets 表必须覆盖 repeat 全量合法地址；三队（XDU/njust/xjtu）都靠 pad 化解，抄短表必炸。
4. **StageRhs 把 RHS 混进 LU 面板**（XDU panel_lu200）：第 9 槽是 B 不是 U 列——行交换/消元循环里 `pitch+Zq2(StageRhs)` 的边界在别处是 `pitch`，读错边界会把 B 列当因子消掉。
5. **njust 的 2.5e-9 与 5e-5 两种残差门**（SharedResidualSolve16 L1985 vs MatchedJacobi L3617）：GJ 三角链与 Jacobi 预条件链的验收标准差 4 个数量级——两门不可互换，Jacobi 只当预条件子用。
6. **jnu 的 MODE 是"资源族"不是"图类型"**（tiling L45 注释）：MODE 8 与 MODE 5 都可能处理同一张图，差异在 UB 容量/对齐族——按"图规模"理解 MODE 会以为存在冗余分支。
7. **xjtu 的 `matching&(ownBit-1)` leader 判定**（NumericResident L758）：按**边下标**不是按目标节点判 leader——同目标重复边由最小编号核持有，pending 位与边数组下标一一对应。
8. **float 编码的 pivot/perm 表要 int32 反解**（三.2）：62 号 4.2#7 的"增广矩阵两义"之外又添一义——置换表本身有两种编码（int32 数组 vs float 位型），跨队移植先对表。
9. **64 lane 折半树的终点是 8 不是 1**（njust SmallCrout L625 `span>8` + jnu FastReduce L30 折到 FastReduce\<8\>）：向量归约折到 8 lane 后由标量合成收尾——折到 1 是浪费，标量收尾段是设计的一部分。
10. **Workspace 布局偏移常量是 ABI**（XDU qr_factor_diagnostic L17-18 Goff/NegOff/QtOff/…，njust Lanen64_GJ_* L4490）：AIC/AIV 两核各自硬编码同一组偏移——改一个头必须全局 grep 同名常量，62 号 4.2#9 的"UB 预算错觉"在此升级为"跨核 ABI 错位"。

---

## 五、横向对比表 + 与 62 号主文档的增量关系

### 5.1 XDU lstsq 头文件族补充对比（增量到 62 号 5.5）

| 维度 | 共享 Operations 层 | blocked_lu256 / panel_lu200 | qr_factor_probe（Cube+AIV） | tiny 族 |
|---|---|---|---|---|
| 算法 | LU 面板+三角解+精化+残差原语库 | 8 列面板 blocked LU（256/200 双规格） | Gram→LU→LeftTrsm→多项式幂迭代求逆 | 免主元/全主元 15/16 求逆+快路 |
| 分核 | kernel 类自持（静态转发） | 单核面板（AIC 对） | 1 AIC + 4 AIV lane/batch | core0 计算+core1 零补 |
| 主元 | ReduceMax 三级回退+NaN 探测 | GetReduceRepeatMaxMinSpr / 面板内 | 增广块消元+位型校验 pdOkay_ | active 位掩码+免主元门 |
| 精度 | And 拆位+MergeCounter 折半（No-4097） | fp32+域检查 | 幂归一+误差分级选阶（2/3/4/7） | 幂和校验 |
| 独门 | 原子 Min/Max 解合并；serial/DMA 输出地址几何 | StageRhs 面板扩展；48 行特例行距 56 | 魔数头协议；dense 双 slot；AddSparseDiagonal 掩码 | 对角*8192 门；n==15 pad |
| 行数 | 463+400+292+225+114+91+415+130 | 316+251 | 435+311+169 | 415（含 tiny_fast 其余扫描） |

### 5.2 njust solve 中段族谱（增量到 62 号 5.4）

| 类 | 行段 | 算法 | 关键机制 |
|---|---|---|---|
| TinyExact / TinyOriginalRows | L179-494 | 16 列增广 GJ（交换版/无交换版） | 4097 拆位+4 级 shiftIndex；位活跃掩码替代行交换 |
| SmallCrout / SmallComplete / SmallExact | L497-1020 | 64 列归一化 LU / 完全主元 / 列主元+门 | PA=D·Ls·U 注释；双置换列交换；0.1 变化门 rescue |
| ColumnFactor\<Right\> | L1024-1161 | 256 左右双面板分核 | record[pivot+N 系数] GM 发布/重放 |
| BlockedFactor | L1164-1283 | 200 单系统 AIC+AIV | Cube 五步乘法；packedMask L 保留 |
| PairBlockedFactor | L1286-1454 | 256 双面板+共享 Cube | 272 词 record；PackedPivot 16 面板 |
| OriginalRowSchur | L1457-1684 | 4 quad Schur 原行序 | 8 AIV 分工；WideDiagonalInverse 64 块 |
| Lanen256_CubeLUT16/SharedDot2/SharedResidualSolve16/NoPPSolve16 | L1688-2212 | 16 块三角逆+残差+块解 | 降级保事件计数；sigma 公共 2 幂；rn≤2.5e-9 门 |
| Solver\<OnChip,…\> | L2232-3317 | 通用 LU+精化 | 8-RHS 打包；sigma 提取域论；三角压缩打包 |
| Lanen64_Tiny16/JointNarrow64/Lanen15 | L3319-3896 | 16/64/15 直解 | TransDataTo5HD 转置；带符号主元；对角+1 |
| Lanen200_Shared*/GlobalPP* | L3900-4256 | 200 共享 LU 4 worker | LU 广播 4 份；32 宽面板 CO1 累加 |
| RootN50 系 | L4260-4487 | 50 维直解 | 连续读+Gather 重排；paddedCI 128 词 |
| Lanen64_SplitGJ16Factor/Solver | L4491-5696 | [−A|I] GJ16 分块+重放 | CP=[U|invL*P]；SGJF 魔数；Lanen64_Replay 查表回代 |
| Lanen256_MatchedJacobi | L3598-3706 | half Jacobi 预条件 | 行匹配主导元映射；half 8 轮；5e-5 门 |

### 5.3 jnu 12 头 / xjtu 主干增量（补 62 号 5.3 末两列）

| 维度 | jnu 策略头（全读） | xjtu 主干 L1-1519 |
|---|---|---|
| 分派粒度 | 24 MODE=资源族；constexpr 容量函数 Host/Kernel 共享 | 8 参数模板（NATIVE/COMPACT/FULL_LANE_TERMINAL…） |
| 权重管理 | 4-token 流式（EVENT_ID1+support）；有效核合成 Blend | 4-token（EVENT_ID4-7）+ EARLY_WEIGHT |
| 归约 | FastReduce 编译期树→8 lane 标量收尾 | SplineReduceTree + TransDataTo5HD 列归约（ReduceTiny） |
| 精度 | 乘积序稳定注释（x@W 先于 basis）；重结合处明示需精度测试 | 通用核 Kahan 五步 Accumulate（L1455-1468） |
| 平台 hack | FastAlloc 相位；asc_* 指针 API 直封 | vbrcb 掩码复用；SetVaReg+TransDataTo5HD 地址表；int64 边拆词读 |
| 特色 | 零补位枚举 CLZ；leader 选举；双调排序网络展开 | DEFER_DEGREE；disjointZero 零核并算；Occupied 位图 4 段 |

### 5.4 与 62 号主文档的增量关系（只列新增，62 号已有的不重复）

- **62 号 1.22 XDU 条目的实化**：62 号只读了主入口+目录；本篇给出 21 个头的逐行实体——"QR 统一域判定"（62 号 L213）落地为 1.14-1.16 的完整 Cube/AIV 流水与误差选阶；"补偿算术全家桶"落地为 1.3/1.12 的 And 拆位+MergeCounter 归约原语（**XDU 拆位用 And 掩码，不用 4097 乘法**——与 njust 路线分叉，两法并存）。
- **62 号 1.19 njust 条目的实化**：中段 13 个类全谱（5.2 表）；62 号的"rescue 链/魔数/Lanen64 三段"全部找到实现实体与新增细节（PREFIX=6、CP=[U|invL*P]、Replay 查表回代）。
- **62 号 1.13 jnu 条目的实化**：11 策略头全部读完（实际 12 头 3,736 行）；62 号的"绕过系统 workspace/模板矩阵"之外，补齐数值顺序纪律（二.12/13）与平台怪癖清单（三.12、四.2#6/8）。
- **62 号 1.14 xjtu 条目的实化**：L1-1519 主干全读；62 号的"分段编译期特化"落地为 KernelSplineOwnerImpl 8 参数族与 SingleImpl 五阶段流水。
- **修正 62 号一处**：4.2#10 "Zq 短类型名是构建期宏注入"→ 源码级 #define 显式别名（1.17），完整解码表见该节。
- **未读清单剩余**（诚实交代）：XDU 批量扫描的 ≈50 头（1.18，仅结构归类未逐行，其中 square/legacy 各头与 qr 剩余 6 头最深约 354 行）；njust L5570-5855 尾部（Lanen64_SplitGJSolver 方法尾部与分派区，62 号已覆盖 L5696-5855 分派）；jnu/xjtu 无剩余。
