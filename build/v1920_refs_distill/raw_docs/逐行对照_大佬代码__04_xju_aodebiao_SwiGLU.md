# 04 · xju_aodebiao · SwiGLU（1012 行，接口最干净的一份）逐行解读

> 读的文件（**全文**）：`op_kernel/swi_glu.cpp`(534) · `op_host/swi_glu.cpp`(404，读了路由段) ·
> `op_kernel/tiling_key_swi_glu.h`(33)
> 我方对照：`我的工程/swiglu_电力/.../op_kernel/swi_glu.cpp`

---

## 0. 一句话结论

**只有 2 个 tiling key，用官方的 `ASCENDC_TPL_*` 机制 + 一条 MAC 阈值就分完了 9 个 case。**
他的价值不在"极致优化"，而在**证明"少量 key + 好阈值"也能拿到不错的成绩**，
以及**用两次 FP16 往返精确复刻官方 golden 的舍入行为**。

---

## 1. 2 个 key 是怎么来的（官方机制的正确用法）

`op_kernel/tiling_key_swi_glu.h` 全文：

```cpp
ASCENDC_TPL_ARGS_DECL(SwiGlu,
    ASCENDC_TPL_DATATYPE_DECL(DT_INPUT_X, C_DT_FLOAT16),
    ASCENDC_TPL_KERNEL_TYPE_DECL(KERNEL_MODE, ASCENDC_TPL_AIV_ONLY, ASCENDC_TPL_MIX_AIC_1_1),
    ASCENDC_TPL_BOOL_DECL(USE_CUBE, 0, 1)
);
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(... SHARED_KERNEL_TYPE_SEL(KERNEL_MODE, ASCENDC_TPL_AIV_ONLY), BOOL_SEL(USE_CUBE, 0)),
    ASCENDC_TPL_ARGS_SEL(... SHARED_KERNEL_TYPE_SEL(KERNEL_MODE, ASCENDC_TPL_MIX_AIC_1_1), BOOL_SEL(USE_CUBE, 1))
);
```

host（`:317-319`）：

```cpp
uint32_t KERNEL_MODE = tiling->useCube ? ASCENDC_TPL_MIX_AIC_1_1 : ASCENDC_TPL_AIV_ONLY;
bool USE_CUBE = tiling->useCube != 0;
ASCENDC_TPL_SEL_PARAM(context, DT_INPUT_X, KERNEL_MODE, USE_CUBE);
```

kernel（`:507-534`）：

```cpp
template <typename DT_INPUT_X, uint64_t KERNEL_MODE, bool USE_CUBE>
__global__ __aicore__ void swi_glu(...) {
    if constexpr (USE_CUBE) { ...KernelSwiGluCube... }
    else {
        if ASCEND_IS_AIV {
            if (k > 0 && k <= 512 && weight1Transposed && weight2Transposed) { KernelSwiGluSmall ... }
            else { KernelSwiGlu<DT_INPUT_X> ... }
        }
    }
}
```

**两层**：`USE_CUBE` 编译期二分（官方 TPL），进了向量分支后**只留一个运行时判断**
（权重是否已转置 + k<=512），因为这两种 tiling 的差别不值得再开一个 key。

### 1.1 阈值：`cubeWorthIt`

`op_host/swi_glu.cpp:240-241`：

```cpp
const bool cubeWorthIt = (k >= 16U) && (k > 512U || m > 4U) &&
                         (static_cast<uint64_t>(m) * n >= (4096ULL + k - 1U) / k);
```

翻译：
- `k >= 16`：K 太小 Cube 的填充浪费（Cube 的 K 粒度是 16）。
- `k > 512 || m > 4`：**K 很大或 M 稍大才值得上 Cube**；m<=4 且 k<=512 的 GEMV 向量更快。
- `m*n >= ceil(4096/k)` ⇔ **`m*n*k >= 4096` MAC**：总乘加少于 4096 时，Cube 的启动（含 AIC/AIV 握手）
  比计算还贵。

★ **这是一个可以直接抄进 f(p) 公式的判别式**：`MAC < 4096 → 向量；否则 Cube`。
对照我方：没有任何 MAC 阈值，用 `d`/`m` 的硬编码分支（`t3Align_`、`t8Band_`、`t5Dense_`……）。

---

## 2. 精度：两次 FP16 往返，为了"和 golden 一模一样"

`op_kernel/swi_glu.cpp:46-58`：

```cpp
// 保持原实现的 FP16 舍入行为：a/b 先写回 half，再转回 float。
__aicore__ inline void RoundTripFp16(LocalTensor<float> a, LocalTensor<float> b,
                                     LocalTensor<half> h, uint32_t offset, uint32_t count) {
    Cast(h,         a,        CAST_NONE, count);
    Cast(h[offset], b,        CAST_NONE, count);
    PipeBarrier<PIPE_V>();
    Cast(a,         h,        CAST_NONE, count);
    Cast(b,         h[offset], CAST_NONE, count);
    PipeBarrier<PIPE_V>();
}
```

调用两处（`:330`、`:334`）：

```cpp
RoundTripFp16(a, b, h, 16U, count);      // ① matmul 结果先降到 fp16
Add(a, a, ba, count);  Add(b, b, bb, count);   // ② fp16 结果 + bias(fp32)
PipeBarrier<PIPE_V>();
RoundTripFp16(a, b, h, 16U, count);      // ③ bias 之后**再**降一次
SwiGluSiluMul(a, a, b, tmp, tmp, count);
```

**为什么值得 4 条 Cast + 2 条屏障**：题面的 golden 是
`silu(x@W1 + b1) * (x@W2 + b2)`，其中 `x@W1` 是 **fp16 输出**，`+b1` 也是 **fp16**。
如果全程 fp32 算，结果会和 golden 差 1~2 个 ulp，在 `rtol=1e-3` 的判定下通常没事，
但在**接近 0 的点或者累加抵消**处会翻车。他把每一步的舍入都复刻了，所以能过最严的点。

★ 这条路线的代价是 4 条 Cast，收益是"精度零风险"。
**我方策略相反**：全程 fp32 中间量，靠"精度富余"去过。两种都能过，
但**当题面 judge 用的是 fp16 golden 时，"复刻舍入"比"提高精度"更稳**——因为 fp32 反而更"不像" golden。

---

## 3. 溢出钳位：`Mins(-x, 80)`

`op_kernel/swi_glu.cpp:32-40`：

```cpp
Muls(tmp, x, -1.0f, count);
Mins(tmp, tmp, 80.0f, count);      // ← 关键一条
Exp(denom, tmp, count);
Adds(denom, denom, 1.0f, count);
Div(out, x, denom, count);
Mul(out, out, y, count);
```

`x` 是 fp32。若 `x = -100`，`-x = 100`，`exp(100) = 2.7e43` → **fp32 溢出成 inf**，
`x/(1+inf) = -0`（数学上对），但 **inf 参与除法在某些流水上会出 NaN**。
钳到 80：`exp(80)=5.5e34`，仍在 fp32 范围内，`x/(1+5.5e34) ≈ -1.8e-33` → Cast 到 fp16 就是 0，
与原意一致。**80 这个数是"fp32 能表示的最大 exp 指数"的安全边界（ln(3.4e38)=88.7，取 80 留余量）。**

★ 我方 `swi_glu.cpp` 用的是 `Mul(neg) + Exp + Adds + Div`，**没有钳位**。
如果 case 里有 |x|>88 的输入，就会出 inf/NaN。这是**潜在的 WA 隐患**，查一遍输入取值范围。

---

## 4. 小算子路径：DMA 带 stride 搬进 pitch 对齐的 UB

`op_kernel/swi_glu.cpp:244-281`：

```cpp
pitch_ = (t.k + 63) / 64 * 64;                       // ← 每行按 64 half(128B) 对齐
pipe_.InitBuffer(in_, 1, (33 * pitch_ + 32) * sizeof(half));
...
const uint32_t stride = (pitch_ - (t.k + 15U) / 16U * 16U) / 16U;   // ← 单位是 32B block
DataCopyExtParams wp{static_cast<uint16_t>(count), t_.k * 2, 0, stride, 0};
DataCopyPad(h[pitch_],      w1_[col * t_.k], wp, pad);   // 16 行 W1
DataCopyPad(h[17U*pitch_],  w2_[col * t_.k], wp, pad);   // 16 行 W2
```

**要点**：
1. `blockCount=count`（行数）、`blockLen=k*2`（每行字节）、**`dstStride=(pitch-align16(k))/16`**
   —— 一次 DMA 把 GM 里**紧凑排列的 16 行**搬成 UB 里**按 pitch 对齐的 16 行**。
   后面 `Mul(..., repeatStride=pitch/8)` 才能直接按固定 stride 跨行取。
2. `in_` 一个 buffer 装了 4 段：`x`（1 行）+`W1`（16 行）+`W2`（16 行）+bias（32 个）。**一次分配、四段复用**。
3. 然后 `Mul(wf1[chunk], wf1[chunk], xf[chunk], valid, count, {1,1,1,pitch/8,pitch/8,0})`
   —— `src1RepStride=0`，`x` 又是广播；`repeat=count`（≤16）一次算 16 列。
   与 qunzhongjia / ceprei **同一个手法，第三家独立收敛到它**。

★ 三家头部队伍（qunzhongjia、ceprei、xju）都用 `{..., 0}` 广播 + `WholeReduceSum` 多 repeat。
这已经不是"技巧"，是**GEMV 的标准解法**。

---

## 5. Cube 路径：官方 Matmul + GM 当交换区

`op_kernel/swi_glu.cpp:390-418`：

```cpp
c1_.SetGlobalBuffer((__gm__ H *)workspace);
c2_.SetGlobalBuffer((__gm__ H *)workspace + (uint64_t)t.m * t.n);   // ← 两块 GM 平面
...
mm.SetTensorA(x_[row * t_.k]);
mm.SetTensorB(w1_[col * t_.k], true);        // ← isTransposed=true，省一次转置
mm.SetSingleShape(rows, cols, t_.k);
mm.template IterateAll<true>(c1_[offset]);   // ← 同步 MMAD，直接写 GM
mm.End();
... 对 w2 再来一遍 ...
Epilogue(offset, col, rows, cols);           // ← 从 GM 读回来做 bias+SiLU
```

**他的取舍**：C 矩阵不进 UB，直接落 GM workspace，再由向量核搬回来。
- 代价：多 2 次 GM 往返（每次 `rows*TN*2B` ≈ 8KB）。
- 收益：**没有任何 AIC↔AIV 同步代码**。`IterateAll<true>` 是同步的，返回即数据就绪。
- 缓冲：`(2*TILE + 2*TN)*sizeof(H)`、`floatBuf_ = (3*TILE+2*TN)*4B` = 3×8KB+1KB ≈ 25KB，**UB 压力极小**。

对照 ceprei：他手写 `Nd2Nz/LoadData/Mmad/Fixpipe` 把 C 留在 CO1 → Fixpipe 直接降到 fp16，
**一次都不落 GM**。这是"极致"与"简单"的两端。xju 用 25KB UB 换零同步复杂度，
cepri 用 4 个 slot × 3 级流水换那一趟 GM 往返的时间。

★ 选哪端取决于 C 矩阵大小：`rows*TN*2B` 远小于 UB 时（xju 的 32×128×2=8KB），
落 GM 完全可接受；C 矩阵大（128×128×4B=64KB）时，落 GM 那一趟就变成主要开销。

---

## 6. 顺手记两个 DataCopyPad 的语义（我方文档里没有）

`op_kernel/swi_glu.cpp:462-467`（他自己写的注释）：

```cpp
// For UB -> GM, source stride uses 32-byte blocks. The payload length
// is rounded up to a block in UB while the GM payload stays byte-exact.
ocp.srcStride = (TN - alignedCols) / 16;
DataCopyPad(out_[offset], out, ocp);
```

- **UB→GM 时 `srcStride` 的单位是 32B block**，不是元素、不是字节。
- UB 里的数据长度会被**向上取整到 32B**，而 GM 侧按 `blockLen` **逐字节精确**写。
⇒ 所以 UB 侧必须按 32B 对齐预留，否则尾部会被读脏。

`op_kernel/swi_glu.cpp:426-429`（WAR 保护）：

```cpp
Duplicate(h, (H)0, 2*TILE + 2*TN);
event_t event = GetTPipePtr()->FetchEventID(HardEvent::V_MTE2);
SetFlag<HardEvent::V_MTE2>(event);
WaitFlag<HardEvent::V_MTE2>(event);      // ← 等 V 读完上一次的数据, MTE2 才能覆盖
```

**这就是 `PIPE_ALL` 的正确替代**：只需要 `V_MTE2` 一对，不需要全流水屏障。
注意他用 `FetchEventID` 从 TPipe 取 ID（不是硬编码 0），**因为这个 kernel 里有 TQue**——
这正好印证我方 v137 的教训："在有 TQue 的 kernel 里，`FetchEventID` 必须走 TPipe 池，不能硬编码"。

---

## 7. 他自己也没做好的地方（要看清）

`op_kernel/swi_glu.cpp:144-168`（`AccumulateTile`）：

```cpp
for (uint32_t i = 0; i < count; ++i) {
    for (uint32_t k = 0; k < k_; ++k) {
        const float xVal = static_cast<float>(inputXGm_.GetValue(xBase + k));       // ← GM 标量读
        const float w1 = static_cast<float>(weight1Gm_.GetValue(WeightIndex(k, col, weight1Transposed_)));
        const float w2 = static_cast<float>(weight2Gm_.GetValue(...));
        acc1 += xVal * w1;  acc2 += xVal * w2;
    }
```

**这是"把 GM 当内存用"的教科书反例**：`k_ * count * 3` 次 GM 标量读，且 `x` 在列循环里被重复读 `count` 次。
它只出现在**权重未转置的兜底路径**（`:522` 的 else 分支），正常 case 走 `KernelSwiGluSmall`。
⇒ **强队也有兜底垃圾路径**，差别是他们的正常路径根本不进去。

★ 这对我方的启示：判题只跑固定 case，**兜底路径写得再烂也不影响分**；
但如果**我的主路径就是别人的兜底路径**，那就是架构问题（见 `R9`）。

---

## 8. 与我方差距

| # | 差距 | 我方 | 他 |
|---|---|---|---|
| 1 | key 数量 | 0 | 2（官方 `ASCENDC_TPL_*`，AIV_ONLY / MIX_AIC_1_1） |
| 2 | 上不上 Cube | 硬编码 shape 分支 | `MAC>=4096 && (k>512 \|\| m>4) && k>=16` 一条公式 |
| 3 | 精度策略 | fp32 中间量，靠富余 | **两次 fp16 往返复刻 golden 舍入** |
| 4 | exp 溢出 | 无钳位 | `Mins(-x, 80)` |
| 5 | 切核 | 按行，m=1 用 1 核 | 按 (row, 16 列块)，`m*ceil(n/16)` 个 task |
| 6 | 兜底路径 | 是主路径 | 是兜底（正常 case 不进） |

**最该抄的一条**：`cubeWorthIt` 那个 MAC 阈值。它把"要不要 Cube"从信仰变成公式。
**最该学的一条**：精度不是"越高越好"，是"**和 golden 一致**"。
