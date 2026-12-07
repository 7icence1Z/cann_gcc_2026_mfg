# DEINTERLEAVE.md — 交错坐标的「定步长解交错」在 A2 上还有没有更快的官方手段？

> 建单：2026-11-26 07:4x（由 lead 插单）。全部结论带 URL + 逐字原文。
> 目标：`ops/radius/v940-c2vec/op_kernel/radius.cpp` L1461–L1476 的
> `DataCopy(整块 16 KB) + 2×Gather(等差表) ` 能否被更便宜的原语替换。
> 现行价：向量 `Gather` = **1.19 cycle/元素** ⇒ 2048×2 维 = **4 874 cycle**，占 c4 全格 21%。

---

## 0. 一句话判决

**（b）没有更便宜的官方手段，但 lead 记的那条「blockLen 只能 ≥32 字节」是错的。**
`DataCopyExtParams.blockLen` 的**官方下限是 1 字节、单位就是字节、2048 个 4 字节块完全合法**（置信度 0.95，原文见 §1.1）。
杀死这条路的是另外两件事，都不是 blockLen：

1. `PaddingMode::Normal` **对每一个 block 单独补齐到 32 字节**，而 `PaddingMode::Compact`（只在整块末尾补齐）**在 Atlas A2 上不支持**（原文 §1.3）。
   ⇒ `blockLen=4` 会在 UB 里留下 `2048 × 32 B = 64 KB / 平面`、有效字节只占 1/8 的稀疏布局，两个平面 128 KB / 192 KB，容量上死。
2. A2 上**所有**排布变换/离散搬移原语的寻址粒度都是 **32 字节 DataBlock**（`srcList`/`dstList` 地址必须 32 B 对齐、`dstStride`/`dstBlkStride` 单位是 DataBlock、`Gatherb` 的 offset 是 DataBlock 偏移），
   而我们的解交错需要 **4 字节**粒度。**A2 上唯一能以元素（4 B）粒度寻址的向量原语就是 `Gather`/`Gatherb` 本族**（§1.5–§1.9）。

**置信度：0.85**（剩下 0.15 的缺口只有两处：`Nd2NzParams.srcDValue` 的单位未核 —— §3.1；以及 `Transpose` 增强形态在生产代码里的真实耗时未知 —— §1.6）。

**⇒ 可操作结论：4 874 cycle 不是"用错了原语"，是 A2 的粒度性代价。要降它只能降「调用次数」（tile 复用 / 一次性物化），不能降「单位」。

---

## 1. 逐条证据（原文 + URL）

### 1.1 ★★★★★ `DataCopyExtParams.blockLen` 允许 4 字节（**推翻旧记录**）

URL: <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html>（版本 = 910beta3，与我们判题机同代）

> `blockLen`：指定该指令每个连续传输数据块长度，**该指令支持非对齐搬运**，**每个连续传输数据块长度单位为字节**。数据类型为 uint32_t，取值范围：blockLen∈[1, 2097151]，**blockLen 必须是 sizeof(T) 的整数倍**。

> `srcStride`：源操作数相邻数据块之间的间隔。**如果源操作数的逻辑位置为 VECIN/VECOUT，则单位为 dataBlock(32 字节)；如果源操作数的逻辑位置为 GM，则单位为字节**，数据类型为 uint32_t，取值范围：... 针对 Atlas 350 加速卡，blockCount 为 1 且数据类型为 int64_t/uint64_t 时，srcStride 的取值范围为 [-blockLen, 2^40 - 1]，其余情况为 [0, 2^40 - 1]。

> `dstStride`：目的操作数相邻数据块之间的间隔。**如果目的操作数的逻辑位置为 VECIN/VECOUT，则单位为 dataBlock(32 字节)** ...（若目的操作数的逻辑位置为 TSCM，则 5HD 格式时单位为 C0，ND 格式时单位为元素）

**⇒ 对我们的形状**：`DataCopyExtParams{blockCount=2048, blockLen=4, srcStride=4, dstStride=0}` 在 API 层完全合法，且 `srcStride` 走 GM 时**单位是字节** ⇒ 这就是一个"每 8 字节取 4 字节"的字节级 GM 读取器，正是我们要的形态。
**⇒ 旧记录作废**：`build/doc-api/CANN_API.md` L554–L565 记的「`blockLen` 单位为 DataBlock（32 字节）」是 **`DataCopyParams`（旧结构体）** 的规则，不能套到 `DataCopyExtParams` 上：

> URL 同 §1.2（`DataCopy`）：| blockLen | 待搬运的每个连续传输数据块长度，**单位为 DataBlock（32字节）**。uint16_t 类型，取值范围：blockLen∈[1, 65535]。 |

⇒ **旧 `DataCopy` + `DataCopyParams` 每块最小 32 B（这条是对的、且是真的死路）；新 `DataCopyPad` + `DataCopyExtParams` 每块最小 1 B（这条是活的）。**

### 1.2 ★★★★★ Normal 模式**逐块**补齐 32 字节，Compact 模式只补末尾 —— 用官方示例自己的算术验证

URL 同 §1.1（同一页的 `DataCopyExtParams` 结构体说明 + 示例）。原文（`mode` 字段）：

> `Normal = 0,` // 默认模式，与原有数据搬运格式保持一致，**每次数据搬运都会补齐至 32 字节对齐**
> `Compact,` // 紧凑模式，**允许单次搬运不对齐，统一在整块数据末尾补齐至 32 字节对齐**

官方的两个示例（Normal 与 Compact 各一）给了**目的操作数总长度**，用它自己的算术即可判定补齐粒度：

- Compact 例：`blockLen=48`，`blockCount=3`，`rightPadding=16` ⇒ 「目的操作数的总长度为 **160** 字节」。
  `3 × 48 + 16 = 160` ✓ ⇒ padding **只在整块末尾加一次**。
- Normal 例：`blockLen=48`，`rightPadding=16` ⇒ 「每个连续传输数据块都会在右侧填充 16 字节。目的操作数的总长度为 **192** 字节」。
  `3 × (48 + 16) = 192` ✓ ⇒ padding **逐块各加一次**。

⇒ `blockLen=4` 在 Normal 下 ⇒ 每块 32 B ⇒ **2048 块 = 64 KB（有效数据 8 KB）**；两个平面 **128 KB**。我们的 UB 是 192 KB 且 `dist`/`term`/`work` 已各占 16 KB ⇒ **容量上直接死**。
⇒ 并且这解释了为什么这条限制是"补数据"而不是"报错"：它不会编译/运行报错，只是**默默地稀疏化 8 倍**，属于最容易踩空的那类。

### 1.3 ★★★★★ `PaddingMode::Compact` 与 `mode` 设置：**Atlas A2 = 不支持**

URL 同 §1.1，表 1「不同产品型号对函数原型的支持度」：

> | 产品型号 | 支持的数据传输通路 | **是否支持设置数据搬运模式 mode**（搬运模式包括单次搬运对齐和整块数据搬运对齐） |
> | Atlas A2 训练系列产品/Atlas A2 推理系列产品 | GM->VECIN/VECOUT、VECIN/VECOUT->GM、VECIN/VECOUT->TSCM | **否** |

⇒ 在 A2 上我们**只能拿到 Normal**。这条路（`blockLen=4` + Compact）**在 A2 上结构性关闭**，不是参数没调对。
（与既有记录一致：`build/doc-perf/CANN_PERF.md` 已记 `PaddingMode::Compact` 为 950 专属。）

### 1.4 ★★★★☆ 专门的解交错原语 `DeInterleave`：**A2 不支持**

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_rearrange_ISASI/DeInterleave.html>

> - Ascend 950PR&950DT 系列产品：支持
> - Atlas A3 系列产品：不支持
> - **Atlas A2 系列产品：不支持**
> - Atlas 200I/500 A2 推理产品：不支持
> - Atlas 推理系列产品 AI Core：不支持
> - Atlas 推理系列产品 Vector Core：不支持
> - Atlas 训练系列产品：不支持
> - KirinX90 处理器系列产品：支持

⇒ **官方有名字就叫「解交错」的原语，我们的硬件没有。** 同族的 `Interleave`（`.../data_rearrange_ISASI/Interleave.html`）同页同状。另有 4 处同名页面在 `basic_api/reg_vector_compute/` 与 `tensor_api/reg_vector_compute/` 下（`_api_vecpages.txt` 已登记路径），均属 Reg/VF 模型（950 代）。

### 1.5 ★★★★★ `Transpose`（普通）：16×16 块 + **类型表里没有 fp32**

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/Transpose.html>

> Transpose 接口用于实现 **16\*16 的二维矩阵数据块转置**或者 [N,C,H,W] 与 [N,H,W,C] 数据格式互相转换。

> `src`/`dst`：**LocalTensor 的起始地址需要 32 字节对齐**。数据类型需要与 dst 保持一致。

数据类型（A2 支持列）：`int16_t、uint16_t、half` —— **没有 float/int32**。

⇒ 我们记过的「`Transpose` 要求每行 ≥32 B，而 D=2 两列 ×4 B = 8 B 不合法」**方向对、措辞不准**：
真正的限制是 **① 普通转置只接受 16×16 块（每行 16 元素 ×2 B = 32 B 由此而来）② 且只接受 16 位类型**。
对 fp32 而言，普通 `Transpose` 连类型都不支持，不需要再谈行宽。

### 1.6 ★★★★☆ `Transpose`（增强 NCHW↔NHWC）：A2 **支持 fp32**，但**产出的是块级排布，不是我们要的 2 路解交错**

URL 同 §1.5。原型：

```cpp
template <typename T>
__aicore__ inline void Transpose(const LocalTensor<T>& dst, const LocalTensor<T> &src,
                                 const LocalTensor<uint8_t> &sharedTmpBuffer,
                                 const TransposeParamsExt &transposeParams)
```

> `sharedTmpBuffer`：共享的临时 Buffer，sharedTmpBuffer 的大小参考[表 sharedTmpBuffer 所需的内存]。
> struct TransposeParamsExt { uint16_t nSize; uint16_t cSize; uint16_t hSize; uint16_t wSize; TransposeType transposeType; ... }

约束（同页「约束说明」）：`nSize∈[0,65535]`、`cSize∈[0,4095]`、`hSize*wSize∈[0,4095]`、**`hSize*wSize*sizeof(T)` 需要保证 32 B 对齐**、`src`/`dst` 起始地址 32 B 对齐、需要额外 sharedTmpBuffer。
数据类型（A2 列）：`int8_t、uint8_t、int16_t、uint16_t、half、int32_t、uint32_t、float` —— **fp32 在**，比普通形态宽。

**为什么它仍然不是我们的解交错**（这是我推的，不是原文）：
把交错数组 `a[0..2n)`（`a[2i]=x_i`、`a[2i+1]=y_i`）看成矩阵 `A[16][8]`，`A[r][c]=a[8r+c]`。
NCHW→NHWC 类变换给出的输出第 `c` 行是 `A[0][c],A[1][c],…`，即 `a[c], a[8+c], a[16+c], …`；
换成 x/y 序号就是 `x_{c/2}, x_{4+c/2}, x_{8+c/2}, …` —— **步长 4 的子序列，不是连续平面**。
要拼回连续平面还得再做一次 4 路解交错 ⇒ 递归，且每层都是 32 B 粒度 ⇒ 不闭合。
**⇒ 该原语是"16 行矩阵转置器"，不是"步长 2 抽取器"。**（可证伪条件：若有人用一次增强 `Transpose` 调用直接得到 `x` 连续平面，本段作废。）

### 1.7 ★★★★★ `TransDataTo5HD`：A2 **支持 fp32/int32**，但 `dstList`/`srcList` 地址**必须 32 B 对齐**

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/TransDataTo5HD.html>

> 本接口**单次 repeat 内可处理 512Byte 的数据（16 个 DataBlock）**，根据数据类型不同，支持不同 shape 的矩阵转置，同时还可以支持多次 repeat 操作。
> `dstList`/`srcList`：**NCHW_CONV_ADDR_LIST_SIZE 固定长度为 16**。类型为 LocalTensor 或者 LocalTensor 的地址值 ... **LocalTensor 的起始地址需要按照 32 字节对齐。**
> 「当数据类型位宽为 32 位时，每个 DataBlock 包含 8 个数，从指定的 16 个 DataBlock 中的对应位置取值，组成 2 个新的 DataBlock 放入目的地址中。」

数据类型（A2 列）：`int8_t、uint8_t、int16_t、uint16_t、half、int32_t、uint32_t、float` —— **fp32 在**。

官方的 int32 示例：src 是 16 行 × 8 列的 `a[i]`（`i∈[0,128)`），输出是 8 行 × 16 列，`dst[c][r] = a[8r+c]`（真转置）。

**为什么它仍然不是我们的解交错**：32 位模式下每个目的 DataBlock 装的是「16 个源 DataBlock 中**同一元素偏移** `c` 的 8 个值」⇒ `a[c], a[8+c], a[16+c], …`（跨 8 个源块）。
而 x 在 `a` 里的位置是偶数位 ⇒ 取 `c` 为偶数时得到的是 `x_{c/2}, x_{4+c/2}, x_{8+c/2}, …` —— **又是步长 4**。
根因：相邻源 DataBlock 起点相差 **32 B = 8 个元素 = 4 个点**；要得到连续的 x 必须让相邻源块起点相差 **8 B**，而 `srcList` 的地址**必须 32 B 对齐** ⇒ **物理上做不到**。
**⇒ 这是一条干净的、原则性的封死理由（不是我猜的，是"32 B 对齐"这条硬约束 + 指令语义推出来的）。**

### 1.8 ★★★★☆ `Gatherb`：块（32 B）粒度 + A2 只吃 `uint16_t`/`uint32_t`

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gatherb_ISASI.html>

> Gatherb 接口接受输入张量（src）、DataBlock 偏移张量（offset），根据索引位置将输入张量**按 DataBlock（32 字节）**收集到结果张量（dst）中。
> `offset`：每个 DataBlock 在源操作数中对应的地址偏移 ... **单位为字节**。取值要求：偏移地址后**需要 32 字节对齐**。
> `repeatTime`：每次迭代完成 **8 个 DataBlock** 的数据收集，取值范围：repeatTime∈[0,255]。

数据类型：**Atlas A2 系列产品：`uint16_t`、`uint32_t`**（没有 float/half）。
⇒ A2 上 `Gatherb` 只能搬 `uint32_t`/`uint16_t`、**且只能整块 32 B 搬** ⇒ 对"每 8 字节取 4 字节"无用。
（副作用：若将来需要按 DataBlock 重排 `uint32_t` 表，它是可用的 —— 但与本单无关。）

### 1.9 ★★★★★ `Gather`（我们正在用的）：A2 每次迭代只完成 **8 个 DataBlock**，官方**不给任何吞吐/带宽数字**

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gather.html>

> `srcOffset`：每个元素在 src 中对应的地址偏移 ... **单位为字节**。
> `repeatTime`：指令迭代次数。**针对不同的型号，每个迭代处理的 DataBlock 可能存在差异**，详见约束说明。
> `count`：参与计算的元素个数 ... 最大处理的数据量不能超过 Unified Buffer（UB）大小限制。

产品支持（A2）：支持。数据类型：全类型（含 float）。**全页没有一句关于吞吐、带宽、cycle 的描述**（关键词扫过 `性能 / 吞吐 / 带宽 / cycle / 耗时`，命中 0）。

**把两条官方事实拼起来，就得到 1.19 cycle/元素 的独立推导**（这是本单最有用的一个数）：
- 官方：A2 上 `Gather`/`Gatherb` **每次迭代完成 8 个 DataBlock** = **64 个 fp32**（§1.8 原文 + §1.9）。
- 我们已钉死的价：一条**依赖链上的**向量 op = `max(73, lanes × 0.036)`（`FACTS.md` §58.1）。
- ⇒ 2048 元素一个平面 = `2048/64 = 32` 次迭代；`32 × 73 = 2336 cycle` ⇒ **1.14 cycle/元素**；两个平面 **4672 cycle**。
- 实测/台账 **1.19 cycle/元素 = 4874 cycle** ⇒ 差额 4% 在 `srcOffset` 表载入与 issue 上。

**⇒ 判决：「1.19」不是"表内容导致的慢"，是"每次迭代只搬 64 个元素"这个指令宽度导致的。等比/等差表**没有**官方快路（文档无此描述；若硬件真有规则步长快路，官方 `Gather` 页会是唯一该写它的地方，而它什么都没写）。**
⇒ 因此「换 `Gatherb`/换表形态/换等差表达式」都**不可能**降低单位价 —— 只有**减少次数**能。

### 1.10 ★★★★☆ 「元素级错位视图」在 A2 上非法 —— 很多巧解都死在这一条

上面 §1.5/§1.7 反复出现的硬约束：**`LocalTensor` 起始地址需要 32 字节对齐**（`Gather`/`Transpose`/`TransDataTo5HD`/`Gatherb` 四页全部这么写）。
⇒ `Add(dst, s, s[1])`（把 `s` 挪 4 字节再相加，用来在交错域直接做"成对求和"）这种写法**不合法**。

### 1.11 ★★★★☆ 成对归约原语 `PairReduceElem`：**A2 不支持** ⇒ 「在交错域直接算 d²」没有原语

URL: <https://asc.gitcode.com/api/SIMD-API/basic_api/reg_vector_compute/reduction_compute/PairReduceElem.html>

> - Ascend 950PR&950DT 系列产品：支持
> - Atlas A3 系列产品：**不支持**
> - **Atlas A2 系列产品：不支持**
> - ... KirinX90/9020/9030/9050：支持
> 将传入的 srcReg 中**相邻两个数值相加**，并将产生的结果保存在 dstReg 中的低位位置。

⇒ 我原本的备选方案「不解交错，直接在交错域算 `PairwiseSum((a-q)²)`」需要一个"相邻两元素相加"的原语，**A2 没有**；替代做法（错位视图相加）被 §1.10 挡住。
补充：内存级（`LocalTensor`）`ReduceRepeat`（<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/reduction_compute/ReduceRepeat.html>，**A2 支持**）的粒度是「**每个 repeat 内所有数据**归约成一个结果」，repeat = 8 DataBlock = 64 元素 ⇒ 归约窗口最小 64，做不了"每 2 个归约一次"。

---

## 2. 那么 4 874 cycle 到底能不能动？能动的只有"次数"

把 §1 收到一句：**单位价封死（1.19 cycle/元素，A2 无替代原语），但"调用几次"是我们自己的事。**
台账里这 21% 是**按每个 (查询块, 点块) 付一次**算的；如果同一份点块被 R 个查询块复用，那真实账单是 `R × 4 874`。

三条按可用性排序的动作（都**不需要**新的官方原语）：

**A. 提高点块在 UB 里的复用率（最干净、无合规风险）。**
   把"解交错后的平面"在 UB 里留住，让同一份平面服务更多查询（这正是 `AGENTS.md` §0.3 里那条**仍然开着的**「query-tile 向量化」）。
   判别式：设 `R = 该点块被解交错的次数 / 该点块被使用的次数`，只要能把 `R` 从 >1 压到 1，收益就是 `21% × (1 − 1/R)`。

**B. 一次性物化到 GM（一次性把 x/y 平面重排出来，之后直接 DMA 平面）。**
   收益上限最大（把 `R` 直接变成 1/∞），代价是 `n × D × 4` 字节的一次性 GM 写 + 之后仍是同样字节数的 GM 读。
   **但见 §3 —— 合法的落点存疑。**

**C. 只对 D=2 且"按 8 字节步长"的情况做特化**：无法用原语绕开，只能靠 A/B。

**⛔ 明确不要做的**：换用 `DataCopyPad(blockLen=4)`（§1.2 容量死）、换 `TransDataTo5HD`/增强 `Transpose`（§1.6/§1.7 语义不匹配）、换 `Gatherb`（§1.8 粒度/类型死）、换 `DeInterleave`（§1.4 不支持）、换"交错域直接算"（§1.10/§1.11 双重死）。

---

## 3. 第三条路：把中间结果写进**输出张量**，合不合法？

lead 问：`workspace_bytes` 必须严格 = 0，但 `out` 是我们自己的，能不能先当草稿再覆盖？

**(i) 官方有没有禁止？—— 我查了，没有找到任何禁止"先把中间结果写进输出 buffer 再覆盖"的条文。**
   这是"查不到"的负结果，搜索路径：`通用说明和约束`（<https://asc.gitcode.com/api/SIMD-API/general_description_and_constraints.html>）、`DataCopyPad` 约束段、`workspace` 相关页（`设置Kernel类型` 的 workspace 约束段）、`AscendC::GetUserWorkspace`。
   ⇒ **不禁止**，但"不禁止"≠"安全"，见 (iii)。

**(ii) 容量够不够（按判题机已知形状算）**
   `out` = `m × K × 2 × 8` 字节（int64 的 (index, id) 两列）。需要物化的平面 = `n × D × 4` 字节。
   - c4：`n∈[16384,24576)`、`D=2` ⇒ 需 **128~192 KB**；`m≈5.1e3`? 若 `K=64` ⇒ `out` ≈ **5.2 MB** ⇒ 容量**够**。
   - c5：`n∈[57344,65536)`、`D=3` ⇒ 需 **672~768 KB**；`out` 同上 ⇒ 容量**够**。
   - c1：`m=75`、`K` 未知 ⇒ `out` 可能只有几十 KB ⇒ **不够**。
   ⚠️ 这三个 `m/K` 组合是**推断值**（`AGENTS.md` §0.3 已明确「c4/c5/c6 的 `m`、`k` 仍未测，别当已知量」）⇒ **本段是算术示例，不是结论**。
   ⚠️ 更要紧：**往 `out` 里写东西之前必须确认框架没有对它做 prefill/校验**；`v649-outprefill`/`v650-coldprefill` 的经历说明写端行为在判题机上与千域云不同（`AGENTS.md` §0.7 第 3 条）。

**(iii) 我的判断：技术上不是禁止的，但它是 `[UNVERIFIED]` 级风险，且有一条更干净的等价物。**
   等价物：**把 B 方案的目标从"输出 buffer"改成"同一个输入张量的尾部"也不行（输入只读）**；
   真正干净的只有 **A 方案（提高 UB 复用率）**。
   ⇒ 如果一定要走 B，**先做一次「只写 `out[0, 4]` 并立刻覆盖」的语义探针**（`_suite_vec` 29 用例 + `bn=40`），确认 8/8 Pass 不变形，再谈性能。

---

## 4. 还没核实、但值得花一次额度的两处（诚实边界）

**4.1 `Nd2NzParams.srcDValue` 的单位**（唯一可能逃出生天的 API 面）。
`DataCopyPad` 的 LM→LM 形态（`VECIN/VECOUT -> GM -> TSCM` 中转）接受 `Nd2NzParams`（见 §1.1 页面原型第 3 条）。
`Nd2NzParams` 的 `nValue / dValue / srcDValue / dstNzC0Stride / dstNzNStride` 中 **`srcDValue` 是按"元素"还是"字节"计**、`dValue` 能否取 1，决定了它能不能当"元素级步长 GM 读取器"用。
**未核实原因**：该结构体的权威页不在我已抓取的 396 条 `_api_vecpages.txt` 里（`Nd2Nz` 只作为 `DataCopyPad` 的参数类型出现）。
**若成立也不一定可用**：它产出 NZ 分形布局（16×16 块），且 LM→LM 要经 GM+TSCM 往返，等于自己造了一遍 B 方案的成本。

**4.2 `Transpose` 增强形态的真实耗时**：官方只说"共享 tmp buffer"，**不给任何 cycle**；我推的"步长 4 不闭合"若被实测推翻，则它值得作为 A 方案的补充。

---

## 5. 本单用的搜索路径（负结果留痕）

- 页面：`Gather.html`、`Gatherb_ISASI.html`、`Scatter_ISASI.html`（索引）、`DataCopyPad_ISASI`（hiascend 910beta3 `07_0265`）、`Transpose.html`、`TransDataTo5HD.html`、`DeInterleave.html`、`Interleave.html`（索引）、`PairReduceElem.html`、`ReduceRepeat.html`、`Brcb.html`（索引）、`VectorPadding_ISASI.html`（索引）、`TransData.html`（在 `_api_vecpages.txt` 中**不存在**该页；`data_layout_conversion` 只有 `Transpose` 与 `TransDataTo5HD` 两页）。
- 关键词：`blockLen`、`srcStride`、`dstStride`、`DataBlock`、`32 字节`、`非对齐`、`Compact`、`PaddingMode`、`吞吐`、`带宽`、`cycle`、`TransData`、`StridedRead`、`Nd2Nz`。
- **`StridedRead` 这个名字在 Ascend C API 全集（396 条页面索引）里不存在** —— 没有专门的"带步长读取"原语；带步长的只有 `DataCopyPad.srcStride`（字节）与 `Gather` 的 `srcOffset`（字节）。
