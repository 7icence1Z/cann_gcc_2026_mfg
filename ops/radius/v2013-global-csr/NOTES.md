# v2013-global-csr —— 40 核全局 CSR 单遍邻域臂（v2010 血统）

> **本包没有任何判题机读数。** 下面所有时间/增益都是 `[UNVERIFIED]`（预期值 + 依据 + 反证条件）。
> 本地门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `_prefire_check` / `v1032_pc` / `test_csr40.py`）
> **只证语义与"不回归"，不是性能证据**（`AGENTS.md` §0「仪器现状」）。

## 0. 血统与唯一变量

| | |
|---|---|
| 血统包 | `ops/radius/v2010-all8-unblock`（`op_kernel/radius.cpp` md5 `7d848fd8bfd8bb67c322307c095d1edc`，298 915 B） |
| 本包 | `op_kernel/radius.cpp` 329 797 B / md5 `f67841de34a05ff87d9abcb0f5d19125` / `\r\n` = 0 |
| 未改文件 | `op_host/radius.cpp`（13 440 B，md5 `c281f275527b`）、`op_kernel/radius_tiling.h`（1 562 B，`1036a1500402`）、`op_kernel/tiling_key_radius.h`（1 146 B，`c34c69a6ddb6`）—— **逐字节等于血统包**，即 `ASCENDC_TPL_KERNEL_TYPE_SEL` **没有**被写进 `tiling_key_radius.h`（§4(a) 那条死门没碰） |
| 唯一机制变量 | **`op_kernel/radius.cpp` 内 `[CORE-BEGIN]..[CORE-END]` 里新增的 `RadiusGlobalCSR<DD,FP16,SyncFn>` 臂**（L4152 起）+ CORE 外 5 行的 `DevSyncAll` 壳（L4667）+ `Process()` 里 L4186/L4786 一带的 6 行路由 |

**为什么只能做成"模板注入的同步函子"**：`SyncAll()` 必须出现在**最外层 `Process()` 作用域**（§4 第 3 条），
而 `tools/radius_hostsim.py::extract_core()` 只把 `[CORE-BEGIN]..[CORE-END]` 之间的文本喂给本地门禁，
那份 shim（`build/research/2dtile/shim2dt.h`）**没有 `SyncAll` / `GetBlockNum` / `GetBlockIdx`**。
⇒ 核内不直接调 `SyncAll`，而是收一个 `SyncFn syncAll` 形参；`Process()` 传 `struct DevSyncAll { operator()(){ AscendC::SyncAll(); } }`
（写法照抄 `ops/radius/v794-cellsfill2/op_kernel/radius.cpp` L2534 那一处真机先例），
CORE 段里传 `RadiusCsrNoSync`（空操作）只为 4 个显式实例化锚点能被本地门禁编出来。
核数/核号在 CORE 内一律用 `a.bn` / `a.bid`（`RadiusCoreArgs` 字段），不用平台 API。

## 1. 机制（一句话）

**放弃"每核独立扫自己的查询"，改成"40 核一起把这批点重排成全局空间 CSR，然后每个核只为自己的查询做一次 27/9 邻格归并"** ——
每核只碰一次这 `n` 个点（而不是 `⌈m/40⌉` 次逐查询全量扫），把 `h ≫ K` 稠密档的重复代价从"每查询一遍"压成"每核一遍"。

五个阶段（每阶段之间一道 `syncAll()`，**共 7 道**，全部无条件执行）：

| # | 阶段 | 写 | 读 |
|---|---|---|---|
| #1 | 各核扫自己的点区间 → 每核一行 bbox（8 float）落在 `out0[0,1280)` | `gBB` | `a.x` |
| #1b | **封口屏障** | — | — |
| #2 | 各核点直方图（`C` 格）+ 查询直方图，各 40 行落 `out0` | `gPH` / `gQH` | `a.y` |
| #2b | **封口屏障 + 池容量门** | — | 40 行直方图 |
| #3 | 点重排 + 查询重排（`SX,SY[,SZ],SJ` / `QX,QY[,QZ],QJ`） | 标量 GM 存 | — |
| #4 | 每核认领 `C/40` 个格 → 9/27 邻格候选池 → `j` 升序归并 → 距离 → first-K → 写 `out1` 行 + cnt | `out1` / `CN` | 碎片 |
| #5 | 每核重写 `out0` 行的 `i` 并补齐 `(-1,-1)` | `out0` | `CN` |

网格：`cellSize_d = max(r, span_d/G)`，`gn_d = ⌈span_d/cellSize_d⌉ ≤ G`；
`DD==2 ⇒ G=32, C=1024`（实际最多 1024 格）；`DD==3 ⇒ G=10, C=1000`。
扫序契约：格内按 `j` **升序**归并 ⇒ 逐槽序与基线的"全局升序 first-K"逐位一致（`ignore_same_index` 用全局号剔 `j==i`，
归并后 `j` 单调 ⇒ 剔除点之后的所有槽天然右移，不需要额外重排）。`r=0` ⇒ 走标量门直接 `return false`（全 `(-1,-1)` 由基线负责）。

## 2. 为什么不是已封方向

- 不是 §0.5 ①（造表向量化）、③（流水/屏障换原语）、④（写端攒批）、⑤（零碎已读死）里的任何一条；
- 空间侧只闭了**三种具体实现**（块级 AABB 预筛 / 一维 F2 桶 / **标量** qgrid，见 §0.2 与 `CONTRADICTION_AUDIT_20261123.md`），
  本包走的是 **40 核全局 CSR + 每核 27 邻格归并**，跟那三条都不同（qgrid 那条是 `v576` 的逐查询标量内层，被本机 4.9× 判负；
  本包是"点重排一次、每核只扫一遍碎片"，复杂度 O(n) + O(候选)，不是 O(m·n)）。
- 与 `v1542-c6csr`（已作废，盲点第 15 类：`r/L↔h↔C↔重复率↔排序↔UB` 写不成自洽方程）不同，本包的
  `r ↔ h ↔ C ↔ 容量` 四式在 §4 写成显式方程并通过实测门验证。

## 3. 一致性协议（本包最贵的一条教训）

**回退必须是"全 40 核一致"的，而且判据的输入在判据算完之后不许再被任何人写。**
本地 40 线程实测踩到：阶段 3 各核读完 40 行直方图算出 `mxTot` 后，超限的核 `return false`，
宿主侧**立刻跑基线并去写 `out0` 的查询行** —— 而 `out0` 行区 `[0, m·k·8)` 与碎片刷写区**重叠**，
于是还没读完直方图的慢核读到被抹掉的行，`mxTot` 逐核不同 ⇒ 一半核回退、一半核继续 ⇒ `SyncAll` **死锁**
（真机表现会是 `cpu_timeout`；本地插桩读到 `DEADLOCK@barrier gen=2 retgen=2`，且 `run` 逐核 4096/3891/2356 三样）。

修法：**两道无条件"封口"屏障** —— 判据算完之后先 `PipeBarrier<PIPE_ALL>(); syncAll();`，再 `if (bad) return false;`。
屏障保证"所有核都读完了"才放行回退方写 `out0`；此时判据必然同值 ⇒ 一起退或一起进。代价 ≈2 道屏障（≈1.04 cycle/道，`FACTS.md` §24 律 1）。

## 4. 容量算术（`out0` 当 scratch，`workspace=0` 红线下的唯一选择）

碎片布局（`RadiusCsrUB`，字节偏移，全部 32 B 对齐）：`bb 0`(1280) → `phist/qhist` 各 `40·C·4` →
`S*` 各 `align32(4n)` ×（D+1 维 + `SJ`）→ `Q*` 各 `align32(4m)` ×（D+1 维 + `QJ` + `CN`）。
UB 侧 `static_assert(144896 + 3*512*2 <= 192512)`（≤188 KB 预算，§3 红线）。

| 档 | n | m | k | C | 碎片 | `out0 = 8·m·k` | 余量 |
|---|---|---|---|---|---|---|---|
| 判题 c4（D=2, fp32） | ≈22 272 | 22 272 | 64 | 1024 | 952 576 B（0.91 MB） | 11 407 872 B | 12.0× |
| 判题 c5（D=3, fp16） | ≈60 000 | 5 100 | 64 | 1000 | 1 383 680 B（1.32 MB） | 2 611 200 B | 1.89× |

门（CORE 段内，纯 `a.*` 标量）：`!a.seg ∧ a.bn == 40 ∧ a.n ≥ 4096 ∧ a.m ≥ 1024 ∧ a.k ≥ 32 ∧ (k&7)==0 ∧ a.r > 0.0f`
＋ `碎片 ≤ m·k·8`；数据门：#1b 网格退化（`span_d ≤ 0 ∨ gn_d ≤ 2`）、#2b 池容量 `neig·align8(maxCell) ≤ pcap(2048)`。
任一不过 ⇒ **全 40 核一致 `return false`**，原路回退到血统包的旧路径（逐字节同基线）。

## 5. 40 线程真同步门（`build/v2013_csr/test_csr40.py`，**本包唯一能验"多核"的门**）

五道常设门**全跑 `bn=1`**（AGENTS §0.5 ⑳）⇒ 依赖每核工作量的分支零覆盖。
本脚本用宿主 `std::thread` + 一把真栅栏（`HostBar`，40 到达才放行，**5 s 超时 + 死锁诊断**）构造
`HostSync40` 注入 `RadiusGlobalCSR`，**真 40 线程并发跑 `bn=40`**，与 A 列（单线程标量链、`bn=1`）逐字节对拍。

| 用例 | n | m | d | k | r | f16 | ign | same | 期望 | 每核 ok | Σnq | 结果 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c4like-sparse-d2 | 4096 | 1024 | 2 | 64 | 0.06 | 0 | 0 | 0 | 进 | **40/40 ok=1** | 1024=m | PASS |
| c4like-sparse-d2-ign | 4096 | 1024 | 2 | 64 | 0.10 | 0 | 1 | 1 | 进 | **40/40 ok=1** | 1024=m | PASS |
| dense-d2-hgtk-ign | 4096 | 1024 | 2 | 64 | 0.40 | 0 | 1 | 1 | 进 | **40/40 ok=1** | 1024=m | PASS |
| c5like-sparse-d3-f16 | 4096 | 1024 | 3 | 64 | 0.20 | 1 | 1 | 1 | 进 | **40/40 ok=1** | 1024=m | PASS |
| dense-d3-f16-hgtk | 4096 | 1024 | 3 | 64 | 0.40 | 1 | 0 | 0 | 进（h≫k） | **40/40 ok=1** | 1024=m | PASS |
| sparse-d3-fp32-ign | 6144 | 1536 | 3 | 64 | 0.20 | 0 | 1 | 0 | 进 | **40/40 ok=1** | 1536=m | PASS |
| c5scale-d3-f16 | 16000 | 2048 | 3 | 64 | 0.20 | 1 | 1 | 1 | 进（c5 规模） | **40/40 ok=1** | 2048=m | PASS |
| c5scale-d3-fp32-dens | 16000 | 2048 | 3 | 64 | 0.25 | 0 | 0 | 1 | 进（h≈131≫k） | **40/40 ok=1** | 2048=m | PASS |
| r0-allminus | 4096 | 1024 | 2 | 64 | 0.00 | 0 | 0 | 0 | 退 | **40/40 ok=0** | 1024=m | PASS |
| decline-pool-d3-f16 | 4096 | 1024 | 3 | 64 | 0.50 | 1 | 0 | 0 | 退（#2b 池超限） | **40/40 ok=0** | 1024=m | PASS |
| degenerate-bigr | 4096 | 1024 | 2 | 64 | 8.00 | 0 | 0 | 0 | 退（#1b 网格退化） | **40/40 ok=0** | 1024=m | PASS |

判据（缺一不 PASS）：`A==B` 逐字节 ∧ 每核 ok 与期望一致（进 ⇒ 40，退 ⇒ 0）∧ `Σnq == m` ∧ `unwritten0 == unwritten1 == 0`。
**"全 40 核 ok=1"是硬要求**：任何一个核回退 ⇒ 那格收益归零（AGENTS §0.5 ⑳）。

## 6. 门禁状态（本机，全部 `[VERIFIED-local]`）

| 门 | 结果 |
|---|---|
| `python -B build\_suite_vec.py v2013-global-csr` | **29/29 PASS** |
| `python -B build\_suite_cells.py v2013-global-csr` | **8/8 PASS** |
| `python -B build\_suite_seg.py v2013-global-csr` | **13/13 PASS** |
| `python -B build\_prefire_check.py ops\radius\v2013-global-csr --parent=ops\radius\v2010-all8-unblock` | **PASS，0 err / 4 warn**（4 条都是父包同款 `flag MTE2_V(0)` 编号提示） |
| `python -B build\v1032_pc.py v2013-global-csr`（`bn=40`） | **8/8 PASS** |
| `python -B build\v2013_csr\test_csr40.py`（40 线程真同步） | **11/11 PASS** |

⚠️ 五道常设门对 `RadiusGlobalCSR` **零覆盖**：它们都跑 `bn=1`，而门里有 `a.bn == 40` ⇒ 全部走"一致回退"，
只证明"没有回归 + 能编译"。**新臂的真实覆盖只在 `test_csr40.py` 与 `v1032_pc.py` 的 `bn=40` 里。**

## 7. 预期增益与预登记判据（**全部 `[UNVERIFIED]`**）

依据（判题机价目，`FACTS.md` §23：GM 标量读 73 cycle、UB 标量 7.4、`PipeBarrier` 1.04、稠密向量 0.156 cycle/lane）：

- **c4（D=2, n≈22272, m≈22272, h=37 < k=64）**：基线每查询扫一遍点的邻域是 `⌈m/40⌉ = 557` 次逐查询扫；
  本包每核只扫 `n/40 = 557` 个点 **一次** ⇒ 点侧 GM 读次数从 `m·(h 相关重读)` 降到 `2n`（bbox + 直方图/重排），
  主要成本变成"每核 557 点 × (3 标量存 + 3 标量读)"＋ 12 000 个候选池 lane 的向量算术。
  预期 **≈360–390 µs vs 基线 585 µs ⇒ 1.5×**。⚠️ 已知反向项：前缀和 `C≈1024` 在 40 核上各算一遍（≈24 µs）、
  每格一次归并（`C/40 = 26` 格 × 平均 ~140 候选），若候选密度高于预期这两项会吃掉大半收益。
- **c5（D=3, n≈60000, m≈5100, k=64）**：碎片 1.32 MB 装得下（§4），但 `neig=27` 使候选池
  `27 × align8(maxCell)` 很容易顶到 2048 上限 ⇒ **预期会大量落到"一致回退"**；
  即便不落，#3 的 `4·align32(4n) = 960 KB` 标量 GM 存 × 60 000 点 ≈ 60 000 × 4 × 73 cycle/40 核 ≈ 438 µs
  ⇒ **`[UNVERIFIED]` 预期 ≈400 µs，相对基线 266 µs 是负的**。

**预登记判据（先写在这里，事后不许改）**：
> 判题机读数 **`c4 > 570 µs` 或 `c5 > 260 µs` ⇒ 本包判负，回滚**（D=3 路由单独再回滚一次并可保留 D=2）。
> 若 `c4 ≤ 460 µs`（≥1.27×）则 D=2 臂算机制兑现，可在此基础上做 §8 的补救。

## 8. 已知风险 R1（Medium）与补救

**R1：阶段 3/4 的跨核写走"标量 GM 存"（`__gm__ float* p[i] = v`），而 `SYNCALL_FACTS.md` §2.2 规定跨核共享的碎片必须走 MTE 通道
（`DataCopyPad`）才保证 `SyncAll` 之后的可见性。** 本地 shim 没有 `dcci`/缓存模型 ⇒ **这条本地永远测不出来**。
为什么还是走了标量：`DataCopyPad` 落盘粒度 32 B，每 `(格,核)` 块会多出 ≤7 个 lane，
c4 会把候选池放大 5~6 倍、D=3 直接爆 `out0` 容量。
**补救（若判题机出现"只有 CSR 臂结果错、回退路径对"）**：把阶段 3 的 scatter 改成
`align8` 分块 + `DataCopyPad`，阶段 4 的池读用 `Gather` 从 32 B 对齐的块里压回紧凑池。
判据：`test_csr40.py` 全绿 + 判题 8/8 Pass 且逐格 µs 仍在 §7 的门内。

其他：
- **R2**：`SyncAll` 只能在最外层（§4 第 3 条）⇒ 本包严格 5 行壳把它放在 `Process()` 顶层，核内只调 `syncAll()`。
  7 道屏障全部**无条件**执行（不在任何 `if` 里），违反即死锁。
- **R3**：32 B 写粒度（§4 第 1 条）—— `out0` 的碎片基址全部 32 B 对齐（`align32`），
  `out1` 行写是逐标量（无对齐要求），空槽 `(-1,-1)` 逐槽写。
- **R4**：`a.o0` 基址 64 B 对齐由 `Process()` 的 `off == 0 && (kk & 7) == 0` 保证（沿血统包）。

## 9. sid / 台账

**未发**（本对话没有任何判题机提交，本包内不引用任何 sid）。
