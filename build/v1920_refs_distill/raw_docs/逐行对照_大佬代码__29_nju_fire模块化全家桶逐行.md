# 29 · nju_beyond-attention fire 模块化全家桶逐行（30 头文件）

> 读取范围（真实，单次 Read ≤900 行、全文无跳读）：
> 基目录 `...\preliminary\submissioins\nju_beyond-attention\code\firecandidatedecodefusion\op_kernel\`
> 28 个头文件全文 + `tiling_key_fire_candidate_decode_fusion.h`（32）；
> 入口 `fire_candidate_decode_fusion.cpp`（70 行）已在 08 号读毕，本篇只引用不重读。
> 实读合计 **4,413 行**（另有 08 号 212 行）。
>
> **08 号已写过的不再重复**：REUSE 十六进制 key 分派、`REGISTER_TILING_FOR_TILINGKEY` 按 key 绑定 tiling 结构体、
> 6 大类路径表。本篇专注 08 号没看的：**拆成 30 个文件之后，每个文件里到底装了什么、拆法本身值不值**。

---

## 0. 一句话结论

nju 是 fire 提交里唯一把代码拆成 30 个小头文件的队伍：入口 70 行，最深的文件 462 行（fire_frame.h），
每个文件一个职责。**文件拆分（算法层）与模板拆分（形状/dtype 配置）是两个正交的维度**——
前者让人能按层读，后者让每个 case 编译成无分支直线代码。
代价同样真实：别名爆炸、宏 undef 游戏、重复的三兄弟 kernel、读一个函数要跳 4 个文件。

---

## 一、实现方式（分层结构图 + 每文件一节）

### 1.1 分层结构图

```
入口 fire_candidate_decode_fusion.cpp (70行, 08号已读)
  └─ fire_dispatch.h (315) ──────── 编排层：REUSE key → 哪个 kernel 类
       ├─ fire_generic.h (201)      KernelFire<TILE,ROW>：Gather 通用路（TILE=64/256/832）
       ├─ fire_small.h (216)        小候选路：FireEven8Half32 + 别名/存储
       │    └─ fire_small_common.h (362)  KernelFireFlatCompositeCommon（9 个模板参数）
       │         └─ fire_small_indices.h (37)   FireEven8Half32Index GM 常量表
       ├─ fire_frame.h (462)        KernelFireFrame：帧路（11 个模板参数）
       │    ├─ fire_frame_schedule.h (35)   tiling 解码 + 出界早退
       │    ├─ fire_frame_phases.h (111)    Init/ReadInput/WriteOutput 相位编排
       │    ├─ fire_frame_addresses.h (86)  VA 地址表构建 + 转置发射
       │    ├─ fire_frame_io.h (59)         LoadBatch/PrepareRaw/StoreDecoded
       │    └─ fire_frame_math.h (58)       FireDecodeFrame / FireDecodeWholeFrame
       ├─ fire_pairs.h (51)         别名层：dtype 宏 → KernelFirePair576
       ├─ fire_a2_pairs.h (62)      别名层：A2F5/A2F6Span/A2F6Add + 4 个尾 kernel
       ├─ fire_half_pairs.h (291)   KernelFireHalfInputPi8Pair / KernelFireHalfSpanPair
       │    └─ fire_half_frame.h (190)      KernelFireFrameStock1112（half 尾帧）
       └─（pair 家族共用）
            fire_pair_driver.h (331)     KernelFireFixedPair（pair 主 kernel）
            fire_pair_tail.h (163)       KernelFireA2TailPair（单核尾对）
            fire_pair_storage.h (164)    FireFixedPairStorage 等三套存储
            fire_pair_address.h (255)    地址计算 + FireAdvanceVA + FirePairPhases
            fire_pair_math.h (47)        FireCopyPriorScale/DecodeBox/ScaleBoxes
            fire_pair_common.h (20)      ★ 纯 include 聚合器，一行代码没有
  基础层（所有人引用）
       fire_tensor_common.h (88)    FireStorePacked / FireTranspose / VA 压缩偏移
       fire_index_segments.h (73)   索引表宏（被反复 include 反复 undef）
       fire_indices.h (183)         三张 __gm__ 常量索引表
       fire_storage.h (154)         FireBufferedStorage（UB 布局 + 事件管理基类）
       fire_activation.h (42)       sigmoid 四连（Exp/Denominator/Reciprocal）
host 侧 tiling_key_fire_candidate_decode_fusion.h (32)  模板参数声明（REUSE 全量清单）
```

行数分布：基础层 381 / frame 层 811 / pair 层 980 / 变体层 919 / 编排层 1,090 / tiling_key 32，合计 4,213
（另有 storage/activation 已计入基础层口径）。**没有一份文件超过 462 行；20 行和 51 行的文件也存在**。

### 1.2 基础层

#### fire_tensor_common.h（88 行）
- `:20-28 FireStorePacked`：把 16 个 uint64 地址压成 4 个 —— 每个地址 `(v>>5)&0x1fff`，
  **丢低 5 位、保 13 位**，即地址粒度 32B。这是全库所有"VA 表"的存储格式。
- `:30-42 FireTranspose<B16,REPEAT,DST_STRIDE,SRC_STRIDE>`：直接取 `GetPhyAddr()` 转成
  `__ubuf__ uint64_t*`，`vld_va_reg(VA0..VA3)` 装载后调
  `__cce_scalar::scatter_vnchwconv_b16/b32`——**绕开高层 API，直接打 vnchwconv 硬件指令做转置**。
- `:44-48 FirePackedTranspose`：b32 版的定名包装。
- `:50-54 FireFrameVAGroupActive<GROUPS>`：constexpr 谓词，声明 28/38 组压缩布局下
  哪些"原始组"是活的（`group<3 / 6..9 / 18..28 / 33..43`，38 组时另开 12..15、28..33）。
- `:56-82 FireFrameVAOffset<ENABLED,OFFSET,GROUPS>`：编译期把"逻辑偏移"映射成"物理 VA 表条目"，
  `:60-63` 三条 static_assert 钉死 GROUPS∈{28,38}、OFFSET 4 对齐且 <172、原组必须 active。
  分支 `:65-80` 是一张纯编译期的重排表（pitch = 38 组时 5、28 组时 3）。
- `:84-88 FireFramePackedTranspose`：`REPEAT==1` 时 stride 自动清零的包装。

#### fire_index_segments.h（73 行）
- `:16-17` 注释自曝机关："Intentionally re-included after each table header undefines these
  constant-data macros"——**这个头会被反复 include，因为别的头用完就 undef 宏**。
- `:18-19 FIRE_INDEX_IDENTITY / FIRE_INDEX_HALF(v)=v/2`：fp32/fp16 两用的索引变换子。
- `:20-36 FIRE_INDEX_CHANNEL32(BASE,STEP,SHIFT)`：宏展开 32 项 `(BASE + ((SHIFT+i)%33)*STEP)`。
  `%33` 不是笔误——`:17` 注释：channels 缓存 32 候选、packet priors 在 33 候选行上轮转。
- `:37-49 FIRE_INDEX_RAW32 / FIRE_INDEX_PRIOR32`：6 段/5 段 CHANNEL32 拼装，STEP=24/20。
- `:50-73 FIRE_INDEX_OUTPUT32(INDEX)`：接受一个"索引变换函数宏"作参数（高阶宏），
  展开一整张 160 项输出重排表（128 间隔 + 4 步进交错）。

#### fire_indices.h（183 行）
- `:20` 注释："Immutable device index table avoids per-launch index generation"——
  **用链接进 bin 的 GM 常量替代每次 launch 建表**。
- `:21-23 FireSmallIndexGM548[512]`：`alignas(256) static __gm__ const`，
  三张宏表拼装，`:23` static_assert 精确 2048 字节。
- `:26-36` dtype 开关：`FIRE_P8O_TU(DTYPE_RAW_PRED)==2`（half）时
  `FIRE_P8O_INDEX(v)=v/2`，否则原样——**同一份宏表在两种 dtype 编译产物里自动换算**。
- `:37-170 FirePacketIndexGM556[1152]`：两份 RAW/PRIOR/OUTPUT + 第二段 PRIOR32(SHIFT=32)
  + 尾部 100 个手写常量（`:42-168`，成对的 0/24、4/28……），`:170` 断言精确 4608 字节。
- `:172-176 FireSmallIndexGM678[544]`：第三张表，其中 `:174` 有一处可疑的重复段
  `FIRE_INDEX_CHANNEL32(8U,20U,0U)` 出现两次——**要么是刻意的双发射项，要么是手误，注释未说明**。
- `:178-183` 五个宏全部 #undef（含 fire_small_indices.h `:32-37` 同样再 undef 一轮）。

#### fire_small_indices.h（37 行）
- `:21-30 FireEven8Half32Index[608]`：half 小档专用表。`:22-28` 的 BASE 值是硬编码字面量
  （4416/4420/…/4436、384/388/392/396/400），且 `:26-27` 连续三条 `FIRE_INDEX_CHANNEL32(392U,20U,0U)`
  ——同一 base 重复三次，**这是"刻意重复采样同一 prior 平面"的布局，不看后面 Gather 用法无法判断**。
- 输出段用 `FIRE_INDEX_HALF`（:29），即所有输出索引自动折半（fp16 按 2 字节寻址）。

### 1.3 frame 层

#### fire_frame_addresses.h（86 行）
- `:19-23 FireFrameAddressTable<T,FRAME,STRIDE,RAW3,VA_GROUP28>`：`Offset<OFFSET>()` 直接转发
  `FireFrameVAOffset<VA_GROUP28,OFFSET,28U>()`。
- `:24-38 Input<SLOT,PHASE>`：fp32 时源地址 = `RawFixedSlot(SLOT)`，half 时 = `RawFloat()`；
  `:32-33` 调 `FireInputAddresses` 算 16 lane；`:34-35` SLOT==0 才写 target 表；
  `:36-37` `!VA_GROUP28 || PHASE==0` 才写 source 表——**压缩布局下非 0 相位不重写源表**。
- `:39-55 Output<SLOT,PHASE>`：`:41-42` static_assert PHASE<5 且 SLOT 上限随 dtype 变（fp32 双槽）。
- `:56-65 Prior<PHASE>`：`:57` 断言"native prior hardware phase"；`:62` 写 target 表到 132 槽。
- `:66-75 ReadInput`：按 RAW3 选 `FRAME/64,1,48` 或 `FRAME/128,2,96` 的转置参数——
  **RAW3（6 平面里只翻 3 个坐标面）时 REPEAT 减半**。
- `:76-85 WriteOutput / ReadPrior`：转置方向相反（`80,2` vs `2,80`）。

#### fire_frame_io.h（59 行）
- `:19-31 FireLoadFrameBatch`：`batch != batchFirst` 才新分配并 `DataCopyPad`；
  `:26` `count*6*sizeof(T)` 一条 ext 参数搞定变长行。
- `:32-49 FirePrepareFrameRaw`：half 时 `Cast` 到 RawFloat 再激活（`:41-43`）；
  `:44-47` ONE8 变体走 `FireActivateOne8Raw`。
- `:50-59 FireStoreDecodedFrame`：`OutReady/OutWait` 后 `DataCopyPad` 出 `count*5`，
  同函数内 `FreeOut/FreeRaw`——**存出与释放绑死，少一处调用点漏配对的可能**。

#### fire_frame_math.h（58 行）
- `:19-30 FireDecodeFrame`：高层 API 版解码：`Muls×2` → `FireDecodeBox` →
  DIRECT_STRIDE 时 4 次 `Mul(f[k],f[8],FRAME)`，否则 `Mul(f[0],p,4*STRIDE)`；`:29` score 相乘。
- `:32-58 FireDecodeWholeFrame`：裸指令版。`:35-36 SetMaskCount+SetVectorMask<COUNTER>(4*STRIDE)`，
  然后 `asc_mul_scalar / asc_add_scalar / asc_mul / asc_add` 全部手填 repeat 参数
  （`:37-55`，`uint16_t(8)` 的 dst/src stride 反复出现）；
  `:38,43,48` 三处 `PipeBarrier<PIPE_V>`；
  `:56-57 SetMaskNorm+ResetMask` 收尾——**与高层版完全同一套数学，差 2.5 倍行数**。

#### fire_frame_phases.h（111 行）
- `:18-27 Phase<INIT,SLOT,PHASE>`：INIT 时调 kernel 的 `InitInputPhase`（构建地址表），
  否则调 `Addresses::ReadInput`（发射转置）——**同一套相位骨架服务"建表"和"用表"两个阶段**。
- `:28-37 Input`：3 相位固定 + `!RAW3` 才有 3..5 相位。
- `:38-56 OutputPhase/Output`：`:42-45` CUSTOM_TABLE 时 INIT 走 kernel 自己的 InitOutputPhase。
- `:57-78 PriorPhase/Prior`：CUSTOM_TABLE 与否分叉到 kernel 或 Addresses。
- `:79-89 Init`：Input(+slot1 if fp32&&!ROW) → Output → Prior，
  `:87-88 SetFlag/WaitFlag<S_V>(0)`——**标量写完 VA 表 → 向量读，唯一一次 S_V 同步**。
- `:90-100 ReadInput`：fp32 双槽时**用指针数值比较选槽**
  （`:93-94` `rf.GetPhyAddr()==mem.RawFixedSlot(0).GetPhyAddr()`）——不用成员变量记状态，用地址即状态。
- `:101-110 WriteOutput`：`mem.CurrentOutSlot()` 选槽，与上面对称。

#### fire_frame_schedule.h（35 行）
- `:18-34 FireFrameRunSchedule<FRAME,ROW,WHOLE>`：唯一从 host tiling 解码调度的结构。
  `:23-25` `groupLanes==0` 返回 false（空核直接退）；
  `:27` `begin=(block%groupLanes)*perCore`；`:30-31` ROW 时 batchCount=1，否则 `geometry>>16`；
  `:32` count = WHOLE 时恒 FRAME，否则 min(perCore, 余量)。

#### fire_frame.h（462 行）—— 全库最大文件
- `:26-28` 类模板 **11 个参数**：`T,TILE,ROW,RAW3,DIRECT_STRIDE,PAIR256,VA_PHASE_ADDS,HALF_ONE8,QUAD128,F32_QUAD128,PAD`。
- `:33-44` 派生常量：DEPTH（TILE>256 双缓冲）、`:38-39 RAW3_FRAME_ALLOWED` 白名单
  （896/768 非行 或 512/640 行）、`:40-44 CENTER_AXPY / SCORE_IN_ONES` 两个"复合开关"
  （各由 3-4 个基开关 AND 出来）。
- `:45-52 SwapXYOffset`：CENTER_AXPY 时把 field 0,1 与 6,7 交换的编译期平面置换——
  **用"读的时候换地址"替代"写的时候搬数据"**。
- `:58-86 InitInputPhase`：`:72-81` 16 lane 地址手算：RAW3 时源按 `(lane%8)*48+(lane/8)*24` 折叠；
  `:75-77` target 由 field/row 推导，RAW3 时 `(row+(lane%2)*4)*Q`；
  `:78-80` SCORE_IN_ONES 且 field==5 时写到 `Ones()+64*4` 那块——**score 借住在 ones 缓冲尾部**。
- `:87-111 InitOutputPhase`：`:99-105` 输出 lane 映射 `5*(lane/2+(lane%2)*8)+PHASE`；
  `:106` `INPUT_WORDS=72`——源/目标表在 VA 表里的字偏移用 constexpr 命名而非裸数字。
- `:112-131 InitPriorPhase`：`:121` `PAIR256&&!ANY_QUAD` 时 priorLane 取 `lane%8`（先验只 8 行）；
  `:124` step 在该模式下 32 否则 8。
- `:132-144 NativePriorPhase`：ANY_QUAD/PAIR256/普通 三档转置参数。
- `:145-148 InitPackedVA`：`Phases::Init(*this)` + `AddAddressPhases()`。
- `:150-174 RunConstraints<WHOLE>`：**8 条 static_assert 组成的"合法性墙"**：
  `:153-155` VA_PHASE_ADDS 要求 whole512+fp32+DIRECT_STRIDE 全套；
  `:160-163` PAD==8 只允许一个特定 half 配置；`:170-171` DIRECT_STRIDE 只允许 whole512。
  任何非法组合**编译失败**，不存在运行期兜底。
- `:176-188 ActivateBatch`：rawFirst 配置下跳过 FirePrepareFrameRaw（激活已被 EarlyActivation 做掉）。
- `:194-239 DecodeDirectCoordinates/DecodeDirectScale`：DIRECT_STRIDE 的裸指令版解码，
  `:196-203` CENTER_AXPY 时 mask 只盖 `2*STRIDE` 且加 `-0.25f`（不是 -0.5f）；
  `:213-215` 用 `asc_axpy` 而非 asc_add——axpy 带缩放系数 2.0f，**一次指令替代一次乘加**。
- `:241-250 Decode`：三态分派（DIRECT 裸指令 / FireDecodeFrame）。
- `:254-273 StoreBatch`：`:257-262` 三种 DataCopyExtParams（QUAD128 四块、PAIR256 双块、普通单块）；
  `:263-267` F32_QUAD128 时 `DataCopyParams{4,80,0,2480}`，half 时 `{4,40,0,1240}`——**步进差一倍正是 fp32/fp16 字宽差**。
- `:275-302 RunBatch`：`:281-283` pos 三态（F32_QUAD128 用 priorPos；PAIR256 加 batchFirst*t.n；WHOLE 用 block*FRAME）；
  `:287-292` 三次 `PipeBarrier<PIPE_V>` 把 input/decode/output 三段隔开；
  `:293-294` half 时 Cast 到 out；
  `:299-301` rawFirst 配置**不 FreeRaw**（raw 缓冲被整个 batch 循环复用）。
- `:304-342 LoadFirstFrame`：`:437` 注释 "Overlap first raw/prior DMA with address-table setup"——
  先发 DMA 再建表，`:335-340` rawFirst 时 RawReady 的时机不同（raw 先 ready）。
- `:344-362 EarlyActivation`：rawFirst half 路把 `Cast→Muls(-1)→Exp→Adds(1)→Div` 提前做；
  `:355-358` HALF_ONE8 时 Div 用 `BinaryRepeatParams{1,0,1,8,0,8}`、repeat 48 次、每次 64 元素——
  **用 8 元素广播向量当除数，省掉把 ones 复制成 count*6 长度**。
- `:364-374 PreparePrior`：`:370-373` 非 DIRECT_STRIDE 时 `FireCopyPriorScale` 把 f[8] 展开成 4 行，
  注释 ":371 The original prior AoS has been consumed; copy stride bits exactly."
- `:376-393 FirstCandidate/FirstBatch`：ANY_QUAD→block*128；PAIR256→(block%16)*256；普通→(block%lanes)*perCore。
- `:395-416 AddAddressPhases`：VA_PHASE_ADDS 时**用向量化 int16 加法把 phase 常量加进地址表**
  （`:401-411` 三段循环，`asc_add_scalar(entries+(24+4*phase)*4, entries+24*4, phase)`）——
  **一张 phase-0 表服务 5 个相位，省 4/5 的表存储和标量写**。
- `:419-459 Run`：`:422` `static_assert(RunConstraints<WHOLE>::valid)` 先行；
  `:430-432` begin>=t.n 直接 return（无 PIPE_ALL，无 tiling 读取之外的任何开销）；
  `:438-447` LoadFirstFrame → Duplicate(one) → EarlyActivation → InitPackedVA 的重叠流水；
  `:450` 注释 "Cached f[6..10] are read-only throughout the batch loop"——先验平面整个循环不重算；
  `:458 mem.Drain()` 收尾。

### 1.4 pair 层

#### fire_pair_common.h（20 行）
- 全部内容就是 `:18-20` 三行 include。**纯聚合器**：让下游一句 `#include "fire_pair_common.h"`
  拿齐 storage/address/math 三件套。

#### fire_pair_address.h（255 行）
- `:20-32 FireInputAddresses`：16 lane 源/目标地址编译期形状、运行期一次算完。
  `:25` RAW3 时源折叠 `48*(k%8)+24*(k/8)`；`:29` target 按 `field%6 * STRIDE + field/6 * Q + (k%2)*(RAW3?4Q:8)`。
- `:34-44 FireOutputAddresses`：`:41` 源按 field%5/field/5 排布 + `(k/8)*8`；`:42` 目标按
  `5*(k/2+8*(k%2))+PHASE` 的 AoS→SoS 重排。
- `:46-56 FirePriorAddresses`：`:51` DUPLICATE 时源 `40*(k%8)`（8 行先验复制成 16 lane）；
  `:53-54` target 落在 field 6..10 平面，`(k%2)*GAP`。
- `:58-60 FireVAOffset`：转发 38 组版 FireFrameVAOffset。
- `:62-73 FireAdvanceVA<WORDS>`：与 fire_frame.h:395 同思路的通用版——
  `asc_add_scalar(entries+phase*WORDS, entries, phase)` 四次，**表原地平移一个相位**。
- `:75-150 FirePairAddressTable<T,STRIDE,Q,GAP,VA_GROUP38>`：
  `:121-149 Init`：Input 0..2 → Output 0..4 →（fp32 才补 SLOT=1 一套）→ Prior 0..4，
  `:145-146` S_V 同步，`:147-148` VA_GROUP38 时再 `FireAdvanceVA<80>`（**38 组布局的表本来只存
  phase-0 的 80 字，init 尾部一次性平移**）。
- `:152-220 FireHalfPairAddressTable<STRIDE,Q,GAP>`：half 专用。`:159` target 表写 80+4*PHASE 槽；
  `:166-167` 源表只在 PHASE==0 写（后面靠平移）；`:194-197` prior target 手工成对
  （`target[2k+1]=target[2k]+GAP*4`）；`:202-219 Init` 以 `FireAdvanceVA<64>` 收尾。
- `:222-255 FirePairPhases<REPEAT,VA_GROUP38>`：纯"发射转置"的结构体。
  `:223-230 Input<SLOT>` 三条 `FirePackedTranspose<REPEAT*2,1,48>`；
  `:231-242 Output<SLOT>` 五条 `<REPEAT,80,2>`；`:243-254 Prior` 五条 `<REPEAT,1,40>`。

#### fire_pair_math.h（47 行）
- `:20-27 FireCopyPriorScale<STRIDE>`：4 次 `DataCopy(p+i*STRIDE, scale, STRIDE)` + 一次 PIPE_V——
  把 8 元素 scale 广播成 4 个 STRIDE 平面（**用 DMA 广播标量，不用 Duplicate**）。
- `:29-34 FireDecodeBox<STRIDE>`：`Adds(-0.5)→Add(f[6])→Mul(f[2],f[2])→Mul(f[9])`，
  即 (2x-0.5+cx) 与 w²·sw 两行核心式。
- `:36-47 FireScaleBoxes<STRIDE,COUNT>`：裸指令 4 次 `asc_mul(w+k*S, w+k*S, w+8*S)`（COUNTER mask）。

#### fire_pair_storage.h（164 行）
- `:20-37 FireFixedPairStorage<T,VA_GROUP38>`：**UB 布局全 constexpr + 全断言**：
  `:21-28` RAW_BYTES=1664*6*sizeof(T)、PRIOR/WORK/ONE/RF/VA 各 BASE 逐级排布；
  `:31-33` 断言总水位 `== 182752 / 182912 / 183136`（"fixed576 UB high water"，三种 dtype/layout 组合各一个精确值）；
  `:34` `< 188416 "retain SDK UB reserve"`——**给 SDK 临时区留 5.5KB 余量的断言**；
  `:35-37` 断言 WORK_BASE%512==0 且 half 时 RF 段错位 256（**Div 双源分体不同 bank 的对齐技巧**）。
- `:41-76` 取 tensor 的九个访问器，全部裸 `LocalTensor(TPosition, offset, words)` 手工定位。
- `:56-67 Twos()`：fp32 专用常量 2.0 向量，`:60-65` 断言 TWO_BASE==183040 且落在 VA 之后 512 对齐。
- `:77-95 AllocSlot/PublishOutputAndRelease/Drain`：**手工位图事件管理**
  （`used` 位图 + V_MTE2/MTE3_MTE2 双 Wait/Set）。
- `:98-106 FireA2F6SpanTailStorage`：继承 FireBufferedStorage，`:102-105` 断言六个 BASE 全部精确值
  （"qualified tail513 exact fixed layout"）。
- `:108-164 FireHalfPairStorage<T,WORK_WORDS,ONE_BASE,HALF_WORDS>`：half 专用第三套存储。
  事件约定与上不同：输出用 **MTE3_V**（`:148-155`）而非 V_MTE3；`:156-163 Drain` 四个位段各等各的。

#### fire_pair_tail.h（163 行）
- `:20-32 KernelFireA2TailPair<T,N,COUNT,PITCH,ROW,BLOCK,Storage>`：
  `:23` 只允许 fp32 且 N∈{32768,32769}；`:26-28` PADDED 判定 `COUNT!=PITCH`
  （321/513 是"带垫"尾）；`:30-32` 断言垫块的字节几何
  (`(COUNT*6*4+31)/32+47 == PITCH*6*4/32`)——**把"垫 47 字节"编译期证明成立**。
- `:37-46` VA 建表/相位全部转发 FirePairAddressTable/FirePairPhases（与主 kernel 共用）。
- `:55-84 TransformPair`：`:61-67` PADDED 走 DataCopyPad、否则 DataCopy 双块；
  `:73-77` COUNT==513 时 Div 用 64 元素×108 次广播模式，否则整段。
- `:93-113 StorePair`：`:103-104` ext 参数里 `dstGap = PADDED?39:0`、`strideGap=(N-COUNT)*5*4`。
- `:126-162 Run`：`:128-130` `if (block != BLOCK) return;`——**尾 kernel 只在指定 block 号上干活，
  其余核零开销退出**；`:157-159` 固定 4 次 ProcessPair（尾对永远 4 对）。

#### fire_pair_driver.h（331 行）—— pair 主 kernel
- `:20` `enum class FirePairMode { Fixed576, A2F5, A2F6Span, A2F6Add };`——**四种模式一个类**。
- `:22-24` 类模板 11 参数（T,N,MODE,SCORE_FUSED,ROTATE_PAIRS,QUALIFIED_SCORE_ROTATE,QUALIFIED_HALF_SCORE,COORD_DIV2,VA_GROUP38,ROW=832,BASE_IMAGE=false）。
- `:26-65` 派生与断言墙：`:29` QUALIFIED_N = F5?32768:32769；`:33-42` 五条互斥断言
  （score fusion 的 dtype 资格、636 机制互斥、QUALIFIED 两模式互斥）；
  `:44-49` ROW==768 中档行的全部几何断言（含 `107008+11*STRIDE*4<181504` 的 UB 检查）；
  `:54-55` FRAME%128、4*STRIDE%64、WORK_FRAME%64 对齐断言；
  `:60-65` BASIC2D / FIXED_TOKENS / PRIOR_OVERLAP 三个复合开关。
- `:81-102 FuseScore`：SCORE_FUSED 时把 score 乘法与 sigmoid 倒数**折叠进同一个 Div 流**：
  `:85-87` COORD_DIV2 时先 `Div(work,Twos,work,64,4*STRIDE/64,divBinary)`（除 2），
  `:88-92` VA_GROUP38 用裸 `asc_div`，否则 `:94-95` Div(f[4],one,f[4],...)；
  `:97-99` 非 DIV2 时 `Div(work,one,work,64,132,...)`——**132 次 repeat 一次盖满**。
- `:104-134 DecodeCoordinates`：`:107-119` F5+FIXED_TOKENS+ROW832 时用裸指令算坐标
  （`:111` 加 -0.5、`:116` 加 f[6]、`:118` 乘 f[9]），否则 `:121 FireDecodeBox`；
  `:123-130` FIXED576+BASE_IMAGE 与 fp32 通用路分叉；`:131-132` 非 SCORE_FUSED 才补 score 乘。
- `:136-167 StorePair`：`:146-149` half 时先 Cast 8320 字；
  `:150-151` `SetFlag/WaitFlag<V_MTE3>(slot)` 单事件对（**硬事件对用法，但 ID 是 slot 本身**）；
  `:154-157` BASIC2D 用 `DataCopyParams{2, ROW*20/32, 0, (N-ROW)*20/32}` 的双块带跨度拷贝；
  `:160-166` FIXED_TOKENS 时 A2F6Add 且 iteration<2 才重发 MTE3_MTE2/V_MTE2——**前 2 轮复用同一缓冲、后 2 轮换槽**。
- `:169-192 LoadPair`：`:174-181` FIXED_TOKENS 时 iteration>=2 才等双事件再拿固定槽；
  `:182-188` BASIC2D 用双块 DataCopy，否则 DataCopyPad；`:189` `SetFlag<MTE2_V>(slot)`。
- `:194-201 PrepareOverlappedPrior`：PRIOR_OVERLAP 时 iteration==0 的 prior 转置
  搭在 raw 的 Exp 计算窗口里（`:196-199`）。
- `:203-238 TransformPair`：`:210-215` fp32 直接 Reinterpret，half 先 Cast；
  `:216-218` **SIGNED_INPUT：把 float 位型当 int32 加 INT_MIN**——
  `Adds<int32_t>(signedRaw, signedRaw, INT_MIN, 9984)` 等价于浮点取负（A2F6Add 的输入本来就以符号位编码）；
  `:220-224` 普通路 `Muls(-1)→Exp→（搭 prior）→Adds(1)`；
  `:225-227` 非 SCORE_FUSED 才做 Div(one,rf)；
  `:229-237` 按槽发射 Input 相位 + `FuseScore`。
- `:240-249 PreparePrior`：非重叠时等 MTE2_V(2) 再发射 Prior 相位；
  `:246-248` half 或 BASE_IMAGE 时 FireCopyPriorScale。
- `:251-261 ProcessPair`：`:255` **`pair = ROTATE_PAIRS ? ((iteration+cohort)&3) : iteration`**——
  cohort=block&3，四个核各从不同的 pair 起步，**轮转起步对冲 GM 访问热点**。
- `:263-285 LoadInitialPair`：`:274-275` PRIOR_OVERLAP 时提前 SetFlag<MTE2_V>(0)；
  `:276-281` VA_GROUP38 非两模式时 prior 用双块 DataCopy 否则 DataCopyPad；
  `:284` `SetFlag<MTE2_V>(2)`——**prior 用事件 2，raw 用 0/1，槽位错开**。
- `:288-330 Run`：`:290-296` block 上限按 ROW 分档（768→42 核、832→39 核）；
  `:297` begin 直接 block*ROW；`:304-311` cohort、one、Twos 初始化；
  `:317-319` 4 次 ProcessPair；`:320-329` **三种收尾**：A2F6Add 只等槽 0 的 MTE3_V、
  FIXED_TOKENS 等两槽四事件、否则 mem.Drain()。

### 1.5 变体层

#### fire_pairs.h（51 行）
- `:20-28` dtype 宏戏法：`FIRE_TU_KIND_float/half` + `FIRE_TU_KIND(DTYPE_RAW_PRED)` 间接展开，
  half 时 `FIRE_PAIR_BASE_IMAGE=1`——**用一个宏当"模板默认值随 dtype 变"的开关**。
- `:30` `using FirePairStorage576 = FireFixedPairStorage<T,false>;`
- `:32-36 KernelFirePair576`：using 别名，把 4 个 bool 转发进 KernelFireFixedPair 并带 BASE_IMAGE 默认。
- `:37-44` 由 BASE_IMAGE 反推两个新宏（QUAL11_IMAGE / HALF_SCORE_IMAGE），供 dispatch 用 #if 裁剪。
- `:45-48` 宏全部 #undef。
- `:50-51` 两行注释交代行元数据打包约定与"固定 64 候选资源地址、无槽复用"。

#### fire_a2_pairs.h（62 行）
- `:21-28` 五个存储别名（A2F5/A2F6 系列 storage 全指向已有类——**别名层不新增状态**）。
- `:30-49` 三个 pair kernel 别名（A2F5 / A2F6Span / A2F6Add），每个都只是
  KernelFireFixedPair 换一个 MODE 枚举值。
- `:51-62` **四个尾 kernel 别名一次性钉死几何**：
  Tail320（COUNT=PITCH=320, ROW=832, BLOCK=39, storage TILE=640）、
  Tail512（512/512/768/42/1024）、Tail513（COUNT=513,PITCH=576）、Tail321（321/384）。

#### fire_a2_rows.h（325 行）
- `:27-29` 类模板 9 参数（T,TILE,ROW,RAW3,DIRECT_STRIDE,QUALIFIED_ROW_N,VA_GROUP28,ROW_CACHED_STRIDE,H10）。
- `:38-57` **六条资格断言**：F4（fp32）/H10（half）各自的 VA28、ROW_CACHED_STRIDE 组合资格，
  全部钉在 `FRAME==896 && ROW && RAW3 && QUALIFIED_ROW_N==4097` 上。
- `:58-63` RAW3_REUSE_FRAME / F4_RAW3_ROW / H10_RAW3_ROW 复合开关。
- `:71-79 InitInputPhase`：转 Addresses::Input（地址逻辑全部复用 frame 层）。
- `:81-95 InitPackedVA`：VA_GROUP28 时 `:84-93` 用 `asc_add_scalar(entries+phase*48, entries, phase)` ×4
  平移表（48 字一相位）。
- `:97-119 ValidateF4Run/ValidateH10Run/ValidateRun`：运行形态（WHOLE 与否）的资格断言。
- `:120-137 LoadFirst`：rawFirstRow 时 RawReady 时机调整（`:130-131` vs `:134-135`）。
- `:138-160 PreprocessEarlyRaw`：rawFirstRow 时 fp32 直接 Reinterpret（`:157`）、half 先 Cast（`:153-155`），
  再 `FireActivateOne8Raw`。
- `:169-183 PrepareRaw`：rawFirstRow&&!H10 时**连 Cast 都省了**（fp32 直接用）。
- `:188-230 ComputeCachedStride`：ROW_CACHED_STRIDE 专用的裸指令解码；
  `:202-216` H10 与 fp32 的 barrier 编排不同（H10 少两次 PIPE_V）；
  `:225-228` `!H10` 才补一次 barrier 再做 score 乘——**同一数学，两种管线排布**。
- `:235-243 Compute`：三态（CachedStride / Whole+Direct / Regular）。
- `:246-263 StoreOutput`：`:252-258` H10+VA28 时用裸 `asc_float2half_rn`（数量精确 count*5），
  否则 `Cast(...,count*5)`。
- `:264-275 ProcessBatch`、`:278-311 Run`（`:286-288` FireFrameRunSchedule 统一解码出界早退；
  `:291` one8Full = count==832 的运行期判定——**这是全库少见的运行期 bool 之一**）。
- `:314-325` 别名层：FireA2RowF4Storage/H10Storage 与 KernelFireA2RowF4/H10（H10 多一个 H10=true 实参）。

#### fire_half_pairs.h（291 行）
- `:20-63 FireHalfPairLoop<T,N>`：**把 pair 主循环抽成静态多态骨架**（kernel 通过模板参数注入）：
  `:21-34 Store`（Output→float2half→V_MTE3 对→CopyOutput→PublishOutput）、
  `:35-49 Process`（`pair=(iteration+cohort)&3, slot=iteration&1`，同 driver 的轮转）、
  `:50-62 RunTail`（Twos 建好→InitVA→PreparePrior→4 轮 Process→Drain）。
- `:64-171 KernelFireHalfInputPi8Pair`：
  `:67-68` 断言"qualified half input B16 pi8"；`:69` FRAME=1664/STRIDE=1696/Q=208；
  `:77` `FireHalfPairAddressTable<STRIDE,Q,104>`；
  `:78-89` Input/Output 相位全部裸写 Transpose 调用（`:79-81` `<true,13,1,48>` ×3 —— REPEAT=13 即 832/64）；
  `:103-104` **`Adds<int16_t>(signedRaw, signedRaw, -32768, 9984)`**——half 取负的整数戏法
  （half 符号位 = 位型减 32768 的进位），配 `:104` 一次搞定 9984 个元素；
  `:112-118` Cast(HalfRF→Work)→Exp→Adds(1)→Mul(f[4],f[5])→Div(Twos)；
  `:119-120` **Reciprocal 替代 Div(one,x)**——`Reciprocal<float>(f[4],f[4],64,26,{1,1,8,8})`，
  分母归一后直接倒数（省一次 ones 读取）；
  `:137` `FireScaleBoxes<STRIDE, QUALIFIED_N==32768 ? FRAME : STRIDE>`——N 差 1 连 mask 长度都分档。
- `:173-177` 别名 H11（N=32768）/H12（N=32769）。
- `:179-285 KernelFireHalfSpanPair<T,N,SPAN,COUNT,RAW_SCORE,ROW,BLOCKS>`：
  `:183-186` 资格断言：`COUNT<=SPAN && COUNT>SPAN-64 && SPAN<=ROW`——**尾块最多短 64 元素**；
  `:187` `Q=SPAN/4`（注意这里是 4 不是 8，half 平面密度不同）；
  `:219-245 TransformPair`：`:236-237` Div 用 `STRIDE/16` 次 repeat；
  `:238-243` RAW_SCORE 时 Reciprocal、否则 Div(Ones)；
  `:254-258 CopyOutput`：ext 参数的 srcGap 由
  `(SPAN*10 - ((COUNT*10+31)/32)*32)/32` 现场算出——**垫块字节几何写成公式而不是常量**。
- `:287-291` 别名 Span1112（ROW=768,BLOCKS=43）/ Span47（ROW=704,BLOCKS=47）。

#### fire_half_frame.h（190 行）
- `:25` 别名 `FireFrameStorageStock1112 = FirePairFrameStorage`（又一层转发）。
- `:27-36 KernelFireFrameStock1112`：half 尾帧 kernel，
  `:33-36` 断言仅 TILE=384、非 ROW、RAW3 的 half 尾合格。
- `:46-57 InitInputPhase`：`:49-55` RAW3 白名单比 frame 版多一项
  （`FRAME==384 && QUALIFIED_TAIL_N∈{32768,32769}`）。
- `:61-71/111-115/134-145` 三个函数用 **`template<bool WHOLE, bool rawFirst=...>` 默认参数**
  携带复合条件——调用点不用重复写条件（与 fire_frame.h 用成员 constexpr 的做法不同，两种风格并存）。
- `:148-189 Run`：`:159-161` FireFrameRunSchedule 解码；`:164` 注释"Overlap first raw/prior DMA
  with address-table setup"；`:177-178` TransformFirstRaw → InitPackedVA；
  `:181` 注释 "Cached f[6..10] are read-only throughout the batch loop"。

### 1.6 编排层

#### fire_storage.h（154 行）
- `:18-45 FireBufferedStorage<T,TILE,PAD,VA_WORDS,DOUBLE_PRIOR,ONE_WORDS,INDEX_WORDS>`：
  `:22-27` DEPTH/STRIDE/各段字节数全 constexpr，WORK_BYTES 向上取整到 512 再 +256；
  `:29-39` 各 BASE 逐级推导（half 时才插入 RF/PACK 段）；
  `:40` **`static_assert(VA_BASE+VA_WORDS*8 < 188416, "reserve the SDK temporary UB region")`**——
  每个派生类都继承这条 UB 红线断言；
  `:41-42` 32B 对齐断言（位或一次验六个常量）；
  `:43-45` 6 个游标/位图成员。
- `:48-78` 访问器 10 个，全部手工定位。
- `:79-100 AllocRaw/AllocPrior/AllocOut`：轮转 DEPTH 槽位，冲突才 Wait；
  `:90` prior 的事件号是 `2+priorSlot`——**raw 占 0/1，prior 占 2/3**；
  `:98` out 等 `MTE3_V`。
- `:101-118` Ready/Wait/Free 六个单行函数——事件语义集中一处。
- `:119-128 Drain`：按位图等清所有未决事件。
- `:131 FireStaticStorage`（PAD=8、DOUBLE_PRIOR=true）、
- `:133-138 FireFrameStorage`：`:135-137` 断言 TILE∈[128,1024] 且 %128==0、PAD==8 只许 half TILE512。
- `:140 FirePairFrameStorage = FireFrameStorage`（别名转发）。
- `:142-154 FireA2RowsStorage`：`:146-153` VA28 时 fp32/half 的 VA_BASE 各自断言精确值
  （162560/163072，VA 段恰好 112 字）。

#### fire_dispatch.h（315 行）—— 全部调度逻辑
- `:18-33 FireDispatchSkipBlock<REUSE>`：0x7b36 用 `activeMask=7`（每 8 核留 1）；
  0x7b38 用偶数核 <6，且 **`:28` 出口前 `PipeBarrier<PIPE_ALL>`**——空核带屏障退。
- `:35-51 FireDispatchWhole`：`:44`
  `const FireFrameTilingData schedule{{cores*FRAME, rowLanes*FRAME, FRAME}, rowLanes|(1U<<16)};`
  ——**栈上现造 tiling 结构体，不读 host tiling**（几何全在编译期已知）；
  `:45-48` KernelFireFrame 的 11 个模板实参全部用 `sizeof(DT_RAW_PRED)==sizeof(half)` 表达式填写。
- `:53-95 FireDispatchFloatPair43/40`：N==32768 走 A2F5、否则 A2F6Span/Add；
  43 核档 block==42 落 Tail512，40 核档 block==39 落 Tail320/Tail321。
- `:97-122 FireDispatchPairMain`：**用 #if FIRE_PAIR_QUAL11_IMAGE / FIRE_PAIR_HALF_SCORE_IMAGE
  在编译期裁掉不实例化的分支**（`:99-115`），兜底 `:116-121` 通用组合。
- `:124-137 FireDispatchPairTail`：half 走 KernelFireFrameStock1112(384)，fp32 走 KernelFireFrame<896,false,true>。
- `:139-161 FireDispatchPairs`：`:143` N 由 key 推出（0xb500→32768）；
  `:144-151` fp32 时按 `GetBlockNum()==43` 分档并**直接 return true**（`:150` 注释：
  "These FP32 paths return before the entry's final PIPE_ALL barrier"——**fp32 路自带收尾，
  提前 return 让入口少打一次全管道屏障**）；
  `:155` 现造 schedule `{8U*N, N, 832}`；`:156-159` block<39 主对、==39 尾帧。
- `:163-188 FireDispatchHalfSpanKernel/HalfSpan`：主档 704/768，尾档 384/512（N=32768）
  或 448/576+COUNT 385/513（N=32769）——**尾块形状也进模板**。
- `:190-212 FireDispatchSpans`：`:195` block>=47/43 早退；`:202-208` fp32 时
  `KernelFire<DT_RAW_PRED,832U>` 配现造 schedule（perCore 现场算 `(8*N+46)/47`）——
  **fp32 span 档复用 generic kernel**。
- `:214-230 FireDispatchRows`：`:220` 现造 `{16388U, 4097U, 832U}, (1U<<16)|5U`；
  fp32 走 F4、half 走 H10 别名。
- `:232-253 FireDispatchScheduledFrame`：`:239-242` 这一路**真读 host tiling**
  （GET_TILING_DATA_PTR_WITH_STRUCT 再拷进栈 schedule）；`:243-251` 0xb300 固定 768，
  否则 `FRAME = REUSE & 0x1fff; ROW = (REUSE&0x2000)!=0`——**key 低 13 位直接编码 TILE**。
- `:255-289 FireDispatchSmall`：0x7b36 half→Even8Half32、fp32→Inventory684+Stride64 存储；
  0x7b2e 按 dtype 分 Inventory684/EarlyOne684；其余 `:285-287` FlatComposite 的
  `RunPacket<66,33,REUSE==0x7b38>`。
- `:291-305 FireDispatchGeneric`：REUSE<=2 → TILE=64/256/832 的 KernelFire；
  否则 KernelFireRow（REUSE==5256 时 256）。
- `:307-315 FireDispatchSmallOrGeneric`：四个 0x7b** key 走 small，其余 generic。

#### fire_generic.h（201 行）—— Gather 通用路
- `:21` 注释 "Work is dead until the first raw/prior Gather; seed and broadcast areas are disjoint."
- `:22-50 MakeFireOutputOffsets<TILE>`：种子 40 项标量写（`:30-32`）→ S_V 对（`:34-35`）→
  TILE>256 时用 `Sub(raw,prior)*8 + Brcb + Add` 三步向量广播（`:39-42`）；
  否则 `:44-48` **倍增法**：`for(width=8; width<TILE; width*=2) Adds(dst[width*5], dst, width*4, ...)`——
  **log2(TILE) 次向量加替代 TILE 次标量写**。
- `:52-70 KernelFire<T,TILE,ROW>`：`:53-54` DEPTH/STRIDE=TILE+8；
  `:58-70 MakeOffsets`：同样 8 项种子 + 倍增（`:65-69`）。
- `:72-84 DecodeCoordinates`：**标量 for 循环版**解码（`:73-83` 逐条 Muls/Adds/Add/Mul，每条带 count）——
  与 frame/pair 的向量重排在源码形态上完全不同，但数学相同。
- `:85-120 Decode`：`:99-104` 激活后 **11 次 Gather**（6 raw + 5 prior，`:102-104`）；
  `:107-115` fp32 直接 Gather 进 out，half 先 Gather 到 PackedFloat 再 Cast。
- `:121-137 Bounds`：ROW 模式按 batch/lane 二维划分（`:124-131`），普通模式一维（`:133-136`）。
- `:139-148 LoadRawAndPrior`：两个 DataCopyPad + 两个 Ready。
- `:151-198 Run`：`:160-163` 首块 count 还要被 `t.n - firstPriorPos` 截断（**跨行不跨界**）；
  `:167-174` 建三张偏移表（prior = raw×5、raw×6，输出表用 MakeFireOutputOffsets）；
  `:177-196` 主循环：`pos != begin` 才重取（**首缓冲复用**），`:192-194` Free 三连，
  `:195 pos += count`（**count 可变，跨 prior 行时短块**）。
- `:201 KernelFireRow = KernelFire<T,TILE,true>`。

#### fire_small.h（216 行）
- `:18-39 FireComposite32Storage<T,PRIOR_WORDS>`：32 候选小档存储；
  `:28-32` 断言总尺寸精确到 7168/7872/7680/8384 四选一；
  `:38-39` **"native Div sources retain opposite bank groups"**——断言 fp32 时 ONE_BASE%512==256、
  half 时 (RF-ONE)%512==256，**Div 的两个源刻意落在不同 bank 组**。
- `:63-69 IndexInput()/Indices()`：同一 INDEX_BASE 的两个视图（VECIN 的 uint32 给 DMA、
  VECCALC 的 int32 给算法），`:63` 注释 "GM DMA uses the public VECIN contract;
  Gather sees the same physical index bytes."
- `:72-73` 两个存储别名（160/288 prior 字）。
- `:77-104` 三个 kernel 别名（FlatComposite / Inventory684 / EarlyOne684），
  全部指向 fire_small_common.h 的 Common，只换末两位 bool。
- `:81-95 FireHostComposite32Stride64Storage678`：仅换 INDEX_BASE（5120/5824）与 544 字表。
- `:106-122 FireEven8Half32Storage`：`:109-111` INDEX_BASE 用**表达式**算出并断言 ==5824。
- `:123-216 KernelFireEven8Half32`：`:126-150 LoadInputs`（`:139-141` 裸 `asc_duplicate` 建 ones；
  `:147-148` 索引表 DMA 单独 SetFlag<MTE2_V>(1)）；`:151-156 Activate`；
  `:158-182 DecodeGeometry`（`:163` `asc_gather(wPtr, rPtr, indexPtr, 8, 1)` 448 元素起手；
  `:165-181` 手填 repeat 的解码五连）；`:183-205 PackAndStore`（`:187-196` fp32 直接 gather 进 out、
  half 先 float2half 再 gather；`:199-204` V_MTE3/MTE3_V 事件对）；
  `:208-215 Run`：`:209` `pos = (blockIdx/8)*32`——**8 核一组共享 32 候选**。

#### fire_small_common.h（362 行）
- `:18-37 FireSmallActivate`：裸指令四连（half2float→×-1→exp→+1→div one）；
  **`:35 WaitFlag<MTE2_V>(1)`**——激活流水线里先等"索引表 DMA"事件 1，
  配 `:101` 注释 "Publish the later index DMA separately: activation only requires the first fence."
  （**索引表与数据的 DMA 分两条事件，激活只挡数据那条**——细节见下"容易想错"节）。
- `:39-44 KernelFireFlatCompositeCommon`：**9 个模板参数**
  （T,SINGLE,FULL,Storage,CAPI_PIPE,PACKET_GM,EARLY_RAW_C1,INVENTORY,EARLY_ONE），
  `:42-44` 两条互斥断言。
- `:49-58 PrepareEarlyOnes`：EARLY_ONE 全条件满足时把 ones 建表提前到 bind 之前。
- `:59-78 BindBuffers`：`:65-77` **表来源四态**：PACKET_GM 用 GM 常量表+offset、
  INVENTORY 用 FireSmallIndexGM678、否则 FireSmallIndexGM548、否则 **tiling 内存里 host 传来的表**
  （`:76 (tiling + tableOffset)`）。
- `:79-99 LoadInputs`：CAPI_PIPE 全条件时 `:86-89` 用**无 Pad 的整块 DataCopy**（192/160 字）
  ——块对齐时不付 DataCopyPad 的税。
- `:100-110 LoadIndices`：索引 DMA 与 SetFlag<MTE2_V>(1)。
- `:117-127 ActivateCount`：`:119-124` 非 EARLY_ONE 才重建 ones（否则复用提前建好的）。
- `:128-151 DecodeCountCoordinates`：`:131-132` TAIL 时 mask 才设 6*STRIDE；
  `:138-139` INVENTORY 模式 mask 用 192（**另一处 N==33 特化**）；`:148` 分母槽位 9 或 10 * STRIDE。
- `:152-168 ApplyCountStride`：INVENTORY 时 `:154-156` mask 128、src stride 0（纯广播乘）；
  否则 `:158-163` **SetMaskNorm → SetVectorMask(STRIDE) → repeat 参数乘 4 平面 → SetMaskCount**
  ——**一次乘法里 norm/count 两种 mask 模式切换**。
- `:169-200 PackCountOutput`：`:178-186` `#if FIRE_P8O_HALF_IMAGE` 里再分
  PACKET_GM 非尾块时**half 平面直排 gather**（float2half 成 planar 再 gather half），
  否则 gather 到 fp32 再转。
- `:201-214 StoreOutput`：COUNT_PIPELINE 时 `:207` 整块 DataCopy(160)，否则 DataCopyPad。
- `:215-228 RunCountPipeline`：激活→解码→缩放→打包→存储五步直排。
- `:229-242 ActivateGeneric`：高层 API 版激活（Muls/Exp/Adds/Div 各一次，带 count）。
- `:243-273 DecodeGeneric`：`:253-254` 两次大 Gather（6*STRIDE / 5*STRIDE）；
  `:256-263` 高层 API 解码 + `:261-262` **strideBinary{1,1,1,STRIDE/8,STRIDE/8,0}** 的
  4 平面 stride 乘（Mul<float>(f[0],f[8],STRIDE,4,...)）——用 repeat 参数一次盖四个平面。
- `:274-291 RunBlock`：三态分派（PACKET_GM 尾块 count 流水 / CAPI_PIPE 全档 count 流水 / generic）。
- `:292-304 RunPacketBlock<BLOCK,TOTAL,N>`：**尾块几何全部 constexpr**
  （`:295-301` POS/COUNT/FIRST/WRAPS/PRIOR_START/STRIDE/TABLE，TABLE=32/2080/4128）。
- `:306-325 RunPacket<TOTAL,N,SPARSE_EVEN>`：`:309-311` 断言 64<TOTAL<=72 且 556 包精确 66/33；
  `:313` SPARSE_EVEN 时 `block = logicalBlock/2`（**空核减半的另一种写法**）；
  `:314-324` block<2 各 32 候选、block==2 走尾块。
- `:326-361 Run`：FULL/SINGLE/多块三态；`:331-340` SINGLE 时按 count 分四档 STRIDE（8/16/24/32）
  ——**RunBlock<STRIDE> 模板实例按运行期 count 四选一**。

#### fire_activation.h（42 行）
- `:18-22 FireExpDenominator`：`Muls(-1)→Exp→Adds(1)` 三连。
- `:23-27 FireReciprocalRaw`：`Div(rf,one,rf,words)` + PIPE_V。
- `:28-32 FireActivateRaw`：两者串联（sigmoid 倒数）。
- `:33-42 FireActivateOne8Raw`：one8Full 时 Div 用 `{1,0,1,8,0,8}` 广播 8 元素 ×78 repeat；
  否则全长 Div。

### 1.7 host 侧 tiling_key_fire_candidate_decode_fusion.h（32 行）
- `:21-27 ASCENDC_TPL_ARGS_DECL`：DT_RAW_PRED∈{FLOAT,FLOAT16} ×
  REUSE 16 位全量清单 **88 个值**（0,1,2,2001,3064,…,46595）。
- `:29-33 ASCENDC_TPL_SEL`：**实际只实例化一个子集**——
  fp32 × {0,2,49920,50048,45824,46336,46337,45696,31534,31540,45632,31542,31544}（13 个）
  + fp16 × {46593,46595}（2 个），合计 **15 个编译实例**。
  即：声明 88 个 key 是为了 host 侧查表齐全，真正编进 bin 的只有 15 条直线代码。

---

## 二、好在哪里

1. **文件 = 算法层，模板 = 配置**，两个正交维度（全库）。
   想看"地址怎么算"只去 fire_pair_address.h / fire_frame_addresses.h；
   想看"哪个形状走哪条路"只去 fire_dispatch.h。我方 1886 行单文件里这两件事搅在一起。
2. **VA 地址表是核心抽象，且只在两个文件里实现**（fire_tensor_common.h:20-82 + 两个 address 头）。
   标量阶段建表 → 一次 S_V 同步 → 之后整表只读（fire_frame.h:56 注释），
   转置全部走 `scatter_vnchwconv`（fire_tensor_common.h:34-41）。表建立一次、五个相位复用
   （FireAdvanceVA / VA_PHASE_ADDS，fire_pair_address.h:62-73、fire_frame.h:395-416）。
3. **UB 布局全部 constexpr + 全部断言**（fire_storage.h:40-42；fire_pair_storage.h:31-37 断言
   水位精确等于 182752/182912/183136；fire_a2_rows.h:146-153 断言 VA_BASE 精确到字节）。
   改任何一段布局，编译立刻报错并指出精确值。我方用注释记 UB 水位，他们用 static_assert 锁死。
4. **合法性墙**（fire_frame.h:150-174 八条；fire_pair_driver.h:33-65 十余条；
   fire_a2_rows.h:38-57 六条）：非法模板组合直接编译失败，不存在"运行期配置错了悄悄走慢路"。
5. **现造 tiling**（fire_dispatch.h:44、155、202-208、220）：几何编译期已知时栈上构造
   `FireFrameTilingData`，**连 tiling 结构体读取都省了**；只有 FireDispatchScheduledFrame（:239）
   一路真读 host tiling。
6. **dtype 条件编译进模板默认值**（fire_pairs.h:20-28、fire_indices.h:26-36）：
   `FIRE_TU_KIND(DTYPE_RAW_PRED)` 令同一份头在两种 dtype 产物里自动换索引（fp16 时 v/2），
   表只需维护一份。
7. **常量索引表链进 bin**（fire_indices.h:21-176 三张表，alignas(256)，尺寸逐一 static_assert）：
   注释 :20 直说"avoids per-launch index generation"。对比 GDUT 运行期建表 1230 cycle，
   nju 把"表"直接变成零启动开销的只读数据。
8. **重叠流水有意识布置**：首块 DMA 与建表重叠（fire_frame.h:437 注释 + :438-447；
   fire_half_frame.h:164 同款注释）；prior 转置搭 raw 的 Exp 窗口（fire_pair_driver.h:194-201）。
9. **事件号槽位规划**：raw 0/1、prior 2/3（fire_storage.h:90、103-104），half pair 存储里
   raw/raw-out 各占位段（fire_pair_storage.h:139-163）——事件 ID 冲突被结构性地排除了，
   这正是我方 v61 死锁撞上的那类问题。
10. **尾块进模板**：Tail320/512/513/321（fire_a2_pairs.h:51-62）、Span 1112/47
    （fire_half_pairs.h:287-291）、垫块字节几何写成公式断言（fire_pair_tail.h:30-32）。
    我方尾块是运行期分支。
11. **32 候选小档专用全套**（fire_small.h/fire_small_common.h）：整块 DataCopy 免 Pad（:86-89）、
    数据/索引双事件分离（:35 与 :101-110）、ones 提前建（:49-58）、
    count 四档 STRIDE 模板实例（:331-340）——小 case 每一微秒都被抠过。
12. **编译实例收敛**（tiling_key :29-33）：声明 88 个 key，只选 15 个实例——
    bin 体积可控，且每条实例是一条无分支直线。

---

## 三、不容易想到的

1. **地址压 13 位、丢低 5 位**（fire_tensor_common.h:24-25 `(addr>>5)&0x1fff`）：
   vnchwconv 的 VA 表条目一个 uint64 装 4 个地址，粒度天然 32B。
   这意味着**所有参与转置的缓冲必须 32B 对齐**——fire_storage.h:41-42 的 32B 断言就是为它服务的。
   想错的人会把任意 offset 塞进去然后低位悄悄丢失。
2. **"整数加法当浮点取负"**：
   fp32：`Adds<int32_t>(rf, rf, INT_MIN, 9984)`（fire_pair_driver.h:216-218）；
   fp16：`Adds<int16_t>(signedRaw, signedRaw, -32768, 9984)`（fire_half_pairs.h:103-104、:221-222）。
   IEEE 符号位翻转 = 位型加最高位。**一条整型 Adds 替代一次浮点 Muls**，
   且 A2F6Add 的输入本身就是符号位编码的（模式名即提示）。
3. **向量指令给"地址表"做算术**（fire_frame.h:395-416、fire_pair_address.h:62-73、fire_a2_rows.h:83-94）：
   VA 表里的地址是 int16 数组，相位间的地址差恰好是常数——
   于是"5 个相位的表"退化为"1 张表 + 4 次 asc_add_scalar"。
   UB 省 4/5，标量建表时间也省 4/5。前提是表只读、相位可平移——所以有 VA_PHASE_ADDS 资格断言
   （fire_frame.h:153-155）。
4. **score 借住 ones 缓冲**（fire_frame.h:68-69、:78-80、:233-235）：
   SCORE_IN_ONES 时 sigmoid 分母写在 `Ones()+64` 起，score 相乘直接从那里读——
   省一整个 STRIDE 平面的 UB。用布局记账换空间。
5. **广播除法不用广播数据**：`Div<float>(rf, one, rf, 64, 48, {1,0,1,8,0,8})`
   （fire_frame.h:356-357；fire_activation.h:37-38 同款）——
   BinaryRepeatParams 的 stride 组合让 8 元素 ones 向量在 repeat 维度上循环复用，
   **ones 只建 8 个元素**（fire_frame.h:442 `Duplicate(one,1.0f,HALF_ONE8?8U:FRAME*6)`）。
   我方是把 ones 造全长再除。
6. **轮转起步对冲访存热点**（fire_pair_driver.h:255 `pair=(iteration+cohort)&3`，
   fire_half_pairs.h:39 同款）：cohort=block&3，39 个核分 4 组错开处理哪一对先做——
   4 对数据在 GM 里相距 2*N，**同时开跑的核不会都敲同一条 cache line 邻域**。
7. **用指针数值当状态**（fire_frame_phases.h:93-97）：
   不存"当前 raw 是槽 0 还是 1"的成员，而是拿 `rf.GetPhyAddr()` 与 `RawFixedSlot(0)` 比较得出。
   状态即地址，少一个可失同步的变量。
8. **地址即选择的 slot 派发**（fire_dispatch.h:247-249）：
   `FRAME = REUSE & 0x1fff; ROW = REUSE & 0x2000;`——**tiling key 本身当位域用**，
   低 13 位是 TILE、第 13 位是 ROW。key 不再只是路由 ID，还是参数包。
9. **fp32 路提前 return 换掉入口屏障**（fire_dispatch.h:150-151 注释）：
   pair 的 fp32 分支自带收尾，return true 让入口 cpp 最后那次 PIPE_ALL 对它不生效——
   **把"公共收尾屏障"变成"可选收尾屏障"**。与我方 31 处 PIPE_ALL 的思路相反。
10. **Reciprocal 替代 Div(one, x)**（fire_half_pairs.h:119-120、:239-240）：
    归一化分母确定后直接硬件倒数（UnaryRepeatParams{1,1,8,8}），
    省一次 ones 向量读和一条 Div 的微码开销。两种 sigmoid 收尾并存、按资格选。
11. **常量表 + 编译期换算消灭 half/fp32 双份数据**（fire_indices.h:26-36）：
    不是运行期判断 dtype，而是让同一个宏在两个编译产物里展开成不同的字面量表——
    表零份冗余、运行期零分支。
12. **空核减半的两个变体**：mask 式（fire_dispatch.h:20-24 每组 8 核留 1）与
    除二式（fire_small_common.h:313 `block=logicalBlock/2`）——
    同一问题两种解，按 key 的硬件约定选。

---

## 四、容易想错的

1. **30 个文件 ≠ 30 份信息**。fire_pair_common.h 是 20 行纯 include（:18-20）；
   fire_pairs.h 51 行里近 30 行是别名和宏；fire_a2_pairs.h 62 行全部是别名。
   **真正装代码的约 20 个文件**。按文件数估工作量会高估，按"最短文件"估复杂度会低估
   （fire_frame.h 462 行一个文件里塞了 11 参数类 + 8 条断言 + 5 个相位构建器）。
2. **别名链要追三层**：`KernelFireA2F5Pair`（fire_a2_pairs.h:33）→ `KernelFireFixedPair`
   （fire_pair_driver.h:25）→ 实际行为由 9 个 bool + 1 个 enum 决定。
   grep 类名找不到定义、找到定义还要反推 MODE 枚举值。**读代码的成本从"翻文件"变成"追别名"**。
3. **宏 undef 游戏**（fire_indices.h:178-183、fire_small_indices.h:32-37）+ 反复 include
   （fire_index_segments.h:16 注释自曝）：**同一头文件被 include 多次是刻意的**，
   因为每个用表的头都要"重新定义宏→展开→undef"。若以为宏全局只定义一次、或以为
   include guard 挡住了二次展开，读表值时会算错。
4. **同构三兄弟**：KernelFireFrame（fire_frame.h）/ KernelFireFrameStock1112（fire_half_frame.h）/
   KernelFireA2Rows（fire_a2_rows.h）结构 80% 相同（LoadFirst→PreprocessEarlyRaw→InitPackedVA→
   PreparePrior→batch 循环→Drain），但资格断言、barrier 编排（fire_a2_rows.h:202-216 H10 与
   fp32 不同）、存储类全不同。**改一个不会修好另两个**；评审时三处都要看。
5. **两套事件约定并存**：FireBufferedStorage 系输出用 V_MTE3（fire_storage.h:105-106），
   FireHalfPairStorage 输出用 MTE3_V（fire_pair_storage.h:148-155）——方向相反的两个事件对。
   在错误的存储上调错误的 Wait 会死锁或漏等。Drain 的位段也各不相同。
6. **VA 表偏移数字双体系**：4/24/72/92/132/152 这些"槽位"是 uint64 字偏移（表内），
   而表项内部又是 13-bit×4 打包。fire_frame.h:106 的 INPUT_WORDS=72 是唯一给了名字的，
   其余全是裸数字。**手算一个槽位错一位，转置就搬错平面，且不报错**。
7. **首缓冲特殊路径**：iteration==0 不重新 LoadPair（fire_pair_driver.h:173）、
   rawFirst 配置不 FreeRaw（fire_frame.h:299-301）、rawFirst 时 RawReady 时机不同
   （fire_frame.h:335-340）。忘记哪个分支是特例，就会重复加载或漏 fence。
8. **EARLY_RAW_C1 的事件 1**（fire_small_common.h:35 在激活里等 MTE2_V(1)，:101 注释解释
   "activation only requires the first fence"）：乍看像等错事件——索引表还没用就要等它？
   实际是**激活尾部的这次 Wait 恰好挡在第一次 Gather 之前**，一次等待两用。
   以为是笔误而"修掉"它，gather 就会读旧表。
9. **count 是可变的**（fire_generic.h:177-195 `pos += count` 且 count 被 prior 行边界截断）：
   以为 TILE 固定步进就会跨 prior 行读越界。同样 fire_small_common.h:347-350 的 wraps 逻辑
   （priorStart 归 0、priorCount=t.n）是处理"32 候选横跨两行先验"的特例。
10. **QUALIFIED 前缀不是装饰**：QUALIFIED_SCORE_ROTATE / QUALIFIED_HALF_SCORE /
    QUALIFIED_ROW_N==4097 这些参数**同时是"资格锁"和"选择器"**——
    断言（fire_pair_driver.h:36-42）把它们与模式互斥绑死。
    随手多传一个 true 不是开启优化，而是编译失败（这是好事，但读代码时容易当成普通 bool）。

---

## 五、与我方对照（我方 fire 1886 行单文件 vs nju 30 文件）

| # | 维度 | 我方（1886 行单文件） | nju（入口 70 + 28 头 4,413 行） |
|---|---|---|---|
| 1 | 总行数 | 1,886 | **4,445**（多 2.4 倍）——模块化不是省代码，是换组织 |
| 2 | 单文件最大 | 1,886 | 462（fire_frame.h） |
| 3 | 候选数/形状 | 运行期 if + SMALL_CASE_CAND 阈值 | 模板参数 + 资格断言，15 个编译实例（tiling_key:29-33） |
| 4 | tiling 读取 | 每路径读 tiling 结构体 | 大多现造（fire_dispatch.h:44,155,220），仅 1 路真读（:239） |
| 5 | 转置/重排 | 标量 pack | VA 地址表 + vnchwconv（fire_tensor_common.h:30-42） |
| 6 | 索引表 | 运行期建 | GM 常量链进 bin（fire_indices.h:21-176） |
| 7 | UB 布局 | 注释 + 人工核对 | constexpr + static_assert 精确值（fire_pair_storage.h:31-34） |
| 8 | 事件管理 | 31 处 PIPE_ALL + 手工对 | 槽位规划（raw0/1、prior2/3）+ Drain 收口 |
| 9 | 尾块 | 运行期分支 | 尾 kernel 进模板，垫块几何编译期证明（fire_pair_tail.h:30-32） |
| 10 | 收尾屏障 | 每路必打 | fp32 路提前 return 免公共屏障（fire_dispatch.h:150-151） |

**收益（他们拿到的）**：
- 每个编译实例是直线代码，无运行期配置分支；资格断言让"错误配置"根本活不到运行期。
- 读某个主题（存储/地址/调度/数学）只需要打开 1-2 个文件——我方查一个 UB 偏移要全文搜。
- UB 水位、事件槽位、垫块字节这些"曾经靠背诵"的知识全部固化为 static_assert，
  **评审者不需要信任注释，编译器替他核对**。

**代价（他们付出的，我方不必羡慕的部分）**：
- **别名税**：fire_pairs.h + fire_a2_pairs.h 共 113 行几乎全是转发；追一个类要跳三层。
- **include 顺序税**：fire_index_segments.h 被刻意反复 include + 反复 undef
  （:16 注释自曝），宏的作用域完全靠 #undef 纪律维持，改一处宏名要全局对账。
- **重复结构税**：三个 frame 同构 kernel、两套 sigmoid 收尾、三套 pair 存储、
  两种"空核减半"——同一概念在不同资格组合下复制了 2-3 份，修 bug 要三处同步。
- **跳跃阅读税**：读 KernelFireFrame::Run 一行 `Phases::Init(*this)`，
  实际展开要经过 fire_frame_phases.h → fire_frame_addresses.h → fire_tensor_common.h 三个文件、
  深度 4 层模板。**我方单文件虽然长，但任何一个函数从上往下读是连续的**。
- **30 文件本身不是得分点**：08 号已证行数与分数无正相关。nju 得分靠的是
  "候选数/几何全部编译期化 + VA 表抽象"，文件拆分只是让这套东西**可维护**的手段。
  反过来说：我方把 1886 行拆成 30 个文件而**不改运行期分支**，什么也得不到。

**可移植的最小集**（按性价比排序）：
1. `static_assert(水位精确值)` 锁 UB 布局（fire_pair_storage.h:31-34 的写法，半天可抄）；
2. 事件槽位规划 raw0/1、prior2/3（fire_storage.h:90,103-104，防 v61 式死锁复发）；
3. 现造 tiling 替代读 tiling（fire_dispatch.h:44，几何已知路径全适用）；
4. 8 元素广播 Div（fire_activation.h:37-38，替代全长 ones）；
5. 尾块进模板 + 垫块几何断言（fire_pair_tail.h:30-32）。
6. （重活，选择性做）"地址表 + vnchwconv" 抽象——这是他们全部重排性能的根，
   但同时是理解成本最高的一块（fire_tensor_common.h:20-82 全家）。

---

## 附：实测数字登记（抄自原文）

| 数字 | 出处 |
|---|---|
| 入口 70 行 / 6 大类路径 | 08 号已录 |
| tiling_key 声明 REUSE 88 值、实际实例化 15（fp32×13 + fp16×2） | tiling_key:21-33 |
| FireSmallIndexGM548 = 512×u32 = 2048B | fire_indices.h:21-23 |
| FirePacketIndexGM556 = 1152×u32 = 4608B | fire_indices.h:37-170 |
| FireSmallIndexGM678 = 544×u32 = 2176B | fire_indices.h:172-176 |
| FireEven8Half32Index = 608×u32 = 2432B | fire_small_indices.h:21-30 |
| VA 地址 13-bit/项、32B 粒度、4 项/字 | fire_tensor_common.h:24-25 |
| pair UB 水位精确值 182752/182912/183136，红线 188416 | fire_pair_storage.h:31-34 |
| A2 尾档 UB 精确值（RAW 27648 / PRIOR 55296 / OUT 78336 / WORK 124416 / VA 到 177792） | fire_pair_storage.h:102-105 |
| ROW896 VA28 VA_BASE=162560（fp32）/163072（half） | fire_a2_rows.h:147-152 |
| 33 候选轮转（channels 32 缓存、priors 33 行） | fire_index_segments.h:16-17 |
| VA_GROUP28 每相位 48 字、VA_GROUP38 每相位 80 字 | fire_a2_rows.h:89 / fire_pair_address.h:148 |
| ROW=768 中档 42 核；ROW=832 主档 39 核；尾块各占 1 核 | fire_pair_driver.h:290-296 / fire_pair_tail.h:128 |
| 小档 32 候选 8 核一组（pos=(blockIdx/8)*32） | fire_small.h:209 |
| KERNEL 11 参数（frame）/ 11 参数（pair）/ 9 参数（small） | fire_frame.h:26 / fire_pair_driver.h:22 / fire_small_common.h:39 |
