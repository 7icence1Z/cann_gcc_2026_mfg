# 40 收官：xju 剩余 + ceprei DirectCv 拼图 + 我方 MIX 确认

> 行数校正（重要）：任务台账记 xju swi_glu.cpp "1012 行"，`wc -l` 实测 **534 行**。04 号已覆盖 20-534（即除头 19 行外的全部），本篇补 1-19 → xju swiglu 至此 **100%**。台账行数必须实测后录入，凭记忆记行数是本篇抓出的第一处失实。
>
> 本篇读取量：xju 19 行 + ceprei 六段 1100 行（74-185 / 387-532 / 885-1086 / 1271-1280 / 1571-1732 / 1958-2425）+ 我方本地 v142.3 MIX 段抽查约 210 行（grep t3Mix 定位）≈ 1330 行。

---

## 一、实现方式（三部分逐个）

### 1. xju swiglu 补头（1-19）

- L1-14：Apache 2.0 版权头（aodebiao 2026）。
- L16-17：`kernel_operator.h` + `lib/matmul_intf.h`——xju 也 include 了 matmul 接口头，但正文 20-534（04 号已读）未走高阶库 Matmul 路线。
- L19：`swi_glu_tiling.h`。
- **反面**：台账把此文件记成 1012 行，导致本次任务原计划还要读 536-末尾——实际文件 534 行根本不存在 536 行。教训：交接行数一律 `wc -l` 回核。

### 2. ceprei DirectCv 族拼图（六段）

#### 段一 74-185：KernelSwiGluDirectCv::Init

- L80-84：`tiling.reserved` 位掩码打包 5 个路由开关：`combined_=1024`、`combinedWide_=2048`、`residentK_=512`、`branchWideK_=128`、`wpWideK_=256`——一个字段塞下 5 个布尔路由，host/kernel 一处对齐，不加结构体字段。
- L94：`workspacePitch_ = (singleCoreN+15)/16*16`——注释 v56：与 host 对每个 key 的单一 16 对齐 pitch 公式一致。
- L98-101：`planeElements_` = packed 向上对齐 `PLANE_STRIDE_ALIGN` **再加一段**。注释原话："Alignment/padding is allocation slack, not permission for out-of-range writes"——分配松弛不是越界写许可。
- L103-108：x/w1/w2/b1/b2/out 六个 GlobalTensor 显式 `SetGlobalBuffer` 带长度。
- L110-113：`zBase_` 挂 `GetUserWorkspace`；`combined_ || groupedProjection_` 时 `planeElements_` 改写为 `singleCoreM*workspacePitch_`（每 tile 独占一个 plane）。
- L116-157：UB 全部只在 AIV 侧分配（L115 注释：向量侧独占 UB，无注册 Matmul client/server）：
  - L121-124：`outBase_.SetL2CacheHint(CACHE_MODE_DISABLE)` 的开启条件非常苛刻：`!DUAL_VECTOR && matrixElements>=65536 && n>=128 && singleCoreN>=128 && n%16==0 && singleCoreN%16==0`——只有"大且对齐的单向量输出网格"才绕过 L2（小/跨步写反而受益于 L2 局部性）。
  - L130-131：全核只有两个 FP32 数组（accZ1Buf_/tempBuf_）；注释 L125-128：tempBuf_ 一场三用——先当 SiLU exp 草稿，再装迟 Cast 的 z2，最后当 FP16 输出别名。
  - L132-137：bias 缓存只存本核任务 N 宽度（`nUse_<=singleCoreN`），8 对齐（`biasAligned=(biasWidth+7)/8*8`）。
  - L145-150：`singleBatch` 判定：`maxRows<=kBM && maxPitch<=2032 && maxPitch<=vecChunkElements/2 && maxRows*maxPitch<=vecChunkElements` → 输入队列深度 1，省下的 UB 给全量输出 stage；否则深度 2。
  - L151-155：`outStageElems`：singleBatch 用全 chunk；否则 `chunk<=8192` 用全 chunk、超过钉在 `OUT_STAGE_ELEMS=7168`（host 为 out stage 预留的字节数固定）。
- L158-174：**v154 nFastOrder_**（本篇核心增量）：`totalTiles==2*stride`（每核恰好两任务）或 `nBlocks>1 && stride%nBlocks==0` 时改走 N 最快序——同核连续 tile 共享同一列块，W 常驻 L1、跨任务 A 预取掩盖全部取数延迟；groupedProjection 强制关闭。L168-169 注释自曝：单 tile 核保持原映射，"nFast only changes tile->core assignment there and measured slower"。
- L177-182：`TileM/TileN` 按 nFastOrder_ 换映射（`t/nBlocks_` vs `t%mBlocks_`）。
- **反面**：L168-169——他们实测后只对特定网格开 N 最快序。好策略有适用边界，全局统一开反而劣化；这也是"实测数字抄原文"式开发（measured slower 写进注释）。

#### 段二 387-532：Process + Cube 引擎常量

- L389-392：TINY 直达 ProcessTiny。
- L394-398：DUAL_VECTOR 时 `me/=2`——两个 AIV 共享一个逻辑核号。
- L399：`stride_==0 || me>=stride_ || totalTiles_==0` 早退（尾核兜底）。
- L406-412：**有界 lookahead 握手**：`lookahead = DUAL_VECTOR ? 8 : 2`；readyBase=0、releaseBase=2。注释 L407-409：tile plane 唯一所以通知计数可保留多于一个 ready token；8 个在飞 tile 每 flag 至多 4 个 token，在 DAV_2201 的 0..15 计数范围内。
- L414-449（AIC 循环）：
  - L417-419：`step>=lookahead` 才等 release（`releaseBase+(step-lookahead)%depth`）——通知计数有上界。
  - L421-425：v130：把 nextTile 传给 bulk 路径，让下一 tile 的 L1 面板在本 tile 消费期间取数。
  - L426-447：AIC 局部 fence 不等向量 epilogue；只有非 overlap 路由（`k>256 且 K 单元数奇数`，或 tile 非 128×128 多组）才 `PipeBarrier<PIPE_ALL>` 全排空——保守兜底与激进 overlap 并存。
  - L448：ready 旗标用 `CrossCoreSetFlag<2, PIPE_FIX>`（fixpipe 序）。
- L450-462（AIC 尾）：排空 l1GuardPending_（MTE1_MTE2 event 3）、fixPending_（FIX_M EVENT_ID0）、PipeBarrier、退还未 retire 的 release。
- L464-497（AIV 循环）：
  - L467-471：**C3**：不可变 bias 缓存在 ready 等待**之前**取——DMA+Cast 藏进本 tile 的 cube 工作窗口。
  - L476-488：三种 ready 消费：plane-split 用 `9+step%depth` 提前旗标；C5 实验拆分用 `kSplitReadyId=8`（首 M 组提前放行）；否则普通 ready。
  - L492-494：release 用 `CrossCoreSetFlag<2, PIPE_MTE3>`，注释：DAV_2201 mode 2 聚合双 AIV 通知再放 AIC，对齐 SDK SyncAllImpl 握手。
- L496：退出前 `PipeBarrier<PIPE_ALL>` flush 输出。
- L500-531：v115 basic-API cube 引擎常量：kBM=kBN=128、kBK=64（L0 K 块）、kSlabK=256（L1 K 条）、kCube=16、kSplitReadyId=8、kFrac=256；L1 布局 A 两条 64KB（kSlabAS=kBM*kSlabK*sizeof(T)=64KB，L516-519）+ W1/W2 各两条（L520-523）；L0A/B 各两条乒乓（L524-529）；L0C c1/c2 各 128×128 fp32=64KB（L530-531）。
- **反面**：L407-409 注释自我约束 "workspace is not reused"——通知计数器单调增长的前提是 workspace 不复用；一旦复用必须改握手。这个隐含契约不写在明面上，照抄结构很容易踩。

#### 段三 885-1086：RunBulkTileWP 主体（WP=权重面板常驻）

- L886-895：两个 branch-overlap 早退捷径：单 tile 核 k<=64 且 tile<=128×128；16 tile 全核 k∈(128,256] 且 mUse>=32。
- L907-908：c1/c2 直接 `TPosition::CO1` 声明在 kC1Off=0/kC2Off=64KB。
- L912-915：**任何 L1 写之前**先收上一 tile 的 l1Guard（`WaitFlag<MTE1_MTE2>(event 3)`）——防 L1 重用竞争。
- L916-927：**W 常驻**：`bulkWIdx_ != TileN(tileId)` 才 BulkPrefetchWWp 重搬 W，发 `SetFlag<MTE2_MTE1>(event 2)` 记 wPending_。L923-925 注释（v142）：W 和 A 面板在同一顺序 MTE2 队列背靠背发射，下面单个 A 等待同时覆盖 W——不设独立停顿。
- L929-945：A 面板乒乓（bulkSet_）：`bulkReadyTile_ != tileId` 才 BulkPrefetchAWp 并发 MTE2_MTE1；L939-945：**跨任务 A 预取仅当 nextTile 同列块（W 仍常驻）才合法**。
- L952-1028（k-unit 循环）：
  - L962-965：`l0slot=gsub&1`；`gsub>=2` 才等 `M_MTE1(6+l0slot)`——L0 双缓冲。
  - L970-979：A 面板 L1→L0A 逐 m1 分形 LoadData2D（repeatTimes=kAlU/16，srcStride=m1Total）。
  - L980-992：B 面板 LoadData 前先收 wPending_（L987-990）。
  - L993-997：**C5 迟一拍 Mmad**：先 `SetFlag<MTE1_M>(4+l0slot)` 通知本 unit L0 装载完成，再发射**上一 unit** 的 Mmad——其 MTE1_M 等待已被再前一 unit 的 cube 执行掩盖，L1→L0 延迟不再每个 k-unit 暴露在标量管道。
  - L998-1022：上一 unit 的 Mmad：`prevFirst && fixPending_` 才等 FIX_M（L999-1004：只有上一 tile 的 fixpipe 必须先排空才能重写 L0C）；`unitFlag=2`（c113：中链，尾对才是最后）。
  - L1019-1020：**`(mp.m/16)*(mp.n/16) < 10` 时补 `PipeBarrier<PIPE_M>`**——极小 tile 下硬件 unitFlag 消费不足，软件兜底；这是实测找出的补洞阈值。
- L1029-1050：循环外尾对 Mmad，`unitFlag=3`（c113：尾对完成累加）。
- L1051-1053：`SetFlag<MTE1_MTE2>(event 3)` 记 l1GuardPending_=true——延迟到下一 tile 的首个 L1 写。
- L1055-1060：排空最后两个 unit 的 M_MTE1。
- L1061-1076（Fixpipe）：
  - `fp.quantPre=F322F16`，`fp.dstStride=workspacePitch_`，`fp.unitFlag=3`（硬件消费最后 Mmad 的 unit flag）。
  - c1 → `zBase_[workspaceOffset_]`；L1069-1073：UsePlaneSplit 时发 `CrossCoreSetFlag<2,PIPE_FIX>(planeFirstFlag_)`，注释列全旗标分区：**flag 9/10 与 ready 0/1、release 2/3、slab-first 8、SyncAll 保留 11..14 全不相交**。
  - c2 → `zBase_[planeElements_+workspaceOffset_]`；`SetFlag<FIX_M>` 记 fixPending_=true——延迟到下一 tile 首 Mmad。
- L1079-1085：RunBulkTileWP 分派：`wpWideK_` → `RunBulkTileWPK<128>`，否则 `<64>`——BK 模板双实例。
- **反面**：unitFlag 中链 2/尾 3 的消费链是精细平衡——任意一拍漏发/多发，L0C 累加序即坏；`(m/16)*(n/16)<10` 这个阈值说明硬件在极小 tile 下行为与预期不符，是靠实测补的洞，不是文档推的。

#### 段四 1271-1280：RunBulkTileWPK<BK> 开头

- L1271-1279：与 885 段相同的状态计算（mUse/nUse/kmax、Align16、m1Total/n1Total、`aSlotElems=(BK==64?kBM:mTotalAl)*BK`、`bSlotElems=(BK==64?kBN:nTotalAl)*BK`）——模板 BK∈{64,128} 两实例共用同一函数体，slot 元素数随 BK 切换。
- **反面**：BK=128 时 aSlotElems 用 mTotalAl 而 BK=64 用 kBM——两条路由的 slot 布局不同，混用同一组 flag ID（4/6/2/3）全靠两路由不并发才安全。

#### 段五 1571-1732：GroupProjection（分组投影路由）

- L1571-1577：GroupLoadA 尾：Nd2Nz `p.dValue=kt`、`dstNzC0Stride=Align16(mUse_)`，A1 位于 `wBytes + slot*kBM*256`——W 占 B1 低址，A 面板在高址双缓冲。
- L1578-1599：GroupProjectionTile(branch, loadWeight, step)：BK=128；`groupL1Pending_` 守卫（L1582-1585，MTE1_MTE2 EVENT_ID2）；**W 只在组内 i==0 时 Nd2Nz 搬一次**（L1587-1599），同组全部 tile 复用。
- L1600-1612：GroupLoadA(0) 先发；slab 双缓冲：`slab+1<slabs` 时预取下一 slab（MTE1_MTE2 next 守卫 L1609-1610）。
- L1619-1655（unit 循环）：`ls=unit&1`；M_MTE1(6+ls) 守卫；A2 逐 row、B2 整段 LoadData2D；L1638-1641：`unit==0 && fixPending_` 才等 FIX_M；`mp.unitFlag=(unit+1==units)?3:2`（L1650）；`(m/16)*(n/16)<10` 补 PIPE_M（L1652-1653，与段三同款兜底）。
- L1658-1667：slab 尾排空（slot 与 slot-1 两道 MTE1_MTE2）；最后 `SetFlag<MTE1_MTE2>(EVENT_ID2)`、`groupL1Pending_=true`——跨 tile L1 守卫与段三的 l1Guard 同构。
- L1668-1679：Fixpipe → `zBase_[workspaceOffset_ + branch*planeElements_]`——branch 0/1 各占一个 plane；**branch==1 才发 `CrossCoreSetFlag<2,PIPE_FIX>(step%2)`**——一次 tile 两次 fixpipe，第二次完成才算 ready；SetFlag FIX_M 记 fixPending_。
- L1681-1706（ProcessGroupedProjection AIC 侧）：
  - L1682-1684：每核连续 tile 区间（base+extra 分配）。
  - L1688-1691：开工前先退完上一组全部 release（`2+retired%2`）。
  - L1692-1697：**组大小上限 8 token 且截到 columnRemain**——组内 tile 同列块，W 只搬一次。
  - L1698-1703：两 branch × count 个 tile，GroupProjectionTile(branch, i==0, step+i)。
- L1707-1717：尾排空 groupL1Pending_/fixPending_ + PipeBarrier + 退完 release。
- L1719-1729（AIV 侧）：每 tile ApplyTile+PrefetchBiasCaches → 等 `step%2` → FinishTile → 发 `2+step%2`。
- **反面**：L1689 注释"上一组至多 8 token（每 flag 4 个）"——把组上限提到 >8，两个 release flag 的 0..15 计数器即静默溢出。这个 8 不是风格选择，是 DAV_2201 硬件计数位宽的硬约束。

#### 段六 1958-2425：向量 epilogue + 成员

- L1958-1964：bias 缓存按 `cachedNStart_/cachedNCols_` 命中；grouped epilogue 后失效重取。
- L1968-1980：UsePlaneSplit：非双向量门槛 `mUse>1 && mUse<=128 && nUse<=128 && k<=256 && mUse*pitch<=vecChunkElements`；双向量门槛 `split=((rows+1)/2+15)/16*16`，要求 `split>1 && split<rows && rows-split>1`——**两半都非空才拆**。
- L1982-2004：FinishTile 三路：plane split → ProcessPlaneSplit；批行（`pitch<=2032 && pitch<=chunk/2`）→ ProcessBatchedRows；否则**防御性排空早期旗标**（L1991-1997："fallback 路径无法消费 early flag，双双排空让后续 tile 保持配对"）再 ProcessFlat（n 全宽且 %16==0）或 ProcessRows。
- L2007-2051：ApplyTile：越界返回 false；DUAL_PLANES 记 unsplitRows_；DUAL_VECTOR 按 16 行边界切半（L2035：`firstRows=((mUse+1)/2+15)/16*16`），注释 L2030-2032：**16 行边界切分保证两侧 workspace/输出区域 32B 对齐，包括奇数特征维；空 lane 也要回执**。
- L2053-2064：`PlaneOffsetRow`：连续批满足 `offset==row*tiling_.n`，算术恒等但**省每面两次 64 位除/余**——标量管道受益。
- L2066-2081：CacheBias：DataCopyPad+Cast+`PipeBarrier<PIPE_V>`；注释（c107）：**最窄栅栏**——TQue 复用自带反向 V→MTE2 事件，PIPE_ALL 只排干了无关管道。
- L2087-2100：AddBias：行间不相交、V 顺序执行，循环后一道栅栏。
- L2105：`OUT_STAGE_ELEMS=7168`。
- L2107-2154：ComputeChunk：
  - L2115-2119：两输入面先发后等（注释：仍共享 MTE2，是早发射不是并行 DMA 引擎）。
  - L2126-2128：**偏置在展开后加**——workspace 里是已舍入到 FP16 的无偏点积；注释原话："Add bias only AFTER expansion; do not round the biased result or SiLU"。
  - L2129-2134：SiLU 落 temp（`Div dst==src1` 原位形状）；L2135-2141：迟 Cast 的 z2 落 z1（z1 空出来）。
  - L2143-2153：输出按 outStageElems_ 分段 EnQue/DeQue/DataCopyPad。
- L2170-2181：**AddBiasRows**：`BinaryRepeatParams{1,1,1,rowStride,rowStride,0}`，`rowStride=pitch/8`（uint8_t），每 repeat 一行、列按 64 lane 分段——一条指令顶 rows 次 Add；列段不相交，一道 PIPE_V。
- L2184-2247：IssueRowBatch/ConsumeRowBatch（v-epv2 双缓冲行批 epilogue）：`contiguous = cols==pitch && cols==workspacePitch_` 时按 1D 搬，否则 2D + zeroPad 补零（L2192-2197）。
- L2251-2256：AwaitFullIfBatchTouches：early flag 恒先于 full flag；触及 splitG0Rows_ 之后的批才等 full。
- L2260-2315：ProcessPlaneSplit：
  - L2264-2269（r98）：tile 私有 workspace 行含分配 pitch 松弛；整 pad tile 放得下 UB 时**一次连续 DMA 连松弛一起读**；pad lane 永不进 GM 写。
  - L2292：等 planeFullFlag_ 后才读 z2 面。
  - L2311：出参 `srcStride=(pitch-compactPitch)/16`。
- L2317-2348：ProcessBatchedRows：`rowsPerBatch=chunk/pitch`，**上限 255**（L2319-2321——DataCopy repeatTimes 是 uint8_t，类型宽度截断）；splitG0Rows_ 非零时先等 splitPartFlag_，首批及触界批再等 full。
- L2350-2362：ProcessRows。
- L2364-2374：`CubeParams` + `static_assert(sizeof==28)`——紧凑标量状态，字段布局有编译期断言。
- L2375-2424：成员清单：bulk 乒乓状态（bulkSet_/bulkReadyTile_/bulkReadyHalf_/bulkWIdx_）；旗标 ID（planeFirstFlag_=9、planeFullFlag_、splitPartFlag_=8）；`groupedProjection_` 编译期常量（GROUPED_PROJECTION 模板参）；三个延迟守卫布尔（fixPending_/l1GuardPending_/wPending_）；split 三元组（splitPartFlag_/splitFullFlag_/splitG0Rows_）。
- **反面**：L1988 的 `pitch<=2032` 是魔法数——它由"两个 FP32 数组各占 vecChunkElements 一半"的 UB 预算派生（2032≈vecChunkElements/2 下取整对齐后的行 pitch 上限），不是平台常数；照抄不看 InitBuffer 预算会错。

### 3. 我方本地 v142.3 MIX 段确认（抽查约 210 行）

grep t3Mix 定位，MIX 代码分布：L155-197（头注/判读树）、L268-284（Init）、L689-693（分派）、L1929-1953（读回）、L2078-2079（成员）、L2092-2239（引擎+入口）。

- L171：`V128_KERNEL_MATMUL=0`（高阶库 Matmul 在评测 CANN 9.0.0 编译期判死，14 errors，L161-168）。
- L175-177：**v142.1 根因**：host `SetBlockDim(40)` 违反 MIX 约定——官方 tiling.cpp "block dim is the number of aicube"；40 AIC+80 AIV 超订 → SyncAll 跨波次死锁。
- L192-194：官方取证（2026-10-06 split_ws.h）：4 处 SyncAll 全 `<false>` 双侧全核无条件参与；**host SetBlockDim=aicNum_；AIV 数=2×AIC 数；GetBlockIdx() AIV 侧为本地 [0,2N)**。
- L181-191：R1'' 时长探针判读树：AIC 侧 8M 次 volatile 空转 ~16-24ms；Block Dim 13 且 T3 ≈0.6-2.5ms ⇒ AIC 从未执行；≈10ms+ ⇒ AIC 真在跑。
- L196：`V142_AIC_CUBE=0`——T3CubeAIC 调用整体剪除（L2220-2223 `#if` 剪除）。
- L2210：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`；L2216-2217：不读 SwiGluTilingData 自定义字段（平台骨架的 swi_glu_tiling.h 无 t3Mix 成员，v142 编译实锤 `no member 't3Mix'`），改用指纹 + userWs 非空判使能。
- L2218-2232：`ASCEND_IS_AIC` 分支：非 T3 即退（L2231）；T3 时因 V142_AIC_CUBE=0 只跑 L2228-2229 的 spin 探针（`volatile uint32_t spinAcc` 8M 次）。
- L2236：AIV 侧 Init 第 7 参传 `0u`——全屏障拆除，纯向量语义。
- L1940-1953：ProcessT3MixAIV：`ReadDataF32` 读 wsF32_（z1@[0,512KB) z2@[512KB,1MB)，L221）按 T3_RB 块读回 → GateAndStore。
- L2092-2201：T3CubeAIC：T3PackGmToFrac1（L2092-2104，DataCopy blockLen/srcStride 单位=32B：`srcStride=k/16-1`）；x 块常驻 A1→A2（Zz）复用全部 16 个 N tile；LoadData `ifTranspose=true`（NZ→Zn 硬件转置）；`MmadParams{16,16,256,0,false,false}`（v142.2 第 6 参 enUnitFlag true→false，L2089-2090：单发 Mmad 首拍置 unitFlag 无生产者，头号 AIC 内部挂死嫌疑）；CO1 16×16 fp32 散布 `dstGap=30`（L2136）。
- **确认结论（对照 33 号）**：
  1. 33 号"v154 已退役 MIX、合回时不带入"的**对象是我方这套 spike——结论成立**：V142_AIC_CUBE=0 使 T3CubeAIC 成死码，入口只剩探针，AIV 全屏障拆除；这 ~210 行不应合回。
  2. 但若把 33 号理解成"MIX 核型本身死路"则**不成立**：grep ceprei 7097-7618 实测——绝大多数 key 声明 `KERNEL_TYPE_AIV_ONLY`（L7101-7461），但 key 189/190/43/35/31/9/65/66/185/4 声明 **KERNEL_TYPE_MIX_AIC_1_1**（L7494-7612），key 52/67/68/40/5 声明 **KERNEL_TYPE_MIX_AIC_1_2**（L7515/7579/7587/7595/7618）。ceprei 用 MIX 成功的形态与我方死掉的形态差在三点：①同一 kernel 内 `ASCEND_IS_AIC/AIV` 分支（非独立引擎函数）；②CrossCoreSetFlag/WaitFlag 有界 lookahead 握手（非 SyncAll）；③host blockDim=AIC 数。可抢救的不是 T3CubeAIC 代码，是这三条组合。
- **反面**：我方 v142.1 把 SetBlockDim(40) 当 AIV 数用，而官方 MIX 约定 blockDim=AIC 数——一次语义错读导致 SyncAll 跨波次死锁；之后又把死因归到 MIX 本身（v89 "DEAD 版"印象），差点把 ceprei 实证可用的 MIX_AIC_1_2 路线一并判死。诊断链条里"路线判死"与"用法判死"必须分开记账。

---

## 二、好在哪里

1. **reserved 位掩码打包 5 路由开关**（L80-84）——tiling 结构体不加字段，host/kernel 一处对齐，扩展路由零成本。
2. **nFastOrder_ 用 tile→core 映射换缓存命中**（L162-174）——W 常驻 L1、A 预取掩盖取数延迟，零额外内存、零额外同步。
3. **有界 lookahead 握手**（L406-419、L1688-1697）——"8 token 上限 + workspace 不复用"两个前提把无界计数问题关死，替代 SyncAll 全核栅栏。
4. **迟一拍 Mmad + 三个延迟守卫布尔**（L993-997、L1051-1076、L2400-2419）——fixPending_/l1GuardPending_/wPending_ 把每道等待挂到"最晚必须等"的点，中间不排空。
5. **W/A 同 MTE2 队列单等待**（L923-925）——认清"顺序队列内发射序=完成序"后把两道等待删成一道。
6. **bias 预取藏进 ready 等待之前**（L467-471）——不可省的 DMA 挪进"别人等我"的窗口。
7. **AddBiasRows 一条指令加 rb 行偏置**（L2170-2181）——BinaryRepeatParams 行距步重复，rows 次 Add 收敛成一条。
8. **PlaneOffsetRow 免 64 位 divmod**（L2058-2064）——算术恒等替换，标量管道每面省两次 64 位除余。
9. **singleBatch 动态再分配 UB**（L145-155）——输入队列深度 1 换全量输出 stage，预算跟着形状走。
10. **偏置在展开后加**（L2126-2128）——精度域意识：不让有偏结果经历第二次 FP16 舍入。

## 三、不容易想到的

1. **旗标 ID 全局分区表**（L1069-1073）：ready 0/1、release 2/3、slab-first 8、plane-first 9/10、SyncAll 保留 11..14——跨路由旗标不冲突是设计出来的，注释里写成了显式清单。
2. **DAV_2201 通知计数器 0..15 硬上限**（L407-409）——lookahead=8、组上限 8 都是从硬件计数位宽反推的，不是拍脑袋的流水深度。
3. **unitFlag 中链 2/尾 3 消费链 + `(m/16)*(n/16)<10` 补 PIPE_M**（L1016、L1019-1020）——极小 tile 下硬件 unitFlag 链行为异常，阈值靠实测找洞。
4. **MTE2 顺序队列语义**（L923-925）——"同队列背靠背发射，一个等待覆盖两个搬运"需要对队列完成序的准确认知，多数人会保守地加第二道等待。
5. **workspace pitch 松弛也是数据**（L2264-2269）——pad lane 连松弛一起一次 DMA 读入、读进来的不写出去；用读松弛换 DMA 次数而不是绕开松弛。
6. **16 行边界切分保证 32B 对齐**（L2030-2035）——`(rows+1)/2+15)/16*16` 同时满足两半非空与双 32B 对齐，包括奇数 d。
7. **DataCopy repeatTimes uint8 上限 255**（L2319-2321）——rowsPerBatch 被类型宽度截断而非性能截断，`>255` 钳位一行。
8. **KERNEL_TASK_TYPE 按 key 声明**（L7101-7618）——同一 kernel 40+ 个 key 各自声明 AIV_ONLY/MIX_AIC_1_1/MIX_AIC_1_2，核型是 per-key 的运行时选择，不是编译期全局。

## 四、容易想错的

1. **把"MIX 路线判死"当普遍结论**——我方 v142.x 死于 SetBlockDim 语义错读 + SyncAll 跨波次，ceprei L7494-7618 实证 MIX_AIC_1_1/1_2 可用。"用法判死"≠"路线判死"。
2. **SetBlockDim 在 MIX 下是 AIC 数不是总核数**——官方 split_ws.h 取证（我方 v142.1 实锤死锁）。
3. **SyncAll 不是 MIX 下唯一同步方式**——ceprei 用 CrossCoreSetFlag/WaitFlag 有界握手替代（L493 注释自认"matching the SDK SyncAllImpl handshake"——形似而实现不同）。
4. **对齐/填充余量≠越界写权限**（L98）——planeElements_ 多加一段 PLANE_STRIDE_ALIGN 是分配松弛，写仍守 tile 边界。
5. **先加偏置再 SiLU ≠ 先 SiLU 再加偏置**——精度域不同（L2126-2128），有偏结果会被二次舍入。
6. **N 最快序不是处处更快**（L168-169）——单 tile 核实测更慢；好策略有适用前提，盲目全局开启反而劣化。
7. **outStageElems 恒取 vecChunkElements 是错的**（L151-153）——chunk>8192 时被钉在 7168，因为 host 为 out stage 预留的字节数固定。
8. **台账行数不实测会误导**——xju "1012 行"实为 534；本次任务原计划读 536-末尾差点白读。

## 五、收官声明

**本篇补齐了什么：**

1. **xju swiglu 补头 1-19 行**（L20-534 已由 04 号覆盖；实测全文 534 行，台账"1012 行"失实已更正）→ **xju swiglu 全文 534/534 = 100%**。
2. **ceprei swiglu 六段拼图 1100 行**（74-185 / 387-532 / 885-1086 / 1271-1280 / 1571-1732 / 1958-2425，按行号逐段读，无跳段）→ 与 03/10/15/16/22/24/28 号拼合，**ceprei swiglu 全文 7641/7641 = 100%**。
3. **我方本地 v142.3 MIX 段抽查约 210 行**（grep t3Mix 定位 155-197/268-284/689-693/1929-1953/2078-2239）→ 确认 33 号"合回时不带入 MIX"结论成立，并修正其边界：MIX 核型本身在 ceprei 是实证可用路线（per-key 声明 MIX_AIC_1_1/1_2），判死的应是我方用法（SetBlockDim 语义 + SyncAll），非路线本身。

**至此全文覆盖总表：**

| 队伍 | 算子 | 覆盖状态 | 依据文档 |
|---|---|---|---|
| xju (aodebiao) | swiglu | **全文 100%**（534/534 行） | 04 号（20-534）+ 本篇 40 号（1-19） |
| ceprei (Tnx) | swiglu | **全文 100%**（7641/7641 行） | 03 号（重点段 835 行）+ 10/15/16/22/24/28 号（其余段）+ 本篇 40 号（六段 1100 行） |
| snnu | fire | **全文 100%** | 14 号（全文） |
| snnu | swiglu v154 | **全文 100%** | 33 号（全文）+ 06 号（头部） |
| snnu | swiglu（v154 之前版本） | 重点段 | 06 号（头部） |
| cuhksz / shu / seu / qj | — | 待 k36/k37/k38/k39 各自汇总 | 本篇不重复记账 |

**收官一句话**：xju、ceprei 两队 swiglu 自本篇起达到逐行全文覆盖；我方 MIX 段确认不合回，但 ceprei 的 per-key MIX_AIC 声明 + CrossCore 有界握手 + blockDim=AIC 数三件套是 MIX 路线复活的正确形态，已入 sync_40 案例库（K184）。
