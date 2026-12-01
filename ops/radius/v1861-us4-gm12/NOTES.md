# v1861-us4-gm12 —— µs 小核的两条干净杠杆（`GatherMask` 内置模式解交错 + `bn=10` 分档）

> **状态：未发**（`sid = 未发`）。本包**只在本地门禁上验过语义**，一次都没上过判题机；
> 下面所有 µs / 分数预测一律 `[UNVERIFIED]`，写了依据与**预登记反证条件**。

---

## 0. 血统（**已按指令改为现行最高分包**）

| 项 | 值 |
|---|---|
| **血统包** | `ops/radius/v1791-small-direct-gm`（现行最高分包，均分 **34.58**） |
| `op_kernel/radius.cpp` | `147817 B` md5 **`849C2E251F4BF0B7F8F81B89C2A31285`** |
| `op_host/radius.cpp` | `13440 B` md5 **`C281F275527B9B83538CD82513BFC720`** |
| `op_kernel/radius_tiling.h` | `1562 B` md5 **`1036A15004028CF2B3069319C56A7618`**（本包**未改**，逐字节同血统） |
| `op_kernel/tiling_key_radius.h` | `1146 B` md5 **`C34C69A6DDB6E9922249C51E8A2A1E88`**（本包**未改**，逐字节同血统） |

**本包 = `cp -r v1791-small-direct-gm v1861-us4-gm12` 之后只改两个文件里的两处**
（kernel 的 `RadiusSmallDirect<DD,FP16>` 的 `DD==2` 解交错段；host 的 `cap` 一行）。

### 0.1 🔴 明确记录：被判负的 `v1860-c2direct` **一行代码都没有继承**

`v1860-c2direct`（sid `6b0a963285ad43bbe0aab7da`）判题 **8/8 Pass 但均分 33.43 < 34.58**，
逐格 `c1 8.320→8.753 (+0.433)` / `c2 6.927→7.257 (+0.330)` / `c7 8.930→8.893 (−0.037)` /
`c8 7.273→7.830 (+0.557)` ⇒ **它是负结果**。它的两条主改动：

* `y` 的整批 `DataCopy` 预取（多一笔 MTE2 DMA + 一次 `PIPE_ALL` 排空 + UB 涨到 179 KB）；
* `c2` 的环序标量拼接（`bx>1` 那条路径上的 `sel` 重排）。

**两者在真机上都是负的 ⇒ 本包全部丢弃**。工作区里先按 `v1860` 建过的那一版目录已被
`v1791` 的干净副本**整目录覆盖重写**（不是"在 v1860 上改回来"）：当前 `v1861-us4-gm12` 的四个源文件
除下面第 1、2 节列出的两处外，与 `v1791` **逐字节相同**（md5 见上表 + 第 6 节的自查命令）。

---

## 1. 唯一变量 A（kernel）：`DD==2` 的解交错改用 `GatherMask` 内置固定模式 1/2

**位置**：`op_kernel/radius.cpp`，`RadiusSmallDirect<DD,FP16>` 内

| 行 | 改动 |
|---|---|
| **L1979** | `if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }` —— `DD==2` 不再写字节偏移表的前 8 项 |
| **L1987** | `if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }` —— `DD==2` 不再倍长扩表 |
| **L2028** | `const uint8_t greps = (uint8_t)((al * 2u) / 64u);` —— 重复次数（= `al / 32`，∈ [2,64]） |
| **L2031/2032** | `GatherMask(c0, raw, (uint8_t)1, false, 0u, {1, greps, 8, 0}, gsel0);` / `…(c1, raw, (uint8_t)2 …)` 替换原来两行 `Gather(c0, raw, ix, 0u, nvu)` / `Gather(c1, raw, ix, 4u, nvu)` |
| **L2044–2056** | `[nvu, al)` 的 `GRID_FAR` 毒化**后置**（标量段 `[nvu,nvu8)` + `Duplicate` 段 `[nvu8,al)`） |

**为什么等价**：整批点数据在 UB 里是 `raw[DD*j + d]` 的交错布局。原实现靠"字节偏移表
`ix[j] = j*DD*4` + `Gather`"抽出各平面；`DD==2` 时 `Gather(…, 0u, nvu)` = `raw[2j]`、
`Gather(…, 4u, nvu)` = `raw[2j+1]` —— 正好就是官方内置固定模式 1（`0101…` 取偶数索引）与
模式 2（`1010…` 取奇数索引）的取数集。**逐元素相同，无排序、无近似**。

**一手依据**（本仓已有，逐条不是转引）：`build/cb01/root/_api_GatherMask.txt`

* **L196–L215**：`src1Pattern` 为 `uint8_t`，内置固定模式 1–7，`1 = 0101…`、`2 = 1010…`（Atlas A2 支持 1–7）；
* **L221–L239**：`reduceMode = false`（Normal）⇒ **每个 repeat 处理 256 Bytes**，`mask` 无效（传 0）；
* **L273–L275**：`rsvdCnt` = 保留下来的元素个数；
* **L378–L450**：官方样例题（`src1Pattern=2`、`{1,4,8,0}`、输入 256 个元素 ⇒ 输出 128 个、`rsvdCnt=128`）。

**容量自洽**：Normal 模式 1 repeat 吃 256 B（= 64 个 float = 32 个点），dst 落 32 个 float。
要覆盖 `[0, al)` 需 `greps = al/32`；`al = ceil64(n) ≤ 2048 ⇒ greps ≤ 64 ≤ 255`（**永不撑爆 `uint8_t`**）；
`greps*32 == al ≥ nvu`；src 侧只读 `[0, 2*al) = [0, 4096)` 个 float，`raw` 槽有 `2048*3 = 6144` 个，**不越界**。
`build/v1861_us4/test_v1861.py` 的 `chk_gm12_math()` 对 `n = 64..2048` **全量**重算过这三条。

**收益侧（为什么值得）**：省掉 8 次 `ixs.SetValue` + 至多 8 轮倍长 `Adds<int32_t>`（每轮一条向量
`Adds` + 一次 `PipeBarrier<PIPE_V>`）+ `oIX` 那张 8 KB 表的写流量；代价是 2 条 `GatherMask`
（原先是 2 条 `Gather`，条数相同）。**`oIX` 槽位不删**（`DD==2` 时成为只读死区）⇒ 全部 UB 槽地址、
`uEnd = 127 232 B`（124.2 KB ≤ 188 KB）与血统包**逐字节相同**。

### 1.1 🔴 本条最大的 WA 风险与处置：`GatherMask` 会覆盖 `[nvu, al)`

血统包的安全论证是"先毒化 `[pf, al)`、再 `Gather` **只写** `[0, nvu)`"。
`GatherMask`（Normal）的 dst 是**按 repeat 整块写**的 ⇒ 写满 `[0, greps*32) = [0, al)`，
把预毒区整块冲成 `raw[n*DD, al*DD)` 这段**DMA 从未写过**的垃圾。处置：

1. 毒化**改到 `GatherMask` 之后**，分两段绕开 32 B 写粒度：
   `[nvu, nvu8)`（`nvu8 = ceil8(nvu)`，至多 7 个点，起点不保证 32 B 对齐 ⇒ 标量 `SetValue`）、
   `[nvu8, al)`（`nvu8*4` 必为 32 B 整数倍 ⇒ `Duplicate` 合法）。
2. **实测这条 hazard 是真实的、且被既有的截断挡住**（`test_v1861.py` 的两组陷阱，见第 5 节）：
   * `M` 列（删毒化 **且** 把压实 `calCount` 从 `nvu` 放大到 `al`）⇒ **7/7 条 T 类用例被抓**，
     越界下标就是 `j = n, n+1, …`（例：`n=449` ⇒ `[b'449', b'450']`）；
   * `X` 列（只删毒化，压实仍是 `calCount = nvu`）⇒ 输出**逐字节不变** ⇒ 脏尾根本进不了 `rsvdCnt`。
   ⇒ 也就是说：**真机上这条 hazard 的最坏后果不会由尾 lane 产生**（压实在 `nvu` 处截断），
   但毒化**照样保留**——它与血统包的不变量逐位等价，成本只有每核 ≤7 次 `SetValue` + 2 次 `Duplicate`
   （**不是每查询**），且能护住"未来若有人把 `calCount` 改成 `al`"这一改动。

---

## 2. 唯一变量 B（host）：µs 档 `cap` 按 `m` 分档，`c2/c8` 降到 `bn = 10`

**位置**：`op_host/radius.cpp`

* **L179**：`const int32_t cap_b_small = 10;`（`#ifndef RADIUS_CAP10_OFF` 包住，`-DRADIUS_CAP10_OFF` ⇒ 回报 20）
* **L183**：`int32_t cap = wide_axis ? block_dim : (((m > 0) && (m <= 48)) ? cap_b_small : 20);`

**依据**（判题机读数，全部出自 `build/v1861_us4_deep/REPORT.md` §0.3 / §2.3 与本节引用的 sid）：

* `m(c2/c8) > 20`，点估 **40**；`m(c1/c7)` = **75**（TP1 签名 `M·K=2400`）⇒ 两族在 `m` 上天然可分；
* `v1702-bd20all`（sid `6b0858f985ad43bbe0bea400`）：`cap` = 20/21/24/32/40 ⇒ c2 单调变慢
  `7.240 / 7.453 / 8.417 / 12.467 / 14.507` ⇒ c2/c8 每核确实不止 1 条查询，**降档才有并行度可买**；
* `v1700-bd10`（`cap = (m >= 40) ? 10 : 20`，sid `6b084e4085ad43bbe0a141bc`）：同发内
  c2 `7.240 → 6.700`、c8 `7.297 → 6.700`（−0.540 / −0.597 µs），而 c1/c7 被 `m>=40` 一并降档 ⇒
  `8.850 → 10.660`、`8.983 → 11.173`（+1.81 / +2.19 µs）。
* ⇒ 谓词从"按 `m>=40` 一档切"改成按 `m` 分档：**`m ∈ (0, 48]` ⇒ 10，否则 20**，c1/c7 被 `m=75` 天然排除。
  这是**形状自适应规则**（查询少 ⇒ 每核查询少 ⇒ 多开块只买 header 不买并行），不是 8 格硬编码。

**容量闸核对**（`RadiusSmallDirect` 的入核闸 `nq ≤ 16` ∧ `nq*kk ≤ 1024`，v1791 **L1895**）：
c2/c8 判题形 `m ≤ 48`、`kk = 32` ⇒ `B=10` 时每核 `nq = ceil(m/10) ≤ 5 ≤ 16`、`tot = 5*32 = 160 ≤ 1024`
⇒ **100% 落在快路内**；`Σnq == m` 由 `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn` 的整数划分恒成立（与 `bn` 无关）。
`build/v1861_us4/test_v1861.py` 的 `chk_cap_math()` 再把 `m ∈ {33,40,48,75}` × `bn ∈ {10,20}` × `kk ∈ {8,16,32,64}`
的 `max nq` 与 `Σnq` 全量重算一遍。

**为什么 `bn=10` 绝不会被 `m=75` 吃到**：`(m > 0) && (m <= 48)` 是编译期可见的宿主侧判断，
`m = 75` 恒走 20。`c1/c7` 的 `C(B)` 在 `B=20` 处是拐点（`B=10` 实测 +1.81 / +2.19 µs）。

---

## 3. 为什么不能拆成两炮 / 拆开后怎么归因

lead 的指令是**一个包同时带两条杠杆**。归因在这里是**可分离的**，写清楚备查：

| 判题格 | kernel 杠杆 A | host 杠杆 B | 预期 |
|---|---|---|---|
| `c1` / `c7`（D=3，`m=75`） | ✗ 结构排除（`DD==3` 走原位表路线） | ✗ 谓词排除（`m=75 > 48`） | **两格必须与血统包一致**，是天然的**内部对照** |
| `c2`（`bx>1`，`m≈40`） | ✗ 结构排除（`!seg || bx==1` 不成立 ⇒ 不进 `RadiusSmallDirect`） | ✓ | **只反映 host 杠杆** |
| `c8`（`bx==1`，D=2，`m≈40`） | ✓（`DD==2` 才有新模式） | ✓ | 两条叠加 |

⇒ 若 c1/c7 出现 > 0.3 µs 的移动，说明**有东西漏进了 D=3**（PLC 会把它当红旗，而不是当收益）。
若 c2 动了而 c8 没动 ⇒ kernel 杠杆没兑现；c8 动了而 c2 没动 ⇒ 只兑现了 kernel 杠杆。

---

## 4. 为什么不是已封方向

* 不是"造表向量化"族（§0.5 第 1 条已封）：这里**不是把造表换成别的形态**，而是 `DD==2` 时
  **整张表不需要**（`Gather` 的消费者换成了不吃表的 Normal 模式）；`ixi` 那张恒等表仍在、
  仍是 `Adds<int32_t>` 倍长建表，**一个字节没动**（它就是 29 门禁里活着的那个形态）。
* 不是"屏障"族：新增的 `PipeBarrier` 全部包在 `if constexpr (DD == 2)` 分支内，且只在
  **每核一次**的建表/毒化段（不在每查询循环里）。
* host 侧不是"blockDim 四扫"（那说的是全局 blockDim 标定）；这里只改**µs 档 cap 的取值规则**，
  `wide_axis` 档与 `blockDim = min(AIV, m)` 的原逻辑原封不动。
* `y` 预取 / 环序拼接 / `c2` 的 `bx>1` 特化 —— 属 `v1860` 已判负的方向，**本包没有**。

---

## 5. 本地门禁读数（**只证语义，对 µs 零信息**）

### 5.1 四道常设门禁需要 `run_gate.py` 才能编译（原因已写在脚本头）

`v1861-us4-gm12` 的 `DD==2` 分支用的是官方 **`GatherMask` 内置模式重载**
`(dst, src, uint8_t src1Pattern, bool, uint32_t, GatherMaskParams, uint64_t&)`，
而冻结的 `build/research/2dtile/shim2dt.h` 只实现了「用户 Tensor 掩码 + `reduceMode`」那一个重载
（判题机上两个都在 CANN 头里，**提交的 4 个文件里没有、也不许有**这个桩）。
⇒ 直接用四道常设门禁会卡在 `no matching function for call to 'GatherMask(...)'`，**与内核逻辑无关**。

`build/v1861_us4/run_gate.py` 的做法：读冻结 shim → **在内存里**接上缺失的重载
（官方 L196–L215 / L221–L239 / L273–L275 / L378–L450 逐条实现）→ 落到本脚本自有的
`build/v1861_us4/_shim_gm12.h` → 把目标门禁脚本源码读进内存、切掉尾部 `sys.exit(main())`、`exec`
到独立命名空间 → 只改该命名空间里的 `ab.SHIM` 与 `OUTD` → 调它的 `main()`。
**既有脚本一个字节都没动**（没有任何 `open(...,'w')` 指向它们）。

| 门禁 | 命令 | 读数 |
|---|---|---|
| `_suite_vec`（29 用例） | `python -X utf8 -B build\v1861_us4\run_gate.py build/_suite_vec.py v1861-us4-gm12` | **29/29 PASS** |
| `_suite_cells`（8） | `… run_gate.py build/_suite_cells.py v1861-us4-gm12` | **8/8 PASS** |
| `_suite_seg`（13） | `… run_gate.py build/_suite_seg.py v1861-us4-gm12` | **13/13 PASS** |
| `v1032_pc` `bn=20`（8） | `… run_gate.py build/v1032_pc.py v1861-us4-gm12 20` | **8/8 PASS** |
| `v1032_pc` `bn=40`（8） | `… run_gate.py build/v1032_pc.py v1861-us4-gm12 40` | **8/8 PASS** |
| `_prefire_check`（差分父包） | `python -X utf8 -B build\_prefire_check.py ops\radius\v1861-us4-gm12 --parent=ops\radius\v1791-small-direct-gm` | **`[OK ] 0 err / 0 warn`，新增/改动 75 行，`RESULT: PASS（可发）`** |

⚠️ `_suite_vec` 的 29 条全是 `bn = 1`、`m = 33…560` ⇒ `nq = m > 16` ⇒ **29 条全部走
`RadiusSmallDirect` 的 fail-closed 回退**，对杠杆 A **零覆盖**（这是血统包就有的结构：
v1791 自己的 29 门禁也一样）。它在这里的作用是"证明回退路径逐字节没变"。
杠杆 A 的真正覆盖是下面那个专用门禁。

### 5.2 专用门禁 `build/v1861_us4/test_v1861.py` —— **35 用例全 PASS**

```
python -X utf8 -B build\v1861_us4\test_v1861.py        # RESULT: PASS (35 条，0 失败)
```

它做四件常设门禁做不到的事：

1. **补上内置模式 `GatherMask` 的官方语义**（`{src0BlockStride, repeatTimes, src0RepeatStride,
   src1RepeatStride}` 位置参数、`rsvdCnt`、dst 按 repeat 整块写 `[0, rep*32)`），并计
   `G12` = 该重载被调用次数；
2. **脏 UB 陷阱**：每次调核前 `memset(g_vec_ub, 0x00, …)`（`float 0.0f`，对"查询在原点"的用例
   距离恰为 0 ⇒ **最坏情形**，不是运气）；配 `n = 65/449/513/1001/2047`（`[nvu, al)` 真非空）
   与 `n = 448` 对照组（`al == nvu`）；
3. **两组陷阱存活自检**（只在本脚本拼的 TU 里改）：`X` = 删毒化 ⇒ **输出逐字节不变**（8/8，证明脏尾
   被压实截断挡住）；`M` = 删毒化 + 压实读到 `al` ⇒ **7/7 被抓**（越界下标 `j = n, n+1, …`），
   证明这套装置**有牙**，`X` 的"不变"不是死断言；
4. **机制触发计数（AGENTS §9 ⑳）**：逐核 `ok` / `nq` 上报，`Σnq == m` 校验。

关键计数（全部符合预登记）：

| 类 | 用例数 | `G12` | `SD_NQ` | 每核 |
|---|---|---|---|---|
| D=2 且进核（c8 形） | 21 | **= 2 × 核数**（每核 2 次：模式 1 + 模式 2） | `== m` | 全核 `ok=1` |
| D=3 且进核（c1/c7 形） | 4 | **= 0**（`DD==3` 一次都不许进新模式） | `== m` | 全核 `ok=1` |
| fail-closed 回退（`n<64`、`n>2048`、`nq=17`、`r=0`、`k%8≠0`、`bx>1`） | 7 | 0 | 0 | `FALLBACK = 核数` |

另有 `UB_OPS > 0`（对齐检查的分母非零）、`UB_IN == 0`（`RadiusSmallDirect` 内 UB 实参 32 B 对齐）、
`DC_MIS == 0`（GM 源基址 32 B 对齐）、`G12_BAD == 0`（参数合官方语义）、
`(float)(无符号)` **0 处**、`CRLF == 0`。

---

## 6. 自查命令（复核本包"只改两处"）

```powershell
# ① 与血统包比 md5：只有 op_kernel/radius.cpp 与 op_host/radius.cpp 应该不同
Get-ChildItem ops\radius\v1791-small-direct-gm -Recurse -File | ForEach-Object { (Get-FileHash $_.FullName -Algorithm MD5).Hash + '  ' + $_.Name }
Get-ChildItem ops\radius\v1861-us4-gm12     -Recurse -File | ForEach-Object { (Get-FileHash $_.FullName -Algorithm MD5).Hash + '  ' + $_.Name }
# ② 差分行数：75 行（含注释）
python -X utf8 -B build\_prefire_check.py ops\radius\v1861-us4-gm12 --parent=ops\radius\v1791-small-direct-gm
# ③ CRLF 必须 0
python -X utf8 -B -c "import io;print(io.open('ops/radius/v1861-us4-gm12/op_kernel/radius.cpp',encoding='utf-8',newline='').read().count(chr(13)+chr(10)))"
```

本包 md5（发出后不要再改）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 153 577 | `CE8A8181C639ECCD260CBCAECE27D3CA` |
| `op_host/radius.cpp` | 15 609 | `89A1C4D5549883F3773B36673A06CD91` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 1 146 | `C34C69A6DDB6E9922249C51E8A2A1E88` |

内核体积 153 577 B ≪ 390 KB 上限；`workspace_bytes` 仍是 `currentWorkspace[0] = 0`（host 未动该行）。

---

## 7. 预期增益 `[UNVERIFIED]` + **预登记反证条件**

**基线（血统包 `v1791`，判题机实测）**：均分 **34.58**；
`c1 8.320` / `c2 6.927` / `c7 8.930` / `c8 7.273` µs。
**逐格重复性**（AGENTS §0.6）：`c1 ±0.05` / `c2 ±0.18` / `c7 ±0.15` / `c8 ±0.05` µs。

| 格 | 预期 `[UNVERIFIED]` | 依据 | **预登记反证（出现即判 RE）** |
|---|---|---|---|
| `c2` | **6.3 ~ 6.7**（−0.3 ~ −0.6） | `v1700-bd10` 同发内 −0.540 µs | **`c2 ≥ 7.00`**（`build/v1861_us4_deep/REPORT.md` §2.3 原预登记） |
| `c8` | **6.3 ~ 6.8**（−0.4 ~ −0.9，两杠杆叠加） | `v1700-bd10` 的 −0.597 + 杠杆 A（删表/删 `Adds`） | **`c8 ≥ 7.05`**（同上） |
| `c1` / `c7` | **8.320 / 8.930，不动**（|Δ| ≤ 0.1 视为不动） | 两杠杆都**结构上**排除 D=3 与 `m=75` | 任一格 |Δ| > 0.3 µs ⇒ **有东西漏进 D=3**，先查再谈收益 |

**均分换算（走完 AGENTS §0.7(b) 的四步）**：`tbest = [5.130, 4.527, …, 5.197, 4.660]`；
`c2 6.927 → 6.40`：`ln(6.40/4.527)/ln1.5 = 0.8538` ⇒ 单格分 `48.79 → 53.94`（**+5.15**）；
`c8 7.273 → 6.77`：`ln(6.77/4.660)/ln1.5 = 0.9214` ⇒ `47.66 → 52.05`（**+4.39**）。
⇒ **均分预期 `+1.0 ~ +1.2`（`(5.15+4.39)/8 = 1.19` 为上限侧，取中位约 +1.0）**。
⚠️ 这是**窗口内**的换算：`c2` 是窗口计（同码可漂 18%），`tbest` 是跑步机 ⇒ 发炮后必须用
**同一时刻**的 `tbest` 重算，**不许**用本表直接记账。

**为什么值得发（> +0.5 门）**：即便只兑现 host 杠杆的一半，均值侧仍有 +0.5 以上；
且两条杠杆彼此独立（见第 3 节的归因表），失败也只损失一格。

---

## 8. 已知风险 / 未证事项（发炮前请连同读数一起看）

1. **`m(c2/c8)` 仍是点估 40，不是实测**（AGENTS §0.3 ④ 的"全仓唯一没测出来的形状参数"）。若真实
   `m(c2/c8) > 48`，则**杠杆 B 对它们完全不生效**（`c2`/`c8` 原样返回，`c1/c7` 也不受影响）
   ⇒ 表现是"两格都不动"而不是变慢。**这是 fail-safe 方向**，但会浪费一发。
2. **杠杆 A 的收益量级无法先验确定**：删掉的是"每核一次"的 8 次标量写 + ≤8 轮向量 `Adds`
   （不是每查询），按 AGENTS §5 第 3 条"不要预测 Δ<2%"，我**不承诺**它单独可测；
   可测的部分主要是 host 杠杆。
3. **`GatherMask` 内置模式在真机上的 `PIPE` 行为本机证不了**：`GatherMask` 与后续 `CompareScalar`
   之间已有 `PipeBarrier<PIPE_V>`（血统包原样），新模式不引入跨 pipe 依赖；但 AIV 上 V→S（`rsvdCnt`）
   的 stall 本机无模型。
4. **`n = 2048` 上界**：`greps = 64`、src 读 `[0, 4096)` 个 float（`raw` 槽 6144）—— 余量 2048 个 float，
   由 `chk_gm12_math()` 的 `cover` / `short` 两条断言钉住。
5. `_shim_gm12.h` 与 `_gate/` / `_out/` 都是**本脚本的生成物**，不是提交面文件；若要清理，
   删 `build/v1861_us4/_*` 即可（**不要**动 `_shim_gm12.h` 之外的任何冻结文件）。

---

## 9. 边界自检（`check_scope.py`）：**FAIL 是既有的，与本包无关**

`python -X utf8 -B handoff\gpt\tools\check_scope.py --check` 本机读数 **`RESULT: FAIL`**，
但失败项**没有一条**落在本包的写入面：

| 读数 | 值 |
|---|---|
| 基线时刻 | `2026-11-23T21:49:26+08:00`（HEAD `4295e9e224` → 现 `6355060eb4`，**已前进 1 个提交、2180 文件**） |
| `[FAIL]` 显式条数 | 61（另有 `… 还有 4195 条`） |
| 其中落在 `ops/radius/` 的 | **0** |
| 其中提到 `v1861` / `v1791` 的 | **0** |
| 分布 | `build/research` 23、`build/devlab` 16、`build/cell_diff` 13、`AGENTS.md` / `README.md` / `2_roxy/…`、分支名变更各 1 |

⇒ 这 4 000+ 条是**本会话之前**多轮工作留下的仓库漂移（`AGENTS.md` 自己就记着 11-24/11-26 两次重写），
不是 `v1861-us4-gm12` 产生的。本包只往两个**允许区**新增：`ops/radius/v1861-us4-gm12/**`（5 个文件）与
`build/v1861_us4/**`（`test_v1861.py` / `run_gate.py` / 生成的 `_shim_gm12.h`、`_gate/`、`_out/`）；
**没有** `git` 写操作、**没有**调用 `cannjudge.py submit` 或 `_gate_fire.py`。
