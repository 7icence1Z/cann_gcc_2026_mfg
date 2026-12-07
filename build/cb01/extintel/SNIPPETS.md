# SNIPPETS.md — 逐字可复制材料（外部情报）

> 用法：**只许整段复制到设计文档/`NOTES.md` 里当引文**。每条都写明「来源 + 版本/日期 + 适用性」。
> ⚠️ 凡标 `[二手]` 的，不是从官方域名抓的正文，使用前请重新核；标 `[本仓]` 的是我们自己的文件，不是外部情报。

---

## §1 profiler 直调路径与产出（本仓已有手册，不算外部新料，但它是 (a) 判决的主证据）

来源：`refs/ascendc-ub/msopprof_user_guide.md`（本仓已落盘的官方 PDF/MD 转写；**版本：CANN 9.0.0 配套**）
适用：想在无 NPU 的 Linux 上采集，或想在 910B2 上采集。

- L83（`--config`）：`--config` 接一个 `*.o` + 一个 json；json 字段含 `kernel_name` / `kernel_path` / `blockdim` / `magic` / `test_cases[].param_desc`。
- L65：同一个 Device **同一次只能拉一个采集**。
- L55：一次采集 5 min / 20 GB 上限。
- L61：`msopprof` 随 CANN 一起发布，不用单独装。
- L95-96：`--dump` + `--core-id`（0-49）**只在 `--aic-metrics=TimelineDetail` 下可用，且限 A2/A3**。
- L271：`--aic-metrics` 的「热点函数」视图**只支持 Atlas A2**。
- L241-266（上板产物清单）：`ArithmeticUtilization.csv` / `L2Cache.csv` / `Memory.csv` / `MemoryL0.csv` /
  **`MemoryUB.csv`** / `PipeUtilization.csv` / **`ResourceConflictRatio.csv`** + `OpBasicInfo.csv` + `visualize_data.bin` + `trace.json`。

**可直接引用的判据句**（我这单的核心）：*官方上板产物里有 `MemoryUB.csv` 与 `ResourceConflictRatio.csv` 两张表，而我们至今一次都没采过这两张表 ⇒ 我们对 UB 带宽/UB bank 冲突的判断全部是模型，不是实测。*

---

## §2 UB bank 结构（NPU arch 2201 / Atlas A2-A3）

来源：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_ub_bank_conflict/avoid_bank_conflict_npu_arch_2201.html>
版本：master，commit `764fc683e9b2`，构建 2026/11/25。适用：**只适用 NPU arch 2201（Atlas A2/A3）**。

> Unified Buffer（UB）总容量为 192 KB，由 48 个 bank 组成；
> 每个 bank 由 128 行组成，每行 32 字节（共 4 KB），即 **48 bank × 128 行 × 32 B**；
> 48 个 bank 划分为 16 个 bank group，每个 bank group 有 3 个 bank（例如 bank15、bank31、bank47 为一组）；
> **Vector 计算单元每拍能够从每个 bank group 中读取或写入一行数据**，因此同一 bank group 内 3 个 bank 同时访问会互相冲突。

**由它可以推出的唯一数字**（**是我的推论，不是原文**）：
`16 bank group × 32 B/拍 = 512 B/cycle` 的 UB 读写上限 ⇒ 8192 B（2048 fp32）× 3（两读一写）= 24 拍纯搬运。
**反证条件**：若 `msopprof` 的 `MemoryUB.csv` 显示 UB 实际带宽显著高于 512 B/cycle，本条作废。
**禁止用途**：不许把 `73 cycle` 换算成"正好是 24 拍 + 开销"写进台账 —— 那是模型，`FACTS.md` §58.1 纪律禁止模型 cycle 进 µs 账。

---

## §3 SIMT 在 A2 上不存在（**否决外部最强技术的关键证据**）

来源：<https://asc.gitcode.com/api/SIMT-API/atomic_operations/asc_atomic_cas.html>
版本：master（commit `a0de63399ad8`，构建 2026/11/25 20:45）。适用：判断"能不能用 SIMT 写 kernel"。

> ## 产品支持情况
> - Ascend 950PR&950DT 系列产品：支持
> - Atlas A3 系列产品：不支持
> - **Atlas A2 系列产品：不支持**
> - Atlas 200I/500 A2 推理产品：不支持
> - Atlas 推理系列产品 AI Core：不支持
> - KirinX90 处理器系列产品：支持

同页另有 Global Memory 原子操作粒度原文（做 SIMT/原子聚合时有用）：

> Global Memory 原子操作经过 L2 Cache 处理，L2 Cache 以 **512 B Cache Line** 为缓存管理单位，
> 每条 Cache Line 包含 **4 个 128 B 扇区（Sector）**，Global Memory 原子操作以 **128 B Sector** 为处理粒度。
> 目标地址集中在同一个 Sector 内时，处理效率较低…建议将原子操作的目标地址分散到更多 Sector 中。

**用法**：任何"我们也上 SIMT"的提案，先拿这段否掉。**这是本单最值钱的一条负结果。**

---

## §4 `DataCopyExtParams` / `DataCopyPad`：`blockLen` 以**字节**计、下限 1

来源：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html>
版本：**910beta3（与我们判题机同代）**。适用：所有 `DataCopyPad` 变形。

> `blockLen`：…**每个连续传输数据块长度单位为字节**。uint32_t，取值范围：`blockLen∈[1, 2097151]`，**blockLen 必须是 sizeof(T) 的整数倍**。
> `srcStride`：…**如果源操作数的逻辑位置为 VECIN/VECOUT，则单位为 dataBlock(32 字节)；如果源操作数的逻辑位置为 GM，则单位为字节**。
> `dstStride`：…**如果目的操作数的逻辑位置为 VECIN/VECOUT，则单位为 dataBlock(32 字节)**。
> `Normal = 0,` // 默认模式…**每次数据搬运都会补齐至 32 字节对齐**
> `Compact,` // **允许单次搬运不对齐，统一在整块数据末尾补齐至 32 字节对齐**
> 表1 不同产品型号对函数原型的支持度：Atlas A2 训练/推理系列产品 …**是否支持设置数据搬运模式 mode：否**
> 约束说明：`leftPadding`、`rightPadding` 的字节数均不能超过 32 字节。

**可复制的推理（别人也能跟着验）**：
- Compact 例 `blockLen=48, blockCount=3, rightPadding=16` ⇒ 官方「总长度为 **160** 字节」= `3×48+16` ⇒ 只补一次；
- Normal 例同参数 ⇒ 官方「总长度为 **192** 字节」= `3×(48+16)` ⇒ **逐块补**。
⇒ `blockLen=4` 在 A2（只有 Normal）上必然产出「每块 32 B」的稀疏布局。

---

## §5 旧 `DataCopyParams` 的 blockLen 是 **32 字节**（别和新结构体混用）

来源：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0103.html>
版本：910beta3。适用：`DataCopy(dst, src, DataCopyParams)`。

> | blockCount | 待搬运的连续传输数据块个数。uint16_t 类型，取值范围：blockCount∈[1, 4095]。 |
> | blockLen | 待搬运的每个连续传输数据块长度，**单位为 DataBlock（32字节）**。uint16_t 类型，取值范围：blockLen∈[1, 65535]。 |

---

## §6 `Gather`（我们正在用的）—— 官方**不给任何**吞吐/带宽数字

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gather.html>
版本：master（commit `a0de63399ad8`，2026/11/25）。适用：给"为什么 1.19 cycle/元素 降不下来"找依据。

> `srcOffset`：每个元素在 src 中对应的地址偏移 …**单位为字节**。
> `repeatTime`：指令迭代次数。**针对不同的型号，每个迭代处理的 DataBlock 可能存在差异**，详见约束说明。
> `count`：参与计算的元素个数。…最大处理的数据量不能超过 Unified Buffer（UB）大小限制。
> `dst`/`src`/`srcOffset`：**LocalTensor 的起始地址需要按照 32 字节对齐**。

配套原文（A2 每次迭代搬多少）：来源 <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gatherb_ISASI.html>

> `repeatTime`：指令迭代次数，**每次迭代完成 8 个 DataBlock** 的数据收集，取值范围：repeatTime∈[0,255]。
> `offset`：…偏移地址后**需要 32 字节对齐**。

**可复制的推导**（本单的定量结论）：
`8 DataBlock × 32 B = 256 B = 64 个 fp32 / 迭代` ⇒ 2048 元素一个平面 = **32 次迭代**，两个平面 **64 次**。
按 `FACTS.md` §58.1 的依赖链价 `max(73, lanes×0.036)`，每次迭代 ≈ 73 cycle ⇒ `64×73 = 4672` ≈ 实测 **4874（1.19 cycle/元素）**。
⇒ **1.19 是"指令宽度 64 元素/迭代"的结构价，换表形态/换等差表达式都动不了它。**

---

## §7 `DeInterleave` / `Interleave`：A2 不支持

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_rearrange_ISASI/DeInterleave.html>
版本：master。适用：想找"官方解交错原语"的人，先拿这段省额度。

> - Ascend 950PR&950DT 系列产品：支持
> - Atlas A3 系列产品：不支持
> - **Atlas A2 系列产品：不支持**
> - … KirinX90 处理器系列产品：支持

---

## §8 `TransDataTo5HD`：A2 支持 fp32，但地址必须 32 B 对齐 ⇒ 对"步长 2 抽取"无效

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/TransDataTo5HD.html>
版本：master。适用：任何"用转置原语绕开 `Gather`"的想法。

> 本接口**单次 repeat 内可处理 512 Byte 的数据（16 个 DataBlock）**，根据数据类型不同，支持不同 shape 的矩阵转置，同时还可以支持多次 repeat 操作。
> `dstList`/`srcList`：**NCHW_CONV_ADDR_LIST_SIZE 固定长度为 16** …**LocalTensor 的起始地址需要按照 32 字节对齐。**
> 「当数据类型位宽为 **32 位**时，每个 DataBlock 包含 **8 个数**，从指定的 16 个 DataBlock 中的对应位置取值，组成 2 个新的 DataBlock 放入目的地址中。」
> 数据类型（A2）：`int8_t、uint8_t、int16_t、uint16_t、half、int32_t、uint32_t、float`

推理（我的）：相邻源 DataBlock 起点差 **32 B = 8 元素 = 4 个点**；要拿连续 x 必须相邻源块差 8 B，与 32 B 对齐冲突 ⇒ **无解**。

---

## §9 `Transpose`：普通形态 16×16 且**只收 16 位类型**；增强形态收 fp32 但语义是矩阵转置

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_layout_conversion/Transpose.html>
版本：master。适用：同上。

> Transpose 接口用于实现 **16*16 的二维矩阵数据块转置**或者 [N,C,H,W] 与 [N,H,W,C] 数据格式互相转换。
> 普通转置数据类型（A2）：`int16_t、uint16_t、half` ← **没有 float**
> 增强转置 `Transpose(dst, src, sharedTmpBuffer, transposeParams)` 数据类型（A2）：`int8_t、uint8_t、int16_t、uint16_t、half、int32_t、uint32_t、float`
> 约束：`hSize*wSize*sizeof(T)` 需要保证 **32 B 对齐**；`src`/`dst` 起始地址 32 B 对齐；需要额外 `sharedTmpBuffer`。

⚠️ **"增强形态能不能直接解交错"是未决的**（我推的是不能，见 `DEINTERLEAVE.md` §1.6；有实测推翻则以实测为准）。

---

## §10 `PairReduceElem`（相邻两元素归约）：A2 不支持

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/reg_vector_compute/reduction_compute/PairReduceElem.html>
版本：master。适用：任何"在交错域直接算 d²"的想法。

> - Ascend 950PR&950DT 系列产品：支持
> - Atlas A3 系列产品：**不支持**
> - **Atlas A2 系列产品：不支持**
> 将传入的 `srcReg` 中**相邻两个数值相加**，并将产生的结果保存在 `dstReg` 中的低位位置。
> 求和后，`dst` 中仅前一半元素为有效数据，后一半填充为 0。

---

## §11 归约结果直接进 SPR（**q-vs 线的正面候选**）

来源：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/reduction_compute_aux_config/GetReduceRepeatSumSpr_ISASI.html>
版本：master。适用：想把"每查询一次 V→S"降到"每批一次"。

> 获取 `ReduceSum` 接口的计算结果…计算结果以**全局变量形式存储，可以随时调用获取**。
> `template <typename T> __aicore__ inline T GetReduceRepeatSumSpr()`
> 约束：仅支持配合 `ReduceSum` 的 **tensor 前 n 个数据连续计算接口** 使用。
> 数据类型：`half`/`float`。产品支持：**Atlas A2 支持**。

配 `ReduceRepeat`：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/reduction_compute/ReduceRepeat.html>
（A2 支持；`repeatTime∈[0,255]`；`reduceType ∈ SUM/MAX/MIN`；**每个 repeat 产出一个结果、按序写入 dst**）
⚠️ **文档没有说"从 SPR 取标量"的代价** ⇒ 不许据此断言"无 pipe drain"，必须靠 `msopprof` 判。

---

## §12 社区同族算子（radius）实测表 —— 只许当量级参照

来源：`build/cb01/extintel/_rival_design/KuaaMU__docs__design.md`（[本仓已落盘的二手材料]，原仓
<https://gitcode.com/cann/ops-gnn>，任务「2026 年 8 月社区任务 · radius」）。
硬件：**Ascend 950PR**；口径：warmup 20 / iters 100 / `perf_counter`（**含 Python host**）；K=32；`randn` 3D。

| dtype | N | r | A100 (µs) | 预算 0.6×A100 | 该队实测 (µs) |
|---|---|---|---|---|---|
| fp32 | 8K | 0.8 | 2118 | 3530 | **2644** |
| fp32 | 16K | 0.5 | 3916 | 6527 | **3228** |
| fp32 | 32K | 0.3 | 8446 | 14077 | **5125** |
| fp32 | 64K | 0.2 | 20830 | 34717 | **7959** |
| fp16 | 8K | 0.8 | 2269 | 3782 | **2941** |
| fp16 | 64K | 0.2 | 28418 | 47363 | **8636** |

⛔ **禁止入账**：硬件差两代、shape 不同、口径含 host、任务验收标准不同。只能写"量级参照"。

它们的核心手段原文（可复制，用于论证"为什么我们不能照抄"）：

> 按 `PlatformAscendCManager::GetCoreNumAiv()` 取全部 AIV 核（**56 个**）
> 块 `b` 负责连续区间 `[b*queriesPerBlock,(b+1)*queriesPerBlock)`…相比全局 grid-stride…避免 7/8 核空闲（**实测 kernel 4.4ms → 1.5ms**）
> 一旦 `idx >= top[K-1]` 即 break（早停，剪枝 **4.8x**）
> SIMT 启动路径**不按值传聚合结构（已证实不可靠）**，改由 GM 指针传递

⚠️ 最后一条"顶 K 就 break"**违反我们的扫描序 first-K 契约** ⇒ **不可抄**。

---

## §13 冠军仓的 profiling 口径（二手，但与我们该走的路线一致）

来源：`build/cb01/extintel/src_judge-only.md`（[本仓落盘的二手转写]，原
`https://raw.githubusercontent.com/wuooo339/JustKernel/main/docs/judge-only.md`）
适用：论证"仿真器只当机制判别器、不当计时器"。

> L15：已验收环境为 Ubuntu 22.04 / WSL2、CANN 9.0.0 和 Ascend910B4 仿真库。不安装或分发 NPU 驱动。
> L36：**性能采集始终只有 1 槽**
> L40：PVModel 全量功能仿真 + CAModel / `msopprof` 详细性能采集，按输入包固定选择代表点
> L42：功能仿真默认每点最多 **1800 秒**，整次实验最多 **3600 秒**…编译和详细性能采集的单阶段上限仍为 **600 秒**
> L54：**CPU 仿真指标不换算成 NPU 耗时或官方分数。**

---

## §14 官方 UB-bank 冲突与非对齐搬运的既有抓取（本仓已有，索引在此）

| 内容 | 位置 |
|---|---|
| 35 页官方「性能优化实践」逐字抓取 | `build/doc-perf/CANN_PERF.md` + `_parts/p00_index.md`…`p09_final.md` |
| 未抓清单（20 页，含 `l2_cache_mode_config`、`vecin_vecout_reuse`、`reduce_non_contiguous_transfer`） | `build/doc-perf/_parts/p00_index.md` 末尾 |
| API 逐字抓取（`Gather`/`GatherMask`/`DataCopy`/`DataCopyPad`/`Arange`/`SyncAll`…） | `build/doc-api/CANN_API.md` |
| 内核类型四条的权威页 | <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html> |
