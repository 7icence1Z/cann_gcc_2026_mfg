# s1-refs —— 索引/偏移表的构造法（只从 `refs/` 取证）

**任务**：找出 `refs/` 里所有「给 `Gather` / `GatherMask` / `Gatherb` / `Scatter` / `ScatterMask` 造索引表、偏移表」的写法，
以及「常量表怎么进 UB」的写法。**本文件只新增这一个文件，未改动任何既有文件（read-only 取证）。**

## 0. 引用记号（dataset 是 JSONL，不是磁盘文件）

仓库里 `refs/算子库_JSONL数据集/算子库_JSONL/` 下是语料库，**里面每行 JSON 记一个源文件**（字段 `path`/`content`）。
下文引用格式：`[DS:<语料>] <记录内 path>:<行号>`，语料缩写：

| 缩写 | 物理文件 |
|---|---|
| `[DS:cann]` | `refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl` |
| `[DS:elec]` | `refs/算子库_JSONL数据集/算子库_JSONL/code_elec.jsonl` |
| `[DS:s5s6]` | `refs/算子库_JSONL数据集/算子库_JSONL/code_s5s6_2024.jsonl` |

`path` 字段**带 mojibake 前缀**（UTF-8 字节按 GBK 解码后的残字，如 `ٷο/`），我只保留 ASCII 尾段；行号是 `content` 按 `\n` 切分的 1-based 行号。
`refs/others/**` 是磁盘上真实存在的文件，正常路径引用。
`refs/eigh-project/*.md` 是**文档**（不是代码），引用时单独标 "doc"。

---

## 1. 结论先行

**① `refs/` 里没有找到「预计算的常量索引表从 GM 用 `DataCopy` 搬进 UB」的实例。** 见 §4，
最接近的只有 `CopyGmTilingToUb`（tiling blob 整块搬进 UB，无仓内调用者）与 `GatherV3`（索引张量是**算子输入**，不是常量）。

**② 「完全避开逐项标量 UB 写」的写法在 `refs/` 里有三种**：
- (a) 一次 `ArithProgression` 铺满整表 —— **0 次标量写**，1 条向量指令（§3.3，NJPJI，活代码）；
- (b) 标量只播种 8 项，其余用 `Adds` 自加翻倍铺满 —— **固定 8 次标量写**（表长 6000 也一样）（§3.1 argsort / §3.2 51-rope / §3.4 ceprei / §3.5 snnu）；
- (c) 整表从 GM `DataCopy` 进 UB —— **0 次标量写、0 条向量指令**（§4，但只找到「输入张量」，没找到「常量表」）。

**③ 关键旁证：radius 试过并炸 RE 的那条路（int32 `CreateVecIndex` + int32 `Muls` 造字节偏移表 + `Gather`），
在别人的、已上榜的点云几何提交里是活的。** 见 §3.6（`TreeLineMinDistance`，3 float/点 AoS → 3 个 SoA 平面，
`Gather(...,0/4/8,...)`，与 radius 的 `Gather(c0/c1/c2, raw, ix, 0/4/8, nvu)` 同构）。
⇒ 与 AGENTS.md「API 可用、位置有罪」的判断一致，且**给出一个「同构但位置不同」的活证**。

---

## 2. 排行表（按「值得抄的程度」降序）

| # | pattern | where (file:line) | produces | live? | 建表点需要向量原语? | worth trying why |
|---|---|---|---|---|---|---|
| 1 | `CreateVecIndex(int32)` + `Muls(...,stride_bytes)` → `Gather(,base)` | `[DS:elec] elec-ops-inspection/…/xdInternet/code/TreeLineMinDistance/op_kernel/tree_line_general_modes.h:174-178`；`tree_line_mode3.h:271-283` | int32 **字节**偏移（`i*12`）+ `Gather` 的 base 0/4/8 分平面 | **是**（AIV 主路径，`offsetsReady_` 一次性） | 是（2 条 V 指令） | 与 radius **同构**（3 float/点 AoS→3 平面、base 0/4/8 逐分量）；证明这条指令序列本身在真机可用 |
| 2 | 标量播 8 + `Adds` 自加翻倍到 6000 + `Muls` → 字节偏移 | `[DS:s5s6] S6//ö/Argsort_unzip/Argsort_zip/op_kernel/argsort.cpp:34-55`、消费 `:314/:316/:380` | 元素 iota（0..5999）→ `Muls(32, 2048)` → int32 字节偏移；同一张表还喂 `Scatter`(:431) | **是** | 是（`Adds`×11 + `Muls`） | **表长 6000 ≥ radius 的 `NB=2048`**，标量写仍是固定 8 次；且 `Gather`/`Scatter` 共用一张表 |
| 3 | 一次 `ArithProgression(int32)` 铺满整表 | `[DS:elec] …/NJPJI_NJPJI_ELEC/code/firecandidatedecodefusion/op_kernel/fire_candidate_decode_fusion.cpp:113-130` | int32 字节偏移（步长 = 平面字节数） | **是** | 是（1 条 V 指令，**0 次标量写**） | 与 radius 的 `Gather(c*,raw,ix,base,nvu)` 逐字同构（6 平面、base 0..） |
| 4 | 标量种子 + `Adds` 翻倍（含「周期」变体）+ 官方注意事项 | `[DS:elec] …/ceprei_Tnx/code/firecandidatedecodefusion/op_kernel/fire_candidate_decode_fusion.cpp:705-767`；`…/snnu_To_the_distant_horizon/…/fire_candidate_decode_fusion.cpp:529-599` | int32 字节偏移表（多张，含周期性 AoS 车道） | **是** | 是 | 唯一给了**实测单价**与「官方反对大量 `SetValue`」出处的写法 |
| 5 | `TransDataTo5HD` / 跨步 `DataCopyPad`：**根本不需要表** | `[DS:elec] …/beizhi/code/pinv/op_kernel/pinv_common.h:42-54 / :56-68`（§3.8）；`refs/others/code/op_kernel/pinv_dsl_common.h:21` | 直接对 UB 做 8×/16× 转置、或按 stride 抽列 | 是 | **否**（纯 MTE/转置） | 若能改成「不建表」，则彻底绕开 RE 位置 |
| 6 | 逐项标量 `SetValue` 循环（= radius 现状） | `refs/others/code/op_kernel/linalg_pinv.cpp:63`；`…/pinv_compact.h:177`（逐字，§3.7）/ `:321`、`:512`（仅计数） | int32 字节偏移 | 是 | **否** | 对照基线，说明未被淘汰 |
| 7 | 8 项 uint32 mask 常量表（`GatherMask` pattern） | `refs/others/code/op_kernel/pinv_compact.h:265-272` | uint32 位掩码（不是偏移） | 是（`packedOutput` 分支） | 否（1 次 `SetValue` + 7 次清零） | 掩码表的建表成本与表长无关 |
| 8 | GM `DataCopy` → UB 索引张量 | `[DS:s5s6] S5//СMantle/case_310b/GatherV3/op/GatherV3/op_kernel/gather_v3.cpp:60` | int32 **元素**索引（来自算子输入） | 是 | **否**（MTE2） | 唯一「0 标量 0 向量」的通路；但源是输入张量 |
| 9 | `Gatherb` | `[DS:cann] …/asc-devkit/docs/zh/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gatherb_ISASI.md:34/49/79` | **32 B DataBlock** 偏移 | doc | 是（要 offset 表） | 粒度 32 B ⇒ 对 4/8 B 步长的去交错**不可用** |

---

## 3. 逐条证据（verbatim）

### 3.1 `argsort.cpp`：8 次标量 + `Adds` 翻倍到 2048，再 `Muls` 成字节偏移
`[DS:s5s6] S6//ö/Argsort_unzip/Argsort_zip/op_kernel/argsort.cpp`

```cpp
   32:         tmp_index = QueueTmp3.Get<int32_t>();
   33:         {
   34:             tmp_index.SetValue(0, 0);
 ...
   41:             tmp_index.SetValue(7, 7);
   42:             Adds(tmp_index[8], tmp_index, (int32_t)8, 8);
   43:             Adds(tmp_index[16], tmp_index, (int32_t)16, 16);
   44:             Adds(tmp_index[32], tmp_index, (int32_t)32, 32);
 ...
   53:             Adds(tmp_index[2048], tmp_index, (int32_t)2048, 2048);
   54:             Adds(tmp_index[4096], tmp_index, (int32_t)4096, 1904);
   55:         }
```
- 类型：`LocalTensor<int32_t>`，UB 缓冲 `QueueTmp3 = 6000 * sizeof(int32_t)`（L30）⇒ **这张表实际建到 6000 项**（`4096+1904`），
  而只花了 **8 次标量 `SetValue` + 11 条 `Adds`**；随后 `Muls` 只取前 2048 项转成字节偏移。
- 消费（字节化 + `Gather` / `Scatter`）：
```cpp
  314:         Muls(tmp_offset.ReinterpretCast<int32_t>(), tmp_index, (int32_t)32, 2048);
  316:         Muls(tmp_offset1.ReinterpretCast<int32_t>(), tmp_index, (int32_t)(32/sizeof(DTYPE_X)*8), 2048);
  380:         Gather(tmp1, xLocal.ReinterpretCast<half>(), tmp_offset, (uint32_t)progress*sizeof(DTYPE_X), this->cycles);
  431:         Scatter(outLocal.ReinterpretCast<int32_t>(), tmp2.ReinterpretCast<int32_t>(), tmp_offset1, (uint32_t)progress*8, this->cycles);
```
- 判读：**`0..2047` 的 iota 只花 8 次标量写**（然后 11 条 `Adds`，每次翻倍），`Muls` 转字节偏移，`Gather` 的 base 是 `progress*sizeof(X)`。
  `Scatter` 用同一张表做写回（`base = progress*8`，即按 32 B 块计）。
- 另一份同样的建表在 L290-310（第二个类）。

### 3.2 `51-rope`：`SetGatherSrcOffset`（8 种子 + `Adds` 翻倍 + `Muls`）——**消费者已核实**
`[DS:cann] _cann_cases_ref/51-rope/code/op_kernel/rotate_interleaved_common.h:97-115`

```cpp
   96: // The minimum amount of data set by offset is 8
   97: __aicore__ inline void SetGatherSrcOffset(LocalTensor<int32_t> &gatherOffset, int32_t count, int32_t srcSizeof)
   99:     for (int32_t i = 0; i < NUM_8; ++i) {
  100:         gatherOffset.SetValue(i, i ^ 1); // XOR with 1 to swap even and odd indices
  101:     }
  103:     int32_t scalarValue = 8;
  104:     while (scalarValue < count) {
  105:         int32_t nextValue = scalarValue * 2;
  106:         if (nextValue < count) {
  107:             Adds(gatherOffset[scalarValue], gatherOffset, scalarValue, scalarValue);
  108:         } else {
  109:             Adds(gatherOffset[scalarValue], gatherOffset, scalarValue, count - scalarValue);
  110:             break;
  111:         }
  112:         scalarValue = nextValue;
  113:     }
  114:     Muls(gatherOffset, gatherOffset, srcSizeof, count);
  115: }
  117: // count < 256 * 64 and count % 8 == 0
```
- 注意：种子是 **`i ^ 1`（奇偶互换）**，不是纯 iota ⇒ 这是「交错对换」表，用途与 radius 不同，但**建表算法**（8 项种子 + 翻倍 + `Muls` 字节化）完全同构。
- `:117` 的前置条件 `count < 256 * 64 and count % 8 == 0` 与 ceprei `:699-701` 的 32 B 对齐要求是同一件事。

- **消费者已核实（6 个兄弟文件都在调用）**，例 `rotate_interleaved_split_s.h`：
```cpp
  211:     SetGatherSrcOffset(gatherOffset, headDim * numHeads, static_cast<int32_t>(sizeof(float)));
  249:     Gather(x[i * bufferNdSize], x[i * bufferNdSize], gatherOffsetCast, 0, bufferNdSize);
```
  同族还有 `rotate_interleaved_split_bs.h:204/247`、`_bs_pad.h:234/276`、`_bsn.h:207/254`、`_bsn_pad.h:214/261`、`_s_pad.h:224/262`。
- 判读：**`dst == src` 的同址 `Gather`**（in-place 重排）在这里是合法且在用的；`count` 可达 `headDim*numHeads`（远超 8）。

### 3.3 `NJPJI`：一次 `ArithProgression` 造「字节偏移表」，0 次标量写
`[DS:elec] …/submissioins/NJPJI_NJPJI_ELEC/code/firecandidatedecodefusion/op_kernel/fire_candidate_decode_fusion.cpp`

```cpp
   62: pipe_.InitBuffer(idxBuf_, TILE * (int64_t)sizeof(int32_t));   // Gather 偏移表（单位：字节）
  113:                 LocalTensor<int32_t> idxI = idxBuf_.Get<int32_t>();
  114:                 SetFlag<HardEvent::MTE2_V>(EVENT_ID1);
  115:                 WaitFlag<HardEvent::MTE2_V>(EVENT_ID1);
  116:                 for (int32_t k = 0; k < (int32_t)PLANE_IN; ++k) {
  117:                     ArithProgression(idxI, (int32_t)0, (int32_t)(PLANE_IN * (int64_t)sizeof(Tf)), (int32_t)n);
  118:                     PipeBarrier<PIPE_V>();
  119:                     Adds(idxI, idxI, (int32_t)(k * (int32_t)sizeof(Tf)), (int32_t)n);
  121:                     LocalTensor<uint32_t> offU = idxI.ReinterpretCast<uint32_t>();
  123:                         if (k == 0) Gather(tx_, rawPred_, offU, 0, (uint32_t)n);
  124:                         else if (k == 1) Gather(ty_, rawPred_, offU, 0, (uint32_t)n);
  130:                         Gather(rawTf_, rawPred_, offU, 0, (uint32_t)n);
  142:                     ArithProgression(idxI, (int32_t)0, (int32_t)(PLANE_PR * (int64_t)sizeof(float)), (int32_t)n);
  147:                     if (k == 0) Gather(gx_, rawPrior_, offU, 0, (uint32_t)n);
```
- 判读：**AoS 6 字段 → 6 个 SoA 平面**，一张 `i*PLANE*4` 等差数列表服务全部 6 个平面，与 radius 的结构逐字对应（`offU` = `idxI.ReinterpretCast<uint32_t>()`，见 L121，不是另一个缓冲）。
- **代价口径要点**：它在 `for k < PLANE_IN` 里**每个平面重建一次表**（`ArithProgression` + `Adds(k*sizeof)` 各一次，共 6 次），
  而不是「一张表 + 标量 base」。snnu（§3.5 `:593-594`）明确主张后一种更省（`Gather` 的 `srcBaseAddr` 就是逐平面的标量字节偏移，平面 k 只需 `base = 4*k`）。
  ⇒ radius 已经是「一张表 + base」的写法，抄 §3.3 时**别连「每平面重建」一起抄**。

### 3.4 `ceprei_Tnx`：`GrowArith`（种子 + 翻倍），附**实测单价与官方注意事项**
`[DS:elec] …/submissioins/ceprei_Tnx/code/firecandidatedecodefusion/op_kernel/fire_candidate_decode_fusion.cpp`

```cpp
  705:     __aicore__ inline void GrowArith(const LocalTensor<int32_t> t, uint32_t target, uint32_t seed, uint32_t period,
  706:                                      int32_t step) {
  714:         uint32_t len = seed;
  715:         while (len < target) {
  716:             uint32_t m = target - len;
  717:             if (m > len) {
  718:                 m = len;
  719:             }
  720:             Adds(t[len], t[0], static_cast<int32_t>((len / period) * static_cast<uint32_t>(step)), m);
  721:             len += m;
  722:         }
  723:     }
  725:     __aicore__ inline void BuildIndexSeeds(const LocalTensor<int32_t> &tP, ...) {
  727:         for (uint32_t k = 0U; k < seedP; ++k) {
  728:             tP.SetValue(k, static_cast<int32_t>(k) * static_cast<int32_t>(PRIOR_ROW_BYTES));
```
配套的调用点与同步（**S→V 必须显式 `SetFlag<HardEvent::S_V>`**）：
```cpp
  749:         BuildIndexSeeds(tP, tR, tO, seedP, seedO);
  756:         SetFlag<HardEvent::S_V>(EVENT_ID1);
  757:         WaitFlag<HardEvent::S_V>(EVENT_ID1);
  761:         GrowArith(tP, rows, seedP, 1U, static_cast<int32_t>(PRIOR_ROW_BYTES));
  766:         PipeBarrier<PIPE_V>();
```
同文件里**可引用的三条定量/出处**（都是他们自己的注释，不是我的推算）：
- `:92-93` 实测单价：「两者相差 (14×224 − 14×25) = 2786 次标量写，却差了 26.76μs ⇒ 每次 SetValue 约 **9.6ns**（≈14 拍）」
  —— 与 radius 的 8.4 ns/项（`ENTRY_DECOMP.md`）同量级，**跨算子可复现的单价**。
- `:141-145`：「末项 = BuildIndexTables 的 16·tileRows 次标量 SetValue（占三档总时间 **32~35%**）…
  官方注意事项也点名了这件事：「**不要大量使用 `SetValue` 对 LocalTensor 进行赋值…若需要大批量赋值，请使用指令接口。**」」
- `:699-701` 一条**硬约束**：「向量指令的操作数起始地址必须 **32 B 对齐（= 8 个 int32）**，落点 `len` 还得是 8 的倍数」
  ⇒ 这解释了为什么种子长度取 8/40/76。
- `:37-38`：「`BuildIndexTables` 内部用 `S_V/ID0` 做标量→向量同步…」+ `:752-755` 解释了**事件 ID 复用的挂死风险**（V/ID0 pending 时别抢 ID0）。

### 3.5 `snnu`：`FastArithProg`（官方 `ArithProgression` 兜底 + 8 种子翻倍）+ 「一张表服务 6 个平面」
`[DS:elec] …/submissioins/snnu_To_the_distant_horizon/code/firecandidatedecodefusion/op_kernel/fire_candidate_decode_fusion.cpp`

```cpp
  530:     __aicore__ inline void FastArithProg(const AscendC::LocalTensor<T> &dst, T first,
  531:                                          int32_t step, int32_t count) {
  534:         if ((count < B) || ((count % B) != 0)) {
  535:             AscendC::ArithProgression<T>(dst, first, step, count);   // 回退官方实现
  538:         AscendC::ArithProgression<T>(dst, first, step, 8);   // 标量播种 8 个
  540:         for (int32_t k = 8; k < B; k <<= 1) {
  541:             AscendC::Adds<T>(dst[k], dst, static_cast<T>(step * k), k);
  544:         for (int32_t b = 1; b < count / B; ++b) {
  545:             AscendC::Adds<T>(dst[b * B], dst, static_cast<T>(step * B * b), B);
```
表语义与「base 复用」的关键注释：
```cpp
  524:     //   offRaw[k*N+i] = 24i + 4k   ⇒ soa[k*N+i] <- rawF32[i*6 + k]
  527:     //   ★ Gather 的 srcOffset 单位是【字节】，dst 下标是【元素】——两者别混。
  593:     //   Gather 的 srcBaseAddr 就是"给整张表的每个 offset 加一个标量字节偏移"，
  594:     //   平面 k 只需 base = 4*k。于是【一张表服务 6 个平面】。
  603:     //   实测对比：一条 6N Gather（V18 口径）大档 22.39；
  604:     //             六条 N Gather（V20 口径）大档 23.91 —— 差 1.5µs，
```
- `:571-599` 是真正的建表处（`for i<8 dR.SetValue(24*i)`、`for s=8..N s<<=1 Adds<int32_t>(dR[s], dR, 24*s, n)`）。
- `:568` 给了另一条定价：「每道 `PIPE_V` 实测约 **40~60 拍**」。
- 判读：**AoS 6 字段（`24i+4k`）/ 5 字段（`20i+4k`）**，与 radius 的 `ix[e]=e*(DD*4)` 是同一族公式；`base=4*k` 分工况与 radius 的 `0/4/8` 完全一致。

### 3.6 `TreeLineMinDistance`（点云几何，AoS→SoA 去交错）—— 与 radius 同构的活证
`[DS:elec] …/submissioins/xdInternet/code/TreeLineMinDistance/op_kernel/`

建表（`CreateVecIndex` + `Muls`，**int32**）：
```cpp
  169:     __aicore__ inline void EnsureMode0PointOffsets()
  172:         if (!offsetsReady_) {
  173:             offsetsReady_ = true;
  174:             auto pointOffsets = offsets_.Get<int32_t>();
  175:             CreateVecIndex(pointOffsets, static_cast<int32_t>(0), tile_);
  176:             VBarrier();
  177:             Muls(pointOffsets, pointOffsets, static_cast<int32_t>(12), tile_);
```
```cpp
  271:         auto off12Int = w[3712U].ReinterpretCast<int32_t>();
  272:         CreateVecIndex(off12Int, static_cast<int32_t>(0), k);
  275:         Muls(off12Int, off12Int, static_cast<int32_t>(12), k);
  283:         GatherPointAoS(w[1600U], w[2112U], w[2624U], w[6144U], off12Int.ReinterpretCast<uint32_t>(), count);
```
消费（**`Gather(,0/4/8)` 逐分量去交错，逐字等于 radius 的写法**）：
```cpp
  146: __aicore__ inline void GatherPointAoS(
  150:     Gather(px, ptFloat, off12, 0U, count);
  151:     Gather(py, ptFloat, off12, 4U, count);
  152:     Gather(pz, ptFloat, off12, 8U, count);
  133: __aicore__ inline void GatherSegmentAoS(
  138:     Gather(ax, aos, off, 0U, count);
  139:     Gather(ay, aos, off, 4U, count);
 ...
  143:     Gather(dz, aos, off, 20U, count);
```
同文件还有**种子 8 + `Adds` 翻倍**的 iota（元素索引，非字节）：
```cpp
  118: __aicore__ inline void ExpandStaticIndex64(LocalTensor<int32_t> dst)
  121:     for (uint32_t i = 0U; i < 8U; ++i) {
  122:         dst.SetValue(i, static_cast<int32_t>(i));
  124:     SyncStatic<HardEvent::S_V>();
  125:     Adds(dst[8U], dst, static_cast<int32_t>(8), 8U);
  127:     Adds(dst[16U], dst, static_cast<int32_t>(16), 16U);
  129:     Adds(dst[32U], dst, static_cast<int32_t>(32), 32U);
```
以及**一次造多张不同步长的表**（`4 / 8 / 32 / 12` 步长同处）：
```cpp
  214:         CreateVecIndex(off12Int, static_cast<int32_t>(0), 64U);
  217:         Muls(basePtByte, off12Int, static_cast<int32_t>(4), 64U);
  218:         Muls(pairOffsets, pairOffsets, static_cast<int32_t>(8), 128U);
  220:         Muls(off32Int, off12Int, static_cast<int32_t>(32), 64U);
  221:         Muls(off12Int, off12Int, static_cast<int32_t>(12), 64U);
```
`tree_line_general_modes.h:252-255` 还有「先按 12 造，再从 `tile_` 处按 32 造第二张」的双表写法。

### 3.7 `pinv`（`refs/others/`，本仓磁盘文件）—— 基线同款
- 逐项标量建表 + `Gather`（**column 作 base**）：
```cpp
  // refs/others/code/op_kernel/linalg_pinv.cpp
   61:         auto indices = gather.ReinterpretCast<uint32_t>();
   63:         for (uint32_t i = 0; i < n; ++i) indices.SetValue(i, i * pitch * sizeof(float));
   65:         SV();
   67:             Gather(norms, matrix, indices, column * sizeof(float), n); PipeBarrier<PIPE_V>();
```
  `n = PAD`（小），所以这里逐项成本不高；`#include "pinv_pipeline.h"` 在 L10，**是该 TU 的活头文件**。
- 同文件里另一条**向量化**写法（`CreateVecIndex` + `Muls`，与 §3.6 相同，但表针对 `k` 行）：
```cpp
  // refs/others/code/op_kernel/pinv_pipeline.h
   47:         for(uint32_t row=0;row<k;++row){indices.SetValue(row,row*k*4);perm.SetValue(row,row);}SV();
   50:         uint32_t size=n,pitch=k;
   53:             auto offsets=indices.ReinterpretCast<int32_t>();CreateVecIndex(offsets,int32_t(0),size);PipeBarrier<PIPE_V>();Muls(offsets,offsets,static_cast<int32_t>(pitch*4),size);PipeBarrier<PIPE_V>();
   57:                 Gather(v,a,indices,(p*pitch+p)*4,remaining);PipeBarrier<PIPE_V>();
```
- 带边界钳位的标量表（**表长 > 有效项时填 0**）：
```cpp
  // refs/others/code/op_kernel/pinv_compact.h
  175:         auto indices = gather.ReinterpretCast<uint32_t>();
  176:         if (vectorQuick) {
  177:             for (uint32_t i = 0; i < k8; ++i) indices.SetValue(i, i < n ? i * stride * sizeof(float) : 0);
  178:             Duplicate(norms, 0.0f, k8); PipeBarrier<PIPE_V>(); SV();
```
  同族另两处（`t.cols` 与 `PAD` 版本）在 `:321` 与 `:512`，**本文件未逐字读，只按 grep 计数记录，不作逐字引用**。
- **掩码表（8×uint32，用于 `GatherMask` 的 pattern 形参）**：
```cpp
  // refs/others/code/op_kernel/pinv_compact.h
  265:             auto pattern = red.ReinterpretCast<uint32_t>();
  266:             pattern.SetValue(0, (uint32_t(1) << n) - 1);
  267:             for (uint32_t i = 1; i < 8; ++i) pattern.SetValue(i, 0);
  271:             GatherMask(packed, matrix[r8], pattern, false, 0,
  272:                        {1, static_cast<uint8_t>(n), static_cast<uint16_t>(stride / 8), 0}, retained);
```
  注意：`reduceMode = false`、repeat 参数里第 2 项是**源 repeat 步长（32 B 块数）** `stride/8`。
  另一个变体 `pinv_dsl_common.h:43` 用**标量** `uint8_t(7)` 当 pattern：`GatherMask(d,a,uint8_t(7),true,rows,{1,uint8_t(rows),uint16_t(pitch/8),0},kept)`。
- `Gather` 的统一包装（把 `ReinterpretCast<uint32_t>` 收在一处）：`pinv_dsl_common.h:23/:31/:54`；
  iota 包装：`:341` `pv_iota` → `CreateVecIndex(d.ReinterpretCast<int32_t>(),int32_t(0),n)`；`:2725` `lv_index_iota` 同。

### 3.8 `TransDataTo5HD`：整块转置，**不用任何索引表**
`[DS:elec] …/submissioins/beizhi/code/pinv/op_kernel/pinv_common.h`

```cpp
   42: __aicore__ inline void FastTranspose8x256(LocalTensor<float> dst, LocalTensor<float> src, LocalTensor<float> scratch)
   44:     LocalTensor<float> destinations[16];
   45:     LocalTensor<float> sources[16];
   46: #pragma unroll
   47:     for (uint32_t i = 0; i < 8; i++) {
   48:         destinations[2 * i] = dst[i * 8];
   49:         destinations[2 * i + 1] = scratch[i * 8];
   50:         sources[i] = src[i * 256];
   51:         sources[i + 8] = src[i * 256];
   52:     }
   53:     TransDataTo5HD(destinations, sources, {false, false, 32, 8, 1});
   54: }
   56: __aicore__ inline void FastTranspose16x256(LocalTensor<float> dst, LocalTensor<float> src)
   67:     TransDataTo5HD(destinations, sources, {false, false, 32, 16, 1});
```
- 判读：**16 个 `LocalTensor` 组成地址列表**，`TransDataTo5HD` 一次完成 8×/16× 分块转置；
  地址表本身由 `#pragma unroll` 的**编译期 8 次**循环填（不是运行期逐项 `SetValue`）⇒ **0 次运行期标量写、0 张偏移表**。
- 局限：这是**定长 8/16 路**的转置，radius 的 `DD∈{2,3}` 去交错要的是「步长 8 B / 12 B」的抽列，不是方阵转置 ⇒ 不能直接套，只能作为「不建表」的一条思路。

### 3.9 文档（**不是代码，只作 API 语义出处**）

- `Gatherb`：`[DS:cann] …/scatter_gather/Gatherb_ISASI.md:34`「Gatherb 接口接受输入张量（src）、**DataBlock 偏移张量**（offset），
  根据索引位置将输入张量按 **DataBlock（32 字节）** 收集到结果张量（dst）中」；`:49` `srcBlockStartIndex = offset[i*8+j] // inputType.itemsize`；
  `:122`「偏移地址后需要 32 字节对齐」。⇒ **粒度为 32 B**，对 radius 的 4/8 B 步长去交错不可用。
- `DataCopyPad` 跨步（去交错/抽列）：`[DS:cann] …/asc-devkit/docs/zh/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_GMToUB.md:78`；
  用法出处 `[DS:cann] refs/ascendc-ub` 侧见 `nd2nz_README.md:152/:268/:441`（`copyParams.srcStride = 1;` / `outParams.srcStride = dstNzC0Stride - tileH`）。
- `TransDataTo5HD`：`[DS:cann] Skill/ascendc-performance-best-practices/references/conversion/transpose_vconv_5hd.md:143` `TransDataTo5HD(dstLocalList, srcLocalList, p);`

---

## 4. 「常量表进 UB」——**none found**（只有下面三条近似，逐一说明差在哪）

1. **`CopyGmTilingToUb`：整块 tiling 从 GM 搬进 UB（一条 `DataCopy`，0 标量 0 向量）**
   `[DS:cann] _cann_cases_ref/18-deepseek-sgl-mla-preprocess/code/op_kernel/kernel/kernel_utils.h:367-381`
   ```cpp
   367: __aicore__ inline void CopyGmTilingToUb(__ubuf__ uint8_t *&tilingInUb, const __gm__ uint8_t *tilingInGm,
   370:     uint32_t roundTilingSize = RoundUp(tilingSize, 32);
   375:     pipe->InitBuffer(tilingBuf, roundTilingSize);
   378:     AscendC::DataCopy(tilingUb, tilingGm, roundTilingSize);
   380:     tilingInUb = (__ubuf__ uint8_t *)tilingUb.GetPhyAddr();
   ```
   - **live?** 定义在官方 CANN case 的头文件里，但**归档里没有任何调用者**（全语料搜 `CopyGmTilingToUb` 只有这一行定义）⇒ 只能算「机制可用」，**不能算「这条路径在该算子上跑过」**。
   - 内容：搬的是 **TilingData 结构体**（host 侧填、随 kernel 入参传下来的 GM 块）。**表内容不是索引表**，但机制上「一个 host 预置的 int32 数组躺在 tiling 里、一条 `DataCopy` 进 UB」是完全可行的。
2. **`GatherV3`：索引张量从 GM 进 UB**
   `[DS:s5s6] S5//СMantle/case_310b/GatherV3/op/GatherV3/op_kernel/gather_v3.cpp:60`
   ```cpp
    60:                 AscendC::DataCopy(tempLocal, indicesGm[i * this->SIZE], this->SIZE);
    62:                 tempLocal = tempQueueInt32.DeQue<DTYPE_INDICES>();
    64:                 for (int j = 0; j < this->SIZE; ++j){
    65:                     int32_t index = tempLocal.GetValue(j);
    66:                     outGm(index_x) = static_cast<DTYPE_OUT>(xGm.GetValue(index));
   ```
   - **live?** 是。但 `indicesGm` 是**算子输入张量**（`__gm__ int32*`），且它**没有走向量 `Gather`**，而是逐元素 `GetValue` + GM 标量读 ⇒ 只能证明「GM→UB 搬索引表」这一步在真机上便宜，**不证明「常量表」存在**。
3. **`safety_belt_violation_geometry`：把 tiling 头部 24 B 搬进 UB**
   `[DS:elec] …/xjtu_delicate02/code/safetybeltviolationgeometry/op_kernel/safety_belt_violation_geometry.cpp:1444`
   ```cpp
   1444: AscendC::DataCopyPad(header,tilingWords,AscendC::DataCopyExtParams{1,SCALAR_RATIO?24U:4U,0,0,0},AscendC::DataCopyPadExtParams<uint32_t>{false,0,0,0});
   ```
   - **live?** 是（活代码）。同样只是「常量标量块」而非索引表，且只有 4/24 B。

**⇒ 结论**：`refs/` 里没有任何算子把「预先算好的 int32 偏移表」放在 GM 里再 `DataCopy` 进 UB。
对 radius 来说这条路意味着**新增一个 GM 入参或一段 workspace 由 host 预填**（题面签名固定 ⇒ 只能用 workspace），
`refs/` **不提供**这种用法的先例，用之前必须自己验证 workspace 在 8 格上确实可写可读。

---

## 5. 其他相关但**不是建表**的命中（避免重复劳动）

- `Scatter` 侧的镜像用法（同一张 iota 表灌进去）：`argsort.cpp:431/:506`（`tmp_offset1`）；`:706/:781` 是**注释掉**的死代码。
  `[DS:cann] _cann_cases_ref/17-deepseek-mla-prolog/code/mla_prolog/op_kernel/kernel_mla_prolog_split_n.h:721/:1458/:1554/:1605` 的
  `Scatter(Ckv)` 全是**注释里**的伪代码（`*` / `//` 开头），**不是活调用**——别当证据。
- `InitConstValue`：全语料 104 处 / 40 文件，**本轮没有逐处读**，只在候选清单里；本文件**不引用未见过的行**，不把它当建表手段的候选。
- `ArithProgression` 官方用例（GM 里生成等差数列的完整核）：`[DS:cann] _cann_cases_ref/61-tcuscan-radix-sort/code/kernels/kernel_arithmetic_progression.h:98-107`
  ```cpp
   101:     ArithProgression(tile_lt, start_val, DiffVal, tile_size_);
   106:     Adds(tile_lt, tile_lt, diff_between_block_tiles, tile_size_);
  ```
  同文件 `:47-61` 有一条**重要坑**（`#ifdef ASCENDC_CPU_DEBUG`）：
  「`ArithProgression` instruction uses float under the hood, what might cause problems for large int32 numbers」，
  且断言 `max_val_from_arith_prog <= 16777216u`（2^24）。⇒ radius 的 `e*(DD*4)` 最大 2048×12 = 24576，**远在安全区内**。
- `refs/eigh-project/研读报告-B号-1176362.md:76`（**doc**）描述 `CreateIndicesWithArena`：「`DirectUb` 下先用标量写前 8 个，
  再用 `Adds` 以 8 元素块自增，避开 `CreateVecIndex` 在一次 repeat 长度上的限制」——**该算子的源码不在本仓**（全语料搜 `CreateIndicesWithArena` = 0 命中），只能当**二手文档**，不要当代码引用。

---

## 6. 给 parent 的三条可执行判断

1. **「位置有罪」有新旁证**：`TreeLineMinDistance`（§3.6）在真机上用 `CreateVecIndex(int32)`+`Muls(int32,12)` 造 `Gather` 字节偏移表、
   并且 `Gather(...,0/4/8,...)` 逐分量去交错，与 radius 的写法和用途**同构**。
   ⇒ 若 radius 那条路仍然 RE，差别只可能在**落点/对齐/同步**（`oIX` 64 B 对齐、S→V 事件），不在 API 本身。
2. **最小标量改造（固定 8 次写）有 4 个独立先例**（argsort 6000 项、51-rope、ceprei、snnu），且**都写了同一条纪律**：
   种子长度必须是 8 的倍数（32 B 对齐），标量→向量之间**必须显式 `SetFlag<HardEvent::S_V>` / `WaitFlag`**，并且**别抢正在 pending 的事件 ID**（ceprei `:752-755` 踩过挂死）。
3. **唯一「0 标量 0 向量」的路是 GM `DataCopy`**，但 `refs/` **没有常量表先例**（§4）；在 radius 上它要额外占 GM/workspace，
   属于**未经证据支持的新机制**，必须自己验证，不能引用本仓 refs 当依据。
