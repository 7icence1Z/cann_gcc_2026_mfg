# AscendC 向量 API 证据速查卡（12 组）—— 只读仓取证

> **谁该读**：要把纯标量 radius kernel 改成「`Compare` 出掩码 + `Gather` 反交错 + `Cast` 转 fp16」的人。
> **前提约束（必须记住）**：本机**没有 CANN 工具链**（无 bisheng、无 `kernel_operator.h`、
> `**/*kernel_operator*.h` 在仓内 0 命中）⇒ **本文一个字都没有经过编译验证**。
> 每条结论只回答一个问题：「仓里有没有人真的这样写过，写在哪一行」。
> **边界自证**：本轮**只读** `refs/**` `ops/**` `docs/**` `build/**`，**只写** `build/research/cann-api/`；
> 未改 `ops/**`、`tools/**`、`refs/**`，未 git 提交，未调 `tools/cannjudge.py`，未向平台发任何请求。

---

## §0 证据分级与档案（引用前先看这一节）

| 级别 | 含义 | 用法 |
|---|---|---|
| 【一手-A】 | 仓内**规范算子全套源码**（华为官方示例仓的选手提交，带 `op_host`+`op_kernel`+UT） | 可直接当"这样写能编译"的依据 |
| 【一手-B】 | 仓内**上届比赛真源码**（`linalg_pinv` 那套 2741 行的 DSL 封装，逐字符是真提交） | 单位/参数顺序的最高密度证据 |
| 【一手-C】 | 仓内**官方 kernel 快照**（DrivingSDK PR #1204 的 `radius.cpp`，与我们同题族） | 与本题最贴的一手；但**是外部源码快照**，非本仓作者所写 |
| 【一手-D】 | 仓内**华为技术文档原文**（`refs/ascendc-ub/` 的 UB bank 文档） | `mask`/`RepStride` 的语义 |
| 【一手-E】 | 仓内**我们自己的落地写法**（`ops/radius/v1xx-vec*`） | 只证明"我们打算怎么写"，**不证明它对** |
| 【二手】 | 转述外部文档页码（`docs/research/vector_api.md` 的 `D900:xxxx`、`build/refhunt/REPORT.md`） | **必须标注二手**；与一手冲突时以一手为准 |
| 【无】 | 仓内**零证据** | 只能真机探针（见 §B） |

**档案例子（后面只用短标签）**

- 【celu】`refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu.h`（747 行，规范算子；【一手-A】）
- 【celu-tiling】`refs/ascendc-example-celu/submissions/sohnkee/op_host/celu_tiling.cpp`（【一手-A】）
- 【pinv】`refs/others/code/op_kernel/` 下的 `pinv_dsl_common.h` / `pinv_compact.h` / `pinv_stable.h` /
  `pinv_pipeline.h` / `pinv_local.h` / `pinv_refinement.h` / `pinv_cube_residual.h` / `pinv_dsl_half_pipeline.h` /
  `linalg_pinv.cpp`（【一手-B】；⚠️ `refs/others/1_submission_1060506pinv/code/` 是**同一份提交的字节相同副本**，
  引用时任选其一，**不算两个独立实现**）
- 【radius-official】`build/refhunt/_driving/kernels__op_kernel__radius.cpp`（265 行；来源 `Ascend/DrivingSDK@ed256510` PR #1204，见 `build/refhunt/REPORT.md:50-52`；【一手-C】）
- 【radius-official-host】`build/refhunt/_driving/kernels__op_host__radius.cpp`（【一手-C】）
- 【ubdoc】`refs/ascendc-ub/ub_README.md`（【一手-D】）
- 【eigh-jnu】`build/research/eigh-distill/extract/jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp`（【一手-B】，由前序 subagent 从 `refs/算子库_JSONL数据集` 解包）
- 【eigh-xd】`build/research/eigh-distill/extract/xdInternet/LinalgEigh/op_kernel/linalg_eigh_base_s1.h`（同上）
- 【self】`ops/radius/v136-vecnogate/op_kernel/radius.cpp`（【一手-E】）
- 【二手-va】`docs/research/vector_api.md`（664 行，**二手**，引外部文档 ID）

⚠️ **本仓不存在 `refs/operators/` 目录**（任务清单里提到的那个路径）——最近等价物是 `refs/others/`（上届 pinv 提交）
与 `refs/算子库_JSONL数据集/`（157 MB JSONL，可 grep 但行号是 JSONL 行号，不宜当行级证据）。

**统计口径（复现用）**：本文所有"全仓计数"都是
`Get-ChildItem -Recurse -Include *.h,*.cpp -Path refs,ops,build,docs` ⇒ **1583 个文件**，
`Select-String -AllMatches` 后按捕获组计数。⚠️ **不要用 DSH 的 `grep` 工具复核这些数字**：
它遵守 ignore 规则、**看不到 `build/**`**（实测对 `CMPMODE::` 返回 0 命中，而 `build/refhunt/_driving/` 里就有）。
体检脚本：`build/research/cann-api/_check_doc.py`（校验 UTF-8 / 无 CRLF / 无控制字符 / §A 行数 / 引用文件存在性）。

---

## §1 类型与缓冲（第 1–5 条）

### 1.1 覆盖自检：12 组 API 的证据状态

| # | API 组 | 状态 | 最强证据 |
|---|---|---|---|
| 1 | `LocalTensor<T>` / `GlobalTensor<T>` | 【一手】 | 【celu】L50-51、L92；【radius-official】L49-56 |
| 2 | `TBuf<TPosition>` + `Get<T>()` | 【一手】 | 【radius-official】L58-68 + L95 `ptrXBuf.Get<int32_t>()` |
| 3 | `TQue<QuePosition,N>` + `AllocTensor/EnQue/DeQue/FreeTensor` | 【一手】 | 【celu】L47-48、L509、L92-99、L117 |
| 4 | `InitBuffer` | 【一手】 | 【celu】L89、L509；【radius-official】L58-68 |
| 5 | `DataCopy`（count / `DataCopyParams` 两族） | 【一手】双证 | 【celu】L531、L556；【pinv】L17、`pinv_dsl_half_pipeline.h:15` |
| 6 | `DataCopyPad`（`DataCopyExtParams` / `DataCopyParams` 两代） | 【一手】三证 | 【celu】L93-95、L122；【pinv】L21-22；【radius-official】L97-99 |
| 7 | `Cast` + `RoundMode` | 【一手】 | 【pinv】`pinv_dsl_half_pipeline.h:16-17`；【eigh-jnu】L799 |
| 8 | `Adds/Muls/Add/Sub/Mul`（标量式 + 张量式） | 【一手】 | 【pinv】L12-14；【radius-official】L144-150；【eigh-jnu】L778-781 |
| 9 | `Duplicate` | 【一手】 | 【pinv】L10；【radius-official】L155、L174 |
| 10 | **`Compare` / `CompareScalar` / `Compares`** | 【一手】3 种形态 | 【radius-official】L152；【eigh-jnu】L780、L800 |
| 11 | **`Gather`**（+`GatherMask`） | 【一手】强 | 【pinv】`pinv_compact.h:177+183`、`pinv_pipeline.h:57`；【radius-official】L157 |
| 12 | `WholeReduceSum` / `BlockReduceSum` / `ReduceSum` | 【一手】三件套齐 | 【pinv】`pinv_stable.h:54-55`；【eigh-xd】L258-263；【eigh-jnu】L193 |
| 13 | `PipeBarrier<PIPE_*>` / `SetFlag`/`WaitFlag` | 【一手】 | 全仓统计（§7）；【eigh-xd】L33-47 |
| 14 | `GetValue` / `SetValue` | 【一手】 | 【celu】L229、L234；【pinv】`linalg_pinv.cpp:28` |
| 15 | `GetBlockNum` / `GetBlockIdx` / `GetCoreMemSize` | 【一手】 | 【radius-official】L37；【pinv】`pinv_cube_residual.h:32-33`；【celu-tiling】L569 |

### 1.2 `LocalTensor<T>` / `GlobalTensor<T>`

`GlobalTensor` 的**元素域**下标是相对 `SetGlobalBuffer` 的基址；`LocalTensor` 是 UB 内的视图。

```cpp
// 【celu】L50-51
GlobalTensor<T> inputGMX;
GlobalTensor<T> outputGMY;
// 【celu】L85-86（InitAndProcess 里）
inputGMX.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(x));
outputGMY.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(y));
// 【radius-official】L49  —— 注意 length 参数是「元素个数」，且给了 2*nPointsX
xGm.SetGlobalBuffer((__gm__ float *)x, COORDINATE_DIM * numPointsX);
```

- 【一手】`GlobalTensor<T>::operator[](int64_t)` 的下标是**元素**，不是字节：【celu】L531
  `DataCopy(xLocal, inputGMX[offset], static_cast<uint32_t>(currentNum));`，其中
  `offset` 形参类型是 `int64_t`（L527）、`currentNum` 也是元素数——反证在 L554-561：
  同一函数里用 `offset % blockElems == 0 && currentNum % blockElems == 0`（`blockElems = 32/sizeof(T)`，L88）
  判断"能不能走 `DataCopy`"，**只有元素域才能这样和 `32/sizeof(T)` 取模**。
- 【坑】`LocalTensor<T>` 的 `t[i]` 产生**偏移后的视图**，其物理地址 = 基址 + `i*sizeof(T)`；
  若 `i*sizeof(T)` 不是 32 的倍数，**后续向量 API 会踩 UB 对齐**（【二手-va】L80-81 有同结论，标注二手）。

### 1.3 `TBuf<TPosition>` + `Get<T>()` —— RADIUS 官方 kernel 的选择

```cpp
// 【radius-official】L58-68（节选）
pipe.InitBuffer(ptrXBuf, bufferSizePtr);
pipe.InitBuffer(xBuf, bufferSizePoints); // 32KB
pipe.InitBuffer(distBuf, bufferSizePoints / COORDINATE_DIM); // 16KB
pipe.InitBuffer(maskBuf, bufferSizePoints / COORDINATE_DIM  / sizeof(int32_t)); // 4KB
```
```cpp
// 【radius-official】L95-96 / L133-137 —— Get<T>() 取视图
ptrXLocal = ptrXBuf.Get<int32_t>();
distLocal = distBuf.Get<float>();
maskUint8 = maskBuf.Get<uint8_t>();
indexXTensor = indexXBuf.Get<int32_t>();
```
- 【一手】声明形式：`TBuf<TPosition::VECCALC> mem;`（【pinv】`linalg_pinv.cpp:22`）；
  **`TBuf` 用 `TPosition::`、`TQue` 用 `QuePosition::`** —— 仓内两种拼法**各自独立、从没混用**
  （grep 全仓：`TQue<TPosition` 0 命中、`TBuf<QuePosition` 0 命中）。**照抄各自的形式最安全。**
- 【一手】`InitBuffer(TBuf&, bytes)` 两参；`InitBuffer(TQue&, bufNum, bytes)` **三参**（【celu】L89 vs L509）。
- 【一手】`GetCoreMemSize` 取到的 UB 总大小可直接用于 InitBuffer 预算：
  【pinv】`pinv_dsl_half_pipeline.h:45` `pipe.InitBuffer(ascend_ub, 196352);`（191.75 KB）。

### 1.4 `TQue<QuePosition,N>` + 四个动作

```cpp
// 【celu】L47-48 声明（N = QUEUE_DEPTH，双缓冲就填 2）
TQue<QuePosition::VECIN, QUEUE_DEPTH> inputQueueX;
TQue<QuePosition::VECOUT, QUEUE_DEPTH> outputQueueY;
// 【celu】L92 AllocTensor<T>()   → LocalTensor<T>，独占一块
LocalTensor<T> xLocal = inputQueueX.AllocTensor<T>();
// 【celu】L96 / L98 / L117 / L118 / L120 / L123
inputQueueX.EnQue<T>(xLocal);
xLocal = inputQueueX.DeQue<T>();
inputQueueX.FreeTensor<T>(xLocal);
outputQueueY.EnQue<T>(yLocal);
yLocal = outputQueueY.DeQue<T>();
outputQueueY.FreeTensor<T>(yLocal);
```
- 【一手】**`EnQue` 是给 MTE2/MTE3 与 V 之间加同步的**，不是可有可无的记账：
  少 `EnQue/DeQue` 或 `SetFlag/WaitFlag` 就会出现"搬运还没落 UB 就去读"。
- 【坑】`AllocTensor<T>()` 在类模板里必须写 `this->` 或 `template` 消歧（【celu】L530 用的是
  `inputQueueX.template AllocTensor<T>()`；L92 用的是 `inputQueueX.AllocTensor<T>()`，因为那里不是依赖上下文）。
  **在模板类成员函数里一律加 `template`** 最省事。

---

## §2 搬运：`DataCopy` 与 `DataCopyPad`（**本文最贵的一节**）

### 2.1 单位总表（按「调用」分，不是按「结构体」分）

| 调用形态 | 参数结构 | `blockLen` 单位 | GM 侧 stride | UB 侧 stride | 一手证据 |
|---|---|---|---|---|---|
| `DataCopy(dst, src, count)` | — | `count` = **元素个数** | — | — | 【celu】L531、L556 |
| `DataCopy(d, a, DataCopyParams)` | `DataCopyParams` | **32 B DataBlock 数**（fp32 `/8`、fp16 `/16`） | 32 B 块 | 32 B 块 | 【pinv】L17；`pinv_dsl_half_pipeline.h:15` |
| `DataCopyPad(ub, gm, DataCopyExtParams, padParams)` | `DataCopyExtParams` | **字节** | **字节** | **32 B 块** | 【pinv】L21 |
| `DataCopyPad(gm, ub, DataCopyExtParams)` | `DataCopyExtParams` | **字节** | **32 B 块** | **字节** | 【pinv】L22（3 参，无 padParams） |
| `DataCopyPad(ub, gm, DataCopyParams, DataCopyPadParams)` | `DataCopyParams`（旧代） | **字节**（与 `DataCopy` 的同名字段**单位不同**！） | strided 全 0，无证据 | 同左 | 【radius-official】L97-99、L121-125 |

**⇒ 同名字段 `blockLen`/`srcStride` 在 `DataCopy` 与 `DataCopyPad` 下单位差 32 倍。** 这是本仓最危险的静默错。

### 2.2 逐字证据

```cpp
// 【一手-B】【pinv】pinv_dsl_common.h:17 —— DataCopy + DataCopyParams：一律 /8（fp32）
__aicore__ inline void pv_copy_ub_rows(LocalTensor<float> d,LocalTensor<float> a,LocalTensor<float>,
  int rows,int width,int sourceGap,int destinationGap){
  DataCopy(d,a,DataCopyParams{uint16_t(rows),uint16_t(width/8),uint16_t(sourceGap/8),uint16_t(destinationGap/8)});}
// 【一手-B】pinv_dsl_half_pipeline.h:15 —— fp16 一律 /16 ⇒ 证明单位确实是 32 B 而不是 8 个元素
... DataCopyParams{... width/16 ... sourceGap/16 ...}
```
```cpp
// 【一手-B】【pinv】pinv_dsl_common.h:21 —— GM→UB：blockLen 字节、GM stride 字节、UB stride /8
... DataCopyPad(d,a,DataCopyExtParams{uint16_t(rows), uint32_t(cols*4), uint32_t(sourceGap*4),
    uint32_t(destinationGap/8), 0},
    DataCopyPadExtParams<float>{padding, 0, uint8_t((8-cols%8)%8), 0});
// 【一手-B】【pinv】pinv_dsl_common.h:22 —— UB→GM：mirror，srcStride /8（UB 侧）、dstStride *4（GM 侧）
... DataCopyPad(d,a,DataCopyExtParams{uint16_t(rows), uint32_t(cols*4), uint32_t(sourceGap/8),
    uint32_t(destinationGap*4), 0});
```
> 同一对 `(sourceGap, destinationGap)` 在 L21 与 L22 里 **4 和 /8 恰好互换** ⇒ 这**不是巧合**，
> 是作者对「GM 侧字节 / UB 侧 32 B 块」的直接编码。**这是全仓最强的一条单位证据。**

```cpp
// 【一手-C】【radius-official】L121-127 —— 与本题同题族的官方写法
DataCopyParams copyParamsX {1, static_cast<uint16_t>(numBatchPointsX * sizeof(float)), 0, 0};
DataCopyPadParams padParams{true, 0, 0, 0};
DataCopyPad(pointsXLocal, xGm[ptrXLeft], copyParamsX, padParams);
```
- 这里的 `DataCopyParams.blockLen = 元素数 * sizeof(float)` = **字节**。
- 反证：`numBatchPointsX = 4096` 时若按 32 B 块解释，就要搬 `4096*4*32 = 512 KB` 进一个 **32 KB** 的
  `xBuf`（`bufferSizePoints = 32768`，【radius-official-host】L74）⇒ 溢出一整个数量级。**实际跑得起来 ⇒ 只能是字节。**
- ⚠️ 该处 `srcStride/dstStride` 恒 `0`，**旧代 `DataCopyParams` 的 stride 单位仓内无证据**（§B-11）。

### 2.3 `DataCopyPad` 的两种重载（这是任务里问的"padParams 问题"）

- **GM→UB 必须带第 4 参** `padParams`：`DataCopyPad(local, global, ext, pad)`【celu】L95、L560；【pinv】L21；【radius-official】L99、L124。
- **UB→GM 只有 3 参**，**没有** padParams 重载：`DataCopyPad(global, local, ext)`【celu】L122、L660；【pinv】L22；【radius-official】L165。
  仓内**没有一处**给 UB→GM 传 padParams ⇒ 写 4 参会编译不过（高置信推断，非编译验证）。
- 两代 pad 结构体都是 4 字段，但**元素类型不同**：
  - `DataCopyPadExtParams<T>{isPad, leftPadding, rightPadding, paddingValue}` → 【celu】L94 `{false, 0, 0, static_cast<T>(0)}`
  - `DataCopyPadParams{isPad, leftPadding, rightPadding, paddingValue}` → 【radius-official】L98 `{true, 0, 0, 0}`
  - 【无】两代 `paddingValue` 的确切类型（一个显式 `static_cast<T>`，一个裸 `0`）—— 仓内无声明可查。

### 2.4 坑（按危险度排序）

1. **单位混用**（§2.1）：`DataCopyParams` 在 `DataCopy` 里是 32 B 块、在 `DataCopyPad` 里是字节。
   写错方向的后果：要么**搬 32 倍量撑爆 UB**，要么**只搬 1/32 数据、静默错**。
2. **`DataCopy` 的 `count` 不是 32 B 倍数时会向下取整**（【二手-va】L99 引 `D900:0103`，**二手**）⇒
   【一手-A】【celu】L555 的处理方式是**先判断再走两条路**：
   ```cpp
   if (offset % blockElems == 0 && currentNum % blockElems == 0) { DataCopy(xLocal, inputGMX[offset], count); }
   else { DataCopyPad(...); }
   ```
   其中 `constexpr int64_t blockElems = 32 / sizeof(T);`（【celu】L88、L554）。**这就是"32 B 对齐后才用 DataCopy"的范本。**
3. **GM 基址不对齐**：`GlobalTensor` 的 `[offset]` 若让首地址不按 `sizeof(T)` 对齐会出问题，32 B 不对齐则必须用 `DataCopyPad`（同上）。
4. **连官方注释都会混 elem/byte**：【radius-official】L67
   `pipe.InitBuffer(numNeighborsBuf, ALIGN_NUM_8 * sizeof(int32_t)); // 8B` —— 实际是 `8*4 = 32 B`，
   注释写的 "8B" 是错的（应是 8 个元素）。**别拿注释当单位证据，只认代码里的 `*sizeof(T)` / `/8`。**

---

## §3 数值：`Adds` / `Muls` / `Add` / `Sub` / `Mul` / `Duplicate` / `Cast`

### 3.1 两套形态（`calCount` 式 vs 高维切分式）

| 形态 | 例子 | `calCount` 单位 |
|---|---|---|
| 简单式 | `Adds(d, a, v, n)`【pinv】L12；`Muls(d,a,v,n)` L12；`Mul(d,a,b,n)` L13；`Add` L14；`DataCopy(d,a,n)` L16 | **元素个数** |
| 高维切分式 | `Adds<float,false>(oldLo, lo, 0.0f, len, 1, UnaryRepeatParams{1,1,8,8})`【eigh-jnu】L778；`Sub<float,false>(scratch, hi, lo, len, 1, BinaryRepeatParams{1,1,1,8,8,8})` L779 | 第 4 参 `len` = 本轮 `mask`（**元素个数，fp32 下 ≤64**），第 5 参 = `repeatTimes` |

```cpp
// 【一手-C】【radius-official】L144-150 —— 本题族的真实调用序列（calCount 全部是"对齐后的元素数"）
Adds(distLocal, pointsXLocal, y1, numBatchPointsAlignedX);
Adds(tempLocal, pointsXLocal[numLocalPoints], y2, numBatchPointsAlignedX);
PipeBarrier<PIPE_V>();
Mul(distLocal, distLocal, distLocal, numBatchPointsAlignedX);
Mul(tempLocal, tempLocal, tempLocal, numBatchPointsAlignedX);
PipeBarrier<PIPE_V>();
Add(distLocal, distLocal, tempLocal, numBatchPointsAlignedX);
PipeBarrier<PIPE_V>();
```
⚠️ **这条"`y1` 标量"路线值得抄**：`y1 = -1 * pointsYLocal.GetValue(pointIdx)`（L142）后
`Adds(distLocal, pointsXLocal, y1, ...)` 就等于 `x - y`，**省掉一个 `Duplicate` 或减数张量**。

- **`Duplicate(dst, scalar, calCount)`**：【pinv】L10 `Duplicate(d,v,n)`；【radius-official】L155
  `Duplicate(indexYTensor, pointIdxAbs, numBatchPointsAlignedX);`（`dst` 是 `int32`、scalar 是 `int32` ⇒ **T 由 dst 推出**）；
  【radius-official】L174 `Duplicate(numNeighborsCoreTensor, numOutputPoints, usedCoreNum * ALIGN_NUM_8);`
  【pinv】`linalg_pinv.cpp:44` `Duplicate(matrix, 0.0f, count);`
- 【一手】**`Duplicate` 的写粒度是 32 B，不按 `calCount` 截断**（`AGENTS.md` §4.1 真机硬规则）
  ⇒ `calCount` 不是 8 的倍数时，**尾部 8 个元素可能被整块写**。官方 kernel 的应对是**故意算到 64 对齐的垃圾区**
  （`numBatchPointsAlignedX`，L116）再用精确 `numBatchPointsX` 去消费掩码。**这是"算到对齐、用精确"的标准范式。**

### 3.2 `Cast` 与 `RoundMode`

```cpp
// 【一手-B】pinv_dsl_half_pipeline.h:16-17 —— 双向都只用 CAST_NONE
__aicore__ inline void hp_float(LocalTensor<float> d,LocalTensor<half> a,LocalTensor<float>,int n){Cast(d,a,RoundMode::CAST_NONE,n);}  // half → float
__aicore__ inline void hp_half (LocalTensor<half> d,LocalTensor<float> a,LocalTensor<half>,int n){Cast(d,a,RoundMode::CAST_NONE,n);}   // float → half
// 【一手-B】【eigh-jnu】L799 —— int32 → float 走模板式
Cast<float,int32_t,false>(one,negative.template ReinterpretCast<int32_t>(),RoundMode::CAST_NONE,lanes,1,UnaryRepeatParams{1,1,8,8});
```
- 【一手】仓内出现的 `RoundMode` 只有三个：`CAST_RINT`（44 次）、`CAST_NONE`（31 次）、`CAST_FLOOR`（4 次）；
  **`CAST_ROUND` / `CAST_CEIL` / `CAST_TRUNC` / `CAST_ODD` 零命中**（全集不可断言，§B-9）。
- 【一手】**float→half 在这套代码里用 `CAST_NONE`**（不是 `CAST_RINT`）—— 说明 `CAST_NONE` 在 f32→f16 上是默认舍入。
- 【无】**`CAST_NONE` 的确切舍入语义**（RN/截断）仓内没有文字依据 ⇒ §B-10。
- 【坑】`Cast` 的第 4 参是**元素个数**，且 dst/src 的元素个数不必相等（half↔float 是 1:1，所以恒等）。

---

## §4 `Compare` 三兄弟（本次任务的重点）

### 4.1 三种形态与逐字证据

| 形态 | 签名（由调用点反推） | 一手证据 |
|---|---|---|
| `CompareScalar` | `CompareScalar(LocalTensor<uint8_t> dst, LocalTensor<T> src, T scalar, CMPMODE, uint32_t calCount)` —— **5 参** | 【radius-official】L152 |
| `Compares<T,U,isSetMask>` | `Compares(dst, src, scalar, CMPMODE, calCount/mask, repeatTimes, UnaryRepeatParams)` —— **7 参** | 【eigh-jnu】L780 |
| `Compare<T,U,isSetMask>` | `Compare(dst, src0, src1, CMPMODE, calCount/mask, repeatTimes, BinaryRepeatParams)` —— **7 参** | 【eigh-jnu】L800 |

```cpp
// 【一手-C】【radius-official】L152-153
CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
maskUint32 = maskUint8.ReinterpretCast<uint32_t>();
```
```cpp
// 【一手-B】【eigh-jnu】L780（标量比较，7 参模板式）
Compares<float,uint8_t,false>(activeMask, scratch, tolerance, CMPMODE::GT, len, 1, UnaryRepeatParams{1,1,8,8});
PipeBarrier<PIPE_V>();
// 【一手-B】【eigh-jnu】L800（张量比较）
Compare<float,uint8_t,false>(mask, one, rank, CMPMODE::LE, len, 1, BinaryRepeatParams{1,1,1,8,8,8});
PipeBarrier<PIPE_V>();
```
- 【一手】**dst 必须是 `uint8_t`（或 `int8_t`）**：三处独立证据 —— `LocalTensor<uint8_t> maskUint8;`（【radius-official】L239）、
  `pack[6*Stride()].template ReinterpretCast<uint8_t>()`（【eigh-jnu】L771）、模板第二参显式写 `uint8_t`（L780/L800）。
  【二手-va】L186 同结论（标注二手）。
- 【一手】**掩码是位压缩的**：`maskUint8.ReinterpretCast<uint32_t>()`（L153）之后再喂 `GatherMask` 的
  `src1Pattern`（L157）⇒ **一个 `uint32_t` 承载 32 个元素的比较结果**，不是 1 字节 1 个元素。
- 【一手】**`CMPMODE` 仓内只见到 `LT` / `LE` / `GT`**（全仓计数：`LE` 4 次、`GT` 2 次、`LT` 1 次；
  `CompareScalar` 用的是 `LT`，`Compares` 用的是 `GT`，`Compare` 用的是 `LE`）。
  **`EQ` / `NE` / `GE` 零命中** ⇒ 需要等于/不等时要自己用 `LT`+`GT` 或 `Select` 拼（§B-8）。
- 【一手】**`isSetMask=false` 的含义**（从用法反推）：第 5 参是 `calCount`（元素数）而不是位图，
  配合 `repeatTimes` 自动切 repeat（【eigh-jnu】L780 的 `len` + `1`、L782 先 `SetVectorMask<float>(lanes)`）。

### 4.2 ⚠️ `CompareScalar` 的 256 B 对齐（**最容易踩的一条**）

```cpp
// 【一手-C】【radius-official】L15 (常量定义) / L116 (使用)
constexpr int32_t ALIGN_NUM_64 = 64;   // CompareScalar function requires 256B alignment.
numBatchPointsAlignedX = (numBatchPointsX + ALIGN_NUM_64) / ALIGN_NUM_64 * ALIGN_NUM_64;
```
- 64 个 fp32 = **256 B**。官方 kernel **先把 `calCount` 补到 64 的倍数**才调 `CompareScalar`。
- **配套范式**：计算（`Adds/Mul/Add`）跑在 `AlignedX` 上（垃圾尾部照样算，不会越 UB），
  而**消费掩码时用精确的 `numBatchPointsX`**：L157 `GatherMask(..., maskUint32, true, numBatchPointsX, ...)`。**照抄这个分工。**
- 【无】**"必须 256 B 对齐"的官方原文**只在注释里，没有文档依据 ⇒ 若我们的 `calCount` 不是 64 的倍数，
  后果（编译错 / 静默错 / 越界写）**未知** ⇒ §B-3。

### 4.3 掩码缓冲该开多大？（**仓内无最小值证据**）

```cpp
// 【一手-C】【radius-official】L64
pipe.InitBuffer(maskBuf, bufferSizePoints / COORDINATE_DIM / sizeof(int32_t)); // 4KB
// 其中 bufferSizePoints = 32768（【radius-official-host】L74），numLocalPoints = 32768/2/4 = 4096（L76）
// ⇒ maskBuf = 4096 B，而元素数 = 4096 ⇒ 恰好 1 字节/元素
```
- 【一手】官方 kernel 按 **1 B/元素**开缓冲，而位压缩只需 **1 bit/元素** ⇒ **过量 8 倍**。
- 【一手-B】【eigh-jnu】L771 更狠：`pack[6*Stride()]`（一个 float 槽）当 uint8 掩码 ⇒ **4 B/元素**，过量 32 倍。
- **两份一手代码都在过量分配，没有一份按 `calCount/8` 精确开** ⇒ **最小尺寸仓内无证据**（§B-2）。
  **建议先照抄官方的 1 B/元素**（4096 元素 ⇒ 4 KB，成本可忽略）。

### 4.4 位序（LSB-first？）—— **只有间接证据**

- 【一手·间接】`GatherMask` 的用户自定义 pattern 用 `(1<<n)-1` 选出**前 n 个元素**：
  【pinv】`pinv_compact.h:266-267`
  `pattern.SetValue(0, (uint32_t(1) << n) - 1); for (uint32_t i = 1; i < 8; ++i) pattern.SetValue(i, 0);`
  （该 pattern 紧接着在 L271-272 喂给 `GatherMask`）。`bit 0` 对应第 0 个元素 ⇒ **LSB-first**。
- 【一手·间接】【pinv】`pinv_dsl_common.h:27`
  `pv_mask_init`：`uint64_t bits = n==64?~0:(1<<n)-1; d.SetValue(0,uint32_t(bits)); d.SetValue(1,uint32_t(bits>>32));`
  ⇒ **低 32 位对应前 32 个元素、高 32 位对应后 32 个**（同一个 64 元素 lane 的两半）。
- 【一手·间接】【pinv】`pinv_dsl_common.h:28` `pv_mask_clear`：`index = bit/32; d.SetValue(index, d.GetValue(index) & ~(1u<<(bit%32)))`
  ⇒ **字内位序 = `bit % 32`**（同一约定）。
- ⇒ **三条独立的间接证据都指向 LSB-first**；但**没有一条是 `Compare` 输出的直接读数** ⇒ §B-1 必须真机探针一次。

---

## §5 `Gather`（+ `GatherMask` / `Gatherb`）

### 5.1 签名与单位（**`srcOffsetLocal` 与 `srcBaseAddr` 都是字节**）

```cpp
// 【一手-B】【pinv】pinv_dsl_common.h:23
__aicore__ inline void pv_gather(LocalTensor<float> d, LocalTensor<float> a,
                                 LocalTensor<uint32_t> offsets, uint32_t base, int n){Gather(d,a,offsets,base,n);}
// ⇒ Gather(dst, src, srcOffsetLocal(uint32 张量), srcBaseAddr(uint32), count)
//   count = 元素个数（dst/src 同 dtype）；srcOffset 与 srcBaseAddr 的单位见下
```
**字节域证据（三条独立调用点，全部显式 ×4）**

```cpp
// 【一手-B】pinv_compact.h:177 + 183  —— 偏移表从严，基址也乘 sizeof(float)
for (uint32_t i = 0; i < k8; ++i) indices.SetValue(i, i < n ? i * stride * sizeof(float) : 0);
...
Gather(norms, matrix, indices, p * sizeof(float), n);
// 【一手-B】pinv_local.h:376
Gather(lowMatrix[row * stride], matrix, indices, (pivotRow[row] * stride + r8) * sizeof(float), n);
// 【一手-B】pinv_pipeline.h:57 / 176
Gather(v,a,indices,(p*pitch+p)*4,remaining);
Gather(prod,packets,packetIndices,column*4,rows);
```
- 若偏移是**元素域**，`i*stride*sizeof(float)` 就会把下标放大 4 倍而撞出 `src` 范围 ⇒ **只有字节域自洽**。
- 【一手-E】【self】L279-282 同结论（`Gather(v0, raw, i0, 0u, ...); Gather(v1, raw, i0, 4u, ...); // 第 1 分量：基址 +4 B`），
  但这是我们自己的代码，**只算一致、不算独立**。
- ⚠️ **【二手-va】L315 写的是"`srcOffset` = 元素偏移"** —— 与上三条一手证据**直接冲突**，
  且该文件自己 L571/L582 也承认 `srcBaseAddr` 的单位"没核实"。**以一手为准：字节。**
- 【一手】**`src` 的元素粒度是 8 个一组**：【pinv】`pinv_compact.h:577`
  `r8 = (t.rows+7)/8*8; k8 = (t.cols+7)/8*8;`（所有 Gather 的索引都建在 `k8/r8` 这套 8 对齐网格上）。
- 【无】**`src`/`dst` 必须 32 B 对齐的原文**（【二手-va】L315/L413 有，标二手）⇒ §B-5。

### 5.2 `GatherMask`（压缩：`Compare` 掩码 → 紧凑索引）

```cpp
// 【一手-C】【radius-official】L157 —— 6 参 + GatherMaskParams + selectCnt
GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1, 1, 0, 0}, selectCnt);
// 【一手-B】pinv_compact.h:271-272 —— 用户自定义 pattern（7 参）
GatherMask(packed, matrix[r8], pattern, false, 0, {1, uint8_t(n), uint16_t(stride/8), 0}, retained);
// 【一手-B】pinv_dsl_common.h:43 —— 内建 pattern 模式（第 3 参是 uint8_t 立即数）
uint64_t kept=0; GatherMask(d,a,uint8_t(7),true,rows,{1,uint8_t(rows),uint16_t(pitch/8),0},kept);
```
- `GatherMaskParams` 花括号 **4 个字段，顺序 = `{src0BlockStride, repeatTimes, src0RepeatStride, src1RepeatStride}`**
  【一手】由三处调用一致；【二手-va】L184 同结论。`src0RepeatStride` 用 `pitch/8`、`stride/8` ⇒ **32 B 块单位**。
- 第 5 参（`numBatchPointsX` / `0` / `rows`）是**元素域**的参与元素数（官方 L157 用精确值 `numBatchPointsX`）。
- 最后一参是 **`uint64_t &`（出参，被保留的元素个数）** —— 三处调用全部传左值变量，且**紧接着被当标量用**（L160 `if (selectCnt > ...)`）
  ⇒ 读它之前必须 `PipeBarrier<PIPE_ALL>()`（官方 L159/L163 就是这么写的）。
- 【一手】**`Compare` 的 `uint8` 掩码必须 `ReinterpretCast<uint32_t>()` 才能喂 `src1Pattern`**（L153）—— `Gather` 系列不做类型转换。

### 5.3 `Gatherb`

- **【无】仓内 0 命中。** `grep -r "\bGatherb\b"` 无结果。只有【二手-va】L218 提到"`Gatherb` ✅ `D900:0234`（ISASI）"（二手，且标了 ISASI ⇒ 保守不用）。⇒ §B-7。

---

## §6 归约：`ReduceSum` / `WholeReduceSum` / `BlockReduceSum`

### 6.1 「1024 个元素求和，哪个最省事」→ **`ReduceSum(dst, src, workLocal, calCount)`，dst 只有 1 个元素**

```cpp
// 【一手-B】【pinv】pinv_stable.h:52-57 —— 这是全套里最干净的一段，直接给出选型规则
__aicore__ inline float Dot(LocalTensor<float> a, LocalTensor<float> b) {
    Mul(prod, a, b, r8); PipeBarrier<PIPE_V>();
    if (r8 <= 64) WholeReduceSum(red, prod, r8, 1, 1, 1, 8);
    else ReduceSum(red, prod, tmp, r8);
    VS(); return red.GetValue(0);
}
```
```cpp
// 【一手-B】【eigh-xd】L252-256 —— 同一条规则的另一份写法
u32 len = n - c_first; PipeV(); Mul(ub_prod[c_first], x[c_first], y[c_first], len); PipeV();
(len <= 64u) ? (void)WholeReduceSum(ub_red, ub_prod[c_first], len, 1, 1, 1, 8)
             : (void)ReduceSum(ub_red, ub_prod[c_first], ub_tmp, len);
PipeAll(); return ub_red.GetValue(0);
```

| API | 形式 | dst 元素数 | 一手证据 |
|---|---|---|---|
| `ReduceSum(dst, src, workLocal, calCount)` | **4 参** | **1**（`dst.GetValue(0)` 即总和） | 【pinv】L20、`pinv_stable.h:55`、`pinv_compact.h:169`、`pinv_cube_residual.h:139`、`pinv_refinement.h:31`、`linalg_pinv.cpp:57` |
| `WholeReduceSum(dst, src, mask, repeatTimes, dstRepStride, srcBlkStride, srcRepStride)` | **7 参** | **`repeatTimes` 个**（每个 repeat 出一个） | 【pinv】`pinv_stable.h:54`、`pinv_refinement.h:7`、【eigh-jnu】L193 |
| `BlockReduceSum(dst, src, repeatTimes, mask, dstRepStride, srcBlkStride, srcRepStride)` | **7 参** | **`repeatTimes * 8`**（每个 repeat 出 8 个） | 【eigh-xd】L258-263 |

```cpp
// 【一手-B】【pinv】pinv_dsl_common.h:20 —— ReduceSum 的 workLocal 是第 3 参（张量，不是字节数）
__aicore__ inline void pv_reduce_sum(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> w, int n)
{ReduceSum(d,a,w,n);}
// 【一手-B】linalg_pinv.cpp:32-35 —— workLocal 的实际预留：tmp 占 32 个 float（128 B），red 也占 32 个
pipe.InitBuffer(mem,(2*count+pitch+3*PAD+64)*sizeof(float));
... tmp=all[off];off+=32;red=all[off];off+=32;
```
- **⇒ 1024 元素求和：`ReduceSum(red, src, tmp, 1024)`，然后 `VS(); float s = red.GetValue(0);`**
  `tmp` 至少要留出**几十个 float**（一手代码留 32 个 = 128 B；**确切最小值仓内无证据**）。
- 【坑】**`ReduceSum` 不需要 64 对齐**（一手的 `r8` 是 8 的倍数、不是 64 的倍数也在用，L55），
  但 `WholeReduceSum` 的 `mask` **必须 ≤64**（`r8 <= 64` 守卫是作者写的分界，两处独立一致）。

### 6.2 ⚠️ 参数顺序陷阱：`WholeReduceSum` 与 `BlockReduceSum` 的第 3/4 参**互换**

```cpp
// 【一手-B】【eigh-xd】L257-264 —— 注意第 3 参是 repeatTimes、第 4 参才是 mask
BlockReduceSum(sc, sc, i32(rows), 64, 1, 1, 8);            // repeat=rows，mask=64
u32 full8 = rows >> 3u, rem8 = rows & 7u;
if (full8 > 0u) { BlockReduceSum(dst, sc, i32(full8), 64, 1, 1, 8); }
if (rem8 > 0u)  { BlockReduceSum(dst[full8 << 3u], sc[full8 << 6u], 1, i32(rem8 << 3u), 1, 1, 8); }
```
- **`dst[full8 << 3u]` = `dst[repeatTimes*8]`** ⇒ dst 需 `repeatTimes*8` 个元素（**每 repeat 出 8 个**）。
- **`sc[full8 << 6u]` = `sc[repeatTimes*64]`** ⇒ 每个 repeat 吃 **64 个元素**（= 8 块 × 8 元素）。
- 对比 `WholeReduceSum(red, prod, r8, 1, 1, 1, 8)`（【pinv】`pinv_stable.h:54`）：**第 3 参是 mask**。
  ⇒ **两者位置相反，抄错就是非法 mask（>64）或错的 repeat 数。**
- `srcRepStride = 8` 在 fp32 下 = **8 个 32 B 块 = 64 个元素** ⇒ **`RepStride` 的单位是 32 B 块**。

### 6.3 `mask` 到底指什么（**一手-D 的文档原文**）

```text
// 【一手-D】refs/ascendc-ub/ub_README.md:74（原地换行，逐字）
本样例围绕bank冲突和地址重叠两个角度进行验证。所有场景的输入数据类型为`float`，数据长度为4096，
采用连续读写方式（`BlkStride = 1`，`RepStride = 8`，`mask = 64`），特殊配置在对应scenario中单独说明。
```
- `float` + `mask = 64` + `RepStride = 8` ⇒ **mask = 一次 repeat 参与的元素个数（fp32 上限 64），
  RepStride = 相邻 repeat 之间的间隔（单位 32 B 块，8 块 = 64 个 fp32）**。这条**同时钉死了两个单位**，是一手文档，最强。
- 【一手】`mask` 还有**位图第二形态**：`uint64_t mask[2] = {bits,0}; WholeReduceMax(d,a,mask,1,1,1,8);`（【pinv】`pinv_dsl_common.h:24-26`）
  ⇒ **同一位置既能收标量元素数、又能收 `uint64_t[2]` 位图**。仓库里两种都有，抄的时候别混。

---

## §7 同步：`PipeBarrier` 与 `SetFlag`/`WaitFlag`

### 7.1 `PipeBarrier` 的四个实测取值（全仓统计）

| 取值 | 出现次数 | 用途 |
|---|---|---|
| `PipeBarrier<PIPE_V>()` | **3503** | 相邻向量指令依赖（**纪律 0**，`AGENTS.md` §4.2） |
| `PipeBarrier<PIPE_ALL>()` | 198 | 向量↔标量、向量↔搬运之间（官方 radius 全程用它） |
| `PipeBarrier<PIPE_M>()` | 4 | cube |
| `PipeBarrier<PIPE_S>()` | 1 | 标量 |

- 【一手】**`Compare` 之后立刻 `PipeBarrier<PIPE_V>()`** 是【eigh-jnu】L780/L800 的固定写法（后面紧跟读写掩码的指令）。
- 【一手】**要读"出参标量"或写标量再读 UB 时用 `PIPE_ALL`**：【radius-official】L159-168 连续三次 `PipeBarrier<PIPE_ALL>()`
  夹住 `if (selectCnt > ...)` 与 `DataCopyPad`。

### 7.2 `SetFlag`/`WaitFlag` 的 `HardEvent` 全表（全仓实测名称 + 次数）

| `HardEvent::` | 次数 | 语义（由用法反推） |
|---|---|---|
| `V_S` | 975 | 向量算完 → 标量读（**读完 UB 再 `GetValue` 必用**） |
| `S_V` | 702 | 标量写（`SetValue`）→ 向量读 |
| `MTE2_V` | 564 | 搬运进 UB 完 → 向量读 |
| `V_MTE3` | 416 | 向量写完 → 搬出 GM |
| `S_MTE3` | 397 | 标量写 UB → 搬出 GM |
| `V_MTE2` | 386 | 向量读完 → 搬入覆盖（WAR） |
| `MTE2_S` | 344 | 搬入完 → 标量读 |
| `MTE3_V` | 296 | 搬出完 → 向量写（复用缓冲） |
| `MTE3_MTE2` | 200 | 搬出完 → 搬入 |
| `M_MTE1` / `MTE1_M` / `MTE1_MTE2` / `MTE2_MTE1` / `MTE2_MTE3` / `M_FIX` / `FIX_M` | 8–20 | cube 通路（本题不用） |
| `S_MTE2` | 6 | 标量写 → 搬入 |

```cpp
// 【一手-B】linalg_pinv.cpp:26-28 —— 两个一行封装的"万能同步"，建议直接抄
__aicore__ inline void VS(){SetFlag<HardEvent::V_S>(0);WaitFlag<HardEvent::V_S>(0);}
__aicore__ inline void SV(){SetFlag<HardEvent::S_V>(0);WaitFlag<HardEvent::S_V>(0);}
__aicore__ inline float Root(float value){red.SetValue(0,value);SV();Sqrt(red,red,1);VS();return red.GetValue(0);}
// 【一手-B】【eigh-xd】L33-47 —— 带 EVENT_ID 的规范写法
AscendC::SetFlag<AscendC::HardEvent::S_V>(EVENT_ID0);  AscendC::WaitFlag<AscendC::HardEvent::S_V>(EVENT_ID0);
AscendC::SetFlag<AscendC::HardEvent::V_S>(EVENT_ID0);  AscendC::WaitFlag<AscendC::HardEvent::V_S>(EVENT_ID0);
AscendC::SetFlag<AscendC::HardEvent::MTE2_S>(EVENT_ID0); AscendC::WaitFlag<AscendC::HardEvent::MTE2_S>(EVENT_ID0);
```
- 【一手】两种 id 写法都在用：**字面量 `0`**（最多）与 **`EVENT_ID0`**；【一手】**没有任何一处用运行时变量当模板实参**
  ⇒ **模板参数必须是编译期常量**（`SetFlag<HardEvent::V_S>(0)` 的第 1 参是模板、第 2 参是 id）。
- 【一手·反面教材】`pinv_cube_residual.h` 用了 `CrossCoreSetFlag<2, PIPE_FIX>(10)` / `CrossCoreWaitFlag<2>(10)`（跨核）——
  **本题单核向量不需要**，别抄。
- 【坑】**`both` 都写才有效**：全仓 `SetFlag` 与 `WaitFlag` 永远成对出现；`VS()`/`SV()` 就是"立刻等自己"的简化。

---

## §8 标量读写：`GetValue` / `SetValue`

```cpp
// 【一手-A】【celu】L229 / L234 —— GlobalTensor 也有 GetValue/SetValue
const float xValue = inputGMX.GetValue(0);
outputGMY.SetValue(0, yValue);
// 【一手-B】linalg_pinv.cpp:28 —— LocalTensor 的 SetValue/GetValue（中间必夹同步）
red.SetValue(0,value); SV(); ...; VS(); return red.GetValue(0);
// 【一手-C】【radius-official】L106-109 —— 从 int32 tensor 读回 int32
ptrXLeft = ptrXLocal.GetValue(batchIdx);
ptrYRight = ptrYLocal.GetValue(batchIdx + 1);
// 【一手-C】【radius-official】L142 —— 读 float 再取负
y1 = -1 * pointsYLocal.GetValue(pointIdx);
// 【一手-B】pinv_dsl_half_pipeline.h:24 —— half tensor 读出来要显式转 int32（⇒ 返回的是元素类型）
position=int32_t(d.ReinterpretCast<uint16_t>().GetValue(offset));
```
- 【一手】**返回/入参类型 = 张量的元素类型**（`T GetValue(idx)` / `void SetValue(idx, T)`），
  `half`/`uint8`/`int32`/`float` 各按自己的类型走，**不会隐式提升**（L24 的显式 cast 就是证据）。
- 【坑】**每读一次标量就是一次流水线同步**：【二手-va】L82 说 `SetValue` 有官方性能警告（二手）。
  【一手】**绝不要用 `SetValue` 循环造索引表**（`Gather` 的 `srcOffset` 表就是典型受害场景）：
  官方 kernel 用 `CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX);`（【radius-official】L156），
  【eigh-jnu】L775 用 `for(...) rank.SetValue(r, ...)` 但**只在 setup 阶段一次**（循环体里没有）。
- 【一手】**标量读 UB 之前必须 `VS()`**（`SetFlag/WaitFlag<HardEvent::V_S>`）或 `PipeBarrier<PIPE_ALL>()`；
  **标量写 UB 之后必须 `SV()`**。这一条在【pinv】里出现上百次，是硬规矩。

---

## §9 核数与内存

```cpp
// 【一手-C】【radius-official】L37 / L41-47
blockIdx = GetBlockIdx();
if (blockIdx < headCoreNum) { batchThisCore = batchPerCore; ... }
// 【一手-B】pinv_cube_residual.h:32-33（块内均分写法）
uint32_t extent = (total + GetBlockNum() - 1) / GetBlockNum();
uint32_t begin  = GetBlockIdx() * extent;
// 【一手-A】celu-tiling.cpp:569 —— host 侧必须带 platform_ascendc:: 前缀
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
```
- 【一手】**`GetCoreMemSize(CoreMemType::UB, size_t&)` 需要 `platform_ascendc::` 前缀**：
  全仓 `GetCoreMemSize` 共 **4 处**命中，**全部**写成 `platform_ascendc::CoreMemType::UB`
  （【celu-tiling】L569、`refs/others/code/op_host/linalg_pinv.cpp:35`、`ops/radius/template/op_host/radius.cpp:14`、
  以及 `refs/others/1_submission_1060506pinv/code/op_host/linalg_pinv.cpp:35`——最后一处与第二处**字节相同**，
  是同一份提交的重复副本 ⇒ **实际只有 3 个独立实现**），
  且**全仓没有任何 `using namespace platform_ascendc;`**（0 命中）⇒ **前缀不能省**。
- 【一手】kernel 侧 `GetBlockNum()`/`GetBlockIdx()` **不带 `AscendC::`**（仓内绝大多数），
  少数写 `AscendC::GetBlockNum()`；两者都在用 ⇒ 有 `using namespace AscendC;` 时写裸名即可。
- 【坑】`GetCoreMemSize` 拿到的 UB 大小是**该产品的上限**（910B4 常报 196352 B，见【pinv】`pinv_dsl_half_pipeline.h:45`），
  **必须给队列/双缓冲留余量**；`workspace_bytes` 我们已定死为 0（`AGENTS.md` §3），别用 workspace 兜底 UB 不足。

---

## §A 最小可编译形状骨架（RADIUS 味，只用上面 12 组 API）

> 目标：给"能不能编译成这个形状"一个**具体靶子**。**不保证最优、不保证真机正确**（§B 的坑全部没解）。
> 单位标注：`[B]` 字节 / `[EB]` 32 B DataBlock 数 / `[E]` 元素个数。

```cpp
#include "kernel_operator.h"
using namespace AscendC;

namespace {
constexpr uint32_t BLOCK_BYTES = 32;      // [B] 一个 DataBlock
constexpr uint32_t ALIGN_64    = 64;      // [E] fp32 下 = 256 B，Compare 的对齐单位（radius-official L15）
constexpr uint32_t TILE        = 512;     // [E] 本 tile 查询数，取 64 的倍数，省掉向上取整
constexpr uint32_t DIM         = 2;       // [E] 每点分量数（x,y）
constexpr float    FAR         = 3.0e38f; // 空槽哨兵（契约：未命中写 (-1,-1)，这里只演示形状）
}  // namespace

class KernelRadiusVec {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR out, GM_ADDR tiling,
                                TPipe* p, uint32_t nPointsX, uint32_t nPointsY)
    {
        pipe = p; nY = nPointsY;
        xGm.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(x), DIM * nPointsX);   // [E]
        yGm.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(y), DIM * nPointsY);   // [E]
        outGm.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t*>(out), nPointsY);  // [E]
        // InitBuffer 的第 2 个参数是「字节数」[B]（celu.h:89 / radius-official:58）
        pipe->InitBuffer(xBuf,  TILE * DIM * sizeof(half));    // [B] 本 tile 的 x（交错存放）
        pipe->InitBuffer(yBuf,  TILE * DIM * sizeof(half));    // [B] 本 tile 的 y
        pipe->InitBuffer(fBuf,  TILE * DIM * sizeof(float));   // [B] 升 fp32 后的交错缓冲
        pipe->InitBuffer(xcBuf, TILE * sizeof(float));         // [B] 解交错出来的 x 列
        pipe->InitBuffer(ycBuf, TILE * sizeof(float));         // [B] 解交错出来的 y 列
        pipe->InitBuffer(dBuf,  TILE * sizeof(float));         // [B] d2
        pipe->InitBuffer(iBuf,  TILE * sizeof(uint32_t));      // [B] Gather 的字节偏移表
        pipe->InitBuffer(maskBuf, TILE);                       // [B] 1 B/元素（照抄 radius-official 的过量分配）
        pipe->InitBuffer(oBuf,  TILE * sizeof(int32_t));       // [B] 输出暂存
    }

    __aicore__ inline void Process()
    {
        const uint32_t nblk = GetBlockNum();                       // [个]
        const uint32_t bid  = GetBlockIdx();                       // [个]
        const uint32_t per  = (nY + nblk - 1) / nblk;              // [E]
        const uint32_t beg  = bid * per;                           // [E]
        const uint32_t fin  = (beg + per < nY) ? beg + per : nY;   // [E]

        LocalTensor<uint32_t> idx = iBuf.Get<uint32_t>();
        for (uint32_t i = 0; i < TILE; ++i) { idx.SetValue(i, i * DIM * sizeof(float)); } // [B] 深坑：见 §8 末
        SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);   // 标量写完 → 向量读（= pinv 的 SV()）

        for (uint32_t t0 = beg; t0 < fin; t0 += TILE) {
            const uint32_t n   = (t0 + TILE < fin) ? TILE : (fin - t0); // [E] 有效查询数
            const uint32_t n64 = (n + ALIGN_64 - 1) / ALIGN_64 * ALIGN_64; // [E] 算到对齐

            // ① GM→UB：blockLen 是「字节」[B]，UB 侧 dstStride 是 [EB]；GM→UB 必须带 padParams
            LocalTensor<half> xl = xBuf.Get<half>();
            DataCopyExtParams cpIn{1, static_cast<uint32_t>(DIM * n * sizeof(half)), 0, 0, 0}; // [B]
            DataCopyPadExtParams<half> padIn{false, 0, 0, static_cast<half>(0)};
            DataCopyPad(xl, xGm[DIM * t0], cpIn, padIn);           // 起点 DIM*t0 元素，须 32 B 对齐
            DataCopyPad(yBuf.Get<half>(), yGm[DIM * t0], cpIn, padIn);
            PipeBarrier<PIPE_ALL>();

            // ② Cast：第 4 参是元素个数 [E]；half→float 用 CAST_NONE（pinv_dsl_half_pipeline.h:16）
            LocalTensor<float> f = fBuf.Get<float>();
            Cast(f, xl, RoundMode::CAST_NONE, DIM * n);            // [E]
            PipeBarrier<PIPE_V>();

            // ③ Gather 反交错：srcOffset/srcBaseAddr 都是字节 [B]（pinv_compact.h:177+183）
            LocalTensor<float> xc = xcBuf.Get<float>(), yc = ycBuf.Get<float>();
            Gather(xc, f, idx, 0u,                    n);           // 第 0 分量：基址 +0 B
            Gather(yc, f, idx, sizeof(float),         n);           // 第 1 分量：基址 +4 B
            PipeBarrier<PIPE_V>();

            // ④ d2 = (x-qx)^2 + (y-qy)^2：calCount 全用 n64（尾部垃圾无害，见 §3.1）
            LocalTensor<float> d = dBuf.Get<float>();
            Adds(d, xc, -qx, n64);                                 // [E] x - qx（qx 是本轮查询的标量）
            PipeBarrier<PIPE_V>();
            Mul(d, d, d, n64);                                     // [E]
            PipeBarrier<PIPE_V>();
            Adds(yc, yc, -qy, n64);                                // [E] y - qy
            PipeBarrier<PIPE_V>();
            Muls(yc, yc, 1.0f, n64);                               // [E] 占位：真实要 Mul 自身再 Add 回 d
            PipeBarrier<PIPE_V>();
            Add(d, d, yc, n64);                                    // [E]

            // ⑤ Compare：dst 必须是 uint8；calCount 必须 64 元素对齐（radius-official L152）
            LocalTensor<uint8_t> mk = maskBuf.Get<uint8_t>();
            CompareScalar(mk, d, r2, CMPMODE::LT, n64);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);   // 向量写完 → 标量读

            // ⑥ 掩码标量走查：位压缩，一个 uint32 装 32 个元素（⚠️ 位序未证，见 §B-1）
            LocalTensor<int32_t> o = oBuf.Get<int32_t>();
            Duplicate(o, -1, n64);                                 // [E] 先按契约填 (-1)
            LocalTensor<uint32_t> mw = mk.ReinterpretCast<uint32_t>();
            int32_t slot = 0;
            for (uint32_t i = 0; i < n; ++i) {
                const uint32_t word = mw.GetValue(i >> 5);
                if ((word >> (i & 31u)) & 1u) { o.SetValue(slot++, static_cast<int32_t>(i)); }
            }
            SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);   // 标量写完 → 向量/搬运读（= SV()）
            // ⑦ UB→GM：3 参，无 padParams；blockLen 字节 [B]（celu.h:122）
            DataCopyExtParams cpOut{1, static_cast<uint32_t>(n * sizeof(int32_t)), 0, 0, 0}; // [B]
            DataCopyPad(outGm[t0], o, cpOut);
            PipeBarrier<PIPE_ALL>();
        }
        // 本骨架每核只写自己的输出区间 ⇒ 不需要 SyncAll；真要跨核同步，只放最外层（AGENTS.md §4.3）
    }

private:
    TPipe* pipe = nullptr;
    uint32_t nY = 0;
    float qx = 0.0f, qy = 0.0f, r2 = 0.0f;
    TBuf<TPosition::VECCALC> xBuf, yBuf, fBuf, xcBuf, ycBuf, dBuf, iBuf, maskBuf, oBuf;
    GlobalTensor<half> xGm, yGm;
    GlobalTensor<int32_t> outGm;
};

extern "C" __global__ __aicore__ void radius_kernel(GM_ADDR x, GM_ADDR y, GM_ADDR out,
                                                    GM_ADDR tiling, GM_ADDR workspace) {
    GET_TILING_DATA(tilingData, tiling);   // radius-official L259-264 的入口形状
    TPipe pipe;
    KernelRadiusVec k;
    k.Init(x, y, out, tiling, &pipe, /*nPointsX*/0u, /*nPointsY*/0u);
    k.Process();
}
```

**骨架里刻意没做的四件事（真要落地必须补）**

0. **没用 `DataCopy`（count 形式）**：本骨架的每段拷贝起点都不保证 32 B 对齐 ⇒ 一律走 `DataCopyPad`。
   等你确认 `元素下标 * sizeof(T) % 32 == 0` 之后，才可按【celu】L554-561 的 `if (offset % blockElems == 0 ...)` 分流到 `DataCopy`（更快）。

1. `⑥` 的标量走查是 **O(n) 次 `GetValue` + `SetValue`**，性能极差；生产版应换成 `GatherMask` 压缩（§5.2）
   或"`Duplicate` + `Select` + `ReduceSum` 分块计数"。
2. `④` 的 `Muls(yc, yc, 1.0f, n64)` 是占位（真实是 `Mul(yc, yc, yc, n64)` 再 `Add`），**没有优化**。
3. 输出契约是 `int64` 且空槽写 `(-1,-1)`（`AGENTS.md` §6），骨架为省事用 `int32` 单列。

---

## §B 「仓内无法验证，必须真机探针」清单

> 每条给：**为什么本地看不到** → **最小探针** → **判据**。探针都写成"一个 tile、一次 Compare、一次写回"。

| # | 项 | 仓内证据 | 为什么不能本地验 | 最小探针 | 读什么 / 判据 |
|---|---|---|---|---|---|
| **B-1** | **`Compare` 掩码位序**（LSB-first？） | 只有间接（§4.4） | 没有编译器/模拟器，位序是硬件语义 | 512 元素，**只让元素 0 命中**（`Compare(x, 0.0f, CMPMODE::GT)` 且只有 `x[0]>0`），把 `mk.ReinterpretCast<uint32_t>()` 的 `GetValue(0)` 写回 GM | 读到 `1` ⇒ LSB-first ✓；读到 `0x80000000` ⇒ MSB-first（那整份掩码消费逻辑都要翻）；顺带再测元素 31→`0x80000000`、元素 32→第 2 字 `1` |
| **B-2** | **掩码缓冲最小尺寸**（`calCount/8` 够不够） | 只有过量分配（§4.3） | 少了会踩写坏邻接 UB，本地无对齐/越界检查 | 两次跑：①`maskBuf` 只开 `calCount/8`；②开 `calCount/8 + 32` 余量。其他全同 | ① 的输出与 ② 逐元素一致 ⇒ 精确尺寸可用；不一致 ⇒ 必须过量（官方 1 B/元素） |
| **B-3** | **`CompareScalar` 的 64 元素/256 B 对齐是硬约束吗** | 只有注释（§4.2） | 非对齐后果未知（编译错/静默/越界） | `calCount = 100`（非 64 倍数）跑一次，与 `calCount = 128` 的结果比对前 100 个掩码位 | 编译过且前 100 位正确 ⇒ 软约束；编译失败/错位 ⇒ 硬约束，必须补到 64 |
| **B-4** | **`Gather` 的 `srcOffset`/`srcBaseAddr` 单位** | 一手强指字节（§5.1），但**无官方原文** | 单位错 = 静默取错元素 | 8 个 float 的 `src`，`idx[i]=4*i`（字节）与 `idx[i]=i`（元素）各跑一次，`base=0` | 哪一路取到 `src[i]` ⇒ 那一路是正确单位；再测 `base = 4` 是否等价于"从第 2 个元素起" |
| **B-5** | **`Gather` 的 `src`/`dst` 对齐要求** | 【无】（只有二手） | 真机 507035 只在硬件上炸 | `src` 基址故意偏 4 B（`srcBuf.Get<float>()[1]`）跑一次 | RE/507035 ⇒ 必须 32 B 对齐；正常 ⇒ 只要求元素对齐 |
| **B-6** | **`BlockReduceSum` 的 dst 元素数 = `repeatTimes*8`** | 只有一处队伍代码（§6.2） | 越界写会脏 UB，本地无感 | `repeatTimes=2`，`dst` 开 16 个元素，填哨兵 `-1` 后跑 | `dst[0..15]` 全部被覆盖 ⇒ 16 个 ✓；只有 `dst[0]` 变 ⇒ 每 repeat 只出 1 个（认知要改） |
| **B-7** | **`Gatherb` 是否存在/可用** | 【无】0 命中 | 无法编译 | 只 `#include "kernel_operator.h"` 后声明 `Gatherb(d, a, idx, n)` 的探针核 | 编译过 ⇒ 存在（再查签名）；`no member` ⇒ 不可用，别规划这条路 |
| **B-8** | **`CMPMODE` 全集**（`EQ`/`NE`/`GE` 是否存在） | 只见 `LT/LE/GT` | 无法编译 | 探针核里写 `CMPMODE::EQ` 等各一次 | 编过 ⇒ 存在；报错 ⇒ 只能用 `LT/LE/GT` 组合（`a>=b` = `LE(b,a)`） |
| **B-9** | **`RoundMode` 全集** | 只见 `CAST_NONE/CAST_RINT/CAST_FLOOR` | 同上 | 探针核枚举 `CAST_ROUND/CAST_CEIL/CAST_TRUNC/CAST_ODD` | 编过的那几个可用；`CAST_NONE` 在 f32→f16 上等价于哪一个，用 `CAST_RINT` 对比 1/2048 附近的 half 边界值 |
| **B-10** | **`Cast` f32→f16 的 `CAST_NONE` 舍入** | 只有用法（§3.2） | half 边界的 tie 行为硬件定 | 取 `x = 1+2^-11`（恰在 half 的 tie 上）等 8 个边界值，`Cast` 后 `GetValue` 写回 | 与 `CAST_RINT`/`CAST_FLOOR` 三者比对，确定 tie 规则 |
| **B-11** | **旧代 `DataCopyPad` + `DataCopyParams` 的 stride 单位** | 仓内示例 stride 恒 0（§2.2） | 无原文 | 用**新代** `DataCopyExtParams` 写一份非零 stride 的 GM→UB，与旧代同参数各跑 | 两者输出一致 ⇒ 旧代 stride 也是字节；不一致 ⇒ 旧代是 32 B 块/别的（那就统一用新代） |
| **B-12** | **`GetValue` 的返回类型是否严格 = 元素类型** | 一手只有 `float/int32` 两例（§8） | `uint8_t` 掩码读出来会不会被提升成 `int32` | `LocalTensor<uint8_t>` 上 `GetValue`，与 `static_cast<int32_t>` 混用后写回 | 编译过且值正确 ⇒ 按元素类型；编译报歧义 ⇒ 必须显式 cast |
| **B-13** | **32 B 写粒度对 `Duplicate`/向量写尾部的污染** | `AGENTS.md` §4.1（真机规则） | 本地 hostsim **100% 全绿**（该文件明示） | `Duplicate(o, -1, n)` 且 `n = 5`，跑完读 `o[0..7]` | `o[5..7]` 也被写成 `-1` ⇒ 尾部会被整块覆盖 ⇒ 所有"算到对齐、用精确"的范式**必须贯彻** |
| **B-14** | **`Compare` → 标量读之间到底要哪道同步** | 一手有 `PipeBarrier<PIPE_V>`/`VS()`/`PIPE_ALL` 三种写法 | 少道同步在硬件上可能读到旧值 | 同一核里 Compare 后**不加任何同步**直接 `GetValue`，重复 1000 次 | 出现 1 次错值 ⇒ 必须同步（推荐 `PipeBarrier<PIPE_V>()` + `VS()`）；永久正确也不代表安全，仍按最保守写 |
| **B-15** | **`ReduceSum` 的 `workLocal` 最小字节数** | 一手留 32 个 float（§6.1） | 不足会踩写坏 | `workLocal` 从 1 个 float 起试到 32 个 | 找到不报错/不脏的最小值；在此之前**一律照抄 32 个 float = 128 B** |

---

## §C 给 lead 的摘要
1. 有一手证据、**可照抄形状**：`TBuf/TQue/InitBuffer/AllocTensor/EnQue/DeQue/FreeTensor`、`DataCopy` 三形态、`DataCopyPad` 两代双向重载、
   `Cast`、`Adds/Muls/Add/Sub/Mul/Duplicate`、`Compare/Compares/CompareScalar`、`Gather`/`GatherMask`、
   `ReduceSum/WholeReduceSum/BlockReduceSum`、`PipeBarrier`+`HardEvent`、`GetValue/SetValue`、`GetBlockNum/GetBlockIdx/GetCoreMemSize`。
2. **仓内零证据、必须真机探针**：掩码**位序**（仅间接）、掩码缓冲最小值、`Gatherb` 有无、`CMPMODE` 有无 `EQ/GE/NE`、
   `RoundMode` 全集、`Gather` 的 32 B 对齐、旧代 `DataCopyPad` 的 stride 单位、`ReduceSum` 的 `workLocal` 最小尺寸（§B 共 15 条，每条带判据）。
3. **最危险的单一坑：`blockLen`/`srcStride` 的单位随「调用」变、不随「结构体」变** —— `DataCopy(…,DataCopyParams)` 是 **32 B 块**
   （fp32 `/8`、fp16 `/16`，【pinv】L17 + `pinv_dsl_half_pipeline.h:15` 双证），而 `DataCopyPad(…,DataCopyParams)` 是 **字节**（【radius-official】L121）⇒
   同一个 `DataCopyParams{1,X,0,0}` 差 32 倍：要么撑爆 UB、要么静默只搬 1/32。
4. **次危险**：`Compare` 的 `calCount` 要补到 64 fp32（256 B），再"用精确元素数消费掩码"（【radius-official】L116/152/157）；
   `WholeReduceSum` 与 `BlockReduceSum` 的 mask/repeatTimes **位置互换**且 mask ≤64 ⇒ 1024 元素求和用 4 参 `ReduceSum`。
5. **正向结论**：`Gather` 的 `srcOffset` 与 `srcBaseAddr` **都是字节域**（一手 3 处 `*sizeof(float)`）；
   `docs/research/vector_api.md` §2.8 说的"元素偏移"是**二手且错的**，别按它写。
