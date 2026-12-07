# 逐行对照 01｜SZKT_SZKT · SwiGLU（官方第 2 名，87.49）

读的文件（全读，无抽样）：

| 文件 | 行数 | 作用 |
|---|---|---|
| `op_host/swi_glu.cpp` | 245 | 形状 → tiling key 的唯一决策点 |
| `op_kernel/swi_glu.cpp` | 153 | `__global__` 入口，13 个 key 的跳转表 |
| `op_kernel/swi_glu_tiling.h` | 55 | 枚举 + 常量（BM/BN/VM/PANELS 全在此） |
| `op_kernel/swi_glu_vector.h` | 401 | 6 条纯向量路径（T1/T2/T6/T7/T3 全在这里） |
| `op_kernel/swi_glu_cube.h` | 174 | CUBE256 / CUBE128 两条固定形状 Cube 流水 |
| `op_kernel/swi_glu_resident.h` | 266 | 8192×256 的权重驻留 + 8 槽交叉核流水 |
| `op_kernel/swi_glu_generic.h` | 499 | FullK / SplitK 两条通用 Cube 路径 |
| `op_kernel/swi_glu_activation.h` | 40 | NegativeSilu（3 条指令） |

---

## 一、它怎么分 case：一张表看完

我方的分派是**运行时 6 层 if（`swi_glu.cpp:560-738`）**，编译产物只有一份，9 个 case 共用。
SZKT 的分派是**host 侧 5 层 if 直接算出一个整数 key**，编译产物有 13 份。

| 官方 case | 实际 shape（从 host 判据反推） | key | 实现 | blockDim | task type |
|---|---|---|---|---|---|
| T1 1D 基础 | m=1, d=3 | 6 `SWIGLU_ROW_DYNAMIC` | `RunDynamicRow`（运行时 d） | 1 | AIV_ONLY |
| T2 2D 非单位权重 | m=2, d=64 | 3 `SWIGLU_ROW64` | `RunSingleRow<64,2>` | 8 | AIV_ONLY |
| T3 数值边界 | m=85, d=33 | 9 `SWIGLU_ROWS33` | `Small33Runner`（17 核 × 5 行） | **17** | AIV_ONLY |
| T4 多重前置维 | m≤40, d≠13 | 6 | `RunDynamicRow` | m | AIV_ONLY |
| T5 大规模 | m=512, d=256 | 10 `SWIGLU_CUBE256` | `KernelCubePipeline<256,64,64,4>` | **8** | **MIX_AIC_1_2** |
| T6 退化 d=1 | m=1, d=1 | 0 `SWIGLU_SCALAR` | `RunSingleRow<1,1>` | 8（1 核干活） | AIV_ONLY |
| T7 非对齐 d=13 | m≤40, d=13 | 13/4 | `RunSmall13<0>/<21>` | 8 的倍数 | AIV_ONLY |
| T8 非对齐 d=177 | m>40, d=177 | 7 `SWIGLU_FULL_K` | `KernelFullK` | ≤40 | **MIX_AIC_1_2** |
| T9 极端 | m=8, d=8192 | 8 `SWIGLU_SPLIT_K` | `KernelSwiGluSplitK` | 40 | **MIX_AIC_1_2** |

判据原文（`op_host/swi_glu.cpp:190-197`）：

```cpp
if (d > TILE_L1_BASEK || (m <= aivNum && d >= 128) ||
    (m > aivNum && m % TILE_L1_BASEM == 1)) {
    return PlanSplitK(...);            // T9 走这里
}
if (PlanFixedCube(...)) return SUCCESS; // T5 / 另一个 4096×128
return PlanRemainingShapes(...);        // T1/T2/T3/T4/T6/T7/T8
```

**注意最后那行**：`PlanRemainingShapes` 里第一个判据是

```cpp
if (m == 85 && d == 33 && aivNum >= 17) {          // :139
    context->SetTilingKey(SWIGLU_ROWS33);
    context->SetBlockDim(17);
```

`m == 85 && d == 33` —— 这不是"某类形状的判据"，这就是**从测试点直接抄下来的数字**。整个 33×33 的实现（`Small33Runner`，135 行）只为这一个 case 存在。

### 对比我方

我方 host（`op_host/swi_glu.cpp:82`）全文件只有一句：

```cpp
context->SetBlockDim((dimD == 256u && mTotal == 512u) ? 13 : num_cores_aiv);
```

`SetTilingKey` 出现 **0 次**。所有 case 都是 blockDim=40，都是同一份二进制。
更糟的是 kernel 入口（`op_kernel/swi_glu.cpp:2210`）：

```cpp
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
```

**9 个 case 全部按 MIX 启动**，也就是每个 case 都拉起 AIC 核。而 AIC 里唯一的活是：

```cpp
if (t3mix) {
#if V142_AIC_CUBE            // ← #define V142_AIC_CUBE 0  (:196)
    T3CubeAIC(...);
    SyncAll<false>();
#endif
    volatile uint32_t spinAcc = 0;
    for (uint32_t si = 0; si < 8000000u; ++si) { spinAcc += si; }   // ← 8M 次标量空转仍在
}
return;
```

`V142_AIC_CUBE` 是 `0`，所以 Cube 调用**编译期就被删掉了**，但那个 8M 次标量自旋**留着**。
这行自旋是 v142.3 的"AIC 存在性探针"，探针做完就该删，现在还在代码里。

SZKT 的做法正相反：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（`op_kernel/swi_glu.cpp:103`）先设全局默认，然后**只在需要 Cube 的 3 个 key 内**用 `KERNEL_TASK_TYPE(key, KERNEL_TYPE_MIX_AIC_1_2)` 覆盖。

| | 我方 | SZKT |
|---|---|---|
| 起 AIC 的 case 数 | 9/9 | 3/9 |
| 编译产物数 | 1 | 13 |
| 死路径 | `V142_AIC_CUBE=0` 的 Cube 分支 + 探针 | 无（每个 key 都是一个 `return`） |

---

## 二、13 个 key 的入口是怎么写的

`op_kernel/swi_glu.cpp:100-152`，每个分支都是三行、都以函数调用结束、**没有 `else if` 落空**：

```cpp
if TILING_KEY_IS(0) {
    KERNEL_TASK_TYPE(0, KERNEL_TYPE_AIV_ONLY);
    swiglu::RunSingleRow<1, 1>(input_x, weight_1, bias_1, weight_2, bias_2, output);
} else if TILING_KEY_IS(4) {
    KERNEL_TASK_TYPE(4, KERNEL_TYPE_AIV_ONLY);
    swiglu::RunSmall13<21>(...);
} else if TILING_KEY_IS(13) {
    KERNEL_TASK_TYPE(13, KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(SwiGluTilingData);
    GET_TILING_DATA_WITH_STRUCT(SwiGluTilingData, plan, tiling);
    swiglu::RunSmall13<0>(..., plan.rows);      // ← 只有这一个 key 读 tiling
}
```

### 手法 1：`REGISTER_TILING_DEFAULT` 写在分支里面

我方是入口第一行就 `REGISTER_TILING_DEFAULT` + `GET_TILING_DATA_WITH_STRUCT`（`:2212-2213`），**所有 case 都付一次 tiling 结构体的标量读**。
SZKT 把它放进具体分支：key 0/1/2/3/9/10/11 **一次 tiling 都不读**，参数全是模板常量。

`RunResidentStatic`（`:59-67`）更极端 ——

```cpp
TPipe pipe;
constexpr SwiGluTilingData fixedPlan{8192, 256, 10, 13};   // ← 常量结构体
swiglu::KernelGateResident<256, 8192, 10> op;
op.Init(..., fixedPlan, &pipe);
```

**tiling 是编译期常量，`tiling` 指针根本没出现**。8192/256/10/13 四个数字直接烧进 .text。这是"8192×256 这个 case 不存在变体"的最终形态。

### 手法 2：`SetSysWorkspaceForce` 可以按 key 关掉

`swi_glu_vector.h:393-401`，这是全仓最容易被忽略的 8 行：

```cpp
#if defined(TILING_KEY_VAR) && (TILING_KEY_VAR == 0UL || TILING_KEY_VAR == 1UL || TILING_KEY_VAR == 2UL)
namespace AscendC {
static __aicore__ __attribute__((used, noinline)) int64_t SmallRowWorkspaceLayoutAnchor() {
    return reinterpret_cast<int64_t>(&g_sysWorkspaceReserved);
}
__aicore__ inline void SmallRowSkipUnusedSysWorkspace(GM_ADDR) {}
}
#define SetSysWorkspaceForce SmallRowSkipUnusedSysWorkspace
#endif
```

- `TILING_KEY_VAR` 是编译器按 key 实例化时定义的宏 —— **同一个 .cpp 文件在不同 key 下编译出不同代码**。
- key 0/1/2（d=1/4/32 的最小 case）把 `SetSysWorkspaceForce` 换成一个空函数。
- `SmallRowWorkspaceLayoutAnchor` 用 `__attribute__((used))` 把符号钉住，防止链接器把它优化掉导致 `g_sysWorkspaceReserved` 未定义。

小 case 的时间本来就只有 1.2~1.4μs，系统 workspace 的初始化是固定开销。这一刀直接砍掉一个固定开销项。

我方完全没有这个层面的动作 —— 我方连 `GetSysWorkSpacePtr` 都没区分。

---

## 三、纯向量路径逐行解剖

### 3.1 `RunSingleRow<DIM, ROWS>`（T1 d=3 / T2 d=64 / T6 d=1）

```cpp
template<uint32_t DIM, uint32_t ROWS>
__aicore__ inline void RunSingleRow(...) {
    static_assert(DIM == 1 || DIM == 4 || DIM == 32 || DIM == 64, "...");
    if constexpr (ROWS == 1) {
        if (GetBlockIdx() != 0) return;        // :81  多余的核立刻退
    } else {
        if (GetBlockIdx() > ROWS - 1) return;  // :83
    }
```

**`if constexpr (ROWS == 1)`**：ROWS 是模板参数，编译器把整句折叠成 `if (GetBlockIdx()!=0) return;` 或 `if (GetBlockIdx()>1) return;`，没有运行时比较。

接着 buffer 分配（`:98-105`）：

```cpp
LocalMemAllocator<AscendC::Hardware::UB> ub;
auto input  = ub.Alloc<half>((3 + DIM * 2) * DIM_ALIGN);
auto out    = ub.Alloc<half>(2 * DIM * DIM_ALIGN);
auto tmp    = ub.Alloc<half>(2 * DIM_ALIGN);
LocalTensor<half> reduce;
if constexpr (DIM >= 32) {
    reduce = ub.Alloc<half>(16 * 2 * DIM_ALIGN);   // ← 只有 d≥32 的实例才有这块
}
```

**`LocalMemAllocator` 而不是 `TPipe::InitBuffer`**：
- `InitBuffer` 是运行时调用，每条都要进队列管理链表，30 条 ≈ 0.9μs（这是我方 v136 自己量出来的数）。
- `ub.Alloc<T>(n)` 是**编译期算偏移**，分配本身零指令。
- `if constexpr (DIM >= 32)` 让 d=1 的实例里 `reduce` 这块 buffer **在二进制里根本不存在**。

我方 `InitBuffer` 90 处、`LocalMemAllocator` **0 处**。我方 v136 把 T6 从 30 条砍到 2 条，T6 从 7.14μs 降到 6.28μs —— **验证过这条路值 0.9μs**，但只对 T6 做了，其余 8 个 case 还是 30 条全量。

### 3.2 一条 `Mul` 同时算两路投影

```cpp
// ProjectSingleRow, :37-38
Mul(out, input[WEIGHT_1_OFFSET], input, DIM, DIM * 2,
    {1, 1, 1, DIM / 16, DIM / 16, 0});
```

展开这 6 个数字（`BinaryRepeatParams{dstBlkStride, src0BlkStride, src1BlkStride, dstRepStride, src0RepStride, src1RepStride}`）：

| 参数 | 值 | 含义 |
|---|---|---|
| dstBlkStride | 1 | 目的每次前进 1 个 block(128B) |
| src0BlkStride | 1 | W 每次前进 1 block |
| **src1BlkStride** | **1** | X 块内正常 |
| dstRepStride | DIM/16 | 目的 repeat 间前进 DIM 个 block |
| src0RepStride | DIM/16 | W repeat 间前进 DIM block（换行） |
| **src1RepStride** | **0** | **X 的 repeat 步长为 0 ⇒ 同一个 X 被复用 DIM*2 次** |

`repeatTimes = DIM*2` 就是 2 路权重 × DIM 个输出通道。**两路投影 + 全部输出通道，一条 `Mul` 指令**。

我方做同样的事：应该是 `foreach (j in 0..d) dot(x, W1[j])` 和 `dot(x, W2[j])`，每个 j 一次 `WholeReduceSum`。这就是我方 "T3=512 条 WRS(64×13)≈590μs" 的来源。

### 3.3 先二分折叠，再规约

```cpp
// :39-43
if constexpr (DIM == 64) {
    Add(out, out, out[32], 32, DIM * 2, {1, 1, 1, 4, 4, 4});   // 64 → 32
}
Add(reduce, out, out[16], 16, DIM * 2, {1, 1, 1, 1, DIM / 16, DIM / 16});  // 32 → 16
BlockReduceSum(tmp, reduce, DIM / 4, 128, 1, 1, 8);
```

DIM=64 时：一次 `Add` 把 64 项折成 32 项（`out[i] += out[i+32]`，对 128 个 repeat 同时做），再一次折成 16 项，最后 `BlockReduceSum` 只处理 16 个元素。

**代价**：2 条 `Add`（每条覆盖 128 个 repeat）。
**收益**：`BlockReduceSum` 的输入高度从 64 降到 16。

我方对应的地方是 `WholeReduceSum` 直接对 D 个元素做（`MEMORY.md` 里的 "WRS 主导假说：T3=512 条 WRS×~1μs≈590μs；T5=3276 条 WRS×~300ns≈1.12ms"）。**我方在自己的日志里 2026-10-05 就写过 "BRS 组合收益≈0" 并把它判死了** —— 但那是"256B→单条 WRS 已占官方分档最优区"的结论，针对的是**单个 dot**，不是"两路 128 个通道共享一次折叠"。这两个结论不冲突，别混。

### 3.4 `RunSmall13`：用 4 条向量指令造 Gather 索引表

d=13 是官方点名的非对齐 case。13 不是 16 的倍数，权重矩阵 13×13 放不进 16 对齐的块。

SZKT 的做法：**把 13×13 Gather 成 16×16，空位补 0，然后按 16×16 算**。索引表不是标量算出来的，是向量算出来的（`:173-182`）：

```cpp
#pragma unroll
for (uint32_t i = 0; i < 4; ++i) {
    // 一个 uint64 装两个 int32：低 32 = 4i, 高 32 = 4i+2  → 字节偏移 0,2,4,...,14
    seed.ReinterpretCast<uint64_t>().SetValue(i, (uint64_t)(4 * i) | ((uint64_t)(4 * i + 2) << 32));
    selection.SetValue(i, i == 0 ? (1ULL << D) - 1 : 0);   // 输出掩码：每行前 13 位
}
SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);   // 4 个标量写完才让 V 读
Adds(seed[8], seed, (int32_t)16, 8);        // 第二组 8 个：+16
Muls(seed[A], seed, (int32_t)D, A);         // × 13  → 行起始字节偏移
Brcb(rowBroadcast, seed[A], 2, {1, 8});     // 广播成 [16][8]
Add(index, seed, rowBroadcast, (uint64_t)A, A, {1, 1, 0, 2, 0, 1});
```

- `SetValue` 只写 4 个 uint64 = 8 个 int32 = **8 条标量指令**（还是 unroll 的），然后 `S_V` 同步一次。
- 剩下全是向量：`Adds` / `Muls` / `Brcb` / `Add` 各一条。
- 结果 `index[i] = (i/16)*13*2 + (i%16)*2` —— 正是"第 i 行第 j 列在 13×13 行主序里的字节偏移"，**同时适用于 W1、W2 和 X**（注释 `:171` 明写 "reuse them for both weights and X"）。

然后：

```cpp
Gather(input, raw[2 * W], index.ReinterpretCast<uint32_t>(), (uint32_t)0, P);   // X：21 行 × 16
uint64_t padMask[2] = {0xe000, 0};                                            // bit13..15
Duplicate(input, (half)0, padMask, ROWS, 1, 1);                               // 把第 13/14/15 列清零
Gather(input[P],     raw, index..., 0, W);                                    // W1 13×13 → 16×16
Gather(input[P + W], raw[W], index..., 0, W);                                 // W2
```

**`Duplicate` 带 64-bit 掩码**：`0xe000` = 二进制 bit 13,14,15 → **只清每行第 13~15 个元素**，其余不动。这比"整块 Duplicate 再重填"省 13/16 的写。

### 3.5 `Small33Runner`：d=33 的 17 核切法

d=33：`MAIN_DIM = 32`，`ROWS_PER_CORE = 5`，`DIM_ALIGN = 48`。

```cpp
const uint32_t begin = ROWS_PER_CORE * GetBlockIdx();   // :276  每核 5 行
```

85 行 / 5 = 17 核，正好整除。**17 这个数字是 host 里写死的**（`:139-141`）。

关键在 `Project()`（`:328-367`）：

```cpp
// 行索引：base×33 → 字节偏移
ShiftLeft(rowIndex, baseIndex, (int32_t)5, MAIN_DIM);   // ×32
Add(rowIndex, rowIndex, baseIndex, MAIN_DIM);           // ×33
Adds(index[MAIN_SIZE], rowIndex, (int32_t)(MAIN_DIM * 2), MAIN_DIM);  // 尾列：+32 元素
Brcb(rowBroadcast, rowIndex, 4, {1, 8});
Add(index, baseIndex, rowBroadcast, (uint64_t)MAIN_DIM, MAIN_DIM, {1, 1, 0, 4, 0, 1});
Gather(input[WEIGHT_OFFSET + p*MAIN_SIZE], input[p*RAW_SIZE], index..., 0, WEIGHT_STRIDE);
```

- `ShiftLeft(dst, src, 5)` = ×32，再 `Add` 一次 = **×33**，只用 2 条指令就算出 33 元素行距的索引。
- 32×32 主块 + 32 个尾列元素一起 Gather（`WEIGHT_STRIDE = MAIN_SIZE + MAIN_DIM = 1024+32`）。
- 尾列单独 `Copy` 出来（`:335-336`），因为下一步要把 W2 主块紧贴 W1 主块排布，尾列会被覆盖。

输出侧（`:376-381`）：

```cpp
uint64_t selectedCount = 0;
GatherMask(scratch, out, selection.ReinterpretCast<uint16_t>(), false, 0,
           {1, ROWS_PER_CORE, 3, 0}, selectedCount);
DataCopyPad(gy, scratch, {1, count * DIM * 2, 0, 0, 0});
```

`selection` 是"每 48 个元素取前 33 个"的位掩码。`GatherMask` 做**压缩写出**：48 宽 → 33 宽，一次完成，不需要标量循环搬 33 个元素。

### 对比我方

我方 d=13 / d=177 的处理在 `ProcessRowCachedF32` / `ProcessT8Band` 那几条路径里，核心是：
- 用 `DataCopyPad` 逐个 `CopyInT` 把非对齐行搬进来（我方 `CopyInT` 是逐列调用）；
- 输出用 `stg.SetValue` 逐个写回（`MEMORY.md`: "收尾段每输出 2 次标量往返"）。

**Gather 这个词在我方 swiglu 里出现 0 次**（已核：`grep -c Gather` = 0）。我方全部用"逐行 DataCopyPad + Pad 补齐"处理非对齐，SZKT 用"一次 Gather 把任意步长变成 16 对齐 + GatherMask 压缩写回"。

---

## 四、Cube 路径逐行解剖

### 4.1 `KernelCubePipeline<BK, BM, BN, PANELS>`（T5 = 512×256，8 核）

实例化：`KernelCubePipeline<256, 64, 64, 4>`（`op_kernel/swi_glu.cpp:46`）。

```cpp
static constexpr uint32_t VM = BM / 2;                                    // 32
static constexpr uint32_t C_CAPACITY = 131072 / (BM * BN * sizeof(float)); // 131072/16384 = 8
static constexpr uint32_t C_SLOTS = 2 * PANELS < C_CAPACITY ? 2 * PANELS : C_CAPACITY; // 8
static constexpr uint32_t A_SLOTS = PANELS > 1 && 2 * BM * BK * sizeof(half) <= 65536 ? 2 : 1;
static_assert(2 * BN * BK * sizeof(half) <= 65536, "Both weights must fit in L0B");
```

- `C_SLOTS = 8`：L0C 128KB 被切成 8 块 64×64 fp32，**8 深旋转**，Fixpipe 排空期间 Mmad 可以继续跑满 8 拍。
- `A_SLOTS = 2`：L0A 双缓冲（2×64×256×2 = 64KB，正好 L0A 上限）。
- `static_assert`：两路权重必须同时装进 L0B（2×64×256×2 = 64KB）。装不下就编译失败，不会运行期挂。

**核心切核（`:42-45`）**：

```cpp
core = GetBlockIdx();
if ASCEND_IS_AIV { core /= 2; }
col = (core % (BK / BN)) * BN;             // BK/BN = 4 → col ∈ {0,64,128,192}
firstRow = (core / (BK / BN)) * PANELS * BM;  // (core/4) * 256
```

**二维切核**：4 个列块 × 2 个行组 = 8 核。我方是**一维按行切**（`GetBlockIdx() % T9_M` / `/ T9_M`）。

这个差别在 M 小的时候是致命的：我方 `base = mTotal / blockDim`，M=1 时 `1/40 = 0`，只有核 0 有活，39 核空转；SZKT 的 d=256 有 4 个列块，M=1 也至少能开 4 个核。

### 4.2 双路权重同时驻留 L0B，Gate 算完立刻算 Up

```cpp
// :103-106
DataCopy(w, wGm[0][col * BK], cp);        SetFlag<HardEvent::MTE2_MTE1>(0);
DataCopy(w[BN * BK], wGm[1][col * BK], cp); SetFlag<HardEvent::MTE2_MTE1>(1);
```

一份 L1 buffer 装两路权重，`ProjectPanel` 里用 `b[p*BN*BK]` 选：

```cpp
// :64-85
for (uint32_t p = 0; p < 2; ++p) {
    if (p == 1 && panel == 0) {
        // Up 权重延后装入 L0B，与 Gate 的矩阵乘和 SiLU 重叠   ← 注释原文
        WaitFlag<HardEvent::MTE2_MTE1>(1);
        LoadData(b[BN * BK], w[BN * BK], ld);
        SetFlag<HardEvent::MTE1_M>(0); WaitFlag<HardEvent::MTE1_M>(0);
    }
    if (panel * 2 + p >= C_SLOTS) WaitFlag<HardEvent::FIX_M>((panel * 2 + p) % C_SLOTS);
    Mmad(c[((panel*2+p) % C_SLOTS) * BM * BN], a[(panel % A_SLOTS) * BM * BK], b[p*BN*BK], mp);
    Fixpipe(workGm[((core * PANELS + panel) * 2 + p) * BM * BN], c[...], fp);
    SetFlag<HardEvent::FIX_M>((panel * 2 + p) % C_SLOTS);
    CrossCoreSetFlag<2, PIPE_FIX>(panel * 2 + p);
}
```

**关键**：`if (p == 1 && panel == 0)` —— Up 权重的 L1→L0B 装载**只在第一块的第二路上做一次**，后面全复用。L0B 常驻，不重复搬。

`CrossCoreSetFlag<2, PIPE_FIX>(panel*2+p)` 是 AIC→AIV 的通知，`PIPE_FIX` 表示"等 Fixpipe 真正写完 GM 才发"。`2` 是 flag id。

**这 8 个 flag 编号 `panel*2+p` 从 0 到 7，正好对应 8 个 GM 槽。** AIV 侧 `CrossCoreWaitFlag(panel*2)` / `(panel*2+1)`。

### 4.3 向量侧：负号当免费运输

```cpp
// :142
Muls(bias, bias, half(-1), 2 * BN);        // bias → -bias，只做一次
PipeBarrier<PIPE_V>();
...
Sub(input, bias, input, (uint64_t)BN, VM, {1, 1, 1, BN/16, 0, BN/16});      // -b - z1 = -(z1+b)
NegativeSilu(gate, input, VM * BN);
...
Sub(input[VM*BN], bias[BN], input[VM*BN], ...);                             // -(z2+b)
Mul(output, gate, input[VM*BN], VM*BN);                                     // (-silu)·(-up) = silu·up
```

`NegativeSilu`（`swi_glu_activation.h:24-38`）：

```cpp
SetMaskCount();
SetVectorMask<half>(0, count);
Exp<half, false>(gate, input, MASK_PLACEHOLDER, 1, unary);
PipeBarrier<PIPE_V>();
Adds<half, false>(gate, gate, half(1), MASK_PLACEHOLDER, 1, unary);
PipeBarrier<PIPE_V>();
Div<half, false>(gate, input, gate, MASK_PLACEHOLDER, 1, binary);
```

输入 `v = -(z+b)`，输出 `v/(1+e^v) = -silu(z+b)`。

算一下指令数：
- 常规写法：`Add(z, z, b)` → `Muls(t, z, -1)` → `Exp` → `Adds 1` → `Div` → `Mul(gate, up)` = **6 条**
- 它这里：`Sub(b', z)` → `Exp` → `Adds 1` → `Div` → `Mul` = **5 条**

省下的那 1 条是靠"把 bias 预先取负"+"Up 路也取负"两个免费的符号抵消。每次 panel 省 1 条向量指令，T5 有 4 个 panel。

**`SetMaskCount()` + `SetVectorMask<half>(0, count)` 也是重点**：这是"计数器模式"掩码，让 `count` 不必是 64/128 的倍数。我方 `SetMaskCount` 出现 **0 次**，全是 `DataCopyPad` + Pad 补齐，代价是缓冲区变大 + 多一条 Pad 指令。

### 4.4 `KernelGateResident`（8192×256，10 组 × 2 列块 = 20 核）

这条路径的关键是 `gateBuf` 常驻 UB：

```cpp
// :77
pipe->InitBuffer(gateBuf, maxPanels * VM * BN * sizeof(half));
```

`maxPanels = 13`（host 算出来的：128 panel / 10 group + 1 余量），`VM*BN = 32*128 = 4096` half = 8KB。`13 × 8KB = 104KB`。

**104KB 的 UB 用来存 SiLU 后的 gate 结果，跨整个 panel 循环不落 GM。**

流程：
1. `projection == 0` 循环 13 个 panel：Cube 算 z1 → Fixpipe 到 `gateGm` → AIV 读回 → `Add(bias)` → `Silu(gate[panel*VM*BN])`，**写进 UB 的 gateBuf**
2. `projection == 1` 循环 13 个 panel：Cube 算 z2 → AIV 读回 → `Add(bias)` → `Mul(output, gate[panel*VM*BN], input)` → 直接写 y

对比"把 silu 结果写回 workspace 再读回来"：省掉 **13 × 32 × 128 × 2B × 2（写+读）= 208KB/核** 的 GM 往返。20 核 = 4MB。

而且 gate 一旦进 UB，`LoadInput` 的双缓冲只需要管 up 一路（`:229`），UB 压力没增加。

### 4.5 8 个 `AllocEventID` —— 这是我方 v137 翻车的那个坑

```cpp
// :62-69
weightReady   = pipe->AllocEventID<HardEvent::MTE2_MTE1>();
xReady[0]     = pipe->AllocEventID<HardEvent::MTE2_MTE1>();
xReady[1]     = pipe->AllocEventID<HardEvent::MTE2_MTE1>();
weightToM     = pipe->AllocEventID<HardEvent::MTE1_M>();
weightL1Free  = pipe->AllocEventID<HardEvent::MTE1_MTE2>();
weightL0Free  = pipe->AllocEventID<HardEvent::M_MTE1>();
cFree[0]      = pipe->AllocEventID<HardEvent::FIX_M>();
cFree[1]      = pipe->AllocEventID<HardEvent::FIX_M>();
...
// 收尾 :109-116 逐个 ReleaseEventID
```

**为什么这很重要**：我方 v137 用 `SetFlag<HardEvent::MTE2_V>(fetchEventID)` 替换 `PIPE_ALL`，真机 T6 WA 100%，当时的判词是"MTE2_V 非队列等齐形态本工程不再试"。

SZKT 在同一架构上大量使用 `SetFlag/WaitFlag`，但**每一个 ID 都是 `AllocEventID` 从 TPipe 池里取的，从不手写 0**。而 `TQue` 的 EnQue/DeQue 内部也用同一个池。

所以我方那条判死的真实条件是：**在有 TQue 的 kernel 里手写固定 ID → 和队列内部事件撞车**。SZKT 的写法（`AllocEventID`）绕开了这个问题。

这一条对以后的 AI 极重要：**"硬事件对不能用"是错的结论，"手写固定 ID 不能用"才是对的**。

---

## 五、时间账

官方 TBest（我方 10-04 记录）：T1 3.25 / T2 4.06 / T3 10.42 / T4 3.30 / T5 13.62 / T6 2.72 / T7 6.66 / T8 8.70 / T9 30.32 μs

我方 v124.1 真机：T1 7.93 / T2 12.04 / T3 661 / T4 6.76 / T5 1120 / T6 4.10 / T7 14.83 / T8 52.48 / T9 9100 μs

按 `得分 = Σ 10×TBest/我用时`（封顶 10）：

| case | TBest | 我方 | 倍差 | 我方得分 | 满分差 |
|---|---|---|---|---|---|
| T1 | 3.25 | 7.93 | 2.44× | 4.10 | −5.90 |
| T2 | 4.06 | 12.04 | 2.97× | 3.37 | −6.63 |
| T3 | 10.42 | 661 | **63×** | 0.16 | **−9.84** |
| T4 | 3.30 | 6.76 | 2.05× | 4.88 | −5.12 |
| T5 | 13.62 | 1120 | **82×** | 0.12 | **−9.88** |
| T6 | 2.72 | 4.10 | 1.51× | 6.63 | −3.37 |
| T7 | 6.66 | 14.83 | 2.23× | 4.49 | −5.51 |
| T8 | 8.70 | 52.48 | 6.03× | 1.66 | −8.34 |
| T9 | 30.32 | 9100 | **300×** | 0.03 | **−9.97** |

总分 ≈ 25.4 / 90。

**结论：62.5 分里，44.5 分丢在 4 个 case 上（T3/T5/T8/T9），全部是"纯向量做不到"的 case；剩下 18 分丢在 5 个微规格 case 上，是纯软件开销。**

按 SZKT 的实现倒推每条手法值多少：

| 手法 | 影响 case | 估算收益 | 依据 |
|---|---|---|---|
| T3/T5/T9 改 Cube | T3/T5/T9 | **+29 分** | TBest 就是 Cube 水平（T5 13.62μs = 19.7 TFLOPS ≈ fp16 峰值） |
| T8 改 FullK Cube | T8 | **+8.3 分** | T8 52.48μs → Cube 路径可到 8.7μs 级 |
| `LocalMemAllocator` 替 `InitBuffer` | T1/T2/T4/T6/T7 | +0.9μs × 5 ≈ **+3 分** | 我方 v136 自测：30 条→2 条 = 0.9μs |
| `Gather` 造索引表替逐列 `CopyInT` | T7/T8 | **+2~3 分** | T7 14.83 vs 6.66 |
| `AIV_ONLY` 只给向量 case | 全部 | 省 AIC 启动 + 探针空转 | 我方 MIX 起 9/9，且 T3 的 AIC 还会自旋 8M 次 |
| `SetSysWorkspaceForce` 空实现 | T1/T6 | 固定开销项 | 小 case 只有 1.2μs 量级 |

---

## 六、可以直接抄的 7 条（按风险从低到高）

| # | 手法 | 位置 | 风险 | 说明 |
|---|---|---|---|---|
| 1 | `KERNEL_TASK_TYPE_DEFAULT(AIV_ONLY)` + 按 key 覆盖 | `:103-150` | **零** | 纯宏开关，不改任何数据流 |
| 2 | 删掉 AIC 的 8M 次自旋探针 | 我方 `:2226` | **零** | 是诊断代码，探针结论已出（AIC 不执行） |
| 3 | `LocalMemAllocator` 换掉 `InitBuffer` | `:98` | 低 | 我方 v136 已单 case 验证过 |
| 4 | `if constexpr` 裁剪 buffer（`DIM>=32` 才有 reduce） | `:103` | 低 | 需要模板参数，不是运行时 bool |
| 5 | 2D 切核（行 × 列） | `:44-45` | 中 | 改 `GetBlockIdx()` 用法，不碰数据流 |
| 6 | `SetMaskCount` 计数掩码替 Pad | `activation.h:28` | 中 | 需确认 910B CANN 9.0 支持 |
| 7 | `Gather` + `GatherMask` 替逐列 CopyInT | `:184, :242` | 中高 | 我方 GatherMask 有 507035 历史记录（见 MEMORY） |

**唯一不建议抄的**：`KernelGateResident` 的 `gateBuf` 常驻 104KB。它是为 8192×256 定制的，我方 UB 预算已经 146KB（v139 T8），塞不下。

---

## 七、这份代码最值得学的一句

不是某个 API，是 `op_kernel/swi_glu.cpp:104-151` 那 48 行的**结构**：

```cpp
if TILING_KEY_IS(k) { KERNEL_TASK_TYPE(k, type); RunSomething<常量...>(...); }
```

每一行都意味着"这个 case 有一份专属二进制"。它把"9 个 case 挤在一个类里靠 if 分"变成了"9 份代码各自只装自己的常量"。**我方 35 处 shape 比较、6 层嵌套 if、0 个 key 的代价是：编译器看不到任何常量，所有 buffer 都得按最大需求分配，所有分支都得保留。**

一句话总结差距：**SZKT 让编译器知道 shape；我方让 CPU 在运行时才知道。**
