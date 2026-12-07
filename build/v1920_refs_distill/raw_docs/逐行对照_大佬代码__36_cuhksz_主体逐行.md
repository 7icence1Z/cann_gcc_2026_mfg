# 36 — cuhksz_op-Lesem swiglu 主体逐行对照

读法说明：本次逐行覆盖 op_kernel 下 7 个指定文件全文（tiling_key_swi_glu.h 267 行、swi_glu.cpp 409 行、swiglu_compact_vector.h 354 行、swiglu_resident_vector.h 415 行、swiglu_short_cube.h 404 行、swiglu_k256_cube.h 464 行、swiglu_wide_cube.h 287 行，合计约 2,600 行），另为完成特别任务①②补读了 swiglu_vector_math.h 全文（76 行）与 swiglu_short_vector.h 前 240 行。行号均为文件真实行号，已逐条回核。

# 一、实现方式

## 1. tiling_key_swi_glu.h —— 模板选择器（267 行）

- 三维模板参数空间（L19-24）：`CUBE_MODE` 16 档（0-15，L21）、`ACTIVE_BLOCKS` 4 档（0-3，L22）、`STATIC_D` 22 个常量（0/2/3/4/32/64/128/5/6/33-47/256/512，L23）。dtype 固定 fp16（L20）。
- `ASCENDC_TPL_ARGS_DECL` 把 shape 档编译期固化：同一 CUBE_MODE 下列出几十个 (ACTIVE_BLOCKS, STATIC_D) 组合，每个组合独立生成一个 kernel 实例。例如 CUBE_MODE=8 且 STATIC_D=512 走 `MIX_AIC_1_2`（L28-31），CUBE_MODE=14 覆盖 STATIC_D 0/2/3/4/5/32/33-47/64/128（L238-243、L170-173、L255-259）。
- 内核类型三种（各 selector 末行）：`AIV_ONLY`（纯向量，如 L38/45/59）、`MIX_AIC_1_1`（一 AIC 一 AIV，如 L52/67）、`MIX_AIC_1_2`（一 AIC 两 AIV，仅两处：L31、L205，后者是 CUBE_MODE=15 STATIC_D=64 MIX_AIC_1_2，L199-206）。
- 反面细节：L155-159、L191-198、L245-252 三处 CUBE_MODE=15 特例带 `ACTIVE_BLOCKS=2`，配合 swi_glu.cpp:228 `static_assert(ACTIVE_BLOCKS==2U)`——ACTIVE_BLOCKS 在这些档位被挪用作"固定 job 数"参数，不再表示活跃 block 数（swi_glu.cpp:125 注释 "ACTIVE_BLOCKS encodes row-count bits only on these new selectors"）。

## 2. swi_glu.cpp —— 入口分发（409 行）

- kernel 主函数（L369-378）：`CUBE_MODE < 8` 走 `DispatchSmallMode`（L374），否则 `DispatchWideMode`（L376）——以 8 为界把"向量/小档"与"cube/宽档"分开。
- DispatchSmallMode（L329-349）映射表：0→RunVector（L332-333）、1→RunMatmul（L334-335）、3→RunPackedVector、4→RunD1、5→RunStaticResident、6→RunDoubleBufferedCube、7→RunStripedVector、其余→RunFullKCube（L347）。DispatchWideMode（L351-367）：8→RunWideCube、9→RunTinyGemv、10-12→RunPaddedCube、13→RunShortCube、14→RunShortVector、15→RunFixedJobsCube。
- STATIC_D 编码十几种专属内核：如 STATIC_D=33-47 拆为 33-40 走 `KernelCompactBlockDotShortVector`、41-47 走 `KernelCompactOuterShortVector`（L111-120）；STATIC_D=2/3/4/64/5 经 `UsesCompactRowTag`/`GetRowTagRange`（L92-106）折算出行数 13+4*range+ACTIVE_BLOCKS（L123）喂给 `KernelConstRcShortVector<rows>`（L128）。
- tiling 硬解：多处不展开结构体、直接按字段偏移取数——rows 在偏移 0、blocks 在偏移 28、dim 在偏移 16（L49、L201、L206、L243、L267-269），并用 `static_assert(offsetof(...)==28)`（L242、L249、L267）把 ABI 焊死。反直觉但省掉了 GET_TILING_DATA 的拷贝开销。
- workspace 初始化特判（L383-404）：Mode 13、15(StaticD 64/6)、8(StaticD=512) 这些用 MMAD/Fixpipe+硬件 flag 的家族不走 KFC 队列，AIC 直接 `NotifyEvent<PIPE_MTE3>(WORKSPACE_SYNC_ID)`（L394），AIV 设大 mask（L396）；其余家族仍 `clearWorkspace`（L402）。L406-408 用宏把 `clearWorkspace` 重定义为模板特化——CANN9 wrapper 侧按 kernel 家族改初始化协议，这是框架级 hack。

## 3. swiglu_compact_vector.h —— compact 小 D 全 Gather 向量法（354 行）

- `GetCompactTileRows`（L20-24）：只有最后一个 block 收尾行，其余返回满 tile——尾块不展开成单独分支。
- `PrefetchCompactWeights`（L26-38）：w1/w2 整矩阵 D*D 一次 DataCopyPad 进 UB（L30-33），bias 补零到 48（L34-37）。
- `StoreCompactVector`（L40-50）：`GatherMask(...,7,...)` 压缩输出（L44）+ Set/WaitFlag<HardEvent::V_MTE3>(0) 后直接 DataCopyPad（L46-48）。
- `KernelCompactBlockDotShortVector`（D=33-40，L52-205）：R=8、N=48、P=40、K=32、Tail=D-32（L55）。BuildIndices（L78-104）用 4 条 `asc_add_scalar` + `asc_mul_scalar` + `asc_brcb` 纯内建算子造索引（L90-100）；GatherOperands（L106-138）把 w/x 全部 half2float 后按偶/奇通道两路 `asc_gather`（L124-128），X 行重复广播进 256B 向量（L130-131）。ComputePrefix（L140-159）是 R*P 个 64-lane 乘加后**三级 fp32 归约树**：`asc_datablock_reduce_sum`（L154，每次最多 240 repeat，L152-155）→ `asc_pair_reduce_sum`（L157）→ `asc_pair_reduce_sum`（L158）；K 尾部（D-32 个通道）用 `asc_fma` 逐 k 累加进同一 prefix（L167-175，注释 L165 "Prefix remains FP32 until every real K-tail term has been added"）。FinishResult（L179-202）手写 SiLU 序列（L194-198：mul_scalar -1 → exp → add 1 → div）+ fp16 舍入链（L190-192、L198-199）。
- `KernelCompactOuterShortVector`（D=41-47，L208-351）：改走 outer-product：索引造 48 通道 × K 网格（BuildIndices L242-269），PackOperands（L271-293）三次 `Gather` 装两个投影面板+X（L287-291）；Accumulate（L295-319）用 `MulAddDst` fma 对（even/odd 两桶，L305-308）沿 K 配对累加；FinishResult（L321-347）dot→half→+bias→fp32 SiLU→half→mul→half（L335-345，注释 L331 "Preserve dot->Half, Half+bias, FP32 SiLU->Half, Half product"）。对应 tiling key：tiling_key_swi_glu.h L253-259（CUBE_MODE=14，AIV_ONLY，STATIC_D 33-47）。

## 4. swiglu_resident_vector.h —— 常驻权重向量/GEMM 两法（415 行）

- `KernelSwiGlu`（dim>64 的通用向量法，L20-111）：逐 n 列做 DataCopyPad(w1 行)+Cast+Mul+ReduceSum（L60-72），点积在标量域舍入：L74-78 注释明写 **"Candidate rounding: matmul -> half, bias add -> half, SiLU -> half, Mul -> half"**，z1/z2 用 `SetValue` 标量写回（L75-78）——每列 2 次 V_S 往返，是整个库里最"慢但省"的一条路径。Activation 在 StoreActivated（L91-103）批量做。
- `KernelCube`（CUBE_MODE=1，库 Matmul 法，L113-202）：`matmul::Matmul` 四类型模板 L116-120；Project 封装 SetTensorA/B+Iterate+GetTensorC（L187-195）；bias 用跨列步进 Add（L159-165）；输出用双 stride 的 DataCopyExtParams 直接从带 pad 的 tile 写 GM（L173-176，注释 "UB stride is in 32-byte blocks; GM stride is in bytes"）。
- `KernelResident`（L259-408）：三模板参数 `<PackedEP, MergedInput, StaticArena>`。权重首次常驻 UB/arena 为 fp32（LoadFirstTile L337-361，arena 布局 L271 注释 + L267-296）；每行 `Mul(p1,wf1,xf[r])` + `ReduceDotPair`（L310-314）。ReduceDotPair（L363-381）：dim=64 特例走**两级 `BlockReduceSum`**（L368-374：先 64 个 64-lane 行块归约，再 8 行合并），通用路径 `WholeReduceSum`（L378-379）。FinishTile（L383-402）四步舍入链：Cast RINT→Add bias→Cast 回 fp32→ApplySilu→Cast RINT→Mul（L387-401）。
- `ResidentStorage<StaticArena>` 双特化（L204-257）：StaticArena=true 时跳过 InitBuffer，直接 `LocalTensor<float>(TPosition::VECCALC,0,bytes/4)` 裸地址（L245-247），事件 ID 全置 0（L239-242）。

## 5. swiglu_short_cube.h —— 三个静态 cube 类（404 行）

- `KernelStaticShortCube`（CUBE_MODE=15 STATIC_D=0，L22-113）：AIC/AIV 同 kernel 双进程（Process L40-43）。AIC 侧双缓冲 a1、逐 task `CrossCoreWaitFlag<2,PIPE_MTE2>(12U+slot)`（L67）与 AIV 握手；Compute 调公共 `ProjectResidentCube`（L45-50，定义在 swiglu_transfer.h，本次未逐行）。
- `KernelStaticTwoJobK128FullCube`（CUBE_MODE=15 STATIC_D=2，L115-184）：M=N=K=128（L178）；每 block 两 job，VectorJob 行号 L168 `row=(bid+Job*blocks)*M`；job0 侧预取 job1 的 X（L151-153）。
- `KernelShortCube`（CUBE_MODE=13，L186-399）：模板 `<CompactOutput, Owners, FullRows>`。**UnitFlag 核心证据在此**：Compute（L245-273）`p.unitFlag = 3`（L260）紧跟 `Mmad`（L261），`FixpipeParamsV220 f{...; f.unitFlag = 3U;}`（L263-266）后 `Fixpipe<half,float>`（L271）——Mmad 与 Fixpipe 之间**零软件同步**，靠 unitFlag 让 CO1→Ffix 硬件串行；完成后才 `CrossCoreSetFlag<2,PIPE_FIX>(ReadyFlag+slot*2U+branch)`（L272）通知 AIV。owners 分支权重只拷一次、两次 Compute 共用（L317-322 `if constexpr (Owners != 0U) WaitFlag<HardEvent::MTE2_MTE1>(1);`）；bias fixed 判定 `t_.blocks % groups == 0`（L381）。CompactOutput 输出用 GatherMask 压缩（L346-354）。
- 文件尾注释 L400-402 交代 Kpad16 设计动机："FP32 products use explicitly zeroed Kpad16 lanes; two-level reduction changes the tree."

## 6. swiglu_k256_cube.h —— K256 全行/配对/两 job 三类（464 行）

- `KernelStaticFullRowK256Cube<SharedSecondWeight>`（CUBE_MODE=8 STATIC_D=5/512，L20-199）：M128/N256/K256，K 拆 4 个 KH=64 分段 Mmad（MmadPart L82-98）：**unitFlag 分级——前三段 `p.unitFlag=2`、末段 `=3`（L94）**，段间靠 M_MTE1 页释放延迟（L96-97 注释 "Deferred page release allows the other page's next MTE1 load"）；Fixpipe `f.unitFlag=3`（L101-102）。SharedSecondWeight=true 时 w2 打包进 workspace 由所有 cube 共享（PackSecondWeight L122-132）。AIV 侧按 sub_ 平分 M 行（VectorJob L155-186 L157-159 `firstRows=((m/16+1)/2)*16`）。
- `KernelStaticK256PairCube<BalancedTail>`（CUBE_MODE=8 STATIC_D=3/4，L204-361）：M128/N128/K256，每 block 两个 N-owenr（L211-228）：BalancedTail 用 16 行单位均摊 + 尾块统一（L210-216），否则朴素均分（L217-221）。Compute（L275-285）Mmad/Fixpipe 均 unitFlag=3（L278-281），`CrossCoreSetFlag<2,PIPE_FIX>(Slot*2U+Branch)`（L284）。Cube 侧 3 pair + 可选 CubeLast（L307-320，`#pragma unroll 1` L309）；AIV 侧 ApplySilu 与 C2 DataCopy 重叠（VectorJob L321-346，L336 ApplySilu 在等 C2 的 MTE2 后、bias2 Add 前）。L334-335 注释揭示 alias 风险："out and neg alias. Previous Y DMA must finish before Muls writes neg."
- `KernelTwoJobK256Cube`（CUBE_MODE=15 STATIC_D=4/6，L365-461）：M64/N64/K256（L393），`Row<Job>()=(bid+Job*blocks)/4*M`、`Col()=bid%4*N`（L394-397）——**块→行/列的纯算术映射，无 tiling 结构体**（swi_glu.cpp:229 直接传 GetBlockNum()）。Compute L410-416 Mmad/Fixpipe unitFlag=3；VectorJob L434-452 手工排布 stage 缓冲的读写序（L441-443 在 C2 到来前先做 ApplySilu）。

## 7. swiglu_wide_cube.h —— KernelDirectCube 六参数泛化（287 行）

- 模板 `<DoubleA1, OffsetZ, PadM, OneShotB, DualC0, StagePrefetch>`（L20）覆盖 swi_glu.cpp L62/296/299/318/326 五种实例化组合。
- **UnitFlag 的条件使用（wide_cube.h:79-101）是全库最细的证据**：`fineSync = PadM || mc%16U==0U`（L80）；fineSync 时 `p.unitFlag=3`（L82）+ `f.unitFlag=3U`（L91）；**非 fineSync（mc 不对齐 16）时退化为软件事件对** `M_FIX/FIX_M`：Fixpipe 前 Set/WaitFlag<HardEvent::FIX_M>（L84），Mmad 后 Set/WaitFlag<HardEvent::M_FIX>（L88），Fixpipe 后再来一轮（L100）。即 unitFlag 不是无脑加，**mc 非 16 倍数时硬件 unitFlag 语义不成立，必须退回软件同步**。
- StagePrefetch 变体（L212-260）：单 stage 缓冲先装 C1 再装 C2（L219 注释 "stage owns C1 until Cast, then C2 until Mul"），`stageFree_` 事件对（L220/229/238/239/252）手工挪数据依赖；AckFlag 提前到 C2 DataCopy 发出后即回（L242），因为 "Prior MTE3 reads only out; the next C1 read and Cast may precede this"（L244-245）。
- AIC 权重缓存：`cachedN`（L139、L153-156）——N 不变时跳过 CopyCubeWeights；DoubleA1 双 a1 预取（LoadAndPrefetchA L117-133）。

## 五策略类 ↔ tiling key/shape 档对应总表

| 策略类 | 文件:行 | tiling key | shape 档 |
|---|---|---|---|
| KernelCompactBlockDotShortVector / KernelCompactOuterShortVector | compact_vector.h:52/208 | CUBE_MODE=14, STATIC_D=33-47（tiling_key L253-259） | D=33-40 块点积 / D=41-47 outer |
| KernelSwiGlu / KernelResident / KernelCube | resident_vector.h:20/259/113 | CUBE_MODE=0（tiling_key L40-46）/ 3,5,7 / 1 | dim≤64 resident、>64 逐列 |
| KernelShortCube / KernelStaticShortCube | short_cube.h:186/22 | CUBE_MODE=13（tiling_key L137-144、183-190）/ 15 STATIC_D=0（L215-222） | D=128 或运行时 tile |
| KernelStaticFullRowK256Cube / KernelStaticK256PairCube / KernelTwoJobK256Cube | k256_cube.h:20/204/365 | CUBE_MODE=8 STATIC_D=512/5、3/4（tiling_key L25-32、L223-230）；CUBE_MODE=15 STATIC_D=4/6（L151-167、245-252） | 全行 K256 / N 配对 / 两 job |
| KernelDirectCube | wide_cube.h:20 | CUBE_MODE=6/8/10-12（swi_glu.cpp L343/355/359、tiling_key L61-68） | 通用大档 + PadM |

# 二、好在哪里

1. **编译期 shape 固化的彻底程度**（tiling_key_swi_glu.h 全文 + swi_glu.cpp:92-145）：STATIC_D 从 0 到 512 编码了 22 个档位，行数 13+4*range+ACTIVE_BLOCKS（swi_glu.cpp:123）直接进模板参数，`KernelConstRcShortVector<rows>`（swi_glu.cpp:128）连 rows 都常量化。运行时 tiling 退化成"只读几个标量"（swi_glu.cpp:267-269 直接解引用 tiling 指针取 rows/blocks），省掉整个 GET_TILING_DATA 结构体拷贝。
2. **UnitFlag 用到 Mmad→Fixpipe 这一级**（short_cube.h:260-272、k256_cube.h:93-103/278-284/411-415、wide_cube.h:82-101）：`Mmad p.unitFlag=3` + `Fixpipe f.unitFlag=3`，CO1 fp32 累加器转 fp16 落 workspace 全程硬件同步，AIC 侧一次软件 SetFlag/WaitFlag 都不发；只在最后 `CrossCoreSetFlag<2,PIPE_FIX>` 给 AIV 一针。k256_cube.h:94 更进一步用 `unitFlag=2` 做分段 Mmad 的中间态。
3. **三级 fp32 归约树手工裁剪**（compact_vector.h:152-158）：datablock（64 lane→8 块）→pair→pair，且每次调用 repeat 数手工分片 ≤240（L153）；K 尾部不参与树、用 `asc_fma` 直接累进 prefix（L167-175），保证全 fp32 精度与参考一致（L165 注释）。
4. **K64 两级 BlockReduceSum 特判**（resident_vector.h:365-377）：dim==64 时先 64 行块归约再 8 行合并，避开 WholeReduceSum 在满 64 上的开销；其余尺寸仍 WholeReduceSum（L378-379）。同一函数里两条归约路线按编译期参数切换。
5. **cross-core 握手的"空消费者也参与"纪律**（k256_cube.h:162-168）：rows==0 时仍执行 READY wait + ACK set + flag 归还，注释明写 "Empty tail consumer still participates in both READYs and ACK join"——避免了尾块空转时对方死等。
6. **stage 缓冲复用让 C2 传输与 SiLU 重叠**（k256_cube.h:336、wide_cube.h:246）：ApplySilu 排在等 C2 的 CrossCoreWaitFlag/DataCopy 之后、bias2 Add 之前（k256_cube.h L336 在 L338 WaitFlag<MTE2_V> 前；wide_cube.h L246 在 L240 CrossCoreWaitFlag 后），把 exp/div 的向量流水藏在 MTE2 等待里。
7. **AIC/AIV 共 kernel、workspace 当 scratch**（所有 cube 类）：每 block 4*Area 的 half workspace 私有区（short_cube.h:220-221、k256_cube.h:34-35、wide_cube.h:28-29），投影结果 F322F16 落 GM 再被 AIV 读回——用 GM 带宽换 UB 容量，tile 大到 UB 装不下两条投影时仍能全速跑。

# 三、不容易想到的

1. **ACTIVE_BLOCKS 被挪用为行数/job 数编码**（swi_glu.cpp:123-128、165、swi_glu.cpp:228）：同一模板槽位在不同 STATIC_D 下语义完全不同——"row-count bits"（L125 注释原文）、"small-row count"（L165 注释原文）、`static_assert(ACTIVE_BLOCKS==2U)` 的 job 数（L228）。省一个模板参数位，代价是选择器表（tiling_key L98-104、L145-159）必须与代码语义严格对齐。
2. **offsetof 焊死 tiling ABI**（swi_glu.cpp:41、198、242、249、267）：`static_assert(offsetof(SwiGluWorkTiling, blocks)==28)` 直接把结构体布局当协议用，配合 L243 `*reinterpret_cast<__gm__ uint32_t*>(tiling+28U)` 免结构体读取。这与常规"GET_TILING_DATA_WITH_STRUCT 一次取全"的写法相反。
3. **Copy Counter 模式的坑被写成注释**（short_vector.h:159-161）："Copy Counter is a high-dimensional exception: mask is per repeat, and repeat still controls rows (official CANN9.0.0 Copy contract)"——SetMaskCount + COUNTER mask 下 Copy 的 repeat/mask 语义与直觉相反，作者用注释钉死版本行为。
4. **unitFlag 的对齐前提**（wide_cube.h:80）：`fineSync = PadM || mc%16U==0U`——mc 非 16 倍数时 unitFlag 同步不可用，必须退回 M_FIX/FIX_M 软件事件对（L84/L88/L100）。这意味着 unitFlag=3 不是"加上就快"的自由选项，Mmad 尾块 m 维不对齐时硬件语义不保证。
5. **bias 固定判定 `blocks % groups == 0`**（wide_cube.h:193、short_cube.h:381）：当每个 AIV 处理的 task 都落在同一 N 列组时 bias 只拷一次（L194），否则逐 task 拷（L201）——把"循环不变量"提到了调度层判定。
6. **compact 行数补零技巧**（compact_vector.h:279）："Missing rows occupy disjoint, aligned 96-byte ranges from MTE2 writes"——rc<R 的缺失行用 Duplicate 补零到对齐区间，而不是改 DataCopy 参数，让后续 Gather 的索引始终合法（BuildIndices L256 注释 "Inactive N columns alias the last valid channel, never an invalid read"）。
7. **alias 风险显式建模**（k256_cube.h:334-335）：out/neg 共用内存，"Previous Y DMA must finish before Muls writes neg"，于是 `if(pair!=0U||Slot!=0U) WaitFlag<HardEvent::MTE3_V>(0)`（L335）——第一拍豁免、后续每拍等，比全量等省一拍首拍延迟。
8. **workspace 初始化按 kernel 家族分流到框架层**（swi_glu.cpp:383-408）：用宏 `#define clearWorkspace(workspace) InitSwiGluKernelWorkspace<TEMPLATE_PARAMS>(workspace)`（L406-408）劫持框架的 clearWorkspace 调用，MMAD/Fixpipe 家族免 KFC 队列初始化（L393-394 注释+NotifyEvent）。

# 四、容易想错的

1. **"Silu 融合进单条指令"是假的——实际是 4 条指令序列**。`ApplySilu` 定义于 swiglu_vector_math.h:21-30：`Muls(neg,z,-1.0f)` → `Exp` → `Adds(neg,1.0f)` → `Div(z,z,neg)`，共 4 条向量指令 + 4 个 PipeBarrier，每处调用展开一遍（全库 15 处调用：compact_vector.h:343、resident_vector.h:94/169/399、wide_cube.h:246、k256_cube.h:178/336/443 等）。compact_vector.h:194-198 是同一序列的手写版（6 条含两次 Cast）。所谓"融合"只是**封装成公共 inline 函数统一精度/调度，且与相邻 MTE2 等待重叠**（k256_cube.h:336），不是任何单条硬件指令。07 号文档"Silu 融合指令"的提法若被理解为单指令，即被证伪。
2. **"5 级 fp16 归约"没有 5 级——已读范围内只找到"4 级 fp16 舍入链 + 3 级 fp32 归约树"**。四级 fp16 舍入：dot(fp32)→half（Fixpipe F322F16，short_cube.h:270；或 Cast RINT，resident_vector.h:387）→ +bias 保持 half（vector_math.h:44）→ SiLU 后 Cast RINT 到 half（vector_math.h:49）→ Mul 输出 half（vector_math.h:58）——resident_vector.h:74 注释原文列的正是这四级（"matmul -> half, bias add -> half, SiLU -> half, Mul -> half"），**数出来是 4 不是 5**。三级 fp32 归约树在 compact_vector.h:154-158（datablock→pair→pair）与 small_vector.h:56-58。resident_vector.h:368-374 是 2 级。07 号"5 级"的精确数字在本次逐行中**未复现**；除非把 Fixpipe 的 fp32→fp16 与 BiasAdd 之后再 Cast 回 fp32 进 SiLU（vector_math.h:46）分开计数凑成 5，否则该提法应降级为"4 级 fp16 舍入 + fp32 树状归约"。
3. **不要以为 ReduceSum 越少越好**：KernelSwiGlu 每列两次 ReduceSum（resident_vector.h:70-72）看似低效，但它换来整条路径零 workspace、零 cube 依赖，在 dim 很大、列数有限的档位反而可能是调度最省的一条。反例是 compact 路径为此付出 BuildIndices 十几条内建算子的固定开销（compact_vector.h:90-103），小 D 才回本。
4. **CrossCoreSetFlag 的时机不是"越早越好"**：wide_cube.h:242 把 ACK 提前到 C2 DataCopy 发出后，但 k256_cube.h:176 的 ACK 同样提前——两处都依赖注释所述的"MTE3 只读 out"前提（wide_cube.h:244）。若 AIV 后续改动让 MTE3 触碰 stage 缓冲，提前 ACK 就是数据竞争。抄调度不改前提必踩雷。
5. **`#pragma unroll 1` 不是装饰**（k256_cube.h:309、350）：PairCube 的 pair 循环强制不展开，因为循环体内有 WaitFlag（L294）——展开会让两拍 flag 等待挤进同一指令流破坏双缓冲节奏。想当然删掉会静默改变握手时序。
6. **尾块行数不是 MathCeil 均分**（k256_cube.h:29-32）：`units=rows/16; base=units/blocks; rem=units%blocks; owned=base+(worker<rem); tail_=owned*16-3*M`——按 16 行单位分、尾差并入最后一个 owner，且 tail 可能为 0（extra_ 判定 L32）。按 rows/blocks 直接除会得出错误的首行号。

# 五、与我方对照

1. **调度结构**：我方（ceprei/snnu 参照系，07 号文档框架）的 AIC/AIV 协作依赖软件 SetFlag/WaitFlag 链；cuhksz 把最内层（Mmad→Fixpipe）换成了 unitFlag=3 硬件同步（short_cube.h:260-271），软件 flag 只剩 cross-core 一层（short_cube.h:272）。若我方路径同为 CO1→Fixpipe→workspace，这是可直接移植的一招，但必须带 wide_cube.h:80 的对齐前提检查。
2. **精度策略**：我方若全程 fp32 到最后一刻才转 half，与参考输出会差在舍入位置；cuhksz 的四级 half 舍入链（vector_math.h:44-58、resident_vector.h:74 注释）是"逐级对齐参考"的范式，逐行确认了 07 号文档"分级舍入"的提法（但级数是 4，不是 5，见第四节第 2 条）。
3. **静态化程度**：我方 tiling 大概率是运行时结构体；cuhksz 连 rows/13 这种值都进模板（swi_glu.cpp:123-128）。折中可学 `GetCompactTileRows`（compact_vector.h:20-24）：尾块只在最后一个 block 特判，运行时逻辑零分支。
4. **ub 紧张时的取舍**：cuhksz 用 GM workspace 当第二条投影的落点（wide_cube.h:28-29）而不是压 UB 双缓冲；我方若在 UB 容量上卡死，这是现成的降压阀，代价是 MTE2/MTE3 带宽——cuhksz 靠 stage 缓冲与 SiLU 重叠（wide_cube.h:246）把这部分带宽藏住了。
5. **可证伪的教训**：任何"XX 融合进一条指令"的说法（07 号文档关于 Silu）必须落到内建算子名/行号验证——cuhksz 全库的 SiLU 都是 4 条指令序列（vector_math.h:22-28）。同样，"N 级归约"的 N 必须逐级点名：cuhksz 的归约树是 3 级 fp32（compact_vector.h:154-158），舍入链是 4 级 fp16（vector_math.h:44-58），两套数字都与我方从 07 号文档转述的"5 级 fp16 归约"不符。
