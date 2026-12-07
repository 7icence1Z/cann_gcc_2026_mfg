# 24 · ceprei Vector 族逐行：`KernelSwiGluVector`（2426–2970）+ `KernelSwiGluVectorShort`（2974–3731）+ `KernelSwiGluD1/D1Raw`（3733–3950）

> 本轮逐行读完 `swi_glu.cpp:2426-3950`（四个类全文），并读了 `tiling_key_swi_glu.h` 头部
> 126 版变更日志（key1/3/12-19 说明）与调度口 `:7380-7500`（确认类归属）。
> 调度归属（`:7417-7425`）：key1 且 **k≤64 → KernelSwiGluVectorShort**，key1 且 k>64 → KernelSwiGluVector；
> key3 且 **blocks≤2 → KernelSwiGluD1Raw**（`:7446-7449`），否则 KernelSwiGluD1（`:7450-7455`）。
> 变更日志与代码的一致性核对集中在本文末尾"四"之后的专表。

---

## 一、实现方式

### 1. KernelSwiGluVector（key1，k>64 分支，`:2426-2970`）

定位：**逐输出点积的向量引擎**。每核拿一段输出区间（`:2463-2475` 按 blocksPerCore/extraBlocks 切），
区间内按 `OUTPUTS_PER_BLOCK`（vecChunkElements 或 16，`:2463-2464`）分 batch；每个输出 = x 行 · W1 列、
x 行 · W2 列两次点积 + bias + SiLU + 门控乘。

UB 布局（Init，`:2442-2459`）：

```cpp
const uint32_t halfAligned  = (tiling_.k + 15U) / 16U * 16U;   // FP16 行距
const uint32_t floatAligned = (tiling_.k + 7U) / 8U * 8U;      // FP32 行距
pipe->InitBuffer(xQueue_, 1, halfAligned * sizeof(T));          // :2444
pipe->InitBuffer(weightQueue_, 1, 32U * halfAligned * sizeof(T));// :2445 W tile 16 行 × 2 平面
// Same disjoint FP32 regions and total UB; one pool descriptor rather
// than fifteen. The FP16 rounding buffer and all four queues stay separate.
pipe->InitBuffer(workFpBuf_, (fpTailOffset_ + 8192U + 80U + batchFloats) * sizeof(float)); // :2456
```

★ 不开 15 个小 buffer，而是**一块 FP32 大池 + 手算偏移切片**（`FpSlice(offset,len)`，`:2531-2535`）；
`fpBias2Offset_ = 34*floatAligned + biasAligned`（`:2451`），tail 区放 8K 归约暂存 + 各 16 宽的
z1/z2/bias1/bias2/t1/t2 小槽。

主循环（`:2483-2527`）分三种粒度：

- **单输出尾**（`:2487-2491`）：`fpOut.SetValue(0, ComputeOne(...))` 标量直填，不走 batch 机制；
- **k≤64 batch**（`:2494-2503`）：`PrefetchBatchBias` + `PackShortDots`（★ 注：调度口 `:7417`
  把 k≤64 全部送 VectorShort，此分支在 Vector 内是**死代码**，见"四"）；
- **k>64 batch**（`:2505`）：`PackLongDots`。

点积批处理（PackLongDots，`:2795-2854`）：要求 batch 同行且 col 16 对齐（`:2798`），否则回落
逐输出 `PackRoundedDots`（`:2799-2802`）。核心是 64 宽 K 分块：

```cpp
for (uint32_t kc = 0U; kc < tiling_.k; kc += 64U) {                     // :2828
    Mul(products, FpSlice(2U*floatPitch_,16U*floatPitch_)[offset+kc], xFp[kc], kl, count, mulParams); // :2830
    WholeReduceSum<float>(first ? z1 : t1, products, kl, count, 1, 1, rowStride);      // :2832
    ...                                                                  // W2 同构 :2834-2837
    if (!first) { Add(z1, z1, t1, count); Add(z2, z2, t2, count); }      // :2838-2841
}
```

`mulParams{1,1,1,rowStride,rowStride,0}`（`:2825-2826`）：src2 的 repStride=0 把 x **跨 repeat 广播**，
Mul 一次算 count×kl 个乘积，WholeReduceSum 直接在 FP32 域出 count 个和。bias 用
`DataCopy(bias1, cachedBias1[col], cp)` 从已缓存 FP32 bias 里**向量管道按位搬**（`:2850-2852`）。

收尾（FinishBatch，`:2870-2887`）：`Add(z1,bias1) / Add(z2,bias2)` 后直接
`swi_glu_detail::SiluGateCounter(output, z1, z2, count)`（`:2886`，定义在 `:54-`，Counter 模式一次
配 mask 罩 Muls/Exp/Adds/Div 整条 SiLU 链）。出口 `Cast(out, fpOut, CAST_NONE, batchCount)` +
`DataCopyPad`（`:2521-2525`）。

单输出 ComputeOne（`:2889-2933`）：完整标量往返路径——`AccumulateDotsTo`（ReduceSum 版，`:2646-2679`）
→ `RoundToHalf(z1/z2)`（`:2903-2904`）→ 标量读缓存 bias、`LoadCachedBias` + `Duplicate`（`:2905-2910`）
→ FP32 SiLU 四连（`:2918-2921`）→ V_S 握手后 `GetValue(0)` 返回（`:2930-2932`）。

### 2. KernelSwiGluVectorShort（key1，k≤64 主力，`:2974-3731`）

与 Vector 同源（v48 注释 `:2972-2973`："isolated lightweight short-Vector clone"），差异四点：

**(a) tiling 逐字段拷**（`:2983-2990`）：只拷 9 个字段进本地 64B 内的 `ShortParams`
（`:3705-3716`，`static_assert(sizeof(ShortParams) <= 64U)` `:3715`），不整包拷 `SwiGluAivTilingData`。
对应调度口 key1 从 `leanSlots`（每块 512B 槽，`:7399-7402`）直接 GM 读字段（`:7403-7415`）。

**(b) 固定偏移 UB 地图**（`:3158-3178`）：

```cpp
static constexpr uint32_t X_FP = 0U;      // :3158
static constexpr uint32_t WEIGHT1 = 512U; // :3160
static constexpr uint32_t WEIGHT2 = 4608U;// :3161
static constexpr uint32_t BIAS1 = 8704U;  // :3162
static constexpr uint32_t PRODUCTS = 9216U;//:3164
static constexpr uint32_t WORK_BYTES = 14272U; // :3172
static_assert(WORK_BYTES % 32U == 0U, "work allocation alignment"); // :3173
template <typename U, uint32_t OFFSET> ... Work() {
    static_assert(OFFSET % 32U == 0U, "work region alignment");     // :3176
}
```

**(c) 三条专属快路**：

- `gatherWeights_`（16<k<32 且 k%8≠0 且 m>1 且 totalOutputs>64，`:3000-3001`）：非 8 对齐的
  k∈(16,32) 用 **Gather 修整权重**——先标量造行 0 索引（`:3082-3085`，越界 lane 钳到 k-1）、
  S_V 握手、`Adds` 逐行加 `row*k*sizeof(float)` 生成 16 行索引（`:3088-3090`），
  `LoadWeightTile` 里 `Cast` 后 `Gather(dst, packed, index, 0, rows*floatPitch_)`（`:3497`）。
- `DirectTiny`（n∈[3,16)、2≤count≤32，门在 `:3062-3065`）：**一趟 queue 手递手搬
  [b1|b2|W1|W2|x-span] 五段**（`:3297-3309`），一次 Cast 全部转 FP32（`:3311-3334`），
  然后**手工伪造缓存不变量**再复用 stock 流水：

```cpp
cachedWeightStart_ = 0U;  cachedWCols_ = n;                       // :3341-3342
cachedXBase_ = static_cast<uint64_t>(firstRow) * k;               // :3343
xPreloaded_ = true;                                               // :3344
PackShortDots(first, count, true);                                // :3346
```

- `PrefetchFullWeights`（k≤64 且 n≤32 且 count≥n，`:3105-3107`）：comb105——count≥n 意味着
  本核 slice 至少绕一整行、必然摸遍全部 W 列，**一次预载 W1+W2 全对**（`:3212-3246`），
  之后 `CacheWeightTile` 的范围判断 `start ∈ [cachedWeightStart_, cachedWeightStart_+cachedWCols_)`
  （`:3527-3529`）全部命中，第二级 staging 消失。

**(d) batch 32 宽**（comb96/97，`:3094-3101`）：n<16 永远进不了 16 宽向量 bias 路（col+16>n），
改按 **32 输出一步**跑——"every key-1 core holds at most 32 outputs (blocks <= 32, cores <= 16),
so a 32-output step makes this exactly one batch per core"（`:3098-3100`）——每核整场只有一个 batch，
批间编排归零。`PrefetchBatchBias` 相应放行 count∈{16,32}（`:3255`）。

多行 X span 一发 DMA（comb90，`:3377-3394`）：span 行距 `ceil32(2k)=2*Align16(k)` 字节，
strided Cast 一次展开（`:3397-3404`）。队列容量按最坏 span 预算：
`xSpanMult = 31/k + 2`（`:3005-3006`，注释点明防 "(10,33) race"——行溢出撞进 weightQueue_）。

### 3. KernelSwiGluD1（key3 多块档，`:3733-3873`）

d=1 ⇒ 每个输出就是 `x[i]*w1+b1`、`x[i]*w2+b2` 两条一乘一加，无归约。纯流式：

```cpp
const uint32_t chunk = (vecChunkElements != 0 && vecChunkElements < CHUNK) ? vecChunkElements : CHUNK; // :3767
const bool deepPipe = blocks >= 8ULL;                                  // :3781
if (deepPipe) { 发第一块 DMA; LoadScalars(); }                          // :3782-3789
循环: deepPipe 则 DeQue 后立刻发下一块 DMA（:3795-3803）；短流水则单缓冲顺序（:3804-3812）
Cast(xFp, input, CAST_NONE, take);                                      // :3813
SetMaskCount(); SetVectorMask<float, COUNTER>(take);                    // :3821-3822
Muls z1/z2 → Adds bias → Muls(-1) → Exp → Adds(1) → Div → Mul           // :3825-3834（9 条 MASK_PLACEHOLDER）
SetMaskNorm(); ResetMask();                                             // :3835-3836
Cast 回 half → DataCopyPad                                              // :3837-3842
```

`CHUNK = 512U`（`:3864`，comb102："a 512-element chunk turns every >4096-output d=1 slice into
a single chunk per core"）。权重/偏置 4 个标量：Init 只存**地址**（`:3750-3753`），
`LoadScalars`（`:3846-3859`）现场建 `GlobalTensor` 后 `GetValue`——**直接 GM 读，无 DMA 往返**。

### 4. KernelSwiGluD1Raw（key3 ≤2 块档，`:3875-3950`）

**没有 TPipe**：`LocalTensor stage(TPosition::VECCALC, 0U, CHUNK)` 直接带偏移构造五块
（`:3902-3906`），全部裸管理，事件手挂：

```cpp
DataCopyPad(stage, x_[start+done], copy, pad);        // :3912
SetFlag<HardEvent::MTE2_V>(EVENT_ID0);                // :3913
if (done == 0U) { weight1 = w1_.GetValue(0); ... }    // :3914-3919 ← 4 个 GM 标量读藏进 DMA 飞行
WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);               // :3920
... 同 D1 的 Counter 链（:3922-3936）
Cast(result, x, ...);                                  // :3937
SetFlag<HardEvent::V_MTE3>(EVENT_ID1); WaitFlag(...);  // :3938-3939
DataCopyPad(out_[start+done], result, copy);           // :3940
PipeBarrier<PIPE_ALL>();  // "Complete both buffer users before the next iteration or kernel exit." :3942
```

---

## 二、好在哪里

| # | 手法 | 行号 | 说明 |
|---|---|---|---|
| 1 | **batch bias 早发晚用**（c116） | `:2552-2559`、`:2945-2947` | 独立 `batchBiasQueue_`：DMA 只 `EnQue` 不 DeQue，真正的 Cast 消费放在 PackShortDots 之后——"the DMA is consumed by ConsumeBatchBias after PackShortDots, so the transfer hides behind the X/weight work"。 |
| 2 | **向量 bias 路免 V→S 握手**（v126） | `:2509-2512` | `if (!vectorBias)` 才做 S_V 握手——bias 全程向量管道，标量从未写它，握手直接省掉。 |
| 3 | **8K 归约暂存复用为 16 行乘积瓦片** | `:2579-2581` | "Maximum footprint here is 16*64*4 = 4096 bytes; no UB growth"——products 与 reduceTmp 同槽，UB 零增长。 |
| 4 | **x 行缓存 + W 16 列瓦片缓存双级** | `:2604-2614`、`:2705-2739` | `cachedXBase_`/`cachedWeightStart_` 两成员缓存；W1+W2 两平面**一次 queue 手递手**（`:2719-2720`），DMA 与 Cast 都只过一遍队列。 |
| 5 | **dstRepStride 与 srcRepStride 单位不同** | `:2618-2619` | "WholeReduceSum dst alignment is 4B for float; dstRepStride=1 is measured in float elements, unlike srcRepStride (32B)"——同一条指令两个 stride 口径，注释钉死。 |
| 6 | **CAST_NONE vs CAST_ROUND 语义区分** | `:2518-2521` | "CAST_ROUND is round-half-away-from-zero on Ascend, while the NumPy/PyTorch float16 reference uses round-to-nearest-even. For float -> half, CAST_NONE selects RINT when precision is lost."——对齐 numpy 靠选对 RoundMode，不是靠修数。 |
| 7 | **手 SiLU 免库依赖**（v141） | `:2884-2886` | "hand-rolled SiLU (same arithmetic as the library: Muls(-1)->Exp->Adds(1)->Div); no library scratch or barriers"——配 Counter mask 一次罩 4 条。 |
| 8 | **批量路径砍 FP16 round-trip**（v153） | `:2873-2876` | "the fp16 round-trip before bias is redundant under the 1e-2 verify tolerance (deviation <= ~1e-4*scale); the cube path already gets this rounding for free from the Fixpipe. Saves 4 Casts and a barrier per batch"。 |
| 9 | **V 管道内 RAW 免 barrier**（c119） | `:2877-2881` | "V-pipe ops issue and consume in order, so the in-pipe RAW chain below needs no PipeBarrier"——只在出口留一条 PIPE_V（`:2515`）。 |
| 10 | **最窄 fence 替代 PIPE_ALL**（c106/c107） | `:2700`、`:3560-3564` | "narrowest fence; TQue reuse carries the reverse V->MTE2 event, PIPE_ALL drained unrelated pipes only"——PipeBarrier<PIPE_V> 就够，PIPE_ALL 只会把无关管道也串行化。 |
| 11 | **偏移越界的向量操作数一律走标量读** | `:2781-2789` | LoadCachedBias："Arbitrary col offsets are used ONLY by a scalar UB read. Passing cached[col] directly to a Vector Add/Cast would violate 32B alignment."—— GetValue 取值 + S_V 握手 + Duplicate 广播。 |
| 12 | **DirectTiny 一趟 staging + 伪造缓存态** | `:3297-3346` | 五段数据一个 queue pass 进 UB，然后手填 `cachedWeightStart_/cachedWCols_/cachedXBase_/xPreloaded_` 四个成员，让 stock 的 PackShortDots 无感知复用——**不写第二套点积流水**。 |
| 13 | **c123 分界实测** | `:3056-3061` | "n=2 shapes (c2/c4) regress ~+0.4 ... while the n>=3 core (c1) improves ~-0.35 (2.36 record vs 2.56-2.70 stock in matched windows)"——用对照窗口把 n=2 的损失剔除，3≤n<16 才开直通。 |
| 14 | **D1 标量读藏进 DMA 飞行**（v124） | `:3747-3753`、`:3784-3788` | "the four d=1 scalars are read inside Process, right after the first x DMA is issued, so their scalar GM latency hides behind the MTE2 flight instead of delaying the DMA start." |
| 15 | **D1Raw 双旗手挂 + PIPE_ALL 收尾** | `:3913-3920`、`:3938-3942` | MTE2_V 旗夹住 4 个标量读；V_MTE3 旗护写回；循环尾 PIPE_ALL 注释写明是"两个 buffer 的使用者都要等"——裸 buffer 没有队列事件，必须自己补全。 |

---

## 三、不容易想到的

1. **batch 切分三段判据写在循环里而不是 host**（`:2590-2602`）：`rows = min(count-slot, n-col,
   16-col%16)`——batch 可能跨行/跨 16 列瓦片，每次迭代按"到行尾/到瓦片尾"截断，**瓦片边界
   （16 列）优先于行边界**，这样 Mul 广播永远落在同一块缓存 W 瓦片上。
2. **k>64 的批化点积精度口径**（v180，`:2791-2794`）："Chunk sums are added in K order; each
   output still sums the same products (only the intra-chunk tree matches the old reduction)"——
   分块归约改变了加法树但**块间仍按 K 序累加**，这是"批化提速"与"逐位对齐旧行为"之间
   找的折中，且门槛（col 16 对齐 + 同行，`:2798`）不满足就整体回落逐输出路径，不硬凑。
3. **缓存命中的范围判断**（`:3527-3529`）：Short 版 CacheWeightTile 判
   `start >= cachedWeightStart_ && start < cachedWeightStart_ + cachedWCols_`——配合
   PrefetchFullWeights 的整 N 预载，`cachedWCols_=n` 让所有瓦片判断全命中。Vector 版只会判
   等号（`:2707`），**同一函数两代实现，范围判断是预载方案的前提**。
4. **多行 span 缓存作废规则**（comb90d，`:3384-3388`）："a cached span counts only for
   single-row batches. Two multi-row batches never share a first row, so forcing a reload
   costs nothing and removes stale-row reads (the (8,44) defect)"——**span>1 就强制重载**，
   理由是数学性的（多行 batch 首行必不同），缓存条件反过来写反而更便宜。
5. **队列容量按"最坏 span 溢出"预算**（`:3002-3006`）：`xSpanMult = 31/k + 2`——multi-row
   DMA 每行在 UB 里推进 `2*Align16(k)` 字节，按 count≤32 的最坏 span 算槽数，注释点名
   "(10,33) race"：行溢出会**撞进相邻 weightQueue_ 的槽**。
6. **Gather 修 16<k<32 的非对齐 k**（`:3000-3001`、`:3082-3097`）：索引表先标量造一行
   （越界 lane 钳 `col<k?col:k-1`），S_V 握手后用 `Adds` 逐行加偏移复制 16 行——**用向量加法
   造 2D 索引表**，每行步长 `k*sizeof(float)` 是字节偏移不是元素号（`:3084`、`:3089`）。
7. **D1 的 deepPipe 门**（`:3777-3781`）："Pipeline depth follows the work per core: a deep
   slice hides the next MTE2 behind this chunk's FP32 chain, a short slice keeps the original
   single-buffer sequence where the prefetch costs more than it hides"——双深队列只在
   blocks≥8 开；块数少时预取的排队成本大于它能藏的延迟，**宁要单缓冲**。
8. **LeanSlot 布局进调度口**（`:7399-7402`）：key1 的每个 block 用 `blockIdx & 7` 定位自己
   512B 的 `leanSlots` 槽、`__builtin_offsetof` 现算偏移，然后**先判 `blockIdx >= usedCoreNum`
   就退出**（comb89，`:7404-7408`："exit before any further tiling reads and before TPipe
   construction, UB queues or events"）——闲核连 TPipe 都不建。
9. **D1Raw 完全绕开 TPipe**（`:3902-3906`）：`LocalTensor(TPosition::VECCALC, offset, size)`
   直接构造——UB 不经 InitBuffer 分配，代价是 MTE2_V / V_MTE3 / PIPE_ALL 全部手挂
   （`:3913`、`:3938`、`:3942`）。只有 blocks≤2 的形状走它（`:7446`），省下的框架开销
   摊到只有一两块的场景才划算。

---

## 四、容易想错的

| 陷阱 | 正解 / 证据 |
|---|---|
| "batch bias 就地 scalar 循环拷进 UB 最简单" | v126 被证伪：逐元素 scalar UB copy 换成**每 bias 一发小 DMA + 向量 Cast**（`:2497-2499` 注释原文），且向量路连 V→S 握手都省（`:2508-2512`） |
| "k>64 也能套 16 宽 WholeReduceSum 一把梭" | 不行：k>64 时 dst rep 内装不下，需 64 分块 + 块间 `Add`（`:2828-2841`），且 col 必须先 16 对齐、batch 必须同行（`:2798`），否则逐输出回落 |
| "cached[col] 直接传给向量 Add 更快" | 32B 对齐违例：任意 col 偏移只许标量 GetValue，向量操作数必须从 buffer 基址出发（`:2782-2784`、`:3632-3633`） |
| "DirectTiny 对所有窄 N 都赚" | n=2 实测 **+0.4 回归**（联合 DeQue 把 8 行 X span 卡在 W 后面，`:3057-3060`），门开在 3≤n<16（`:3062`） |
| "缓存 span 跨 batch 复用" | 多行 batch 首行必不同 ⇒ 强制重载零成本且消灭脏行读（(8,44) defect，`:3384-3388`） |
| "V 写完的数 S 直接 GetValue 就行" | 必须 V_S/S_V 成对握手（`:2745-2749`、`:2930-2931`）；但**V 管道内部**的 RAW 链不用 barrier（c119，`:2877-2881`）——两个口径别混 |
| "Counter mask 配一次就忘了还原" | `SetMaskNorm(); ResetMask();` 收尾（`:3835-3836`），否则污染后续普通向量指令 |
| "kernel 类里保留旧分支总没坏处" | Vector 的 k≤64 分支（`:2494-2503`）+ `PrefetchBatchBias/PackShortDots/ConsumeBatchBias`（`:2543-2637`）在调度口 `:7417` 把 k≤64 全送 Short 后**整体不可达**——死代码虽零运行开销，但维护时容易误判路径 |
| "d=1 形状 chunk 越小越散越好" | comb102 反例：512 才让 >4096 输出的 slice 单块化（`:3862-3864`）；小 chunk 只该在小总量时用（vecChunkElements 运行时档，`:3767-3768`） |

### 变更日志（tiling_key_swi_glu.h）vs 代码核对表

| 日志说法 | 代码证据 | 结论 |
|---|---|---|
| key1 v124 "no more whole-struct tiling copy on this path" | Short 逐字段拷 `:2983-2990` ✅；但 Vector 仍 `tiling_ = tiling` 整包拷 `:2434` ❌ | **只对 k≤64 半边成立**；k>64 半边没做。日志写"this path"太笼统 |
| key1 v122 "FP16 boundary repair pass removed from the rounding hand-off" | `RoundToHalf` 的 65520/NaN 修复分支**仍在**（`:2754-2763`），且单输出路径 `:2903-2904` 仍在调用 | **与代码不符**：修复 pass 没删，删掉的是批量路径整段 round-trip（v153，`:2873-2876`）。日志把 v153 的删除说成了 v122 的"修复删除" |
| key1 v126 "batch bias (<=16 columns, rows aligned)" | 判据是 `n%16==0`（`:2545`）+ **col 8 对齐**（`:2549`）；Short 版还放行 32 宽 batch（`:3255` comb97） | **措辞不准**："rows aligned" 应为列对齐；"<=16 columns" 被 Short 的 32 宽突破 |
| key3 v121 "weight/bias scalars read directly from GM (no DMA round trips)" | `LoadScalars` 现场建 GlobalTensor + GetValue（`:3846-3859`）；D1Raw 直接 `w1_.GetValue(0)`（`:3915-3918`） | ✅ 一致 |
| key3 v124 "four scalar GM reads issued while the first x DMA is in flight" | deepPipe：先 DMA（`:3784-3787`）再 LoadScalars（`:3788`）；短流水：DMA（`:3806`）→ LoadScalars（`:3809`） | ✅ 一致 |
| key3 v124 "dead param queue / V-S events were dropped" | D1 类**没有任何事件成员**（`:3866-3872`） | ✅ 一致 |
| key3 113d "runtime chunk (<=256) driven by vecChunkElements" | `CHUNK = 512U`（`:3864`），运行时 chunk 上限 512（`:3767-3768`），`:3764` 注释也写 "(<= CHUNK)" | **❌ 与代码不符**：日志的 ≤256 是旧值，comb102 已把上界抬到 512，日志没跟上 |
| key 12-15 "keys carry the worker count, so idle blocks read no metadata" | 本轮范围外（12-19 的类不在 2426-3950），但 key1 的 leanSlots+comb89（`:7399-7408`）是同一思想 | 范围外，未核 |

---

## 五、与我方的对照

1. **我方 tiny/小输出路径是"一套流水走天下"**：2 条 InitBuffer + 队列 + 事件，所有形状同一套
   编排（见 06 号文档 v154 与 15 号文档对照）。ceprei 在同一个 key1 里养了 **两个类 + 三条快路**
   （DirectTiny / PrefetchFullWeights / 向量 bias 预取），每条都有实测分界（c123 的 ±0.4/±0.35、
   comb97 的"每核恰一 batch"）。差距不在单条指令，在**"为每个形状族单开一条已证流水"的习惯**。
2. **点积的组织方式**：我方 k>64 的小 case 多半还是逐输出 Cast+Mul+ReduceSum；ceprei 用
   "x 广播 Mul + WholeReduceSum 直出 FP32"把 count 个输出压进一套 repeat（`:2616-2625`），
   8K 暂存复用零 UB 增长（`:2579-2581`）。可迁移点：**点积批化优先于省 Cast**。
3. **同步粒度**：我方惯用 PIPE_ALL 兜底；ceprei 的 c106/c107 把 fence 收窄到 PIPE_V 并写明
   理由（TQue 复用自带反向事件，`:2700`、`:3560-3564`），V 管道内 RAW 干脆不挂（c119）。
   我方排查"莫名变慢"时先查有没有滥发 PIPE_ALL。
4. **精度策略**：ceprei 把"逐位对齐"和"容差对齐"分开管——单输出路径保留显式 RoundToHalf
   （含边界修复），批量路径在 1e-2 容差下砍掉 round-trip（v153）；对 numpy 语义靠
   CAST_NONE=RINT 而不是修数（`:2518-2521`）。我方如果还在用 CAST_ROUND 对齐 fp16 参考，
   先换 RoundMode 再谈修数。
5. **D1Raw 的极简主义**（`:3902-3942`）：形状小到只有 1-2 块时，连 TPipe/队列都不要，
   裸 LocalTensor + 手挂三个事件。我方的极小路径（15 号已对照过 AIC 版）在 AIV 侧仍背着
   完整队列框架——"框架开销与形状大小成反比"这条值得学。
6. **反面教训同样值钱**：Vector 类里养着一整段不可达的 k≤64 快路（`:2494-2503`）、
   Short 类的 DirectTiny 在 n=2 上实测回归被门禁挡掉（`:3062`）、日志 ≤256 与代码 CHUNK=512
   脱节（`:3864`）——**快路要配实测门禁 + 日志要跟代码走**，否则演进痕迹会骗后来人。
