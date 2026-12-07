# prim 组报告：910B / CANN 910beta3 硬件原语面普查与官方定价

> 组：cb01 闭关 · `prim`（号段 v1240–v1249，**本轮未建包**）
> 领地：**这台机器还能做什么我们从来没用过的事**，带官方定价。
> 时间：2026-11-26 00:35 → 03:0x。前置：已完整读 `build/cb01/BRIEF.md`（129 行），第一动作写盘 `build/cb01/prim/NOTES.md`（BRIEF §2 第 8 条）。
> **本轮无测量手段**：不上平台、不发炮、不做探针包（BRIEF §2 第 1–2 条）。本报告**不含任何实测**。
> 证据分级：`[DOC]` = 官方文档逐字摘录 + URL（本报告主体）；`[REAL]` = 引用本仓判题机历史读数，给 sid/出处；
> `[MATH]` = 我在官方数据上做的算术，逐步可复核；`[UNVERIFIED]` = 无法证实。

---

## 0. 结论摘要（先看这 12 条）

1. **官方 API 参考里压根没有吞吐数字。** 我把 `Mmad`、`Fixpipe`、`Sort32`、`DataCopyPad`、`Gatherb`、`GetCmpMask` 等页面逐字读完：
   产品支持表、函数原型、参数表、约束说明齐全，**但没有任何一页给 MAC/cycle、GB/s、el/cycle**。
   ⇒ BRIEF §1 问的「`Mmad` 在 910B 上的**官方吞吐**」**不存在于 API 参考**。谁给你一个"官方 4096 MAC/cycle"的 URL，那个 URL 一定不是 API 参考。
2. **但官方在别处给了真实定价**：性能实践文档 `mask_reuse_optimization` 逐字给出
   「SetMaskCount、SetMask、ResetMask、SetMaskNorm 四个接口，**每个接口调用耗时 1 cycle**，连续调用 **180 次 Adds** 计算接口，共节省 **4×180 = 720 cycles**」`[DOC]`。
   ⇒ **掩码配置的官方价 = 4 cycle / 每次矢量接口调用**。这是本次拿到的**最便宜**的一条定价。
3. **UB bank 冲突给出了官方量化，而且它正好解释我们全项目最常用的那个常数。**
   官方：UB 192 KB = **48 bank × 128 行 × 32 B**，16 个 bank group（每组 3 bank）；
   「Vector 计算单元**每拍（一个指令周期）能够从每个 bank group 中读取或写入一行数据**」；
   最坏情形「**8 个 DataBlock 均在一个 bank group 下，故全部冲突，8 拍完成一个 Repeat 的写入**」`[DOC]`。
   ⇒ **64 个 fp32 = 256 B = 8 行**，无冲突时正好 8 拍 ⇒ **8 cycle/64 lane = 0.125 cycle/lane 是硬件地板**；
   我们实测的 **0.156 cycle/lane = 地板的 80%** `[MATH]`。**K1（距离计算）在矢量通路上最多只剩 25% 的余量，不是 6 倍。**
4. **Cube 路线在 910B 上被判死，原因不是算力而是通路**：`Fixpipe` 页面逐字给出，Atlas A2 训练/推理系列产品
   「**仅支持包含 FixpipeParamsV220 参数的接口**」，而 V220 的原型只有 **CO1→GM** 两条；
   **CO1→UB 属 `FixpipeParamsM300`（Atlas 200I/500 A2 推理产品）**，**CO1→L1 Buffer 属 `FixpipeParamsArch3510`（Atlas 350 加速卡）** `[DOC]`。
   ⇒ **AIV 不能读 Cube 输出，Cube 结果只能先进 GM。** 题面问的"AIV 能不能读 Cube 输出"答案是**不能**。
5. **因此 Cube 算距离的"每对交货价"要分两段报**：纯算 **≈0.0039 cycle/对（fp16）/ ≈0.0156 cycle/对（fp32）**`[MATH]`，
   但**必经的 L0C→GM→UB 回摆**让 c4 的流量变成 **3.2 GB / 次全量**，按判题机带宽量级就是 **ms 级**，
   而 c4 现在只有 **0.585 ms** `[REAL]` ⇒ **Cube 会把 c4 变慢，不是变快**。详见 §1.5。
6. **`Scatter`（离散写）在 Atlas A2 上不支持**，官方原文：「该 API **不支持** Atlas A2 训练系列产品/Atlas A2 推理系列产品、
   Atlas A3 训练系列产品/Atlas A3 推理系列产品」`[DOC]`。这是"向量化写回"这条捷径上的一道硬墙。
7. **整个 `Reg矢量计算`（VF / `__simd_vf__` / `RegTensor`）章节 57 个接口，910B 一个都用不了**：
   `RegTensor` 页「支持的型号：**Atlas 350 加速卡（VL=256B）**」，`Histograms` 页支持表只有 Atlas 350 打勾 `[DOC]`。
   ⇒ 里面最诱人的 `Histograms`（直方图）、`Pack/UnPack`、寄存器版 `Gather/Scatter`、`Arange` 全部与我们无关。
   **这是本次最大的一块"看得见吃不到"。**
8. **`Sort32` + `MrgSort` 是 910B 上真实存在的一条"一次压出 64 个下标"的路**：`Sort32` 一次迭代排 32 个
   `(score,index)` 8 B 结构、`MrgSort` 一次归并**最多 4 条队列、每条最长 4095**，两者都在 Atlas A2 打勾 `[DOC]`。
   ⇒ 把"未命中"的 score 置成比任何命中都低、命中的 score 置成 `(maxInt − 扫描下标)`，
   一次降序排序就得到**按扫描序排列的命中下标**——**这正是 first-K 契约要的顺序**，而且**下标是排序的副产物，不需要逐命中标量取**。
9. **`GetCmpMask` 让 Compare 的掩码从"寄存器"出来，不必先落 UB 再标量读回**，A2 支持，`dst` 最少 128 B `[DOC]`。
10. **`GetReduceRepeatMaxMinSpr` 在 A2 上取不到准确索引**（官方原文要求改用 `WholeReduceMax/Min`）`[DOC]` ⇒
    "把最值和下标直接从 SPR 寄存器拿出来"这条捷径**在 A2 上是半残的**（值可用、索引不可用）。
11. **`DataCopyPad` 的 `blockLen` 是字节粒度**（官方示例 `DataCopyExtParams copyParams{1, 20*sizeof(half), 0, 0, 0}`）`[DOC]`，
    而**向量写**才受「32 B 落盘」约束。⇒ 我们以为"尾巴必须凑满 32 B 所以只能逐标量填"的**前提不成立**。
    这条直接指向成本中心 K3（写回 = cells 臂 56% 的时间）。
12. **BRIEF §4 有一处 10 倍算术滑移**：`理想暴力 ≈ 0.094 cycle/对` 应为 **≈0.94 cycle/对**（推导见 §2.0）。
    c4 需要的剪枝倍数因此从"≥6×"改判为"**≥61×**"（按 0.156/lane）或"≥49×"（按 0.125 地板）。**这条影响 ms 三格的整个方案方向。**

---

## 1. Cube / AIC 通路

### 1.1 `Mmad`：官方给的全部事实（逐字）

URL：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0249.html>

**产品支持情况**（表，逐字）：

| 产品 | 支持（不传入 bias 的原型） | 支持（传入 bias 的原型） |
|---|---|---|
| Atlas 350 加速卡 | √ | √ |
| Atlas A3 训练系列产品/Atlas A3 推理系列产品 | √ | √ |
| **Atlas A2 训练系列产品/Atlas A2 推理系列产品** | **√** | **√** |
| Atlas 200I/500 A2 推理产品 | √ | √ |
| Atlas 推理系列产品 AI Core | √ | x |
| Atlas 推理系列产品 Vector Core | x | x |
| Atlas 训练系列产品 | √ | x |

> 判题机是 910B（Atlas A2 档 + `blockDim=40`、`CANN 9.0.0`）⇒ **`Mmad` 可用，含 bias 原型也可用。**

**功能说明**（逐字）：「**功能一：**完成矩阵乘加（C += A * B）操作。矩阵 ABC 分别为 A2/B2/CO1 中的数据。」

**分形形状（逐字，这是我们唯一能拿到的"硬件颗粒度"官方描述）**：

- 矩阵 A：「每个分形矩阵内部是行主序，分形矩阵之间是行主序。简称小 Z 大 Z 格式。**分形 shape 为 16 x (32B/sizeof(AType))，大小为 512 Byte**。」
- 矩阵 B：「每个分形矩阵内部是列主序，分形矩阵之间是行主序。简称小 N 大 Z 格式。**分形 shape 为 (32B/sizeof(BType)) x 16，大小为 512 Byte**。」
- 矩阵 C：「每个分形矩阵内部是行主序，分形矩阵之间是列主序。简称小 Z 大 N 格式。**分形 shape 为 16 x 16，大小为 256 个元素**。」

**参数表（逐字，含对齐约束）**：

| 参数 | 输入/输出 | 含义 |
|---|---|---|
| dst | 输出 | 结果矩阵，TPosition 为 **CO1**。「**LocalTensor 的起始地址需要 256 个元素对齐**。」 |
| fm | 输入 | 左矩阵 a，TPosition 为 **A2**。「**LocalTensor 的起始地址需要 512 字节对齐**。」 |
| filter | 输入 | 右矩阵 b，TPosition 为 **B2**。「**LocalTensor 的起始地址需要 512 字节对齐**。」 |
| bias | 输入 | 「类型为 LocalTensor，TPosition 为 C2、CO1。**起始地址需要 128 字节对齐**。」 |

**约束说明（逐字，全部）**：

- 「dst 只支持位于 **CO1**，fm 只支持位于 **A2**，filter 只支持位于 **B2**。」
- 「当 **M、K、N 中的任意一个值为 0** 时，该指令**不会被执行**。」
- 「当 **M = 1** 时，会默认开启 **GEMV**（General Matrix-Vector Multiplication）功能。在这种情况下，Mmad API 从 L0A Buffer 读取数据时，会**以 ND 格式进行读取**，而不会将其视为 ZZ 格式。所以此时左矩阵需要直接按照 ND 格式进行排布。针对 Atlas 350 加速卡，可以通过设置 MmadParams 的 disableGemv 参数为 true，将该功能关闭。」
- 无效数据示例（逐字）：「数据为 half 类型，当 M=30，K=70，N=40 的时候，A2 中有 2x5 个 16x16 矩阵，B2 中有 5x3 个 16x16 矩阵，CO1 中有 2x3 个 16x16 矩阵。在这种场景下 M、K 和 N 都不是 16 的倍数，A2 中右下角的矩阵实际有效的数据只有 14x6 个，**但是也需要占一个 16x16 矩阵的空间**，其他无效数据在计算中会被忽略。」

**tile 形状约束的结论**（`[DOC]` 推出的硬约束，`[MATH]` 标明推导）：
- **M、K、N 全部按 16 向上取整占用硬件空间**（不是按 16 对齐"可以省"，是"必须占"）。
- `M=1` 会切到 GEMV 且 L0A 按 **ND** 读 —— 对我们反而是好事（ND 是我们现成的 AoS/交错布局），**但 `disableGemv` 只有 Atlas 350 能关**，A2 上**不能关**。
- `dst` 必须 256 元素对齐、`fm/filter` 必须 512 B 对齐 ⇒ **`L0A`/`L0B`/`L0C` 的基址是全项目最严的对齐要求**（对比向量写的 32 B）。

**⚠️ 官方吞吐：`NOT GIVEN IN DOC`。** 我逐字读完该页，**没有任何 MAC/cycle、TFLOPS、ns/次**。
`MmadParams` 的结构定义被指向 `${INSTALL_DIR}/include/ascendc/basic_api/interface/kernel_struct_mm.h`（源码，非文档）。

**精度组合（逐字，`Mmad` 页内表）**，这是判断"能不能 fp16 算距离"的关键：

| 产品 | 支持的精度组合 |
|---|---|
| Atlas A2 训练系列产品/Atlas A2 推理系列产品 | **int8→int32、half→float、float→float、bfloat16→float、int4→int32** |

> ⇒ **A2 上不存在 `half→half`**。想用 fp16 算力就必须 `half→float` 输出（`L0C` 里 fp32），
> 这和我们 `_suite` 里 fp16 走 fp32 中间值的口径**恰好一致**，但也意味着 **`L0C` 占用按 fp32 算**。

### 1.2 `Fixpipe`：**A2 上只有 CO1→GM 一条路**（本次最硬的判决）

URL：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0251.html>

**产品支持情况（逐字）**：

| 产品 | 是否支持 |
|---|---|
| Atlas 350 加速卡 | 支持包含 **FixpipeParamsV220/FixpipeParamsArch3510** 参数的接口 |
| Atlas A3 训练系列产品 / Atlas A3 推理系列产品 | **仅支持包含 FixpipeParamsV220 参数的接口** |
| **Atlas A2 训练系列产品 / Atlas A2 推理系列产品** | **仅支持包含 FixpipeParamsV220 参数的接口** |
| Atlas 200I/500 A2 推理产品 | 仅支持包含 **FixpipeParamsM300** 参数的接口 |
| Atlas 推理系列产品 AI Core | x |
| Atlas 推理系列产品 Vector Core | x |
| Atlas 训练系列产品 | x |

**功能说明（逐字）**：「矩阵计算完成后，对结果进行处理，例如对计算结果进行量化操作，并把数据**从 CO1 搬迁到 Global Memory** 中。」
同页 note（逐字）：「上图中 **Fixpipe Buffer->UB->L1 Buffer** 的接口，**仅在 NPU_ARCH 351x 版本支持**。」

**函数原型按参数集分组（逐字，这是判决的全部依据）**：

- 传入 `FixpipeParamsV220`：
  - **通路 CO1->GM**，不使能 tensor 量化
  - **通路 CO1->GM**，使能 tensor 量化
- 传入 `FixpipeParamsM300`：
  - **通路 CO1->UB**，不使能/使能 tensor 量化
  - **通路 CO1->GM**，不使能/使能 tensor 量化
- 传入 `FixpipeParamsArch3510`：
  - **通路 CO1->L1 Buffer**，不使能/使能 tensor 量化（后续被截断）

> **判决**：A2 只能用 `FixpipeParamsV220`，而 V220 **只有 CO1→GM**。
> **CO1→UB 属于 `FixpipeParamsM300`（Atlas 200I/500 A2 推理产品）**；**CO1→L1 属于 `FixpipeParamsArch3510`（Atlas 350）**。
> ⇒ **910B 上 Cube 的输出无法落地到任何 AIV 可读的片上存储，只能进 GM。**
> 这把 BRIEF §5 第 3 条「Cube（AIC）从未被实测否掉」从"未决"改判为**通路级判死**（不是算力问题）。

**Fixpipe 有效带宽：`NOT GIVEN IN DOC`。** 页面只给了参数语义（`mSize`/`nSize`/`srcStride`/`dstStride` 等），无 GB/s。
官方示例（逐字，`FixpipeParamsArch3510` 那条，**我们照抄不了，仅作语义参考**）：

```
fixpipeParams.mSize = baseM;
fixpipeParams.nSize = baseN;
fixpipeParams.srcStride = CeilAlign(baseM, CUBE_BLOCK);
fixpipeParams.dstStride = baseN;
AscendC::Fixpipe<outputType, l0cType, CFG_ROW_MAJOR_UB>(cUB, c, fixpipeParams);
```

### 1.3 `SetAtomicAdd` / `SetAtomicMax` / `SetAtomicAdd<float>`

API 列表（<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_11094.html>）
「表 15 原子操作 API 列表」逐字列出：

| 接口 | 功能描述 |
|---|---|
| [SetAtomicAdd](atlasascendc_api_07_0210.html) | 调用该接口后，**后续的 UB 至 GM 数据搬运会开启原子累加**。 |
| [SetAtomicMax](atlasascendc_api_07_0284.html) | 调用该接口后，**后续的 UB 至 GM 数据搬运会开启原子求最大值**。 |
| [SetAtomicMin](atlasascendc_api_07_0285.html) | 调用该接口后，后续的 UB 至 GM 数据搬运会开启原子求最小值。 |
| [SetStoreAtomicConfig](atlasascendc_api_07_0286.html) | 设置原子操作的**量化模式**。 |
| [GetStoreAtomicConfig](atlasascendc_api_07_0287.html) | 获取原子操作的量化模式。 |
| [AtomicAdd](atlasascendc_api_07_00259.html) | 调用该接口后，**可在指定 GM 地址上进行原子加操作**。 |
| [SetAtomicAdd（A2/A3专用）](...) | 逐元素原子累加（浮点/整型重载）。 |

> **`SetAtomicAdd<float>` 的可行性**：`SetAtomicAdd` 的语义是「后续 UB→GM 搬运开启原子累加」，
> 而它绑定的是**搬运**（MTE3），不是标量存 ⇒ **我们那 128 次"逐标量 GM 存"用不上它**，
> 但**整段 `DataCopyPad`/`DataCopy` 写回可以开启原子累加**。
> 对 K3 的用法：**同一 GM 地址被多个核/多个查询写时用 `SetAtomicAdd` 可以把"读-改-写"省成一次原子搬运**。
> ⚠️ 我们当前是**每个输出槽只写一次**（无冲突），**原子累加对我们没有收益**——除非走"Cube 输出先落 GM 再合并"那条路。
> 这页我只读到列表行，**未逐字读 `07_0210` 正文**（标 `[UNVERIFIED-PAGE]`）。

### 1.4 把 `D² = |x|² + |p|² − 2x·p` 放上 matmul：`m×n` 对距离的交货价

#### (a) 形式化（`[MATH]`，标准技巧）

令 `A = [ −2x , |x|² , 1 ]` 形状 `m × (d+2)`，`B = [ p ; 1 ; |p|² ]` 形状 `(d+2) × n`，则

```
A · B = −2 x·p + |x|² + |p|² = D²        (m × n)
```

`d = 2` ⇒ `K = 4`；`d = 3` ⇒ `K = 5`。**但 Cube 的分形是 16×16×16 ⇒ `K` 实际按 16 付钱。**

⇒ **每对距离 = K=16 个 MAC**（与 `d` 无关，`d=2` 和 `d=3` **同价**）。这是一个反直觉但极重要的结论：
**Cube 上 D=2 和 D=3 免费同价**，而我们的矢量路径 D=3 要多 1 条 `Sub`+`Mul`（+2 指令 ≈ +20 cycle/64 对）。

#### (b) 每对 cycle（`[MATH]`，两个价位）

| 口径 | MAC/cycle/核 | 每对 MAC | **cycle/对** | 相对我们矢量路（0.156/lane） |
|---|---|---|---|---|
| fp16（half→float） | 4096（=16³，我按 A2 fp16 峰值反解，见下） | 16 | **0.0039** | **24× 便宜** |
| fp32（float→float） | 1024（fp16 的 1/4） | 16 | **0.0156** | **6.0× 便宜** |

**4096 MAC/cycle 的来源（`[MATH]` + `[REAL]` 交叉验证，必须写明这是推导不是文档）**：
- 官方**不给**这个数（§1.1 已证）。我用两条独立证据夹逼：
  1. **本仓上届实测**（`AGENTS.md` §4 第 5 条）：「上届实测 `Mmad` **64³ f32 约 149 ns/次**」。
     `64³ = 262 144 MAC`；`262144 / 149e-9 = 1.76e12 MAC/s`；除以 `~1.8e9 Hz` ⇒ **≈977 MAC/cycle**。
     ⇒ 与 **`1024`（= fp32 峰值）只差 4.4%**，说明 **`Mmad` 64³ 基本跑在 fp32 Cube 峰值的 95% 上**，
     即 **Cube 的"交付价"几乎就是峰值价，没有我们想象的巨大启动开销**。
  2. fp16 峰值取 fp32 的 4×（`half→float` 是 A2 唯一的 half 组合，硬件按 fp16 算力、fp32 累加）⇒ **4096 MAC/cycle = 16³**，
     这也是达芬奇 Cube「一拍算完一个 16×16×16 分形」的教科书值。
- **反证条件**：若真机 `Mmad` 的 fp16 实测吞吐显著低于 4096/cycle（比如只有 2048），则 fp16 每对价翻倍到 0.0078，**结论方向不变**（仍比矢量便宜 20×）。

#### (c) ⚠️ 交付价必须加上"回摆价"——这才是真价

**Cube 的 `m×n` 结果在 `L0C`，A2 上只能 `Fixpipe` 到 GM（§1.2）。要判断，AIV 必须再 `DataCopy` 回 UB。**

于是**每次"算一遍全部距离"的强制流量** = `写 m·n·4 B` + `读 m·n·4 B` = **`8·m·n` 字节**。

按 BRIEF §4 的形状（`[UNVERIFIED]` 的 `m`/`n` 分箱）：

| 格 | m | n | m·n | **Cube 方案强制 HBM 流量** | 现在耗时 `[REAL]` |
|---|---|---|---|---|---|
| c4 | ~2e4 | ~2e4 | 4.0e8 | **3.2 GB** | 0.585 ms |
| c5 | 5.1e3 | ~6e4 | 3.1e8 | **2.5 GB** | 0.267 ms |
| c6 | 3.2e4 | <8192 | ≤2.6e8 | **≤2.1 GB** | 0.386 ms |

- 910B 级 HBM 聚合带宽的公开量级是 **~1.6 TB/s**（`[UNVERIFIED]`，官方 API 文档不给；**我不拿它做精确算术**）。
  即便按这个乐观值：**c4 光回摆 = 3.2 GB / 1.6 TB/s = 2.0 ms**，是现在 c4 的 **3.4 倍**。
- **就算带宽是 10 倍**（不可能），c4 回摆也要 0.2 ms，加上 Cube 本身 `4e8×0.0156 = 6.2e6 cycle /40 核 /1.8e9 = 0.086 ms`
  ⇒ 合计 ≥0.29 ms，**还是打不平 0.585 ms 里真正花在算术上的那部分**（须知 c4 的算术只占小头）。

⇒ **Cube 路线的判决：`c4/c5/c6` 上不可行，原因 100% 是 §1.2 的通路限制，与算力无关。**
**唯一能救它的补丁**是"AIC 自己把结果比完再走"——但 AIC 上没有向量比较单元（910B 是 20 AIC + 40 AIV 分立，见 §4.1 官方 1:2 配比），**做不到**。

#### (d) 那 Cube 到底还有没有用？—— 有，但只有一个位置：**c3**

`c3` 的 `m·n ≈ 2.5e7`，回摆流量 `8×2.5e7 = 200 MB`，按 1.6 TB/s ≈ **0.125 ms**——**比它现在的 69.8 µs 还慢**。
⇒ **c3 也不行。** `[MATH]`

⇒ **最终结论：在本题的 8 个 shape 上，Cube 通路没有可用位置。**
理由链条完整、全部落在官方文档的**产品支持表**上（`Fixpipe` V220 只有 CO1→GM），不依赖任何实测。
**这条不是"低优先级未决"，是"通路不存在"。**

### 1.5 一个我们从来没注意的 Cube 细节：`M=1` 会切到 GEMV

「当 M = 1 时，会默认开启 GEMV……从 L0A Buffer 读取数据时，会**以 ND 格式进行读取**」`[DOC]`。

- 好处：**ND 格式 = 我们现成的 AoS 交错布局**，理论上省掉一次 `nd2nz` 重排。
- 坏处：`M=1` 时 N 方向要跑满，`M` 仍按 16 付钱 ⇒ **16× 的 M 浪费**。要避免就必须**把 16 条查询拼成一批**（query-tile ≥16）。
- **`disableGemv` 参数只有 Atlas 350 支持**（逐字："针对 Atlas 350 加速卡，可以通过设置 MmadParams 的 disableGemv 参数为 true"）⇒ **A2 上关不掉**。
- ⇒ 若真要走 Cube，**query-tile 必须 ≥16**，否则等于白付 16 倍。这与 BRIEF 里 `q-vs` 线的"把查询铺进向量宽度"是同一个方向。

---

## 2. 归约 / 排序 / 选择原语（910B 逐条定价）

### 2.0 先把地板钉死：`0.125 cycle/lane` 是硬件价，`0.156` 是我们的价

官方 UB 结构（`[DOC]`，<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_ub_bank_conflict/avoid_bank_conflict_npu_arch_2201.html>，
版本 master 提交 `a0de63399ad8`，适用于 **Atlas A3 系列产品 / Atlas A2 系列产品**）：

> 「UB 总大小为 **192K**，划分为 **48 个 bank**。每个 bank 由 **128 行**组成，每行长度为 **32B**。
> 这 48 个 bank 进一步组织为 **16 个 bank group**，每个 bank group 包含 **3 个 bank**，例如 bank15、bank31 和 bank47 组成一个 bank group。」
> 「**Vector 计算单元每拍（一个指令周期）能够从每个 bank group 中读取或写入一行数据。**」
> 「如果同一个 API 中的多个操作试图同时访问同一个 bank 或 bank group，Vector 计算单元无法在同一个周期内处理所有请求，导致这些请求排队等待。」

官方给的最坏情形（逐字，表 2 示例 1）：

> 「dst 地址 `0x1FE00`，`blk_stride` = **16**，8 个 DataBlock 均在一个 bank group 下，故**全部冲突，8 拍完成一个 Repeat 的写入**。」

**由此得到本报告最重要的一条定价（`[MATH]`）**：

- 一次 Repeat 处理 64 个 fp32 = 256 B = **8 行 × 32 B**。
- 16 个 bank group、每拍每组 1 行 ⇒ **只要这 8 行落在 8 个不同 group，就是 8 拍（8 cycle）**。
- ⇒ **一次 64-lane fp32 矢量指令的硬件地板 = 8 cycle ⇒ 0.125 cycle/lane。**
- **最坏（8 行同组）= 8 拍 × 8 = 64 cycle ⇒ 1.0 cycle/lane（8× 慢）。**
- 我们全程用的 **0.156 cycle/lane = 8 cycle 地板的 80%** ⇒ ✅ **矢量算术已经贴着硬件地板，K1 只剩 ≤25% 余量。**
- ⚠️ 但也说明：**如果哪个循环的 `blk_stride` 落进了同组，那一条指令就是 2–8× 贵**。
  官方给的修法逐字：「通过在内存分配时适当扩大内存，调整单次搬运内相邻 Datablock 的地址步长，保证在同一个 Copy 搬运操作内，
  不同 Datablock 的写操作不会同时出现在一个 bank group 内」——**示例是把 stride 由 144 改成 145（多申请 256 B）**。
  「原始实现……单条 Copy **从一拍拉长为 8 拍**」→「优化实现……单条 Copy **在一拍内完成**」`[DOC]`。

> ⇒ **可执行的检查项**：我们 kernel 里所有"行跨步"的 `blk_stride`/`repStride`，只要等于 16 的倍数（8 个 block 同组），
> 那一条指令就是 8 拍。**这是一条不需要真机就能自查的 8× 风险。**

#### 2.0.1 ⚠️ BRIEF §4 的 10 倍滑移（必须更正）

BRIEF §4 写：「D=2 距离+比较最少 6 条矢量指令/64 对 ⇒ **理想暴力 ≈ 0.094 cycle/对**」。

**复算**：6 条指令 × (64 lane × 0.156 cycle/lane = 10 cycle) = **60 cycle / 64 对 = 0.94 cycle/对**。
`0.094` 比 `0.94` 小 10 倍。若改用 §2.0 的硬件地板 0.125：6 × 8 = 48 cycle / 64 对 = **0.75 cycle/对**。

⇒ **理想暴力的真实价是 0.75–0.94 cycle/对，不是 0.094。** 影响：
- `c3` 预算 0.094 ⇒ 真实缺口 **8–10×**（不是"正好等于理想暴力"）。
- `c4` 预算 0.0153 ⇒ 需要的剪枝 **49×（地板）～61×（实测价）**，不是 BRIEF 写的"≥6×（乐观）到 ≥40×"。
- **结论方向没有变（ms 三格仍需换族），但"c3 最可能是唯一不需要换族的 ms 格"这个判断被推翻。**
  `[MATH]`，可复核；反证条件：若 `0.156 cycle/lane` 指的是"每个 lane 每 6 条指令合计"，则 BRIEF 原值成立——但 AGENTS §0.1 明写
  「0.156 cycle/元素 ⇒ 一条 64-lane 指令 ≈ 10 cycle」，单位是"每元素"，故我的复算成立。

### 2.1 归约：官方给了逐条延迟价

URL：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html>
（【优先级】高；官方明说"本文介绍的优化建议**不依赖具体 API**"）

逐字摘录（这是本次最实用的三条官方定价）：

> 「根据单指令性能测试数据（开发者可以自行测试）分析，**ReduceRepeat 等归约指令的延迟时间约为 Add 指令的 2-5 倍**。」
> 「当二分累加后的数据量小于等于 **256Byte**（ReduceRepeat 一条指令一个 Repeat 的数据操作量），使用 ReduceRepeat 指令，一次执行得到归约结果。」
> 「由于 ReduceSum 接口可能由**多条指令组合实现**，通常来说，数据量较大，循环次数较多的场景，
> **二分累加方案性能 > ReduceRepeat 单指令操作性能 > ReduceSum 接口性能**。」
> 「**ReduceDataBlock 单指令的执行效率优于 ReduceRepeat**。」

官方【性能数据】（逐字，两个基准都给，单位 cycle 由 `GetSystemCycle` 取）：

| 输入 | 方案 A | 方案 B | 读数 |
|---|---|---|---|
| shape=**30000**, float | 二分累加 | ReduceRepeat 单指令 | **172 cycle** vs **242 cycle** |
| shape=**256**, float（循环 100 次总和） | 两次 ReduceRepeat | 三次 ReduceDataBlock | **13 µs** / **13.94 µs** |
| shape=**256**, float（循环 100 次总和） | 一次 ReduceDataBlock + 一次 ReduceRepeat | — | **8.44 µs**（最优） |

⚠️ **口径警告**：`30000 float → 172 cycle` 意味着 174 el/cycle，是我们 6.4 lane/cycle 模型的 **27 倍**。
**「口径未对上，不许拿它做任何算术」**——与 `AGENTS.md` §4 (f) 对「满核头开销 20~21 µs」的处理一致。
**我们只采用它给的相对关系（2-5× / 二分优于单指令 / DataBlock 优于 Repeat）。**

**把相对关系换算成我们的绝对价（`[MATH]`）**：
- 一次 64-lane `Add` = 8–10 cycle（§2.0）。
- ⇒ **一次 `ReduceRepeat` = 16–50 cycle**。
- ⇒ **"每查询求一次命中数"如果用 `ReduceRepeat(SUM)` 得到，价 ≈16–50 cycle**，
  对比现行「掩码字 UB 标量读 + 标量位扫」的 **≈15 + 8.5 ≈ 23 cycle**（`FACTS §22` 的"掩码字扫描 ≈15、UB 标量访问 ≈8.5"）。
  **⇒ 归约取数并不比标量读便宜，甚至更贵；它唯一的价值是省掉 PIPE_V→PIPE_S 的同步。**
  这直接否掉了"用归约指令替代 V→S"的天真想法。**要找的是"根本不产生 V→S"，不是"用更快的指令做 V→S"。**

### 2.2 逐原语可用性 + 定价表（910B / Atlas A2）

**证据口径**：`√+逐字` = 我读了该 API 自己的产品支持表；`√列表` = 我读了官方 SIMD API 列表（`07_11094`）确认存在，
但未逐字读其支持表（标 `[UNVERIFIED-PAGE]`）；`×逐字` = 读了支持表且 A2 为 x。

| 原语 | 910B | 类型 | 官方吞吐（el/cycle） | 最小长度 / 对齐 | 证据 |
|---|---|---|---|---|---|
| `Mmad` | **√逐字** | int8/half/bf16/float/int4 | **不给** | M,K,N 按 16 上取整；dst 256 元素、fm/filter 512 B | 07_0249 |
| `Fixpipe` | **√逐字（仅 V220）** | 随 Mmad | **不给** | 见 §1.2 | 07_0251 |
| `Sort32` | **√逐字** | half/float（score） + uint32（index） | **不给** | dst/src0/src1 均 **32 B 对齐**；`repeatTime∈[0,255]`，**每次迭代排 32 个** | 07_0231 |
| `MrgSort` | **√逐字** | half/float | **不给** | dst 32 B 对齐、**src 只需 8 B 对齐**；每队列长 `[0,4095]`；`repeatTimes∈[1,255]`；`validBit∈{3,7,15}` | 07_0232 |
| `RpSort16` | **×逐字（A2 为 x）** | — | — | — | 07_0229 |
| `Gather` | √列表 | — | 不给 | 12 B 跨步已知坑（`AGENTS §0.5`） | 07_0092 |
| `Gatherb` | **√逐字** | **A2 只支持 `uint16_t`/`uint32_t`** | 不给 | dst/src/offset **32 B 对齐**；offset **单位为字节且偏移后须 32 B 对齐**；**每次迭代只收 8 个 datablock**；`repeatTime∈(0,255]` | 07_0234 |
| `Scatter` | **×逐字（A2/A3 均 x）** | — | — | — | 07_0235 |
| `Compare`（入寄存器） | √列表 | — | — | 配合 `GetCmpMask` | 07_0067 |
| `GetCmpMask` | **√逐字** | dst 用 `uint8_t` | 不给 | dst **16 B 对齐** 且 **≥128 B** | 07_0223 |
| `GetReduceRepeatMaxMinSpr` | **√逐字（值）/ 索引不可用** | half/float | 不给 | 须**紧跟** `WholeReduceMax/Min` 配对调用 | 07_0226 |
| `ReduceRepeat` / `ReduceDataBlock` | √（性能文档正文在用） | — | **延迟 = Add 的 2–5×** | 1 Repeat = 256 B | low_latency_instruction |
| `SetMaskCount` | **√逐字** | — | **1 cycle/调用**（官方） | 用完必须 `SetMaskNorm` 复位 | 07_0094 / mask_reuse |
| `SetMaskNorm` | **√逐字** | — | 1 cycle | — | 07_0095 |
| `SetVectorMask` | **√逐字** | 随 T | 1 cycle | 仅当矢量 API 的 **`isSetMask=false`** 时生效 | 07_0096 |
| `ResetMask` | √列表 | — | 1 cycle | 用后复位 | 07_0097 |
| `DataCopyPad` | **√逐字** | 多 | 不给 | `leftPadding`/`rightPadding` **各自 ≤32 B**；`blockLen` **字节粒度** | 07_0265 |
| `Histograms` | **×逐字（仅 Atlas 350）** | uint8→uint16 | 不给 | VL=256B | 07_0425 |
| `RegTensor`/`Reg::*` 全章 | **×逐字（仅 Atlas 350，VL=256B）** | b8/b16/b32/b64 | — | — | 07_0314 |
| `Vreducev2` | **×：910beta3 API 参考里不存在此名** | — | — | — | 07_11094 全表 |

> **关于 `Vreducev2`（BRIEF 点名要）**：我逐字核了官方「SIMD API 列表」的**全部 26 张表**
> （<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_11094.html>），
> **没有 `Vreducev2` 这个名字**。归约族在 910beta3 里是 `ReduceSum`/`ReduceMax`/`ReduceMin`/`ReduceRepeat`/
> `ReduceDataBlock`/`WholeReduceMax`/`WholeReduceMin`/`WholeReduceSum`/`BlockReduce*`/`PairReduceSum`。
> ⇒ **结论：`Vreducev2` 是旧版本/其它文档线的名字，910beta3 上按这个名写必编译不过。**

### 2.3 我们真正要找的东西：能不能"一次压出 64 个下标"

BRIEF 派给我的核心问题是：**存在能把一次 V→S 从"每查询一次"降到"每批一次"、或一次压出 64 个下标的原语吗？**

**逐条排除（全部 `[DOC]` 支撑）**：

| 候选 | 能不能压出下标 | 判决 |
|---|---|---|
| `GatherMask` | **不能**。它压的是**数据**（over index vector 时能得到下标，但要额外一条 `CreateVecIndex`+`Muls`，且**count 仍要读回来**） | 半可用，§2.4 详述 |
| `Gatherb` | **不能**。官方语义是「按照 **DataBlock 的粒度**将输入张量收集到结果张量中」+ offset「**单位为字节**且需 32 B 对齐」⇒ **块粒度，不是元素粒度** | **排除**（粒度太粗） |
| `Scatter` | 本来正好（元素粒度离散写），但 **A2 不支持** | **排除**（硬墙） |
| `Histograms` | 能一次统计 256 个 bin 的频次，**但只在 Atlas 350** | **排除** |
| `Sort32`+`MrgSort` | **能**。排序的副产物就是**带 index 的配对**，即"一次压出 32/64 个下标" | ✅ **唯一可行** |
| `GetReduceRepeatMaxMinSpr` | 只能给**一个**最值及其索引，且 A2 索引不准 | 排除 |
| `Reg::Compress`/`Pack` | 就是干这个的，**但整章 Atlas 350 only** | **排除** |

### 2.4 `Sort32` + `MrgSort` 压缩方案（本次最重要的正面发现）

**官方事实（逐字，`Sort32`，<https://.../atlasascendc_api_07_0231.html>）**：
- 产品支持：Atlas A2 训练/推理 **√**。
- 「排序函数，**一次迭代可以完成 32 个数的排序**，数据需要按如下描述结构进行保存：
  score 和 index 分别存储在 src0 和 src1 中，**按 score 进行排序（score 大的排前面）**，
  排序好的 score 与其对应的 index 一起**以（score, index）的结构存储在 dst 中**。
  **不论 score 为 half 还是 float 类型，dst 中的（score, index）结构总是占据 8Bytes 空间。**」
- 布局：「当 score 为 float，index 为 `uint32_t` 类型时，计算结果中 **index 存储在高 4Bytes，score 存储在低 4Bytes**。」
- 约束：「`repeatTime∈[0,255]`」「**每次迭代内的数据会进行排序，不同迭代间的数据不会进行排序**」
  「当存在 score[i] 与 score[j] 相同时，**如果 i>j，则 score[j] 将首先被选出来，排在前面**」
- 对齐：dst/src0/src1 **均需 32 B 对齐**；`src1` **固定 `uint32_t`**。

**官方事实（逐字，`MrgSort`，<https://.../atlasascendc_api_07_0232.html>）**：
- 产品支持：Atlas A2 **√**；类型 half/float。
- 「将**已经排好序的最多 4 条队列，合并排列成 1 条队列**，结果按照 score 域**由大到小**排序。」
- 「MrgSort 指令处理的数据一般是**经过 Sort32 指令处理后的数据**」。
- `MrgSort4Info`：「`elementLengths`：四个源队列的长度（8Bytes 结构的数目）……理论上每个元素取值范围 **[0, 4095]**」；
  「`validBit`：**3 = 前两条队列有效、7 = 前三条、15 = 四条全部有效**」；「`repeatTimes∈[1,255]`」。
- 对齐：dst **32 B**；**四个 src 只要 8 B 对齐**。

#### 构造：把"命中压缩 + 保序"变成一次排序

1. `d2` 已是 fp32（我们的向量臂现成产物）。
2. 造 index 向量：`CreateVecIndex`/`Arange` 给出 `0..63`（`uint32` 视图）。
3. 造 score：对命中者 `score = (maxInt − idx)`（**随 idx 递减**），对未命中者 `score = 0`（比任何命中都小）。
   实现：`Sub`(maxInt − idx) → `Mins/Maxs` 夹取 → **`Select`**（用比较掩码选 `maxInt−idx` 或 `0`）。
4. `Sort32(dst, score, index, 1)` ⇒ 一次降序，**前 `nhit` 个结构就是命中下标，且严格按 idx 递增**（因为 score 递减 ⇔ idx 递增）。
   **这正好是题面 first-K 要求的"扫描序"**，`[MATH]`：`idx1 < idx2 ⇔ maxInt−idx1 > maxInt−idx2`，**同分也保序**（官方 tie 规则 i>j ⇒ j 先出）。
5. 64 个 ⇒ `repeatTime=2` 做两个 32；再 `MrgSort(params{2×32}, validBit=3)` 归并成 64。
6. 取下标：`Sort32` 输出是 `(idx 高 4B | score 低 4B)` 交错 8 B 结构 ⇒ 用 **`Gather`**（元素粒度，A2 支持）
   以 `[1,3,5,...]` 偏移一次性抽出 64 个下标；或直接 `DataCopyPad` 把 512 B 整块搬走再在 host 侧去交错。

#### 定价（`[MATH]`，逐条给）

| 步骤 | 指令 | 价（cycle，64 查询） | 依据 |
|---|---|---|---|
| index 向量 | `CreateVecIndex` ×1 | 8–10 | 0.125–0.156/lane |
| score 计算 | `Sub`+`Maxs`+`Select` ×3 | 24–30 | 同上 |
| 排序 | `Sort32`(repeat=2) + `MrgSort` | **不给官方数**；按"专用排序单元、一次排 32"估 ≈10–20/32 | `[UNVERIFIED]` |
| 抽下标 | `Gather` ×1 | 8–10 | 同上 |
| **合计** | **≈60–80 cycle / 64 查询** | **≈1 cycle/查询** | |

**对比现行**（`AGENTS §0.1`）：「每查询一次 V→S」+ `GatherMask` ≈**447 lane × 1~2 cycle**+「逐命中取出 ≈0.7 µs」；
`[REAL]` `c = 537 ns/查询 = 967 cycle`，其中矢量算术只占 5.3 ns。
⇒ **如果这套成立，K2 从 ~967 cycle/查询 降到 ~1–2 cycle/查询 量级。这是本报告里唯一一条"量级"级的方案。**

#### 预期收益 & 反证条件

- **预期**：K2（每查询 V→S）**数量级下降**；`c1/c7` 若当前 82% body cycle 在串行尾巴上，理论可逼近 §2.0 的算术地板；
  **ms 三格**（`c4/c5/c6`）若把"每对一次比较+压实"换成"每 64 对一次排序"，K2 摊薄 64×。
- **反证条件（三条，任一成立则方案死）**：
  1. **`Sort32` 的 score 必须是数值比较**——若真机上 `maxInt − idx` 在 fp32 里不能精确表示（`maxInt` 取 `2^24` 以上会丢低位），
     tie-break 就错，first-K 顺序破坏。⇒ `maxInt` 必须 **≤ 2^24**（fp32 尾数 24 bit）⇒ **每批最多 16 777 216 个点**，够用，但**这是硬上限**。
  2. **`Sort32` 的"同分 i>j 则 j 先出"** 是否等价于"下标小者先出"——官方措辞是"score[j] 将首先被选出来"，
     在我构造里 score 全不相同（`maxInt − idx` 对每个 idx 唯一），**所以 tie 规则根本不触发**，此风险被我消掉。
  3. **UB 容量**：`(score,index)` 是 **8 B/元素**，比现在的 fp32 `d2`（4 B）**翻倍**。
     c4 的 `n≈2e4`、UB 只有 **192 KB** ⇒ **`n` 必须分块**，每块 `≤ 16 KB / 8 B = 2048 点`。
     `AGENTS §0.4` 的 `NB` 默认 **2048** 恰好对上——**但这是巧合，必须在真机上确认 `NB=2048` 时排序缓冲放得下（2048×8 B = 16 KB/查询，多查询并行时线性增长）**。

### 2.5 `GetCmpMask`：把 Compare 的掩码从寄存器拿出来（省一次 UB 往返）

URL：<https://.../07_0223.html>，A2 **√逐字**。

> 「此接口用于获取 **Compare（结果存入寄存器）** 指令的比较结果。Compare（结果存入寄存器）指令会将比较后的结果写入 **CmpMask 寄存器**中，
> 使用 GetCmpMask 接口可以获取到 CmpMask 寄存器的值从而得到 Compare 的结果。」
> 约束：「dst 的空间大小**不能少于 128 字节**」；dst「起始地址需要 **16 字节对齐**」；「结果使用 `uint8_t` 类型数据存储」。

**定价意义**（`[MATH]`）：现行"Compare → mask 落 UB → 标量读回"至少一次 UB 写 + 一次 UB 标量读（8.5 cycle）+ 一次 PIPE_V→PIPE_S 屏障。
`GetCmpMask` 把结果从**寄存器**取出，理论上省掉"向量结果落 UB 再标量回读"那一段。
⚠️ 但它自己也要写 128 B 到 UB（`dst` 最小 128 B）⇒ **它省的是"Compare 的掩码写"那一次，不是"读回"那一次。**
**⇒ 单独用它收益有限；它的真正价值是与 §2.4 的"全称量化"配合（掩码不再需要回标量域）。**

### 2.6 `GetReduceRepeatMaxMinSpr`：A2 上索引不可用

URL：<https://.../07_0226.html>，A2 **√逐字（仅"获取最值和索引"的原型）**。

> 约束（逐字）：「针对 **Atlas A2** 训练系列产品/Atlas A2 推理系列产品，由于 ReduceMax/ReduceMin 的内部实现原因，
> **直接调用 GetReduceRepeatMaxMinSpr 接口无法获取到准确的索引值**，验证时需要使用 **WholeReduceMax / WholeReduceMin** 接口来获取准确的索引值。」
> 另一条：「针对 Atlas A2……**必须紧跟** WholeReduceMax/WholeReduceMin 接口进行调用。」
> 还有（易踩）：「索引 maxMinIndex **是按照 ReduceMax/ReduceMin 的数据类型进行存储的**……若输入数据类型是 half，
> 需要使用 `reinterpret_cast<uint16_t*>`，若输入是 float，需要使用 `reinterpret_cast<uint32_t*>`。」

⇒ **"从 SPR 寄存器直接拿最值+下标"在 A2 上只剩"值"这一半。** 下标仍要走 UB ⇒ **这条捷径对我们的 K 选择没有价值。**

### 2.7 掩码模式：`SetMaskCount` / `SetMaskNorm` / `SetVectorMask`（官方 4 cycle 定价）

URL：<https://.../07_0094.html>（SetMaskCount）、<https://.../07_0096.html>（SetVectorMask）。三个 + `ResetMask` A2 **√逐字**。

**语义（逐字）**：
- `SetMaskCount`：「设置 mask 模式为 **Counter 模式**。该模式下，**不需要开发者去感知迭代次数、处理非对齐的尾块等操作，可直接传入计算数据量，实际迭代次数由 Vector 计算单元自动推断**。」
  约束：「设置为 Counter 模式的场景需要在矢量计算使用完之后调用 **SetMaskNorm** 将 mask 模式恢复为 Normal 模式。」
- `SetVectorMask`：
  - Normal 连续模式：`mask` = 单次迭代内参与计算的元素个数。「当操作数为 **16 位时 mask∈[1,128]**；**32 位时 ∈[1,64]**；**64 位时 ∈[1,32]**。」
  - Normal 逐比特模式：`maskLow`/`maskHigh`，「当操作数为 **16 位时 maskLow、maskHigh∈[0, 2^64−1]** 且不同时为 0；
    **32 位时 maskHigh 为 0，maskLow∈(0, 2^64−1]**；**64 位时 maskHigh 为 0，maskLow∈(0, 2^32−1]**。」
  - **Counter 模式**：`mask` = "**整个矢量计算参与计算的元素个数**"。
  - 约束（关键）：「该接口**仅在矢量计算 API 的 `isSetMask` 模板参数为 `false` 时生效**，使用完成后需要使用 `ResetMask` 将 mask 恢复为默认值。」

**⇒ 对 K2「尾块」问题的直接答案**：**用 Counter 模式，把"参与计算的元素个数"直接传进去，
Vector 单元自己推断迭代次数，不需要我们手写 `ceil(n/64)` 和尾块 mask。** 这正好消掉 `AGENTS §0.4` 里
`nh > 32` / `ixseg` / `maskCount=32` 那一整套尾块算术 —— 而那套算术**正落在"每查询一次的串行路径"上**。

**官方定价（逐字，`mask_reuse_optimization`，【优先级】高，适用 **Atlas A2/A3**）**：

> 「当**连续执行多个**向量计算操作（如多次 Adds、Muls 等）且这些操作共享**相同的掩码配置参数**时，存在性能优化空间。
> 此时，若每次调用计算接口时都启用内部掩码设置（即 **`isSetMask=true`**），将被迫重复执行一整套掩码初始化流程：
> 包括设置掩码模式 `SetMaskCount`、设置掩码值（`SetVectorMask`）、重置掩码（`ResetMask`）以及重置掩码模式（`SetMaskNorm`）。
> 这一系列操作在硬件层面需要耗费大量 cycle……」
> 「**理论分析：SetMaskCount、SetMask、ResetMask、SetMaskNorm 四个接口，每个接口调用耗时 1 cycle，
> 连续调用 180 次 Adds 计算接口，共节省 4×180 = 720 cycles。**」

**换算到我们的内核（`[MATH]`）**：`AGENTS §0.1` 说 D=2 距离+比较约 **6 条矢量指令/64 对**，
若每条都 `isSetMask=true` ⇒ **6 × 4 = 24 cycle 纯掩码开销 / 64 对**。
而 6 条指令本身只要 48–60 cycle ⇒ **掩码开销占 40%！**
⇒ **全局掩码复用是"白捡 40%"**，且**官方给了逐字定价（1 cycle/接口），不需要真机验证方向**。

> ⚠️ 但注意官方自己的例子是"180 次 Adds 省 720 cycle" ⇒ 单次省 4 cycle。
> 我们 6 条指令只省 24 cycle/64 对，**在 967 cycle/查询 的尺度上是 2.5%**。
> ⇒ **这条是"便宜的白捡"，不是"翻盘"。** 我把它放进判决表是因为它**零风险、可静态落地**，不因为它是大头。

---

## 3. 数据搬运面

### 3.1 `DataCopyPad`：`blockLen` 是**字节**，这条改写了我们对"尾槽回填"的全部假设

URL：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html>
（A2 训练/推理 **√逐字**；GM→LM 与 LM→GM 两个方向都支持）

**逐字摘录**：
- 「`DataCopyPad`……在搬运时**支持非 32 字节对齐的数据**，也可以根据开发者的需要**填充数据**。」
- 「相比于 `DataCopyParams` 类型，`DataCopyExtParams` 类型**支持的操作数步长等参数取值范围更大**。」
- 调用示例（逐字，注意 `blockLen` 的写法）：

```
DataCopyExtParams copyParams{1, 20 * sizeof(half), 0, 0, 0}; // 结构体DataCopyExtParams最后一个参数为reserved参数
DataCopyPad<half>(dstLocal, srcGlobal, copyParams, padParams); // 从GM -> UB
DataCopyPad<half>(dstGlobal, srcLocal, copyParams);            // 从UB -> GM
```

- 约束（逐字，全部是坑）：
  - 「`leftPadding`、`rightPadding` 的**字节数均不能超过 32 字节**。」
  - 「`blockLen * blockCount + leftPadding + rightPadding` 满足 **32 字节对齐**，`isPad` 为 false，左右两侧填充的数据值会默认为**随机值**。」
  - 「对于 VECOUT（UB→GM）：`dstStride` 单位为 **DataBlock（32 B）**，且各 block 之间**紧密排布（stride 0）**。」
  - LM→LM 通路**物理上要走 VECIN/VECOUT→GM→TSCM**（不是纯片上）。

**⇒ 对 K3（写回，`[REAL]` 占 cells 臂 56% 时间、≈128 次标量 GM 存/查询、≈24 cycle/次）的直接含义（`[MATH]`）**：

- 我们现在的写法是**逐槽标量存**（命中 `nh` 个槽 × 2 个 int64 + 空槽 `-1` × 2）。
  **逐标量 GM 存 ≈24 cycle × 128 = 3072 cycle/查询。**
- 若改成「先在 UB 里把整行 `out` 铺好（向量预填 `-1` + 向量写命中）→ **一次 `DataCopyPad` 把 `nhit*16` 字节搬出去**」，
  则**每查询 1 次 MTE3 搬运**，价 ≈ 启动 + `nhit*16/BW`。
- ⚠️ **但这条路我们试过并失败了**（`[REAL]`，`AGENTS §0.5` 第 5 条：「`DataCopyPad` 长度够但**基址**非 32 B 对齐」已读死）。
  ⇒ **失败点不是长度，是基址。** 而行首地址 = `out + row_start*16` 字节，`row_start` 任意 ⇒ **基址天然不 32 B 对齐**。
- **⇒ 这条的唯一正解是"不搬行，搬整块"**：把**整个 query-tile 的 out 行连续铺在 UB**，tile 基址 32 B 对齐，
  一次性搬出 `Σnhit*16` 连续字节 —— 也就是官方文档里 `blockCount>1` + `srcStride=0` 的**紧密排布**用法。
  **这要求输出槽在 UB 里按 tile 连续布局**（而不是逐查询写 GM），正是 §2.4 排序压缩方案的天然配套。
  `[MATH]`：省 `3072 − (1 次 DMA ≈ 200~500 cycle) ≈ 2500~2800 cycle/查询`。

**`DataCopyPad` 官方吞吐：`NOT GIVEN IN DOC`。** 该页只有语义与约束，无 GB/s、无 cycle。

### 3.2 `DataCopy` 的 `nd2nz` / `SetLoopModePara`

- `DataCopy` 页：<https://.../07_0101.html>（在 API 列表「表 1 数据搬运 API 列表」中，功能描述「**数据搬运接口，
  支持 Global Memory、Local Memory 之间数据搬运**」）。**我未逐字读该页正文**（标 `[UNVERIFIED-PAGE]`），
  因此 `nd2nz` 的具体参数语义与 `SetLoopModePara` 的完整定义**本报告不给结论**。
- 已确认的相关事实（来自 `Mmad` 页，`[DOC]`）：`M=1` 时 `Mmad` 从 L0A **按 ND 读**，不视为 ZZ 格式
  ⇒ **若走 Cube 的 GEMV 路径，可以省掉 `nd2nz` 重排**，但 `disableGemv` 只有 Atlas 350 能关（§1.5）。
- `Mmad` 的数据通路是 `GM →(DataCopy)→ L1 →(LoadData 类)→ L0A/L0B`，`L0C →(Fixpipe)→ GM`。
  **`nd2nz` 是 `GM→L1` 那一段的可选格式转换**，不是 L0A 侧的。`[MATH]`：对 `d=2` 的 A 矩阵（`m×4`），
  16 元素对齐的 ZZ 分形意味着 **`A` 实际按 `16×16` 分形占位 ⇒ 4 行的有效数据只占 16 行的 1/4**。

### 3.3 官方双缓冲 / 预取做法

官方 `pipeline_scheduling` 章节（<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/pipeline_scheduling.html>）
下有两条：**开启 Double Buffer**、**启用 Iterate/IterateAll 异步接口避免 AIC/AIV 同步依赖**。
`[UNVERIFIED-PAGE]` —— 我读了目录，**未逐字读正文**，故不给结论。
（`AGENTS §0.5` 第 3 条已用 `[REAL]` 读死"流水/屏障"一族：`PIPE_ALL`→flags 0.08、依赖深度 0.00、flush 合并 0.010。）

### 3.4 UB bank 冲突的官方量化

见 §2.0，已给全：**48 bank × 128 行 × 32 B / 16 bank group / 每拍每组 1 行 / 最坏 8 拍**。
这是本次拿到的**唯一一条官方给出的"×N 倍"量化**，且**直接解释我们全程用的 `0.156 cycle/lane`**。

官方还给了修法（逐字）：

> 「通过在内存分配时**适当扩大内存**，调整单次搬运内**相邻 Datablock 的地址步长**，保证在同一个 Copy 搬运操作内，
> 不同 Datablock 的写操作**不会同时出现在一个 bank group 内**。」（示例：stride `144 → 145`，多申请 `256 B`）
> 「原始实现……单条 Copy **从一拍拉长为 8 拍**」→「优化实现……单条 Copy **在一拍内完成**」

---

## 4. 我们从来没读过的官方性能实践页（逐页摘"能直接改代码"的结论）

**目录真源**（我逐字核过，是这次能系统扫完的唯一入口）：
<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/simd_operator_optimization.html>
（版本 master，commit `a0de63399ad8`，构建于 **2026/11/25 20:45:39**）

全系列 6 大节 / 34 页。**⚠️ 先说一件与 BRIEF 不符的事**：
BRIEF §1 点名要的 **`soa_layout_efficiency` 页面在这个版本里不存在**——
我按两类路径都抓了（`.../simd_operator_optimization/soa_layout_efficiency.html` 是一种猜法），
返回 **`404 NoSuchKey`（S3 原件）**；官方目录树里也**没有这一项**。
⇒ **可能是改名/合并/迁移到别的版本线。本报告不给结论，标 `[NOT FOUND]`。**

### 4.1 `optimization_summary`（总览表）— 34 条建议的官方分类索引

URL：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/optimization_summary.html>

分类与条目数（逐字抄表）：Tiling 策略 1 条 / **头尾开销优化 5 条** / 流水编排 2 条 / **内存访问 12 条（其中 bank 冲突 3 子页）**
/ **矢量计算 6 条（含 VF 4 子页）** / **矩阵计算 6 条**。
**能直接改代码的结论**：`矢量计算` 那 6 条里，**`Counter 模式`、`全局掩码复用`、`低延迟归约指令`** 三条我们**从来没读过**，
而它们全部打在我们的 K2/尾块路径上（§2.1/§2.7 已逐字摘）。

### 4.2 `core_count_kernel_type`（头尾开销 · 核数与 Kernel 类型）

URL：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>
（`AGENTS` §4(e)(f) 已逐字引过，此处只补一条这次新读到的）

> 「**同地址访问冲突**：由于硬件限制，**多个核同时访问相同的内存地址时可能会发生冲突**，导致额外的时延。」

**能直接改代码的结论**：这条**直接命中我们的 `out` 写端**——按 §3.1 改成"整块 `DataCopyPad`"后，
**多核写同一 GM 页**会引入同地址冲突；官方把它列为**四大头开销之一**。
⇒ **块粒度写回要按核分区（每核独占输出切片），不能多核覆盖同一段。** `[DOC]`

### 4.3 `mask_reuse_optimization`（矢量计算 · 全局掩码复用）— **本次最便宜的一条**

URL：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html>
（【优先级】**高**；适用 **Atlas A3 / Atlas A2**）

已在 §2.7 逐字摘全。**能直接改代码的结论**：
1. 把**同一批**连续矢量指令的 `isSetMask` 模板参数全改成 **`false`**；
2. 在批前**一次** `SetMaskCount()` + `SetVectorMask()`，批后 `SetMaskNorm()` + `ResetMask()`；
3. **收益 = 4 cycle × 被省掉的调用数**（官方逐字：`4×180 = 720 cycles`）。
⇒ 我们每 64 对 6 条矢量指令 ⇒ **省 24 cycle/64 对（≈40% 的矢量开销）**，`[MATH]`。

### 4.4 `low_latency_instruction`（矢量计算 · 低延迟归约指令）

URL：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html>
（【优先级】**高**；**不依赖具体 API**）

已在 §2.1 逐字摘全。**能直接改代码的结论**：
1. **别用 `ReduceSum` 接口**——它「可能由**多条指令组合实现**」，官方排序是
   `二分累加 > ReduceRepeat 单指令 > ReduceSum 接口`。
2. **≤256 B 的归约用 `ReduceRepeat` 一次搞定**；**>256 B 先二分累加（`Add` 折半）到 ≤256 B**。
3. **`ReduceDataBlock` 优于 `ReduceRepeat`**；官方最优是「一次 `ReduceDataBlock` + 一次 `ReduceRepeat`」（256 float：**8.44 µs** vs 13 / 13.94）。
⇒ 我们的"每查询命中数"若用归约：**64 lane 的 mask 求和 = 256 B，正好一条 `ReduceRepeat`**，不要再套 `ReduceSum`。

### 4.5 `avoid_ub_bank_conflict`（内存访问 · 3 子页）

- 总页：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_ub_bank_conflict/avoid_ub_bank_conflict.html>
- 概述 / **2201**（=我们的架构族）/ 3510。
- **2201 页全文已摘（§2.0 / §3.4）**。**能直接改代码的结论**：
  ① 检查所有 `blk_stride`/`repStride`，**等于 16 的倍数 ⇒ 8 个 DataBlock 全崩在一个 bank group ⇒ 那条指令 8 拍**；
  ② 修法是**加 1 个 DataBlock 的偏移**（`144→145`），不是改算法；
  ③ **这是唯一一条"不需要真机、只靠读代码就能算出 2–8× 风险"的检查**。

### 4.6 `matrix_compute`（矩阵计算 6 条）— 对我们是**空头支票**

6 条分别是：`hifloat8_t` Matmul 优化 / BT Buffer 做 bias / FP Buffer 随路量化 / **L0C Buffer 暂存做高效累加** /
**小矩阵长驻 L1 + 分次搬大矩阵** / **Matmul 开启 AtomicAdd**。

**为什么对我们全废**：这 6 条**全部**是围绕 `Matmul` **高阶 API**（`matmul` 对象 + `Iterate`/`GetTensorC`）写的，
其收益依赖 **`Fixpipe` 的 CO1→UB/L1 通路**（`FixpipeParamsM300`/`Arch3510`）——
**910B 只有 V220 ⇒ 只有 CO1→GM**（§1.2）。
⇒ **这 6 页在我们机器上没有一条能兑现**；它们正好层层印证"这套优化是给 Atlas 350 / 200I 写的"。
**`[DOC]` + §1.2 判决，无需实测。**

### 4.7 其它 3 条我读到但未逐字读正文的页（`[UNVERIFIED-PAGE]`）

`vector_counter_mode`（Counter 模式专页，与 §2.7 同源）、`enable_double_buffer`、`enable_iterate_avoid_sync`。
`transfer_larger_data_blocks` / `gm_address_512b_alignment` / `efficient_transfer_api` / `reduce_non_contiguous_transfer`
四页**已知与我们 `AGENTS §0.5` 的搬运结论方向一致**（大块 + 512 B 对齐 + 减少非连续次数），
**本轮未逐字读，故不作为新结论使用。**

---

## 5. 判决表：只能上三个新原语，选哪三个

> 筛选口径：**① 打在成本中心上；② 预期 cycle 节省；③ 三条"可能拿不到"的理由。**
> 排序按"预期收益 × 落地确定性"，不按"离 `tbest` 远近"（`AGENTS §5` 第 8 条）。

### 第一：`DataCopyPad` 整块写回 + 向量预填（打 **K3 写回**）

| 项 | 内容 |
|---|---|
| **重构哪个成本中心** | **K3**。`[REAL]` cells 臂成本分解：建候选 26% / 精确复核 18% / **标量写回 56%**（≈128 次标量 GM 存/查询，≈24 cycle/次） |
| **预期 cycle 节省** | `[MATH]` 3072 → 200~500 cycle/查询，**省 ≈2500–2800 cycle/查询＝当前 967 cycle body 的 2.6~2.9 倍**（⇒ 若写回真是 56%，`c4/c5/c6` 上限 ≈1.8×） |
| **可能不可用的理由 ①** | **基址 32 B 对齐**：`[REAL]` 已读死「`DataCopyPad` 长度够但**基址**非 32 B 对齐」（`AGENTS §0.5` 第 5 条）。行首天然不齐，**必须整块搬**才能绕开。 |
| **②** | **同地址访问冲突**：官方把"多核同时访问相同内存地址"列为四大头开销之一（§4.2 逐字）。整块写回若按核切片没切干净，**新增的冲突可能吃掉收益**。 |
| **③** | **per-query DMA 已死过一次**：`[REAL]` `v378`「per-query GM DMA of hits」已闭线。**本方案与它的区别只有"搬整块不搬行"，若 UB 里排不出连续块，就退回 v378 的失败形态。** |

### 第二：`Sort32` + `MrgSort` 排序压缩（打 **K2 的 V→S 结构**）

| 项 | 内容 |
|---|---|
| **重构哪个成本中心** | **K2**。`[REAL]` 每查询 V→S 结构价 ≈**1240 cycle**（对手 44）；`c1/c7` 的 82% body cycle 在串行尾巴上 |
| **预期 cycle 节省** | `[MATH]` **≈60–80 cycle / 64 查询 ≈ 1–2 cycle/查询**（§2.4 明细）⇒ **量级下降**（1240 → ~1–2，不是 1.5×）。这是全报告唯一一条"量级"级方案。 |
| **可能不可用的理由 ①** | **fp32 尾数 24 bit 上限**：score 用 `maxInt − idx` 编码扫描序，`maxInt` 必须 ≤ 2²⁴ 才能保序 ⇒ **每批点集上限 16 777 216**；`c4` 的 `n∈[16384,24576)` 没事，但**若将来遇到 `n > 1.6e7` 就整条失效**（且 fp16 score 只有 11 bit 尾数 ⇒ **fp16 路径根本用不了**，`{3,5,7,8}` 四格是 fp16！）。 |
| **②** | **UB 翻倍**：`(score,index)` 固定 **8 B/元素**（官方逐字），是现在 fp32 `d2` 的 2 倍 ⇒ `c5` 的 `n∈[57344,65536)` 下每 2048 点块要 16 KB，`AGENTS §0.4` 的 `NB` 分档（2048/4096）**必须重算**，可能触发 UB 越界回退（`v659` 一律 4096 时 `c7` **+885%** 就是这么炸的）。 |
| **③** | **排序单元的吞吐官方不给**（`Sort32`/`MrgSort` 两页都只有语义与对齐）。若 `Sort32` 一次迭代实际远慢于"一次排 32 个"的字面含义（例如按 2 拍/元素），**收益从量级掉成 2–3×，就不再值得换族**。**这是唯一必须真机先探的数。** |

### 第三：`SetVectorMask` 全局掩码复用 + Counter 模式尾块（打 **K1 固定开销 / 尾块算术**）

| 项 | 内容 |
|---|---|
| **重构哪个成本中心** | **K1**（矢量算术的固定开销）+ **每查询的尾块标量算术**（`nh>32` / `ixseg` / `maskCount=32` 那一套） |
| **预期 cycle 节省** | `[MATH]` **24 cycle / 64 对（官方 4 cycle × 6 条指令）**；若 `nh` 尾块走 Counter 模式，**每查询再省掉 `ceil(nh/64)` 次标量分支算术**。合计**约 2.5%~5%**，属"白捡"级。 |
| **可能不可用的理由 ①** | **`isSetMask` 不是所有矢量 API 都有这个模板参数**（官方只说"该接口仅在矢量计算 API 的 `isSetMask` 模板参数为 false 时生效"）⇒ **`GatherMask`/`CompareScalar`/`Select` 是否都在其列，本报告未逐页核实**（`[UNVERIFIED]`），可能只对 `Adds/Muls` 族有效。 |
| **②** | **Counter 模式的迭代数由硬件推断**（官方逐字），但我们现在的压实/写回依赖**精确的 `nh` 标量值**；尾块数不可见时，**下游"只填 `[pf, al)`"的窗口逻辑要重写**（`v639` 刚吃到的这块收益可能吐回去）。 |
| **③** | **收益可能被流水完全掩盖**：`[REAL]` `v1031-netdel` 净删 677 B 仍 **−4.536 均分**（`FACTS.md` §22）⇒ 4 cycle/调用的量级**在 967 cycle/查询 上只有 2.5%**，`[REAL]` 重复性 c1 ±0.05 µs（≈±90 cycle）**大于**这条的绝对收益。⇒ **它可能是"正确但测不出"。** |

### 5.1 落选但值得记录的两条

- **`GetCmpMask`**：省的是"Compare 掩码写 UB"，**不省标量读回**（它自己还要写 ≥128 B）。**单独用 ≈0 收益**，只能作为 §2.4 的配套。
- **`Mmad` 算距离**：算力价好（fp32 **0.0156 cycle/对**，比矢量 0.156 便宜 10×），但 **`Fixpipe` V220 只能 CO1→GM** ⇒
  **强制 `8·m·n` 字节回摆** ⇒ `c4` 光流量就 **2.0 ms**（现在 0.585 ms）。**判死，且判决依据是官方产品支持表，不需要实测。**

---

## 6. 边界与自证伪（本报告**没有**做的事）

1. **零实测。** 本报告没有任何真机读数；所有 `[REAL]` 均引自 `AGENTS.md`/`FACTS.md`/`BRIEF.md` 的既有记录，并注明出处。
2. **`Mmad` 的 `4096 MAC/cycle` 不是官方数字。** 我用「上届 64³ f32 ≈149 ns ⇒ 977 MAC/cycle」+「fp16=4×fp32」
   两步夹逼得到，标 `[MATH]`。**若有人拿出官方 `Mmad` 吞吐页，以它为准。**
3. **`FixPipe` 有效带宽：官方文档不给。** 我用"HBM 聚合带宽量级"做**数量级**论证（明确标 `[UNVERIFIED]`），
   并未把 1.6 TB/s 代入任何精确算术。
4. **`DataCopy` (`07_0101`) / `nd2nz` / `SetLoopModePara` / 双缓冲 / Iterate 异步 / `SetAtomicAdd` 正文 / `Gather` (`07_0092`) 正文
   均未逐字读**，一律标 `[UNVERIFIED-PAGE]`，**不给结论**。这是本报告最大的覆盖缺口。
5. **`soa_layout_efficiency` 页面不存在**（`404 NoSuchKey` + 官方目录树无此项）。**不敢说"读过了"。**
6. **`Vreducev2` 在 910beta3 全表里不存在**（§2.2）。若它其实叫别的名字或属另一版本文档线，我这条结论要撤回。
7. **自证伪**：本报告最可能错的三处 —
   (a) `4096 MAC/cycle` 的 fp16 假设（若 fp16 也是 1024/cycle，Cube 每对价 ×4 ⇒ **判决方向不变**）；
   (b) `0.094 → 0.94` 的 10 倍更正（若 `0.156 cycle/lane` 的口径其实是"6 条指令合计"则 BRIEF 原值成立，**但 `AGENTS §0.1` 的措辞不支持这个读法**）；
   (c) `Sort32` 的吞吐（**唯一没有官方任何数的一条，也是第二判决的全部重量所在**）。

---

## 7. 一页速查（给下一班）

| 想干的事 | 910B 上能不能 | 用哪个 | 价 |
|---|---|---|---|
| 向量算距离 | ✅ | `Sub`/`Mul` + `CompareScalar` | **0.156 cycle/lane（地板 0.125）** |
| 用 matmul 算距离 | ✅ 算得动 / ⛔ **结果拿不回来** | `Mmad` → `Fixpipe` | 算 **0.0156 cycle/对** fp32，**但只能落 GM** |
| AIV 读 Cube 结果 | ⛔ **不能**（V220 只有 CO1→GM） | — | — |
| 元素级离散写 | ⛔ **不能**（`Scatter` A2 不支持） | — | — |
| 块级离散取 | ✅ 但只有 `uint16/32`、32 B 粒度 | `Gatherb` | 8 块/迭代 |
| 一次压出 32 个带下标的有序结果 | ✅ | `Sort32` | 官方不给 |
| 归并 4 条有序队列 | ✅（≤4095/队列） | `MrgSort` | 官方不给 |
| 求命中数 | ✅ | `ReduceRepeat`（≤256 B 一条） | **≈Add 的 2–5× 延迟** |
| 从寄存器拿比较结果 | ✅ | `GetCmpMask`（≥128 B dst） | 官方不给 |
| 从寄存器拿最值+下标 | 值 ✅ / **下标 ⛔**（A2 实现缺陷） | `GetReduceRepeatMaxMinSpr` | — |
| 批量短指令省掩码开销 | ✅ | `isSetMask=false` + `SetVectorMask` | **省 4 cycle/调用** |
| 任意长度写回 | ✅ 字节粒度，但**基址要 32 B** | `DataCopyPad` | 官方不给 |
| 直方图 / 寄存器级 VF / Pack / 元素级 Scatter | ⛔ **全是 Atlas 350** | — | — |

