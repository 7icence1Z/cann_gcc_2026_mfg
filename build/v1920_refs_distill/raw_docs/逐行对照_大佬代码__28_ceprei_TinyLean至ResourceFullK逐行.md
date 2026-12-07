# 28 · ceprei TinyLean 至 ResourceFullK 十类 + 调度口逐行（swi_glu.cpp 3954–6890、7135–7641）

> 范围：`RunSingletonSwiGlu` 辅助段(3954–4000)、`KernelSwiGluTinyLean`(4004–4278)、`KernelSwiGluTinyLean64`(4280–4554)、
> `RunCompactWorkers`(4556–4580)、`KernelSwiGluTinyDirect`(4584–4835)、`KernelSwiGluTinyWide`(4837–5116)、
> `KernelSwiGluTileWideOne`(5118–5397)、`KernelSwiGluMidGridFullK`(5399–5654)、`KernelSwiGluSmallRows`(5656–5919)、
> `KernelSwiGluBigRowOneWave`(5921–6208)、`KernelSwiGluResourceFullKSeq`(6210–6553)、`KernelSwiGluResourceFullKConcat`(6555–6804)、
> `RunPackedGemv`(6806–6888)、调度口剩余(7135–7641)。
> 事件 ID 分段 / unitFlag 分级 / havePrev / 整 set 轮换等纪律见 03/10/13/15/16/22/24 号，本文只写新增量。
> 变更日志对照：`tiling_key_swi_glu.h:17-95`（v121–v132、key 9/12-15/16-19 段）。
> **重点问题：这十个类与三台已读 Cube 引擎（slab/bulk/branch）共享哪些骨架、各自变的是什么维度。**

---

## 一、实现方式

### 0. tiling key → 类映射（调度口核实，:7493-7552）

| 类 | key | 任务类型 | 网格 |
|---|---|---|---|
| KernelSwiGluTinyLean | 7（整 W）/ 16（W 切片）/ 12-15、18-19（经 RunCompactWorkers） | AIV_ONLY | 1-4 worker |
| KernelSwiGluTinyLean64 | 8 / 17 | AIV_ONLY | 同上，K≤64 档 |
| KernelSwiGluTinyDirect | 9 | MIX_AIC_1_1 | 3 块（:7537 `GetBlockIdx() >= 3U` 早退），Host 保证 N 全宽 + 三个 M tile（:4582-4583 注释） |
| KernelSwiGluTinyWide | 31 | MIX_AIC_1_1 | M×N 二维网格 |
| KernelSwiGluTileWideOne | 43 | MIX_AIC_1_1 | M×N 二维网格 |
| KernelSwiGluMidGridFullK | 65 | MIX_AIC_1_1 | M×N 二维网格 |
| KernelSwiGluSmallRows | 35 | MIX_AIC_1_1 | M×N 二维网格 |
| KernelSwiGluBigRowOneWave | 52 | **MIX_AIC_1_2** | 一 tile/核，AIV 双子核分行 |
| KernelSwiGluResourceFullKSeq | 189 | MIX_AIC_1_1 | M×N 二维网格 |
| KernelSwiGluResourceFullKConcat | 190 | MIX_AIC_1_1 | M×N 二维网格 |

### 1.1 RunSingletonSwiGlu（:3954-4000，key 30 / key 3 的 totalOutputs==1 分支 :7437-7440）

- :3956-3967 注释原话："Issue independent cache-line reads before the scalar dependency chain"——5 个 GM 指针先各发一发 `DataCachePreload`（cache 预取），再进入标量依赖链。
- :3968 注释："This early-return path owns its UB and events; no TPipe is live"——无 TPipe，事件用裸编号 sv=0/vmte3=1。
- :3973-3981 用 `gm.GetValue(0U)` 标量读 5 个数，标量算 z1/z2。
- :3982-3984 注释 comb90b 原话："hold z1 and z2 in UB and let the vector unit evaluate the same fp32 expression; two scalar/vector round-trips disappear. z1 @0, z2 @8, act @16: every vector operand is 32B aligned"——`LocalTensor<float>(TPosition::VECCALC, 0U, 24U)` 手工偏移，S_V 一对握手（:3988-3989）后向量算 SiLU 门控（:3990-3991 复用 `SiluGateCounter`）。
- :3992-3998 fp32→half Cast + `DataCopyPad{1, 2U}` 写回 2 字节；:3999 `PipeBarrier<PIPE_ALL>()` 收尾。

### 1.2 KernelSwiGluTinyLean（:4004-4278）——AIV-only 无 TPipe 小形状引擎

**UB 手工布局（:4101-4119）**：13 个固定偏移常量，STAGE_OFF=0（4096 half）、XFP_OFF=8192、W1FP_OFF=12544、W2FP_OFF=16640、PROD_OFF=20736、Z1/Z2/BB1/BB2/CB1/CB2/FPO 各 128B 间隔（:4108-4114），另有 kOutOff=1024（输出 half 暂存）。所有访问走 `LocalTensor(TPosition::VECCALC, off, size)` 直构（:4121-4156），不经过 InitBuffer。

**Init（:4006-4025）**：
- :4015-4017 `halfPitch_ = ceil16(k)`、`floatPitch_ = ceil8(k)`、`flatK_ = (k%8==0)`——三档 K 对齐分类。
- :4019-4024 `ob2_ = ceil16(N)`（b2 在 stage 里的起点），`wSpanA_ = ceil16(wSpan)`，ow1_/ow2_/ox_ 依次排布——整块 stage 一次 DMA 装下 b1|b2|W1|W2|x。

**Process（:4027-4098）**：
- :4029-4031 `block >= usedCoreNum` 早退（无 DMA 无 TPipe）。
- :4032-4040 标准 extraBlocks 前缀和分块（与 03 号 DirectCv 族同款公式），BLOCK 默认 16（:4035-4036）。
- :4046-4048 两条 bias DMA 先发。
- :4049-4059 SLICE_WEIGHTS 注释原话："A worker contained in one output row needs only its W rows. Crossing-row workers retain the full cache for all later batches"——条件 `count <= N - firstCol` 时只搬本行那段 W（weightFirst/weightRows），否则整 N 搬。
- :4063-4068 W DMA 的 DataCopyExtParams 二选一：flatK_ 用单块平铺（`{1, weightRows*K*2}`），非 flat 用逐行 `{weightRows, K*2}`。
- :4071-4075 注释："One Cast covers b1 and the b2 block at stage[ob2_]; the lanes between them are never read (bias masks are N) and b2 stays 32B aligned because ob2_ is a multiple of 16 halves"——**一条 Cast 覆盖 b1+b2 中间的死 lane**，`biasPair(TPosition::VECCALC, CB1_OFF, 128U)`，Cast 数 = ob2_+N。
- :4076-4086 W 的 fp32 转换同样二选一：flat 一发 Cast；非 flat 用 `UnaryRepeatParams{1,1,floatPitch_/8, halfPitch_/16}` 步距 Cast。
- :4088-4092 主循环每 32 个输出一次 `RunBlock`。
- :4093-4097 收尾等 `outPending_` 的两个挂起事件（EVENT_ID4）。

**RunBlock（:4158-4264）核心**：
- :4163-4170 先算 spanRows（本块跨几行 x），注释 :4167 "Protect the input staging region from reuse while Vector still reads it"——`outPending_` 时先 `WaitFlag<V_MTE2>(EVENT_ID4)` 再发 x DMA。
- :4177-4184 x 的 Cast 同样单发/步距二选一。
- :4186-4187 `mulParams{1,1,1,rowStride,rowStride,0}`，rowStride=floatPitch_/8——x 广播 Mul。
- :4215-4218 `Mul(prod, w1f[offset], xg, K, rows, mulParams)` + `WholeReduceSum(z1[slot], prod, K, rows, 1,1,rowStride)`——rows 个输出一次算完；z1/z2 是 Z1()/Z2() 里按 slot 偏移的 32B 小块。
- **bias 三档策略（:4199-4203）**：
  - `directBias = ((N|first)&7)==0 || (first%N)%8==0 && count<=N-first%N`——对齐时直接 `Add(z1[slot], z1[slot], cachedBias1[col], rows)`（:4219-4222，注释："Row/tile boundaries preserve 32B alignment when N and first are multiples of 8"）。
  - `fullRowBias = (N%8==0)&&(first%N==0)&&(count%N==0)&&count>N`——注释 :4200-4202："Whole rows with N a multiple of 8 can broadcast the bias cache across rows with one repeat Add per plane, avoiding the per-element scalar offset fill, S_V, and two Gather calls"；实现在 :4236-4240，`repStride = N/8`，一条带 repeat 的 Add 覆盖整个 z1。
  - 兜底（:4223-4227、:4241-4248）：标量填 `biasOffsets`（注释 :4195-4196 "Offsets are bytes for Gather. All entries are written by Scalar before the retained S_V handshake; CB1/CB2 remain Vector-only"），S_V 握手后 `Gather(bias1, cachedBias1, biasOffsets, 0, count)`。
- :4250 `SiluGateCounter(outFp, z1, z2, count)` 复用门控。
- :4252-4263 输出侧握手：`outPending_` 时先 `WaitFlag<MTE3_V>(EVENT_ID4)`；Cast 到 stage[kOutOff]；V_MTE3/MTE3_V 一对；`DataCopyPad(outGm_[first], out, {1, count*2})`；然后 **Set 两个事件挂起**：`SetFlag<MTE3_V>(EVENT_ID4)` + `SetFlag<V_MTE2>(EVENT_ID4)`，`outPending_=true`——把"上一块输出还在管道里"记成标志，下一块按需等。
- CB2 妙处（:4152）：`CB2() = LocalTensor<float>(VECCALC, CB1_OFF + ob2_*sizeof(float), 32U)`——b2 的缓存视图直接从 CB1 偏移出来，零额外存储。

### 1.3 KernelSwiGluTinyLean64（:4280-4554）——同款引擎，UB 预算放大

- 全部逻辑与 TinyLean 逐行同构（Init/Process/RunBlock 相同行序），**唯一差异是偏移表与容量**：XFP_OFF=18432、W1FP_OFF=22784、W2FP_OFF=39168、PROD_OFF=55552、Z1_OFF=63744……（:4379-4390），Stage 9216 half（:4398）、W1Fp/W2Fp 各 4096 float（:4404-4407）、Prod 2048（:4410）、CB1/CB2 各 64 float（:4425-4428）——支持 K≤64（N*K 更大），CB 缓冲翻倍。
- :4473 biasOffsets 在 64896U。
- 服务 key 17（切片）与 key 8（整 W）；key 1 的 k>64 分支不用它（:7421-7424 走 KernelSwiGluVector）。

### 1.4 RunCompactWorkers（:4556-4580）——leanSlots 位压缩入口（keys 12-15/18-19）

```cpp
:4564  static_assert(__builtin_offsetof(SwiGluTilingData, leanSlots) % 8U == 0U, "compact entry must be 8-byte aligned");
:4565-4568  slot = tiling + offsetof(leanSlots) + (block & 7U) * 512U; entry = *(uint32_t*)slot;
:4570-4576  t.totalOutputs = (entry & 0x1FFF)+1; t.n = (entry>>13)&0x3F)+1; t.k=t.n;
            t.vecChunkElements = ((entry>>19)&0x7F)+1; t.blocksPerCore=1; t.extraBlocks=0;
```
- :4560-4563 `block >= USED` 先退，注释 "No metadata, DMA or TPipe on idle blocks"——闲核只付一次 32 位读。
- :4571-4572 **N==K 强制**（t.k=t.n，头注释 :84-85 "keys carry the worker count, so idle blocks read no metadata and workers need one 32-bit load"）。
- :4577-4579 复用 `KernelSwiGluTinyLean<SLICE_WEIGHTS>`——12-15 用默认 SLICE_WEIGHTS=false，18/19 传 true（:7311-7319）。

### 1.5 KernelSwiGluTinyDirect（:4584-4835，key 9）——三块各一个 M tile 的全 K 直通

**Init（:4588-4620）**：
- :4593-4597 `first = blockIdx * cvTaskM`；`tm==0 || first>=m` 返回 false（对应 :7541 `if(op.Init(...)) op.Process()`）。
- :4601-4604 `packed = 3*tm*workspacePitch_`（写死 3 个 Cube），`workspaceOffset_ = first * workspacePitch_`。
- :4605-4616 AIC 只绑 x/w1/w2，AIV 只绑 bias/output——**按管道拆 GlobalTensor 绑定**。
- :4617-4618 zBase_ = 用户 workspace。

**RunSingleKFast（:4641-4714）**：
- :4647-4661 三面板 DMA：W1/W2 进 B1（各 32768 elem=64KB），x 进 A1；Nd2Nz 行距分工同 22 号（srcDValue=k 真实行宽，dstNzC0Stride=对齐行宽）。
- :4662-4663 注释："Flag 0 covers W1 and X: MTE2 is in-order, so X completing implies W1"——**W1+x 共用一个旗**。
- :4664-4666 注释："W2 is not needed until the second Mmad. Issue it after X and only join its flag before the B2 load, so plane0 starts one DMA earlier"——W2 的旗是独立 EVENT_ID 2（:4667），推迟到 :4707 才等。
- :4669-4683 A2/L0B 装载：A2 单槽（ma*ka），b20/b21 双区。
- :4684-4696 `mp{m=ma, n=na, k=tiling_.k, cmatrixInitVal=true, unitFlag=3}`；注释 :4685 "Extra columns stay inside this tile's workspace pitch and are never read"；Fixpipe 注释 :4693-4695 "Write the full aligned row so each plane is one contiguous stream. The AIV reads the whole pitch and its compact index drops pad columns, exactly as in v28"。
- :4704-4713 Mmad→Fixpipe→`CrossCoreSetFlag<2,PIPE_FIX>(0)`，然后才等 W2 旗装 b21，第二发同款落 planeElements_ 偏移，`CrossCoreSetFlag(1)`。

**FinishTinyRaw（:4718-4828）**：
- :4720-4729 UB 固定布局，`static_assert(indexOff + E*sizeof(uint32_t) == SWIGLU_TINY_RAW_UB_BYTES, "host and raw UB allocation must agree")`——**host/kernel UB 布局用静态断言锁死**。
- :4746-4767 pack 段（cols≠pitch 时把 pad 列压掉）：
  - :4748 注释 "Q24 is exact for floor(i/cols) here: rows<=64, 17<=cols<=64"——`reciprocal = ((1<<24)+cols-1)/cols`。
  - :4750-4751 注释 "CreateVecIndex uses GetTPipePtr() on 2201; seed and grow explicitly"——8 个标量种子 + 倍增 `Adds` 长出全量索引（:4756-4760）。
  - :4761-4765 `Muls(rowIndex, indices, reciprocal)` → `ShiftRight(24)` → 乘 `(pitch-cols)*sizeof(T)` → 加回——纯向量造 2D Gather 索引。
- :4768-4777 `CrossCoreWaitFlag(0)` 后按 `contiguous = pitch==workspacePitch_` 二选一搬 plane0。
- :4782-4786 一条 Cast 覆盖 b1+b2（128 float 池）；:4787-4788 注释 "The half stage is free after this Cast; later SiLU only reads z/act"——立刻 `SetFlag<V_MTE2>` 释放 stage。
- :4789-4791 `biasParams{1,1,1,rowStride,rowStride,0}` 带 repeat Add 加 bias。
- :4793-4804 注释 "All four FP32 ops cover the same contiguous range. Configure Counter mode once and retain the original operands and order"——`SetMaskCount(); SetVectorMask<float, COUNTER>(count)` 后 Muls/Exp/Adds/Div 四连，`MASK_PLACEHOLDER` 占位，收尾 `SetMaskNorm()+ResetMask()`。
- :4805-4813 等 plane1 旗→搬→Cast→加 b2→`Mul(z, z, act, count)`。
- :4815-4827 pack 时 `Gather(stage, out, indices...)` 压回，V_MTE3 握手后写回，`PipeBarrier<PIPE_ALL>` 收尾。

### 1.6 KernelSwiGluTinyWide（:4837-5116，key 31）——M×N 二维网格 + 分 K 双缓冲

**Init（:4841-4880）** 与 TinyDirect 差异：
- :4848-4851 `nb = ceil(fullN/tn)`，`first=(core/nb)*tm`、`col=(core%nb)*tn`——**core 号除法拆成 (行,列)**。
- :4859 `packed = td->blockDim * tm * workspacePitch_`（不再写死 3）。
- :4864-4875 W1/W2/bias/output 全部按 col 偏移绑定；outGm_ 长度 `mUse_*fullN_` 步距 fullN_（:4874-4875）。

**RunBranchOverlapK<128U>（:4902-4989）**——与 22 号 branch 引擎同源：
- :4904-4922 三面板 DMA + 旗分段（EVENT_ID0=W1+x、EVENT_ID1=W2）。
- :4924-4929 注释 "Keep the original fixed-slot addresses for the 64-wide fallback. Wider blocks pack each slot to the actual aligned tile extent"——aSlotBytes=ma*BK*2 按实际 extent 打包（BK=128 模板参数，不是常量 kBK=64）。
- :4931-4936 branch 循环，branch 1 才等 W2 旗。
- :4936-4972 K 单元循环：slot=u&1 双缓冲；`u>=2` 才等 `M_MTE1(6+slot)`；:4944-4946 注释 "With one K unit, branch 1 reuses the A2 slot branch 0 filled; both Mmads are ordered on the same M pipe"——单 K 单元时 branch1 跳过 A2 装载。
- :4965-4970 unitFlag 链（0b10 中段/0b11 尾段）；:4969-4970 `if (mp.unitFlag != 3U && (mp.m/16U)*(mp.n/16U) < 10U) PipeBarrier<PIPE_M>()`——**小 tile 才补 M 管道 barrier**。
- :4973-4985 尾段前等最后两个 slot 的 M_MTE1；Fixpipe `fp.unitFlag=3U`，注释 :4982-4983 "consume the last Mmad's unit flag (replaces the explicit M_FIX set/wait pair; catlass copyL0CToGm pattern, case 29/56)"。
- :4988 注释 "Single tile per core: no subsequent L1/L0C overwrite"。

**FinishTinyRaw（:4993-5109）**：与 TinyDirect 同骨架，差异：
- :4999-5001 b2/bh 容量 256/512（TinyDirect 是 64/128）——支持 tn 最大 256。
- :5019 `constexpr bool pack = false;`——pack 段整段死代码（tile 宽 tn 由 host 保证 16 对齐 ⇒ pitch==cols？不，pack=cols!=pitch，host 保证 tn 16 对齐后 pitch==cols）。
- :5065-5068 bias Add 按 64 列分段循环（TinyDirect 是单发 count 域）。
- :5101-5102 输出写回 `{rows, cols*2, dstStride=(fullN_-cols)*2}`——**跨列 tile 的行距写回**。

### 1.7 KernelSwiGluTileWideOne（:5118-5397，key 43）

- Init/RunBranchOverlapK<128U> 与 TinyWide **逐行相同**（:5122-5270 对比 :4841-4989）。
- 唯一差异在 FinishTinyRaw：:5276 `constexpr uint32_t E = 8192U;`（TinyWide 用宏 SWIGLU_TINY_RAW_ELEMENTS）、:5284 `static_assert(... == 16U*E + 3072U, ...)`。
- 服务更宽的 tile（E=8192 ⇒ 每瓦片至多 8192 输出）。

### 1.8 KernelSwiGluMidGridFullK（:5399-5654，key 65）——全 K 单发 Mmad 版

**RunFullK（:5464-5527）**：
- :5465 `ka = Align16(tiling_.k)`——K 整体进 L0A/L0B，不分单元。
- :5485-5496 a2 = A2 单槽 ma*ka；b20/b21 = L0B 双区 na*ka；LoadData la.repeatTimes=ka/16。
- :5501-5508 `mp{m=ma,n=na,k=tiling_.k,cmatrixInitVal=true,unitFlag=3}` 单发 Mmad 算完整个 K。
- :5518-5520 注释 "A2 and B20 are immutable. W2 loads into a distinct L0B region."——第一发 Fixpipe 前就等 W2 旗装 b21（:5519 `WaitFlag<MTE2_MTE1>(EVENT_ID1)`），W2 的 L0B 装载与 plane0 的 Fixpipe 重叠。
- :5526 `PipeBarrier<PIPE_ALL>()` 收尾。

**FinishTinyRaw（:5531-5647）**：E=8192 版，b1Off 起 256/512 容量，pack=false 死代码，其余同 TinyWide。

### 1.9 KernelSwiGluSmallRows（:5656-5919，key 35）——W1|W2 并排 + 双倍宽 Mmad

**RunCombinedSmallRows（:5721-5792）**：
- :5724-5734 W 面板：`wp(B1, 0, 2*na*kal)`，`dstNzC0Stride = 2*na`，W1 进 wp、W2 进 `wp[na*16U]`——**W1/W2 在 NZ 布局里左右并排**（na*16 = 一列 16 行 fractal 的元素数）。
- :5741 `c(CO1, 0, 2*ma*na)` 单累加器。
- :5743-5772 K 单元循环（BK=128 常量，:5722）：b2 = L0B 双区 `2*na*BK`，`lb.repeatTimes = (2*na/16)*(ka/16)`；`mp.n = 2U*na`——**一次 Mmad 同时算 z1 和 z2 两个平面**。
- :5769-5770 同款小 tile M barrier。
- :5776-5777 `SetFlag<M_FIX>(EVENT_ID0); WaitFlag<M_FIX>(EVENT_ID0);`——**显式 M_FIX 对**（不像 TinyWide 用 unitFlag 消费）。
- :5778-5788 **Fixpipe ndNum=2 拆平面**：
```cpp
fp.nSize = nUse_; fp.mSize = mUse_; fp.srcStride = ma; fp.dstStride = workspacePitch_;
fp.quantPre = F322F16; fp.unitFlag = 0U;
fp.ndNum = 2U;
fp.srcNdStride = ma * na * sizeof(float) / 1024U;   // :5786 单位 1KB！
fp.dstNdStride = planeElements_;                     // :5787 两平面相距 planeElements_
```
  一发 Fixpipe 把 2*na 宽的 L0C 按 ma*na*4B 切成两个 N 平面分别落 z1/z2。
- :5789-5790 **连发两个 CrossCoreSetFlag(0)(1)**——一次算完两平面，AIV 两个旗都直接放行。

### 1.10 KernelSwiGluBigRowOneWave（:5921-6208，key 52，MIX_AIC_1_2）——一波打包 + 子核分行

**Init（:5925-5959）**：
- :5933-5936 `core = GetBlockIdx(); if AIV core /= 2U`——**AIC/AIV 编号统一到 AIC 侧**（1_2 = 一个 AIC 带两个 AIV 子核）。
- :5942-5944 `totalTiles_ = ceil(m/tm)*nb`；`core >= stride_ || core >= totalTiles_` 早退。
- :5947 planeElements_ 先按 blockDim*tm*pitch 算，:5958 **覆写** `planeElements_ = tm * workspacePitch_`——workspace 布局改成每 tile 两平面相邻。
- 基址成员 `xBase_/w1Base_/.../outBase_` 存全量（:5950-5955），tile 由 ApplyTile 二次绑定。

**ApplyTile（:5976-5996）**：
- :5977-5981 `first = (tile/nBlocks_)*taskM_; col_ = (tile%nBlocks_)*taskN_; workspaceOffset_ = tile * taskM_ * workspacePitch_ * 2ULL`——偏移直接乘 2（z1/z2 交错）。
- :5988-5995 AIV 子核分行：`firstRows = ceil16(ceil(mUse/2))`（先 16 对齐再切），subblock 0 拿前半、1 拿后半，各自调 workspaceOffset_/outGm_ 基址。

**RunCombinedSmallRows（:6011-6076）**：全 K 版（ka=tiling_.k 不对齐），差异：
- :6026-6032 注释 "Distinct immutable L1 regions allow A2 loading to overlap W DMA"——A1 先搬 + 三旗分段（0=A、1=W1、2=W2），A2 装载（:6034-6039）不等 W。
- :6041-6074 branch 循环：b2 = L0B 两区各 na*ka；branch1 前 `WaitFlag<FIX_M>(EVENT_ID0)`（:6053-6054）——**c 累加器单块复用，branch1 的 Mmad 必须等 branch0 的 Fixpipe 排空**，用 FIX→M 事件而非 unitFlag；branch0 结束后 `SetFlag<FIX_M>(EVENT_ID0)`（:6072-6073）。
- :6062-6070 mp.unitFlag=3 / fp.unitFlag=3 直通。

**FinishTinyRaw（:6080-6201）**：
- :6082 `E = 16384U`（最大档）；:6088 `outOff = 0U, indexOff = 0U`——**out/indices 复用 stage 区**（pack 恒 false、stage 在 :6178 Cast 后才被 out 覆写）。
- :6102-6105 **bias 缓存跨 tile**：`if (biasColumn_ != col_)` 才搬 bias；:6145-6148 Cast 同条件——列号不变的 tile 省两条 DMA + 一条 Cast。
- :6185 `PipeBarrier<PIPE_V>()` 在 Mul 之后多一条（out 覆写 stage 前的 V 内部栅栏）。

### 1.11 KernelSwiGluResourceFullKSeq（:6210-6553，key 189）——单 B2/单 CO1 顺序复用

**RunFullKBranches（:6275-6337）**：
- :6296-6302 a2 装一次（ immutable）。
- :6306-6335 branch 循环（每 branch 全 K 一发 Mmad）：
  - :6307-6310 branch1 等 `M_MTE1(EVENT_ID0)`（branch0 Mmad 排空）+ `MTE2_MTE1(EVENT_ID1)`（W2 到位）。
  - :6312 `LoadData(b2, w, lb)` **复用同一 B2 区**。
  - :6324-6325 `if (branch==0) SetFlag<M_MTE1>(EVENT_ID0)`——branch0 算完放行 branch1 的 B2 复用。
  - CO1 也单块复用（:6315 c 按 branch 选 offset，branch1 等 FIX 无显式对，靠 fp.unitFlag=3 的 M→FIX 序 + :6336 PIPE_ALL 收尾）。
- :6339-6426 还带一份 `RunBranchOverlapK<BK>` 模板（与 TinyWide 同款）——**本类 Process 只调 RunFullKBranches（:6256），该模板是死代码**。

### 1.12 KernelSwiGluResourceFullKConcat（:6555-6804，key 190）——Concat 版双平面

**Init 差异（:6597-6598）**：`planeElements_ = tm * workspacePitch_; workspaceOffset_ *= 2ULL;`——与 BigRowOneWave 同款交错布局。
**RunCombinedSmallRows（:6622-6677）**：
- :6624-6634 W1/W2 并排 B1（dstNzC0Stride=2*na），W2 进 `wp[na*16U]`。
- :6641-6662 a2 单槽 + b2 单区 `2*na*ka`，`mp.n = 2*na` 单发 Mmad 全 K。
- :6663-6673 Fixpipe ndNum=2 同 SmallRows（srcNdStride=ma*na*4/1024、dstNdStride=planeElements_）。
- :6674-6675 双 CrossCoreSetFlag。
- **无 PIPE_M barrier、无 M_FIX 对**——单发 Mmad 不存在中段链。

### 1.13 RunPackedGemv（:6806-6888，key 32）——AIV-only 打包 GEMV

- :6813-6816 `d = FIXED_D ? : td->k`；`nb = ceil(d/C)`；注释 :6815-6816 `roundDot = m*d > 512`。
- :6824-6835 十二块 UB 手工布局（wh 16384 half、wf 16384 float 等）。
- :6839-6860 task 循环（`task += used` 跨步）：x DMA 用 EVENT_ID1 **早发**；`cachedCol != col` 才搬 W/bias（EVENT_ID0）+ 两条 Cast（:6857-6858 一发 Cast 覆盖 `2*C*pitch` 的 W1|W2 池）；`cachedCol = col`。
- :6863-6874 `mp{1,1,1,8, pitch/8, 0}` 广播 Mul + 64 分块 WholeReduceSum，块间 `Add(z, z, tmp, 2*C)` 累加。
- :6875-6879 注释 "Preserve the original Cube path's half-dot boundary for >512 outputs"——`roundDot` 时 fp32→half→fp32 round-trip 一次。
- :6880-6886 加 bias（一条 Add 覆盖 2C：b1|b2 并排）→ SiluGateCounter → 写回 → `PipeBarrier<PIPE_ALL>`。

### 1.14 调度口剩余（:7135-7641）

- :7135-7174 keys 60525-60528/61029-61032 → `RunFixedGemvWide<32,13..16>` / `<64,5..8>`；:7176-7237 keys 50520/51028/50514-50519/51026-51027/5032/5064 → `RunFixedGemv<32/64, n>`——**AIV 族 key 直接编码 (D, worker/列数) 模板参数**。
- :7239-7253 keys 4002-4004 → `RunTinyScalar<2/3/4>`。
- :7255-7261 key 30：`if (GetBlockIdx() != 0U) return;` **先于一切**——只有 0 号块跑单输出。
- :7263-7310 keys 16/17：lean 槽解码（`leanIdx = GetBlockIdx() & 7U`，槽距 512B）→ `TinyLean<true>`/`TinyLean64<true>`；闲核 `GetBlockIdx() >= lt.usedCoreNum` 早退。
- :7311-7340 keys 18/19 → `RunCompactWorkers<2/4, true>`；12-15 → `<1..4>`（无切片）。
- :7341-7346 注释原话（v124）："the AIV branches read only the eight scalars they use straight from the tiling buffer... The cube branches below still need the complete TCubeTiling, so the wholesale copy only happens after the AIV keys have returned. Task types are set explicitly: auto inference produced mix_aic for the workspace-free Vector branch in the v38 competition runtime log"——**AIV key 全部排在整包拷贝之前，且 KERNEL_TASK_TYPE 必须显式写**。
- :7347-7394 keys 8/7：同款 lean 槽解码 + `TinyLean64<>`/`TinyLean<>`。
- :7395-7426 key 1：lean 槽 + comb89 注释 "exit before any further tiling reads and before TPipe construction, UB queues or events"（:7404-7405）；`k<=64` → `KernelSwiGluVectorShort` 否则 `KernelSwiGluVector`。
- :7427-7456 key 3：`totalOutputs==1` → `RunSingletonSwiGlu`；注释 :7441-7442 "D1 reads only the split fields plus vecChunkElements; the feature dimensions m/n/k are never read by this key"；`blocksPerCore+extra<=2` → D1Raw（无 TPipe）否则 D1+TPipe。
- :7458-7459 注释 "Keep all pure-Vector early returns ahead of key9. Its specialized entry avoids the generic Cube state/tiling copies and tile div/mod."
- :7460-7491 key 32：d 特化分派 65/96/128/177/192/256 → `RunPackedGemv<d, 16或32>`；兜底 `d%16==0 ? <0,32> : <0,16>`。
- :7493-7552 keys 189/190/43/52/35/31/9/65 → 十类中的八个 MIX 类；key 9 有 `GetBlockIdx() >= 3U` 早退（:7537）。
- :7553-7569 v-lean 注释原话："The wholesale struct copy serialized dozens of GM word loads per core across every block (measured 4.7us of the case5 wall on the 24-block grid), while this path actually reads just nine scalars"——**DirectCv 族整包拷贝推迟到所有早退 key 之后**，只拷 9 个标量（:7558-7569）。
- :7570-7623 keys 66/67/68/40/185/4/5 → `KernelSwiGluDirectCv<half, ...>` 各模板组合。
- :7626-7641 `SwiGluWorkspaceEntry`：注释 "Pure Vector routes use no system workspace"；`#define SetSysWorkspaceForce SwiGluWorkspaceEntry` **宏替换**——workspace 强制初始化只对 15 个 Cube key 生效（:7633-7636），纯 Vector key 零开销。

### 1.15 共享骨架与差异维度（本文重点结论）

**八个 MIX 类（TinyDirect/TinyWide/TileWideOne/MidGridFullK/SmallRows/BigRowOneWave/ResourceFullKSeq/ResourceFullKConcat）共享四件套**：
1. **Init 同构**（:4588-4620 vs :4841-4880 vs :5122-5161 vs :5403-5442 vs :5660-5699 vs :5925-5959 vs :6214-6253 vs :6559-6599）：td→(tm,tn)→nb 除法→(first,col)→mUse/nUse 钳位→workspacePitch_=Align16(tn)→planeElements_ 对齐公式→AIC/AIV 条件绑定→zBase_。差异只有 3 处：TinyDirect 无 N 列拆分且写死 3 块；BigRowOneWave 有 core/=2 与 totalTiles_；Seq/Concat 的 offset*2 交错。
2. **AIC 引擎共享同一骨架**：三面板 Nd2Nz（srcDValue=k / dstNzC0Stride=对齐行宽）→ MTE2 旗分段 → LoadData2D → Mmad(unitFlag 链) → Fixpipe(F322F16, dstStride=workspacePitch_) → CrossCoreSetFlag(branch)。与 22 号 branch 引擎同源。
3. **FinishTinyRaw 同构**（八份拷贝 ~130 行）：固定 UB 布局 + static_assert → bias DMA → contiguous 判断 → 一条 Cast 覆盖 b1+b2 → stage 释放 → repeat Add bias → Counter 模式四连 SiLU → 等 plane1 → Mul → 写回。
4. **workspace 两平面布局两套**：远距版（Seq/TinyWide 等，z2 = z1 + planeElements_，planeElements_ = blockDim*tm*pitch 对齐）与交错版（Concat/BigRowOneWave，offset*2，z2 紧跟 z1）。

**各自变的维度**：

| 类 | 变的维度 |
|---|---|
| TinyDirect | 网格（只有 M 分块，N 全宽）+ W2 DMA 延迟入队 + pack 索引向量化 |
| TinyWide / TileWideOne | K 切分（BK=128 双缓冲）+ tile 宽度（E 档位 4096→8192） |
| MidGridFullK | K 不切（全 K 单发 Mmad）+ W2 L0B 装载与 Fixpipe 重叠 |
| SmallRows | N 维度合并（W1\|W2 并排，mp.n=2*na 一发算两平面）+ Fixpipe ndNum=2 拆平面 |
| BigRowOneWave | 任务编排（一波打包、AIV 子核分行、bias 列缓存、FIX_M 累加器守护） |
| ResourceFullKSeq | 资源（B2/CO1 单块顺序复用，branch 间 M_MTE1 握手） |
| ResourceFullKConcat | 资源+合并（单发 2*na Mmad，代价是 L0B/L0C 容量翻倍） |
| TinyLean / TinyLean64 | 纯 AIV 引擎的 UB 预算（13 个偏移常量整体放大） |

**与三台已读 Cube 引擎的关系**：RunBranchOverlapK 在 TinyWide/TileWideOne/ResourceFullKSeq（死代码）三处逐行复制 22 号 :785-882 的 branch 引擎；MidGridFullK::RunFullK 是它的"K 不切"退化版；SmallRows/Concat 的"合并平面 Mmad"是 bulk 引擎"一次算 W1+W2"思路在 N 维度的移植；FinishTinyRaw 是 15 号极小路径 epilogue 的 2D 化。

---

## 二、好在哪里

1. **一条 Cast 吃掉 b1+b2 + 中间死 lane**（:4071-4075、:4780-4786、:5054-5057）：利用 bias mask 只看前 N 条 lane、ob2_ 是 16 half 倍数保持 32B 对齐，两条 DMA + 两条 Cast 合成一条，且 CB2 直接从 CB1 偏移出来（:4152）零额外存储。
2. **bias 加法三档递进**（:4199-4248）：对齐直接 Add → 整行 repeat Add（一条指令广播全 rows）→ Gather 兜底；把"每个输出一次标量偏移填表 + S_V + 两条 Gather"的最贵路径压到只有非对齐尾巴才走。
3. **outPending_ 挂起事件模式**（:4252-4263、:4168-4169）：不维护完整队列，只用一个 bool + EVENT_ID4 一对旗表达"上一块 MTE3/V 还没走完"，下一块只在真的要复用 stage 时才等——无 TPipe 引擎里手写最小生命周期。
4. **W2 延迟入队**（:4664-4667、:4707）：W2 的 MTE2→MTE1 旗推迟到第二个 B2 装载前才等，plane0 提前一条 DMA 启动；代价只是多占一个旗号。
5. **Fixpipe ndNum=2 拆双平面**（:5785-5787、:6670-6672）：一发 Fixpipe 把 2*na 宽 L0C 写成两个 GM 平面，省一半 Fixpipe 次数；srcNdStride 以 1KB 为单位（`ma*na*4/1024`）这个口径容易踩，他们直接写表达式避免手算错。
6. **unitFlag 链消费替代 M_FIX 对**（:4965-4984、注释引 catlass copyL0CToGm case 29/56）：Mmad 中段 0b10/尾段 0b11，Fixpipe 靠 fp.unitFlag=3 直接吃最后一个 Mmad 的旗——少一对显式 set/wait；但 SmallRows/BigRowOneWave 在累加器复用场景仍保留显式 M_FIX/FIX_M（:5776-5777、:6053-6054），**该用手写的地方不省**。
7. **Counter 模式一次配置四连用**（:4795-4804、:5072-5081、:6163-6170）：SetMaskCount + COUNTER 掩码让 Muls/Exp/Adds/Div 四条指令共享同一 count 域，`MASK_PLACEHOLDER` 占位，收尾 SetMaskNorm+ResetMask——比每条指令传 repeatTimes 干净且少标量工作。
8. **bias 列缓存跨 tile**（:6102-6105、:6145-6148）：BigRowOneWave 一 tile 一核时同列 tile 连续调度，bias DMA+Cast 按 col 记忆跳过——M×N 网格里 N 方向相邻 tile 的 bias 完全相同。
9. **leanSlots 位压缩 + 闲核零读**（:4556-4579、头注释 :84-85）：一个 uint32 位域装 4 个字段（各 +1 编码），闲核只付一次 32 位读 + 一次比较；static_assert 锁 8B 对齐。
10. **调度口把所有 AIV 早退排在整包 tiling 拷贝之前**（:7341-7346、:7553-7569）：整包拷贝实测占 case5 墙钟 4.7µs/24 块——顺序本身就是优化。
11. **host/kernel UB 布局静态断言**（:4728-4729、:5003、:5284、:5541、:5806、:6089、:6440、:6691）：八份 FinishTinyRaw 每份都有 `static_assert(... == SWIGLU_TINY_RAW_UB_BYTES / 16U*E+3072U)`——拷贝八次但每次都把不变量重新锁一遍。
12. **workspace 入口宏替换**（:7626-7641）：`#define SetSysWorkspaceForce SwiGluWorkspaceEntry` 把"哪些 key 需要系统 workspace"收进一个函数，纯 Vector key 直接跳过 workspace 初始化。

## 三、不容易想到的

1. **MTE2 按序 ⇒ 旗可以合并**（:4662-4663）："Flag 0 covers W1 and X: MTE2 is in-order, so X completing implies W1"——同管道内的完成顺序保证可以把两个 DMA 合并到一个旗上，省一对 set/wait。
2. **单 K 单元时 branch1 跳过 A2 装载**（:4944-4946）：branch1 直接复用 branch0 装好的 A2 槽，理由是"both Mmads are ordered on the same M pipe"——M 管道按序执行本身就构成同步。
3. **小 tile 才补 PIPE_M barrier**（:4969-4970、:5769-5770）：`(m/16)*(n/16) < 10` 时 Mmad 后插 PipeBarrier<PIPE_M>——大 tile 靠 unitFlag 链自然排序，小 tile 指令间隔太短需要显式栅栏。阈值 10 是实测出来的经验值。
4. **Q24 倒数除法造行索引**（:4748-4765）：`reciprocal = ((1<<24)+cols-1)/cols`，Muls+ShiftRight(24) 得 floor(i/cols)；注释精确到适用域 "rows<=64, 17<=cols<=64"——**写死适用域**是这种 bit 技巧能安全存在的前提。
5. **CreateVecIndex 在 2201 上用 GetTPipePtr()**（:4750-4751）：标准 API 会踩 TPipe 指针，于是 8 标量种子 + 倍增 Adds 自造索引序列——API 有坑时的绕法。
6. **xh 早发 + W 按列缓存**（:6844-6860）：RunPackedGemv 里 x DMA 用独立旗早发，W/bias 搬运与 Cast 整体挂在 cachedCol 上——同一列的多个 task 共享 W 驻留。
7. **roundDot 半点边界保留**（:6815-6816、:6875-6879）：m*d>512 时 fp32→half→fp32 一次，注释 "Preserve the original Cube path's half-dot boundary"——AIV 换引擎也要**复刻 Cube 路的舍入历史**，否则逐位对不上。
8. **AIV 子核分行先 16 对齐再切**（:5989-5990）：`firstRows = ceil16(ceil(mUse/2))`——不是均分，是把对齐余量给子核 0，保证两半的 workspace 行起点都 16 对齐。
9. **workspace 交错布局**（:5958+5981、:6597-6598）：`workspaceOffset_ = tile*tm*pitch*2`、z2 紧跟 z1——与 Fixpipe ndNum=2 的 dstNdStride 恰好配套；远距版（SmallRows）则用 dstNdStride=planeElements_ 拉开。两种布局都能自洽，关键是别混。
10. **调度口的 key 编码即模板参数**（:7135-7253）：60525→`RunFixedGemvWide<32,13>`、50520→`RunFixedGemv<32,8>`——key 数字本身编码 (D, worker) 组合，host 端算好，kernel 端零分支直达特化实例。
11. **MIX_AIC_1_2 的 core 归一化**（:5933-5936）：AIV 的 GetBlockIdx 是 AIC 的两倍域，`core /= 2U` 统一后 ApplyTile 才能共用 tile 号——1_2 拓扑下所有"每核一 tile"逻辑的前提。
12. **out/indices 复用 stage 区**（:6088）：BigRowOneWave 把 out 偏移设回 0（与 stage 重叠），依据是 pack 恒 false、且 out 的首次写（:6186）在 stage 最后一次读（:6178）之后——**用生命周期分析换 UB 空间**。

## 四、容易想错的

1. **六份 pack=false 死代码**（:5020-5041、:5301-5322、:5558-5579、:5823-5843、:6108-6128、:6457-6477）：TinyWide/TileWideOne/MidGridFullK/SmallRows/BigRowOneWave/ResourceFullKSeq 的 FinishTinyRaw 里 `constexpr bool pack = false` 使索引构造整段（~21 行/份）成死代码，但**死代码必须与活代码一起维护**——TinyDirect 的 pack 段（:4746-4767，活的）若改算法，六份副本不会跟着改。
2. **BigRowOneWave 的 cachedCol_ 是死变量**（:5997）：声明 `cachedCol_ = 0xFFFFFFFFU` 后全类再未读写，真正生效的是 biasColumn_——复制改造时留下的残骸，能编译能跑但误导读者。
3. **ResourceFullKSeq 内嵌一份不走的 RunBranchOverlapK**（:6339-6426）：Process 只调 RunFullKBranches（:6256），BK 模板整段死代码——以为是分 K 路径就会错判该 key 的资源占用。
4. **srcNdStride 单位是 1KB 不是元素**（:5786、:6671）：`ma*na*sizeof(float)/1024U`——直接填字节数或元素数都会错位；且 ma*na*4 必须 1024 整除才安全，这里靠 host 保证。
5. **Gather 偏移是字节**（:4195-4196）：biasOffsets 填 `(col+i)*sizeof(float)` 而非元素序号；且填表是标量写、Gather 是向量读，S_V 握手不能省（:4242-4243）。
6. **kBK=64 与 RunBranchOverlapK<128U> 的双值**（:4891 vs :4883）：类里声明的 kBK=64U 常量在 TinyWide/TileWideOne 的实际调用中没用（模板实参 128U），只有注释里"64-wide fallback"提示历史——照常量名猜 BK 会错一半。
7. **TinyWide 与 TileWideOne 几乎逐行相同**（:4837-5116 vs :5118-5397）：差异只有 E 宏值（SWIGLU_TINY_RAW_ELEMENTS vs 8192）——找区别找半天；真正决定 tile 宽度的是 host 的 cvTaskN，不是类名。
8. **Fixpipe 写整条对齐行（na）而 nSize 只写 nUse**（:4693-4700 vs :5510-5511）：Fixpipe 的 fp.nSize=na（对齐宽）让平面成一整条流，pad 列由 AIV 的 compact index 剔除——nSize 写 nUse 会让 AIV 的 contiguous 读取读到脏 stride。
9. **Counter 模式后忘 SetMaskNorm**（:4803-4804、:5080-5081、:6171-6172）：四连指令结束后必须 SetMaskNorm+ResetMask，否则后续按 repeat 计数的指令（bias Add 等）拿到错误的掩码状态——这里每次都成对出现。
10. **key 30 忘写 blockIdx 过滤**（:7255-7258）：单输出路径 `if (GetBlockIdx() != 0U) return;` 必须在一切之前；key 3 的 totalOutputs==1 分支（:7437-7440）没有这个过滤但 RunSingletonSwiGlu 内部也无核号分支——**两个入口过滤策略不一致**，key 3 会多核重复写同一输出（依赖 host 只派 1 块）。
11. **调度口 KERNEL_TASK_TYPE 不能省**（:7345-7346）：v38 实测 auto inference 把无 workspace 的 Vector 分支推成 mix_aic——每条 key 的任务类型都得显式钉死，否则换 runtime 就翻车。
12. **wb 双平面布局不能混用**：Seq 的 Fixpipe 单平面 dstStride=workspacePitch_（:6330）配远距 planeElements_（:6234），Concat 的 ndNum=2 配交错 offset*2（:6597-6598）——把 Concat 的 Fixpipe 套到 Seq 的布局上（或反之），AIV 读 plane1 的位置就错了。

## 五、与我方对照

1. **我方没有"无 TPipe 的小形状 AIV 引擎"**：TinyLean 全程 `LocalTensor(VECCALC, off, size)` 直构 + 手挂三对事件（:4101-4119、:4115-4118），对比我方 06 号 v154 的所有路径都建 TPipe——小输出 case 我方在付队列的钱。可移植：固定偏移表 + static_assert 锁布局 + outPending_ 最小握手。
2. **bias 加法我方是单档**：我方所有路径都是"标量/Gather 逐元素加 bias"，没有 TinyLean 的三档递进（对齐 Add / 整行 repeat Add / Gather 兜底，:4199-4248）——N%8==0 的整行场景我方在白白跑 Gather。
3. **一条 Cast 吃 b1+b2**：我方 bias 搬运是两条 DMA 两条 Cast；对方一条 DMA 对（间隔死 lane）+ 一条 Cast（:4074-4075）——ob2_ 16-half 对齐的设计要提前进 Init。
4. **W1|W2 并排双平面 Mmad 我方没有**：SmallRows/Concat 用 mp.n=2*na 一发 Mmad 算两个平面 + Fixpipe ndNum=2 拆开（:5721-5788）——我方 Cube 路是 branch 串行两发；L0B/L0C 够的形状（nUse≤64）可以直接搬。
5. **Counter 掩码模式我方未用**：我方 SiLU 四连每条指令独立传参；对方 SetMaskCount 一次配置四条指令共享（:4795-4804）——适合我方 Finish 类 epilogue 的 contiguous 域。
6. **调度口分层我方缺**：对方的 AIV key 早退全部排在整包 tiling 拷贝之前（:7341-7346，实测 4.7µs）、闲核在 TPipe 构造前退出（comb89，:7404-7405）、SetSysWorkspaceForce 按 key 白名单（:7632-7640）；我方调度口是先整包拷再分派——三处顺序红利都可以直接抄。
7. **leanSlots 位压缩**：对方闲核一次 32 位读（:4556-4579）；我方闲核读整个 tiling 结构。位域 +1 编码 + static_assert 8B 对齐的打包法值得进我方 tiling 设计。
8. **反面教训同样有价值**：对方自己也背了六份 pack=false 死代码（每份 ~21 行）+ 一个死变量（cachedCol_，:5997）+ 一段整类死模板（:6339-6426）——我方若复刻 FinishTinyRaw 模式，应把 pack 索引段抽成 `if constexpr` 或独立函数，别复制八份。
9. **数字记录**：本文抄录的实测数字均出自注释原文——v38 runtime log 的 auto inference 误判（:7345-7346）、case5 墙钟 4.7µs/24 块（:7553-7556）、roundDot 门槛 m*d>512（:6816）。
