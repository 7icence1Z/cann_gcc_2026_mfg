# us4cells — 第 0 步判死报告（`v2336-us4-cells` **未建**）

> **委托**：在 µs 四格（c1/c2/c7/c8）里，让 cells 臂先于 `RadiusSmallDirect` 试一次；
> 第 0 步先回答 6 个结构问题，任何一条为「不行」就停、写报告、**不许硬改**。
> **结论：第 0 步 Q1 判死（结构性，不是实测）。包没建，`ops/` 一个字节没动，没发炮。**
> **sid：未发**。耗时 ~27 min（19:41→20:08），符合「Step 0 判死 30 min 内回报」。
> **本报告里没有一条 NPU 读数**：本机无 NPU（AGENTS §仪器现状）。凡是数字都带 `[GIVEN]` / `[PARSED]` / `[MODEL]` 标签。

---

## 0. 一句话

`RadiusQueryCells` 的第一行硬闸是 **`if (a.m < 512 …) return false;`（L2181）**，c1 的 `m = 75` 在**任何计算发生之前**就被它打回；
即使把这道闸拆了，c1 也是 cells 臂的**反形状**：`nc = 80 > m = 75` ⇒ 每个格平均只有 **0.94 条查询**，
而每建一个格要**全量扫一遍 `n = 2048` 个点** ⇒ 非空格 **48.86 个** vs `RadiusSmallDirect` 的 **37.5 趟**（1.29×），
再加上每核一次、按 ms 尺寸设计的固定 setup（**≥ 5232 条串行标量**，其中 1024 条是 `stridePairs` 填表）
——它已经**超过 c1 整个机身预算**（943~1488 cycle）。
所以这不是「cells 在 µs 上没用」的实测结论，而是「**cells 臂按现在的写法在 c1 这个形状上结构上进不去、进去了也更慢**」。

---

## 1. 血统与基线

| 项 | 值 |
|---|---|
| 血统基线 | `ops/radius/v2335-us4-fma/`（38.83 分，8/8 Pass，`precision_ratio` 全 1；= `v2323-v2202-best` 38.19 的直系） |
| 委托要求复制自 | `v2335-us4-fma`（继承其 FMA 改动） |
| 目标包 | `ops/radius/v2336-us4-cells/` —— **未创建** |

**md5（本次现场重算，2026-12-03）**

| 文件 | 字节 | md5 | CR |
|---|---|---|---|
| `NOTES.md` | 21 187 | `470755d8fee896fd2c52293c52ef09d2` | 0 |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` | 0 |
| `op_kernel/radius.cpp` | 340 492 | `6c4387b2b496c7750af718932ce9b9d9` | 0 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 0 |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | 0 |

4 个上传文件全部 < 390 000 B、CR = 0、无 BOM；`currentWorkspace[0] = 0`（host L265）。

---

## 2. 前置事实 R：c1 根本走不到 `RadiusRunRange`（这一条比 6 问更早决定生死）

任务书的 (a)(b) 都指向 `RadiusRunRange` L3496-3504。但对 c1 来说**那一整段是死代码**：

1. c1 的 `wide_axis = (n ≥ 8192) || (m·k ≥ 65536)` = `(2048≥8192)||(2400≥65536)` = **false** ⇒ `SMALL_US = 1`（host L64-65）。
2. kernel 入口 `radius()`（**L5891**）在 `#ifdef RADIUS_HAVE_VEC` 下有 `if constexpr (SMALL_US) {`（**L5955**），µs 四格**进这一支**。
3. `fastOK`（**L5985-5991**）对 c1 全真：`bx=1 ≥1`、`spin=0`、`m=75≤1048575`、`n=2048∈[64,2048]`、`k=32∈(0,64]`、`D=3`、`r>0`、`r2` 有限、`out` 64 B 对齐、`x` 32 B 对齐。
4. `q0/q1` 用 32 位除法算（L6010-6011），`nq = q1-q0 = 3~4 > 0`（L6033），`kAli = (32&7)!=0 = false` ⇒ `okEnt` 保持 true（L6012-6032），
   `nq ≤ 16 ∧ nq·k = 128 ≤ 1024` ⇒ L6040 放行。
5. L6061 **直接调 `RadiusSmallDirect<3,true>(fa, q0, q1, 0, ze, 0, ze, true)`**；c1 满足它的全部前置（`!a.seg`、`n∈[64,2048]`、`kk=32≤64`、`m<16777215`），它**返回 true**。
6. **L6067-6072 `if (hit) { … return; }`** ⇒ `KernelRadius` 都不构造（L6085 之后是厚路径），`Process()` / `RadiusRunRange` **一次都不进**。

⇒ 任务书 (b) 若只改 `RadiusRunRange`，对 c1 是**纯死代码**；要真生效必须**再改一处**（L6060 之前插 cells 尝试）。
这本身就把「唯一变量 = 一处路由」的假设打破了（见 §5），也是我在 Q1 之外**独立**判死的第二条理由。

---

## 3. 第 0 步 6 问 6 答（Q1 已判死；Q2-Q6 为存档而答）

### Q1 — cells 臂在 c1 的 shape 下**能不能被调用**？→ **不能（决定性）**

`RadiusQueryCells` 第 2180-2183 行，逐字：

```cpp
const int64_t slots=a.m*a.k;
if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||
    !(a.r>0.0f) || !(a.r2<=3.402823466e38f) || (reinterpret_cast<uint64_t>(a.o0)&63u) ||
    a0!=0 || a1!=0 || b0<slots || b1<slots) { return false; }
```

c1 逐条求值（`[MODEL]`，探针 §附 A/B 实跑）：

| 子句 | c1 值 | 结果 |
|---|---|---|
| `a.m < 512` | **75** | **TRUE ⇒ 立即 return false** |
| `a.m > 65536` | 75 | false |
| `a.n < 1024` | 2048 | false |
| `a.n > 0x1000000` | 2048 | false |
| `a.k <= 0` | 32 | false |
| `(a.k & 7) != 0` | 32&7=0 | false |
| `!(a.r > 0)` | 2.08 | false |
| `!(a.r2 <= FLT_MAX)` | 4.33 | false |
| `(o0 & 63) != 0` | 入口闸已要求 64 B 对齐 | false |
| `a0 != 0` / `a1 != 0` | 两簇调用都传 0 | false |
| `b0 < slots` / `b1 < slots` | 两簇都传 ≥ `m·k` | false |

⇒ **`a.m<512` 一条就够**。这不是「cells 慢」，是「cells 在这个形状上**一行都不执行**」。
**Q1 = 不行 ⇒ 按委托纪律，停。**

### Q2 — 若拆掉那道闸，cells 的分区假设与 µs 的 `blockDim=19` 兼容吗？→ **兼容（但无用）**

- cells 内部**不读 `GetBlockIdx`**（探针在 L2177-2252 内计数 = 0 次），分区靠
  `int64_t ticket = (int64_t)cell * a.m / nc;`（**L2239**）+ `if (ticket<qs0 || ticket>=qs1) continue;`（L2240）。
- `qs0/qs1` 由调用方给出，cells 只认区间；`nc` 只由 `n` 决定（**L2184**：`n>32768 ? 40 : 80`）。
⇒ `blockDim=19`（host L222-247：`cap=min(20,38)=20`、`nq0=ceil(75/20)=4`、`bstar=ceil(75/4)=19`）**不会让 cells 崩**，
每核拿到 `floor(75k/19)..floor(75(k+1)/19)` 的 ticket 区间，80 个格按 ticket 摊到 19 核（每核 4~5 格）。
**结论：兼容，但每个格平均 0.94 条查询 ⇒ 兼容性救不了摊销。**

### Q3 — UB 装得下吗？→ **装得下**

- `RadiusCellUB`（L1671）末项 `dmsk` 在 `184*1024` 偏移、1024 个 int32（L1703）；
  L1709 `static_assert(184*1024 + 1024*4 <= 192512)` ⇒ 峰值 **192 512 B**。
- 判题机 UB = **195 072 B** ⇒ 余 **2 560 B**。
⇒ **不是判死项**（即便加上插桩计数器也不需要空间，计数器走 `RadiusProbeHook`）。

### Q4 — c1 这个形状下 cells **有摊销吗**？→ **没有，而且是反摊**

- `nc = 80`，`width = 5×4×4`（L2186，`DD==3 ∧ nc==80`）。
- 查询在 80 个等宽格上近似均匀（D=3 均匀点云 ⇒ 各维边缘均匀 ⇒ 等宽分箱近似均匀）⇒
  `E[非空格] = 80·(1−(79/80)^75) = **48.86**`，`查询/非空格 = 75/48.86 = **1.535**`。
- `RadiusCellRows`（**L1772** 的 `for (int st=0; st<length; st+=u.slab)`，`RadiusCellLoad(u, **a.y**, …)` L1775）只把**查询**装进格；
  `RadiusCellGroup`（**L2093** 的 `for (int st=0; st<a.n; st+=u.slab)`，`u.plane(d)` 即 `a.x`）对**每个格都扫全部 n 个点**（L2098-2157）。
⇒ 建候选是 **O(n)/格**，摊销分母是 1.535 条查询 —— 摊不动。
- `bn=19`：cells 点扫 **2.57 格/核**（= 48.86/19）；`RadiusSmallDirect` 的 `Tb = min(4, 4096/as)`，
  `al = (2048+63)&~63 = 2048`、`as = 2048`（L2433/2435/L2584）⇒ `Tb = **2**`，`nq=4` ⇒ **2 趟/核**。
  总点扫：cells **48.86** vs SmallDirect **ceil(75/2) = 38** ⇒ **1.286×**（该比值在 bn=1/19/40 下几乎不变，见 §6）。
- 单趟工作量也不更便宜：格扫一次 = 14 条 bbox op + `Adds(serial)` + `CompareScalar` + 4 条 `GatherMask` = **20 条 2048-lane op**；
  SmallDirect 一趟 = 2 查询 × 8 op + 2 Compare + 2 Gather + 2 压实 = **22 条**；格的 exact 复核再折合 +1.06 条
  ⇒ 向量工作量 **1.23×**。
- 再加每核固定的 setup（见 Q4 补充）：`stridePairs` 填表 **1024 次 `SetValue`**（L2225-2228，
  这张表**不是死码**——L1793 的 `GatherMask` 用它把查询位掩码压成字节偏移）、32 个样本 × D=3 = **96 次标量 GM 读**（L2190-2198）、
  8 次 serial + 8 次 `Adds`、cut 表 8 次写、直方图 34 次、最坏三轴插入排序 ~1488 次比较。
  合计**≥ 5232 条串行标量**（不含排序）/ 6720 条（含最坏排序）。
  c1 机身预算 = `7.10 − (5.090 + 1.381) = 0.63 µs ≈ 943 cycle`（按 1.5 GHz 折算；若按 B=19 地基则 ~1488 cycle）
  ⇒ **setup 条数 / 机身 = 5.5× (B=20) / 3.5× (B=19)，即使 IPC=1**。
  按项目自己的标量单价（GM 读 73 / UB 访问 7.4 cycle，AGENTS §0.7 第 5 条）：`96×73 + 1032×7.4 + 1488 ≈ **16 133 cycle ≈ 10.8 µs**`，
  **超过 c1 全部 7.10 µs**。

⇒ **Q4 = 不行：摊销为负，且固定开销按 ms 尺寸设计。**

### Q5 — cells 里有跨核同步吗？→ **没有**

`L1660-2255` 整段（cells 结构体 + 3 个被调 + `RadiusQueryCells` 自身）内 `SyncAll` / `CrossCoreSetFlag` / `CrossCoreWaitFlag` **各 0 次**（探针计数）；
只有 `PipeBarrier` / `SetFlag` / `WaitFlag`。⇒ 不会触发「`SyncAll` 不在最外层」的红线。

### Q6 — cells 返回 false 时，回退路径是否**逐字节等于** v2335？→ **是**

- `RadiusQueryCells` 内 `return false` 只有 3 处：**L2183 / L2194 / L2222**；`return true` 只有 **L2251**。
- 这 3 处全部在 `RadiusCellUB u;`（L2223）与首次 `RadiusCellRows` 调用（**L2244**）**之前**
  ⇒ **false 时 0 次 GM 写**（UB 都没碰），更不可能写出半截结果。
- 过了 L2222 就没有失败路径（末尾无条件 `return true`）⇒ 不存在「写了一半再 false」的中间态。
- 调用点是短路与：`if (a.bx == 1 && a.by == 1 && armWorth && RadiusQueryCells<…>(…)) { return; }`（L3502-3503，
  以及拟加的入口处同样写成 `&&` / 先调后判）⇒ false 直接落到下一句 `RadiusSmallDirect`，与 v2335 的执行序列逐字节相同。

⇒ **Q6 = 是。**（cells 的内部正确性不属本问；ms 上 8/8 Pass 已验，本次不重审。）

### 附：Q1 若被「拆闸」，还剩下什么？

任务书的 (a) 是「把 `if constexpr (!SMALL_US)` 那段在 SMALL_US 下也编进去」。就算这么做了，`armWorth`（L3500-3501）对 c1 是：

```
2048 × (0.156 − 6/128) − 1400 − 2048×128/75
= 223.488 − 1400 − 3495.467
= −4671.979  < 0  ⇒ false
```

⇒ **(a) 单独做 = 全 8 格逐字节 no-op**（ms 不变、µs 也被 `armWorth` 挡住）。
而 (b) 单独做（只在 µs 侧放宽判据）若不带 (a)，`RadiusQueryCells` 在 µs 实例里**根本没被实例化**（调用点被 `if constexpr` 丢弃），
所以也只可能是 no-op。**两半合起来才构成一个可观测的变量，但 Q1 又让它观测不到任何东西** —— 这正是 §5「不能拆」和 §7「建了也白建」的同一个根。

---

## 4. 拟改的「唯一变量」（逐字存档；**没有写进任何包**）

> 变量名：**「µs 实例在 `RadiusSmallDirect` 之前先试一次 cells 臂」**。
> 下面是我**本来要写**的两处（逐字 before/after）。因为 Q1 判死，**这三段全部没有落到磁盘上**。

**改①（kernel `radius.cpp` L3499）** —— 让 cells 段在 µs 下也参与编译：

```cpp
// before
    if constexpr (!SMALL_US) {
// after
    if constexpr (SMALL_US || !SMALL_US) {          // 等价 if constexpr (true)
```

**改②（kernel `radius.cpp` L3500-3501）** —— µs 专用入场判据（二选一，我选前者，理由见下）：

```cpp
// before
        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;
// after（选型 A：µs 走独立判据，不动 ms 的 armWorth 一个字符）
        bool armWorth = SMALL_US ? (a.bx == 1 && a.by == 1)
                                 : (((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                                     - (float)a.n * 128.0f / (float)a.m) > 0.0f);
```

> 为什么不选「µs 分支恒 true」：恒 true 会把 c1 **和 c7** 都放进去，而 c7 的 `m` 也小；
> 但两者都会在 L2183 被 `m<512` 打回，行为等价。选 A 只是让「谁被放进去」在源码上可读、可审计。

**改③（kernel `radius.cpp` L6060 之前）** —— 因为 §2，c1 真正可达的插入点是入口快路：

```cpp
// after（插在 if constexpr (sizeof(DT_X)==2u) 之前；仅示例，未落地）
                    if (RadiusQueryCells<3, true>(fa, q0, q1, 0, ze, 0, ze)) { return; }
```

> ⚠️ 改③是**必要的第三处**，不是可选项：没有它，改①②对 c1 完全不可达（§2）。
> 它的存在使「唯一变量」在**代码位置上**变成 3 处 ⇒ 必须论证它们是**同一个策略**（「µs 先试 cells」）的多个落点，
> 而不是三件不同的事。这一点没有通过委托的「两处改动」预算 —— 也是判死的辅助理由。

---

## 5. 为什么这两处（乃至三处）**不能拆成两个包**

结论：**拆开之后每一半都是不可观测的 no-op，拆包只会烧两次编译/两次门禁，得到两个「看起来通过、其实什么都没测」的包。**

1. **只有 (a)（开 `if constexpr`）**：ms 支的 `armWorth`/路由一个字符没动 ⇒ ms 逐字节同；
   µs 支的 `armWorth` 仍是原式，c1 = **−4671.979 < 0** ⇒ cells 一次都不调 ⇒ µs 也逐字节同。
   **全 8 格零差异**。本地门禁 34/34 会全绿，判题会给出与 v2335 逐格相同的读数（在噪声内），**零信息**。
2. **只有 (b)（µs 专用判据）**：不改 (a) 时，µs 实例里没有对 `RadiusQueryCells` 的**可达调用**
   （L3499 的 `if constexpr (!SMALL_US)` 把整段丢弃，模板不实例化）⇒ 新判据只能是死代码。
3. **只有 (a)+(b)（跑 `RadiusRunRange` 这一簇）**：对 c1 仍然不可达（§2，入口快路已经 `return`）⇒ 仍是 no-op。
   **必须再加上改③**，而改③属于另一个调用簇（入口 `radius()`，不是 `Process()`/`RadiusRunRange`）。
4. **所以真正的最小可观测单元 = (a)+(b)+(c)**：一个策略、三个落点。把它拆成两个包，
   任何一包都既不能证明「cells 在 µs 上快」也不能证明「cells 在 µs 上慢」——
   而本炮要的正是后者这个**否证**。拆包在这里不是「更细的实验」，而是「两个都不能回答问题的实验」。

⇒ 与 AGENTS §5 第 5 条（一个变体只改一件事）并不冲突：**「一件事」= 一条路由策略**，
三个落点是同一条策略在三个调用点的实现，不是三个独立机制；但正因为它们必须同时出现，
「唯一变量」的可审计性下降，这也是我倾向于在第 0 步就停、而不是先建包再解释的原因之一。

> **附：这不是「已封方向」。** AGENTS §0.5 的已闭清单里没有 cells；§0.0 反而明说 cells 是真实算法胜利
> （`v741` 同炮 A/B：cells 636.3/312.7 vs grid 1302.2/908.1 ⇒ 2.05×/2.90×）。
> 本炮否定的是「**把现有 cells 臂原样套到 m=75 的 µs 形状**」，**不是 cells 族**；
> c4/c5/c6 继续走 cells 的结论一个字都不动。

---

## 6. 第 2 步：插桩读数（**不存在**；附判题拓扑下的模型表）

委托要求「在 cells 入口加计数器，跑 c1（`bn=19` 与 `bn=40`），报 cells 进入次数、每核 `ok`、平均候选点/查询」。
**这些读数一个都拿不到**，原因按重要性排序：

1. **没有包**：判死在第 0 步，`v2336-us4-cells` 未建，插桩无处可加。
2. **就算建了，cells 进入次数恒 0**：`m=75 < 512` ⇒ L2183 立即返回，计数器要么加在 L2183 之前（那只能证明「闸拦了」），
   要么加在之后（永远不执行）。
3. **本机无 NPU**：即便有包，`[REAL PLATFORM]` 读数也只能由委托方/判题机提供；本仓的 `_suite_vec.py` / shim **只证语义**。

在此前提下，把「**如果**闸被拆掉」的模型值列出来，供重开时对照（全部 `[MODEL]`，探针 §附 A/D 可复现）：

| 量 | c1 @ `bn=19`（判题 µs 拓扑） | c1 @ `bn=40`（ms 拓扑 / 门禁拓扑） |
|---|---|---|
| 每核查询数 `nq` | 4（18 核）/ 3（1 核） | 2 / 1 |
| cells 每核格数 | 4~5（合计 80） | 2 |
| 非空格期望（每核） | 2.571 | 1.221 |
| 非空格最大（模拟 2 万次，均匀假设） | 见 `--json` 的 `sim_max_nonempty_per_core` | 同 |
| `RadiusSmallDirect` 趟/核（`Tb=2`） | 2 | 1 |
| **点扫次数比 cells/SmallDirect** | **1.286×** | **1.221×** |
| cells 侧面候选/查询 | ≥ 59.6（= 命中率 2.91% × 2048），1~2 查询/格 ⇒ O(10²) | 同 |

**关于「候选/查询 > 800 就判死」这条预登记**：它**不会触发**。c1 的真命中/查询 = `0.0291 × 2048 = 59.6`，
cells 的候选集是「bbox 内点」⊇ 真命中 ⇒ 候选/查询 ≥ 59.6，量级 10²。
但这恰好说明**这条判据对 c1 是错的度量**：cells 的成本不是「候选多」，而是「**每个格都要把全部 2048 个点扫一遍**来筛候选」
（L2093 的 `st<a.n` 循环），候选多少只影响 exact 复核那一小段。拿候选数当判死线，会放过一个必然更慢的实现。
⇒ 预登记判据在**结构上不可评估**（臂进不去），在**度量上也不适用**（候选数不是 c1 的成本主项）。

---

## 7. 第 3 步：门禁（**没跑**；跑了也是零证据）

| 门禁 | 命令 | 状态 |
|---|---|---|
| 34 用例套件 | `python -X utf8 -B build\v2202_suite\run_suite.py v2336-us4-cells` | **未跑**（包不存在） |
| µs 拓扑套件 | `python -X utf8 -B build\v2325_us_tu.py v2336-us4-cells` | **未跑** |
| 判题拓扑探针 | `build\v1032_pc.py` | **未跑**（需要包；且 AGENTS §4(d-2) 指出它的 `cells-c4like-dense64` 用例名实不符） |

**为什么「跑了全绿」也等于零**（这是本报告最想留下的一条）：

1. 一个**闸被拆掉后仍被 L2183 打回**的包，在语义上与 v2335 **逐字节等价** ⇒ 34/34 必绿，且绿得毫无信息。
2. 一个**只改路由、cells 恒 false** 的包，在 AGENTS §9⑳ 的意义上是「旧路自比旧路」：
   `bn=1` 的门禁下 `nOwn=80`、每核 75 条查询，与判题 `bn=19` 的「每核 4 条」是**两种机器**；
   即便跑 `bn=40`，新分支也**一次不执行**（cells 在 L2183 已返回）。
3. 本炮要证的是「cells 对 µs 四格无效」。**一个不执行的臂无法证明自己无效**；
   它能证明的只有「代码没编错」。把这个读数写成「cells 在 µs 上无效」就是 §0.7 第 5 条式的假冒归因。

⇒ 所以正确做法是**不建包**，把「进不去」这件事本身作为结论交付，而不是造一个绿色的空包。

---

## 8. 预登记判据（原样存档，**状态：不可评估**）

> 写进 NOTES 后不许再改：
> - **Win** = `c1 < 6.95 µs` **且** `c7 < 6.95 µs`，且 `c2`/`c8` 在 v2335 的 ±0.20 µs 内。
> - **Kill** = `c1 ≥ 7.30` **或** 候选/查询 > 800 **或** cells 臂在 c1 上**从未进入**。
> - Kill 的含义 = 「cells 臂对 µs 四格无效」成为既成事实，此线永久关闭，不再派活。

**状态**：第三条 Kill 条件（「cells 臂在 c1 上从未进入」）在**代码层已成立**，且不是概率性的：
`m=75 < 512` 是编译期常量级的事实，不依赖运行数据。
但因为包没建，**没有一次「进入次数 = 0」的运行时读数**；这个 0 是**由源码证明的**，不是测出来的。
⇒ 本报告只主张「**结构判死**」，不主张「实测 cells 在 µs 上无效」。
后者需要先拆 `m≥512` 再测，属于**新委托**（见 §10），不在本炮范围。

---

## 9. 我没确认的每一条

1. **c1 的 `m=75`、`n=2048`、`k=32`、`r=2.08`、命中率 2.91%、c1=7.10 µs** 全部来自任务书/父包注释（host L147 的四格注释），
   本次**没有**独立复测；若 c1 的真实 `m` 不是 75（AGENTS §0.3 ④ 提醒过 c2/c8 的 `m` 曾经是错的），
   `m<512` 的结论仍成立到 `m ≤ 511`；若 `m ≥ 512`，则本报告 §3 Q1 的判死失效，但 Q4 的「nc=80 > m」反摊结论
   要到 `m ≫ 80`（约 `m > 500` 才有 6 查询/格）才开始翻转 —— 那时应按 §10 重开。
2. **`a.m<512` 这道闸的意图**我没有找到注释（L2180-2183 无说明）。我推断它是「ms 专用臂的守卫」，
   但**没有证据**；不影响结论（有闸 = 进不去）。
3. **`bn=19` 是 host L222-247 的推算**，`v2335` 的 NOTES/host 没有直接写「c1 blockDim=19」；我按 `cap/nq0/bstar` 逐行复算得 19，
   与任务书给的 `bn=19` 一致。**没有判题机读数**直接确认。
4. **`al=2048`、`as=2048`、`Tb=2`** 是按 L2433/2435/2584 的公式代入 `n=2048` 算的；`NBB=4096`（L2374）是常量。
   没确认 `Tb` 是否在更早的分支（L1924 有一个不同的 `int Tb`）被覆盖 —— L2584 那个才是 `RadiusSmallDirect` 用的那个（同函数内）。
5. **向量 op 计数（格 20 / 趟 22 / exact +1.06）是手数出来的近似**，不是编译器统计；误差 ~±20%，不影响 1.2× 的量级。
6. **setup 的 5232 条**是「1024 次循环体按 ≥5 条标量指令估」+ 96 次 GM 读 + 16；`SetValue` 是否被展开成多条、编译器是否重排，
   都没有汇编级确认。**结论对系数不敏感**：即使把 5 打成 2（2048 条），仍是 943~1488 cycle 机身预算的 1.4~2.2 倍。
7. **`stridePairs` 不是死码**：我一度以为 DD=3 下它没用（L1755 的 `Gather` 只在 DD∉{2,3} 走），
   回读发现 L1793 的 `GatherMask` 把它当**字节偏移表**读。已在 §3 Q4 改正；这条差点写进报告的错，留在这里当警示。
8. **`RadiusCellGroup` 内部的 `break` / 填 `-1` 语义**（L2169-2173）没有重审。若它存在「提前 break 后仍有未判定的命中」，
   那是 cells 在 ms 上的既有问题，不是本炮引入的；但若将来重开 cells-for-µs，必须先审这一段（Q6 只保证了 false 回退干净，
   不保证 true 分支内部正确）。
9. **`o0` 的 64 B 对齐**在入口闸 L5990 已被要求（`(out & 63) == 0`），厚路径 L3599 传 `seam` 时是否仍对齐没逐路径确认；
   对 c1 无影响（c1 走入口快路）。
10. **时间盒**：从接手到本报告 ~27 min，其中 ~6 min 用于两次行号纠偏（任务书说路由闸在 L3481-3486，实际 L3499-3504；
    说 `Tb` 在 L2472，实际 L2584）。**任务书的行号有系统性漂移**，后续委派建议以 `grep`/探针输出为准。

---

## 10. 可选重开路径（`[UNVERIFIED]`，**需要新委托，不在本炮授权内**）

若将来要回答「cells 到底能不能服务 µs」，**最小可信实验**不是「把路由打开」，而是先做**形状适配**：

1. 拆 `a.m<512`，改成 `a.m ≥ some_small`（例如 ≥ 8）并保留其余闸——**这会改变 ms 行为吗？不会**（ms 的 m 更大）。
2. **把 `nc` 与 `bn` 绑定**（`nc ≈ bn` 或 `nc = min(80, bn·q)`），让每核 ≈1 个格、每格 ≈`nq` 条查询；
   否则 `nc=80 > m=75` 的反摊永远在。
3. `width` 的因式分解目前硬编码 `5×4×4`（nc=80）/ `5×4×2`（nc=40）（L2186-2188），`nc` 改成任意值要先解决这个。
4. 把 `stridePairs` 的 1024 次 `SetValue` 换成一次性 `DataCopyPad` 预置常量表（或按 DD 编译期裁剪表长），
   否则 µs 每核固定付 ~5k 标量指令。
5. 只有上面 4 条都做完，才值得测「候选/查询」与 `c1/c7` 时间；届时 §8 的预登记判据才可评估。

**保守预期**：即便全做完，§6 的 1.22~1.29× 点扫比仍在（这是 `nc > m` 的几何后果，除非 `nc` 降到 ≈`m/2`），
所以**不保证能赢**，只保证「能测」。这也是我不建议在没有新几何设计前重开的原因。

---

## 11. 合规自检

| 检查 | 结果 |
|---|---|
| 建了 `ops/radius/v2336-us4-cells/`？ | **否**（第 0 步判死） |
| 改了任何 `ops/radius/*` 既有包？ | **否**（md5 与 §1 一致） |
| 改了 `tools/` `docs/` `refs/` `data/` `.secret/` `AGENTS.md`？ | **否** |
| 改了既有 `build/*.py`？ | **否**；新增只有 `build/us4cells_probe.py` 与本报告 |
| `submit` / 发炮 / `git` 写操作？ | **全无**（未读 `.secret/`、未调 `cannjudge.py`） |
| 新文件编码 | `us4cells_probe.py`：20 308 B，CR=0，LF=438，无 BOM；本报告同为 LF、无 BOM |
| 通读 338 KB kernel？ | **否**：只读了 `RadiusQueryCells` + 3 个被调 + 两处 `RadiusSmallDirect` 调用点 + 入口闸 ~90 行 + host 相关 40 行 |
| 时间盒 | ~27 min（判死，≤30 min 要求） |

---

## 附 A：探针输出（`python -X utf8 -B build\us4cells_probe.py`，原文）

```
== A. 源码事实核对 [PARSED] ==
  OK      Q1.m_guard             k exp=2181 got=2181
  OK      Q1.n_guard             k exp=2181 got=2181
  OK      Q1.k_guard             k exp=2181 got=2181
  OK      Q1.slots               k exp=2180 got=2180
  OK      Q1.nc                  k exp=2184 got=2184
  OK      Q1.width3              k exp=2186 got=2186
  OK      Q1.sample32            k exp=2192 got=2192
  OK      Q1.spread_gate         k exp=2222 got=2222
  OK      Q2.no_coreId           k exp=0 次 got=0
  OK      Q2.ticket              k exp=2239 got=2239
  OK      Q3.ub_struct           k exp=1671 got=1671
  OK      Q3.ub_slab             k exp=1673 got=1673
  OK      Q3.ub_dmsk             k exp=1703 got=1703
  OK      Q3.ub_assert           k exp=1709 got=1709
  OK      Q4.rows_scan           k exp=1772 got=1772
  OK      Q4.group_scan          k exp=2093 got=2093
  OK      Q4.rows_is_queries     k exp=1775 got=1775
  OK      Q4.bbox_d              k exp=2100 got=2100
  OK      Q4.setup_pairs         k exp=2225 got=2225
  OK      Q4.setup_serial        k exp=2229 got=2229
  OK      Q4.deint               k exp=2236 got=2236
  OK      Q5.sync                k exp=0 次 got=0
  OK      Q6.ret_true            k exp=2251 got=2251
  OK      R.range_smalldirect    k exp=3497 got=3497
  OK      R.range_cells          k exp=3502 got=3502
  OK      R.armworth             k exp=3500 got=3500
  OK      E.smalldirect_def      k exp=2302 got=2302
  OK      E.smalldirect_gate     k exp=2330 got=2330
  OK      E.segA                 k exp=2327 got=2327
  OK      E.nbb                  k exp=2374 got=2374
  OK      E.al                   k exp=2433 got=2433
  OK      E.as                   k exp=2435 got=2435
  OK      E.tb                   k exp=2584 got=2584
  OK      E.entry                k exp=5891 got=5891
  OK      E.entry_smallus        k exp=5955 got=5955
  OK      E.entry_fastok         k exp=5985 got=5985
  OK      E.entry_n2048          k exp=5988 got=5988
  OK      E.entry_hit            k exp=6061 got=6061
  OK      E.entry_return         k exp=6072 got=6072
  OK      H.wide_axis            h exp=None got=64
  OK      H.small_us             h exp=65 got=65
  OK      H.cap20                h exp=None got=222
  OK      H.bstar                h exp=None got=240
  OK      H.ws0                  h exp=None got=265
  facts_ok = True

== B. c1 入场判据逐条求值 [MODEL] ==
  a.m<512                  = True  FAIL <-- 决定性
  a.m>65536                = False pass
  a.n<1024                 = False pass
  a.n>0x1000000            = False pass
  a.k<=0                   = False pass
  (a.k&7)!=0               = False pass
  !(a.r>0)                 = False pass
  !(a.r2<=FLT_MAX)         = False pass
  (o0&63)!=0 [assumed]     = False pass
  a0!=0 [assumed]          = False pass
  a1!=0 [assumed]          = False pass
  b0<slots [assumed]       = False pass
  b1<slots [assumed]       = False pass
  ⇒ 任一为 True 即 return false；实际 True 项 = ['a.m<512']
  ⇒ RadiusQueryCells 在 L2183 立即返回（0 次 UB 写、0 次 GM 写）

== C. c1 真实落地路径 [PARSED]+[MODEL] ==
  wide_axis=False ⇒ SMALL_US=1；host bstar⇒blockDim=19
  入口 radius() L5891；if constexpr(SMALL_US) L5955；fastOK L5985（n<=2048 恰好过）
  ⇒ RadiusSmallDirect L6061 返回 true ⇒ L6072 return ⇒ RadiusRunRange(L3499 cells 闸) 对 c1 不可达

== D. 摊销/成本模型 [MODEL] ==
  nc=80 width=[5, 4, 4] cells=80
  E[非空格]=48.86  查询/非空格=1.535
  bn=19: cells 扫/核=2.57 SmallDirect 趟/核=2.00 比值=1.286
  bn=40: cells 扫/核=1.22 SmallDirect 趟/核=1.00 比值=1.221
  bn=1 : cells 扫/核=48.86 SmallDirect 趟/核=38.00 比值=1.286
  Tb=2（NBB=4096, as=2048）  al=2048
  向量 op/格=21.1 vs SmallDirect op/趟=22.0；总向量工作量比=1.23x
  每核固定 setup = 5232 条串行标量（不含排序）/ 6720 条（含最坏三轴插入排序）
  项目单价下 setup ≈ 16133 cycle (10.8 µs @1.5GHz)；c1 全部 7.1 µs
  c1 机身预算(地基 B=20) = 7.1 - (5.09+1.381) = 0.63 µs ≈ 943 cycle
  c1 机身预算(地基 B=19) ≈ 0.99 µs ≈ 1488 cycle
  ⇒ setup 条数 / 机身 cycle = 5.5x (B=20) / 3.5x (B=19)，即使 IPC=1

== E. 候选点数 [MODEL] ==
  命中率 2.91% ⇒ 真命中/查询 = 59.6
  候选 ⊇ 真命中 ⇒ 候选/查询 >= 59.6，1~2 查询/格 ⇒ O(10^2)
  ⇒ 预登记的『>800 判死』**不会**触发 —— 但它对 c1 是错的度量（预筛本身 O(n)/格）

== F. UB 预算 [PARSED] ==
  cells 峰值 = 184*1024+1024*4 = 192512 B；判题机 195072 B ⇒ 余 2560 B

== G. 同步/回退 [PARSED] ==
  L1660-2255 内 SyncAll/CrossCore = 0 次
  return false 行 = [2183, 2194, 2222]，首次 Cell* 调用 = L2244 ⇒ 三次 false 全部在首次 GM 写之前

== 判决 ==
  KILL
   - RadiusQueryCells L2181 硬闸 a.m<512：c1 m=75 ⇒ 立即 return false（不是慢，是 0 次执行）
   - nc=80 > m=75：0.94 查询/格 ⇒ 每格 O(n) 建候选摊不掉
   - 固定 setup = 5232 条串行标量 > c1 机身预算 ~943 cycle（甚至 > B=19 的 1488 cycle）⇒ 即便拆掉 m>=512 闸也只会更慢
```

`--json` 可输出机器可读的同一组事实（`facts` / `guard_clauses` / `derived` / `verdict` / `reasons`）。

---

## 附 B：本炮落盘清单

| 路径 | 内容 | 大小 |
|---|---|---|
| `build/us4cells_REPORT.md` | 本报告 | — |
| `build/us4cells_probe.py` | 静态/解析探针（复现 §附 A） | 20 308 B，CR=0 |
| `ops/radius/v2336-us4-cells/` | **不存在**（判死） | — |

---

## 附 C：给委托方的一句话

**「cells 臂在 c1 上不是慢，是进不去」**——`m=75 < 512` 在 L2181 就把它挡在门外；
就算拆了这道闸，`nc=80 > m=75` 的反摊 + 按 ms 尺寸设计的每核 setup（≥5232 条串行标量，超过 c1 整个机身预算）
也让它**结构上不可能赢**。
这不是「cells 族关闭」——ms 的 c4/c5 收益（`v735` 636.3/312.7 vs grid 1302.2/908.1）不受任何影响；
关掉的只是「把现有 cells 臂套到 µs 小 m 形状」这一条路。
若要走 §10 的重开路径，请**新开委托**并明确授权改 `RadiusQueryCells` 内部（本次明令禁止）。
