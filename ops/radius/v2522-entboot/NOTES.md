# v2522-entboot —— 入口 tiling 取数：48 B `DataCopyPad` 往返 ⇒ 12 次 GM 标量读

> 血统：`v2517-us4defma`（逐字节复制，只动一处）· 唯一变量 = `radius()` 顶部那一个取数块
> 状态：**未发炮**（本包没有 sid，别的包的数字一个都不许借）
> 基底 `op_kernel/radius.cpp` md5 `3becacfc06a799f9e94381fd8d3e4e2b` / 341 719 B / 6 116 行
> 父包 `v2517-us4defma/op_kernel/radius.cpp` md5 `52242869be33604685028df6d4dfb178`（340 951 B）
> ⇒ 本包 +768 B / +1 行；`op_host/radius.cpp` 两边 md5 相同 `3a9117f4…`（**未改**）

---

## 0. 血统

```
v2202-c5-cidfold        D=3 距离链（撤掉 V2335-us4-fma 的那一版）
   └─ v2474-t4tab       ms 路径（c3 60.930）
        └─ v2517-us4defma   = v2474 的 ms 路径 + v2202 的 D=3 距离链
             └─ v2522-entboot   (本包)  只改 radius() 顶部取数块，其余逐字节同
```

**为什么不用 `v2516-tplshape` 当基底**（lead 的决定，本包照办）：那条线有 +8 KB 体积税、
4 个死键（`SPH≠0` 从未被选中，见 `build/tplshape/SPH_AUDIT.md`）、以及把 `n` 错当成 2048 的
`RSP_XN` 闸。本包**不引入任何新的 tiling key 轴**，`ARGS_DECL`/`ARGS_SEL` 与父包逐字节相同。

---

## 1. 唯一变量（到行）

**文件**：`op_kernel/radius.cpp` · **函数**：`radius()` · **位置**：父包 L5934–L5965 → 本包 L5934–L5966

| | 改前（父包 v2517） | 改后（本包） |
|---|---|---|
| 行数 | **32 行**（L5934–L5965） | **33 行**（L5934–L5966） |
| 取数 | `LocalTensor<uint32_t> tilUb(VECCALC,0,16)`；`GlobalTensor` + `SetGlobalBuffer`；`DataCopyExtParams` 5 行；`DataCopyPadExtParams` 2 行；`DataCopyPad(tilUb, tilGm, cpTil, padTil)` | `const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);` **1 行** |
| 同步 | `SetFlag<HardEvent::MTE2_S>(0); WaitFlag<HardEvent::MTE2_S>(0);` | **删除**（无 DMA ⇒ 无等待） |
| 读 | `tvN = tilUb.GetValue(0u);` … `tvQblk = tilUb.GetValue(11u);`（12 次 **UB** 标量读） | `tvN = tg[0];` … `tvQblk = tg[11];`（12 次 **GM** 标量读） |
| 其余 10 个字段 | 原样 | **原样**（同一个 48 B 块、同 12 个槽、同 `union` 拆 float） |

**语义等价性的三重钉死**（都在同一个函数体内，不需要外部证据）：

1. `REGISTER_TILING_DEFAULT(RadiusTilingData)`（父包 L5907）+ `static_assert(sizeof(...) == 48u)`（L5908）
   ⇒ `tiling` 指向的**就是**那 48 B 结构体。
2. 本函数 L5909–L5920 的 **12 条 `static_assert(__builtin_offsetof(...) == 0/4/8/…/44)`**
   ⇒ `tg[i]` 与 `tilUb.GetValue(i)` 读的是同一个 4 B 槽，**逐字节同源**。
3. 地址范围：只读 `[tiling, tiling + 48)`，与父包 `DataCopyPad` 的 `blockLen = sizeof(RadiusTilingData)`
   完全相同 ⇒ **不可能比父包读得更远**（父包读 48 B，本包读 48 B）。

**取数形态零新增**：`reinterpret_cast<__gm__ uint32_t *>(p)` + 标量下标读，与本文件
**L160 / L170**（`RadiusDist2`）、**L307 / L312**（`RadiusLoadPoint`）逐字同形 ——
这三处都是父包里**已经真机跑过**的 GM 标量读（c1/c7 的标量回退路径与 `RadiusQuick` 都走它们）。

---

## 2. 为什么不是已封方向

- **不是「屏障/PipeBarrier」族**（§0.5 第 3 条）：本包删的不是屏障，是**一整条 MTE2 DMA 命令 + 它的 S 等待**。
  屏障律（1.04 cycle/道）对它无效：少的是 1 条 DMA 的固定开销，不是 flags。
- **不是「加代码税」族**（§0.7 第 5 条）：**净字节是 −768 B 里的 +768 B？** 不 —— 本包**净 +768 B**，
  但**执行的串行操作数下降**：−1 条 `DataCopyPad`、−2 条 flag、−12 次 UB 读（7.4 cycle），
  +12 次 GM 读（73 cycle）⇒ 串行 cycle 从 `576(往返) + 89(UB 读)` 变成 `876(GM 读)` **或更少**（见 §3 两种情景）。
- **不是「入口地板已闭」**（§0.5 第 2 条）：那条闭的是 `p00entry`（执行符号裁剪）与 `AIV_ONLY`（死门），
  以及「启动核数」；**没有人测过「入口取数用 DMA 还是标量读」**。`v623-entryfloor` 只量了
  「进 `Process` 即 return」的 5.090，里面**包含**这次要删的 0.32 µs 入口税（`entrytax_REPORT.md` L145）。
- **不是 `v2516-tplshape` 的重复**：那条要**冻形状**（`SPH` 键）才敢把 x 的 DMA 提前；
  本包**一个形状都不冻**、一个键都不加，代价是 12 次读而不是合并两条 DMA。

---

## 3. 预登记（四步法两列，基线 = `v2202-c5-cidfold`）

> 基线**不用 `v2474` 的 7.487**（那是含 FMA 的旧栈底）。下表全部走完
> 比值 → `÷ 0.405465` → `+1` → `100 ÷` 四步，单格分已与仓位 `57.888` 对账（c1）。

| 格 | `tbest` | 基线 µs | 基线比 | 基线单格 |
|---|---|---|---|---|
| **c1** | 5.130 | **6.890** | 1.3431 | **57.888** |
| **c7** | 5.197 | **7.057** | 1.3579 | **56.995** |

| 档 | c1 µs | c1 比 | c1 单格 | c1 Δ格 | **c7 µs** | c7 比 | c7 单格 | c7 Δ格 | **Δ均分** |
|---|---|---|---|---|---|---|---|---|---|
| 省 **0.32**（实测入口税） | 6.570 | 1.2807 | **62.105** | +4.217 | 6.737 | 1.2963 | **60.972** | +3.977 | **+0.527** |
| 省 **0.50**（中点） | 6.390 | 1.2456 | **64.865** | +6.977 | 6.557 | 1.2617 | **63.561** | +6.566 | **+0.872** |
| 省 **0.69**（整次往返上限） | 6.200 | 1.2086 | **68.156** | +10.268 | 6.367 | 1.2251 | **66.632** | +9.637 | **+1.283** |

**⚠️ 符号不确定，这是本包必须写明的第一件事。** 上式假设「省 0.32~0.69」，成立的条件是
**12 次 GM 标量读的合计价 < 一次 48 B DMA 往返的价**。两种情景：

| 情景 | 12 次 GM 读的价 | 与省下的 0.32 µs 比 | 预期 |
|---|---|---|---|
| **串行**（73 cycle × 12 = 876 cycle = 0.487 µs） | 0.487 µs | **净 +0.167 µs（更慢）** | c1 ≈ 7.06，**−0.335 均分** |
| **流水**（同 48 B 同扇区，首次 73 + 后续 ≈1~2 cycle ⇒ ~100-200 cycle = 0.06-0.11 µs） | 0.06-0.11 µs | 净 −0.21~−0.26 µs | c1 ≈ 6.63~6.68，**+0.35~+0.43 均分** |

⇒ **本包的真实身份是"判官"**：它一次读回答一个全项目从没测过的问题 ——
**`__gm__` 标量读在 AICore 上到底流不流水**（`OPLAW.md` §2 的 73 cycle 是**串行价**，没有并发价）。
**判别方法**：c1 动 ≥0.3 µs 且**方向为负** ⇒ 串行成立、这条路关闭，以后所有「用标量读换 DMA」的账一律按 73×N 算；
c1 动 ≥0.3 µs 且**方向为正** ⇒ 流水成立，`OPLAW.md` §2 必须补一条"同扇区并发价"。

**预登记判据（照 AGENTS §5 第 7 条，先写死再看数）**：

- **正结果**：c1 ≤ 6.60 **且** c7 ≤ 6.77 且 8/8 Pass ⇒ 收（期望 +0.5 以上）。
- **零结果**：c1 ∈ (6.60, 7.24) 且 c7 ∈ (6.77, 7.41) ⇒ **不值一炮**，但把"74×N 串行价"这一条写进 `OPLAW.md`。
- **负结果**：c1 ≥ 7.24 或 c7 ≥ 7.41 ⇒ 关闭「标量读替代 DMA」整族。
- **硬红线（任一即回滚，且不算性能读数）**：任一格 WA / RE / Skipped；
  或 c2/c3/c4/c5/c6/c8 任一格变慢 > 2%（本包只该动 µs 四格的入口，ms 三格 `SMALL_US=0` 走同一段代码 ⇒
  **它们也必须一起动**，这是本包唯一的"外溢面"，必须逐格看）。

---

## 4. 风险（本地零覆盖，这是本包最大的不确定）

1. **编译正确性本地零覆盖**：`extract_core` 只取 `[CORE-BEGIN]`…`[CORE-END]`，
   **`radius()` 与 `Process` 不在任何本地门禁的编译范围**。本包改的正是 `radius()`。
   已做的缓解：**零新 API** —— `reinterpret_cast<__gm__ T *>(p)` + 下标读在本文件 L160/L170/L307/L312
   已真机跑过；`DataCopyPad`/`Flag` 的**删除**比新增更不可能引入语法错。
2. **`tiling` 的对齐**：父包对它做 `DataCopyPad`（要求 ≥32 B 对齐），本包只做 4 B 标量读 ⇒
   **对齐要求只会更松**，不可能因此失败。
3. **不做的事（为什么没把 x 的 DMA 提到前面来合并两次等待）**：x 的 DMA 落点 `raw`/`rawH`
   绑的是 `RadiusSmallDirect` **函数内**的 `constexpr oRAW = oIXI + 8192u` / `oRAWH = oRAW + 24576u`
   （L2393–L2394，`oIXI` 来自该函数自己的 60 行布局链 L2380–2406）。
   要把它提到 `radius()` 顶部，必须把这套布局链复制出来或重构成共享常量；
   **复制一旦漂移，`raw` 全是垃圾 ⇒ 8/8 WA**，而且本地**查不出来**（入口不在门禁内）。
   ⇒ 本包改走 lead 的退路①：**不发 x 的 DMA，只把 tiling 的那一次往返彻底删掉**，
   同样达成「入口 GM 往返 2 次 → 1 次」，且**不可能破坏任何数据**（读的就是父包读的那 48 B）。
4. **`v2517` 基底与 `v2474` 的差异**：只核实了 `radius()` 顶部这一段（与 `v2474` 形态一致：
   `DataCopyPad` + `MTE2_S` + 12 次 `GetValue`）；**其余部分没有逐字节比对**。

---

## 5. 自检

| 项 | 值 |
|---|---|
| `op_kernel/radius.cpp` | 341 719 B / 6 116 行 / md5 `3becacfc06a799f9e94381fd8d3e4e2b` |
| `op_host/radius.cpp` | 22 801 B / md5 `3a9117f4cbec71b55c9dc38203abcd38`（**未改**，与父包逐字节同） |
| `op_kernel/radius_tiling.h` | 1 562 B / md5 `1036a15004028cf2b3069319c56a7618`（未改） |
| `op_kernel/tiling_key_radius.h` | 3 430 B / md5 `afada4ae46bf3485043760dd0bd40bde`（未改） |
| 4 个上传源文件合计 | **369 512 B** < 390 KB ✔ |
| `workspace_bytes` | **严格 0**（`currentWorkspace[0] = 0`，host L… 未改）✔ |
| CRLF | **0** ✔ |
| 控制字符（除 `\n`/`\t`） | **0** ✔ |
| U+FFFD | **0** ✔ |
| 本地门禁 | **B 列编译失败（父包同样）⇒ 29 用例一条都没跑**，见 §6 |

---

## 6. 本地门禁读数（**坏消息，但不是我造成的**）

```
== 套件：v2522-entboot   (29 个用例 × 2 列) ==
  编译 OK: v2522-entboot_A.exe
  _tu_v2522-entboot_B.cpp:3098: error: 'MTE2_S' is not a member of 'HardEvent'
  _tu_v2522-entboot_B.cpp:3099: error: 'MTE2_S' is not a member of 'HardEvent'
  _tu_v2522-entboot_B.cpp:4266: error: 'MrgSortSrcList' was not declared in this scope
  _tu_v2522-entboot_B.cpp:4267: error: 'MrgSort' was not declared in this scope
  …（同族共 12 处）…
  ⇒ 失败: v2522-entboot B      # 29 用例 × 2 列 = 0 条执行
```

**对照（同一时刻、同一门禁、父包原样）**：`python -B build\_suite_vec.py v2517-us4defma`
⇒ **逐字同错**（`_tu_v2517-us4defma_B.cpp:5834/5835` 同样是 `MrgSort` 未声明）⇒ **父包也过不了 B 列**。

⇒ **结论（本包必须写明的第二件事）：`v2517` 这条血统在本机门禁上是"零语义覆盖"的。**
B 列的桩缺 `HardEvent::MTE2_S` 与 `MrgSort* / MrgSortSrcList`，A 列虽然编译过，
但**`radius()` 不在任何一列的 TU 里**（`extract_core` 只取 `[CORE-BEGIN]`…`[CORE-END]`）。
⇒ **本包改动既没有语义验证，也没有编译验证。** 发炮前唯一可依赖的三条：
① 零新 API 形态（L160/L170/L307/L312 同形）；② 是**删除** DMA/flag 而不是新增；
③ 12 条 `static_assert(__builtin_offsetof(...))` 就在同一函数体里，槽位漂移会**编译期**炸（不会静默错）。

⚠️ 这同时是一条**项目级**发现：`v2202 / v2474 / v2517` 这一脉所有包，本地 29 用例**从来没真跑过**；
它们的历史读数只能算"判题机读数 + 编译器通过"，**不算"本地 29 用例全绿"**。这条建议写进 `AGENTS.md` §0.5。
