# v971-tabfloat —— 造表：`ntab/2` 次标量 `SetValue` → 「8 次种子 + 浮点倍长 `Adds` + 1 次 `Cast`」

> ## 🔴 2026-11-25 14:0x 就地补丁（**读下面任何一节之前先读这段**）
>
> 本包最初的两行（L1094 `(float)(e * st)`、L1099 `(float)(st * len)`）**在判题机上编译不过**：
> AICore 函数里禁止 `unsigned ↔ 浮点` 强转。同一份 delta 落到 `v980-tabc2vec` 后，判题机
> （sid `6b0677a785ad43bbe0e43891`）给出 **8/8 Compile Error**，原文：
> `error: cast between floating and unsigned integer variable is not allowed in aicore function`。
> **已就地修复**：加两层 `(int32_t)` 中转（`(float)(int32_t)(e * st)` / `(float)(int32_t)(st * len)`），
> **md5 `597BDBB78B8507ECFC74C7C97202615E` → `08F9B9EE5D3C3B2E02E7D138B4BC55E4`，
> 131 446 B → 131 464 B（+18 B）**，LF=2160、CRLF=0 不变。
> 修复后复跑：`_suite_vec` **29/29 PASS**、`_suite_cells` **8/8 PASS**、
> `_prefire_check --parent=ops\radius\v870-slim-mech`（**34 行差分，0 err/0 warn**）、
> `build/freesmall-tabfloat/lint_aicore_cast.py` **0 处可疑**。日志：`build/freesmall-tabfloat/log_v971_fixed_gates.txt`。
> ⇒ 下文所有 `md5 597BDBB7…` / `131 446 B` 的字样都是**修复前**的历史记录，**发炮请用 `08F9B9EE…`/131 464 B**。
> ⚠️ 本包的 `v980`/`v981` 合并版（`ops/radius/v981-tabfloatfix`）已经取代它作为"要发的那一发"；
> 本包留着是为了单独隔离"造表"这一个变量（以及它的 `ntab` 反解能力）。

> **状态：未发任何炮（自发炮权在 lead）。本文件所有时间数字都是模型/拆分预测，一律 `[UNVERIFIED]`。**
> 血统：`ops/radius/v870-slim-mech`（内核 md5 `04D9720CD00CDCC59E1D0FC2E75D74BB`，131 316 B）
> 本包内核 md5 **`08F9B9EE5D3C3B2E02E7D138B4BC55E4`**（修复后；修复前 `597BDBB7…`），
> **131 464 B（+148 B vs `v870`；其中 +130 B 是变量本身、+18 B 是编译修复）**，LF=2160，CRLF=0。
>
> | 文件 | 本包 md5 | 与父包 |
> |---|---|---|
> | `op_kernel/radius.cpp` | `08F9B9EE5D3C3B2E02E7D138B4BC55E4` | **唯一改动件** |
> | `op_host/radius.cpp` | `0EF3BB2B99F536484B11AAAA63611DA5` | 逐字节相同 |
> | `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | 逐字节相同 |
> | `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 逐字节相同 |

---

## 1. 唯一变量（具体到文件与行）

**`op_kernel/radius.cpp` L1084–L1104**（`RadiusGridScan` 里、分块循环之前的那张**字节偏移表**的构造）：

```c
// 改前（父包 L1069-1085，ntab/2 次 64 位标量 UB 存）
{
    const uint32_t st = (uint32_t)(DD * 4);
    uint32_t e = 0;
    for (; e + 1u < ntab; e += 2u) {
        const uint64_t lo = (uint64_t)(e * st);
        const uint64_t hi = (uint64_t)((e + 1u) * st);
        ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
    }
    if (e < ntab) { ix.SetValue(e, e * st); }
}

// 改后（本包 L1089-1104）
const uint32_t st = (uint32_t)(DD * 4);
LocalTensor<float>   ft  (TPosition::VECCALC, oIX,  (uint32_t)NB);   // 借死槽 oIX 当 float 草稿
LocalTensor<int32_t> ixt (TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的同址 int32 视图
uint32_t len = (ntab < 8u) ? ntab : 8u;
for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }   // 8 次标量种子
PipeBarrier<PIPE_ALL>();
while (len < ntab) {                       // 倍长：6 次（ntab=448/512）~ 8 次（ntab=2048/4096）
    const uint32_t cnt = ((ntab - len) < len) ? (ntab - len) : len;
    LocalTensor<float> ftd(TPosition::VECCALC, oIX + (uint32_t)(len * 4u), (uint32_t)cnt);
    Adds(ftd, ft, (float)(st * len), (int32_t)cnt);   // 读 [0,cnt) 写 [len,len+cnt)：不交叠
    PipeBarrier<PIPE_V>();
    len += cnt;
}
Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);   // 一次落成字节偏移
```

**两处纯残留清理**（都是被替换对象的伴生，无独立语义，拆不开）：
- **L1018**：删 `LocalTensor<int64_t> ix64(...)` 声明（它的唯一消费者是上面被删掉的循环）。
- **L981**：`(void)oIX;` → 注释（`oIX` 从"无消费者的空槽"变成"造表期间的 float 草稿"）。

**L476–L488 还有一处 `#if defined(FPGATE_LAND)` 内的代码搬移**（把 `Cast<int64_t,int32_t>` /
`Cast<int32_t,float>` 两个本地 shim 从函数体之后搬到 `#ifdef RADIUS_HAVE_VEC` 开处）。
**这不是第二个变量**：整块被 `#if defined(FPGATE_LAND)` 关掉，**真机构建逐字节零影响**；搬它只是因为 C++ 的
非依赖调用只在定义点可见，不搬则本地门禁编不过（见 §5）。

### 1.1 正确性论证（可证，不是"跑过就算"）

倍长不变量：`ft[len+e'] = ft[e'] + len*st`，`e' < cnt <= len` ⇒ 读区 `[0,cnt)` 与写区 `[len,len+cnt)` 不交叠
⇒ 无 in-place 别名问题。归纳得 `ft[e] = e*st` 对所有 `e < ntab` 成立。

数值精确性：`st ∈ {8,12}`、`e <= ntab-1 <= 4095` ⇒ `e*st <= 49 140 < 2^24 = 16 777 216`
⇒ 每个整数都是 **float 可精确表示**的值，`Adds` 的结果也是精确整数（`a+b` 两整数、和 < 2^24 ⇒ 舍入误差恰为 0）
⇒ `CAST_ROUND` 把它转 int32 **逐位等于** `e*st`（整数上任何舍入模式同值 ⇒ 不依赖 `RoundMode` 的选择）。

写越界安全性：向量写按 32 B 取整 ⇒ 实际写 `ceil(ntab/8)*8 <= NB` 项（`NB ∈ {512,2048,4096}` 恒 ≡ 0 mod 8，
且 `ntab <= NB`）⇒ `oIX`（NB×4 B）与 `oIXB`（NB×4 B）都装得下；被取整多写的那些项也是 `e*st` 的**正确值**
（倍长的写同样按 32 B 取整 ⇒ 它们是有效条目），不存在未初始化读。
`ubEnd` 完全不动（`oIX`/`oIXB` 本来就是已分配槽）。

**边界情形（`ntab` 极小 / 为 0）**：进 `RadiusGridScan` 的两条臂都带 `a.n >= 256` 门（L1787、L1809）
⇒ `ntab = min(n, NB) >= 256` ⇒ ① `len = (ntab<8)?ntab:8` 恒取 8；② `while` 至少跑一轮；
③ 最后一次 `Cast` 的 `count = ntab >= 256`，**永远不会出现 `count == 0` 的向量指令**
（官方 `Arange` 把 `count > 0` 列为前提，本包在形状上就满足）。
`ntab < 8` 那一支是给未来复用留的安全写法，当前路由下不可达。

---

## 2. 为什么不是 §0.5 已封的四发（造表向量化 4/4 RE）

§0.5 第 1 条封的是 **int32 向量 ALU 族**，四次分别命中：int32 `Muls`（v365）、`ArithProgression<int32_t>`
（v370）、int↔float `Cast`（v371）、`CreateVecIndex`+int32 `Muls`（v640）。本路**一次 int32 向量算术都不用**：

| 本路用到的 API | 逐字来源（本仓真机在跑的活代码） |
|---|---|
| `Adds(LocalTensor<float>, LocalTensor<float>, float 运行时标量, int32_t)` | `RadiusCellExact` 的 `Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al)` |
| `Cast(LocalTensor<int32_t>, LocalTensor<float>, RoundMode::CAST_ROUND, int32_t)` | 同函数 `Cast(u.i32, ids, RoundMode::CAST_ROUND, kk)` |
| `LocalTensor<float>(TPosition::VECCALC, <运行时字节偏移>, <count>)` | `RadiusCellUB::plane(d)/packed(d)`、`oIXB/oRAW/oQY0…` 全部这么写 |
| `LocalTensor<float>::SetValue` | `u.qy0.SetValue(...)` |
| `PipeBarrier<PIPE_ALL|PIPE_V>` | 遍地 |

**关键区别（这是本包的立论）**：v371 那次是 **int↔float `Cast`**（即 `Cast<float, int32_t>` 或
`Cast<int32_t, int32_t>` 方向），而本路只要 **`Cast<int32_t, float>`（float→int32, CAST_ROUND）**，
它在 `RadiusCellExact` 里是**活代码**，而 `RadiusCellExact` 正是 cells 臂的主路径 ——
`v735-qcells-ncby-n` / `v741` / `v940-c2vec` 的 c4/c5/c6 判题读数就是这条臂跑出来的 ⇒
**该重载在真机工具链上存在、能编、能跑、不 RE**（不是文档推断，是判题机先例）。

⇒ 四种"已封"解释里，"这个 API 名不被支持""int32 向量算术不可用"两条**都不适用于本路**。
剩下唯一的不确定性是：**这套 API 组合在这个（更早、更靠前的）位置是否也会炸** —— 见 §3 的预登记判据与 §6 的反证条件。

### 2.1 硬证据：float→int32 `Cast` 是**判题机已执行过的事实**，不是猜测（lead 逐行核过）

父包 `v870-slim-mech/op_kernel/radius.cpp`（8/8 Pass 的那一版）在 `RadiusCellExact` 的写回分支里：

| 行 | 代码 | 方向 | 证明什么 |
|---|---|---|---|
| L1565 | `Duplicate(u.i32, (int32_t)i, kk);` | 标量 → **int32 向量** | int32 向量**写**通道可用 |
| L1567 | `Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);` | int32 → int64 | 向量 `Cast` 在跑 |
| **L1569** | **`Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);`** | **float → int32** | **本路要的那条重载，真机已在跑** |
| L1571 | `Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);` | int32 → int64 | 同上 |

`ids` 是 float、`u.i32` 是 int32；这条 `CAST_ROUND` 在 c4/c5/c6 的 cells 臂上每发要执行上百万次，
`v735-qcells-ncby-n` / `v741` / `v940-c2vec` 全是 **8/8 Pass、precision 全 1** ⇒
**`Cast<int32_t, float, CAST_ROUND>` 在判题机拓扑上存在、能编、能跑、不 RE。**

**官方文档同向**（我逐字抓了 CANN 910beta2/910beta3 的 `Cast` 页，不是转引）：
<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta2/API/ascendcopapi/atlasascendc_api_07_0018.html>
—— 页名就是「**Cast（float转half/int32_t）**」，产品支持表逐字含「**Atlas A2 训练系列产品/Atlas A2 推理系列产品 √**」，
且约束逐字写「对于 Cast，转换类型仅支持 float 转 half(f322f16) 与 **float 转 int32_t(f322s32)**，
相应支持的 RoundMode 如下：… **f322s32：CAST_ROUND、CAST_CEIL、CAST_FLOOR、CAST_RINT**」
⇒ ① 本路用的方向与 RoundMode **都是文档点名的合法组合**；② 反面也成立 —— 文档里**根本没有** int32→float 这一向，
这正是 `v371 int↔float Cast` 会炸的合理解释，**与本路无关**。
（另：本路的值全是 ≤49140 的精确整数，四种 RoundMode 同值 ⇒ 不依赖 RoundMode 的选择；也不触发文档提的"溢出按饱和处理"。）

⚠️ **§0.5 第 1 条（`v371 int↔float Cast` RE）不构成本路威胁**，请后来者不要拿它误杀本包：
① 方向不同 —— 本路只要 **float→int32**（已由上面 L1569 证明），而 `v371` 记的是"`int↔float`"，含 int32→float 那一向；
② 上下文不同 —— `v371` 是**在造表位置**用"Cast 造表"，本路是"**float 倍长** + Cast 只是最后一步落地"；
③ 更重要的：即使 `v371` 真的试过 float→int32 并 RE，也已被 **v870 的 8/8 Pass 反向证伪**——
同一条重载在同一个内核里是活代码。**判题机读数优先于台账里的历史一句话。**

### 2.2 官方 `Arange` 与本包的关系（**评估过，未采用，理由是字节账**）

lead 指出官方点名过 `SetValue` 大批赋值的问题，并给出 `Arange`（索引计算高阶API）。逐字查了 **CANN 9.0（910beta3）**
的官方页 <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html>：

- **产品支持**：`Atlas A2 训练系列产品 / A2 推理系列产品 √`（我们判题机是 910B3 类 = A2 训练系列）；
  `Atlas 训练系列产品 x`、`Atlas 200I/500 A2 推理 x`。
- **原型**：`template <typename T> __aicore__ inline void Arange(const LocalTensor<T>& dst, const T firstValue, const T diffValue, const int32_t count)`
  （`dst` 支持 `VECIN/VECCALC/VECOUT`；`diffValue >= 0`；`count > 0`）。
- **A2 支持的 dtype**：`int16_t / half / int32_t / float`。
- **⭐ 官方"实现原理"逐字**：「1. 等差数列长度 8 以内：使用 `SetValue` 扩充，最大为 8；2. 8 至 64：对第一步结果使用
  `Adds` 扩充，最大循环 7 次扩充至 64；3. 64 以上：对第二步结果使用 `Adds` 扩充，不断循环直至达到长度」。
  ⇒ **与 §1 手写的那 11 行逐步对同**（8 次种子 `SetValue` → `Adds` 倍长）。这是**官方背书**：
  本包的机制不是自创的，就是库内实现；指令数也基本相同 ⇒ **改用 `Arange` 没有性能收益**。

**为什么本包不直接调 `Arange`（而手写）—— 纯字节账 + 门禁账：**

1. **字节**：`Arange<float>` 版本正文只有 6 行，相对父包净 **≈ −100 B**（"纯删除"，比本包的 +130 B 更合纪律）；
   **但**本地门禁的 shim（`build/research/2dtile/shim2dt.h`，既有文件、只读）**没有 `Arange`**，
   要让它过门禁就得在包内 `#if defined(FPGATE_LAND)` 里自写一个 shim（≈5 行 ≈ +200 B）
   ⇒ **净变成 +100 B，字节优势归零**，还多背一个"API 名未在本仓跑过"的编译风险（**编译失败 = 8 格全塌**，比 RE 更贵）。
2. **风险**：本仓 `refs/`、`docs/`、`build/` 全树 grep **没有任何 `Arange` 先例**（`grep -r Arange` = 0 命中）；
   而本包的三条 API 全部来自跑着的活代码。
3. **性能无差**：见上面 ⭐ 的实现原理，库内也是 `SetValue`≤8 + `Adds` 倍长。

⇒ **结论：`Arange` 记为"若 v971 成立、且将来要再省 100~200 B 时"的替换项**（届时由 lead 决定是否吃那个编译风险），
本包按手写版发。**这条评估写在这里，是为了让后来者不必重查一遍。**

---

## 3. 预期增益 + 预登记判据（**判前固定，事后不许改**）

### 3.1 预期增益 `[UNVERIFIED]`

拆分依据 `build/fast-small2/PREP.md`（prep = 1.597 µs = 造表 0.80 + 点 DMA 0.21 + 3×`Duplicate` 0.22 + 残 0.36）
与 `build/fast-small2/LAW.md`（`t_launch(B) ≈ 3.55 + 0.089·B`、`t_body ≈ prep + W/B`）。

**⚠️ 先钉一件事：这一段造表**只**在 `RadiusGridScan` 里（v971 L1083–L1104），所以不是四格都吃。**

路由逐行核（v971 行号）：`Process`(L1994) → `RadiusRunSegs`(L1912, **最多 2 段**) → `RadiusRunRange`(L1762) →
① cells 臂 L1780（要 `bx==1 ∧ by==1 ∧ armWorth`）② fp32 向量臂 L1787（`!FP16 && (!seg || bx==1) && n>=256`）
③ fp16 向量臂 L1809（`FP16 && (!seg || bx==1) && n>=256`）④ `RadiusRunRangeBlocked`(L1823) ⑤ 逐查询标量尾链。

| 格 | 形状 | 走哪条 | **执行造表段？** |
|---|---|---|---|
| c1 | D=3 · fp32 · 单批 · m=75 | ② → `RadiusGridScan<3,false>` | **是**（UB 闸 L1002 不过才退回 `RadiusVecGateScan`；DD=3/NB=2048 的 `ubEnd≈164 KB < 188 KB` ⇒ 不退回） |
| c7 | D=3 · fp16 · 单批 | ③ → `RadiusGridScan<3,true>` | **是** |
| c8 | D=2 · fp16 · `bx=1 ∧ by>1`（`seg` 真） | ③（v368 把门放宽成 `!seg \|\| bx==1`） | **是** |
| **c2** | **fp32 · `bx>1`（`seg` 真）** | ②要 `!seg\|\|bx==1`＝假、③要 FP16＝假、④要 `!seg`＝假 ⇒ **落 ⑤** | **否** |

⇒ **预测 Δ(c2) = 0**（只是窗口噪声 ±0.18）。**本包只该动 c1/c7/c8 三格。**
（这条推翻了本 NOTES 早先"四格全落"的写法 —— 早先那版没核 `segs` 路由，是错的。）

**执行次数**：造表在查询块循环 `for (qbase…QM)`（L1118）**之前** ⇒ 每核每 `RadiusRunRange` 调用 **1 次**；
`RadiusRunSegs` 每核最多调 2 次，但 `s1`（接缝行）只有**一个核**可能非空（且 `off==0 ∧ k%8==0` 的快路上恒空）
⇒ **不是每查询、也不是每查询块**，是"每核一次（个别情形 2 次）"的固定开销。

**`ntab` 到底多少**：`ntab = min(n, NB)`（L1081），`NB = (DD==2 ∧ !FP16 ∧ k<64) ? 512 : 2048`（L962 + `GrdChunk::NB=2048` L911）。
c1/c7/c8 **全落 2048 档**（c7/c8 是 fp16、c1 是 DD=3）⇒ `ntab = min(n, 2048)`，而 **c1/c2/c7/c8 的 `n` 至今没测过**
（`v534-nruler` 只测了 c4/c5/c6）⇒ **`ntab` 只能给区间，不能给数**。

**旧段成本的硬上界是 1.597 µs**（`v624-setfloor` 实测"造表 + 点 DMA + 解交错"总和）⇒ 造表 ≤ 1.597 µs。
旧循环是 `ntab/2` 次 int64 `SetValue`（+2 次整数乘、`<<32|`）：
- 若按仓内口径 **4.9 ns/迭代**（`ENTRY_DECOMP §2`）⇒ `ntab=2048` 要 **5.0 µs**，**打穿硬上界** ⇒ 该口径下 `ntab ≤ ~650`；
- 若迭代被流水到 **~1.5 ns（3 cycle）** ⇒ `ntab=2048` 是 **1.54 µs**，正好卡在上界内。
⇒ **两个极端都自洽，静态定不了 `ntab`。**（父包注释里的"224 次 / 1.1 µs"是**反解值**：`224×4.9 ns=1.10 µs` 且
`1.10 µs` 又是 §0.1 拆账里的数 ⇒ 两个推断量乘出的自洽值，**不是测量**。v971 L1085 的注释沿用了这个数，以本节为准。）

**新段成本与 `ntab` 几乎无关**：8 次 `SetValue` + 6 次 `Adds`（最大一次 2048 lane ≈ 32 block）+ 1 次 `Cast`
≈ **0.15–0.25 µs**（不随 `n` 变）。

| 格 | `v940-c2vec` µs | 预测 Δ 区间 | 预测 µs（悲观 / 中值 / 乐观） |
|---|---|---|---|
| c1 | 8.850 | −0.15 … −1.35 | 8.70 / 8.25 / 7.50 |
| c7 | 8.983 | −0.15 … −1.35 | 8.83 / 8.38 / 7.63 |
| c8 | 7.297 | −0.15 … −1.35 | 7.15 / 6.70 / 5.95 |
| c2 | 7.240 | **0**（不走这段） | 7.240 |

⇒ 衍生均分预测 **+0.2 ~ +1.6**（只算 c1/c7/c8 三格；`[UNVERIFIED]`，来源 = 上面的区间 + `build\_read_shot.py` 公式）。
**额外收获**：因为新段便宜且与 `n` 无关，实测 Δ 可以**反解 `ntab`**（`Δ ≈ c_old·ntab/2 − 0.2 µs`）⇒
这一发同时是 **c1/c7/c8 的 `n` 尺子**（`n` 从来没有被直接测过）。

### 3.2 预登记判据（**在拿到任何判题读数之前写死**）

- **认（保留，并允许往 `v940-c2vec` 上叠）**：① 8/8 Pass 且 precision 全 1；**且** ②
  c1 **≥ 0.25 µs** 下降（c1 噪声 ±0.05 ⇒ 5σ）、c8 **≥ 0.25 µs**（±0.05 ⇒ 5σ）、c7 **≥ 0.30 µs**（±0.15 ⇒ 2σ）；
  **且** ③ **c2 不动**（`|Δc2| ≤ 0.18`）。
- **反证条款（很重要，别读错方向）**：若 **c2 也降 ≥ 0.40 µs**，则说明 §3.1 的**路由判读错了**（造表在 c2 上也执行），
  **不是**"额外收益" ⇒ 按"判读错误"处理，重核路由后再谈。
- **判"方向闭"（以后不许再发第五发造表向量化）**：c1 下降 **< 0.15 µs**，或任一格 `Runtime Error` / WA。
- **中间态（0.15–0.25 µs，或三格里只有一格动）**：记为"未确认"，**不许**当机制兑现。
- **附加条款（RE 时）**：若真机 RE，则把 §0.5 第 1 条从"int32 向量算术不可用"**升级为**
  "该位置（`RadiusGridScan` 造表段）任何向量指令族（含 float ALU + float→int32 `Cast`）都不可用"，
  并把 `oIX` 槽标为禁区；同时本包作废、不再叠加。

---

## 4. 为什么本包不会惩罚别的格（"加代码就是税"这条纪律的正面回答）

- **δ = +130 B**，离开 §0.7 第 5 条观测到的 +0.5~2.5 KB 税门有一个数量级；旧 `v429` 注释 7 行被删、新注释 5 行。
- **UB 布局零变化**：`oIX` 本来就已经分配（NB×4 B、64 B 对齐）且**没有任何消费者**；`oIXB/oRAW/oRAWH/oQY*/ubEnd`
  地址逐字节不变；**没有新增任何槽** ⇒ 不触发"UB 布局整体移位"那类跨 shape 惩罚。
- **ms 三格同向为正**：`ntab=4096` 时旧路 2048 次标量存 → 新路 8 次 `Adds`；它们的 prep 也降（只是被 600 µs 掩掉）。
- **host / `*_tiling.h` / `tiling_key_*.h` 一个字节没动** ⇒ 发射形态、tiling 结构、kernel type 全不变。

---

## 5. 本机门禁（五门全绿；**只证语义，不证真机不炸/更快**）

| 门 | 命令 | 结果 |
|---|---|---|
| 逐字节对拍（29 用例） | `python -X utf8 -B build\_suite_vec.py v971-tabfloat` | **PASS 29/29**（B 列＝向量臂＝跑的是新造表，与 A 列标量链逐字节相同） |
| 金标准对拍（8 用例） | `python -X utf8 -B build\_golden_cmp.py v870-slim-mech v971-tabfloat` | **PASS 8/8**，kernel crc32 `412A6E8C` |
| cells 臂（8 用例） | `python -X utf8 -B build\_suite_cells.py v971-tabfloat` | **PASS 8/8** |
| 分段臂（13 用例） | `python -X utf8 -B build\_suite_seg.py v971-tabfloat` | **PASS 13/13** |
| 预检 | `python -X utf8 -B build\_prefire_check.py ops\radius\v971-tabfloat --parent=ops\radius\v870-slim-mech` | **PASS（0 err / 0 warn）**，差分 34 行 |

> `_suite_vec` 的 B 列**真的执行**了新造表（`Adds`/`Cast` 在 `build/research/2dtile/shim2dt.h` 里是真语义实现），
> 覆盖 `n = 256 … 16385` × D=2/3 × fp32/fp16 × k=4…128 × `r=0`/稀疏/稠密/顶满K × `ign` 开/关 ⇒
> 表内容（`n < NB` 的短表 `ntab` 与 `ntab == NB` 的满表两条分支）都被对拍过。
> **shim 没有对齐模型、也没有时序模型** ⇒ 门禁绿对 §6 的真机风险零信息。

---

## 6. 反证条件（什么读数会推翻本包的论证）

0. **c2 也降 ≥ 0.40 µs** ⇒ 推翻 §3.1 的**路由判读**（造表在 c2 上也执行了）。按"判读错误"处理：
   重核 `RadiusRunRange` 的门（`seg`、`bx`、`n>=256`），**不要**把它记成额外收益。
1. **c1 不减反增 ≥ 0.3 µs** ⇒ 说明 PREP.md 里"造表 = 0.80 µs"这一项本身是错的（造表根本不是 0.8 µs 级），
   **要作废的是 PREP.md 的拆分，而不是本路**（本路的指令账仍然成立，只是底数不存在）。
2. **只有 c1 动、c7/c8 不动** ⇒ 说明 `ntab` 是**按格**不同的（c7/c8 的 `n ≥ 2048` 而 c1 的 `n` 很小，
   或反之），那么 §3.1 的"三格同源"要按格重算 `ntab`；机制本身不废。
3. **RE / WA** ⇒ 按 §3.2 附加条款处理（该位置族禁区），并且这是本仓第一次拿到"float ALU 在造表位也不可用"的证据。
4. **Pass 但三格全在噪声内（< 0.15 µs）** ⇒ 说明旧造表在判题机上**本来就不贵**（不是 1.1 µs 级；
   可能是编译器把那个 `ntab/2` 循环折叠了、或 `n` 极小）⇒ 与 §0.1 "1.1 µs 每核造表是硬地板"这一句直接冲突，
   该句必须降级，且**造表向量化第五发永久关闭**。

---

## 7. 叠到当前最优 `v940-c2vec` 的注意事项（给 lead）

`v940-c2vec` 是 **134 063 B**，平台上限 **134 104 B** ⇒ 只剩 **41 B**，而本包 δ = **+130 B**
⇒ **直接叠加会超 89 B，必须先从该包删掉 ≥ 90 B**（最省事的是删同长度的历史注释，注释不影响 codegen）。
本包子步骤是完整独立的 34 行差分，可原样搬到任何 `RadiusGridScan` 同构的包头。

**两者互补，值得叠**：`v940-c2vec` 打的是 **c2**（多批 fp32，走逐查询标量链 ⇒ 见 §3.1，本包对 c2 增益恒 0），
本包打的是 **c1/c7/c8**（三格都进 `RadiusGridScan`）⇒ 十六格子里**没有重叠**，
叠加后理论上 c1/c7/c8 降 + c2 降，互不吃掉。**若 lead 要一发吃四格，这是唯一已知的合法组合。**
⚠️ 叠加后必须重跑五门（两个改动在同一 TU 里，语义词是加法但字节/布局必须重验），
且 `v940` 删注释那 ≥90 B 要单独记一笔"负 delta"，别和本包的 +130 B 混成一个数。
