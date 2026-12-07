# 37 · fire 四队逐行对照：ceprei / GDUT / xjtu / NJPJI

> 08 号文档对这四队只做过 grep 级结构侦查；本文是全文级逐行对照。至此 fire 全文覆盖从 3 队（snnu/nju/我方）扩到 7 队。
> 行号均指各队 `op_kernel/fire_candidate_decode_fusion.cpp`（另注明者除外）。实测数字全部抄自源码注释。

---

## 一、实现方式（四队逐个）

### 1.1 ceprei_Tnx（kernel 941 行 + tiling.h 124 行 + tiling_key.h 29 行）——列平面 + 软件流水，七队中最接近我方规模的完整版

**文件组织**：单文件单模板类 `KernelFireCandidateDecodeFusionCol<T>`（L330-930），文件头 L15-301 是 v8→v21 的**完整沿革日志**（约 300 行注释，占全文 1/3），每个版本的实测数字、模型、证伪结论全在注释里。Host/Kernel 共享 tiling.h 常量（`FIRE_MAX_TILE_ROWS`/`FIRE_PACK_GROUP`）保证两边不同步的风险归零（tiling.h L83-84）。

**核心数据布局（v10 的"列平面"）**：
- 行宽统一 6 个 float 车道（`ROW_FIELDS = RAW_FIELDS`，L318），fp16 不再有哑车道——这是 v8 的核心（注释 L242-283：fp16 向量元素数 rows*16 → rows*6，2.67 倍）。
- 11 个长度 `MAX_ROWS` 的 float 平面（`PLANE_BYTES = MAX_ROWS*4`，L373），平面编号 L379-390 有硬约束：TX/TY/TW/TH/SCORE 必须连续，压紧表按这个顺序取 5 列（static_assert L459）。
- 展布阶段的临时 s/g 直接复用尚未承载结果的 TX/TY 平面（L374-376、L811-818），不为 Init-of-tile 存活的值独占 UB。
- fp16 专用的 Cast 中转区 `RAWF32_BYTES/OUTF32_BYTES` 在 fp32 模板实例里编译成 0（L399-400），不为走不到的分支浪费 UB。

**索引表（v14/v16 的"种子 + Adds 翻倍"）**：
- 三张表每列都是等差数列：`idxPCol[j][i]=20i+4j`、`idxRCol[j][i]=24i+4j`、`idxOut[5i+j]=4i+896j`（L682）。标量写从 16·rows 次降到固定 56 次（列平面）/ 76 次（v16 小档），与 shape 无关（L105-109、L703）。
- `GrowArith`（L705-723）：`Adds(t[len], t[0], (len/period)*step, m)` 一路翻倍续写，m=min(target-len, len) 保证 src/dst 不相交；idxOut 的落点必须同时是 5 和 8 的倍数（40 的倍数），种子长度取 40（L438-441）。
- 表长按 tileRows_ 建，不按 MAX_ROWS——v8 按 MAX_ROWS(224) 建表使小档 4.46→30.89μs，v9 修回（L676-678）。硬标定：2786 次标量写差 26.76μs ⇒ 每次 SetValue ≈ 9.6ns（L91-94）。
- 建表在 Init 里做（v20，L537），S_V 同步刻意用 EVENT_ID1 而非 ID0（L753-757）——v17 曾把建表挪到 Process 第一笔 DMA 之后想重叠，若 S_V 用 ID0 会冲掉 pending 的 MTE2_V/ID0 flag 导致**内核挂死**（注释 L37-42），实测证否后挪回 Init。

**流水骨架（v1~v21 逐字未动的部分，L540-644）**：
- `ProcessItem` 按 `issue(load i+1) → compute(i) → store(i-1)` 发指令（L551-582）：WaitFlag(MTE2_V, EvReady(s)) → b==0 时 GatherPriors → 预取下一个 item 进 1-s slot → ComputeItem → i>=1 时发上一个 item 的 store。双 slot 8 对事件显式枚举（L469-480），"不用事件 ID 做算术，避免 event_t 底层类型的任何不确定性"。
- priors 只在新 n-tile 的第一个 batch 搬（L657-660），同一 tile 的其余 batch 复用上一份展布结果。
- 收尾 `PipeBarrier<PIPE_ALL>` 收窄成 `PIPE_MTE3`（v17，L640-643）：最后一次 store 前向量侧已用 V_MTE3 对齐、MTE2 预取已消费，只剩 MTE3 写回队列要排。

**计算链（ComputeItemMath，L850-895）**：6 次 Gather 抽列 → `Mul(score,fire)` / `Mul(fire,tw,tw)` / `Mul(tw,fire,aws4)`（平方链用 fire 当临时）→ `FusedMulAdd(tx, s2, gxs)`。展布 GatherPriors（L810-840）5 次 Gather + 8 条指令产出 S2/AWS4/AHS4/GXS/GYS 五个跨 batch 常驻因子，`Muls(s, s, 4.0f)` 原地放大省一次后置 Muls（L830）。v21 删掉了 GatherPriors 末尾的 `PipeBarrier<PIPE_V>`（L835-839）：Gather 是硬件 vgather，与其他向量指令同处 PIPE_V 按序发射，乘数表最早的读点在 ComputeItem 内部、中间还隔着两道 V 屏障。

**标量除法清零（v16.1）**：item 循环的 tile/b/rows 改"跑表"推进（L599-628），只在 tile 边界算一次 `TileRows`；`batch_` 直接取 Host 写好的 `tiling.batchSize`（L514-521），为 0 才回退除法。

**搬运**：GROUP=64 行一个大 block（tiling.h L112-119），行宽 24/20/12/10B × 64 全是 32B 倍数，UB 落点是紧凑数组而非"一行一个 32B block"——这条 v5 遗留假约束的破除是 v8 的前提（注释 L232-240）。`DataCopyExtParams` 全部显式 `static_cast<uint32_t>` 收敛防 narrowing 拒编译（L334-337）。

**tiling.h 的 A/B 证伪记录**：`FIRE_MAX_TILE_ROWS` v16.1 曾 832→416 想让大档有 2 个 item 可流水，上机 fp32 大档 25.12→26.04、fp16 24.31→27.33，**净亏**，证伪回退（tiling.h L94-107）。由此推翻"流水不足"假设：成本落在每 tile 固定量（展布 Gather + 多一轮搬运事务），且 fp16 的增量是 fp32 的 3.3 倍 ⇒ fp16 两次 Cast 是每 item 可见成本。

### 1.2 GDUT_op-jjj（kernel 582 行 + tiling_key.h 78 行 + tiling.h 27 行）——四模板参数路由 + 仿射表生成

**文件组织**：单文件但类模板 4 参数 `KernelFireCandidateDecodeFusion<DT_RAW_PRED, USE_PAD, SCALAR_ONLY, BATCH_SPLIT>`（L84），tiling_key.h 编 6 个实例：FP32 flat / FP32 pad / FP16 flat / FP16 pad / FP32 标量专用 / FP32 flat+按 batch 分核（tiling_key L32-39）。每个实例是独立的编译期特化，`static_assert` 钉死非法组合（L87-91）。另支持 `FCF_DIRECT_LAUNCH` 直调路径跳过 tiling key 头（L45-49）。

**平面 pitch 打散 bank 冲突（R7）**：`FCF_PLANE_BASE 512` vs `FCF_PLANE_PAD 520`（float 元素，2048B vs 2080B），用 520 打散"所有平面在 2048B 模下同余"的 UB bank 冲突（L26-38），由 USE_PAD 编译期选定，不存在两套 UB 同时驻留。

**11 张偏移表 = 1 条 ArithProgression + 仿射变换（P1b）**：只发一次 `ArithProgression<int32_t>(idx, 0, 1, len)` 生成 0..L-1，11 张表全是它的 `Muls(stride)+Adds(offset)` 仿射（L257-289）。关键反面教训（L262-267）：v1 曾把 11 次 ArithProgression 的 count 改成运行期变量，编译器为每次调用各内联一套完整实现，**目标文件 +26%，Init 反而更慢**——向量指令对任意 count 都是统一分块处理，不存在"小 count 走慢路径"。

**pack 重排表的 magic multiply（L229-255）**：`tab[k]=(k%5)*PLANE+k/5` 用 `q=k*3277>>14`（3277/2^14 在 k<2560 时逐值验证无误差）+ 恒等式 `512k-2559q` 实现，整表 **7 条向量指令取代 2560 次标量 SetValue（实测约 20μs，gate shape 上最大的一笔固定开销）**。标量写表之后由向量 Gather 读，必须 `PipeBarrier<PIPE_ALL>`（L254）；而 raw/prior 表由向量 ArithProgression 写，不需要。

**pack 路由的门槛判据（L289-309）**：向量建表约 1230 cycle vs 标量 pack 约 14 cycle/对，二者在 18 个候选附近持平——每核候选数 >=16 才启用 Gather pack，N=1/33/257 的极小 shape 继续走标量，避免为几十个元素付整张表。R10-P2 把 pad 实例的判据提升为编译期常量（pad 保证 blockFactor>=512 ⇒ 每核 >=465）。

**按 dtype/layout 的微路由（R10-P0，L274-278）**：`CreateVecIndex` 只换 FP32+USE_PAD 实例——R9 的无条件替换在 FP16 B8N16384（+11.7%）与 FP32 B4N513（+12.5%）上是**稳定退化**。判据是 dtype/layout 通用路由，不识别 case 名。

**计算链**：连续 AoS 上一次 sigmoid（长度 6*count，L367-406）→ 6 次 Gather 解交错到平面（L459-464）→ 5 次 GatherPrior 抽 priors 列（L473-477）→ `DecodeCoordinates` 平面上逐字段 Muls/Adds/Add/Mul（L408-444）。sigmoid 是手写 `Muls(-1)→Exp→Adds(1)→Div(ones)`（L330-337），常量 ones 只在 Init 填一次（FCF_R73_ONES，L148-151、L181-183）。R7.2：FP32 直接 `Muls(stmp, raw, -1)`，省掉一趟 6*count 的复制（L382-384）。

**流水**：`CopyIn(global) → while{Compute; CopyOut; CopyIn(next)}`（L201-215）——只有一级预取，不是 ceprei 那种三段交错。tile 不越过 batch 边界由 `GetTileCount` 的 `untilBatchEnd` 截断（L218-227）。R14 BATCH_SPLIT：按 batch 分核（`batchIdx = blockIdx / coresPerBatch`，L105-126），消除"核跨越 batch 边界 + 少数核串行做第二个 tile"；R15-P1A 进一步让每核只有一个 tile，直接一次 CopyIn→Compute→CopyOut，省掉 GetTileCount 的两次取模（L188-199）。

**队列深度陷阱（L59-65）**：TQue 第二模板参数必须与 InitBuffer 的 num 严格相等，不一致时"每核恰好一个 tile 看不出问题，一旦某核需要同时挂两个 tile，该核在 AllocTensor 上永久自旋，整条 stream 不再返回（表现为 kernel 超时）"。

**FP16 输出（L517-522）**：Cast 放在 EnQue 之前，让 V→MTE3 同步点只留一处；且**不能与 float 版同址**——逐元素 Cast 会覆盖尚未读到的源，half 区放在 float 区之后偏移 `MAX_TILE*5*2` 处。

**P1b 裁剪初始化（L155-164）**：`initLen_` 按本核实际最大 tile 长度对齐 8 裁剪，索引表只建用得到的表项；UB 容量/地址/申请顺序不变。

### 1.3 xjtu_delicate02（入口 269 行 + 16 个头文件共 3,096 行）——编译期全路由，入口只是个分发器

**文件组织**：主 cpp 里**没有任何计算代码**——全是分发逻辑。真正计算在 blocked_*.h / fire_*.h 共 16 个头文件里（合计 3,096 行），入口是 `fire_small_decode.h` / `fire_dense_fallback.h` / `fire_mask_decode.h` / `fire_flat_decode.h` / `blocked_transpose.h` 的调度面（device_fire.h L17-21）。

**TILING_KEY_VAR 的编译期解码（L17-24、L238-260）**：
- `FIRE_COMPILED_SMALL_SINGLE` 宏直接从 tiling key 的位域（`(Key>>19)&3`、`(Key>>8)&2047`）在预处理期判定该 key 是否是"小档单 tile"形态，是则整个入口替换成单 tile 特化版本（L29-70）。
- `FireSmallCompilerWorkspace<Key>`（L241-259）：若该 key 组合下 workspace 注定用不到，**把 `SetSysWorkspaceForce`/`GetUserWorkspace` 宏替换成空实现/nullptr**，连 workspace 判定分支都在编译期消失。

**tiling 数据手动解包（FireLoadTiling，L113-140）**：Host 把 tiling 压进**一个 uint64 word**，kernel 侧按位域解出（batch 3bit、units 13bit、extra 6bit、blocks 6bit、control 高 4bit），大档形态是另一种位域布局（packed>>16/>>22）。避免结构体反射开销，代价是 ABI 全靠位域约定。

**分发树（L231-234）**：`TILE<=128 → FireLaunchSmall`、`<=1024 → FireLaunchMid`、`>1024 → FireLaunchLarge`，再加 MODE 0/1/2 三态（dense / partial guard / full guard）。每档内部还有二级路由：device_fire.h L40-52 的 `RunDenseDecode` 按 `denseOne`（单 tile 特化）/ `n>=K`（多 tile）/ short N 三路分发。

**小档单 tile 特化（FIRE_COMPILED_SMALL_SINGLE 分支，L29-70）**：fp32 TILE=32 时**只有逻辑 0 号核干活**，其他核空转（L40-47）；fp16/64 行版本保留"所有核先发 metadata prefetch"再由 0 号核算（L48-68），其余核 `PipeBarrier<PIPE_ALL>` 后返回（L67）。注释明说动机：fp32+TILE=32 的"Read-only DMA can run during the original SoC state setup"（L39）。

** prefetch 与 InitSocState 重叠（L218-223）**：`InitSocState()` 之后立刻 `FirePrefetch<T,TILE,MODE>()` 按档位发 `PrefetchIndexMetadata/PrefetchAddressMetadata`（L92-111），让索引元数据的 DMA 与后续 tiling 解包、owner 判定重叠——**prefetch 在知道任何 tiling 数值之前就发出**，参数传 nullptr，纯按编译期 TILE/MODE 算地址。

**其他编译期手段**：`__builtin_expect` 分支提示（L152、L200）；`noinline` 把冷路径（DualFallback，L84）踢出热函数；`always_inline` 把三档 Launch 钉进入口（L92、L113、L142）；导出入口加 `aligned(128)` 对齐 I-cache 行（L264-269）。

**大档 dual 判定（L191-211）**：`dual = batch>1 && totalTiles>=2*blocks && ((uintptr)o | outputBatchBytes) & 31 != 0`——按输出指针 32B 对齐情况在运行期选双缓冲 fallback，且只对 TILE=1640 MODE=1 有 `noinline` 的 fallback 函数。

### 1.4 NJPJI_NJPJI_ELEC（263 行）——教科书串行版，四种极简组织中最"裸"的一种

**文件组织**：单文件单类，无模板参数、无编译期路由、无双缓冲、无软件流水。L1-15 的头注释把数学公式、精度策略、同步纪律一次写清。

**缓冲**：16 个独立 `TBuf<TPosition::VECCALC>`，每个字段一个平面（tx..ah 共 12 个 + one/out/idx/rawTf，L47-63、L236-240）。TILE=1024（L24）。one_ 向量 Init 时 Duplicate 一次（L82-83）。

**抽取**：每个 tile 内**每列重建索引表**——`ArithProgression(idxI, 0, PLANE_IN*sizeof(Tf), n)` + `Adds(idxI, idxI, k*sizeof(Tf), n)`，然后 Gather（L116-128）；每条 Gather 前后都 `PipeBarrier<PIPE_V>`（L118-139、L152）。fp16 走 Gather 到 half 暂存再 Cast（L129-138）。priors 5 列同法（L141-153）。

**计算**：`SigmoidInplace`（L201-210）逐条指令后跟 `PIPE_V` 屏障；`CenterDecode/SizeDecode`（L212-234）同样每条一屏障。sigmoid 用 `Div(one_, v)` 精确除法，注释明说不用 Reciprocal（近似误差约 1e-3，L14、L208）。

**写回**：`for i { for c { SetValue(outRaw_, i*5+c, GetValue(plane_c, i)) } }` 标量交错写回（L178-185），前后各一道 `PipeBarrier<PIPE_ALL>`（L175、L186）。

**同步**：手工事件对 `MTE2_S`/`MTE2_V`（EVENT_ID0/1，L108-115）、`S_MTE3`/`MTE3_MTE2`（EVENT_ID0，L188-194）。tile 循环 `for t = blockIdx; t < totalTiles; t += blockNum`（L97）跨步分 tile，每 tile 串行 CopyIn→算→CopyOut，**无预取**：上一 tile 的 MTE3 完全阻塞下一 tile 的 MTE2。

**一个隐蔽的命名巧合**：输出 GM 尺寸用 `PLANE_PR`（L45、L190-191）——输出恰是 5 字段与 priors 的 5 相等才不出错；这个复用纯属碰巧正确，换个输出字段数就埋雷。

---

## 二、好在哪里

### ceprei
1. **把"每核固定串行成本"当第一嫌疑人的方法论**（注释 L18-79）：小/中档绝对差几乎一样（1.29 vs 1.22μs）而总时间差 2 倍 ⇒ 存在与 shape 无关的每核固定成本；再由"B 几乎不影响 / dtype 几乎不影响 / 每行成本大档翻倍"三个反常锁定建表与流水空转。这套"从榜单差值反推成本结构"的做法是 12 点实测数据的正确打开方式。
2. **成本模型的显式化与持续校准**（L139-141）：`T ≈ 2.0μs + 0.80μs·itemCount + 2.15ns·rowsPerCore + 61.4ns·tileRows`（三档最小二乘，误差 <3%），每项都能对应到具体代码段；v13 就是拿模型预测 ~7.7μs vs 实测 17.25μs 证伪的（L128-136）。
3. **SetValue 单价的硬标定**（L90-95）：v8→v9 的 2786 次标量写差 26.76μs ⇒ 9.6ns/次，从此建表优化有了单价基准，v14/v16 的收益都能预先核算。
4. **"标量种子 + Adds 翻倍"建表**（L705-723）：把 O(rows) 标量写压成 O(1)，且翻倍过程中等差恒等式的成立条件（period | len）始终满足——数学上自洽，离线全枚举复核。
5. **static_assert 阵地**（L443-461）：对齐、平面连续性、表间距、UB 预算全上编译期检查，19 行 assert 把布局演化中最容易翻车的点全钉死。
6. **失败的方案写进注释**（L37-42、L36-43）：建表挪 Process 的 0.3μs 收益 vs 挂死风险，"本地没有 NPU 验不了，宁可不要"——把不确定的硬件语义当确定性风险对待。

### GDUT
1. **仿射表生成**（L257-289）：一张基表 + 11 次 Muls/Adds，比每表一次 ArithProgression 的目标文件小 26% 且更快——识别出"运行期 count 的 ArithProgression 会内联出完整分块循环"这个编译器行为。
2. **pack 表的 magic multiply**（L244-251）：k/5 用乘加移位精确实现 + `512k-2559q` 恒等式把取模合并掉，7 条指令干掉 20μs 标量写。
3. **标量/向量 pack 的盈亏平衡点分析**（L291-295）：1230 cycle vs 14 cycle/对，交点 18 个候选——不是无脑全 Gather，小 shape 老老实实标量。
4. **微路由只认 dtype/layout**（L274-278）：R9 无条件换 CreateVecIndex 在两个 shape 上稳定退化后，退成按编译实例路由——修正的粒度刚好是"实例"级，不过度也不欠。
5. **队列深度的坑写成注释**（L59-65）：TQue 模板参数与 InitBuffer num 不一致的症状（单 tile 正常、跨 tile 自旋超时）是极难现场诊断的坑。
6. **FP16 Cast 的同址覆盖陷阱**（L519-521）：明确注释"不能与 float 版同址：逐元素 Cast 会覆盖尚未读到的源"。

### xjtu
1. **tiling key 位域直解 + 编译期特化**（L17-24、L113-140）：把 tiling 解包、workspace 判定、入口形态全部推进预处理/编译期，运行期入口只剩位运算和一次跳转——把"每个 tiling key 一个专属内核"做到了极致。
2. **prefetch 前置到 tiling 解包之前**（L218-223）：prefetch 参数是 nullptr、纯按编译期 TILE/MODE 算地址，元数据 DMA 与 SoC 状态设置重叠——小档的开销压缩思路。
3. **入口对齐 I-cache**（L264-269）：`aligned(128)` 让导出内核入口落在 cache 行边界——很少有人想到入口地址本身是性能参数。
4. **noinline/always_inline 的精细分工**（L84、L92-113）：热路径内联、冷 fallback（DualFallback）拆出，控制 I-cache 占用。
5. **头文件分层的可维护性**：16 个头各管一档/一面（init/math/pipeline/shuffle/transpose），比 3000 行单文件好导航。

### NJPJI
1. **精度立场明确**（L14）：sigmoid 用精确 Div 不用 Reciprocal，并给出 1e-3 的误差量级理由——在最简实现里守住了数值底线。
2. **同步纪律写成注释**（L15）："向量链之间 PIPE_V、标量/向量切换 PIPE_ALL"——虽然执行过度（见下），但规则本身是对的。
3. **代码即文档**：263 行里没有一处需要猜的变量，每段上方一行注释说明数学意图，是四队中"陌生人在 10 分钟内读懂"的唯一一个。

---

## 三、不容易想到的

1. **ceprei：S_V 与 MTE2_V 共用事件 ID 的挂死风险**（L37-42、L753-757）。把建表挪到第一笔 DMA 之后，BuildIndexTables 的 S_V 同步若用 ID0，在"事件 ID 全局共享"的硬件语义下会冲掉 pending 的 MTE2_V/ID0 flag，WaitFlag 永远等不到。两条 pipe 对用同一事件 ID 并发存在是否安全，官方文档没写死——ceprei 的应对是"验不了就别做"。
2. **ceprei：v16 是死代码的教训**（L48-52）：`tileRows<=48` 的小档分支在判分点 N>=4096 下根本不执行，v16 的小档优化"零收益但零风险"——优化前先确认该路径会被走到，是比优化本身更靠前的检查。
3. **ceprei：GatherPriors 里的 PIPE_V 屏障是冗余的**（L835-839）：Gather 是硬件 vgather、同 PIPE_V 按序发射，读其结果的指令由硬件保证依赖顺序；屏障只有跨 pipe 才需要。删屏障的前提是对指令在哪个 pipe 上心里有数。
4. **GDUT：运行期 count 会让 ArithProgression 内联爆炸**（L262-267）：编译器为每次调用生成完整分块循环，目标文件 +26%、Init 更慢——"向量 API 的 count 是编译期常量还是运行期变量"直接改变代码生成质量。
5. **GDUT：k/5 的乘加移位精确性要逐值验证**（L234-236）：3277/2^14 只在 k<2560 范围无误差，magic number 换个上限就错——近似除法的适用域是证明的一部分。
6. **GDUT：2048B 平面 pitch 的同余 bank 冲突**（L27-30）：所有平面 pitch 相同且为 2KB 幂时，跨平面访问会周期性撞同一 bank；520 这个非 2 幂 pitch 是最便宜的解法。
7. **xjtu：tiling key 本身可以当编译期输入**（L17-24）：`TILING_KEY_VAR` 宏在预处理期可见，位域解码后直接 `#define` 出不同入口形态——tiling key 不只是运行期路由参数，还是模板特化选择器。
8. **xjtu：workspace 判定可以按 key 裁掉**（L241-259）：某 key 组合下 kernel 注定不用 workspace，就把 SetSysWorkspaceForce 替换成空——连系统调用都做编译期消除。
9. **xjtu：prefetch 可以在不知道任何运行期参数时发出**（L92-111）：索引元数据的地址只依赖编译期 TILE/MODE 与 nullptr 占位，DMA 与 SoC 设置/tiling 解包完全重叠。
10. **NJPJI（反面）：fp16 的 Gather 需要中转区**（L63、L129-138）：Gather 直接落到 float 平面不可行（源是 half），要 half 暂存 + Cast——ceprei/GDUT 都有对应处理，最简实现里这个最容易漏。

---

## 四、容易想错的

1. **"多开 item 就能流水"——ceprei v16.1 证伪**（tiling.h L94-107）：大档 832→416 拆成 2 tile 反而 +0.92/+3.02μs。若瓶颈真是流水不足，拆 item 只会变快；实测增量与行块大小无关 ⇒ 成本在每 tile 固定量（展布 Gather + 多一轮搬运事务）。"DB 未生效"的判定要先确认真的有第二个 item 可用（L69）。
2. **"合并 item 降固定开销"——ceprei v13 证伪**（L128-136）：一个 item 覆盖 bp_ 个 batch，模型预测 17.7→7.7μs，实测 17.25μs（中档反而 +33%）——"每 item 1.23μs 固定开销"是过拟合模型，减 item 数的同时把每 item 的元素量乘了 3 倍。
3. **"哑车道顺手夹带常量"——ceprei v8 的 -0.5 弯路**（L264-275）：想让 idxG 哑车道指向内容为 -0.5 的"负半区"，指望随 Mul 乘掉；实际哑车道 lane≥2 是被乘掉了，但真正需要减 0.5 的 lane0/1 取的是 gx/gy，从头到尾没被减到——离线复刻当场报 x/y 整体偏大 0.5·s。"光读代码看不出来"。
4. **"stride 一张乘数表够用"——ceprei：strideC/strideW 必须分两张**（L259-262）：中心项是 `A⊗S⊕S`（stride 既当倍率又当加数）、宽高项是 `⊗S`（只当倍率），stride 落在不同运算位置，一张表盖不住。
5. **"fp16 沿用 fp32 的车道数"——ceprei v7→v8 的根因**（注释 L31-53）：fp16 的 16 车道里 10 条是哑车道且中间缓冲全 float，向量指令覆盖字节数是 fp32 的 2 倍，实测中档 2.09 倍慢。行宽统一 6 才让 fp16/fp32 同速（rank1 两 dtype 逐点几乎相同是标杆证据）。
6. **"Gather 建表总比标量快"——GDUT 的 18 候选盈亏点**（L291-295）：向量建表固定 ~1230 cycle，小 shape 的标量 pack 反而便宜。优化都要带门槛。
7. **"展布时还没有结果所以平面随便复用"——ceprei 是有意设计而非侥幸**（L374-376）：复用 TX/TY 平面的前提是生命周期严格错开（s/g 仅在展布期存活、decode 结果尚未生成），写注释钉死约束才敢复用。
8. **"PIPE_ALL 保险起见多打几道"——NJPJI 的过度同步**（L118-152、L201-234）：每条向量指令后都跟 PIPE_V、每个阶段边界 PIPE_ALL，在最大 TILE=1024 时每 tile 多付十几道屏障；对照 v21 的 ceprei 连 GatherPriors 末尾的 V 屏障都删了。屏障不是免费保险，是对性能的直接税。
9. **"输出平面大小复用 priors 常量没关系"——NJPJI 的命名巧合**（L45、L190）：输出 5 字段 == PLANE_PR 5 只是巧合相等，复用常量让"改输出字段数"变成隐式陷阱。
10. **"fp16 输出 Cast 可以原地做"——GDUT 的同址覆盖**（L519-521）：Cast(half, float) 逐元素推进时目标区会踩到还没读的源区，必须另开 half 区。
11. **"TQue 深度随便填"——GDUT 的自旋超时**（L59-65）：模板参数与 InitBuffer num 不一致时单 tile 正常、双 tile 挂死，表现为 stream 不返回而非显式报错。

---

## 五、与我方对照（我方 fire 1886 行单文件 vs 四队）

规模序：我方 1886 > ceprei 941 > GDUT 582 > NJPJI 263 > xjtu 入口 269（+3096 头）。ceprei 是唯一与我方同量级的"完整版"，其余三队各代表一种压缩组织方式。

1. **注释密度与沿革管理**：ceprei 用 300 行文件头维护 21 个版本的实测数据、模型、证伪结论，每个常量都能回答"为什么是这个值"（如 FIRE_MAX_TILE_ROWS=832 背后是一次上机 A/B 证伪，tiling.h L94-107）。我方 1886 行单文件若无同级注释账本，规模反成负债——**版本结论应沉淀为"常量→实测依据"的对照表，而不是散在 commit message 里**。
2. **流水深度**：ceprei 是三段交错 `load(i+1)→compute(i)→store(i-1)` + 双 slot 8 对事件（L551-582）；GDUT 只有一级预取（L206-214）；NJPJI 全串行（L97-195）。我方若在双缓冲与三段交错之间，ceprei 的 ProcessItem 结构（wait→prefetch→compute→store 三段各自带条件 wait/set）是可直接对照的参考实现；但要带着它的两次证伪教训看：流水收益的前提是"有第二个 item"且"每 tile 固定量已压到最低"。
3. **索引/偏移表生成三代技术**：ceprei 种子+Adds 翻倍（标量写 O(1)）、GDUT 仿射变换+magic multiply（全向量）、NJPJI 每 tile 重建 ArithProgression（最贵）。我方 1886 行若还在标量 SetValue 或逐 tile 重建，ceprei 的 GrowArith（L705-723）+ GDUT 的恒等式 `PLANE*k-(5*PLANE-1)*(k/5)`（L248-250）是两条已验证的替代路径，且 GDUT 给了"何时值得换"的门槛（~18 候选，L295）。
4. **编译期/运行期的分界线**：xjtu 把一切都推给编译期（tiling key 位域→预处理宏→特化入口），ceprei/GDUT 用模板参数走中间路线，NJPJI 全运行期。xjtu 的路线收益最大但绑定其 16 文件架构与手工位域 ABI，移植成本高；我方可借鉴的是局部手段——如按 tiling key 裁掉用不到的 workspace 判定（xjtu L241-259）。
5. **UB 布局的对齐纪律**：ceprei 19 条 static_assert（L443-461）+ 平面/表间距全部 AlignUp32 + fp16 专用区编译期归零（L399-400）；GDUT 用非 2 幂 pitch 打散 bank 冲突（L27-30）。我方单文件里 UB 偏移若是手写常量，这两队的"编译期自证"值得抄——布局改错在编译期报，比上机挂死便宜得多。
6. **数值口径**：NJPJI 精确 Div、ceprei 链式乘法重排（舍入差 ≤2ulp，L294-295）、GDUT Div(ones)。我方 1886 行的 fire 若存在 Reciprocal 或近似路径，NJPJI 的 1e-3 误差量级注释（L14）是直接的反面依据。
7. **反面共享**：ceprei 的 -0.5 哑车道错位（L264-275）、v13/v16.1 两次证伪、GDUT 的运行期 count 内联爆炸（L262-267）与 TQue 深度自旋（L59-65）、NJPJI 的过度屏障（L118-152）——这五个坑在 1886 行单文件里同样会踩，且规模越大越难从代码里看出来，只能靠注释账本与离线复刻脚本（ceprei verify_v8/v9/v14 系列）兜底。

---

## 附：行号速查

| 队 | 关键段 | 行号 |
|---|---|---|
| ceprei | 版本沿革头注释 | L15-301 |
| ceprei | UB/平面/表布局常量 | L354-461 |
| ceprei | 事件对枚举 | L469-480 |
| ceprei | ProcessItem 三段流水 | L551-582 |
| ceprei | Process 跑表主循环 | L584-644 |
| ceprei | GrowArith/建表 | L705-767 |
| ceprei | GatherPriors 展布 | L810-840 |
| ceprei | ComputeItemMath 计算链 | L850-895 |
| ceprei | FIRE_MAX_TILE_ROWS 证伪 | tiling.h L94-107 |
| GDUT | 开关与 pitch | L26-49 |
| GDUT | TQue 深度坑 | L59-65 |
| GDUT | BATCH_SPLIT 分核 | L105-126 |
| GDUT | 仿射表生成 | L257-289 |
| GDUT | pack magic multiply | L229-255 |
| GDUT | pack 门槛路由 | L289-309 |
| GDUT | FP16 Cast 陷阱 | L517-522 |
| xjtu | tiling key 编译期特化 | L17-24 |
| xjtu | 小档单核特化 | L29-70 |
| xjtu | tiling 位域解包 | L113-140 |
| xjtu | 三档分发 | L231-234 |
| xjtu | workspace 编译期裁剪 | L241-259 |
| NJPJI | tile 循环 | L97 |
| NJPJI | 列抽取 Gather | L116-153 |
| NJPJI | 标量写回 | L178-185 |
| NJPJI | SigmoidInplace | L201-210 |
