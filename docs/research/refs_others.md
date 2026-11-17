# `refs/others` 两份参考代码审阅 —— 对 04 Radius 的可抄清单

> 只读取证。行号 = `refs/others/code/...` 下的实际行号。没读到的写「**未核实**」，不猜。
> 复核方式：`refs/others/1_submission_1060506pinv/code/` 与 `refs/others/code/` 逐文件 MD5 对比（本机实测）。

## 0. 三条结论先说

1. **「两份」其实是同一份。** `refs/others/code/` 与 `refs/others/1_submission_1060506pinv/code/`
   27 个文件 **MD5 全等、0 差异**，同为 944.7 KB / 15 582 行。后入者只是带提交号的重命名副本，
   不存在"两份可交叉验证"。已知唯一编号线索就是目录名 `1060506`。
2. **是 AscendC，不是 CUDA**（`kernel_operator.h`、`__aicore__`、`GET_TILING_DATA_WITH_STRUCT`、
   `DataCopyPad`/`WholeReduceMax`）。但题目是 **`linalg_pinv`（伪逆）**，不是点云 ⇒
   **没有一条算法能抄，只有手法 / 签名 / 踩坑能抄**。
3. **它们独立确认了我们 Vector 方案的三块基石**：`Gather`+`CreateVecIndex` 取列、
   `VS/SV` 双同步、`WholeReduceMax` 两段式压 gate。但也暴露：**944 KB / 20 个自造头文件 / 依赖 workspace**，
   结构与我们的「4 文件 + workspace=0」不相容，只能抄手法不能抄骨架。

## 1. 代码构成（实测）

| 项 | 值 | 备注 |
|---|---|---|
| 文件数 / 总量 | 27 个 / 944.7 KB / 15 582 行 | 远超我们 390 KB 编译悬崖（`AGENTS.md` §3） |
| 上传面 | `op_host/*.cpp`(1)、`op_kernel/*.cpp`(1)、`*_tiling.h`(1)、`tiling_key_*.h`(1) 合规 | 但另有 **20 个 `op_kernel/*.h`** |
| 最大文件 | `pinv_dsl_window.h` 2884 行、`pinv_dsl_common.h` 2699 行 | 对应 `AGENTS.md` §8.1 禁止通读的那类 kernel |
| 代码性质 | `pinv_dsl_*.h` 是 **TileLang 生成**（`namespace tl::ascend`，`pinv_dsl_common.h:8`；`linalg_pinv.cpp:201-202` 注释直说 "TileLang UB buffers"） | `pinv_local/compact/stable/rect.h` 是手写变体 |
| tiling 结构体 | **60 B**（15 个 uint32，`linalg_pinv_tiling.h:19` 有 `static_assert`） | tiling 拷贝本身极便宜 ⇒ 我们的固定开销不在这一项 |

## 2. 问题 1：跨步 / 交错数据怎么取列（**最重要的可抄项**）

### 2.1 主力手法 = `Gather` + 元素级偏移，**与我们的方案同构**

三步，全部有据：

| 步骤 | 做法 | 逐字证据 |
|---|---|---|
| ① 建偏移数组（大 n） | `CreateVecIndex(0..n-1)` 再 `Muls(step)`，**向量生成，不走标量循环** | `pinv_pipeline.h:53`：`CreateVecIndex(offsets,int32_t(0),size);PipeBarrier<PIPE_V>();Muls(offsets,offsets,static_cast<int32_t>(pitch*4),size)` |
| ① 建偏移数组（小 n） | 标量 `SetValue` 循环 | `linalg_pinv.cpp:63`：`indices.SetValue(i, i*pitch*sizeof(float))` |
| ② 取第 c 列 | 基址 = `c*sizeof(float)`，**同一份偏移数组复用** | `linalg_pinv.cpp:66-67`：`for(column...) Gather(norms,matrix,indices,column*sizeof(float),n)`；同款 `pinv_stable.h:1122`、`pinv_compact.h:183/327/517`、`pinv_local.h:376` |
| ③ 每列后立刻同步 | `Gather` 尾随 `PipeBarrier<PIPE_V>` | `pinv_pipeline.h:57-58`：`Gather(...);PipeBarrier<PIPE_V>();Abs(prod,v,remaining)` |

**对我们 `[N,3]` 的直接换算**：`CreateVecIndex` → `Muls(12)` 得 `i*12` 字节偏移（12 = 3×4），
再 `Gather(col_c, x_ub, idx, c*4, N)`，c=0/1/2 三遍。**索引数组只建一次，三列共用**。
这比我们原先"手工填 0,3,6,…"省掉 N 次 `SetValue`（`pinv_pipeline.h:53` 的写法一次向量指令搞定）。

- **`Gather` 基址与偏移的单位已确认为「字节」**：6 处调用点全部 `*sizeof(float)` 或 `*4`
  （`linalg_pinv.cpp:63/67`、`pinv_pipeline.h:47/53/57`、`pinv_local.h:376`）。
- `Gather` 本身不分配临时空间、不需要 sharedTmpBuffer（`pinv_dsl_common.h:23` 只有 5 参转调）。

### 2.2 备选手法：`GatherMask` + `pattern`（**按 32 B 粒度打包**）

| 形式 | 逐字证据 | 用途 |
|---|---|---|
| 标量 pattern `uint8_t(7)` | `pinv_dsl_common.h:43`：`GatherMask(d,a,uint8_t(7),true,rows,{1,uint8_t(rows),uint16_t(pitch/8),0},kept)` | pattern=7 ⇒ 每 8 个元素取前 3 ⇒ **正是"fp32 三通道解交错"的掩码** |
| 张量 pattern | `pinv_compact.h:271-272`：`GatherMask(packed,matrix[r8],pattern,false,0,{1,(uint8_t)n,(uint16_t)(stride/8),0},retained)` | `pattern` 是 `LocalTensor<uint32_t>` 位掩码（`:265-267` 用 `SetValue` 填 `(1<<n)-1`） |
| 直接常量 | `pinv_compact.h:552`：`GatherMask(matrix,lowMatrix[PAD],uint8_t(7),true,n,{1,(uint8_t)n,(uint16_t)(pitch/8),0},kept)` | 同上，紧凑写法 |

`GatherMaskParams` 的第 3 个字段在这个仓里**一律写成 `pitch/8`**（fp32）或 `/16`（half，
见 `pinv_dsl_half_pipeline.h:15/18`）⇒ 该字段是 **32 B 块单位**，不是元素单位。抄的时候别写元素数。

### 2.3 「先补 32 B 再向量化」的官方写法（也是我们的兜底）

`pinv_dsl_common.h:21`（`pv_load_rows`，全文件最值得抄的一行）：
```
DataCopyPad(d,a,DataCopyExtParams{rows, cols*4, sourceGap*4, destinationGap/8, 0},
            DataCopyPadExtParams<float>{padding, 0, uint8_t((8-cols%8)%8), 0})
```
⇒ `rightPadding = (8 - cols%8)%8` 是"把行宽补齐到 8 个 float（32 B）"的**标准算式**，
`pinv_compact.h:22`、`pinv_stable.h:23/28`、`pinv_local.h:23` 反复复用同一式。
**取列前若列宽 <32 B，先 `DataCopyPad` 补齐再进向量** —— 这在他们的每条路径上都是默认动作。

### 2.4 明确**没有**用的路子

- `Copy`+`DataCopyParams` 只用于**UB 内整块行搬**（`pinv_dsl_common.h:17`、`pinv_stable.h:1320`），
  `blockLen/gap` 一律 `/8`，**36 B 步长取 3 列做不了**（32 B 块粒度，与 `vector_api.md:292` 结论一致）。
- 未见 `Transpose`/`TransDataTo5HD`/`Broadcast` 用于取列（`Brcb` 只做"列→块"广播，`linalg_pinv.cpp:79`）。

### 2.5 换算成我们的写法（按 2.1 三步直接落）

```cpp
// 一次建偏移，三列复用 —— 对应 pinv_pipeline.h:53
CreateVecIndex(idx.ReinterpretCast<int32_t>(), 0, N);                        // 0..N-1
PipeBarrier<PIPE_V>();
Muls(idx.ReinterpretCast<int32_t>(), idx.ReinterpretCast<int32_t>(), 12, N); // 12 = 3*4 字节
PipeBarrier<PIPE_V>();                                                      // 对应 :57-58 的紧邻同步
// 三列常驻 —— 对应 linalg_pinv.cpp:66-67，base = c*sizeof(float)
Gather(colX, xUb, idx, 0 * sizeof(float), N); PipeBarrier<PIPE_V>();
Gather(colY, xUb, idx, 1 * sizeof(float), N); PipeBarrier<PIPE_V>();
Gather(colZ, xUb, idx, 2 * sizeof(float), N); PipeBarrier<PIPE_V>();
```

- `Muls` 写在 **`int32_t` 视图**上（`pinv_pipeline.h:53` 先 `ReinterpretCast<int32_t>()` 再 `Muls(int32_t)`）
  ⇒ 偏移是**有符号 32 位字节偏移**，要求 `N*12 < 2^31`（N ≤ 1.7 亿，我们远低于此，安全）。
- 我们原方案"手填 0,3,6,…"的 N 次 `SetValue` 被这里 **2 条向量指令**替代（`pinv_pipeline.h:53`）。

## 3. 问题 2：同步怎么省（含唯一一条实测比例）

| 手法 | 逐字证据 | 说明 |
|---|---|---|
| **双同步宏，只保留 V↔S** | `linalg_pinv.cpp:26-27`：`VS(){SetFlag<HardEvent::V_S>(0);WaitFlag<HardEvent::V_S>(0);}` / `SV(){...S_V...}` | **与我们「每查询 2 次同步」完全一致**；注意他们是 **Set 后立即 Wait**（不跨指令重叠），即"同步次数优先、延迟不藏" |
| 二次封装的"取标量"最小序列 | `linalg_pinv.cpp:28`：`Root()`：`SetValue → SV → Sqrt → VS → GetValue` | 一次标量往返还被包成可复用函数，避免漏同步 |
| 规约后取标量**不落 UB** | `GetReduceRepeatMaxMinSpr<float>(best,pivotBits)` `linalg_pinv.cpp:72`；`GetReduceRepeatSumSpr<float>()` `pinv_dsl_common.h:2719` | **省掉"reduce→GetValue"之间的一次同步**，这是我们 §3 该抄的关键 |
| 只对必要 pipe 插同步 | `linalg_pinv.cpp:95-99` 连发 `V_MTE3`/`S_MTE3`/`MTE3_V`/`MTE3_MTE2` | 出口方向全向打断，说明他们不吝惜"次数"，只吝惜"跨指令依赖" |
| 搬运算摊平"排空"成本 | `pinv_refinement.h:76-77` 注释：*"batching the reads turns t.cols single-row transfers (**each with its own pipeline flush**) into t.cols/span of them"* | ⇒ **每次单行搬运算一次 flush**，所以合批。**我们的 `x` 必须一次整块搬，不能按行** |
| **唯一量化数字** | `pinv_refinement.h:84-87` 注释：标量读因子"cost one UB access per owned row per column **plus the pipeline flush** that made the access legal, which **profiling showed to be a third of this kernel's time**" | 全文**没有 µs/ns 级实测数字**；只有这一条"标量读+其同步 ≈ 1/3 核时"。⇒ 我们也该把"标量逐点收尾"当第一大敌，不当作零成本 |
| `SyncAll` | 只出现在"跨核写 metadata → 读"处：`pinv_stable.h:1118`、`pinv_pipeline.h:224/390`、`linalg_pinv.cpp:229`（且 `:228-230` 用临时 `TPipe` 包住，注释 `:238` 说明 0 是跳过 JIT-only setter） | 与 `AGENTS.md` §4.3 一致：只在最外层/必要时用 |

## 4. 问题 3：小 shape / µs 级固定开销的压法

| 手法 | 逐字证据 | 对我们的意义 |
|---|---|---|
| **TU 级 task type 字面量** | `linalg_pinv.cpp:181` `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`；`:183` `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` | 印证 `AGENTS.md` §4.4：必须整 TU 级、写**字面量**；纯 Vector 用 `AIV_1_0` |
| **tiling 直读 + 提前 return，抢在 tiling 拷贝之前** | `linalg_pinv.cpp:188-189`：`auto packet = reinterpret_cast<__gm__ const uint32_t*>(tiling); if(GetBlockIdx() >= packet[offsetof(LinalgPinvTilingData,batch)/sizeof(uint32_t)]) return;`，注释 `:187` *"Keep the DSL inactive job guard **ahead of** the CANN tiling copy"*，整体在 `:186-190` 的 `if constexpr(COMPACT)` 内 | **可直接抄**：空 batch / 空闲核在 `GET_TILING_DATA_WITH_STRUCT` 之前就走人 |
| 核数选择 | `op_host/linalg_pinv.cpp:42/175` `SetBlockDim(std::min<uint64_t>(batch, platform.GetCoreNumAiv()))`；`:181` 紧凑路径直接 `GetCoreNumAiv()`；`:190-194` 用 `GetCoreNumAic()` 反推 | 与我们"按 batch 取核、上限 AIV 数"一致 |
| UB 预算真读平台值 | `op_host/linalg_pinv.cpp:34-35` `GetCoreMemSize(CoreMemType::UB, ubSize)`，随后 `:37/53/168` 全部拿 `ubSize` 判 | 别写死 192 KB；`:168` 还留 `160*1024` 的自留余量 |
| 静态 Tensor（不走 TPipe） | `pinv_dsl_block_atomic.h:20-30`：`LocalTensor<float> a(TPosition::A1, 0, 4096)` 等 | **确认静态 Tensor 语法可用**；但注意他们只在 **A1/A2/B2/CO1**（cube）这么写，**UB 侧走 `TPipe`+`TBuf`**（`linalg_pinv.cpp:22/32`）。我们纯 UB 用 `TPosition::VECCALC` **在本参考中无先例（未核实）** |
| UB 手工排布 | `linalg_pinv.cpp:33-36` 用一个 `off` 游标顺序切 buffer | 与我们静态排布等价，可抄"游标切分"的可读写法 |
| 快路径 + 回退 | `linalg_pinv.cpp:147-150`（`rows<=16` 走 `TryCompactQuickLight`）、`:133-145`（PIPELINE 失败即落回通用路径） | 与 `AGENTS.md` §5.7「别硬编码 8 个 shape」兼容：`op_host/linalg_pinv.cpp:179-200` 用一串**条件**决定 tiling key，而非 shape 表 |
| **workspace=0 仅当 `local`** | `op_host/linalg_pinv.cpp:177` `ws[0] = t->local ? 0 : GetLibApiWorkSpaceSize()+...`；`:185` `if(!COMPACT && ws[0]==0) ws[0]=32` | ⚠️ **反例**：他们**允许非 0**，甚至强行补 32。我们 `workspace_bytes` 必须严格 0（`AGENTS.md` §3），此路不通 |

## 5. 问题 4：规约 API 的逐字签名与参数含义

| API | 逐字调用（含行号） | 参数含义（由用法反推） |
|---|---|---|
| `ReduceMax` | `linalg_pinv.cpp:49` `ReduceMax(red, lowMatrix, tmp, count, false)`；`tmp` 是 UB 标量区（`:35` 切 32 float） | **`(dst, src, sharedTmpBuffer, count, calIndex)`** ⇒ sharedTmpBuffer 是**第 3 参**、必须有 |
| `ReduceMax`（复用源） | `pinv_local.h:243` `ReduceMax(red, prod, tmp, t.cols, true)` | 第 5 参 `calIndex=true` 是**索引模式**，不是"复用源" |
| `ReduceSum` | `linalg_pinv.cpp:57` `ReduceSum(red, lowMatrix, tmp, count)` | `(dst, src, sharedTmpBuffer, count)`，**无 bool 尾参** |
| `WholeReduceMax`（标量 mask） | `linalg_pinv.cpp:70` `WholeReduceMax(red, prod, mask, 1, 1, 1, 8)`，`mask` 为 `uint64_t[2]={available,0}`（`:69`） | `(dst, src, mask, repeatTimes, dstRepStride=1, srcBlkStride=1, srcRepStride=8)`，**无 sharedTmpBuffer** |
| `WholeReduceMax`（分块 + 汇总） | `pinv_stable.h:1130/1132/1134`：先 `mask=uint64_t(64), repeat=chunks, srcRepStride=8`，尾块 `mask=tail, repeat=1`，再 `summaryMask=0x5555` 汇总 | **这就是我们「每 64 点一个 gate」的原型**；`0x5555` 取偶数 lane（value）跳过奇数 lane（index） |
| `WholeReduceMax<T,ORDER>` | `pinv_dsl_common.h:2720` `WholeReduceMax<float>(d,a,mask,repeats,1,1,8,ReduceOrder::ORDER_ONLY_VALUE)` | 存在 `ReduceOrder` 尾参重载 ⇒ 与 `vector_api.md:198`「9.0.0 无 `ReduceMode`」**不冲突**（是两个不同枚举名） |
| `WholeReduceSum` | `pinv_refinement.h:7` `WholeReduceSum(parts[chunk*8], square[chunk*64], 64, owned, 1, 1, r8/8)`；`pinv_stable.h:54` `WholeReduceSum(red,prod,r8,1,1,1,8)` | `(dst, src, mask, repeatTimes, dstRepStride, srcBlkStride, srcRepStride)`；**`srcRepStride` 单位 = 32 B 块**（`r8/8` 与 `8` 即 64 float/行） |
| `GetReduceRepeatSumSpr` | `pinv_dsl_common.h:2719` `ns_acc(...){value=AscendC::GetReduceRepeatSumSpr<float>();}` | **无参**，直接取上一次规约的 repeat 累加值，省一次同步 |
| `GetReduceRepeatMaxMinSpr` | `linalg_pinv.cpp:72` `GetReduceRepeatMaxMinSpr<float>(best, pivotBits)` | 出 **value + 位模式 index**（`:73` 再 `reinterpret_cast<uint32_t*>` 取整数） |
| 计数模式（破 Repeat 上限） | `pinv_dsl_common.h:2718` `SetMaskCount();SetVectorMask<float>(0,n);vcadd(...,1,1,1,8,1);SetMaskNorm();ResetMask()` | 非 64 整倍数时用**计数模式** + `vcadd` 直接出标量 |

⚠️ **`mask` 语义存疑，必须本地实测**：同一份代码里 `mask` 出现两种写法 ——
`uint64_t mask[2]={bits,0}`（明显是**按 lane 位掩码**，`linalg_pinv.cpp:69`、`pinv_stable.h:985`）
与标量 `uint64_t(64)` / `tail`（明显是**元素个数**，`pinv_stable.h:1130-1132`）。
本机无 CANN 头文件（`ASCEND_HOME_PATH` 为空、仓内无 `kernel_operator.h`），
**这两个重载的区别我未能核实**。我们落地前必须用 2 个用例（n=64、n=37）实测哪一种，别照抄。

## 6. 问题 5：反例 —— 他们已经踩过 / 明确规避的坑

| 坑 | 他们的处置（行号） | 结论 |
|---|---|---|
| `DataCopy` 单位/取整 | 凡非 32 B 对齐一律 `DataCopyPad`；`DataCopyParams` 的 `blockLen/gap` 全部 `/8`（fp32）/ `/16`（half）：`pinv_dsl_common.h:17`、`pinv_stable.h:1320`、`pinv_dsl_half_pipeline.h:15/18` | 印证 `vector_api.md:309`：`DataCopyParams` 是 32 B 块数，不是元素数 |
| 行宽不足 32 B | `rightPadding=(8-cols%8)%8` 补齐（`pinv_dsl_common.h:21` 等 5 处） | **必须先补，再向量** |
| **Repeat 上限** | 逐元素指令按 **16 320 = 255×64** 分块：`pinv_pipeline.h:40/157/304/321`、`pinv_dsl_window.h:428`；规约用 `4096` 分块：`pinv_pipeline.h:32-34`；重复次数直接 `min(remaining-row_chunk*255, 255)`：`pinv_dsl_peer_tiles.h:305` | **`repeat ≤ 255` 是硬上限**，且他们连 `255` 都显式夹紧。我们 N 大时必须按 16 320/次 或 255 repeat 分块 |
| UB 不够 | `op_host/linalg_pinv.cpp:53/67/78/166-168` 一路用 `ubSize` 做除法反算容量并下调 `inverseTile`；`:168` 预留 `160 KB` 上限 | 抄"按 ubSize 反算块数"，别写死 |
| `Duplicate` 不按 count 截断 | `Duplicate(matrix,0.0f,count)` 的 `count` 恒为 `n*pitch`（`linalg_pinv.cpp:44`、`pinv_compact.h:296`），`pitch` 本身是 8 的倍数（`linalg_pinv.cpp:31` `pitch=2*PAD+8`） | 他们**从未**用非 8 倍长的 `Duplicate` ⇒ 与 `AGENTS.md` §4.1 一致，我们缓冲长度必须 8 float 向上取整 |
| 32 B 写对齐 / 507035 | **未核实**：全仓没有一处注释提到 507035 或对齐报错 | 不能当作"他们验证过" |
| 禁用 API | `PRINTF`/`getenv`/`printf` **全仓 0 命中**（只有 `static_assert`） | 干净，符合队规 |
| 逐点标量收尾 | 他们**没有**"gate>0 才标量回退"的机制，而是整条路径向量化；只在 cube 侧用标量 | 我们的 gate 回退写法在此**无先例可参照** |

## 7. 我们该抄哪 3 条

1. **取列 = `CreateVecIndex` + `Muls(12)` 建偏移，再一次 `Gather(base=c*4)` 出三列**
   （`pinv_pipeline.h:53/57`、`linalg_pinv.cpp:63/67`）。索引数组建一次、三列复用，
   比手填 `SetValue` 省 N 次标量；且每列 `Gather` 后紧跟 `PipeBarrier<PIPE_V>`（`pinv_pipeline.h:57-58`）。
2. **gate 压缩用他们的两段式 `WholeReduceMax`**：主块 `mask=64,repeat=N/64,srcRepStride=8`，
   尾块 `mask=tail,repeat=1`，再 `0x5555` 掩码汇总成每 64 点一个 gate
   （`pinv_stable.h:1130-1134`）。**`srcRepStride` 用 32 B 块单位、写 8** 已被 `r8/8` 独立佐证（`pinv_refinement.h:7`）。
3. **固定开销两刀**：① `GET_TILING_DATA_WITH_STRUCT` **之前**直读 `packet[offsetof(...)]` 提前 return
   （`linalg_pinv.cpp:188-189`，注释 `:187`）；② 规约后要标量时用 `GetReduceRepeatSumSpr/MaxMinSpr` 而不落 UB
   （`pinv_dsl_common.h:2719`、`linalg_pinv.cpp:72`），各砍一次同步。

## 8. 我们该避开哪 3 条

1. **别照搬"多路径 + 20 个头文件"的骨架**：944.7 KB / 15 582 行，我们只有 4 个文件、390 KB 悬崖
   （`AGENTS.md` §3）。他们的 `pinv_dsl_*` 还是 TileLang 生成的，**抄了等于把编译器产物当源码**。
2. **别指望 workspace**：`op_host/linalg_pinv.cpp:177` 允许非 0、`:185` 甚至强补 32 B。我们 `ws[0]` 必须严格 0，
   否则按 `AGENTS.md` §3 的实测要吃 +920~1020 µs。
3. **别照抄 `mask` 参数写法**：两种语义（lane 位掩码 vs 元素个数）在同一份代码里并存，本机无法核实
   （§5 末）。先写 2 个用例实测再定，否则大概率静默错数而不是编译报错。

## 9. 未核实清单

- `WholeReduceMax` / `WholeReduceSum` 的 `mask` 到底是位掩码还是元素个数（无本地 CANN 头，§5）。
- `TPosition::VECCALC` 静态 Tensor 在 UB 侧的直接实例（他们 UB 走 `TPipe`，§4）。
- 32 B 写对齐 / `ACL 507035`：全仓**无任何注释或规避代码**涉及。
- 任何 µs / ns 级实测数字：**全仓没有**；唯一量化结论是"标量读 + 其同步 ≈ 1/3 核时"（`pinv_refinement.h:84-87`）。
- 目录名 `1060506` 对应的榜单名次与耗时：未查（本任务禁跑 `fetch_contest.py`）。
