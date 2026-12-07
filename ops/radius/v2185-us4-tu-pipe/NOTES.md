# v2185-us4-tu-pipe —— µs 四格的 TU 瘦身 + 流水/依赖链整形（八刀）

> **本包未发平台**：`sid = 未发`。所有耗时数字都是 `[UNVERIFIED]`（本机无 NPU / 无 CANN）。
> 本地只做两件事：**语义逐字节对拍**（`build/v2185_verify.py`，5 个二进制、1668 次运行）+ **生成码体积**（`size`/`objcopy`）。

---

## 1. 血统与文件指纹

**血统包 = `ops/radius/v2136-c2-thin-unlock`**（整目录递归复制后修改；`v2136` 自身零改动）。

| 文件 | 字节 | md5 | 与父包 |
|---|---|---|---|
| `op_kernel/radius.cpp` | **328 254** | `242c1d827c4720f90c9c51e537475ce2` | +14 242（八刀全是**源码增长、生成码收缩**） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | **逐字节相同**（4 个 `ARGS_SEL`、零 `ASCENDC_TPL_KERNEL_TYPE_SEL`） |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` | **逐字节相同**（`workspace[0] = 0`） |
| **合计（上传面）** | **356 047** | — | 红线 390 000 ⇒ 余量 **33 953 B** |

父包合计 341 805 B ⇒ 本包 **+14 242 B（+4.17%）**。
**⚠️ 但生成码是收缩的**：同一个 `SMALL_US=true` 实例（`PD` 父包 / `ND` 本包，同一 shim、同一驱动、只换内核源码）
`.text` = **216 848 → 134 960 B（−81 888 B，−37.8%）**。这 14.2 KB 源码买的是 80 KB 生成码 ——
八刀里 `刀 1` 的价值就在这里，**不在源码字节**（`if constexpr` 剪枝不改源码长度，只改实例化结果）。

其它指纹：`noinline` = **5 处**（父包 5）；CRLF = **0**、裸 CR = **0**；新增行 229 条（其中 21 条带 `[v2185` 标记）。

---

## 2. 唯一变量与不可拆性论证

判题 µs 四格（`c1/c2/c7/c8`）走的是 **`SMALL_US = true`** 这个独立模板实例
（host `wide_axis = (n >= 8192) || (m*k >= 65536)`，`SMALL_US = !wide_axis`；ms 四格 `c3/c4/c5/c6` 是 `SMALL_US = false`）。
⇒ **本包八刀全部落在 `SMALL_US=true` 才可达的代码里**，ms 那个实例的目标码**逐字节不变**（见 §5.2 的证据）。
八刀是**一个变量**（"µs 四格的机身"）的八个正交分量，拆开发炮会互相掩盖读数 ⇒ 合包，逐刀论证如下。

### 刀 1（L3422–3483）TU 瘦身：`SMALL_US` 专用实例整段裁掉向量回退臂

`RadiusRunRange` 里 `RadiusQueryCells` / `RadiusUbDirect` / `RadiusRunSegVec` / `RadiusTile4Scan` /
`RadiusGridScan` / `RadiusVecGateScan{,Half}` 全部包进 `if constexpr (!SMALL_US)`；`RadiusRunRangeBlocked`
的调用点从 `#endif // RADIUS_HAVE_VEC` **之前**搬到之后（L3478–3483），也包进 `!SMALL_US`。

**为什么安全（三层）：**
1. `SMALL_US=1` 的唯一入口是 `radius()`（L5607+）的薄路径，那里先调
   `RadiusSmallDirect(fa, q0, q1, 0, ze, 0, ze, true)`（`entryFull = true`，所有调用形态里**最宽**的一档）。
2. 父包 L3336–3338 那段 `if constexpr (SMALL_US) { if (RadiusSmallDirect… ) return; }` 用的是
   `entryFull = false` ⇒ 判据是入口的**严格子集**（唯一差别：`(kk & 7) != 0` 时它直接拒），
   而它只在"入口已经拒了"之后才可能被执行 ⇒ **恒再拒一次，纯死代码**，删除。
   （静态门禁 `re.search(r'if constexpr \(SMALL_US\)\s*\{\s*\n\s*if \(RadiusSmallDirect')` 必须为空 —— 现为空。）
3. 于是 `SMALL_US=1` 一旦回退，只剩"逐查询标量 `RadiusScanQuery`"这一条语义正确的路；
   它是 golden 的**字面实现**（题面 L254 + L279 逐槽规则），只会更慢、不会更错。
   `bn=1`（75 条查询挤一个核、超出薄路径 `nq <= 16` 门）这一档的 139 个用例实测：回退臂 `vec == 0`
   （纯标量，AGENTS §9 ⑳ 的"新分支一次没跑"陷阱在本包是**主动选择**，且该形状不在判题四格内）。

**判题四格的兑现**：`bn=20` 时 `direct = 20/20`（父包 20/20），`bn=40` 时 `40/40` ⇒ **逐核 `ok = 1`、零回退**。

### 刀 2a（L2727+）`segA` 的 `-1` 预填：`rem` 条 → 1 条

`segA`（c2 档）原先每查询一条 `Duplicate(tmpf[t*asw], -1.0f, kk8i)`，`rem` 条；改成循环前
`Duplicate(cS[q0*kk8], -1.0f, rem*kk8i)` 一条整段预填。落点/长度都是 `kk8 = ceil8(k)` 的倍数 ⇒ 32 B 对齐（§4 表）。
非 `segA` 支**保持原样**（`Duplicate(tmpf…)` 在循环内）。

### 刀 3（L2489+ / L2585）`DD != 2` 的毒尾上提到 `MTE2_V` 之前

`if constexpr (DD != 2)` 的 `[pf, al)` 毒尾（`c0/c1/c2` 填 `GRID_FAR`）从 `Gather` 之后搬到
`SetFlag<HardEvent::MTE2_V>(0)` **之前** ⇒ 与在飞的 x/y `MTE2` 完全重叠。原位置只剩三条 `Gather`。
**溢出审计**：毒尾只写 `[pf, al)`（≤ 64 lane，`pf = (nvu/64)*64`、`pfl = al - pf` 是 64 的倍数）,
`Gather` 只写 `[0, nvu) ⊆ [0, pf)`；DMA 目的地是 `oRAW`/`oRAWH`/`oYDC`，与 `oC0/oC1/oC2` 不相交 ⇒ **不踩**。

### 刀 3c（L2570+）`DD == 2` 毒尾：`PipeBarrier<PIPE_ALL>()` → 精确 `S_V`

该屏障只承担 `c0.SetValue/S.setValue`（标量）→ `Duplicate`/`Adds`（向量）这一条依赖；
`PIPE_ALL` 唯一"额外"的作用是顺手排空了 y 的 DMA，而那条依赖的**真闸**是 ~L2560 的
`MTE2_S`/`V_S` 等待（仍在）⇒ 换 `SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);` 正确且更省。

### 刀 4（L2613+ / L2670）距离链 `8 → 4`（`DD==3`）/ `5 → 3`（`DD==2`）

第三维的平方项原来**复用 `tt`**（`Adds(tt,c2,-yy2)` 覆盖已消费的 `tt`），于是 `Mul/Add` 串成一条长依赖链。
改用**死区** `oRAW` 作为 `dz`（解交错之后 `raw` 的 24 KB 无消费者，`rem*asw <= 4096` lane 放得下）：
`Adds(c0,-yy0)`、`Adds(c1,-yy1)`、`Adds(dz,c2,-yy2)` 三条**互不依赖**；三个 `Mul` 一条屏障；
`Add(d2,d2,tt)`、`Add(d2,d2,dz)` 收口。
**逐 lane 算术序不变**（`((dx²+dy²)+dz²)`，与父包同序）⇒ **bit-exact**（§5 的 `ND == PD` 逐字节已证）。
指令条数不变（`DD=3`：3+3+2 = 8 条），**改的是串行深度**：`8 → 4` / `5 → 3` 段。

### 刀 5（L2634+ / L2870）`qv` 的 `nq` 条 `Duplicate` 上提到批次循环之前

落点 `oIX+4096..oIX+8192`，批次循环只动 `pmsk`（前 1 KB）与 `cS`（前 4 KB）⇒ **不冲突**；
必须留在 `ix` 那批 `Gather` 之后（`qv` 依赖 `qs0`，不依赖 `ix`，但屏障关系要保持）。原位置只留 `PipeBarrier<PIPE_V>()`。

### 刀 6a/6b（L2792+ / L2835+）`segA` 支：窗号缓存 + `alOK` 结构性对齐门

* **6b**：`px[b]`/`px[b+1]` 是 **GM 标量读 ≈ 73 cycle/次**；同一窗内相邻查询重复读同两个值 ⇒
  缓存 `scBc/xbc/xbec`，只在窗号变化时重读。**纯标量、无语义风险**。
* **6a**：`segA` 的三段回填（head / tail / 环绕尾）原来逐 lane `cS.SetValue`（标量，最贵）；改成
  `if (alOK) { 三条 Adds } else { 原标量链 }`，`alOK = ((ch|nb|nc|s0|rowOff) 全 %8 == 0)`。
  **这是本包唯一一处"数据相关下标的向量写"**，所以必须物理落在闸内 —— 静态门禁按花括号配平
  取 `} else {` 的整段体，断言**兜底分支里零向量写**（现通过）。

### 刀 7（L2506+）`k % 8 != 0` 的写回掩码：一条解析式 `Duplicate` 取代 `nq × SetValue`

`prow = kk8 >> 3`、`lastb = (1 << (kk & 7)) - 1`：
`prow == 1` → `lastb * 0x01010101u`；`prow == 2` → `(0xFF | lastb<<8) * 0x00010001u`；`prow == 4` → `0xFFFFFF | lastb<<24`；
`prow == 8`（`kk ∈ [57,63]`）**保留旧形态**（`Duplicate(-1,32)` + `nq` 条 `SetValue` + `S_V`）。
128 B 一次写满 = `mkp` 的全部容量。c8 的 `k % 8 != 0` 正是这一档。

### 刀 8（L2970+）收尾 `PipeBarrier<PIPE_ALL>()` 门控在 `gdma < gtot`

只有"真有标量 GM 存"时才需要收尾排水；`gdma == gtot`（本核没有跨出行写）时省掉。

---

## 3. 与已闭方向的关系（为什么不是重复劳动）

* AGENTS §0.5 已闭的是：造表向量化（4/4 RE）、`blockDim` 四扫、屏障**换原语**、写端攒批、`NB` 一刀切、
  `qgrid`/AABB 预筛、`CreateVecIndex`/`Muls<int32>`/`ArithProgression`。
  **本包一条都不碰**：不动造表、不动 `blockDim`、不动 `NB`、不动写端结构、不动索引族。
* 刀 3/3c/8 属于 §0.5 第 3 条里"**换原语**已闭、**减数量**没闭"的那一半 —— 本包**减数量**（+精确化），
  不引入任何新的屏障原语。
* 刀 1 是**新维度**：此前所有包都在"加/减指令"，没人动过"µs 实例里有多少条臂根本不可达"。
  它不改算法、不改语义、不改 ms 实例，只让编译器**别为不可达的臂生成代码**。

---

## 4. 32 B 对齐硬断言（AGENTS §4.1）

新增向量写调用点 **15 个**，逐个在 `build/v2185_verify.py::ALIGN_OK` 里取证（表 18 条，含 3 条父包同形态）：

| 类型 | 调用点 | 对齐来源 |
|---|---|---|
| STRUCT | `Duplicate(c0[pf]/c1[pf]/c2[pf], GRID_FAR, pfl)` | `pf = (nvu/64)*64`、`pfl = al - pf`，`al = ceil64(n)` ⇒ 双 8 的倍数 |
| STRUCT | `Duplicate(mkpi, <pattern>, 32u)` ×4 | `mkpi` 基址 + 0，32 × int32 = 128 B 整块 |
| STRUCT | `Duplicate(cS[q0*kk8], -1.0f, rem*kk8i)` | 起址/长度都是 `kk8 = ceil8(k)` 的倍数 |
| STRUCT | `Duplicate(qv[q*kk8], …, kk8i)` | 同上（刀 5 只搬位置，落点未变） |
| STRUCT | `Adds(dz[t*asw], c2, -yy2[t], al)` | `asw = as = ceil256(al)`；`al = ceil64(n)` |
| STRUCT | `Mul(d2|dz, …, tl)` | 基址 + 0；`tl = rem*as`，`as` 是 256 的倍数 |
| **GATED** | `segA` 三条 `Adds(cS[rowOff…], d2[base…], 0.0f, …)` | 起址/长度全由 `alOK` 闸 `%8 == 0` ⇒ 物理在 `if (alOK)` 内（3/3 已验） |

**兜底分支（`} else {`）零向量写**（静态门禁按花括号配平截取整段体断言）⇒ `alOK` 为假时不会出现
"长度不是 8 的倍数"的 `Adds`。这正是 `v2149` 机制②翻车的同一类 bug（见 §6）。

---

## 5. 本地验证（`build/v2185_verify.py`，新建）

### 5.1 为什么不能只用 `build/_suite_vec.py`

* 该门禁的驱动调 `RadiusRunRange<DD,FP16>(a)`，`SMALL_US` 取**默认 `false`** ⇒ 29 个用例里
  `RadiusSmallDirect` 执行次数 = **0**，对本包八刀**零覆盖**；
* 更硬的问题：`_suite_vec.py` 的**无向量列**（B 列）用 `build/research/2dtile/shim2dt.h`，该 shim **没有**
  `MrgSort` / `Sort32` / `MrgSortSrcList`，而 `RadiusSortGP`/`RadiusGlobalCSR` 在 `RADIUS_HAVE_VEC` 外也要编
  ⇒ **父包 `v2136-c2-thin-unlock` 自己也编不过**（实测同一条 `error: 'MrgSort' was not declared in this scope`）。
  ⇒ 这是**父包就有的 shim 缺口**，不是本包引入的；本包改用 `build/v2154_shim.h`（超集，含 `MrgSort`/`GatherMask`/
  `CompareScalar`/`Cast`/`DataCopyPad`）**双方同 shim 编译**，A/B 才等价。

### 5.2 五个二进制 × 139 个 µs 用例 × 4 档 `bn`，全 PASS

| 列 | 实例化 | 作用 |
|---|---|---|
| `P` | 父包 `RadiusRunRange<DD,FP16>(a)` | ms 臂基线 |
| `N` | 本包 同上 | **判据 M：`N == P` 逐字节** |
| `PD` | 父包 `RadiusSmallDirect(…, entryFull=true)`，拒则 `RadiusRunRange<DD,FP16,true,false>` | µs 真路径基线 |
| `ND` | 本包 同上 | **判据 T：`ND == PD` 逐字节** |
| `NS` | 本包 `RadiusRunRange<DD,FP16,true,false>` | 回退臂（必须是纯标量） |

用例矩阵（139 例/档）：`c1/c2/c7/c8` × `k ∈ {8,13,32,33,64}` × `ignSame 0/1` × 稀疏(`r=6.0`)/稠密(`r=2.0`)
＋ 掩码族 `k ∈ {1,3,5,7,16}` ＋ `n ∈ {1001, 70}`（`n % 64 != 0`）× `k ∈ {13,32,63}`
＋ `c8 by ∈ {1,8}` / `c2 bx ∈ {2,4,8}` 多拓扑；`bn ∈ {1, 19, 20, 40}`（20 = 判题 µs 拓扑、40 = 判题 ms 拓扑）。

**结果：`RESULT: PASS`（0 项不合格 / 73 项承袭 GOLD-OPEN / 0 项回退臂差异）**
* 判据 `T`（`ND == PD`）：**139 例 × 4 档 全 True**；
* 判据 `M`（`N == P`）：ms 6 例 × 2 档 全 True；
* 判据 `G`（对 `tools/radius_ref.py::golden` 的判题字面 cell）：`c1/c7/c8` 全 True；
  `c2`（`bx = 4 ∧ by = 4`）与本地 `wrap-attr-global-scan` cell 不一致 —— **父包同样不一致**且 `ND == PD` 逐字节
  ⇒ 本地 golden 表对该拓扑**无等价 cell**（承袭父包，不判负；`c2` 的正确性证据是 `ND == PD`）；
* 判据 `A`（空槽审计）：`j == -1 ⇒ i == -1`、`j >= 0 ⇒ 0 <= j < n` 全过；
* `direct` 计数（AGENTS §9 ⑳）：`bn=20` 时 **20/20**、`bn=40` 时 **40/40**（父包与本包一致）
  ⇒ 逐核 `ok = 1`，`Σnq == m`（驱动按 `m*i//bn - m*(i-1)//bn` 切分，逐核和恒为 `m`）；
  `P`/`N`（ms 臂）的 `direct` 恒 **0** ⇒ 薄路径在 ms 臂**一次都没被调用**。

### 5.3 ms 实例的目标码**逐字节相同**

`objcopy -O binary --only-section=.text` 后 md5 比对：
`P` 与 `N` 的 `.text` = **244 240 B，`identical = True`，md5 `d5a28206fb97da6d542751797f37c6c8`**。
⇒ "ms 四格不受影响"不是推断，是**同一份机器码**。

### 5.4 刀 1 的收益（生成码体积，非时间）

同一实例（`PD` vs `ND`，同 shim、同驱动、只换内核）：`.text` = **216 848 → 134 960 B（−37.8%）**。
刀 4/5/6 的收益在 shim 计数器上可见：`c2`（`segA`）整核 `vec` = **1260 → 1140（−120，−9.5%）**；
`c1`（非 `segA`）`vec` 不变（1005）—— 与"`DD=3` 指令条数不变、只改依赖深度"的设计一致。

---

## 6. NPU 安全审计（重点是"没做什么"）1. **`v2149` 机制②（`GatherMask` 直接压实进 `cS[rowOff]`）＝ 致命越界，本包明确不采用。**
   `GatherMask(dst, ixf, mask, true, nvu, {1,1,0,0}, selv)` 写出的 lane 数是**命中总数**（≤ `nvu`），
   **不会按 `kk8` 截断**；`cS` 是 `m*k` 的行布局 ⇒ 命中数 > `kk8` 时**踩下一行**，文件末尾还越 UB。
   本包 `!segA` 支保持 `GatherMask → tmpf[t*asw]` + `Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)`
   （`tmpf` 容量 4096 ≥ `rem*asw`，每切片 `asw ≥ al ≥ nvu` ⇒ 绝对安全）。
2. **`(float)(<无符号>)` 零处**：AICore 只允许 `(float)(int32_t)(x)`（AGENTS §4 第 7 条）。静态门禁两条正则现均为 0。
3. **禁用 API 零处**（只查新增行）：`Or<` / `And<` / `Muls<` / `Select(` / `Duplicate<int64_t>` / `RoundMode::CAST_FLOOR` /
   `ArithProgression` / `CreateVecIndex` / `PRINTF` / `getenv` / `Sort32` / `MrgSort`。
4. **`tiling_key_radius.h` 与父包逐字节相同**：不加 `AIV_ONLY`、不动 key 数（AGENTS §4(a)：Tiling 模板编程下
   `KERNEL_TASK_TYPE` 是死门，唯一通道是 `ASCENDC_TPL_KERNEL_TYPE_SEL`，本包**不碰**）。
5. **`MTE3_V` 两处保守保留**（L2818-2819 / L2874-2875）；刀 8 只门控收尾 `PIPE_ALL`，不动 `MTE3_V`。
6. **`dz` 落在 `oRAW` 是安全的**：解交错（`RadiusUnzipRaw`）之后 `raw` 的 24 KB 无消费者；`rem*asw ≤ 4096`
   lane（16 KB）在 24 KB 内。UB 总占用仍为 **162.1 KB / 188 KB**，布局常量零改动。
7. **刀 3 的毒尾与在飞 DMA 不相交**（§2 刀 3 的溢出审计）；`Gather` 的写窗 `[0,nvu) ⊆ [0,pf)`。

---

## 6.5 审核回归：lead 提的三处 hazard 的处置（本地 shim 查不出来的那一类）

> 三处都是"**本地 shim 不建模流水线，所以永远绿**"的形态。逐条给出处置与**为什么**。

### H1（`segA` 支 `Adds` 竞态，L2845-2857）→ **已加批尾 `PipeBarrier<PIPE_V>()`**

* 事实链：`Adds(cS[rowOff], d2[base], 0.0f, len)`（V）**读 `d2`**；下一个批次的第一条是
  `GatherMask(d2[t*asw], …)`（V）**写 `d2`** ⇒ 名义上是跨批 WAR。同 pipe 理论上保序，
  但本批内**混有 S 支**（`else` 支的 `SetValue`/`GetValue`）⇒ 批边界上 V 的完成点不再由同一串指令约束。
* 处置：批内声明 `bool anyVec`，`if (alOK)` 里置 `true`；`for (t)` 之后、`S_V` 之前插
  `if (anyVec) { PipeBarrier<PIPE_V>(); }`。**代价 = 每批 1 道（µs 四格每核 1~4 批）**。
* 同时复核了三条**不是** hazard 的邻近事实（写进代码注释，免得后人重推）：
  ① `cS` 的每行写窗 = `[rowOff, rowOff+ch+nb+nc)`，`ch+nb+nc <= kk <= kk8`、三者与 `rowOff` 全是 8 的倍数
  ⇒ **32 B 块整块落在本行内**，不会踩下一行（这正是 `v2149` 机制②的越界形态，本包用 `alOK` 挡掉）；
  ② `else` 支的标量 `SetValue` 与其它批的 `Adds(cS)` **地址不重叠**（行号不同）；
  ③ `d2.GetValue`（二分）之前有 `V_S`（L2790），gather 之后有 `PipeBarrier<PIPE_V>()`。

### H2（`dz` 复用 `oRAW` 的生命周期）→ **无重叠，已用 4 条 `static_assert` 钉死**

* 布局真身（L2364-2376）：`oRAW = oIXI + 8192`、`oRAWH = oRAW + 24576`、`oYDC = oIXB + 8192`
  ⇒ `dz`（`NB*3` float = **24 576 B**）**恰好**填满 `oRAW`，止点 = `oRAWH` 起址，**一位不多写**；
  `oYDC` 在 `oRAWH + 12288` 之后，更远。**三者两两不相交。**
* 新增编译期断言（改布局必炸编译，不靠人眼）：
  `oRAWH == oRAW + 24576`、`NB*3*4 == 24576`、`oYDC >= oRAWH + 12288`、`NBB*4 <= 24576`。
* 消费者核实：`oRAW` 上的 `raw` 只被 `DD==3` 的三条 `Gather`（L2586-2588）与 `DD==2` 的两条 `GatherMask`
  （L2558/2561）读，两者之后各有 `PipeBarrier<PIPE_V>()`；`rawH` 在 `oRAWH`、`rawYf` 也在 `oRAWH`、
  `rawY*` 在 `oYDC` ⇒ **`oRAW` 在批循环开始前已彻底死亡**，`dz` 才落地。

### H3（`刀 3c` 的 `PIPE_ALL → S_V`）→ **补回一条 `V_S`，`PIPE_ALL` 的两件真事都还原了**

* lead 指出的 V→S WAW：`GatherMask`（V）写 `c0/c1` 的 `[0, nvu)`，其后的标量投毒写 `[nvu, nvu8)` ——
  **地址不重叠**，所以**不会错**；但一旦有人改动区间就是静默 WAW，而父包的 `PIPE_ALL` 顺带保证了它。
  ⇒ 处置：投毒前补 `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);`，
  **只排干 V、不排干 MTE2/MTE3** ⇒ `刀 3c` 省下的"y DMA 重叠"一分不丢。
* lead 问的 y 等待：`if (yUb) { … MTE2_S (fp32) / V_S (fp16) … }` 在**批循环之外只等一次** ——
  正确，因为 y 是**每核一整笔** `DataCopyPad`（`ynd = nq*DD`，一次发射），不是每批一笔。
* `PIPE_ALL` 的第三件事（排干 MTE3）本段**没有 MTE3 生产者**，本来就不需要。

---

## 7. 预期增益与预登记判据 `[UNVERIFIED]`

**预期（本机无 NPU/CANN，一律未验）**：
* 刀 1：µs 实例生成码 −37.8% ⇒ 指令缓存/栈帧压力下降，**c1/c7 收益应可单发看出**（±0.05 µs 重复性），
  `c2` 需要 ≥0.4 µs 才可信（AGENTS §0.6）；
* 刀 2a/4/5/6a/6b/7：每查询净减串行 op（`c2` 的 `vec` −9.5%；`c8` 的 `nq` 条 `SetValue` → 1 条 `Duplicate`）；
* 刀 3/3c/8：屏障/等待重叠，属"省等待"而非"省指令"，预期 ≤ 0.3 µs。

**目标**：µs 四格 `7.0 µs → < 6.0 µs`。

**预登记判据（发炮后逐格核）**：
1. **正结果**：`c1 ∧ c7 ∧ c8` 至少两格 **< 6.0 µs** 且 `ms 四格（c3/c4/c5/c6）` **零回归**（≤ +1%）；
2. **反证（判负，立即回滚）**：`c1` 与 `c7` 同时 **> 7.0 µs**，或 ms 任一格 **> +2%**，或任一格 `WA/RE`；
3. `c2` 单独动而 `c1` 不动 ⇒ **先怀疑窗口**（AGENTS §0.6 第 6 条：`c2` 同码可漂 18%），不算机制兑现；
4. 8/8 Pass 是发炮的**前置**条件，不是收益证据。

---

## 8. 已知限制（都会在报告里逐条说）

1. **本机无 NPU / CANN ⇒ 无编译校验、无实测**。`_suite_vec.py` 对 `v2136` 家族整体失效（§5.1 的 shim 缺口），
   本包的门禁是 `build/v2185_verify.py`（语义 + 静态红线），**它不证性能**。
2. `alOK` 闸是"**数据相关**的向量写"，本地 shim 不查对齐 ⇒ 只有静态门禁 + 花括号配平能证；
   真机若出现 `ACL error 507035`，第一嫌疑就是它（此时把 `alOK` 改成恒 `false` 即可粗粒度撤回）。
3. `刀 4` 用 `oRAW` 作 `dz` 依赖"解交错之后 `raw` 无消费者"这一事实（已由 4 条 `static_assert` 锁布局）；
   若后续包在 `raw` 里插入新用途，**必须重新证** `oRAW` 的死区身份。
4. 刀 6a 的兜底标量链保留了逐 lane `SetValue`，`c2` 在 `alOK=false` 时**不比父包快**（也不慢）。
5. `bn=1` 档的 139 个用例里，薄路径**全部拒收**（`nq = m = 75..160 > 16`）⇒ 那一档只验"回退 = 纯标量"，
   不验 `RadiusSmallDirect`。判分形状（每核 `m/20 ≈ 4~8` 条查询）是 `bn=20/40` 覆盖的。
