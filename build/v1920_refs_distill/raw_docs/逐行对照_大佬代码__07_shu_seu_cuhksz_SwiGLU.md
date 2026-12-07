> ⚠️ **2026-11-17 更正（k36 逐行证伪）**：本文档两个提法有误，以 36 号文档为准——
> ① "Silu 融合进单条指令"=**假**。ApplySilu 是 4 条向量指令+4 道屏障的 inline 封装（cuhksz swiglu_vector_math.h:21-30），全库 15 处调用全展开；
> ② "5 级 fp16 归约"=**数不出来**。实际是 4 级 fp16 舍入链（resident_vector.h:74 注释原文恰好四级）+ 3 级 fp32 归约树。
> 教训：概览级侦查（grep）得出的提法必须逐行验证后才能进手册（R4-J 类元认知案例）。

# 07 · shu / seu_fumei / cuhksz · SwiGLU 三队精读

> 读的范围：
> - `shu_op-woyidingyaoyingya/op_kernel/swi_glu.cpp`(1358)：读了 `EmitScalarRange` 全段(150-209)、
>   `GatedRows16`(240-268)、`ReduceC4AndGate`(284-310)、`C7Part` 常量表
> - `seu_fumei_Q10/op_kernel/swi_glu.cpp`(1689)：读了 hand-Mmad 段(515-625) 全文 + 结构
> - `cuhksz_op-Lesem/op_kernel/`(10 个策略头)：读了入口 include 表 + 每个头的类声明与首函数签名
>
> 三队都**不是**我方代码（`snnu` 才是，见 `06`）。

---

# 一、seu_fumei_Q10：手写 Mmad 的最高水平（UnitFlag + 孪生列 + 面板级调度）

这是三队里技术密度最高的。它的 Cube 路径把"官方库不会替你做的事"全做了。

## 1.1 `unitFlag = 3` —— 让 Fixpipe 在 Mmad 还没结束时就排空

`op_kernel/swi_glu.cpp:541-561`：

```cpp
AscendC::MmadParams mm{};
mm.m = half; mm.n = PAIRED_COLUMNS; mm.k = CASE3_D;
mm.cmatrixInitVal = true;
mm.unitFlag = 3u;                      // ← ① 标记"这一发就是最后一发, 累加器已完整"
AscendC::Mmad(cL0, aL0, weightL0, mm);
...
AscendC::FixpipeParamsV220 fix{};
fix.nSize = PAIRED_COLUMNS; fix.mSize = half;
fix.srcStride = half;
fix.dstStride = PAIRED_COLUMNS;        // ← ② 连续流: 每行 128 列紧邻
fix.quantPre = QuantMode_t::F322F16;   // ← ③ fp32→fp16 白送
fix.unitFlag = 3u;                     // ← ④ Fixpipe 也声明"我不等 M 全完"
const uint64_t rawBase = group*CASE3_M*PAIRED_COLUMNS + rowOffset*PAIRED_COLUMNS;
AscendC::Fixpipe(rawGm_[rawBase], cL0, fix);
```

他自己在 `:687-688` 写清了原理：

```
// UnitFlag replaces the instruction level Mmad->Fixpipe wait with a
// 512B handshake, so the Fixpipe drains the accumulator while the Mmad still...
```

**收益**：省掉一次 `SetFlag<M_FIX>/WaitFlag<M_FIX>` 的整段等待，
Fixpipe 与 Mmad 的重叠从"指令级"变成"数据块级"。

★ 这与我方 `swi_glu.cpp` 的 `Fixpipe` 计数 **0** 形成对比——我方根本没有 Fixpipe，靠 `Mmad` 之后 `Cast`。

## 1.2 孪生列：一次 Mmad 同时算 g 和 u

```cpp
constexpr uint32_t PAIRED_COLUMNS = 2 * COLUMNS;   // g/u 并排
LoadPairedWeight(weightL1, group);                  // W1|W2 拼成一个 [2C, K] 面板
...
AscendC::Cast(z2, paired[COLUMNS], ...);            // 输出里前半是 z1, 后半是 z2
```

B 矩阵把 `W1` 和 `W2` **按输出维拼成 2C 行**，一次 MMAD 出 `[rows, 2C]`，
后半段就是另一个投影。与 qunzhongjia/ceprei **同一个思想**（他们拼 32 行做 repeat），
这里是在 Cube 维度上拼。**三家独立收敛到"把 g/u 拼成一个更宽的矩阵"**。

## 1.3 面板级手动调度：第二块 X 在第一个 Mmad "底下"搬

`op_kernel/swi_glu.cpp:522-548` —— 指令顺序就是调度计划：

```cpp
LoadFragmentX(xL1, rowOffset, half);           // ① 只搬第一块 X
SetFlag<MTE2_MTE1>(1);
WaitFlag<MTE2_MTE1>(0);
LoadData(weightL0, weightL1, load);            // ② W 进 L0B
WaitFlag<MTE2_MTE1>(1);
LoadA2Panel(aL0, xL1, half, half, 0);          // ③ 第一块 X 进 L0A
SetFlag<MTE1_M>(0); WaitFlag<MTE1_M>(0);
Mmad(cL0, aL0, weightL0, mm);                  // ④ 第一个 Mmad 发出
LoadFragmentX(xL1Second, rowOffset + half, half);  // ⑤ ★ 在 Mmad 执行期间搬第二块 X
SetFlag<MTE2_MTE1>(0);
Fixpipe(rawGm_[rawBase], cL0, fix);            // ⑥ 第一个 Mmad 的 C 落地
CrossCoreSetFlag<2, PIPE_FIX>(READY);          // ⑦ 按"面板"通知 AIV, 不是按"整个 tile"
...
Mmad(cL0[half*PAIRED_COLUMNS], aL0Second, weightL0, mm);   // ⑧ 第二个 Mmad
CrossCoreSetFlag<2, PIPE_FIX>(READY_SECOND);
```

**三个要点**：
1. `CrossCoreSetFlag` 用 **两个独立 flag（`READY` / `READY_SECOND`）**，
   AIV 的两个 lane 各自等自己那一半 ⇒ **AIV 不等整块**，粒度细一倍。
2. `aL0[half * CASE3_D]` 是**手工算 L0A 偏移**（第二个面板），不额外分配。
3. `SetMMLayoutTransform(true/false)` 包住整段，说明 MMAD 的 layout 变换是**可开关**的。

## 1.4 用融合指令 `Silu` 替掉 4 条

`op_kernel/swi_glu.cpp:610-612`：

```cpp
// One fused SiLU keeps this FP32 path and drops the Muls/Exp/Adds/Div
// chain, whose Exp and Div are the two most expensive Vector issues.
AscendC::Silu<float, false>(temporary, z1, count);
```

★ **`AscendC::Silu<T, false>` 是存在的融合指令**，一条替 `Muls+Exp+Adds+Div` 四条。
`Exp` 与 `Div` 是向量管道最贵的两条（`Div` 无硬件除法器，走倒数迭代）。
我方全程手写这四条链。**这一条单独就可能值 10~20%**（在小 case 上更明显）。

⚠️ 但要注意：融合 `Silu` 的内部实现域可能与标答不同（我方 v92 的教训就是"门控必须 fp16 逐步"）。
**用它之前必须先在本地仿真里对一遍 golden 的逐点误差**，别直接上真机。

---

# 二、shu_op-woyidingyaoyingya：把 fp16 舍入"手算"出来

## 2.1 软件 fp16 舍入三件套

`op_kernel/swi_glu.cpp:182-198`：

```cpp
const float xv = HalfBitsToFloat(xl.GetValue(k));      // 位操作转 float, 不经过 Cast 指令
acc1 += xv * HalfBitsToFloat(w1l.GetValue(k));
...
const float z1 = RoundHalf(RoundHalf(acc1) + HalfBitsToFloat(b1l.GetValue(col)));
const float z2 = RoundHalf(RoundHalf(acc2) + HalfBitsToFloat(b2l.GetValue(col)));
...
const float e = RoundHalf(expOutput.GetValue(0));
const float sigmoid = RoundHalf(1.0f / RoundHalf(1.0f + e));
const float silu = RoundHalf(z1 * sigmoid);
yl.SetValue(outCount++, FloatBitsToHalfRne(result.bits));
```

**每一个中间量都过一遍 `RoundHalf`**（软件实现的 round-to-nearest-even），
目的和 xju 的 `RoundTripFp16` 完全一样：**复刻 golden 的 fp16 逐步语义**。
（我方 v92 也是同一结论，但用的是 `Cast` 往返，指令数更多。）

## 2.2 标量驱动的 DMA：`MTE2_S` / `S_MTE2` 事件对

`:151-180`：

```cpp
const auto inReady  = pipe.FetchEventID(HardEvent::MTE2_S);
const auto inReuse  = pipe.FetchEventID(HardEvent::S_MTE2);
...
SetFlag<S_MTE2>(inReuse); WaitFlag<S_MTE2>(inReuse);   // ← 等标量读完, 才能覆盖
if (cachedRow != row) { DataCopyPad(xl, x[xOffset], rowCopy, noPad); cachedRow = row; }
DataCopyPad(w1l, w1[wOffset], rowCopy, noPad);
DataCopyPad(w2l, w2[wOffset], rowCopy, noPad);
SetFlag<MTE2_S>(inReady); WaitFlag<MTE2_S>(inReady);   // ← 等 DMA 完成, 才能标量读
for (uint32_t k = 0; k < d; ++k) { ... GetValue(k) ... }
```

**这是"标量主循环 + 定向事件对"的完整范式**（`MTE2_S`、`S_MTE2`、`V_S`、`S_V`）。
它比 `PIPE_ALL` 精确：只等 DMA 与标量之间那一段，不排空向量流水。

★ 并且 `cachedRow` 让 `x` 每行只搬一次（列循环复用）。这是标量路径唯一能做的优化。

## 2.3 半精度域的成对门控（`GatedRows16`）

`:240-267`：

```cpp
template<uint32_t HalfRowStride>
__aicore__ inline void GatedRows16(...) {
    static_assert(HalfRowStride == 16 || HalfRowStride == 32, "supported layouts");
    constexpr uint8_t HREP = HalfRowStride / 16;   // 32B block 数
    const uint8_t reps = rows;
    Add(u, u, ba, uint64_t(16), reps, {1, 1, 1, HREP, HREP, 0});   // ← bias 广播 (repStride=0)
    Add(v, v, bb, uint64_t(16), reps, {1, 1, 1, HREP, HREP, 0});
    Cast(f, u, RoundMode::CAST_NONE, uint64_t(16), reps, {1, 1, 2, HREP});
    Muls(f, f, -1.0f, n); Exp(f, f, n);
    Cast(tmp, f, RoundMode::CAST_RINT, n);          // ← 每步落 fp16
    Adds(tmp, tmp, (half)1, n);
    Cast(f, tmp, RoundMode::CAST_NONE, n);
    Div(f, one, f, n);
    Cast(tmp, f, RoundMode::CAST_RINT, n);
    Mul(tmp, u, tmp, uint64_t(16), reps, {1, 1, 1, 1, HREP, 1});
    Mul(out, tmp, v, uint64_t(16), reps, {1, 1, 1, 1, 1, HREP});
}
```

**16 行一次做完，bias 用 `repStride=0` 广播**，且**用 half 域算门控**（所以每步都要 `CAST_RINT`）。
`Div` 而不是 `Reciprocal`：注释 `:301-302` 明确说
"the old reciprocal-then-Mul route rounded an intermediate reciprocal. Direct U/den rounds the SiLU once"。

★ **倒数 vs 除法的精度差异**：`1/(1+e)` 再乘 `u` 会多一次舍入；`u/(1+e)` 只舍一次。
在 fp16 域这是 **1 ulp ≈ 4.9e-4** 的差别，正好卡在 `rtol=1e-3` 的一半。
**fp16 域里能用 Div 就别用 Reciprocal**。

## 2.4 半精度 5 级归约树（`PairReduceSum`）

`:290-299`：

```cpp
LocalTensor<half> stage0(VECCALC, 2*(HB+PROD),        1024);
LocalTensor<half> stage1(VECCALC, 2*(HB+PROD+1024),    512);
...
PairReduceSum(stage0, product, 16, 128, 1, 1, 8);
PairReduceSum(stage1, stage0,   8, 128, 1, 1, 8);
PairReduceSum(stage2, stage1,   4, 128, 1, 1, 8);
PairReduceSum(stage3, stage2,   2, 128, 1, 1, 8);
PairReduceSum(pairh,  stage3,   1, 128, 1, 1, 8);
```

在 **half 域**做 64→1 的折半归约，5 级流水线，每级输出存在显式 UB 偏移上（`1024/512/256/128` 元素）。
★ 这是"fp16 归约"可行的一个反例——我方 v127 的探针结论是"fp16 MAC 判死（22~33% 失败）"，
但那是 **MAC 累加**；这里折半归约**每级都落 fp16**，误差结构不同。
两者不矛盾，但不能互相引用。

## 2.5 一个值得注意的现象：文件里有大量"免责声明"

`:219-227`：

```
// MICROBENCH: outputs [old float+Cast chain, native half chain]. No SwiGLU timing claim.
// Original implementation sketch for this task; not NPU-compiled or benchmarked.
// Generated SHAPE MASKS only; no input-dependent lookup or result cache.
```

这些话是在**预防"作弊审查"**（`ascend-c-audit` 的 A 类）。
说明提交者知道审查会看：是否有输入相关的查表、是否有结果缓存、是否有"写了不跑"的路径。

---

# 三、cuhksz_op-Lesem：一个 shape 家族一个头文件

`op_kernel/` 下 10 个策略头 + 1 个入口，把策略按"形状家族"拆成独立类：

| 头文件 | 类 / 函数 | 对应家族 |
|---|---|---|
| `swiglu_small_vector.h` | `KernelPairedAligned32`（`static constexpr D=32`） | d=32 小点 |
| `swiglu_compact_vector.h` | `GetCompactTileRows` | 紧凑行块 |
| `swiglu_resident_vector.h` | `KernelSwiGlu` | 权重常驻 |
| `swiglu_short_vector.h` | `ReduceShortRowProducts` | 短 K |
| `swiglu_wide_cube.h` | `KernelDirectCube<DoubleA1, OffsetZ, PadM, OneShotB, DualC0, StagePrefetch>` | 宽 K cube |
| `swiglu_k256_cube.h` | `KernelStaticFullRowK256Cube<SharedSecondWeight>` | K=256 |
| `swiglu_short_cube.h` | `KernelStaticShortCube` | 短 K cube |
| `swiglu_dual_k128_cube.h` | `KernelStaticDualFourJobK128Cube` | K=128 双发 |
| `swiglu_vector_math.h` | `ApplySilu`（Muls/Exp/Adds/Div） | 公共 |
| `swiglu_transfer.h` | `BindSwiGluInputs` | 公共 |

**最值得注意的两点**：

1. **`KernelDirectCube` 有 6 个 bool 模板参数**（`DoubleA1 / OffsetZ / PadM / OneShotB / DualC0 / StagePrefetch`）。
   这就是"用模板参数表达开关"的极端形态：一个类，6 个开关，2^6 种组合里挑几种实例化。
   ★ 好处是不用写 6 个类；坏处是**每加一个开关，所有组合都要重新验证**。
   我方 2349 的 `if constexpr` 改造想走的就是这条路，这里是它的"已完成态"。
2. **`GetCompactTileRows` 直接从 tiling 指针读一个 `uint64`**：
   ```cpp
   const uint64_t rows = *reinterpret_cast<__gm__ uint64_t*>(tiling);
   ```
   把 tiling buffer 的**第一个 8 字节**当"总行数"用，**不解析结构体**。
   与 ceprei 的"key=形状编码"是同一动机（省掉结构体读取），但更粗暴。

`ApplySilu` 仍是手写 4 条链（`Muls/Exp/Adds/Div`），**没用融合 `Silu`**——
说明融合指令要么有精度坑，要么版本不兼容。**用之前必须本地仿真。**

---

# 四、三队共同点（已经收敛成"标准答案"的部分）

| 手法 | shu | seu | cuhksz |
|---|---|---|---|
| g/u 拼成一个更宽的矩阵/面板 | ✔ `pairh` 成对 | ✔ `PAIRED_COLUMNS` | ✔ `KernelPairedAligned32` |
| bias 用 `repStride=0` 广播 | ✔ | ✔ `addBias{...0}` | ✔ |
| 复刻 golden 的 fp16 逐步舍入 | ✔ 软件 RoundHalf | 部分（`CAST_RINT`） | — |
| 定向事件对（非 `PIPE_ALL`） | ✔ `MTE2_S`/`S_MTE2`/`V_S` | ✔ `MTE2_MTE1`/`MTE1_M`/`M_FIX` | ✔ |
| `Fixpipe quantPre=F322F16` | — | ✔ | — |
| 一个 shape 家族一个类/文件 | — | — | ✔ 10 个头 |

★ **"g/u 拼宽" 已经被 5 支队伍独立使用**（qunzhongjia / ceprei / xju / seu / cuhksz / shu）。
这不是技巧，是 **SwiGLU 这类"双投影同输入"问题的标准解法**：一次搬运、一次计算、两个结果。
我方 v124 之后才用"行块 WRS"，**没有拼宽**——这是可立即兑现的差距。

---

# 五、本文件给出的可执行结论（3 条）

1. **`AscendC::Silu<T,false>` 值得试**（seu 用它替 4 条链），但必须先本地仿真对 golden。
2. **fp16 域里用 `Div` 不用 `Reciprocal`**（shu 的注释给了明确的 1-ulp 理由）。
3. **g/u 拼宽是标准解法**，不是可选优化：5 队收敛，我方未做。
