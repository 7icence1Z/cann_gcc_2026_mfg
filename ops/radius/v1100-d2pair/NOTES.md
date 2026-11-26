# v1100-d2pair · D=2 距离改在**交错域**算，取消拆平面 `Gather`

> 作者：`spr-us`（性能攻坚手子代理）。**未发**（本包没有 sid；我方无发炮权，按 brief §8 一律交 lead 发）。
> 本包只改一件事：**`DD==2` 的 `d2` 计算形态**。其余（写端、压实、burst、块循环、tiling、host）逐字节同父包。

## 0. 血统

| 文件 | 字节 | md5（本包） | md5（父包 v940-c2vec） |
|---|---|---|---|
| `op_kernel/radius.cpp` | 142 156 | `A5EBF920DF56002B6616BC442C4E21F9`（+8 093 B，其中 ~6.5 KB 是注释） | `3FDCDA816CE866E4E122719D2524F237` |
| `op_host/radius.cpp` | 12 394 | `0EF3BB2B99F536484B11AAAA63611DA5` | 同左（**未动**） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` | 同左（**未动**） |
| `op_kernel/tiling_key_radius.h` | 322 | `617ECDA0A215F355F7493123EB2FEFC3` | 同左（**未动**） |
| `NOTES.md` | 13 313 | `85517332715BB0FE6177DD76F6159E62` | `ABED69C677A10FD6AEC0D6F9B8B18A17` |

父包 `ops/radius/v940-c2vec` 是我方当前在判题机上的全shape基线（8/8 Pass，逐格
`8.850 / 7.240 / 67.969 / 1301.4 / 905.8 / 413.5 / 8.983 / 7.297` µs）。整目录 `Copy-Item` 后改，**没有第二处改动**。

## 1. 唯一变量（具体到文件与行）

`ops/radius/v1100-d2pair/op_kernel/radius.cpp`：

| 行 | 内容 | 作用 |
|---|---|---|
| L940–L962 | `#if defined(FPGATE_LAND)` 内的 `PairReduceSum<T>` shim | **只在本地门禁生效**（`FPGATE_LAND` 由 `build/research/2dtile/shim2dt.h` 定义，判题机永不会定义它）⇒ 本地能校验数值，真机用官方 API |
| L1038 | `LocalTensor<float> pat(TPosition::VECCALC, oC0, 2u*NB)` | 2 周期图案槽，**落在 `c0/c1` 的地址上 ⇒ 不新增 UB、`ubEnd` 逐字节不变**（避免 AGENTS §5 第 5 条"UB 布局移位惩罚没碰的 shape"） |
| L1131–L1157 | `const bool pairOK = (DD==2) && (!segGate) && (a.head==0) && (nq==1);` | chunk 级门（含 ①~⑤ 的论证注释） |
| L1213 | `const bool pairMode = pairOK && (nvu >= 256u);` | 块级门（`nvu<256` 的尾块、`n=250` 这类小 shape 一律回退原路） |
| L1256–L1267 | `if (!pairMode) { 毒尾 + 3 个 `Gather` }` | **被删掉的就是这 3 条 `Gather`**（D=2 时执行 2 条：`c0`、`c1`） |
| L1297–L1343 | `if (pairMode) { … } else { 原 5 条算术 }` | 新路：8 次标量 `SetValue` 铺 4 个周期 + 倍长 `Muls` + `Sub` + `Mul` + `PairReduceSum` |

**新路的数学**：设块内点已按 `[x0,y0,x1,y1,…]` 交错存放（`raw`，长度 `LE2 = 2·al`）。

```
pat  = [y0,y1,y0,y1,…]                       (4 个周期 = 8 lane 种子 + 倍长 Muls×1.0f 到 LE2)
s    = raw − pat = [x0−y0, x1−y1, x2−y0, x3−y1, …]
s    = s*s
d2   = PairReduceSum(s) = s[2i] + s[2i+1] = (x0−y0)² + (x1−y1)²     ← 逐位等于原式
```

**逐位相同的理由（三条，缺一不可）**：
① 减法次序与原式一致（`Adds(c0,-yy0)` ≡ `x0−y0`；`Sub` 的 `src0−src1` 位置对应 `raw=点坐标`、`pat=查询坐标`）；
② 平方与加法次序一致（原式 `d2 = dx²; d2 += dy²`；新式 `d2 = s[2i] + s[2i+1]`，同样是"x 项 + y 项"一次舍入）；
③ 没有 FMA / 没有断言外的重结合 ⇒ **末位不变**。

## 2. 为什么不是已封方向

| 已封方向 | 为什么它不是这一炮 |
|---|---|
| `Gather` 平面换位（`VEC_CH` 扫） | 那些是"换色"的 `Gather` 参数扫描，**仍然每块 2·nvu lane 的 gather**；本包是**把这两条 gather 整个删掉**（lane 数降为 0） |
| `DataCopyPad` 解交错（`NRC_GM_PLANE`） | 那条要求 GM 侧按平面分开；本包**不动搬运**（`dc` 计数器逐用例相同），只动计算域 |
| 造表向量化（v365/v370/v371/v640 四发 RE） | 那族是 `int32` 向量算术；本包**一次 `int32` 向量算术都不用**（`Muls`/`Sub`/`Mul` 全是 fp32，`PairReduceSum` 是 fp32 专用） |
| `Arange`（官方下架/换名） | 本包不用它。但官方 `Arange` 页自己写明"8 个 SetValue 种子 + 倍长 Adds 到 64"⇒ **本包的图案构建正是这个形状，只是把 `Adds` 换成 `Muls×1.0f`（保 `-0.0`）**，且循环到 `LE2` 而不是 64 |
| 块级 AABB 预筛 | 无关（不剪枝、不改访问次序） |
| `blockDim` 扫 | 无关（host 未动） |

**新增 API 只有一个**：`PairReduceSum`。官方 A2/A3 支持已逐字核对
（`CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0085.html`）：
`PairReduceSum<T, bool isSetMask=true>(dst, src, repeatTime, mask, dstRepStride, srcBlkStride, srcRepStride)`，
fp32 每 repeat **源 64 元素 → 32 输出**，`dstRepStride` 单位 **128 B**、`srcRepStride` 单位 **32 B**（fp32 下 = 8 元素），
语义 `{1,2,3,4} ⇒ {3,7}`（即 `src[2i]+src[2i+1]`）。本包传 `repeat = LE2/64, mask = 64, dstRepStride = 1, srcBlkStride = 1, srcRepStride = 8`
⇒ 源连续（8 个 32 B block = 64 个 fp32）、目的连续（1×128 B = 32 个 fp32）⇒ **无洞、无重叠**。

## 3. 预期增益（`[UNVERIFIED]`，本机无 NPU 不能计时）

| 格 | 现状 µs | 预期 µs | 量纲账（每查询 = 每核 1 块） |
|---|---|---|---|
| **c2** | 7.240 | **6.46 ~ 6.65** | 删 2×512 lane-gather × 1.19~1.5 cycle/lane = **1218~1536 cycle**；新增 ≈130~160 cycle ⇒ 净 **−1058~−1406 cycle = −0.59~−0.78 µs** |
| **c8** | 7.297 | **6.63 ~ 6.80** | 删 2×448 lane-gather = 1066~1344 cycle；新增 ≈130~160 ⇒ 净 **−906~−1214 cycle = −0.50~−0.67 µs** |

两格每核**只跑 1 个块**（c2：首块填满即 `remain==0` 提前退出；c8：`a.n=448 < NB=2048` ⇒ 单块），
所以"每块省多少"就是"每核省多少"。`t0(20)=5.090` 的入场+块税与机身无关，这里不动它。

⇒ **均分 +1.2 ~ +1.4**（c2/c8 各 0.069 分/1%）。**50 分线（= 1.5·tbest = 6.791 / 6.990）两格都会过**
（c2 现在 1.599×、c8 1.566×，只差 6.2% / 4.2%）。且它与 `v998-vecout`（写端向量化，c2/c8 各 −0.17 µs）**可叠加**：
两条叠起来 c2 ≈ 6.29~6.48 / c8 ≈ 6.46~6.63，仍在线内。但它到不了 `tbest`（c2 的 `t0(20)=5.090` 就已经高于 `tbest=4.527`）。

**`[UNVERIFIED]` 的依据链**：`Gather` 单价 1.19~1.5 cycle/lane 来自 `v624-setfloor`/`v626-vecfill` 的判题读数反解
（prep 1.597 µs 含 3 条 448-lane `Gather` + 造表 + 点 DMA；压实 448-lane `GatherMask` ≈ 840 cycle），
不是本机实测；`PairReduceSum` / `Muls` 的吞吐按"64 lane/cycle 的向量写 + 1 条指令槽/调用"估。

## 4. 预登记反证条件（**写死，不许事后改**）

按以下几档，任何一档命中即判**机制死**，不再为它花额度：

1. **c2 < 6.94 且 c8 < 7.00**（即两格各掉 ≥ 0.30 µs）⇒ 机制成立，允许往上叠。
2. **c2 ≥ 6.94（掉 < 0.30 µs）** ⇒ gather 的单价不是 lane 级吞吐价（≤1.0 cycle/lane）或 `PairReduceSum` 自身慢于估，
   **交错域族死**，不许再试 `PairReduceSum`/`PairReduce` 的别的排版。
3. **c2/c8 任一格变慢 ≥ 0.10 µs** ⇒ 倍长图案的"标量→向量"屏障被串进了每查询关键路径（`PipeBarrier<PIPE_ALL>` 一次 ≈ 一个查询的 8%），
   该实现退场；**能不能救取决于"图案能否摊到块级只建一次"**（本包因查询坐标每查询不同而做不到）。
4. **编译失败** ⇒ 用 `python -B build\_read_compile_msg.py <sid>` 读 `result[i].msg`（`query` 不打印该字段）。
   最常见两种：`PairReduceSum` 不在判题机工具的签名表内（⇒ 换 `PairReduce`/`BlockReduce` 或退场）；
   `Muls` 的 `LocalTensor` 偏移重载不可用（⇒ 改 `Muls(pat.CreateOffset(L), …)`）。
5. **c1/c7 必须不动**（±0.1 µs）：它们是 D=3，`pairOK` 的 ① 就挡住；若 c1/c7 也动 ⇒ 说明改动泄漏到了非目标格，
   先查是不是 UB 布局被动过（本包 `ubEnd` 理论上应逐字节不变，`_suite_vec` 的 `cells` 用例只证语义、证不了布局）。

## 5. 生效格（**哪 8 格里的哪几格真的会执行这条新路**）

**只有 c2 与 c8**，两格都被**双重门**卡住，其余六格一条指令都进不去：

| 格 | 入口 | 真的进新路的证据（本地可核） |
|---|---|---|
| **c2** | `RadiusRunSegVecF32` → `RadiusGridScan<2,false>`（`bx>1` 但 `nq==1` 的分段臂） | `m=20`、`blockDim=20`（host L112-114）⇒ **每核 1 条查询** ⇒ `nq==1` ✓；`k=32<64 ∧ D=2 ∧ !fp16` ⇒ `NB=512` ⇒ 整块 `nvu=512` ✓；`segGate = (qs1-qs0)·k = 1·32 < 4096` ✓；`a.px=b·448`（448 是 4 的倍数）⇒ `head = rb & 3 = 0` ✓。本地 `probe_pair.py` 的 `m20-d2-f32-bn40` 行正是这个形态：**Δvec = +800 = 20 核 × 8 块 × 5** |
| **c8** | fp16 臂 `RadiusGridScan<2,true>`（`bx==1 ∧ by>1`） | `m=20` ⇒ 每核 1 条 ✓；`bx==1` ⇒ `a.n0=0` ⇒ `head=0` ✓；`NB=2048`（fp16 不走 512 档）⇒ `nvu=448 ≥ 256` ✓；`segGate = 32 < 4096` ✓。本地 `m20-d2-f16-bn40` 行：**Δvec = +280 = 20 核 × 2 块 × 7** |
| c1 / c7 | `RadiusGridScan<3,*>` | **①** `DD==2` 不成立 ⇒ 新路编不进去（模板特化里 `pairOK` 是编译期 `false`） |
| c3 | `RadiusGridScan<2,true>`（fp16, k≥64, n≈16384） | `m≈1500` ⇒ 每核 ≈75 条 ⇒ `nq==1` 失败；且 `segGate = 75·64 = 4800 > 4096` ⇒ 双重挡 |
| c4 / c5 / c6 | 分段臂 / `NB=4096` 档 | c4/c5 `segGate=(qs1-qs0)·k > 4096` ⇒ `!segGate` 失败；c6 单批 `m≥1040` ⇒ 每核 ≥52 条 ⇒ `nq==1` 失败 |

## 6. 门禁读数（本机，全部本轮跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 29 用例 A/B 逐字节 | `python -B build\_suite_vec.py v1100-d2pair` | **PASS 29/29** |
| cells 臂 8 用例 | `python -B build\_suite_cells.py v1100-d2pair` | **PASS 8/8** |
| 分段臂 13 用例 | `python -B build\_suite_seg.py v1100-d2pair` | **PASS 13/13** |
| 金标 | `python -B build\_golden_cmp.py v940-c2vec v1100-d2pair` | **PASS 8/8**（逐字节相同，最大 5.16 MB） |
| 发炮前检查 | `python -B build\_prefire_check.py "ops\radius\v1100-d2pair" --parent="ops\radius\v940-c2vec"` | **PASS**（0 err / 0 warn，差分 **91 行**） |
| AICore 强转 lint | `python -B build\freesmall-tabfloat\lint_aicore_cast.py "ops\radius\v1100-d2pair"` | **OK**（0 处可疑） |
| **判题拓扑 bn=40** | `python -B build\v1032_pc.py v1100-d2pair 40` | **PASS 8/8** |
| **§9⑳ 专用探针**（bn=40 + 分支执行证明） | `python -B build\spr-us\probe_pair.py` | **PASS 16/16** |

### §9 第 20 条要求的"每核 ok 计数 + Σnq == m"

**门禁（bn=1）对本包机制零覆盖**：29 个用例 `m ≥ 33` ⇒ 每核 `nq ≥ 33` ⇒ `pairOK` 恒 false ⇒
那些 PASS 只证明"旧路没坏"。故另建 `build/spr-us/probe_pair.py`（新脚本，不进常设门禁），
用 `STAT vec` 计数器把"新分支真的执行了"变成可核的数字（同一个 shim、同一个驱动、只差内核源码）：

| 用例（bn=40，判题拓扑） | `Σnq` 校验 | v1100 `vec` | v940 `vec` | **Δvec** | 归因 |
|---|---|---|---|---|---|
| `m20-d2-f32-bn40`（c2 形态） | `A(bn=1) == B(bn=40)` 逐字节 | 2100 | 1300 | **+800** | = 20 核 × 8 块 × (7 倍长 + Sub + Mul + PRS − 5 原式) = 20×8×5 ✓ **每核 1 条都进了新路** |
| `m20-d2-f16-bn40`（c8 形态） | 同上 | 740 | 460 | **+280** | = 20 × 2 × 7 ✓ |
| `m20-d2-f32-bn40-r0`（`r=0`） | 同上 | 0 | 0 | 0 | `r=0` 向量臂整体短路 ✓ |
| `m33-d2-f32-bn1`（**对照**） | — | 2083 | 2083 | **0** | `nq=33` ⇒ 门关，一行都不进 ✓ |
| `m1-d3-f32-sparse`（**对照**） | — | 33 | 33 | **0** | D=3 ⇒ 门关 ✓ |
| `m1-d2-f32-n250`（**对照**） | — | 0 | 0 | **0** | `n<256` 不进向量臂 ✓ |

**m=1/单核逐用例（把门打开）**全部 `A==B` 逐字节：`n=4097/sparse`、`n=4097/r=2`、`n=300`（`nvu=300 ⇒ LE2=640`，非 64 倍）、
`n=256`（门界）、`n=2049`（尾块 `nvu=1` 回退原路）、`k=64`（`NB=2048`）、fp16 两种、`ign` 开、
以及 `n=2049` 的 9 块循环（**就地毁 `raw` 反复 8 次**，逐字节仍相同 ⇒ 就地复用安全）。

## 7. 风险清单（真机没跑过，全标 `[UNVERIFIED]`）

1. **`PairReduceSum` 的存在性**：只有官方文档 + 本仓 `refs/others/code` 里没搜到用例。属"文档有、本仓无先例"。
   反证：编译失败 → 读 `result[i].msg`。
2. **`Muls(LocalTensor<T> dst, LocalTensor<T> src, T, int32_t)` 的偏移重载**：本仓真机先例是
   `Adds(ixi[L], ixi[0], (int32_t)(st), m8)`（`v719-tabdouble`，8/8 Pass）。`[L]` 偏移写法已证可用 ✓，风险低。
3. **8 次标量 `SetValue` + 1 次 `PipeBarrier<PIPE_ALL>` 在每查询关键路径上**：≈68 + ~10 cycle ≈ 0.043 µs。
   反证见 §4 第 3 条。
4. **UB 布局**：`pat` 落在 `oC0` 上（`pairMode` 下 `c0/c1/c2` 无消费者），`ubEnd` 不变。
   但 `_suite_vec` 只证语义 ⇒ 若 c1/c7/c6 在真机上也动了，先查这条。
5. **fp16**：`Cast(raw, rawH, …, al·DD)` 覆盖 `[0, 2·al)`，比 fp32 的 `nf8`（按 8 lane 取整）多 ⇒ fp16 下 `raw` 尾部是**活的**
   （不是垃圾），但 `PairReduceSum` 只消费 `[0, LE2)`、`CompareScalar` 只消费 `[0, al)` ⇒ 无影响（已在探针 `m1-d2-f16-*` 验证）。
