# 39 · qunzhongjia swiglu 剩余部分：dispatch 全树、pipelined/double_buffered 全分支、变体全家桶逐行

> 本轮实际逐行读取（op_kernel/ 下，基目录 `2026_elec_operator_competition/preliminary/submissioins/qunzhongjia/code/swiglu/op_kernel/`）：
> - `swi_glu_dispatch_impl_1.h` 全文 435 行 + `swi_glu_dispatch.h` 全文 103 行（52 条 PATH 的完整分派树）
> - `pipelined_cube_swi_glu.h` 194 + `pipelined_cube_swi_glu_impl_2.h` 485 + `_impl_3.h` 45（impl_1 375 行已见 02 号）
> - `double_buffered_pair_cube.h` 199 + `_impl_1.h` 1-160、264-478（160-264 已见 13 号）+ `_impl_2.h` 488 + `_impl_3.h` 46
> - 入口与基础设施：`swi_glu.cpp`（kernel 入口，94 行）、`swi_glu_tiling.h` 57、`tiling_key_swi_glu.h` 34、`cube_slot_sync.h` 82、`CMakeLists.txt` 15
> - 向量小 case 全家：`tiny_vector` 193 / `tiny_columns` 113 / `small_m_vector` 172 / `batched_tiny_vector` 168 / `batched_row_gemv` 127 / `scalar_channel` 96 / `scalar_feature` 106 / `aligned_row_gemv32` 99 / `sub_block_gemv4` 173 / `single_tiny` 18
> - Cube 变体：`direct_pair_cube` 172 / `slim_direct_cube` 268 / `unaligned_tile_cube` 103 / `projection_stream_case3` 217 / `single_consumer_pair_cube` 257
> - packed 家族外壳与第二分支：`packed_multi_block_gemv.h` 188 / `_impl_2.h` 296 / `packed_sub_block_gemv.h` 123 / `_impl_2.h` 118
> - 公共层另两份：`swi_glu_common_1.h` 415 / `swi_glu_common_2.h` 342（common.h 439 已见 02 号）
> 合计本轮新读约 **6,400 行**。至此 qunzhongjia swiglu op_kernel 44 文件 10,095 行全部逐行覆盖。

## 一、实现方式

### 1.0 同源副本对照表（md5 + diff 实证，非猜测）

| 文件 | 副本 | md5（前 8 位） | diff 差异行数 | 判定 |
|---|---|---|---|---|
| double_buffered_pair_cube_impl_1.h (478) | _impl_2.h (488) | d7f227a7 / 07f42b36 | 666 行（^[<>] 计数） | **非副本**：不同 TILING_KEY_VAR 分支的独立特化 |
| pipelined_cube_swi_glu_impl_1.h (375) | _impl_2.h (485) | 4d15e8db / e94d8036 | 616 行 | **非副本**，同上 |
| packed_multi_block_gemv_impl_1.h (422) | _impl_2.h (296) | cf4c2d66 / 55d9e0ad | 564 行 | **非副本** |
| packed_sub_block_gemv_impl_1.h (437) | _impl_2.h (118) | 856dbb5f / 83c9c2e4 | 419 行 | **非副本** |
| swi_glu_common.h (439) | _1.h (415) / _2.h (342) | 9fa0b97b / 47ecca14 / 88d5928d | 696 / 621 行 | **非副本**：三份**不同演化层**的模板工具库（common.h 含 80 行 using，_1/_2 无） |

结论：**44 文件 md5 全部互不相同，零逐字副本**。所谓 `_1/_2` 实为"同一类在不同 TILING_KEY_VAR 下的不同编译分支实现"——见 1.2 的机制解释，它们不是冗余拷贝，而是**每 key 只编译一个分支**的物理隔离（02 号文档"名字带 _1/_2 的是同一份代码的多份副本"的说法**被实证推翻**）。

### 1.1 入口：一个 kernel 函数 + 一棵编译期分派树

- `swi_glu.cpp:63-70`：`__global__ swi_glu` 唯一入口，`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)` 设默认任务型，然后一行 `SwiGluDispatch<DT_INPUT_X, PATH> dispatch; dispatch.Run(...)`。**入口本身 8 行**，一切差异都在模板参数 PATH 里。
- `tiling_key_swi_glu.h:19-23`：`ASCENDC_TPL_ARGS_DECL` 声明 PATH 模板参数，取值 0..51 共 **52 个**（0,1,...,51 逐个列出）。
- `tiling_key_swi_glu.h:24-34`：`ASCENDC_TPL_SEL` 按 key 裁剪：11265/12033 两个 key 保留全部 52 个 PATH 值，**其它 key 只保留 11 个**（43,46,48,44,49,50,45,47,51,0,1）——没被任何 shape 命中的 PATH 直接从编译单元剔除。
- `swi_glu_dispatch_impl_1.h:410-434`：`Run` 用 `if constexpr` 一棵二叉树把 52 个 PATH 分进 12 个 Route：`PATH>=43→Route0`、`42→Route1`、`>=38→Route2`、`>=36→Route3`、`>=32→Route4`、`>=26→Route5`、`>=23→Route6`、`21/22→Route7`、`>=17→Route8`、`>=14→Route9`、`0/4/5→Route10`、**其余（1,2,3,6-13）→Route11**。
- `swi_glu_dispatch.h:19-103`：Route0-11 + SpecializedRoute0-8 的纯声明（无实现体），实现全部在 impl_1——**声明与实现分文件**，头文件 103 行全是函数签名。

### 1.2 同一类的"多签名"声明：每个 key 长出不同参数个数

`pipelined_cube_swi_glu.h:20-28`：
```cpp
#if (TILING_KEY_VAR == 11265UL)
template <...Cores, Iterations, TileN=64, TailIterations=Iterations, FullCores=Cores>
class PipelinedCubeSwiGlu { ... };
#endif
#if !(key==11265)
template <...Cores, Iterations, TileN=64>          // 少两个参数
class PipelinedCubeSwiGlu { ... };
#endif
```
两个 `class PipelinedCubeSwiGlu` **同名不同签名**，靠互斥 `#if` 各自编译。`double_buffered_pair_cube.h:20-34` 同样三选一（11265/12033 无 Iterations 参数；12801/13057 有；默认分支还继承 `PairCubeCommon`）。这解释了 1.0 表里"差异≈全文"的原因：`_impl_1.h` 里的模板定义写在 `#if key==11265/12033` 里、`_impl_2.h` 写在互补分支里，连成员函数个数都不同（pipelined.h:53-111 两个分支的私有成员列表完全不同）。

### 1.3 Route 全景（PATH→类→参数编码）

| Route | PATH | 类 | 关键模板参 | 出处 |
|---|---|---|---|---|
| Route0/SR0 | 43 | SubBlockGemv4 | —（d=4 极小） | dispatch_impl_1:35-38 |
| SR1 | 44 | AlignedColGemv<D=64,2> | 64,2 | :46-48 |
| SR2 | 45 | PipelinedCubeSwiGlu / SingleConsumerSwiGlu | 256,32,16,4 或 256,64,16,3,64 | :57-66 |
| SR3 | 46 | AlignedColGemv<32,1> 或 AlignedRowGemv32 | 按 key 选 | :76-82 |
| SR4 | 47 | PipelinedCubeSwiGlu<128,64,16,4,128> | | :91 |
| SR5 | 48 | ScalarChannelSwiGlu | —（d=1 标量） | :101-103 |
| SR6 | 49 | PackedSubBlockGemv（12033 加 tiling 参） | | :112-118 |
| SR7 | 50 | PackedMultiBlockGemv（11265/12033 加 tiling 参） | | :127-134 |
| SR8 | 51 | PipelinedCubeSwiGlu<256,128,16,16> 或 <256,128,20,7,128> | | :143-148 |
| Route1 | 42 | BatchedTinyVectorSwiGlu<13,7,true> | 13,7,true | :183-186 |
| Route2 | 38-41 | TinyColumnsSwiGlu（41 走 tiling_data，其余 nullptr） | PATH==39?0:13, PATH!=40 | :194-214 |
| Route3 | 36/37 | SmallMVectorSwiGlu<512 或 0,512> | | :222-231 |
| Route4 | 32-35 | SlimDirectCube<64, fixedD, PATH==35> | fixedD=32?256:(33?128:0) | :239-247 |
| Route5 | 26-31 | SlimDirectCube<128, fixedD, PATH==29, true, PATH>=30> | fixedD=(26/30?256):(27/31?128:0) | :255-263 |
| Route6 | 23-25 | SingleTinySwiGlu（25 走 tiling_data） | PATH==23?13:1 | :272-288 |
| Route7 | 21/22 | BatchedTinyVectorSwiGlu<13 或 0, 4> | | :296-305 |
| Route8 | 17-20 | SmallMVectorSwiGlu<fixedD> | fixedD=17?64:(18?128:(19?256:0)) | :313-329 |
| Route9 | 14-16 | ScalarFeatureSwiGlu（15）/ TinyVectorSwiGlu | PATH==14?13:0 | :337-354 |
| Route10 | 0/4/5 | KernelSwiGlu<mode 0/1/2> | 唯一 Init/Process 风格类 | :362-377 |
| Route11 | 1,2,3,6-13 | SlimDirectCube 或 RunCube | tileM=32/128 按 PATH | :384-402 |

三个信息密度点：
- **参数即路径**：`fixedD`/`Single`/`Resident`/`FullTile` 全是模板实参，运行时零分支（dispatch_impl_1:245, :261-262, :327, :391-394）。
- **KERNEL_TASK_TYPE 精确到 PATH**：Route2 里 38→9729、39→9985、40→10241、41→10497 四个 `if constexpr` 各设一次（:194-205）；每个 Route 都如此（:35,46,63,75,101,127,183,273-279,297-300,313-323,337-344,363-369）。
- **workspace 判空提前退**：Route4/5/11 都先 `ResolveWorkspace`，空则 `return`（:239-242, :255-258, :384-387）——cube 路没有 workspace 直接不出活。

### 1.4 tiling 结构体：三段式 + 编译期布局校验

`swi_glu_tiling.h:22-33` `SwiGluDirectTilingData`：path/reserved0/m/d/dAlign/tileN/usedCoreNum/taskM/taskNum/taskN 十字段。
`:35-44` `SwiGluTilingData` = dimensions 前缀 + `TCubeTiling` + **gatherOffsets 数组直接内嵌**：12033 时 `alignas(32) uint32_t gatherOffsetsA[1024]`，11265/12033 时 `gatherOffsetsB[2000]`——host 把 1024/2000 项 gather 表塞进 tiling 一次下发。
`:46-48` 两条 `static_assert`：`offsetof(...,dimensions)==0` 与 `sizeof(DirectTiling)==offsetof(...,cubeTilingData)`——**Tiny/Direct 两结构共享二进制前缀**，host 端可按前缀截断下发。
`:50-57` `SwiGluTinyTilingData` 仅 24 字节（path/reserved0/m/d），`static_assert(sizeof==24)`。

### 1.5 入口文件的三条平台级 hack（swi_glu.cpp:71-94）

仅当 key ∈ {11009,11265,11521,11777,12033,12289,12545,12801,13057} 且 **非 DUMP、非 TIMESTAMP**（:71-75）：
- `:77-88` 定义 `FastGetUserWorkspace(workspace) = workspace + RESERVED_WORKSPACE`，然后 `#define GetUserWorkspace FastGetUserWorkspace`——**宏重载平台 API**，跳过系统 workspace 头部检查。
- `:89` `#define cce_kernel cce_kernel, aligned(512), section(".text.hot")`——kernel 入口 512 对齐 + 热段。
- `:90-93` AIV-only 的 6 个 key（11009/11265/11777/12289/12545/12801）把 `set_ffts_base_addr` 置为空操作——AIV-only 不需要 FFTS 基地址。

### 1.6 CubeSlotSync：4 槽双工 crosscore 协议

`cube_slot_sync.h:30-80`：Ready/WaitReady 用 flag `0x6/0x7/0xB/0xE`（PIPE_FIX 发），Consumed/WaitConsumed 用 `0x8/0x9/0xC/0xF`（PIPE_MTE3 发）——**8 个独立硬件 flag 编码 4 个槽位的"就绪/已消费"两向**。if-else 链而非数组（:32-40），编译期把 flag 常量内联。

### 1.7 PipelinedCubeSwiGlu 非 11265 分支的三个新招

- **批量预取**（impl_2:167-188 `PrefetchBatch<First,Count>`）：12033 路径一次搬 1 或 2 个 tile——`Count==2` 时用 `DataCopyParams{2, 2*Cap*sizeof/32, 2*Cap*sizeof/32, 0}`（:183-185）**一张快表搬双 tile**，static_assert 锁死合法组合 `(0,1)/(1,2)/(3,1)`（:171-172）。
- **sigmoid 两种形态之一**（impl_2:212-221 `EpilogueBatch`）：`Muls(-1)→Exp→Adds(1)→Div(ones,sig)` 得 sigmoid，再 `Mul(g*sig)`、`Mul(*u)` 三步乘法。`:222-224` 注释原文：*"A2 CrossCoreWaitFlag blocks later dispatch. Queue this output before waiting for future input."*——SetFlag+WaitFlag V_MTE3 成对插在算完之后、搬出之前，**用同步对替代长等待**。
- **行基址硬编码分组**（impl_2:254-260）：`Groups==4→baseRow=grp*128`；`Groups==10→grp<8 ? grp*832 : 6656+(grp-8)*768`——8 组 832 行 + 2 组 768 行的非均匀行分配写死在 constexpr 里。
- M 的分段特值（pipelined.h:128-131）：`Groups==4→512、Groups==10→8192、否则 TM*Groups*Iterations 或 4096`——三种 shape 直接给常量。
- 编译期容量链（pipelined.h:152-174）：`D%N==0 && TM%32==0`（或 %16）、L0A `TM*D*2B<=64K`、L0B `N*D*2B<=64K`（SplitL0B 时单份）、L0C `2*TM*N*4B<=128K`、UB `((2*InSlots+3+OutSlots)*Cap+2N)*2B<=192K`——**五级 static_assert**。
- SplitL0B 判据（pipelined.h:137）：`2U*N*D*sizeof(T) > 64K` 时 InSlots/OutSlots 从 4 降 2（:154-155）。

### 1.8 DoubleBufferedPairCube 全分支

- **11265/12033 分支的权重先行**（impl_1:25-42 `SharedStageebbd2e0f1a`）：B1 布局 `b1[N*16U]` 处放 w2（:33），`SetFlag(MTE2_MTE1,EVENT_ID2)` 在 A 加载之前发出（:34）——**B 的 fence 排在 A 搬运语句之间**，事件 2 先于事件 0。
- **fence 复用注释**（impl_1:79-80，12033 分支）：*"The first A load and its MTE1_M fence also order the preceding resident B load."*——12033 不再单独对 B 发 fence，靠首次 A 加载的 fence 顺带约束常驻 B。
- **A2 双半分载**（impl_1:124-161 `ComputeStage6e2aa2f7`）：a2_0/a2_1 各 HM=TM/2 行，两段 `LoadData` 循环之间夹 `WaitFlag(M_MTE1,EVENT_ID1)`（:143-149），Mmad `k=D, cmatrixInitVal=true`（:156-160）。
- **12033 的 Store**（impl_1:407-421）：`static_assert(DoubleA2 && DoubleC, "Two independent producer buffers")`（:409）——双缓冲前提编译期锁死；Fixpipe `nSize=2N, mSize=TM, srcStride=TM, dstStride=2N, F322F16`（:413-419）。
- **12801/13057 的 unitFlag=3 链**（impl_2:144-170 `ComputeStage90cd7c22`）：`mad.unitFlag=3`（:156）+ 6 条 Mmad 交错 `SharedStageab5685b342`（下一轮 B2 预载，:163）——**Mmad 与 B2 的 LoadData 在同一 M 管线内交织**；对应 Fixpipe 侧 `fix.unitFlag=3`（impl_2:331）配对。
- **TM==48 的三分支布局**（impl_3:26-42 + impl_2:455-484）：I==0 走 32 行（A2@0），I==1 走 48 行（**A2@32*D**、c1@2*32*N，impl_2:479-480），I>=2 走 48 行（**A2@80*D**、c2@2*80*N，impl_2:457-458）——A2/CO1 的偏移 `32*D`、`80*D` 是硬编码常量，非 I*sizeof 公式。
- **PrepareAll 链**（impl_2:28-72 + impl_1:445-474）：Iterations>=3 才 SetFlag(MTE1_MTE2,EVENT_ID0)（impl_2:56-58）、>=4 预取 x3（impl_1:465-471）、>=5 预取 x4（impl_2:64-70）——**预取深度按 Iterations 编译期裁剪**。
- **Drain 收尾**（impl_1:353-386）：按 `Iterations>=2`、`DoubleC`、`SplitL0B` 组合决定等哪些 EVENT_ID（:362-384）——收尾等待清单也是编译期生成的。

### 1.9 SlimDirectCube：4 槽轮转的通用 Cube 骨架

- `slim_direct_cube.h:67-87` 主循环：`slot = local % 4`、`off = (core*4+slot)*2*plane`；AIC 侧 `local>=4` 才 WaitConsumed（:75-77）→ Compute → Ready；AIV 侧 WaitReady → Epilogue → Consumed（:82-86）。
- **AIC 收尾对齐**（:88-92）：主循环外补一轮 `for slot in 0..Min(local,4): WaitConsumed(slot)`——保证消费完所有已发槽位。
- **Resident 模式**（:114-134）：AIC 一次性 PrepareWeights 进 B1/B2；AIV 一次性预载 bias 到 `VECIN@tm_*n_*sizeof(T)`（:122）——每 tile 省两次 bias 搬运。
- **Unaligned 输出**（:181-185）：`DataCopyExtParams{nr, cols*2, (n_-pitch)/16, (d_-cols)*2, 0}` + DataCopyPad——**dst 侧跨块步长也走 Pad 参数**，尾部行直接落对。
- 同步委托（:244-266）：四个私有函数全部一行转发 `CubeSlotSync::xxx(s)`。

### 1.10 DirectPairCube：被复用的最小 Cube 引擎

`direct_pair_cube.h:20-21` 七个模板参 `FixedM/FixedD/Unaligned/Resident/FullTile/FixedN`。Init（:46-53）：`k_ = Unaligned ? 对齐16 : realK_`、`n_ = FixedD!=0 ? (FixedD<64 ? FixedD : 64) : n`。Compute（:126-170）：`alignedM = FullTile ? FixedM : 对齐16(rows)`（:135）；Fixpipe `nSize=2n_, mSize=rows`（:158-164）；Resident 分支在 M_FIX 后补 `FIX_M` fence、否则 `PipeBarrier<PIPE_ALL>`（:165-169）。被 SlimDirectCube（:45 成员）和 UnalignedTileCube（:29 成员）两处复用。

### 1.11 UnalignedTileCube：d=33 的 AIC/AIV 分工

- `unaligned_tile_cube.h:92-96` AIC：`cube_.Init(33,32,48)` + `Compute(gx[core*17*33], w1, w2, tmp[off], 17, 33)`——**AIC 只算 17 行**，结果写 workspace tmp。
- `:40-41` AIV：`nr = 9 - sub`、`begin = 9*sub`——两个子核分 9+8 行（**17 = 9+8 硬编码**）。
- `:50-52` bias 66 字节 DataCopyPad（`bc{1,66}`+pad15）。
- `:54-57` `CrossCoreWaitFlag(0x6)` 等 AIC → `DataCopyParams{nr, 3, 3, 0}` 从 tmp 取 g/u（步长 3 block）。
- `:68` 输出 `DataCopyPad(gy[(core*17+begin)*33], out, oc{nr,66})`——33 列输出直接 66 字节 Pad 落地。

### 1.12 ProjectionStreamCase3：g/u 两路错峰（M=64,N=128,D=256 固定 shape，:40-44）

- AIC（:153-178）：wg/wu 各一份 Nd2Nz 进 B1，`RunStaged97785d5`（:55-91）算完 g 立即 `Fixpipe(ws[off])` + `CrossCoreSetFlag(0x6)`（:80-81），再算 u → `Fixpipe(ws[off+Cap])`（:90）；g/u 之间隔着一次完整 Mmad。
- AIV（:101-136）：`CrossCoreWaitFlag(0x6)`（:113）→ 搬 g → **立即算 sigmoid 链**（:122-125）→ `CrossCoreWaitFlag(0x7)`（:126）→ 搬 u → `Mul(out, sig, u)`（:131）。
- **sigmoid 的第二种形态**（:122-125）：`Muls(-1)→Exp→Adds(1)→Div(sig, g, sig)`——最后一步是 **g÷(1+exp(-g)) 一步出结果**，与 12033 的 `Div(ones,...)+双 Mul`（impl_2:219-221）不同：**少一次乘法**。

### 1.13 标量/极小向量族

- **ScalarChannelSwiGlu（m=1,d=1）**：`scalar_channel_swi_glu.h:51-60` 五个 `GetValue(0)` 标量读 → `SetValue` 写 UB；`:48` `SetVectorMask<T>(0,1)` 掩码只开 1 个元素；`:61-62` `S_V` fence 标量→向量；`:64-65` Mul/Add 各 2 repeat；`:92-94` **只有 block0 干活，其余直接 return**。
- **AlignedRowGemv32（m=32,d=32 单核）**：`:49-50` `DataCopy(hx,gx,32); DataCopy(hx[32],gx,32)`——**x 搬两遍拼成 64 宽**，配合 `:58` `MulAddDst` 32 repeat 的 dstStride=8 布局；`:59-61` 四级归约 `BlockReduceSum→PairReduceSum(pu→pg)→PairReduceSum(pg→ag)`；`:56-57` **`Duplicate(pg,0)` 排在 `WaitFlag(MTE2_V)` 之前**——用无关运算填等待窗口。
- **SubBlockGemv4（d=4）**：`:54-56` x 当 `uint64_t` 读一个字 + `DataCachePreload`；`:66-69` `hx.SetValue` 四份复制；`:73` `MulAddDst(prod, hx, w, 16, 2)` 一次 16 元素顶 4 路；`:74-75` `PairReduceSum` 两次折半。
- **TinyColumnsSwiGlu（每 block 一个输出元素）**：`:83-85` `task=GetBlockIdx, row=task/d, col=task%d`；`:55-64` Cast 16 元素 + `Mul(16)` + `WholeReduceSum(16→1)`——**16 宽向量单元算 1 个点积**；`:82` OneRow 时 `d=GetBlockNum()`。
- **TinyVectorSwiGlu**：`:77-79` `FixedD==1` 特化直接 `Mul(g,hx,hw1,1)`；`:81-91` 否则 fp32 Cast + `Mul(rp{1,1,1,2,0,2})` + `WholeReduceSum` d 列；`:122` 行循环 `row += GetBlockNum()`；`:142` 每行尾 `MTE3_MTE2` 同步。
- **SmallMVectorSwiGlu**：`:150-151` `ka=对齐16(d), columns=(d+15)/16`；`:78-81` `Dot<true>` 首段 + `k+=64` 循环分段累加——64 元素一改（common_1:208 `width = min(ka-k, 64)`）；common_1:214-225 `First` 模板参决定首段直接写 ag、后续段写 sg 再 `Add(ag,ag,sg)`（:219-224）。
- **BatchedTinyVectorSwiGlu**：`:108-111` SingleBatch 时一次搬 Rows 行（`rc{Rows, d*2}`）；`:116-117` `Duplicate(ag,0)`/`Duplicate(au,0)` 清累加器；`:122-129` `groups=(m-first+stride-1)/stride` 循环。
- **ScalarFeatureSwiGlu（d=1 多行）**：`:39-42` w1/w2/b1/b2 四参数一次 4×Pad 搬进 params[64]；`:43-47` `MTE2_S` fence 后 `GetValue` 转 float 标量 a/b；`:58-59` `Muls(fg,fx,a)`——**权重当标量乘**；`:56/:61-62` fp32 中转再 `CAST_RINT` 回 fp16。

### 1.14 packed 家族第二分支（12801/13057）

- **host 表 + 片上造表并存**：packed_multi impl_2:99-100（12033）`indexGm.SetGlobalBuffer((__gm__ uint32_t*)(tiling + offsetof(SwiGluTilingData, gatherOffsetsB)), 1792)` + `:109` 一次 DataCopy 搬表；非 special key 则片上现造。
- **Adds 链式造表**（impl_2:126-142 `SharedStageff98d898dd`）：13 条 `Adds<int32_t>(offsetsI[X], offsetsI[0], 66/132/264/528/1056/2112...)`——**倍移序列用向量加法生成**，0 标量循环。
- **vreducev2 手工位图**（impl_2:169-176，12801/13057）：注释原文 *"Explicit per-repeat bitmap avoids hardware counter mode consuming only33 total items."*——硬件 counter 模式只消费 33 项的坑，改传 `5,1,0,0,0` 参数手工 bitmap；`:160-161` `offsets64.SetValue(1040, 0x1FFFFFFFFULL)` 位图编码。
- **Col32 gather 布局**（12033，impl_2:41-43）：`Gather(hwCol32, rawW1, offsets[1344], 0, 112)`、`Gather(hwCol32[128], rawW2, offsets[1344], ...)`——w 的 col32 重排直接靠 Gather 落进 128 间隔槽；`:58-60` `MulAddDst(acc,...)` + `MulAddDst(acc[128],...)` 双段累加。
- **输出 Gather 压缩**（12033，impl_2:114）：`Gather(packedOut, out, offsets[1680], 0, Rows*D)`。
- **PackedSubBlockGemv impl_2 的手写表**（:104-112）：6 组 `((c4+2)<<32)|c4` 的 uint64 打包（一组两个偏移）+ `offsets64.SetValue(224, 0x1FFF)` 收尾位图。

### 1.15 公共层 _1/_2 的新增模板

- common_1:20-32 `SharedPrimitivec49e28b728`：`CurTM = I<6 ? 128 : 64`（:24），I==5 时 prefetch 行基址按 `grp<8` 换向（:28-29）。
- common_1:43-61 `SharedPrimitiveac2daf19f8`（输出落地）：`D==N` 走整块 DataCopy，否则带 `DataCopyParams op`（:53-57）；`I+OutSlots<Iterations` 才 SetFlag MTE3_V（:58-60）——**最后一轮不发回旗**。
- common_1:92 `static_assert(CurCap%128==0 && CurCap/128<=255)`——repeat 上限 255 编译期把关。
- common_1:229-270 `SharedKerneld5184a4a53`：B1 四段布局 `b1[N*D/2]`=w1 后半、`b1[N*D]`=w2 前半、`b1[N*D+N*D/2]`=w2 后半（:238-243）——为 SplitL0B 的 B2 半分（N*D/2）服务。
- common_1:380-397 `SharedLoadTileA`：`Signal` 模板参控制是否 `SetFlag(MTE1_M)`（:394-396）。
- common_2:99-117 **三个功能相同的同步模板** `SharedSynccc9d9b6d / SharedSyncb55bd560 / SharedSync64ce5475`——都是 `SetFlag<E>(EVENT_ID0); WaitFlag<E>(EVENT_ID0)`，三个名字。
- common_2:136-141 `SharedConsumed245076b5`：flag `0xA/0xB/0xC/0xE`（PIPE_MTE2）；对比 common_2:308-313 `SharedConsumed144332b4`（11265）用 `0x8/0x9/0xC/0xF`（PIPE_MTE2）——**0xC 在两套里都出现**，靠"每 key 只编译一套"避开冲突。
- common_2:173-197 `SharedPrefetchTile`：下一步槽位的 WaitReady + V_MTE2 等待 + DataCopy + 可选 Consumed + SetFlag 五连（:184-195）。
- common_2:329-341 `SharedPrimitive2f7c32ba02`：`I>=4` 时 `CrossCoreWaitFlag(cid∈{0xA,0xB,0xC,0xE})` 再 Fixpipe（:336-339）——**Fixpipe 前挂 crosscore 等待**。

### 1.16 SingleConsumerPairCube 与 DoubleBuffered 的对照

- 同构函数一一对应：`ComputeStaged537ca52`（:200-216）↔ `ComputeStage584a2d8d`（impl_3:26-42）；`ComputeStage38e86bde`（:164-174）↔ `ComputeStage21e20e1c`（impl_2:455-467）——**区别只在同步**：single 版 I==0 只 `WaitFlag(MTE1_M,EVENT_ID0)`（:208），double 版还要 SetFlag 再 Wait（impl_3:34-35）；single 版 `::SharedPrimitive5ed408cbed`（:173）与 double 版相同（impl_2:466）。
- PrepareAll（:110-130）：5 个 x tile 全部进 A1（Iterations>=3/4/5 分层 `EVENT_ID4/5/6`，:78-91），B2 两半分开 LoadData（:121-129）。
- Drain（:244-253）：`TM!=48` 才等 M_MTE1 两个事件，再调 `SharedPrimitivebd2d8d032a`（common_2:40-51，内部再按 TM==48/SplitL0B 补等）。

## 二、好在哪里

1. **两级编译期分派，运行时零分支**：52 PATH → 12 Route → ~20 个实现类，全部 `if constexpr`（dispatch_impl_1:410-434, :157-175）；PATH 不命中的实现根本不参与编译（tiling_key_swi_glu.h:24-34 的 SEL 裁剪只留 11 个）。我方 pinv 的 `Process` 三档分派是运行时 if（34 号 §1.1: 2866-3043），每分支代码都在二进制里。
2. **每 PATH 精确声明任务类型**：`KERNEL_TASK_TYPE(9729, KERNEL_TYPE_AIV_ONLY)` 等 20+ 处（dispatch_impl_1:194-205 等）——AIV-only 路径连 AIC 的启动开销都省掉。
3. **gather 表随 tiling 一次下发**：`gatherOffsetsA[1024]/B[2000]` 内嵌 tiling 结构体（swi_glu_tiling.h:38-43），kernel 侧 `offsetof` 直取（packed impl_2:99-100）——表大且规则时省去片上造表的全部算力。
4. **tiling 前缀兼容 + 编译期校验**：static_assert `offsetof==0`/`sizeof==24`（swi_glu_tiling.h:46-48, :57）——两套 tiling 共享前缀的协议靠编译器锁死。
5. **4 槽双工 crosscore 协议**（cube_slot_sync.h:30-80 + slim_direct_cube.h:67-92）：8 个 flag 编码 4 槽生产/消费两向，AIC 收尾补等 `Min(local,4)`（:89-92）——比单 flag 全局栅栏吞吐高，又不会丢尾。
6. **批量 DataCopy 一次搬双 tile**（pipelined impl_2:183-185）：`DataCopyParams{2,...}` 快表法。
7. **g/u 错峰流水**（projection_stream_case3.h:113-131）：AIV 等 u 的窗口里算完整条 sigmoid 链——AIC 两段 Mmad 的时间被 AIV 完全吃掉。
8. **等待窗口填充成惯例**：AlignedRowGemv32:56-57（Duplicate 排在 WaitFlag 前）、ScalarFeature:39-42（四参数 Pad 排 MTE2_S 前）、packed impl_2:35-37（Duplicate 排 WaitFlag MTE2_V 前）——与 23 号 K43 结论三处独立互证。
9. **Div 直除省乘法**（projection:125）：`g/(1+exp(-g))` 一步，比"算 sigmoid 再乘回 g"少一次 Mul。
10. **分段 64 累加 + First 模板参**（small_m_vector:78-81 + common_1:214-225）：长点积拆 64 段，首段免一次 Add。
11. **入口平台 hack 三连**（swi_glu.cpp:81-93）：FastGetUserWorkspace 宏重载、`cce_kernel aligned(512)+.text.hot`、AIV-only 的 `set_ffts_base_addr` 置空——都是别家没写的层面。
12. **fence 复用**（double_buffered impl_1:79-80）：首次 A 加载的 MTE1_M fence 顺带约束常驻 B，省一对 Set/Wait。

## 三、不容易想到的

1. **同一类在头文件里"多签名"**：`pipelined_cube_swi_glu.h:20-28` 两个同名 class 模板参数个数不同（11265 多 TailIterations/FullCores），靠互斥 `#if` 各自编译——**模板参数列表本身是 tiling key 的函数**。多数字库会把差异塞进参数默认值，这里直接换签名。
2. **宏重载平台 API**（swi_glu.cpp:88 `#define GetUserWorkspace FastGetUserWorkspace`）：改的是符号的解析，不是包装函数。
3. **x 搬两遍**（aligned_row_gemv32.h:49-50）：为 MulAddDst 的 repeat 布局把 32 宽的 x 拼成 64——搬运量翻倍换 repeat 步长规整。
4. **x 按 uint64 标量读 + DataCachePreload**（sub_block_gemv4.h:54-56）：4 个 fp16 一个字取回，省 DataCopy 开销。
5. **Adds 链式生成 gather 表**（packed impl_2:129-141）：66/132/264/528/1056/2112 倍移全用 13 条向量 Adds——零标量循环造 1792 项表。
6. **vreducev2 手工位图绕 counter 坑**（packed impl_2:169-171）：注释明说硬件 counter 只消费 33 项——**API 语义与直觉相反**，必须传 bitmap 模式参数。
7. **B1 四段布局**（common_1:238-243）：w1 前半/后半/w2 前半/后半各占 `N*D/2`——B2 半分（SplitL0B）的物理前提在 B1 排布阶段就铺好。
8. **Col32 布局靠 Gather 落位**（packed impl_2:41-43）：不是先转置再算，而是 Gather 的 offset 段直接把 w 排进 128 间隔槽。
9. **TM==48 的 A2 硬编码偏移**（impl_2:457/:479）：`A2@32*D`、`A2@80*D` 不是 `I*sizeof` 公式——三段 tile 尺寸不等（32/48/48）导致布局只能手写。
10. **最后一轮不发回旗**（common_1:58-60 `I+OutSlots<Iterations` 才 SetFlag）：尾轮省一对 Set/Wait，同理 common_1:88-90（V_MTE2）、common_2:192-194（Consumed）。
11. **同一 flag 空间两套编码**：`0xC` 在 CubeSlotSync 的 Consumed（cube_slot_sync.h:63）和 common_2 的 SharedConsumed144332b4（:310）与 SharedConsumed245076b5（:138）三处出现——靠"每 key 单一编译单元"保证不冲突，**flag 号只在编译单元内唯一，不是全局唯一**。
12. **EmptyMatmulStorage/ MatmulStorageSelector**（swi_glu_common.h:232-244，02 号已读但此处补链条）：Direct=true 特化选空存储——Matmul 官方接口的存储开销也能编译期剥掉。

## 四、容易想错的

1. **"_1/_2 是副本"是错的**：02 号断言被 md5+diff 推翻（见 1.0 表，diff 差异 419-666 行 ≈ 全文）。它们是**互斥编译分支**，删掉任何一个都会让对应 key 链接失败——不是可清理的冗余。
2. **SubBlockGemv4 的 7cc 分支疑似漏初始化 ones**：11265/12033 分支 `RunStage5182e543` 有 `Duplicate(ones,1,...)`（sub_block_gemv4.h:93），而默认分支 `RunStage7cc3bb46`（:157-171）**没有这一句**，`ones`（:128 处 VECIN 布局 @800）未初始化即传入 `FastGate`（:168）。两分支其余逻辑逐字相同——分支演化漏改的典型痕迹（该分支对应 12801/13057 key，实际是否踩坑取决于 FastGate 内部是否真读 ones，存疑待查）。
3. **空 if constexpr 残留**：`double_buffered impl_2:158-159` `if constexpr (I > 0U) { }`、`:213-214` 同款、impl_2:268-269 同款——**三处空体**，应是删除语句后忘删壳，可读性陷阱。
4. **同功能三胞胎**：`SharedSynccc9d9b6d/b55bd560/64ce5475`（common_2:99-117）逐字等价——不同名是防 ODR，不是三种语义；读代码时容易误以为有差异。
5. **TinyColumnsSwiGlu 的利用率陷阱**：每 block 用 16 宽向量单元算 1 个点积（tiny_columns.h:55-64）——代码最短、最容易写对，但向量单元利用率 1/16；它服务的是 d 极小、并行度靠 block 数顶的场景（`d=GetBlockNum()`，:82），**不能**套到正常 d。
6. **UnalignedTileCube 的 9+8 是写死的**：`nr = 9 - sub`（unaligned_tile_cube.h:40）对应 17 行总量——换一个奇数 d 必须连 AIC 侧 `17U`（:93）一起改，三处魔数（33/17/9）互相耦合。
7. **FastGetUserWorkspace 的脆弱性**（swi_glu.cpp:81-88）：依赖 `RESERVED_WORKSPACE` 平台常量的当前语义；且整段 hack 被宏包裹，一旦开 DUMP/TIMESTAMP 调试宏（:75），**调试版与提交版走完全不同的 workspace 逻辑**——性能问题在调试版复现不出来。
8. **gatherOffsets 数组按 key 裁剪字段**（swi_glu_tiling.h:38-43）：11265 才有 B[2000]、12033 才有 A[1024]——host 端结构体与 kernel 端必须同 key 编译，跨 key 复用 tiling 会直接越界。
9. **Div 的两种形态不是等价改写**：12033 用 `Div(ones,sig)+Mul+Mul`（pipelined impl_2:219-221），projection 用 `Div(g,sig)`（:125）——数值范围不同（g 可能为负），直接把前者"优化"成后者要看 Div 的精度语义；两者是**按数据特性分别的选择**，不是随便二选一。
10. **unitFlag=3 要成对**：Mmad 侧 `mad.unitFlag=3`（impl_2:156）与 Fixpipe 侧 `fix.unitFlag=3`（impl_2:331）必须同时存在，只加一侧会挂死——新 API 的"单元标志"是跨管线配对协议，不是局部开关。
11. **KernelSwiGlu 是唯一 Init/Process 风格类**（dispatch_impl_1:374-376 `op.Init(...); op.Process();`）——52 条 PATH 里只有 Route10 用旧式接口，其余全是 Run 一把梭；混用时容易把 Init/Process 的生命周期套到其它类上。

## 五、与我方对照

我方 = snnu pinv（34/35 号已逐行，v189 linalg_pinv.cpp 5088 行单文件）。qunzhongjia swiglu 与我方同赛题不同算子，可迁移的差距按可借鉴度排：

1. **分派树形态**：我方 `Process`（34 号 §1.1: 2866-3043）运行时三档 if 分派，所有分支常驻二进制；qj 是 `if constexpr` 编译期树 + `ASCENDC_TPL_SEL` 按 key 裁剪（tiling_key_swi_glu.h:24-34）。我方 tiling_key_linalg_pinv.h 只有 28 行注入，**没有裁剪 PATH 枚举**——可借鉴：把 key→路径的映射做成模板参数并在 host 侧声明合法枚举。
2. **每路径任务类型**：qj 每 PATH `KERNEL_TASK_TYPE` 精确到 AIV_ONLY/MIX（dispatch_impl_1:194-205）；我方入口统一 `KERNEL_TASK_TYPE_DEFAULT`。
3. **4 槽双工协议**：qj 的 CubeSlotSync（8 flag/4 槽，cube_slot_sync.h:30-80）+ SlimDirect 主循环（slim_direct_cube.h:67-92）+ 收尾补等（:88-92）；我方 Cube 路用 CI_SYNCCAP=100000 的计数栅栏（34 号 :31-74）——粗粒度全局同步 vs 细粒度槽同步，多块并行时后者 AIC 不必等全部。
4. **等待窗口填充**：qj 已成惯例（三处互证，见二.8）；我方 v189 的 WaitFlag 前填充只有个别点（34 号 CIBar 系列）。K43 值得在我方 Cube 路逐个 WaitFlag 排查。
5. **批量 DataCopy 快表**（pipelined impl_2:183-185）：我方搬运全是单条 DataCopy，双 tile 场景（QR 分块）可省一半 MTE2 指令发射。
6. **static_assert 容量链**：qj 五级容量断言（pipelined.h:152-174）+ tiling 布局断言（swi_glu_tiling.h:46-48）；我方 v189 的 UB 预算靠 `Process` 里试算（34 号 2866-3043）——运行时算 vs 编译期断言，我方改动参数时无护栏。
7. **tiling 内嵌大表**（gatherOffsetsB[2000]，swi_glu_tiling.h:42）：我方 tiling 54 行全是标量；若我方有 host 可预计算的大表（如主元序列），这条路能把 kernel 侧生成成本归零。
8. **工程层 hack**：FastGetUserWorkspace/`.text.hot`/`set_ffts_base_addr` 置空（swi_glu.cpp:81-93）——我方完全没有这一层的尝试；注意 4.7 的脆弱性反面。
9. **反面警示**：qj 自己也有三处空 if constexpr（impl_2:158-159 等）、7cc 分支漏 ones 初始化（sub_block_gemv4.h:157-171）、同功能三胞胎（common_2:99-117）——**多分支复制粘贴式演化必然产生这类缺陷**；我方 v189 若引入多 key 特化分支，需以 qj 为鉴，分支差异用 diff 工具自检。
