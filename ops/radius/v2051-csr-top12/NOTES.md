# v2051-csr-top12 —— CSR 臂上「每查询一次 V→S」的三处结构性削减

> 血统包 = **`ops/radius/v2045-csr-v4`**（整目录逐字节复制，父包自报判题 `8/8 Pass`、均分 **37.70**、
> sid `6b0c72ff85ad43bbe004904e`）。本包**只在 `op_kernel/radius.cpp` 的 `RadiusGlobalCSR` 里**动，
> `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` **一个字节都没改**。

## 0. 四个上传文件（提交面体检）

| 文件 | 字节 | CRLF | md5（本包） | md5（父包 v2045） |
|---|---|---|---|---|
| `op_host/radius.cpp` | 18571 | **0** | `7183FFB1ED4A26997B8CD76867FE3ABB` | 同左（未改） |
| `op_kernel/radius.cpp` | 352072 | **0** | `0F254F539472643CF01748B44C216586` | `4D74132E01DDE19E9698D1A16718E88D`（341825 B） |
| `op_kernel/radius_tiling.h` | 1562 | **0** | `1036A15004028CF2B3069319C56A7618` | 同左（未改） |
| `op_kernel/tiling_key_radius.h` | 3430 | **0** | `AFADA4AE46BF3485043760DD0BD40BDE` | 同左（未改） |
| **合计** | **375635** | **0** | — | 365388 B（上限 **399360 B**） |

⇒ 源码 **375635 B < 390 KB**；`CRLF == 0`（4 个文件全查）；`workspace = 0`（host 未改，父包即
`GetWorkspaceSizes(1)[0] = 0`）；无新增头文件（`#include` 面未动）。

**UB 峰值（`static_assert` 钉死，未加一个字节）**

| | 峰值 | 位置 |
|---|---|---|
| `DD == 2` | **188928 B**（`ubEnd`） | `static_assert(... ubEnd == 188928)`（逐字节等于父包），`<= 192512` |
| `DD == 3` | **172288 B**（`oSB + 16384`） | `static_assert(... ubEnd <= 188*1024)` |

两条新臂用的临时区都落在**已经存在、且在本阶段必空**的缓冲里（`spA` / `spB` / `row32`），
所以 UB 布局、所有 `oXXX` 偏移、所有 `static_assert` **一字未动** —— 这是本包最要紧的"零额外 UB"证据。

---

## 1. 三个唯一变量（全部在 `RadiusGlobalCSR` 内，互相独立，逐条可单独回退）

### 1.1 `[TOP-1a]` 阶段 6 的 `V_S` 从「每行一次」→「每批一次」

**位置**：`RadiusGlobalCSR` 阶段 6「整行写回 `o0`」的批循环（`for (tb ...)`，注释块
`[v2051 · TOP-1a]`），即父包「`Duplicate(u.row32[r2*kk8], qi, cntA)` → `SetFlag/WaitFlag<V_S>` →
逐槽补 `-1`」那一段。

**血统代价**：批内每行一次 `V→S`（≈73 cycle/次，`OPLAW.md` §2）。c4 每核 640 行 ⇒ **640 次/核**。

**改法**：批内拆两趟。
1. 第一趟（只发向量写）：读 `cnt = (int32_t)(u.dd.GetValue(...) + 0.5f)`，算 `c2 = min(cnt, kk8)`、
   `cntA = (c2 + 7) & ~7`，把 `c2/cntA` 记进**栈**数组 `c2a[64] / cntAa[64]`，发
   `if (cntA > 0) Duplicate(u.row32[r2*kk8], qi, cntA)`。
2. **一次** `SetFlag/WaitFlag<HardEvent::V_S>(0)`（V 队列有序 ⇒ 一个事件对盖住批内全部 `Duplicate`）。
3. 第二趟：只做标量补 `-1`（`for (s = c2a[r2]; s < cntAa[r2]; ++s)`）。

**为什么合法（三条都要成立，缺一不可）**
- **写片互不相交**：行 `r2` 的落点是 `r2*kk8`、长度 `cntA <= kk8`，而 `kk8 = (kk+7)&~7` 是 8 的倍数
  ⇒ 每片起点都是 32 B 整数倍、32 B 粒度写不跨行。
- **`cnt` 不依赖向量写**：只读 `u.dd`（MTE2 早已在 sync#5 前落地）⇒ 第一趟的标量读不需要 `V_S`。
- **顺序仍被保证**：第二趟的标量写在批尾 `PipeBarrier<PIPE_ALL>()` 之前完成，而随后的
  `Cast(u.row64(), u.row32, ...)` 读 `row32` ⇒ 父包那道 `PIPE_ALL` 原封不动地守着它。

**上界**：`rowB = (pcap/2)/kk8`，`k >= 32` ⇒ `kk8 >= 32` ⇒ `rowB <= 64`（DD2 `2048/32 = 64`）。
另加 `if (rowB > 64) { rowB = 64; }` 把这件事写成代码（恒不触发，只是让栈数组长度 64 对编译器显然成立）。

**预期**：c4 每核省 `(rowB - 1) × 73` cycle —— `k=64`（`rowB=32`，DD2）⇒ **2263 cycle/核**；
`k=32`（`rowB=64`）⇒ **4599 cycle/核**；DD3 `k=1024`（`rowB=1`）⇒ **0**（结构上就没有批可省）。

### 1.2 `[TOP-1b]` 阶段 5 `spOK` 路的 `V_S` 从「每查询一次」→「每批一次」

**位置**：阶段 5 查询批循环 `while (q < qm)` 内，`if (spOK)` 分支（注释块 `[v2051 · TOP-1b]`）。

**血统代价**：每条查询「`Cast(rw, hitsF, nc8)` → `SetFlag/WaitFlag<V_S>` → 逐槽补 `[cnt, nc8)` 的 `-1`」
⇒ **每查询一次 V→S**。

**改法**：`Cast` 照发，残渣区间只**记账**（`nk2[tq] = cnt; nkA[tq] = nc8;`，栈数组长度 4），
`tq` 循环之后**一次** `V_S` 统一补；`anyP` 为假（批内一条都不用补：插入排序路 / 小排序路 /
`cnt` 恰好 8 对齐）时**连事件对都不发**，保证那两条路与血统代价逐条相同（不给它们加税）。

**上界**：`TbB <= 4`（父包 `if (TbB > 4) { TbB = 4; }`）且 `nb <= TbB` ⇒ 栈数组 4 足够；
另在 `nb` 计算处补 `if (nb > 4) { nb = 4; }` 让上界对读者显然（恒不触发）。

**预期**：每批省 `(nb - 1) × 73`。c4 `k=64` 时 `as ≈ 256~512`、`pcap/2 = 2048`（DD2）⇒ `TbB = 4`
⇒ 每查询省 `≈ 55 cycle`（640 查询 ≈ 35k cycle/核）。

### 1.3 `[TOP-2]` 逐查询 96-lane 小排序取代「排整池」（`qn < 8 ∧ al64 >= 512`）

**位置**：① 格子级门槛 `qsWant / qsArm`（注释块 `[v2051 · TOP-2]`，`spOK` 那段旁边）；
② 查询循环里的 `else if (qsArm && nhx > 0 && nhx <= 96)` 分支；
③ `RadiusSortCalib` 多一个出参 `int32_t &ok96`（0 号腿 `nn=96` 的结论），**内部逻辑与返回值一字未改**。

**为什么**：排池价是按**格**付的，摊到每条 Ab = 池价/`qn`。c4 是 `≈192 lane / 25 查询`（摊得动），
c5 是 `≈1728 lane / 5.3 查询`（摊不动：实测 `≈2204 cycle/查询`，而"只排自己那 `<=96` 个命中"
`≈600 cycle/查询`，差 3.6×）。这条臂只在 `qn < 8 ∧ al64 >= 512` 打开，`c4` 结构上进不来。

**改法**：`qsArm` 为真时**不排池**（`spOK = false`），查询批内对每条查询：
`Muls(键 = -j)` → `Duplicate(键尾哨兵)` → `Cast(payload = j)` → `Duplicate(payload 尾 -1)` →
（`[nhx,pad8)` 最多 7 槽标量复填，本查询唯一一次 `V_S`）→ `Sort32(..., 3)` →
`MrgSort(validBit=7)` → `Gather(rw, ..., spPbase, nc8)`。
排序结构**完全复用自检的 0 号腿**（`nn=96` = 3 个定长 32-lane run + 一次 7-bit 收尾），
所以通行证是 `spCal && ok96` 双绿，任一不明就退回标量插入排序（**fail-closed**）。

**几个"为什么这样写"的硬理由**
- **`Sort32` 降序** ⇒ 键取 `-j`，等价于 j 升序；j 是精确整数 ⇒ `Cast(float→int32)` 位精确。
- **`pbase` 直接复用 `RadiusSortCalib` 标定过的值**（0 或 4）：我自己的 `MrgSort` 输出与排池那条路
  是同一种 `[score,payload]` 8 B 对，布局相同。
- **尾部 `[nc8, kk8)` 不用填**：批首 `Duplicate(u.row32, -1, nb*kk8)` 已把整批行铺成 `-1`。
- **`nhx > kk` 时**（K 比命中数小）排名 `[cnt, nc8)` 是真 j ⇒ 再补一次 `<= 7` 槽标量（第二个 `V_S`，
  只在 `k < nhx <= 96` 出现）。
- **`nhx > 96` ⇒ 标量插入排序兜底**（未改一行）。这条在稠密 fixture 上必然发生，是**有意的**保守：
  排池路径此时已被本臂关掉，无法回头再排池。

**预期**：c5 每查询 `≈2204 → ≈600 cycle`（池排序摊价 → 单条 96-lane 排序）。

---

## 2. 为什么不是已封方向（逐条对照 `AGENTS.md` §0.5 / §0.7 / §0.9）

| 已闭方向 | 本包与之的区别 |
|---|---|
| 造表向量化 / `CreateVecIndex` / `ArithProgression`（§0.5 ①） | 本包**一次都没碰造表**（`RadiusSortTabs` 未改）；`sramp/off8` 由父包的懒建块产出 |
| `blockDim` / 核数 / `AIV_ONLY`（§0.5 ②） | host 与 `tiling_key_*.h` **未改**，核数不变（`bn=40`） |
| `PipeBarrier<PIPE_ALL>` → flags、依赖深度、`VEC_CH`（§0.5 ③） | 本包**减的是 `V_S` 事件对的次数**（每行/每查询 → 每批），不是"换屏障原语"；`PIPE_ALL` 数量只增 0 个（TOP-2 的 2 处 `PIPE_ALL` 是 S→V 的必需品，且都带条件） |
| 写端攒批 / 预填 / `DataCopy` 变体（§0.5 ④） | 阶段 6 的 `DataCopyPad` 形态、批大小 `rowB`、`Cast(int64←int32)` 全部**未改**，只改批内那两次标量/向量交替的**等待粒度** |
| `GatherMask` tensor-count、per-query GM DMA of hits（§0.5 ⑤） | 未改；`GatherMask` 调用点与参数一字未动 |
| 块级 AABB / 一维 F2 桶 / 标量 qgrid（§0.5 ⑤） | 本包不碰空间索引、不改候选顺序 ⇒ 不碰 first-K 扫描序契约 |
| `NB` 放大到 4096（§0.7 ①） | 未改 `NB`；阶段 5 的 `as/laneB/TbB` 计算一字未动 |
| 排序族（`Sort32`/`MrgSort`）本身 | 未改任何排序原语，只改**调用的规模**（整池 → 96）与**调用次数** |
| 美颜/密度的 A/B（§0.0 第 4 条） | 本包**不做**"靠密度吃收益"的假设：`qsWant` 只看 `qn`/`al64` 两个形状量，`nhx` 大时主动退回 |

⇒ 一句话：**本包改的是"等待次数"这一个度量**（`V_S` 事件对），不是任何已被判负的形态；
两处 batching 是纯粹的"少等几次"，第三处是"该排的东西从 1728 lane 缩到 96 lane"。

---

## 3. 预登记判据（发炮前写死，事后不改）

1. **正确性（本地，`bn=40`）**：`build/v2051_csr/test_v2051.py` 全用例
   `A==B` 逐字节 + `ok=40/40`（退化用例 `0/40`）+ `nqsum == m` + `unwritten==0` + `viol==0`。
2. **机制真执行（探针）**：`spOK` 池路的 `Sort32` 次数 `>= 40`；TOP-2 入格次数 `>= 40`；
   TOP-2 逐查询排序次数 `>= 40`；稠密用例 `nhx>96` 兜底次数 `> 0`。
3. **判题（平台）预期**：c4/c5 的 CSR 段各 `>= 5%`（c4 阶段 6 + 阶段 5 两处 batching；
   c5 只有 TOP-2 8 条查询的池排序被 96-lane 排序取代）。
   **反证条件**：若 c4/c5 任一格 **变慢 > 1%**，或任一格出现 `WA` / `Runtime Error`，本包作废。
4. **不许靠密度吃收益**：`r=2.0` 的稠密 fixture 是判题机的**负结果区**（§0.0 第 4 条），
   本包只在 c4/c5 的稀疏档要求收益；稠密档只要求"不炸 + 逐字节相同"。

---

## 4. 已知取舍（诚实记录，不打算隐藏）

1. **`qsWant` 的交点没有实测**：`qn < 8 ∧ al64 >= 512` 是按"池价/`qn` vs 单条 96-lane 排序"的
   量级估算（`al·2/qn ≈ 700` 是粗估交点）取的**形状门**，没有做逐 `qn` 的扫描。
   在 `al64 ≈ 512 ∧ qn ≈ 7` 的角上，池排序可能仍然更便宜 ⇒ 那一档本包可能小亏（≤ 10%），
   但离判题形状（`qn ≈ 5.3 / al64 ≈ 1728`）很远。
2. **`nhx > 96` 的兜底是"更差"而不是"不变"**：本臂关掉排池后，池是**未排序**的，
   此时只能回标量插入排序 `nhx` 次（`nhx = 500` 时 ≈ 4000+ cycle/查询），比父包的池排序摊价
   （≈2204）**更慢**。判题数据是稀疏的（命中率 10~20%、`h ≈ 37 < k`，§0.0），`nhx <= 96` 覆盖它；
   但**这是一个真实的负向风险**，写在这里备案：若某格出现 `h ∈ (96, 200] ∧ qn < 8`，本包会亏。
3. **DD==3 的 `rowB` 常常是 1**：`pcap/2 = 1536`、`kk8 = 1024` ⇒ `rowB = 1` ⇒ TOP-1a 在那档
   结构上零收益（不是回归，是不存在批）。
4. **`a.bn != 40` 直接 `return false`**：与父包同。所以本包的所有新臂在 `bn=1` 的五道常设门禁里
   **一次都不跑**，那边的"全绿"对本包的新机制零信息（AGENTS §0.5 ⑳）—— 必须另跑 `bn=40`。

---

## 5. 本地验证（`build/v2051_csr/test_v2051.py`，判题拓扑 `bn=40`）

> 为什么必须另开一道：`_suite_vec` / `_suite_cells` / `_suite_seg` 全跑 `bn=1`，而 `RadiusGlobalCSR`
> 第一行就是 `if (a.seg || a.bn != 40) return false;` ⇒ 新臂一次都不跑，"全绿"只等于"旧路自比旧路"。
> 本脚本 = 40 个真 `std::thread` + 线程私有 shim（40 份假 UB），A 列（出厂标量链）对 B 列逐字节比。

**结果：`RESULT: PASS`（24/24 用例）**

```
  qs-d3-f16-k32    n=61440 m=6144 d=3 k=32  r=0.10 f16=1 ign=0 same=0  A==B: True ok=40/40 nqsum=6144/6144 unw=0/0 sort32=4280 mrgsort=9263 viol=0 PASS
  qs-d3-f16-n61k   n=61440 m=4096 d=3 k=64  r=0.10 f16=1 ign=0 same=0  A==B: True ok=40/40 nqsum=4096/4096 unw=0/0 sort32=3893 mrgsort=5869 viol=0 PASS
  qs-d3-f32-n61k   n=61440 m=4096 d=3 k=64  r=0.10 f16=0 ign=0 same=0  A==B: True ok=40/40 nqsum=4096/4096 unw=0/0 sort32=3790 mrgsort=5997 viol=0 PASS
  qs-d3-f16-r02    n=61440 m=4096 d=3 k=64  r=0.20 f16=1 ign=0 same=0  A==B: True ok=40/40 nqsum=4096/4096 unw=0/0 sort32=337  mrgsort=2338 viol=0 PASS
  qs-d2-n24k       n=24000 m=3072 d=2 k=64  r=0.10 f16=0 ign=0 same=0  A==B: True ok=40/40 nqsum=3072/3072 unw=0/0 sort32=286  mrgsort=1710 viol=0 PASS
  sp-c4-r006-d2    n=20000 m=2048 d=2 k=64  r=0.06 f16=0 ign=0 same=0  A==B: True ok=40/40 nqsum=2048/2048 unw=0/0 sort32=735  mrgsort=2395 viol=0 PASS
  k32-full-d2      n=8192  m=2048 d=2 k=32  r=0.30 f16=0 ign=0 same=0  A==B: True ok=40/40 nqsum=2048/2048 unw=0/0 sort32=21   mrgsort=182  viol=0 PASS
  k1024-d3-f16     n=16384 m=4096 d=3 k=1024 r=0.10 f16=1 ign=0 same=0 A==B: True ok=40/40 nqsum=4096/4096 unw=0/0 sort32=2443 mrgsort=5082 viol=0 PASS
  r0-allminus      n=4096  m=1024 d=2 k=64  r=0.00 f16=0 ign=0 same=0  A==B: True ok=0/40  nqsum=1024/1024 unw=0/0                  viol=0 PASS
  degenerate-bigr  n=4096  m=1024 d=2 k=64  r=8.00 f16=0 ign=0 same=0  A==B: True ok=0/40  nqsum=1024/1024 unw=0/0                  viol=0 PASS
  k2048-d3-degrade n=16384 m=4096 d=3 k=2048 r=0.10 f16=1 ign=0 same=0 A==B: True ok=0/40  nqsum=4096/4096 unw=0/0                  viol=0 PASS
  ...（24 条全 PASS，逐条读数在 build\v2051_csr\_run_v2051.log）
  排池分支执行证据：19/24 个用例里有格子真进排池路
  新臂执行证据：TOP-1b(spOK 池路 Sort32)=735 次 | TOP-2(逐查询 96-lane)=3584 次/入格 925 | TOP-2 兜底(nhx>96)=3550 次
RESULT: PASS   (24 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)
```

**24 条用例覆盖矩阵**

| 组 | 覆盖 |
|---|---|
| TOP-1b（`spOK` 池路 + 批内多行） | `sp-c4-r006-d2` / `-ign` / `r08` / `r10-ign` / `pool768` / `pool1024`（D=2）、`pool1024-d3-f16`（D=3+fp16）；`al64 = 192…1472` 全覆盖 |
| TOP-2（`qn < 8 ∧ al64 >= 512`） | `qs-d3-f16-n61k` / `qs-d3-f32-n61k` / `qs-d3-f16-k32` / `-k128` / `qs-d2-n24k`；`al64 ≈ 576…1664`，`qn = 4.1 / 6.1 / 7.7` |
| TOP-2 兜底（`nhx > 96`） | `qs-d3-f16-r02`（`r=0.20`，命中率 ≈ 35% ⇒ 每查询 `nhx ≈ 500`） |
| `ignSame` 0/1 | `ign=0` 11 条；`ign=1 + same=1` 5 条（含 `qs-d2-ign`：`ignSame` 把 `qsWant` 关掉 ⇒ 回到 `spOK` 池路） |
| `k` | 32 / 64 / 128 / 512 / 1024 / 2048(退化) |
| 密度 | `r = 0.002 / 0.06 / 0.08 / 0.10 / 0.14 / 0.18 / 0.20 / 0.30 / 0.40 / 0.5…8.0(退化)` |
| 退化回退 | `r=0`、`gn<=2`、`k` 越界、`al64 > nmax`（`overfull-al2k-d3`）、`nhx==0`（`nhx0-d2-tinyr`） |

**三条机制各自真的跑了（AGENTS §0.5 ⑳ 的要求）**

| 机制 | 证据 | 断言 |
|---|---|---|
| TOP-1b `spOK` 池路 | `Sort32 = 735` 次（`sp-c4-r006-d2`） | `>= 40` ✔ |
| TOP-2 入格 | 925 个格子（每核 25 格） | `>= 40` ✔ |
| TOP-2 逐查询 96-lane 排序 | 3584 次 | `>= 40` ✔ |
| TOP-2 `nhx > 96` 兜底 | 3550 次（`qs-d3-f16-r02`） | `> 0` ✔ |

（探针 id：`1/2` = 本格未/已进 `spOK` 池路（值 = `used/64`）、`3` = 阶段 6 的批行数、`4` = `qsArm` 格退回标量插入排序
（值 = `nhx`）、`6` = 入 `qsArm` 格（值 = `used`）、`7` = 逐查询 96-lane 排序真执行（值 = `nhx`）。）

**两道仓内门禁**

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2051-csr-top12
  [WARN] v2051-csr-top12  (0 err / 0 warn)   RESULT: PASS
python -X utf8 -B build/hostwin/host_syntax_check.py ops/radius/v2051-csr-top12
  [A 默认态] PASS   HOST SYNTAX PASS（桩不等于真头文件）
```

（`_prefire_check` 报 `无 --parent，只体检` 是**预期**：父包 `v2045-csr-v4` 在冻结区，体检口径即"本包自身零 error / 零 warn"。）

---

## 6. 一句话结论

`v2051-csr-top12` 在 `RadiusGlobalCSR` 内做了三处"只减等待次数 / 只缩排序长度"的结构性改动，
**零额外 UB（DD2 峰值 188928 B 与父包逐字节相同、DD3 171520 B）、四个上传文件 375635 B、CRLF 全 0、`workspace = 0`、
未动 host / tiling / tiling_key**；`bn=40` 判题拓扑下 24 条用例（D=2/3 × fp32/fp16 × 稀疏/中/稠密 ×
`ignSame` 0/1 × `k=32…1024` × `qn<8` 与 `qn>=8`）**逐字节等于出厂标量链**，且三条新臂各自有执行计数证明真跑。
未发炮：均分增益未测，预登记判据见 §3。
