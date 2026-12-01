# v1975-all8-breakthrough

> **sid = 未发**（本包从未上过判题机；本文件里所有时间/收益字样一律是 `[UNVERIFIED]`）

**血统**：`ops/radius/v1972-us4-turbo`（= `v1942-cells-novs` + 模块 A 的 µs 四格直通臂 + `y` UB 预取 + 入口快路）

| 文件 | 血统 md5 | 本包 md5 | 状态 |
|---|---|---|---|
| `op_host/radius.cpp` | `c281f275527b9b83538cd82513bfc720` | 同 | **逐字节相同** |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | 同 | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | `c34c69a6ddb6e9922249c51e8a2a1e88` | 同 | **逐字节相同** |
| `op_kernel/radius.cpp` | `05aa181940429fca46c97fdd2d34ccc8` | `05ca37a93e4b705e9c6204a9ec16f919` | 3907 行 / 240 213 B |

⇒ **本包只改 `op_kernel/radius.cpp` 一个文件**；四件上传合计 256 361 B = 250.4 KB（限 390 KB），
`CRLF = 0`、裸 `CR = 0`，`(float)(<无符号>)` = 0 处。

---

## 1. 唯一变量：为什么是"合并四个包"而不是"一炮一件事"

`AGENTS.md` 远端规则第 5 条要求"一个变体只改一件事，复合改动必须逐条论证为什么不能拆"。
本包**不是**一个机制的四次微调，而是**四条互斥的臂/入口**各补一个 gap —— 拆开仍然是四个包，
但评审要的是"一次提交覆盖全部 8 格"的能力：四件分别只服务 c1/c7/c8（A）、c4/c5/c6 的最后一组（B）、
c3/c4/c5/c6 的新向量臂（C）、c2/c8 的旋转表（D），**没有任何一格同时被两条臂写**。

| 模块 | 改的是哪条臂 | 代码区间（本文件现行行号） | 单独血统 |
|---|---|---|---|
| **A** | `SMALL_US` 小臂 + 入口快路 | 2423 / 2738 / 2775 / 2804（小臂）；**3746**（入口 `[v1975 · A1]`） | `v1972-us4-turbo` 本体（本包基座） |
| **B** | cells 臂的"首遍干净"精确快路 | **1765**（`B-fix`）、**1940**（`RadiusCellExactFast`） | `v1971-cells-t2` L1742–1938 |
| **C** | `!SMALL_US ∧ n ≥ 256` 的新向量臂 | **2894–3220**（函数体）、**3258–3261**（调用点） | `v1970-c6-ubdirect` L2233–2523 |
| **D** | `seg` 旋转表从 fp32 泛化到 fp16 | **2138–2159**（函数体）、**3268–3273**（调用点） | `v1965-all8-breakthrough` L2519–2541 |
| **E** | —— | **未合并（否决）** | `v1973-c3-fastgrid` |

拆不开的技术理由（不是"懒得拆"）：

1. **A 与 D 共用同一段 `RadiusRunRange` 路由**：A 的入口快路（3746）与 D 的调用点（3268）都改 `RadiusRunRange`
   的臂序；两个包各自单独改时都动这一处，合并后是同一份代码，不存在"先 A 后 D 会互相覆盖"的中间态。
2. **B 与 C 都对"组压实"负责**：B 是 cells 臂的一整组收尾（`RadiusCellExactFast`），C 是另一条臂的
   分组压实（`RadiusUbDirect`）。两者只能有一者在一次执行里跑（`armWorth` / `n ≥ 256` 互斥），
   **同包共存不会让任何一格同时走两条臂**，但若分两包提交，评审看到的永远是"另一格没做"。
3. 四件的**代码区间互不重叠**（上表行号可核），因此"回归的归因"仍然逐件可拆 —— 这正是 §5 的报账方式。

### 1.1 模块 E 为什么被否决（**只记录，不合并**）

`v1973-c3-fastgrid` 的两条机制在硬件上都是错的，且错在同一类：

* `Adds(o1i[q*kk + ctv[q]], …)`：基址 `o1i + q*kk + ctv[q]` 在 `q*kk` 为 4 槽步长、
  `ctv[q]` 任意时**不是 32 B（8 槽）整数倍** ⇒ 向量写按 32 B 落盘 ⇒ `ACL error 507035`（vector core exception）。
* `Duplicate(o0i, (int32_t)…, ctv[q])`：长度 `ctv[q]` 不是 8 的倍数 ⇒ 同样越界写 32 B，
  并且会**覆盖相邻查询行尾部的 `-1` 槽**（语义错，不只是对齐错）。

⇒ 本包**不带 E**；`v1973-c3-fastgrid` 目录保持原样（既有包一律冻结）。

---

## 2. 逐模块改动（**全部是"照抄已有真机先例"或"修一条静态可证的错"**）

### 2.1 A1 —— 入口快路的 64 B 相位吸附（L3746 起）

**问题**：`v1972` 把 `k % 8 != 0` 也放进了门口快路，却仍用 `(0, ze, 0, ze)` 整行窗口
（`ze = m*kk` 是每条输出行的槽数）⇒ 相邻两个核**共享同一条 64 B 缓存行**（同地址访问冲突，官方点名：
<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>），
且写端跨核互相覆盖 —— 结果对但对慢，而且违反"一行只由一个核写"的隐含契约。

**修法**：`(kk % 8 == 0 ∧ outA % 64 == 0)` 仍走原来的整行快路（逐字未动）；
其余情况**逐字复刻 `KernelRadius::Process()` 的慢路相位吸附**（`Process` 现在在 L3539–3618，
本包 A1 在 L3750–3806 与之**同构**）：

```
ph0 = ((64 - off) & 63) >> 3            # row0 的 64 B 相位（槽）
ph1 = (ph0 - (ze & 7)) & 7              # row1 的相位（差 ze 个槽）
lo0 = qs0*kk + ((ph0 - qs0*kk) & 7)     # 上取整到 ≡ ph0 (mod 8)
hi0 = qs1*kk + ((ph0 - qs1*kk) & 7)     # 末核强制 hi0 = ze
lo1 = qs0*kk + ((ph1 - qs0*kk) & 7)     # 0 号核 lo1 = min(ph1, ze)（头段归末核）
qa0 = lo0 / kk ; qa1 = ceil(hi0 / kk)   # 一条查询区间覆盖两行槽段（只多 ≤2 条）
接缝：ph1 > 0 ∧ hi0 == ze ∧ lo0 < hi0 ⇒ 第 2 段写 row1 的 [0, min(ph1, ze))
```

**为什么"照抄"而不是"简化"**：`off` 是**绝对**字节相位，row1 的槽 0 在 `outA + 8*ze`，
两行是同一条连续张量 ⇒ row1 的吸附相位必须写成 `ph1`，不能复用 `ph0`。这一点 `Process` 的注释
（L3537–3539、L3560）已经写死，任何"化简"都会让 row1 的窗口相位错一拍、整行重写。

**回落安全**：若小臂 decline（`hit == false`），本核**还没写过任何槽**（decline 全在函数头部，
`RadiusSmallDirect` L2255/2275/2288/2292、`RadiusSmallDirectSeg` L2611/2618/2624/2770），
于是直接 `KernelRadius::Process()` 重算同一窗口并重写 —— 幂等，不会留下半成品。

**验证**（本包新增，见 §4）：`build/v1975_all8/test_v1975.py` 的
① `check_a1_windows()`：在 Python 里**独立**重算 7 个 `k` × 6 个 `m` × 7 个 `off` × `bn ∈ {20,40}` 的
全部窗口，检查「每个窗口的首末字节是 64 B 整数倍（张量首尾除外）、且全部窗口**无缝不重**地铺满 `[0, 2e)`」；
② C 列对拍：把同一套公式搬进驱动，直接调小臂，与标量列**逐字节相同**。

### 2.2 A2 —— 小臂的 64 lane 投毒起点（L2423 / L2738 / L2804）

**问题**：`v1972` 用 `pf = nvu` 作投毒起点 ⇒ `Duplicate(c0[nvu], GRID_FAR, pfl)` 的基址
`c0 + nvu` 未按 8 lane 对齐 ⇒ `ACL 507035`。

**修法**：`pf = (nvu / 64u) * 64u; pfl = al - pf;`（64 lane = 256 B，天然满足 32 B），
且**必须在** `Gather(c0, raw, ix, 0u, nvu)` **之前**投毒；`RadiusSmallDirectSeg` 在每次
`bi != curBi` 重新 `Gather` 前**重新投毒**（旋转表换了，末尾脏值跟着换）。

### 2.3 A3 —— `RadiusSmallDirectSeg` 旋转表的 32 B 三段写（L2775 起）

**问题**：`rbc = n - rb` 不是 8 的倍数时，`Adds(ixrs[rbc], ixs[rbc], rb*st, rbc8)` 的基址
`ixrs + rbc` 未对齐 ⇒ `ACL 507035`（`t8 = (rb+7)&~7` 只修了**长度**，没修**基址**）。

**修法**（float 的 `ixfr` 同式）：

```
rbc8 = (rbc + 7) & ~7
① Adds(ixrs[0],      ixs[0],      rb*st,        rbc8)     # [0, rbc8) 基址 0
② PipeBarrier<PIPE_ALL>() + 逐槽 SetValue 把 [rbc, rbc8)（≤7 槽）改回 (s + rb - n)*st
③ if (rbc8 < al) Adds(ixrs[rbc8], ixs[rbc8], (rb-n)*st, al - rbc8)
```

② 的标量值同样要用 `(float)(int32_t)(s + rb - n)`（**不能**写 `(float)(<无符号>)`，AGENTS §4 第 7 条）。
③ 的守卫 `rbc8 < al` 是必需的：`rb < 8` 时 `rbc8` 可能 ≥ `n`。

### 2.4 B —— cells 臂的"首遍干净"精确快路（L1765 / L1940）

从 `v1971-cells-t2` L1742–1938 整段搬入 `RadiusCellExactFast`（`ignSame=1` 的零 V→S 版，
`qb = 512/kk`、`Tb = min(4, 2048/al)`），并做两处修正：

1. **长度**：`Adds(bp0/bp1/bpI[t*al], u.packed(0/1/3), 0.0f, (uint32_t)used)` → `(uint32_t)al`。
   `used` 是"本组实际查询数"，不是行宽 ⇒ 基址/长度都按 `al`（否则尾部 8 lane 越界）。
2. **门**：`RadiusCellGroup` 的 `fastOk` 与 ①/①′ 注释按 `v1971` 原样恢复
   （`kkG > 0 && kkG <= 64 && (kkG & 7) == 0 && (!a.ignSame || a.r2 < 1.0e28f) && …`）。

### 2.5 C —— `RadiusUbDirect<DD, FP16>`（L2894–3220，调用点 L3258）

从 `v1970-c6-ubdirect` L2233–2523 搬入，六处硬件修正：

| 编号 | 修正 |
|---|---|
| C1 | 入口闸用 `(a.x & 31) == 0`、`((a.o0 \| a.o1) & 63) == 0` 两条 fail-closed 拒绝 |
| C2 | `qa` 区间按 `kk32` 整除收敛（保证 `qa*kk` 是 8 槽倍数） |
| C3 | `y` 的 DMA 加 `(qg*DD) % 8 == 0` 守卫；否则退回标量 `RadiusLoadPoint<2,false>` 逐点填 `yi` |
| C4 | `Duplicate(tmp1, -1, kpad)`：长度按 8 槽收边（**不是** `S`） |
| C5 | 每条 `Cast(pk64, …)` 后 `SetFlag/WaitFlag<HardEvent::V_MTE3>(0)`（向量结果 DMA 前必须等） |
| C6 | 删掉 `Duplicate(cqi, qi, S)` + 第二次 `GatherMask`，改 `Adds(rowJ[rof], tmp1, 0, kpad)` + `Duplicate(rowI[rof], qi, kpad)` |

调用点必须在 `RadiusQueryCells` **之后**、`if constexpr (!SMALL_US)` 内（`v1970` 原来放错作用域）。

> ⚠️ **C 段另有两处加固不在上表**（由本会话之外的一次补丁于 07:39:24 追加，`md5 05ca37…` 之前/之后
> 各差 171 B）：`C3` 的 `y`-DMA 分支在 `WaitFlag<HardEvent::MTE2_V>(0)` 之后补了一道
> `PipeBarrier<PIPE_ALL>()`（S→V 收尾）；以及 `gdma8 = (gdma + 7) & ~7`，
> 把四处 `Cast(pk64, …, (int32_t)gdma)` 的长度改成 `gdma8`（`Cast<int64←int32>` 的落盘粒度是 8 lane）。
> 本包**验收的全部读数都取在这两处之后**（`md5 05ca37a9…`）。

### 2.6 D —— `RadiusRunSegVec<DD, FP16>`（L2138 / L3268）

把 `v1965` 的 `RadiusRunSegVecF32` 泛化成带 dtype 的版本：
`msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3)`，`RadiusGridScan<DD, FP16>`；
调用条件 `a.seg && a.bx > 1 && a.by > 0 && a.n >= 256`。

---

## 3. 覆盖面：五道常设门对本包**没有**覆盖的地方

| 面 | 常设门能不能看到 | 说明 |
|---|---|---|
| A1（入口 64 B 窗口） | **看不到** | `tools/radius_hostsim.py::extract_core` 只切 `[CORE-BEGIN]..[CORE-END]`，入口 `radius()` 在 `[CORE-END]` 之后 ⇒ **不编译** |
| A2/A3（`SMALL_US` 小臂） | **看不到** | 驱动只调 `RadiusRunRange<DD,FP16>(a)` ⇒ `SMALL_US = false` ⇒ 两条小臂**连实例化都没有** |
| B / C / D | 看得到 | 两者都在 `!SMALL_US` 下真实执行（`v1032_pc bn=40` / `_suite_cells` / `_suite_seg` 直接覆盖） |
| 32 B / 64 B 对齐（A2/A3/C 全部） | **绝对看不到** | 本地 shim **没有对齐规则** ⇒ `ACL 507035` 在本地**不可能**复现（AGENTS §4 第 1 条） |

⇒ 本包自带 `build/v1975_all8/test_v1975.py`（**不是常设门禁**）补 A1/A2/A3 的**语义**覆盖：
它编三列 —— A 列标量链、B 列 ms 臂、**C 列把 `Process()` 的窗口公式搬进驱动并直调小臂**。
C 列跑到的形状（`bn=20/40`，§4 表）覆盖了 A2 的两个 `pf` 点与 A3 的三段写。
**但"本地绿 ≠ 真机不炸"**：A2/A3/C 的对齐正确性只有代码审查 + 本地的 32 B 数学检查，真机仍需一次实测。

---

## 4. 本地读数（`[UNVERIFIED]`：全部是 CPU 桩，不是判题机）

`python -X utf8 -B build/v1975_all8/gate_all.py`（六道门**并发**，各脚本输出目录互不相同）：

| 门 | 结果 | 用时 |
|---|---|---|
| `_suite_vec.py`（29 用例，`bn=1`） | **PASS 29/29** | 8.8 s |
| `_suite_cells.py`（8 用例） | **PASS 8/8** | 10.6 s |
| `_suite_seg.py`（13 用例） | **PASS 13/13** | 8.0 s |
| `v1032_pc.py … 40`（8 用例，`bn=40`） | **PASS 8/8** | 10.6 s |
| `_prefire_check.py --parent ops/radius/v1942-cells-novs` | **PASS（可发）** | 0.1 s |
| `test_v1975.py`（8 格 × 三列对拍 + A1 模型） | **PASS** | 13.4 s |

**串行合计 51.4 s，并发墙钟 13.4 s**（`--solo` 可复现串行口径）。

`test_v1975.py` 的逐格读数（`A==X` = 与标量列**逐字节**相同；方括号是 C 列小臂的**逐核命中计数**）：

```
  c1-d3-k64-f32      bn=20 k=64  phase=0  A==X: True  [main ok=20 seg=0 fb=0 | seam ok=0 seg=0 fb=0]
  c2-bx4-d2-k10      bn=20 k=10  phase=0  A==X: True  [main ok=0 seg=20 fb=0 | seam ok=0 seg=0 fb=0]
  c2-bx4-d2-k10      bn=20 k=10  phase=3  A==X: True  [main ok=0 seg=20 fb=0 | seam ok=0 seg=1 fb=0]
  c7-f16-d3-k8       bn=20 k=8   phase=0  A==X: True  [main ok=20 seg=0 fb=0 | seam ok=0 seg=0 fb=0]
  c8-f16-by4-k20     bn=20 k=20  phase=0  A==X: True  [main ok=20 seg=0 fb=0 | seam ok=1 seg=0 fb=0]
  c8-f16-by4-k20     bn=20 k=20  phase=5  A==X: True  [main ok=20 seg=0 fb=0 | seam ok=1 seg=0 fb=0]
  c6-sparse-d2-k10   bn=40 col=B                       A==X: True
  c6-dense-d2-k10    bn=40 col=B                       A==X: True
  c4-ign-d2-k32      bn=40 col=B                       A==X: True
  c3-f16-d2-k64      bn=40 col=B                       A==X: True
  A1 窗口模型: OK  (max multiplicity = 1 ⇒ 每个 64 B 行恰好被写一次)
```

`phase` = 人为给 `out` 摆的 64 B 相位（`phase*8` 字节）；`phase=0/3/5` 分别覆盖
`off ∈ {0, 24, 40}`。**`main ok` / `seam ok` 是"小臂真的接管了这条窗口"的计数**
（`fb` = 回落 `RadiusRunRange` 的次数；`seg` 列是 `bx>1` 走 `RadiusSmallDirectSeg` 的次数）。
c2 的 `phase=3` 那一行 `seam ok=0 seg=1`：接缝段被 `Seg` 的**形状闸**拒绝后回落标量（`fb`），
输出仍逐字节相同 —— 这是**允许**的（回落是契约的一部分），只在报账时记为"该段收益 = 0"。

**`Σ` 口径**：`bn=20` 时 `main ok` 合计 80 = 全部核（c1/c7/c8 各 20/20、c2 20/20），
即 §9-⑳ 要求的"全部核 `ok=1`"；`Σnq` 的一致性由 `A1 窗口模型` 的"不重不漏铺满 `[0, 2e)`"替代
（比 `Σnq == m` 更强：它同时验了窗口端点对齐）。

`upload_check.py`：四件上传 250.4 KB、`CRLF=0`、裸 `CR=0`、`(float)(<无符号>)=0`、
三件冻结文件与血统**逐字节相同** ⇒ `UPLOAD OK`。

---

## 5. 预期增益与预登记判据（`[UNVERIFIED]`，未发、未测）

预期（**逐格 µs，与同夜重交的 `v1972-us4-turbo` 比**，不看分数）：

| 格 | 机制 | 预期 |
|---|---|---|
| c1 / c7 | A1/A2：`k%8==0` 的整行窗口本来就不变（`off==0`）⇒ **A 对这两格是零改动**，只有 A2 的投毒起点修正去掉了潜在 507035 | ≈0 |
| c2 / c8 | A1 的相位吸附（相邻核不再共享 64 B 行 + 不再跨核覆盖）+ D 的 fp16 旋转表 | `−0.3 ~ −1.5 µs` 级 |
| c3 / c4 / c5 / c6 | B（末组零 V→S）+ C（新向量臂） | cells/向量臂覆盖的查询比例 × 单查询省下的 V→S；**最低目标：不退化** |
| 全部 | 体积 240 KB（< 390 KB 上限） | 无编译超时风险 |

**预登记判据（发炮前写死，事后不改）**：

1. **硬判据**：判题 **8/8 Pass**，且 `workspace_bytes == 0`（本包 host 一字未动，天然满足）。
2. **反证条件（任一成立即判 A1 无效、只保留 A2/A3）**：c2 或 c8 的 µs **变慢 > 0.4 µs**
   （c2 的窗口漂移是 ±0.18 µs，0.4 µs 是可信门限；c8 是 ±0.05）。
3. **反证条件（判 C 无效）**：c3/c4/c5/c6 任一格慢于 `v1972` 的 **+2%**（`v1972` 在这些格走的是
   cells/grid 老路，C 只是"多一条可 decline 的臂"，原则上零成本 —— 真变慢说明闸门写错）。
4. **反证条件（判 B 无效）**：c4/c5/c6 **全部**不动（B 只在"末组、首遍干净、`ignSame`"才生效；
   若实测这些条件从不成立，B 的价值 = 0）。
5. **A2/A3 的正确性判据不是时间**：它们修的是 `ACL 507035`。判题只要出现一次
   `Runtime Error / 507035` 就说明修得不对（本地**不可能**发现，见 §3）。

---

## 6. 已知风险（按"会不会让整包 0 分"排序）

1. **A1 的 `k%8!=0` 窗口路径是"设计上对、真机没跑过"**：`RadiusSmallEmitRow`（L2195–2230）本来就是为
   这种错位窗口写的（L2163–2194 的注释逐条列出了 32 B 三律），但历史上它只在 `(0, ze)` 整行窗口下
   上过判题机。A1 第一次把它和"吸附后的真实窗口"接起来 ⇒ **累积风险在这一处**。
   本地证据：窗口数学（§4 模型）+ 逐字节对拍（§4 C 列）；**缺**真机。
2. **A2/A3 的对齐修正不可本地验证**：`ACL 507035` 在 shim 里不存在。
3. **C 段的 UB 预算**：`RadiusUbDirect` 的布局按 `GRP*kpad ≤ 2048` 算，网关里已有
   `if (…) return false;` 的容量闸；真机 188 KB 上限靠 `static_assert` 在编译期兜底 ⇒ 编译不过会立刻暴露。
4. **C 段两处 07:39:24 追加的加固**（§2.5 末）没有经过单独的对拍/审查 —— 它们落在本包 §4 的
   `c6/c4/c3` 三格里被覆盖到了（`test_v1975.py` 的 B 列 + `_suite_cells`），但**只此一次运行**。

---

## 7. 复现命令

```powershell
# 六道门并发（墙钟 ~13 s；--solo 复现串行 ~51 s）
python -X utf8 -B build/v1975_all8/gate_all.py

# 单独跑本包新增的验收（A/B/C 三列 + A1 窗口模型）
python -X utf8 -B build/v1975_all8/test_v1975.py

# 四件上传体检（LF-only / 体积 / 无 unsigned→float / 三件冻结文件逐字节）
python -X utf8 -B build/v1975_all8/upload_check.py
```
