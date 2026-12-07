# 09 · pinv 四份提交对照（含我方 v124 → 我方 v189 的跨度）

## 0. 先厘清血缘（这一步比读代码更重要）

| 提交 | 入口行数 | 全量 | 与我方 v124 的关系 |
|---|---|---|---|
| **snnu_To_the_distant_horizon** | 5089 | 4 文件 5536 行 | **同源 0.929 —— 就是我方（致远队）代码，版本 v189** |
| `whu_hyosungsink` | — | 24 文件 15835 行 | 与 `官方参考/大爱仙尊pinv_20261108` **文件清单完全相同（24 vs 24，无差集）** ⇒ 同一份代码的两个版本 |
| `zju_FalseShare` | 2515 | 5 文件 | 独立实现（短版，此前已逐行对照过 2287 行） |
| `beizhi` | 341 | 23 文件 5536 行 | 独立实现（入口只是调度壳，实体在 22 个头里） |

**结论一**：`snnu` 的 pinv 与 swiglu 都带 `Copyright (c) 2026 zhiyuan (致远队)`，
版本号与我方连续（我方 pinv 到 **v124**，它到 **v189**；swiglu 我方 v142 / 它 v154）。
⇒ **公开仓里躺着的是我方自己后来的版本，比我本地新 65 个版本。**
任何"我方 vs 大佬"的 pinv 结论，必须先说清是拿 v124 还是 v189 在比。

**结论二**：`大爱仙尊` 就是 `whu_hyosungsink`。此前把它当两个来源分别研究，属重复劳动。

---

## 1. 我方 v124 → v189 之间被实测钉死的六条规律

全部来自 `snnu/.../op_kernel/linalg_pinv.cpp` 的注释，每条都带数字和探针名：

### ① 面板宽度 16 不能加宽到 32（想当然的优化会慢 7.4 倍）

```
/* Panel width stays 16. Going to 32 was measured: the GEMM M does equal CI_NB and 16 does
   feed only one M fractal, but at 32 the AS/BS scratch inside UB doubles
   (2*nP*CI_NB + 2*CI_NB*2*nP), and 200^2 went from 758 us to 5593 us - 7.4x worse. */
constexpr uint32_t CI_NB = 16u;
```

★ "面板加宽能提高 Cube 利用率"是**错的**：UB 里的 AS/BS scratch 随 `CI_NB` 平方增长，
把 UB 挤爆后整体退化。**200² 上 758μs → 5593μs。**

### ② 矩阵求逆的代价是"每次调用"，不是"每个 MAC"

```
/* [v138] Panel-loop width, decoupled from the back-substitution block height (CI_NB).
   The panel trailing-update GEMM costs ~48 us per CALL (619 us / 13 panels, measured by
   probe pB), and doubling K inside a call costs only +0.7% (probe pK32), so the cost is
   per-call/per-C-tile, not per-MAC. 32-wide panels halve the call count. */
constexpr uint32_t CI_PBMAX = 32u;
```

★ **判据**：`per-call` 成本 48μs、`per-MAC` 成本 +0.7% ⇒ **减少调用次数（加宽面板）比减少计算量重要**。
这条直接推翻"先省 MAC"的直觉。
注意它与 ① **不矛盾**：① 是"UB 装不下"，② 是"装得下时加宽有收益"。**两个约束同时存在，要看谁先到边界。**

### ③ refine 阶段是 M 饥饿，不是 N 饥饿

```
showed the refine is M-starved (M=16 -> 64 gave -12.2% on the two 256 points); M=128 is
```

★ 迭代精化（refine）用 GEMM 做残差修正时，**M 太小**（16）导致 Cube 的 M 维空转。
把 refine 的 M 从 16 提到 64，两个 256 点合计 **-12.2%**。

### ④ 输出列数 416 → 224：省 46% GEMM

```
from 2*nP to nP + yW (mmTiling3), i.e. 416 -> 224 columns at 200^2: -46% GEMM work.
```

★ 原来把 `[Y | 残差]` 拼成 `2*nP` 列一起算，实际只需要 `nP + yW` 列。**拼宽不是越多越好，要按真实用量。**

### ⑤ 每次 drain ≈ 0.11μs，200² 有 208 次、256² 有 256 次

```
With ~0.11 us per drain and 208 (200^2) / 256 (256^2)
```

★ **每个 `PipeBarrier<PIPE_ALL>` / 流水排空的当量成本 = 0.11μs**。
208 次 = **22.9μs** —— 在 29μs 的总分上，这是**主要开销**。
这条把"屏障很贵"从感觉变成了算式：`次数 × 0.11μs`。

### ⑥ 一个真实的死锁：等一个永远不会来的 flag

```
WaitFlag(10) forever: that device-side hang is what made the previous build ...
```

★ 这是"`WaitFlag` 等不到 ⇒ 设备侧挂死"的原始记录（与 fire 的 v61 死锁同类）。
**触发条件**：`SetFlag` 与 `WaitFlag` 的事件 ID / 管道不配对，或 `SetFlag` 在某个分支里被跳过。

---

## 2. whu / 大爱仙尊：把 pinv 写成 DSL（24 个文件）

文件清单（与 `大爱仙尊pinv_20261108` 逐一相同）：

```
pinv_local.h        pinv_compact.h      pinv_contract.h     pinv_cube_residual.h
pinv_dsl_block_atomic.h   pinv_dsl_block_local.h   pinv_dsl_common.h
pinv_dsl_compact.h        pinv_dsl_half_pipeline.h pinv_dsl_local.h
pinv_dsl_peer_rows.h      pinv_dsl_peer_tiles.h    pinv_dsl_window.h
pinv_pipeline.h     pinv_rect.h   pinv_refinement.h  pinv_stable.h
pinv_vector_precision.h   pinv_wide.h  pinv_window_pipeline.h
linalg_pinv_tiling.h      tiling_key_linalg_pinv.h  ...
```

**架构**：`pinv_dsl_*` 是一层**领域特定语言**——把"块消元/窗口/同行/同 tile"这些**算法动作**做成可组合的算子，
再由 `pinv_local.h` 的 8 个 bool 模板参数（`CUBE/WINDOW/PIPELINE/COMPACT/LOCAL/WAVE/TAIL/GROUP`）组合成不同策略，
`TryWindowPipelinePinv → TryPeerFullPinv → TryPipelinePinv` 是责任链。

★ 这套东西的价值不在"pinv"，在**它证明了"一个算子可以拆成 7~8 个正交开关"**。
我方 v124 是 4802 行单文件 + 46 处 `false &&` 死路径；它是 24 个文件 + 责任链。

⚠️ 但注意：**24 个文件不代表 24 份好代码**。此前实测它的 `PIPE_ALL` 密度只有 5.2‰，
比我方 61.2‰ 低一个数量级——**这说明它是"少屏障"架构，不是"屏障优化得好"**。
（`R4` 的教训：密度不能当跨实现判据，但"架构里根本没有那么多同步点"是事实。）

---

## 3. zju_FalseShare：2287 行短实现（此前已逐行对照）

要点复述（详见 `对照报告_pinv_逐行.md`）：

| 维度 | zju | 我方 v124 |
|---|---|---|
| 小矩阵 | 一次搬入 UB，n 读 n 写 | **把 GM 当内存**：n 读 n 写 n 屏障 |
| 主元搜索 | `WholeReduceMax` + mask + `GetReduceRepeatMaxMinSpr` | 逐元素 `GetValue` |
| 消元 | `MulAddDst(dst, row, vec, repeat=n)` 一次一行 | 逐行逐元素 |
| 代码量 | 2287 行 | 4431 有效行 |

★ 差距在**算法层**（GM 往返 / 标量主元 / 逐行消元），不在屏障数量。

---

## 4. beizhi：把 pinv 的容差语义放进 tiling

入口 `linalg_pinv.cpp` 只有 341 行，实体在 22 个头里（`pinv_parallel_inverse.h` /
`pinv_inverse199.h` / `pinv_deferred256.h` / `pinv_jacobi.h` / `pinv_tiny.h` …）。

**一个可直接抄的设计**：`LinalgPinvTilingData` 里带 `atol` 和 `rtol`，
kernel 侧真的按它做秩判定（`:79-89`）：

```cpp
if (t.q == 1) {
    ... float x = ...;
    float ax = x < 0 ? -x : x;
    float threshold = t.atol > ax * t.rtol ? t.atol : ax * t.rtol;   // ← 题面判据, 逐字实现
    float y = ax > threshold ? 1.0f / x : 0.0f;                      // ← 低于阈值当 0
    ...
}
```

`VectorPinvBlock3`（`:73-115`）处理"一行/一列只有一个奇异值"的退化工况：

```cpp
Mul(sq, a, a, t.q);                       // 平方
WholeReduceSum(scratch, sq, 64, full, 1, 1, 8);   // 分段归约
WholeReduceSum(red, scratch, full + (tail?1:0), 1, 1, 1, 8);
float norm = red.GetValue(0), scale = (norm > t.atol*t.atol && t.rtol < 1.0f) ? 1.0f/norm : 0.0f;
Muls(a, a, scale, t.q);                   // pinv = a / ||a||²
```

**两个要点**：
1. **`threshold` 的算法与题面判据同构**（`atol + rtol*|x|`），说明他把"精度判据"当**输入参数**用，
   而不是当"最后校验"。这样 rank-deficient 的 case 天然正确。
2. **分段归约**：`WholeReduceSum(..., 64, full, ...)` 处理整块，再单独处理 `tail`，
   避免"为了尾块把整个 buffer 补齐到 64 的倍数"。

---

## 5. 四份代码的"dimension"对照

| 维度 | snnu(我方 v189) | whu/大爱 | zju | beizhi |
|---|---|---|---|---|
| 组织 | 单文件 5089 行 | 24 文件 DSL | 单文件 2515 行 | 23 文件 |
| 策略数 | 少量，靠 `constexpr` 调参 | 8 bool + 责任链 | 1 套主线 | 按 shape 头文件 |
| 求逆核心 | Cube + 分块消元 + 残差精化 | DSL 组合 | 向量 + MulAddDst | Cube + Jacobi 备份 |
| 容差语义 | 在 kernel 里判定 | 分散在 DSL | 在 kernel 里 | **在 tiling 里传, kernel 逐字实现** |
| 已知弱点 | v124 的 46 处 `false &&` 已清、GM 往返已改 | 24 文件维护成本 | 无 Cube（大 case 上限低） | 入口与实体分离，跳转成本高 |

---

## 6. 三条结论

1. **优先把本地升级到 v189/v154**，再谈"和别人的差距"——现在拿 v124 比，比的是自己半年前的水平。
   两次对比的结论会完全相反（v124 的 GM 标量往返、逐行消元，在 v189 里可能已经不存在）。
2. **`per-call vs per-MAC` 这个判据要写进 playbook**：pinv/求逆/迭代类算法的瓶颈几乎总在"调用次数×每次固定成本"。
3. **`0.11μs/drain` 是我方唯一有实测支撑的屏障当量成本**，应作为 `R1` 的常数收录。
