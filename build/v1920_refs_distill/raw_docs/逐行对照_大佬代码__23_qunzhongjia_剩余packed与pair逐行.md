# 23 · qunzhongjia · 剩余 packed 引擎与 PairCubeCommon 逐行

> 读的文件（全文）：
> `op_kernel/packed_multi_block_gemv_impl_1.h`(422 行) · `op_kernel/pair_cube_common.h`(364 行) ·
> `op_kernel/packed_sub_block_gemv_impl_1.h` 的 150–438 行（前 150 行见 11 号文档）。
>
> 避免重复说明：`kernel_swi_glu.h`/dispatch/`aligned_col_gemv.h`/`pipelined_cube_impl_1`/
> `packed_sub_block` 前 150 行 已在 02、11 号；`double_buffered` 160-264 已有文档。
> 本文行号均指上述三个头文件自身行号。
> **诚实声明：这三个文件注释里没有任何 µs/% 实测数据**，可引用的"数字"全部是结构常量
> （repeat 数、字节数、偏移量），已逐条抄原文并标行号。
>
> 关键背景（02 号 §1-2）：52 条 PATH 按编译期 `TILING_KEY_VAR` 切分。本文三个文件是
> route 43/44/46/48/49/50（向量 GEMV 家族）与 route 45/47/51（cube 家族）的公共实现层，
> 且**每个 tiling key 各编译一份**——同一函数名在文件里出现 2~4 份 `#if` 变体是常态。

---

## 一、实现方式

### 1.1 文件怎么组织：一份函数名，多份预处理变体

- `packed_multi_block_gemv_impl_1.h:18`：`#if (defined(TILING_KEY_VAR) && TILING_KEY_VAR == 11265UL)`
  开出 30 个模板参数的 `RunSharedStage0`（A0..A29，:20-29）；
  `:68-69` 用 `#if !(key==11265 || key==12033)` 开出 27 参数的第二份（:70-117）。
- `LoadAndComputeTile` 更极端：`#if key==11265` 一份 40 参数声明（:123-135），
  `#if !(key==11265)` 一份 42 参数声明（:136-150），两个声明**共享同一个函数体**（:151-182）。
- `RunSharedStage2` 有三份声明（11265 / 非这两组 / 12801+13057，:249-279），函数体 :280-312 内
  再嵌套 `#if` 挑 UB 布局（:281-292）。
- 所有阶段函数都带 `__attribute__((always_inline))`（:24、:74、:129、:144、:193、:205 等），
  且函数名带 hash 后缀风格（`SharedSynccc9d9b6d` :180、`SharedPrimitive9aae833572` :414）。

### 1.2 多块 GEMV（route 43/46/48/49/50 家族）的一条流水

以 key=11265 的 `RunSharedStage0`（:31-66）为例，逐段：

```cpp
constexpr uint64_t mask = 0;                                   // :31 mask=0 ⇒ 用预设 counter/全宽
Duplicate<float, false>(bothP[10912], 0.0f, mask, 6U, 1, 8);   // :32 清零累加器尾部
Duplicate<T, false>(ones, static_cast<T>(1), mask, 2U, 1, 8);  // :33 预置 ones（门控要用）
WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);                        // :34 等 W/x 到
Gather(hw1, rawW1, offsets, 0, 1280);                          // :35 用偏移表重排 W1
Gather(hw2, rawW2, offsets, 0, 1280);                          // :36 同表重排 W2
Gather(hxAll, rawX, offsets[1280], 0, 544);                    // :37 同表第 1280 段重排 x
SetVectorMask<uint64_t, MaskMode::NORMAL>(~0ULL, ~0ULL);       // :38
Cast<float, T, false>(allF, allHalf, RoundMode::CAST_NONE, mask, 49U, UnaryRepeatParams{1, 1, 8, 4});  // :39
const BinaryRepeatParams rp{1, 1, 1, 8, 0, 8};                 // :40 src0RepStride=0 ⇒ fx 广播
```

- **:39 一条 Cast 扫整个打包区**：`49U` 个 repeat、`UnaryRepeatParams{1,1,8,4}` 的
  srcRepStride=4（half 4 block→float 8 block，源每 repeat 前进 4 块正好是 half 密度），
  把 allHalf（3136 元素，:221）一次转成 allF——W、x、bias 混在一起转，不逐 tensor 单独 Cast。
  非 11265 版分成两刀：`:82`（20U）+ `:93-94`（`allF[1280]`，20U），中间夹着 W2 的
  `WaitFlag(MTE2_V, EVENT_ID2)`（:91）与 `Gather(hw2...)`（:92）——**转一半、等另一半、再转另一半**。
- **乘加**：`:43-46` `#pragma unroll` 逐行 `Mul<float>(bothP[i*W], fx[i*64U], fw1, mask, 17U, rp)`
  ——17 个 repeat × 64 = 1088 元素；`rp{1,1,1,8,0,8}` 的 src0RepStride=0 让 fx 对 17 个 repeat 广播。
  g/u 两次投影：`:45` 写 `bothP[5632U + i * W]`（5632 = 8 行 × 704 偏移区）。
- **三级归约**：`:47-49`
  `BlockReduceSum(blkP, bothP, 176U)` → `PairReduceSum(pairP, blkP, 22U)` →
  `PairReduceSum(ag, pairP, 11U)`——176 块部分和压到 22、再压到 11。
- **余数段单独走**：`:50-52` `lastG/lastU` 用 `fw1Last/fw2Last`（192 元素 = 3 repeat，:362-364）
  与主段 1088 元素分治，`Add(ag, ag, lastG, mask, 6U, br8)` 汇合。对应 d 的 17×64+3×64=1280 布局。
- **bias 迟到**：`:54` `WaitFlag(MTE2_V, EVENT_ID1)` 才等第二路 DMA，`:55-56`
  `Gather(hb1, rawB1, offsets[1824], 0, 176)`——偏移表第 1824 段（1280+544）。
- **门控**：`:58` `Add(g, g, hb1, ...)` 加 bias；`:60-65` 五连
  `Muls/Exp/Adds/Div(sig, ones, sig)/Mul(out, g, sig)/Mul(out, out, u)`——
  **3-Mul 形态**（用 ones 除，保住 g）。
  非 11265 版 `:115-116` 换成 `Div(sig, g, sig)/Mul(out, sig, u)`——**2-Mul 形态**（消耗 g）。
  两个 key 两种形态并存，与 02 号 §5 的 `FastGate` 双形态完全同源。

### 1.3 Gather 偏移表的两种来源：host 预计算 vs 片上现造

**来源 A（host 预计算，塞进 tiling）**：
- `packed_multi_block_gemv_impl_1.h:224-225`（key=11265）：
  ```cpp
  GlobalTensor<uint32_t> indexGm;
  indexGm.SetGlobalBuffer((__gm__ uint32_t*)(tiling + offsetof(SwiGluTilingData, gatherOffsetsB)), 2000);
  ```
- `:154` `DataCopy(offsets, indexGm, 2000)` 一次搬 2000 个 uint32 进 UB（偏移表落点 VECIN 83968，:213）。
- `packed_sub_block_gemv_impl_1.h:234-235`（key=12033）同构：
  `offsetof(SwiGluTilingData, gatherOffsetsA)`，496 个；`:245 DataCopy(offsets, indexGm, 496)`。
- 偏移表**分段复用**：同一张表，`:35/:36` 用 `[0,1280)` 段重排 W，`:37` 用 `[1280,)` 段重排 x，
  `:55-56` 用 `[1824,)` 段取 bias；sub-block 侧 `:199` 用 `offsets[256]` 取 x、`:256` 用
  `offsets[448]` 做输出压缩。

**来源 B（片上向量指令现造，key=12801/13057）**：
- `packed_sub_block_gemv_impl_1.h:362-386`（`SharedStage1a9cd481b9`）：
  ```cpp
  SetFlag<HardEvent::S_V>(EVENT_ID0);                       // :365 标量→向量 同步
  Duplicate<float, false>(bothP, 0.0f, mask, 24U, 1, 8);    // :366 顺手清累加器
  Duplicate<int32_t, false>(offsetsI[16], 338, mask, 3U, 1, 8);   // :367 bias 段基址
  Duplicate<int32_t, false>(offsetsI[256], 78, mask, 3U, 1, 8);   // :368 x 段基址
  ...
  WaitFlag<HardEvent::S_V>(EVENT_ID0);                      // :371
  Adds<int32_t, false>(offsetsI[16], offsetsI[0], 26, mask, 1U, urI);   // :374
  ...
  SetVectorMask<int32_t, MaskMode::NORMAL>(0, 0x1FFF1FFFULL);           // :378 两个 13-bit 组一次算
  Adds<int32_t, false>(offsetsI[32], offsetsI[0], 52, mask, 1U, urI);   // :379
  SetVectorMask<int32_t, MaskMode::NORMAL>(0, 0x1FFF1FFF1FFF1FFFULL);   // :381 四组一次算
  ```
  用 **mask 打包多个 13-bit 组**（0x1FFF / 0x1FFF1FFF / 0x1FFF1FFF1FFF1FFF，:373/:378/:381）
  让一条 `Adds` 同时算多组偏移，10 条 Adds + 4 条 Duplicate 造出整张表。
- `RunStage058d2452`（:394-412）是混合打法：**不规则部分用标量 SetValue**——
  `:400-401` `valA = ((c4 + 2U) << 32) | c4;` **一个 uint64 打包两个 32-bit 偏移**，
  `:402-405` 一次 SetValue 写两个表项（[k] 与 [224+k]）；`:407-410` 补 4 个特殊表项；
  然后 `:411` 调向量版造梯子。**规则段走向量、不规则段走标量、相邻两项打包进一个字**。

### 1.4 输出压缩：Gather / vreducev2 把 padding 挤掉

- key=12033：`packed_sub_block_gemv_impl_1.h:256`
  `Gather(packedOut, out, offsets[448], 0, Rows * D);`——**用偏移表把 16 元素行里活的 13 个元素
  挑出来压进 packedOut**，这是"输出侧 Gather"。
- key=12801/13057：`:307-308` 先 `SetVectorMask(0, (1ULL << (Rows * D)) - 1ULL)` 精确 mask，
  再同样的 Gather。
- 非 12801/13057 的兜底分支直接下到硬件 intrinsic：`:311-315`
  ```cpp
  // Pack the13 live half elements of each16-element output row.
  // Counter-mode repeat gathering removes the output index table entirely.
  SetVectorMask<uint64_t, MaskMode::NORMAL>(~0ULL, ~0ULL);
  vreducev2((__ubuf__ uint16_t*)packedOut.GetPhyAddr(), (__ubuf__ uint16_t*)out.GetPhyAddr(),
            (__ubuf__ uint16_t*)offsets[448].GetPhyAddr(), Rows, 1, 0, 1, 0);
  ```
  **注释原文抄录**（:311-312）：counter 模式的 repeat gather "把输出索引表整个省掉"。
  这是全库唯一一处绕过高层 API 的裸 intrinsic。
- 三种形态按 key 三选一，语义相同、成本不同。

### 1.5 tile 骨架与 UB 落址

- `LoadAndComputeTile`（multi-block :151-182）：`:152` 搬 x → `:154/:156-157` 按 key 搬
  offsets 或 W1（**注意 :156 先 `SetFlag<MTE2_V>(EVENT_ID3)` 再 `:157 DataCopyPad(rawW1)`，
  flag 发在搬运前**）→ `:159` SetFlag EVENT_ID0 → 按 key 进 Stage1/Stage0 →
  `:180-181` `::SharedSynccc9d9b6d<HardEvent::V_MTE3>()` + `DataCopyPad(gy[row * D], out, xcFlat)`。
- UB 布局全部手写绝对偏移（无 InitBuffer）：
  - multi-block 非 12033 `RunTile`（:354-367）：hw1(0,1280)/hw2(2560,1280)/hxAll(5120,544)/
    rawB1(6272,K)/rawB2(6368,K)/hb1(6464,384)/hb2(6816,192)/fw1(FB,1088)/fw1Last(FB+4352,192)/
    fw2(FB+5120,1088)/fw2Last(FB+9472,192)/fxLast(FB+10240,224)/fx(FB+11136, Rows*64)/
    bothP(PB,11264)；`RunSharedStage2` 内（:287-296）pairP(PRB,704)/ag(AB,384)/lastG(LB,384)/
    lastU(LB+704,192)/g(GB,384)/u(GB+352,256)/sig(GB+768,256)/ones(GB+1280,256)/
    out(VECOUT, GB+1792,256)；rawW1/rawW2/rawX 在 VECIN 79104/81312/83520（:300-302）。
  - sub-block `RunTile`（:338-342）：hw1(0,W)/hw2(2W,W)/hb1(HB,K)/hb2(HB+2K,K)/
    sig(GB+4*Rows*K, Rows*K)。
- DMA 参数写死字节：multi-block `:228-232` `wc{1,2178}`（pad 15）、`bc{1,66}`、`xcFlat{1,330}`
  （pad 11）；sub-block `:236-241` `wc{1,338}`（pad 7）、`bc{1,26}`、`xcFlat{1,78}`
  （pad 9）、`bp0{true,0,3,0}`。
- 每个 stage 入口统一复位：`SetAtomicNone(); SetMaskNorm();
  SetVectorMask<uint64_t, NORMAL>(~0ULL, ~0ULL);`（multi-block :297-299；sub-block :227-229、:288-290）。
- `Run` 入口（multi-block :401-422）：`:406` `row = GetBlockIdx() * Rows`；
  `:414` `::SharedPrimitive9aae833572<T>(b1, b2, ...)` 一次挂好全部 GlobalTensor；`:415-421` 按 key 分派。

### 1.6 sub-block 的核心守卫与 12033 专用 stage

- `:169-172`：
  ```cpp
  const uint32_t blk = GetBlockIdx();
  if (blk >= 7U) {
      return;
  }
  ```
  **超出 7 个的核直接退出**——这个 case 只有 7 行活干，多核早退防越界。
- 12033 的 `RunStagef8bae1b0`（:186-214）把 11 号文档里那些"参数传入"的 tensor 改成
  **stage 函数内部直接落址**（:190-194 `acc(VECCALC,AB,96)` / `bothBias(VECIN,HB,32)` /
  `gu(VECCALC,GB,96)` / `bothHalfW(VECIN,0,512)` / `halfExpandedX(VECCALC,9984,192)`），
  `:195` `Duplicate(bothP, 0.0f, 24U)` 又是"等数据前先清零"，`:196` 才 WaitFlag。
- `:201` `Add(gu, gu, bothBias, mask, 3, BinaryRepeatParams{1, 1, 1, 2, 2, 0})`——bias 广播
  （src1RepStride=0），与 11 号 §5 同款。
- `:203-207` 五个 stride 参数**起了名字**：`compactG{1,1,1,2}` / `contiguous{1,1,1,1}` /
  `onesBroadcast{1,1,1,1,0,1}` / `gateProduct{1,1,1,1,2,1}` / `upProduct{1,1,1,1,1,2}`，
  然后 `:208-213` 用它们串五连。11 号读到的通用版（`:63-73`）是匿名字面量，这里升级成命名版。
- 兜底版 `SharedStaged379073a67`（:421-435）同链但 `:433` 是
  `Div(sig, gu, sig, mask, 3, gateProduct)` + `:434` `Mul(out, sig, gu[16], ...)`——
  **2-Mul 形态**；12033 版 `:211-213` 是 `Div(sig, ones, sig)` + 两次 Mul——**3-Mul 形态**。
  （`gu[16]` 的隔块取 u、blkStride 语义见 11 号 §5。）

---

## 二、好在哪里

1. **偏移表一段多用的极致压缩**（multi-block :35-37、:55-56）：
   一张 2000 元素的表（:154、:225），`[0,1280)` 排 W、`[1280,)` 排 x、`[1824,)` 排 bias；
   sub-block 侧一张 496 的表（:245）同时服务 W 重排（:197-198）、x 重排（:199）、
   输出压缩（:256 用 `[448]`）。**一次 DMA 搬表，四处 Gather 复用**。
2. **一条 Cast 扫全打包区**（multi-block :39 `49U` repeats；非 11265 版 :82 + :93-94 两刀各 20U）：
   W/x/bias 混在一个 3136 元素区（:221-222）里统一 half→float，
   srcRepStride=4 正好吃掉 half 密度。对照逐 tensor 多次 Cast，指令数按 1/3 计。
3. **等待窗口全部填活**：
   - multi-block 11265 `:32-33` 在 `:34 WaitFlag(MTE2_V)` **之前**清 bothP 尾部 + 预置 ones；
   - 非 11265 版 `:165` `Duplicate(bothP[5280], 0.0f, 6U)` 也在 Stage0 之前；
   - sub-block `:195`（12033）与 `:366`（12801/13057）同为"先清 24 个 repeat 再等 MTE2_V"。
   DMA 等待期被重复利用做累加器清零和常量预置，白赚不亏。
4. **MTE2 事件按数据到达次序细拆**：EVENT_ID0（W+x，:34/:196/:246）、EVENT_ID1（bias，
   :54/:249）、EVENT_ID2（W2 第二波，:91）、EVENT_ID3（:156）。每路数据一到就能放行对应计算，
   不用一条大旗等全部。
5. **输出压缩三形态按 key 择优**（:256 / :307-308 / :314-315）：能省索引表就用
   vreducev2 counter 模式（注释原文见 1.4 节），不能就 Gather+精 mask。
6. **门控双形态随 key 切换**（multi-block :60-65 vs :112-116；sub-block :211-213 vs :430-434）：
   `Div(sig,ones,sig)+Mul+Mul` 保 g，`Div(sig,g,sig)+Mul` 省一条 Mul——
   同一个库内**成对出现**，说明是按每 key 的寄存器/后续使用情况人工定的，不是随手写。
7. **cube 侧（pair_cube_common.h）双缓冲槽号 = `I % 2U` 奇偶旋转**：
   `:192-194` `firstOff/secondOff/nextB1Off` 全是 `(I % 2U == 1U) ? ... : ...` 的 constexpr；
   `:225` `slot = I % 2U == 0U ? EVENT_ID0 : EVENT_ID1`。CO1/A2 槽位、事件号全部编译期定死，
   运行期零分支。
8. **B 的预取插在 Mmad 缝里**：`:206`（ComputeStage1c2e9f71 中段）与 `:274`（ComputeStage93def300
   中段）都是"两条 Mmad 之间调 `SharedStageab5685b342`"——L1→L0 的装载藏在 MMAD 流水后面。
9. **Fixpipe 一张参数搬 [g|u] 宽行**：`:325-329` `fix.nSize = 2U * N; fix.mSize = HM;
   fix.srcStride = HM;` 先搬 c0，`:330-331` `WaitFlag(M_FIX, EVENT_ID1)` 后
   `Fixpipe(dst[HM * 2U * N], c1, fix)` 搬 c1——g/u 连排的行主序出口（与 02 号 §7 同设计）。
10. **`offsetof(SwiGluTilingData, gatherOffsetsB/A)` 把 host 当"预处理器"用**（:225、sub-block :235）：
    host 端一次算好 gather 表写进 tiling 结构体，kernel 侧 `tiling + offsetof(...)` 直接取，
    不需要额外参数通道。
11. **超额核早退**（sub-block :170-172 `if (blk >= 7U) return;`）：核数大于行数时多余核
    0 成本退出，不做任何 UB 分配。

---

## 三、不容易想到的

1. **Gather 当"万能重排引擎"用三遍**：输入侧 W 去交错（multi-block :35-36）、
   中间侧 x 重排（:37、sub-block :199）、**输出侧压缩 padding**（sub-block :256）。
   大多数人只知道 Gather 查表取数，想不到它能当"输出压缩器"——把 16 元素行里的
   13 个活元素挑出来。
2. **vreducev2 counter 模式直接省掉索引表**（:314-315）：注释原文
   "Counter-mode repeat gathering removes the output index table entirely."（:312）。
   counter 模式下 repeat 计数本身就是索引，表都不用搬——这是从 intrinsic 层面 downcast
   才能拿到的能力，高层 API 没有入口。
3. **偏移表可以"现造"而且造得极便宜**（sub-block :362-386）：用 mask 打包多个 13-bit 组
   （0x1FFF1FFF，:378）让一条 `Adds` 出两组偏移、`0x1FFF1FFF1FFF1FFF`（:381）出四组；
   10 条向量加法造完整张表。反面教材是标量 for 循环逐项 SetValue——这里规则段全向量化了。
4. **相邻两个 32-bit 偏移打包进一个 uint64 写**（:400-405）：
   `valA = ((c4 + 2U) << 32) | c4;` 一条 `offsets64.SetValue(k, valA)` 同时落两个表项，
   循环只跑 6 次。标量路径也按"一个字两份数据"设计。
5. **MmadParams 由被调方填充、调用方复用**（pair_cube_common :301-303）：
   `ComputeStage436fda8a` 里 `MmadParams mad;` 默认构造，传引用给
   `ComputeStage1c2e9f71`（:302）由后者填 `mad.m/n/k/cmatrixInitVal`（:195-198），
   `:303` 的第 5 发 Mmad **直接用被调方填好的 mad**。省一次填参，但正确性依赖调用顺序。
6. **事件守卫的"不对称发布"**：cube 侧 `:200-202` `if constexpr (I > 0U)` 才等 FIX_M、
   `:228-230` `if constexpr (I < 2U)` 提前放 L0A、`:231-233` `if constexpr (I == 0U)`
   追等 EVENT_ID2、`:234-236` `if constexpr (I >= 2U)` 才等 FIX_M——
   **首拍/前几拍豁免等待**是流水灌满的关键（与 02 号 §6 的 `I >= 4U` 同一思想，这里阈值是 2）。
7. **同一个 buffer 的 uint32/int32 双视图**（multi-block :215-216、sub-block :294-295）：
   `offsets` 用 uint32 视图给 Gather，`offsetsI` 用 int32 视图给 `Adds` 算术——
   一块内存两个类型面具，不复制表。
8. **CO1 双份 c0/c1 用 `cSlot = DoubleC ? slot : EVENT_ID0` 降级**（:226）：
   CO1 没开双缓冲时事件也收敛到单事件，硬件资源与软件握手同步降级，不会出现"等一个
   永远不发的事件"。
9. **标量→向量事件 `S_V` 也会被认真发**（sub-block :365/:371）：偏移表先由标量 SetValue 写、
   再由向量 Adds 改，中间显式 `SetFlag/WaitFlag<HardEvent::S_V>`——标量写完才让向量管道读。
   大多数人根本不知道标量管道与 V 管道之间要挂这面旗。

---

## 四、容易想错的（反面）

1. **同一函数名的多份 `#if` 变体是"假重复"，改一份不改其余 = 其他 key 静默烂掉**。
   `RunSharedStage0` 在 multi-block 有 30 参（:25-29）与 27 参（:74-77）两份；
   `LoadAndComputeTile` 40/42 参两份（:129-150）。它们**只在各自 tiling key 下编译**，
   本地编译当前 case 通过不代表 11265 或 12801 路径还活着。
   02 号 §9 已提示"别当成冗余删掉"，这里补充：**改逻辑必须同步所有变体或重新生成**。
2. **2-Mul 门控形态会毁掉 g**（multi-block :115、sub-block :433）：
   `Div(sig, g, sig)` 之后 g 已被 sigmoid 倒数覆盖。11265/12033 版本刻意用
   `Div(sig, ones, sig)`（:63、:211）保住 g，说明作者踩过或预见过这个坑。
   若在 2-Mul 分支后面追加任何用 g 的逻辑，会静默拿到脏值。
3. **`if (blk >= 7U) return;` 隐含"host 必须恰好发 ≥7 核"**（sub-block :170）：
   blockDim=7 时正常；若 host 误发 3 核，第 4~7 行**没有任何报错地缺失**——
   输出静默不完整。守卫只防"核多"，不防"核少"。
4. **DMA 字节数全是魔数，换 d 就全错**（multi-block :228-230 `2178/66/330`；
   sub-block :236-238 `338/26/78`）：
   pad 数（15/11/7/9/3，:231-232、:239-241）与字节数一一咬合
   （如 2178B=1089 half +15 pad=1104，对应 rawW1 的 1104，:300）。
   改任何一个 d 值，这套数全部要重推，没有一处 `constexpr` 推导链保护。
5. **`SetFlag` 发在搬运之前**（multi-block :156-157）：`SetFlag<MTE2_V>(EVENT_ID3)` 先行、
   `DataCopyPad(rawW1)` 后行——把"发起 DMA"当"完成信号"发，正确性靠 MTE2 队列内
   同 flag 的时序约定，读者极易当成笔误"修"掉。
6. **`MmadParams` 跨函数引用填充**（:301-303）是脆弱契约：若把 `:302` 的调用挪到
   `:303` 之后，第 5 发 Mmad 就用未初始化的 mad。编译器不会警告。
7. **标量 SetValue 建表那段（sub-block :397-410）只在 12801/13057 编译**：
   若按 11265/12033 的经验以为"表都在 host 端"，会漏掉这条片上路径；反过来
   在这两个 key 下若还去 GM 找 `gatherOffsetsA/B` 就扑空（:225/:235 的 `#if` 分支不含它们）。
8. **cube 侧的门控只在 `#if !(key∈{11265,12033,12801,13057})` 下编译**（pair_cube_common :20-22、
   :81-83 等全文件每个函数都包着这层卫语句）：整个 364 行对 4 个向量 key 是空翻译单元。
   以为"改 pair_cube_common 能影响向量 case"是方向性错误。

---

## 五、与我方对照

（我方 = snnu 致远队 v154，`op_kernel/swi_glu.cpp`，基准见 02 号 §10 差距表与 06 号文档。）

| # | 维度 | 他（行号） | 我方 |
|---|---|---|---|
| 1 | 重排/压缩 | Gather 三用途 + vreducev2（multi-block :35-37；sub-block :256、:314-315） | 0 处 Gather；padding 靠"数据补齐到 16 的倍数"整段搬/整段算 |
| 2 | gather 偏移表 | host 预计算进 tiling（:225、sub-block :235）或片上 10 条 Adds 现造（sub-block :374-385） | 无此概念；我方从未把 host 当预处理器 |
| 3 | Cast 粒度 | 打包区一次 49 repeat（multi-block :39） | 逐 chunk 逐 tensor Cast（我方 ProcessColTile 每列一次 Cast+ReduceSum，02 号 §3） |
| 4 | 等待窗口 | 清零/置 ones 填 WaitFlag 前（:32-33、sub-block :195、:366） | WaitFlag 附近无任何搭车指令 |
| 5 | MTE2 事件粒度 | 0/1/2/3 四路按到达序拆（:34/:54/:91/:156） | 单一事件粗粒度等待 |
| 6 | 门控形态 | 3-Mul/2-Mul 双形态按 key 选（:60-65 vs :112-116；:211-213 vs :430-434） | 单一形态写死，从未按 shape 取舍 |
| 7 | per-key 编译裁剪 | 全文件 `#if TILING_KEY_VAR` 卫语句（multi-block :18 起，pair_cube_common :20 起） | 0 个 tiling key，1 个类 + 6 层运行时 if（02 号 §10-#2） |
| 8 | UB 分配 | 绝对偏移手写，0 InitBuffer（multi-block :354-367、sub-block :338-342） | InitBuffer 90 处（02 号 §4） |
| 9 | cube 双缓冲 | 槽号=I%2 编译期常量 + B 预取插 Mmad 缝（pair_cube_common :192-194、:206、:274） | 运行期 for + 运行期槽计算 |
| 10 | Fixpipe 出口 | 2N 宽行一张参数搬 [g|u]（:325-331） | Mmad 后单独 Cast（02 号 §10-#6） |
| 11 | 多余核处理 | `blk >= 7U` 早退（sub-block :170-172） | `blockDim = min(coreNum, m)`，m=1 时 39 核空转（02 号 §10-#1） |

**可迁移优先级（我的判断）**：
- 最高：**输出侧 Gather 压缩**（1.4 节）与 **等待窗口填充**（二.3）——与 shape 无关，
  任何带 padding 的 case 直接受益，实现成本一条指令。
- 次高：**偏移表现造梯子**（sub-block :374-385）——我方若引入任何查表重排，别学标量循环。
- 慎抄：vreducev2 裸 intrinsic（版本依赖强，且仅一条路径在用）；MmadParams 跨函数填充
  （省一行参数填错一次就 WA）；魔数字节表（无推导链，改 shape 必须整套重算）。
