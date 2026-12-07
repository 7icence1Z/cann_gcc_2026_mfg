> ⚠️ **2026-11-17 更正（k39 md5+diff 实证）**：本文档"名字带 _1/_2 的是同一份代码的多份副本"的判断**被证伪**——
> 44 文件 md5 全互不相同，`_impl_1 vs _impl_2` diff 差异 419-666 行（≈全文不同）。`_impl_N` 是互斥 TILING_KEY_VAR 编译分支
> （pipelined_cube_swi_glu.h:20-28 同名类两套签名），非副本。以 39 号文档 §1.0 为准。教训：同源判定必须 md5/diff 实证，不许凭文件名猜。

# 02 · qunzhongjia · SwiGLU（第 3 名 86.23 分）逐行解读

> 读的文件（全文）：`op_host/swi_glu.cpp`(295) · `op_kernel/kernel_swi_glu.h`(411) ·
> `op_kernel/swi_glu_dispatch_impl_1.h`(435) · `op_kernel/aligned_col_gemv.h`(426) ·
> `op_kernel/pipelined_cube_swi_glu_impl_1.h`(375) · `op_kernel/swi_glu_common.h`(439)
> 未逐行读（结构已核）：`packed_sub_block_gemv_impl_1.h` / `packed_multi_block_gemv_impl_1.h` /
> `double_buffered_pair_cube_impl_*.h` / `single_consumer_swi_glu.h` / `swi_glu_cube_impl.h` /
> `pair_cube_common.h` / `swi_glu_common_1.h` / `swi_glu_common_2.h`（名字带 `_1/_2` 的是**同一份代码的多份副本**，
> 因为每个 tiling key 独立编译，需要各自一份）
>
> 我方对照文件：`我的工程/swiglu_电力/.../op_kernel/swi_glu.cpp`（1425 有效行，0 个 tiling key）

---

## 0. 一句话结论

**他把「一个算子」拆成了 52 条编译期路径，每条路径是一个独立的类；host 用一张 9 行的精确 shape 表
把每个 case 钉到一条路径上；再用 `TILING_KEY_VAR` 预处理器宏让同一份源码在不同 key 下编译成不同的机器码。**
我方是 1 个类 + 6 层运行时 `if`，9 个 case 共用同一份机器码。

---

## 1. 分派机制：52 条 PATH + 9 行 shape 表（最核心的一招）

### 1.1 host 侧的 shape 表

`op_host/swi_glu.cpp:162-163`：

```cpp
constexpr VectorShape shapes[] = {{1U, 4U, 43U, 8U}, {2U, 64U, 44U, 8U},  {1U, 32U, 46U, 8U},
                                  {1U, 1U, 48U, 8U}, {21U, 13U, 49U, 8U}, {85U, 33U, 50U, 17U}};
for (const auto& shape : shapes) {
    if (m == shape.m && d == shape.d && cores >= shape.cores) {   // ← cores 不够就退回通用路径
        plan = {shape.route, shape.cores, 0};  return true;
    }
}
```

结构是 `{m, d, route, cores}`。六个向量 case → route 43/44/46/48/49/50，核数 **8,8,8,8,8,17**。
`cores >= shape.cores` 是防御：真机 AIV 数不足时自动降级，不会越界。

### 1.2 cube 的三个 case 单独一张表，且**逐 case 手算 workspace**

`op_host/swi_glu.cpp:175-186`：

```cpp
if (m == 512U && d == 256U && platform.GetCoreNumAic() >= 16U) {
    plan = {45U, 16U, platform.GetLibApiWorkSpaceSize() + 4ULL*16U*2ULL*48U*64U*sizeof(uint16_t)};
}
if (m == 4096U && d == 128U && ...) { plan = {47U, 16U, ... + 4ULL*16U*2ULL*64U*128U*...}; }
if (m == 8192U && d == 256U && ...) { plan = {51U, 20U, ... + 4ULL*20U*2ULL*128U*128U*...}; }
```

`4 * cores * 2 * tileM * N * 2B` 的组成：**4 个 slot × 核数 × 2（g/u 两份）× tile 大小**。
这就是他 cube 路径的 workspace 布局，host 侧一次算准，kernel 侧只按 `(core*4+slot)*2*Plane` 寻址。
★ **我方 workspace 是 0**——因为从不做跨核流水，也就没有这种"用 GM 当 AIC/AIV 交换区"的设计。

### 1.3 kernel 侧：`if constexpr (PATH >= 43)` 这种区间判断

`swi_glu_dispatch_impl_1.h:405-435`：

```cpp
if constexpr (PATH >= 43)      Route0(...);   // 9 个精确 shape
else if constexpr (PATH == 42) Route1(...);
else if constexpr (PATH >= 38) Route2(...);
...
else if constexpr (PATH == 0 || PATH == 4 || PATH == 5) Route10(...);  // 通用模板
else                           Route11(...);
```

**区间收缩**：先大后小，每个 `if constexpr` 都是编译期删除，最终只有一条 Route 进机器码。
52 条路径里通用兜底只有 1 条（`Route10` → `KernelSwiGlu<T, mode>`），其余 51 条全是专用。

---

## 2. `TILING_KEY_VAR`：比模板更狠的编译期裁剪

`aligned_col_gemv.h:21-22`、`:148`、`:186`、`:215`：

```cpp
#if (defined(TILING_KEY_VAR) && TILING_KEY_VAR == 11265UL) || \
    (defined(TILING_KEY_VAR) && TILING_KEY_VAR == 12033UL)
    ... RunStageff62cac3(...)          // 精简版：少一个 buffer，少一次 Cast
#elif (defined(TILING_KEY_VAR) && TILING_KEY_VAR == 12033UL)
    ... SetVectorMask<T>(0, 0xFFFFFFFFULL); ...
#else
    ... RunStage25bf2efe(...)          // 完整版
#endif
```

**机制**：AscendC 的每个 tiling key 会**独立编译一份 kernel**，编译时 `TILING_KEY_VAR` 被定义成该 key 的值。
于是 `#if` 是**预处理期**裁剪，比 `if constexpr` 还早，连类型检查和代码体积都省掉。

同一份 `aligned_col_gemv.h` 在不同 key 下长出**不同的类布局**：`RunStage` 名字不同、参数个数不同
（16 个 vs 20 个）、UB 基址不同（`fBase` 在 key=11265 时是 `+128`，key=12033 时是 `+64`）。
`:319-323`：

```cpp
#if TILING_KEY_VAR == 11265UL
    constexpr uint32_t fBase = 4U*wElems + 2U*maxK + 128U;
#elif TILING_KEY_VAR == 12033UL
    constexpr uint32_t fBase = 4U*wElems + 2U*maxK + 64U;   // ← 省 64 元素，刚好卡住 UB 预算
#else
    constexpr uint32_t fBase = 4U*wElems + 2U*xCap + 128U;
#endif
```

★ **三套 UB 偏移是手调的**，为了在 192KB 里多塞一个 slot。这不是"写三遍"，是"同一份源码被切三刀"。

> **可借鉴度：高，但有前置条件。** 需要平台在编译期定义 `TILING_KEY_VAR`。
> 判断方法：在 kernel 里写 `#ifdef TILING_KEY_VAR` + `#error probe`，能编过就说明没定义。
> 我方 `tiling_key_swi_glu.h` 是平台注入的，`code_DEAD_cube507035_勿用/` 里留有旧版，**说明这个文件存在但当前工程没用到**。

---

## 3. GEMV 引擎：一条 `MulAddDst` 顶 16 个点积

`aligned_col_gemv.h:100-112`（FixedD==64 分支，d=64 的 case）：

```cpp
DataCopy(hw1, gw1[col * d], 16U * FixedD);   // 一次搬 16 行 W ⇒ [16, 64]
DataCopy(hx,  gx[row * d],  FixedD);         // 搬 1 行 x ⇒ [64]
SetFlag<HardEvent::MTE2_V>(EVENT_ID0);
Duplicate<float>(pg, 0.0f, mask, 32U, 1, 8);  // 32 个 repeat 的累加器清零
WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);
MulAddDst<float, T, false>(pg, hx, hw1, mask, 32U,
                           BinaryRepeatParams{1, 1, 1, 8, 0, 4});
BlockReduceSum<float, false>(pu, pg, 32U, mask, 1, 1, 8);   // 32 行 → 32 个部分和
BlockReduceSum<float, false>(ag, pu, 4U,  mask, 1, 1, 8);   // 32 → 4
```

**逐参解读**：
- `MulAddDst(dst=pg, src0=hx, src1=hw1, repeat=32)`：dst += src0*src1，做 32 个 repeat。
- `BinaryRepeatParams{1,1,1, 8,0,4}` = `{dstBlkStride, src0BlkStride, src1BlkStride, dstRepStride, src0RepStride, src1RepStride}`。
  - `src0RepStride=0` ← **x 被广播到所有 32 个 repeat**，一次都不用重搬。
  - `src1RepStride=4` ← W 每行 64 个 half = 4 个 block（32B），正好连续。
  - `dstRepStride=8` ← 每行累加器间隔 8 个 block（256B）= 32 个 float，留了 padding 防止跨行踩。
- 结果：**16 个输出通道的 64 维点积，用 1 条指令 + 2 条 reduce 完成，0 次标量循环、0 次 `GetValue`**。

对照我方 `ProcessColTile`（`swi_glu.cpp:265-283`）：

```cpp
for (uint32_t j = 0; j < chunk; ++j) {          // ← 逐列循环
    DataCopyPad(w1, w1Gm_[wBase], ...);         // ← 每列搬 1 行 W（DMA 发起 16 次）
    Cast(wf, w1, ...);  Mul(prodG, xf, wf, dAlign);
    ReduceSum(accG[j], prodG, wf, dAlign);      // ← 每列 1 次 ReduceSum
}
```

我方是 **16 次搬 + 16 次 Cast + 16 次 Mul + 16 次 ReduceSum = 64 条指令**；
他 1 次搬 16 行 + 1 条 MulAddDst + 2 条 Reduce = **4 条指令**。指令数差 16 倍。

### 3.1 `DataCopy(hx, ...)` 搬两遍的用意

`aligned_col_gemv.h:374-375`：

```cpp
DataCopy(hx, gx[row * d], FixedD);
DataCopy(hx[32], gx[row * d], FixedD);   // ← 同样的数据再搬一遍到 +32 元素处
```

因为硬件 repeat 一次只处理 256B（32 float）。要让 32 个 repeat 都能读到 x，
要么用 `src0RepStride=0` 广播（他在 FixedD=64 分支就是这么做的），要么把 x 复制两份让地址线性增长。
**两个分支各用一种**：FixedD=64 用广播（省一次搬），FixedD=32 用复制两份（省一次 stride 计算）。
这种"同一件事写两种实现，按 shape 挑"的习惯贯穿全文件。

---

## 4. UB 布局：0 次 `InitBuffer`，全部手算 `constexpr` 地址

`aligned_col_gemv.h:194-213`（key=12033 分支的完整 UB 布局）：

```cpp
constexpr uint32_t maxK = FixedD;
constexpr uint32_t wElems = 16U * maxK;
constexpr uint32_t fBase = 4U * wElems + 2U * maxK + 64U;
constexpr uint32_t xBase = fBase + 16U * wElems;
LocalTensor<float> fx(TPosition::VECCALC, xBase, maxK);
constexpr uint32_t aBase = xBase + 4U * maxK;
LocalTensor<float> ag(TPosition::VECCALC, aBase + 0U,   32);
LocalTensor<float> au(TPosition::VECCALC, aBase + 64U,  16);
LocalTensor<float> sg(TPosition::VECCALC, aBase + 128U, 16);
LocalTensor<float> su(TPosition::VECCALC, aBase + 192U, 16);
constexpr uint32_t hBase = aBase + 256U;
LocalTensor<T> g  (TPosition::VECCALC, hBase + 0U,   32);
LocalTensor<T> u  (TPosition::VECCALC, hBase + 32U,  16);
...
LocalTensor<T> out(TPosition::VECOUT,  hBase + 128U, 16);
```

**要点**：
1. 全程没有 `TPipe::InitBuffer`，`LocalTensor<T>(position, elementOffset, count)` 直接落址。
2. **偏移都是元素数不是字节数**，`aBase+64` / `aBase+128` / `aBase+192` 是按 64 元素（256B）对齐切的。
3. `TPosition::VECIN` 给 MTE2 写的、`VECCALC` 给向量写的、`VECOUT` 给 MTE3 读的——
   **position 是给同步器看的**，不是随便标。
4. `LocalTensor<float>` 叠在 `LocalTensor<T>` 的同一片区域上（`hw1` 在 `0`，`fw1` 在 `fBase` 之后不重叠，
   但 `prodG` 与 `wf` 在别处是复用的）——**同一块 UB 在不同时刻扮演不同角色**，靠人脑记账。

对照我方：`InitBuffer` 90 处，其中大量 `? 真尺寸 : 32` 的占位分配（`swi_glu.cpp` Init 段）。
`InitBuffer` 的代价我方自己量过：v136 把 T6 的 InitBuffer 从 30 条减到 2 条，T6 从 7.14μs → 6.28μs。
**他把这个收益给了全部 9 个 case。**

---

## 5. Mask 的三种用法（我方一处都没用）

`swi_glu_common.h:143-165`（`GateNormal`）：

```cpp
template <typename T, uint32_t Count>
__aicore__ inline void GateNormal(...)
{
    static_assert(Count <= 128U);
    constexpr uint64_t lo = Count >= 64U ? ~0ULL : ((1ULL << Count) - 1ULL);
    constexpr uint64_t hi = Count <= 64U ? 0ULL : ((1ULL << (Count - 64U)) - 1ULL);
    SetVectorMask<T, MaskMode::NORMAL>(hi, lo);
    Muls<T, false>(sig, g, static_cast<T>(-1), 0, 1, ur);
    ...
}
```

**mask 是用 `constexpr` 移位算出来的编译期常量**，`static_assert(Count <= 128)` 兜底。
128 位的 mask 拆成 `hi/lo` 两个 uint64。这样 `Count` 不是 128 时也不用 `if`。

`:117-141`（`GateCounter`）用另一种：

```cpp
SetMaskCount();
SetVectorMask<T, MaskMode::COUNTER>(0, count);   // 运行期 count，按元素数计
Muls<T,false>(sig, g, -1, mask=0, 1, ur);
PipeBarrier<PIPE_V>();
...
SetMaskNorm();
ResetMask();
```

**MaskCount 模式**：mask 传 `0` 表示"用 SetVectorMask 设的 counter"，元素级精确控制，
不用把 `count` 凑成 8 的倍数。
★ 我方 `swi_glu.cpp` 的 `SetMaskCount` 计数 = **0**——所有向量操作都靠"数据补齐到 16 的倍数"。

第三种（`:177-191`）：

```cpp
template <typename T, uint32_t Count, bool SetMask = true>
__aicore__ inline void FastGate(...)
{
    if constexpr (SetMask) { SetVectorMask<T, MaskMode::NORMAL>(hi, lo); }
    Muls(...); Exp(...); Adds(...);
#if TILING_KEY_VAR == 11265UL || TILING_KEY_VAR == 12033UL
    Div(sig, ones, sig, ...);  Mul(out, g, sig, ...);  Mul(out, out, u, ...);   // 3 条
#else
    Div(sig, g, sig, ...);     Mul(out, sig, u, ...);                            // 2 条
#endif
}
```

`SetMask=false` 是给"连续调两次、mask 没变"的场景省一条指令。
`#if` 里那两个分支是**两种等价写法**：`g/(1+e^-g) * u` 对 `g*(1/(1+e^-g)) * u`。
前者省一条 `Mul`，后者用 `ones` 做除法避免 `g` 被覆盖（因为 `g` 后面还要用）。

---

## 6. Cube 路径：靠 `constexpr` 递归展开 + 4 槽 workspace 流水

`pipelined_cube_swi_glu_impl_1.h:172-198`（key=11265 的 `Step`）：

```cpp
template <uint32_t I, uint32_t CurIter>
__aicore__ inline void Step()
{
    constexpr uint32_t Slot = I % 4U;
    const uint64_t row = (core_ / TN + I * (Cores / TN)) * TM;
    const uint64_t off = (core_ * 4U + Slot) * 2U * Plane;
    if ASCEND_IS_AIC {
        if constexpr (!FastAiv && I >= 4U) { WaitConsumed<Slot>(); }
        if constexpr (I + 1U < CurIter) { piped_.template Prefetch<I+1>(x_[(row + (Cores/TN)*TM) * D]); }
        piped_.template Compute<I>(slots_[off]);
        SharedReadyecfb6a7c<Slot>();
    }
    if ASCEND_IS_AIV {
        if constexpr (!FastAiv) { SharedWaitReadyfe305ae3<Slot>(); }
        Epilogue<I, CurIter>(off, row);
    }
    if constexpr (I + 1U < CurIter) { Step<I + 1U, CurIter>(); }   // ← 编译期递归，展开成无循环直线代码
}
```

**四个要点**：
1. **`I` 是模板参数**，`Step<0,Iter>` → `Step<1,Iter>` → ... 编译期展开，**没有 for 循环**，
   所以 `Slot = I%4`、`row` 的偏移全都变成编译期常量，地址计算零开销。
2. **`WaitConsumed<Slot>` 只在 `I >= 4` 时出现**（`:180`）——前 3 拍不需要等消费者，
   天然形成"灌满 4 槽再节流"的软件流水。
3. **AIC 先 `Prefetch` 下一块再 `Compute` 本块**——把 MTE2 藏在 MMAD 后面。
4. **`if ASCEND_IS_AIV { core_ /= 2U }`**（`:28-30`）：`KERNEL_TYPE_MIX_AIC_1_2` 下 AIV 看到的 blockIdx 是 AIC 的两倍，
   除以 2 才能对到同一个 AIC 的 workspace 区。**这一步漏了就会读到别人的数据。**

`:200-236`（key=12033）更极端——注释直接写 `static_assert(Iterations == 4U, "One-ahead schedule covers four tiles")`，
把 4 拍手工展开成"Prefetch(I+2) / Compute(I+1) / Store(I)"三条并行轨，**三缓冲深度刚好压满**。

### 6.1 Epilogue 的 `WaitFlag` 位置是精确设计

`:270-292`：

```cpp
SetFlag<HardEvent::V_MTE3>(vEv);        // ① 先标记"本槽向量算完"
if constexpr (I + 1U < CurIter) {
    ... DataCopy(input[nextSlot*2*Cap], slots_[nextOff + begin*2*N], 2U*Cap);  // ② 抢在算完前搬下一块
    SetFlag<HardEvent::MTE2_V>(nextEv);
}
WaitFlag<HardEvent::V_MTE3>(vEv);       // ③ 真正等自己算完
SharedPrimitive9cb48942a1<...>(y_, col_, begin, out, row);   // ④ 存出
```

`SetFlag` 与 `WaitFlag` **故意分开**，中间插一段 MTE2 搬运。
这与我方历史上"用 `SetFlag/WaitFlag` 替代 `PIPE_ALL` 导致 T6 WA 100%"是同一类手法——
差别在于：**他是 `V_MTE3` 单向事件，且在没有 TQue 的 kernel 里**；我方当时是有 TQue 的 kernel 混用事件池。

---

## 7. 输出：Fixpipe 直接做 fp32→fp16，不花一分钱 Cast

`swi_glu_common.h:315-327`：

```cpp
WaitFlag<HardEvent::M_FIX>(cSlot);
FixpipeParamsV220 fix;
fix.nSize = 2U * N;          // ← 2N：g 和 u 一起搬
fix.mSize = CurTM;
fix.srcStride = CurTM;
fix.dstStride = 2U * N;
fix.quantPre = QuantMode_t::F322F16;    // ★ fp32 → fp16 在 Fixpipe 里完成
Fixpipe<T, float, CFG_ROW_MAJOR>(dst, c, fix);
```

**`quantPre = F322F16` 是白送的降精度**：MMAD 出 fp32 的 CO1，Fixpipe 直接写 fp16 到 UB/L1，
省掉一条 `Cast` 指令和一次完整读写。我方 Cube 路径是 `Mmad` 之后单独 `Cast`。

**`nSize = 2*N` + `dstStride = 2*N`**：把 g 和 u 两个矩阵当成一个 `[TM, 2N]` 的宽矩阵搬，
因为 `SharedPrimitiveb68d84b691`（`:281-293`）就是连续两次 `Mmad` 写进 `c0[0]` 和 `c0[+TM*N/2]`——
**布局从一开始就是 [g|u] 交错的**，后面 epilogue 才能一次 `Muls/Exp/Div/Mul` 处理两半。

对照我方：`swi_glu.cpp` 中 `Mmad` 调用点有，但 `Fixpipe` 计数 = 0，`unitFlag` 未设。

---

## 8. 编译期容量校验（我方没有）

`swi_glu_common.h:264-276`：

```cpp
template <typename T, uint32_t TM, uint32_t D, uint32_t N, uint32_t Iterations> struct PairCubeShape {
    static constexpr uint32_t A = TM * D;
    static constexpr uint32_t B = 2U * N * D;
    static constexpr bool SplitL0B = (B * sizeof(T) > 64U * 1024U);
    static constexpr bool DoubleA2 = (2U * A * sizeof(T) <= 64U * 1024U);
    static constexpr bool DoubleC  = (4U * TM * N * sizeof(float) <= 128U * 1024U);
    static constexpr uint32_t L1Slots = SplitL0B ? 2U : Iterations;
    static_assert((L1Slots * A + B) * sizeof(T) <= 512U * 1024U, "L1 capacity");
    static_assert(A * sizeof(T) <= 64U*1024U && (SplitL0B ? N*D*sizeof(T) <= 64U*1024U
                                                        : B*sizeof(T) <= 64U*1024U), "L0A/B capacity");
};
```

**把 L1(512KB) / L0A / L0B(64KB) / L0C(128KB) 的容量检查全部搬到编译期**，
超了直接编不过，而不是上机挂死。`SplitL0B` / `DoubleA2` / `DoubleC` 三个 bool 还是**后续代码的开关**。

★ 这条对我方价值最高：我方 UB 预算靠人算 + 运行期 `? 真尺寸 : 32` 占位，
错了就是 `507035`（UB 超限）挂死，查起来极费时间。**改成 `static_assert` 就变成编译错误。**

---

## 9. 其它可抄的小招

| 招 | 位置 | 说明 |
|---|---|---|
| `DataCachePreload` | `swi_glu_common.h:28` | 显式预取提示，不占搬运通道 |
| `SetMMRowMajor` + `CFG_ROW_MAJOR` | `:326` | 行主序 MMAD，省转置 |
| `SetAtomicNone()` | `aligned_col_gemv.h:144` | 关掉 atomic 累加，避免多余的 RMW |
| `PairReduceSum` 折半 | `aligned_col_gemv.h:128-129` | 二段归约：`BlockReduceSum` → `PairReduceSum×2`，比一条 `ReduceSum` 快 |
| `Reserved` 字段当 route 号 | host `:60-64` | `reserved0` 复用：1=列切核，2=列切核+多核，省一个结构体字段 |
| `ScalePlan` 成本模型 | host `:30-33,44` | `UB = 20*dAlign + 24*tileN + 8KB`，host 一次算出 tileN |
| 名字带 `_1/_2` 的复本 | 目录 | 每 key 独立编译需要各自一份，**别当成冗余代码删掉** |

`kFixedFactor=20` / `kPerColBytes=24` 这两个常数值得记：
**UB 预算 = 20×dAlign（固定：x/w/acc/临时）+ 24×tileN（每多一个输出列）+ 8KB（保留）**。
我方 UB 预算从来没有这种"每列成本"模型，都是拍一个 chunk 大小试。

---

## 10. 与我方的差距清单（按可借鉴度排序）

| # | 差距 | 我方 | 他 | 影响 |
|---|---|---|---|---|
| 1 | **切核维度** | `blockDim = min(coreNum, m)`，m=1 时 **1 核干活 39 核空转** | 6 个向量 case 用 8/8/8/8/8/17 核，按 **16 列**切 | T2(2,64) 12.04μs vs 1.82μs，差 6.6 倍的主因 |
| 2 | **路径数** | 1 个类 + 6 层运行时 if，0 个 tiling key | 52 条 PATH，9 个 case 各一条 | 每条路径代码体积、分支、buffer 数全定制 |
| 3 | **GEMV 引擎** | 逐列 `for` + 每列 `ReduceSum` | `MulAddDst` 广播 x + `BlockReduceSum` 二段归约 | 指令数 64 → 4 |
| 4 | **UB 分配** | `InitBuffer` 90 处，占位 32B | 0 处，`constexpr` 手算偏移 | T6 实测 7.14→6.28μs |
| 5 | **容量校验** | 运行期超限 → `507035` 挂死 | `static_assert` L1/L0 容量 | 把最贵的调试变成编译错误 |
| 6 | **输出降精度** | `Mmad` 后单独 `Cast` | `Fixpipe quantPre=F322F16` | 白省一条指令 + 一次读写 |
| 7 | **mask** | 全靠数据补齐到 16 的倍数 | `SetMaskCount`/`NORMAL` + `constexpr` 算 mask | 小 case 少搬 padding |
| 8 | **编译期展开** | 运行期 for | `Step<I>` 模板递归，无循环 | 地址计算全常量 |
| 9 | **AIV/AIC 映射** | 无 cube 混合 | `core_ /= 2U` 显式映射 | MIX 1:2 下不读错数据 |

**唯一不该抄的**：52 条 PATH 的规模。他有 9 个 case 且提前知道 shape；我方如果 case 会变，
应该抽 `按 mt/d 的 6~8 条主干`，而不是逐 shape 硬编码。
★ 但**「按 16 列切核」这一条与 shape 无关，是架构级正确，任何 shape 都该这么做。**
