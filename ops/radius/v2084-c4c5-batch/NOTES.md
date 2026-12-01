# `v2084-c4c5-batch` —— c4/c5 臂 Stage 5 的 `nh` 排空批化（每查询一次 → 每批一次）

> 父包：`ops/radius/v2072-t11-combo`。**唯一变量 = Stage 5「`GatherMask` 之后的 `PipeBarrier<PIPE_ALL>` +
> `rsvdCnt` 标量回读」从「每查询一次」改成「每批一次」。**
> 本文件不含任何实测性能数字：本机无 NPU/CANN，凡带 µs / 分数 / 加速比的行一律 `[UNVERIFIED]`。
> 门禁读数（本地 CPU 仿真）只是**语义等价性**证据，不是性能证据（`AGENTS.md`「远端交接硬性规则」第 1 条）。

---

## 0. 预登记判据（**读任何读数之前就写定**）

| 档 | 判据（与**同夜重交**的 `v2072-t11-combo` 逐格比 µs） |
|---|---|
| **兑现** | c4 `≤ −12.0 µs`（≥2.0%）**且** c5 不劣化（`≥ −3.0 µs`） |
| **部分兑现** | c4 `−3.0 ~ −12.0 µs` |
| **反证 ⇒ 关闭本臂批化** | c4 `> +2.0 µs`（不变快反而变慢），**或** c4 不变而 c5 `> +3.0 µs` |
| **中性（判为"排空价 ≈ 屏障价"）** | c4 `−3.0 ~ +2.0 µs` 且 c5 `−3.0 ~ +3.0 µs` |

判据为什么用 c4 的 ±2 µs 而不是更细：本包的机制只可能落在 ms 格，而 ms 格的窗口计（c2）在同码上测到过 +18% 漂移
（`AGENTS.md` §0.7 第 6 条）⇒ 小于 2 µs 的读数不可判。**这不影响 c1/c7 的读数**，因为本包不碰 c1/c7 的代码路径
（`RadiusQueryCells` / `RadiusGridScan` 一行未动）。

**预算上限（本包不承诺）**：`q-vs` 线在 c1 臂的等价改动 = `v1601-qvbat`（**已建、未发**）。
`build/cb01/qvs2/REPORT.md` §5 把它的期望压在 `+0.0 ~ +1.5` 均分、中心 `+0.8~+1.2`，且明写
「本地能证的那份几乎是零，钱全部赌在 shim 没有建模的 V→S 排空价上」。本包**继承同一个不确定性**，见 §6。

---

## 1. 血统与 md5

| 文件 | 父包 `v2072-t11-combo` | 本包 `v2084-c4c5-batch` | 结论 |
|---|---|---|---|
| `op_host/radius.cpp` | 19 091 B `44e286f74326` | 19 091 B `44e286f74326` | **逐字节相同（未动）** |
| `op_kernel/radius_tiling.h` | 1 562 B `1036a1500402` | 1 562 B `1036a1500402` | **逐字节相同（未动）** |
| `op_kernel/tiling_key_radius.h` | 3 430 B `afada4ae46bf` | 3 430 B `afada4ae46bf` | **逐字节相同（未动）** |
| `op_kernel/radius.cpp` | 251 421 B `1337561687c5` | 252 598 B `de5507506f4b` | **唯一改动文件** |
| 合计 | 275 504 B | **276 681 B** | < 390 KB 上限；`CRLF = 0`；`workspace = 0`（host 未动） |

父包血统：`v2072-t11-combo` = c4/c5 的 CSR 臂（`RadiusGridScan` + `RadiusCsrUB<DD>` 阶段 1–6）与
`v2071`/`v2062` 的向量前缀和 / 光环 / cid 缓存三件套合并体。本包**不动**这些，只动 Stage 5 里 `nh` 的读法。

---

## 2. 唯一变量（落到行）

`op_kernel/radius.cpp`（**行号以本包文件为准**）：

| 位置 | 父包 | 本包 |
|---|---|---|
| **L4229–L4242** | — | 新增「相位 A」：`uint64_t nhv[4]`；批内 `nb` 条查询的 `GatherMask` 全部先发，落点分段 `u.hits[tq*as]`，其间只插 `PipeBarrier<PIPE_V>()`；发完再插**一道** `PipeBarrier<PIPE_ALL>()` |
| L4243 起（原 L4232 起） | 批内**逐查询**：`GatherMask(u.hits, …)` → `PipeBarrier<PIPE_ALL>()` → 读 `nh` | 「相位 B」：`LocalTensor<int32_t> hq = u.hits[tq*as];`、`const int32_t nhx = (int32_t)nhv[tq];` |
| L4246 / L4252 | `u.hits.ReinterpretCast<float>()` | `hq.ReinterpretCast<float>()` |
| L4265 / L4268 | `u.hits.ReinterpretCast<float>()` | `hq.ReinterpretCast<float>()` |
| L4303 | `u.hits.GetValue((uint32_t)t)` | `hq.GetValue((uint32_t)t)` |
| L4190–L4192 | — | `#ifdef RADIUS_PROBE` 探针 `RadiusProbeHook(12, nb-1)`（只在本地门禁定义；判题不定义 ⇒ 死码，0 B） |

**净增 23 行**（`build/_prefire_check.py` 报数），其中 18 行代码 + 5 行注释/探针。

### 2.1 为什么这**不是**两件事（原计划的变更 2 已撤下）

`build/t15_c4c5/BLUEPRINT.md` §5.2 原列两条：① 本包的 `nh` 批化；③ Stage 2 的「cid 单平面」。
**③ 已实现、已跑门、已证伪，整块撤下**，证据见 §7。所以本包是**单变量**包，不存在"复合改动要不要拆"的问题。

---

## 3. 变更 1 的逐行论证

### 3.1 语义（等价性）

批化只改变 `rsvdCnt` 的**回读时机**与 `PIPE_ALL` 的**道数**，不改变任何算术、任何落点地址的内容：

- 父包：`GatherMask(dst=u.hits, …, nh)`（每条查询共用同一落点 `u.hits`，且**紧接着**就读 `nh`）
  ⇒ 必须每条查询一次全排空，否则下一条会覆盖上一条的载荷。
- 本包：第 `tq` 条查询写 `u.hits[tq*as]`（**各写各的段**），全部发完才读 `nhv[tq]` 与 `hq`。

### 3.2 分段容量与对齐（三段式证明）

1. **段不重叠**：`as = (al + 255) & ~255`，批宽 `w = nb*as`；`nb ≤ TbB = pcap/as` 且 `nb ≤ rowBo`、`nb ≤ 4`
   ⇒ `nb*as ≤ pcap`（c4 `pcap=4096`，c5 `pcap=2048`）⇒ 段完全落在 `u.hits` 内。
2. **写不越段**：`GatherMask` 的 dst 写量按 32 B 粒度向上取整，`≤ ceil(al/8)*8 ≤ as`（`as` 是 256 的倍数）
   ⇒ 第 `tq` 段写不越过第 `tq+1` 段首。
3. **基址对齐**：段首 `u.hits[tq*as]`，`as` 为 256 float = **1 KB** 的整数倍 ⇒ 满足 `AGENTS.md` §4 第 1 条
   「行跨步必须是 32 B 的整数倍且基址对齐」。掩码基址 `u.msk[(tq*as)/32]` 以 **uint32 字**为单位，
   `(tq*as)/32` 字 = `(tq*as)*4` 字节 = 1 KB 的整数倍 ⇒ 也是 32 B 对齐。

### 3.3 屏障替换（等价，不是"省屏障"）

父包在批内要付 `nb` 道 `PipeBarrier<PIPE_ALL>`；本包付 `nb` 道 `PipeBarrier<PIPE_V>` + **1 道** `PIPE_ALL`。
那道 `PIPE_ALL` 同时盖住父包里被 `PIPE_ALL` 覆盖的**三件事**：

1. 批内各查询的 `rsvdCnt`（`nhv[tq]`）被标量读；
2. `u.hits` 各段的载荷被标量读（L4303）；
3. 上游 L4225 `Duplicate(u.row32, -1, nb*kk8)` 的向量写被标量写 `rw.SetValue`（L4272 附近）读到。

批内相邻的同 pipe 写（`GatherMask` 落盘 vs 下一条 `GatherMask` 落盘）由 `PIPE_V` 保序，遵守 `AGENTS.md` §4 第 2 条
「纪律 0」。**没有新增任何 `SetFlag/WaitFlag`，也没有碰事件 ID 6/7** ⇒ `_prefire_check.py` 的 B2 检查干净。

> ⚠️ 口径纪律（照抄 `qvs2` §6 的自我约束）：**收益不许记在"少了 `nb-1` 道 `PIPE_ALL`"名下**。
> 按 `AGENTS.md` §0.5 第 3 条，一道屏障本身只值 ≈1.04 cycle；主张的收益在「**全排空**（V 管排空 + V→S 交接）
> 的次数」上，即 `qvs2` 记的 `F_drain`。本包把 c4 臂的 full-drain 次数降到 1/4 左右（§5.3 的实测触发计数）。

---

## 4. 为什么不是已封 / 重复方向

| 邻居 | 它做什么 | 与本包的差别 |
|---|---|---|
| **`v1601-qvbat`**（已建、**未发**） | c1/c7 臂：`T=4` 条查询的算术+`CompareScalar`+`GatherMask` 打进槽，**相位 A/B**，排空 `75 → 20` | **同一个机制、另一条臂**。`q-vs` 是 `AGENTS.md` §0.1 明确**在研立项**（不是已闭）；`v1601` 从未发炮 ⇒ `F_drain` 至今**没有平台读数**。本包把它移到 c4/c5 的 CSR 臂——那里的批宽是**结构性的 2~4**（探针实测 c4 每核 full-drain 次数 −70~74%），比 c1/c7 的 `3.75 → 1.00` 更厚 |
| **`v1460-gmask`**（已判，`−1.26` 均分） | 把 prep 的 3 条 `Gather` **换成** `GatherMask`（元素 448→1344，调用数 3→3），出参 `(void)rsv` **一次都没读** | **方向相反**：它增加元素、不减调用；本包元素数不变、调用数不变（c4 每查询仍 1 条 `GatherMask`），只减排空。它同时是本线的**定价锚**：`982 cycle/次`，而且是在**完全不读 `rsvdCnt`** 的情况下付出的 ⇒ 至少一半的价在 API 内部按元素/按次收，**本包一点都没碰这部分**（§6 的诚实区间就来自这） |
| **`v1370-us4qt`**（已判，`+0.54`） | 把 `T=4` 条查询的**算术**打进 lane，保留 `T'` 次 `CompareScalar` + `T'` 次 `GatherMask` + `T'` 次 `selv` 读 | 它**摊薄算术**，不减排空 ⇒ 与本包正交，可叠加 |
| **`v975-vslat`**（已建、未发） | 同掩码同源表**再发一次**压实（调用数 +1、元素 +448） | 它是**仪器**（测边际价 ∝ lane 还是可重叠），本包是**机制** |
| **`v1370` 的 c8 `−9.7%`** | — | 已查清：其 QT 分支保留 `T'` 次 `GatherMask`/`PIPE_ALL`/`selv` ⇒ 与本包机制**无关**，是中性的"多槽结构真机可跑"正向证据 |

已闭方向逐条对照（`AGENTS.md` §0.5）：造表向量化（未碰）/ 启动入口 / `blockDim` / 写端攒批 / FMA / fp16 打包 /
空间索引（三种具体实现）/ **流水屏障策略**（本包不主张屏障价，见 §3.3 的口径纪律）—— **一条都没碰**。

---

## 5. 门禁读数（本地，只证语义）

### 5.1 `_prefire_check.py`

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2084-c4c5-batch --parent=ops/radius/v2072-t11-combo
差分：新增/改动 23 行（父包 v2072-t11-combo）
[OK  ] v2084-c4c5-batch  (0 err / 0 warn)
RESULT: PASS（可发）
```

A1–A4（DMA `blockLen` 常量性 / `%8` / 32 B 常量 UB 偏移 / `<x>/8` 位图步长）全过，B2（新增 flag）0 warn。

### 5.2 34 用例 × 40 线程真同步 A/B（`build/v2084_gate/gate_v2084_csr.py`）

```
RESULT: PASS   (34 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)
GATE PASSED ON v2084-c4c5-batch!
```

- **34/34 用例 `A == B: True`**（向量/CSR 路径 vs 工厂标量参考，逐字节）。
- **27 个用例 `ok=40/40`**（`Σnq == m` 逐用例成立，`m` 全部对得上）；另外 **7 个用例 `ok=0/40`** 是
  **结构性回退**（`r=0` 全空 / `r` 过大 / `k=2048` 溢出 UB / `k<9` 预算不足 / 稠密 `r=2.0`），这些用例
  `ok=0` 是设计好的 fail-closed，**A/B 仍逐字节相同**。
- `nqsum == m` 在**全部 34 个用例**上成立；`unw=0/0`、`viol=0` 全绿；`AFTER max_q == ceil(m/40)` 全 27 例成立。
- 该脚本复用**冻结**的 `build/v2071_gate/gate_v2071_csr.py`（只 import，不改一字节），
  本包的用例集在 `v2072_gate` 的 30 例之上再加 4 例偏斜/聚簇用例（`skew-x31`、`qcell-dom-d2/d3`、`qbimodal-d2`）。

### 5.3 机制触发计数（`AGENTS.md` ⑳ 要求：门开着 ≠ 机制跑了）

探针 `RadiusProbeHook(12, nb-1)` 在**每一个批头**报「本批省掉的排空次数」。34 用例、40 线程累加：

**`Σ(nb-1) = 145 314`**；`nb ≥ 2`（真批化）在 **26/27 个非退化用例**里出现。

| 用例 | `Σ(nb-1)` | 占该用例查询数 | 用例 | `Σ(nb-1)` | 占该用例查询数 |
|---|---|---|---|---|---|
| `halo-c4-real` | 16 386 | **73.6 %** | `nofit-cid-d3` | 128 | 2.4 % |
| `kW-k17-n4k-m32k` | 24 249 | **74.0 %** | `nofit-cid-d2` | 257 | 25.1 % |
| `kW-k25-n4k-m16k` | 11 778 | 71.9 % | `qbimodal-d2` | 5 823 | 71.1 % |
| `kW-ign-k25` | 12 216 | 74.6 % | `qcell-dom-d2` | 5 862 | 71.6 % |
| `kW-k25-same` | 12 216 | 74.6 % | `qcell-dom-d3` | 5 | **0.1 %** |
| `kW-k15-hf` | 11 820 | 72.1 % | `d3-k128` | 450 | 22.0 % |
| `kW-k31-n8k-m12k` | 8 892 | 72.4 % | `c5-d3-f16-n61k` | 223 | **4.4 %** |
| `kW-k31-n4k-m8k` | 5 835 | 71.2 % | `c5-d3-f32-n61k` | 246 | **4.8 %** |
| `kW-k31-hot` | 4 122 | 50.3 % | `halo-c4-r005-d2` | 3 432 | 55.9 % |
| `halo-c4-r012-d2` | 5 748 | 70.2 % | `halo-c4-gp1360` | 4 953 | 60.5 % |
| `halo-c4-ign-d2` | 5 892 | 71.9 % | `halo-c4-hot-d2` | 2 988 | 48.6 % |
| `halo-c4-k512-d2` | 561 | 13.7 % | `halo-c4-med-d2` | 26 | 0.6 % |
| `nofit-n20k-m2k` | 1 161 | 56.7 % | `skew-x31` | 45 | 0.7 % |

**要读出来的两件事（都是结构量，不是性能读数）**：

1. **c4（`DD==2`，`pcap=4096`）臂的 full-drain 次数降到约 1/4**（73～74 % 被省掉）——
   因为 `as = (al+255)&~255` 在 c4 的小 `al` 档上很小（探针 `tb` 分布里 `as=256/512` 占多数），
   `TbB = 4096/as` 达到 4 的上限，`nb` 基本被 4 钳住。
2. **c5（`DD==3`，`pcap=2048`）臂几乎不批**：`as ≈ 1792` ⇒ `TbB = 2048/1792 = 1` ⇒ `nb=1`，
   只有 `al` 小的块能批到 2 条以上（实测 `Σ(nb-1)` 只占该用例查询数的 4.4～4.8 %）。
   ⇒ **本包实际只对 c4 有量级意义；c5 的读数应当 ≈ 中性**。这一点在发炮前就写死在判据里（§0 的 c5 一列）。
3. 唯一 `Σ(nb-1)=0` 的非退化用例是 `halo-c4-pool-d2`（超密 `r=0.5`，`al ≈ pcap` ⇒ `TbB=1`）；
   4 个 `kW-*-nofit` / `r0` / `degenerate` / `dense` 用例根本不进批循环（`ok=0/40`）。

⛔ **不许把 `Σ(nb-1)` 当时间**：它是"省掉的排空**次数**"，一次排空值多少 cycle 正是本包要去平台问的问题（§6）。

### 5.4 ⚠️ 常设门禁 `build/_suite_vec.py` 对本包**编不过**（父包同样编不过，非本包引入）

若验收时跑 `python -B build/_suite_vec.py v2084-c4c5-batch`，会看到 `编译失败`。**先看这条**：

```
$ python -X utf8 -B build/_suite_vec.py v2072-t11-combo   # 父包，一行未改
   errors=29  undeclared=['MrgSort', 'Sort32']  → 编译失败: v2072-t11-combo B
$ python -X utf8 -B build/_suite_vec.py v2084-c4c5-batch
   errors=29  undeclared=['MrgSort', 'Sort32']  → 编译失败: v2084-c4c5-batch B
```

两次**错误条数、未声明符号集、类型转换缺失集逐条相同**（日志：`build/v2084_gate/_sv_parent.log`、
`build/v2084_gate/_sv_mine.log`）。根因是 `build/research/2dtile/shim2dt.h` **没有** `MrgSort` /
`MrgSortSrcList` / `Sort32` 三个原语，而 c4/c5 的 CSR 臂（`v2051` 起）Stage 5 用了它们
⇒ **这个 shim 覆盖不到本族内核**。这也是本仓为 CSR 臂单独维护 `build/v2071_gate/gate_v2071_csr.py`
（自带含排序原语的 shim）的原因；§5.2 的 34 用例读数就是在那套 harness 上跑的，**编译与执行都通过**。

---

## 6. 预期增益 `[UNVERIFIED]` 与反证条件

**唯一可以把话说死的一句**：本包**在语义上零风险**（34/34 逐字节相同；纯时序重排；不新增 flag / 不新增 UB /
不改宿主 `blockDim` / 不改 `workspace`）。

**收益的诚实区间**（继承 `build/cb01/qvs2/REPORT.md` §3.3/§5 的定价，**不是本机读数**）：

```
每帧省 = (排空次数基线 − 排空次数本包) · F_drain
c4-real: 557 → 147 次/核  ⇒ 省 410 次/核
F_drain ≈ 20  cycle（纯标量读 + 一道屏障 1.04 + ~19）⇒ 8 200 cycle ≈ 0.004 ms → 几乎不可测
F_drain ≈ 400 cycle（若 v1460 的 982 里有六成是排空/交接）⇒ 164 000 cycle ≈ 0.08 ms → 可测
```

`F_drain` 本仓**没有出处**：`v1460` 的 `982 cycle/次` 是在 `(void)rsv;`（**不读**出参）下测的
⇒ 至少一半是 API 内部的每元素/每次价，**本包一点都没碰**。`[UNVERIFIED]`
⇒ **本包的定位是"判别器"而不是"收益包"**：一发同时回答
「`PIPE_ALL` 的全排空 + V→S 交接在 c4 臂上到底值几十 cycle 还是几百 cycle」。
这也是 `q-vs` 线（`AGENTS.md` §0.2 ①「四格共因」）在 c4/c5 侧唯一还没被劈开的量。

**反证条件（发炮后按 §0 判）**：若 c4 不变甚至变慢，唯一可能的机制是
「把 `nb` 条查询的压实挤成背靠背发射后，`GatherMask` 之间的 V 队列冲突/掩码读带宽恶化，吃掉了排空的节省」
⇒ 指名死因后，`q-vs` 这条臂上的任何"减排空"设计一律不发（与 `qvs2` §7.2 的最后一行同一处置）。

---

## 7. 撤下的变更 2：Stage 2「cid 单平面」（`BLUEPRINT` §5.2 ③）

**结论：在本仓的硬约束下不可实现，整块撤下，不进本包。** 证据链（全部本地可复现）：

1. **提案**：在 `RadiusCsrCidPlanesF`（L3546–L3571）之后用 `Muls/Adds` 把三张平面预乘成一个 float 平面、
   再 `Cast` 成 int32 单平面，让 Stage 2 的逐点标量直方图**只读 1 次 UB**而不是 `DD` 次
   （DD=2 省 1 次、DD=3 省 2 次 × 7.4 cycle/次）。
2. **实现**：按提案落到了 L3822–L3846（`Muls`×2 + `Add`×2 + `Cast`，落点 `u.ppz` 的 int32 视图，浮点中转 `u.ppj`）。
3. **门禁结果**：34 用例里 **27 个 `A == B: False`**，`ok=40/40`、`nqsum == m` 却都对 ⇒ 不是崩溃，是**逐点格号算错**。
   逐项隔离（`build/v2084_gate/_dbg_variants.py`，四种内核 `k_none`/`k_c1`/`k_c2`/`k_c2_spA`/`k_c2_spB`/`k_c2_gx0` 全跑）：
   `k_none`（两处都回滚）✅、`k_c1`（只留变更 1）✅、`k_c2`（只留变更 2）❌
   ⇒ 与变更 1 无耦合，变更 2 单独就是错。
   把浮点中转/落点换成**完全私有**的 `u.spA`/`u.spB`（排除踩活区）仍然 ❌ ⇒ 不是 UB 别名问题。
   逐字节差：`d3-k128`（`m=2048,k=128`）有 119 339 个 int64 元素不同、2046/2048 条查询受影响（q=0 参考 47 命中 vs 本包 4）
   ⇒ 单元格结构被破坏。
4. **根因（已被证明，不是猜测）**：父包的格号是**逐轴截断再线性加权**：
   `cid = (int32)px + (int32)py*gx + (int32)pz*gxy`（`px = clamp((x-mn)*iv, 0, gn-1)`，**分式一般非整**）。
   单平面写法只能算出 `round(px + py*gx + pz*gxy)`，与"先逐轴截断再加权"**在数学上不等**：
   例如 `px=0.9, py=0.1, gx=10` ⇒ 基线 `0 + 0 = 0`，单平面 `round(1.9) = 2`。
   而 `trunc` 也不能换成"对和取整"：格号必须是**逐轴 slab 的笛卡尔积**，否则 3×3/3×3×3 邻域枚举不再覆盖半径 `r`
   （会漏命中，属于语义错，不是精度问题）。
5. **唯一精确解被红线挡住**：逐轴 `floor`（`px ≥ 0` ⇒ `floor == 截断`）在本仓只有 `Cast(..., RoundMode::CAST_FLOOR)`
   能表达，而它是**本包的硬红线**，且本仓**真机 0 次先例**：
   - `v2048-csr-fast` 写了这个函数（L4316–L4348），注释逐字写着「**未接线**……为保证交付绿，已整块回滚」；
   - `v2060-csr-fast-s124` / `v2062` / `v2066` 三处注释逐字写着
     「⚠️ 与 v2048 的关键差别：**不做 `Cast(CAST_FLOOR)`** —— 本仓真机 0 次先例、v2060 明令禁用」。
   ⇒ 父包选择"每点 3 次 UB 标量读"**正是这个红线的结果**，不是漏掉的优化。
6. **本地门禁对这个方向没有判别力**：`build/research/2dtile/shim2dt.h` 里的
   `Cast(LocalTensor<int32_t>, LocalTensor<float>)` 是 `dst.SetValue(k, (int32_t)src.GetValue(k))`，
   **忽略 `RoundMode`、一律截断**。⇒ 任何"浮点→int32 取整"的实现在本机都只能验到"截断"这一种语义，
   `CAST_ROUND`/`CAST_FLOOR`/`CAST_RINT` 的差别在本地**测不出来**。这也是为什么本包**不**换一种 RoundMode 蒙过去：
   本地绿只能证明"在截断语义下对"，上真机按 `CAST_ROUND` 执行就必然错（上面的 `0.9 + 1.0 → 2` 就是最小反例）。

**⇒ 唯一还能做的形态是"改语义但两侧同步改"**（让点侧与查询侧都用 `round`，见 `RadiusCsrCid` 的另一处调用），
那要同时改 Stage 2 点侧、Stage 2 查询侧、Stage 5 fail-open 重算侧、cid 缓存写入侧四处口径，
并且要让 3×3 邻域覆盖性重新成立 —— 这是**换算法族**，不是"低风险两处改动"，**不在本包范围内**。

---

## 8. 本包明确没动的东西

`RadiusSmallDirect` / `RadiusUbDirect`（一行未动）｜`op_host/` 与两份 `tiling_key/tiling` 头（md5 未变）｜
`build/` 里既有脚本与 `build/v2072_gate/`、`build/v2071_gate/`（只 import，不改）｜`ops/radius/` 其余全部包｜
Stage 2 的 cid 计算（与父包逐字节相同）｜`RadiusCsrPrefixVec` / 光环 / cid 缓存 / Stage 6｜
事件 ID 6/7（未用任何 `SetFlag/WaitFlag`）｜UB 总量（`RadiusCsrUB<2>::ubEnd = 188 928`、`<3>` 未变，**零增长**）。

---

## 9. 边界自检（`handoff/gpt/tools/check_scope.py`）

`python -B handoff/gpt/tools/check_scope.py --check` 当前返回 **`RESULT: FAIL`**，但**与本包无关**：
失败项全部是**别的会话留下的既存脏区**——`[FAIL] 分支变了：overnight/radius-overnight-1121 -> main`、
`[FAIL] 受控文件被改：2_roxy/TRANSCRIPT.md / AGENTS.md / README.md / build/cell_diff/* / build/devlab/* …`，
`越界改动 = 4326`、`handoff/gpt 内改动 = 74599`（基线是 2026-11-23T21:49 的快照，此后全仓一直在动）。

**本包的写入足迹全部落在允许区**（99 个新建文件，逐条核过 `check_scope` 自己的判据
`NEW_VARIANT_RE = ^ops/radius/v\d+…/` 与 `NEW_BUILD_RE = ^build/`，`tier()` 全判 `ok` / INFO 层）：

- `ops/radius/v2084-c4c5-batch/` 5 个文件（4 源文件 + 本 `NOTES.md`）—— **全新包，未改任何既有包**；
- `build/v2084_gate/` 全套门禁脚本与日志 —— **全新目录**；
- 全仓范围内**没有任何既有文件被我改过或删除**（本会话未执行任何 `git` 命令）。

`check_scope` 的 `[WARN] 新变体包缺 NOTES.md` 名单里**没有** `v2084-c4c5-batch`（本文件就是它的 `NOTES.md`）。

---

本包的 sid：未发。
