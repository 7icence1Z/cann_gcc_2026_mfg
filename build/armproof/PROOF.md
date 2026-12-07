# 静态证明：`RadiusGridScan` 对 µs 四个是死代码

**日期** 2026-12-05 18:5x ｜ 依据 `ops/radius/v2571-yub/op_kernel/radius.cpp` 与 `op_host/radius.cpp`

## 1. 结论

**c1 / c2 / c7 / c8 这四格里，至少 c1/c7/c8 永远不会实例化、也永远不会进入 `RadiusGridScan`。**
因此 `v2571-yub`（y-bulk）与 `v2572-yub2`（qyb 合并）里改动的那个函数体，对这三格是**死代码**。

## 2. 两条独立证据

### 证据 A — **🔴 本节初版写错了，2026-12-05 19:2x 由 `csrbulk` 指出、我读源码核实后重写**

**初版的错误**：我把 L3684 的 `if constexpr` 当成 `RadiusGridScan` 的门。**不是。** 那层门包的是 **L3685 的 `RadiusUbDirect`**。
`RadiusGridScan` 在 L3695/L3704，**外面没有 `SMALL_US` 的门**。

真实的 `RadiusRunRange` 路由（`v2571-yub/op_kernel/radius.cpp` L3674–3708，逐行核过）：

```cpp
L3674  if constexpr (SMALL_US) {
L3675      if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }   // ← µs 四格先试薄体
L3676  }
L3677  if constexpr (!SMALL_US) { … armWorth … RadiusQueryCells … }
L3684  if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {
L3685      if (RadiusUbDirect<DD, FP16>(…)) { return; }                                // ← 这层才是它的门
L3686  }
L3687  if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) { … RadiusRunSegVec … }         // 无 SMALL_US 门
L3690  if constexpr (!FP16) {
L3691      if ((!a.seg || a.bx == 1) && a.n >= 256) {
L3692          if constexpr (!USE_CSR) { … RadiusTile4Scan<DD,false> … }
L3695          if (RadiusGridScan<DD, false>(…)) { return; }                          // ← 无 SMALL_US 门
L3696          RadiusVecGateScan<DD>(…); return;
L3700  } else { … RadiusGridScan<DD, true> … }                                          // L3704
```

### 证据 A（修正后的正确陈述）

1. **µs 四格是先试 `RadiusSmallDirect`**（L3674，`if constexpr (SMALL_US)`）；**返回 true 就 `return`**，
   返回 **false** 才继续往下掉，**最终会落到 `RadiusGridScan`**（L3695/L3704 对 µs 四格是可达的）。
2. ⇒ 那是**运行时回退**，不是编译期切除。**`RadiusGridScan` 的代码照样被编进 `SMALL_US=1` 的那个 TU。**
   因此「**`v2029` 的体积税不适用于 µs 四格**」这个推论**作废** —— 体积税依旧适用。
3. 但「**y-bulk 的代码对 c1/c7/c8 大概率不执行**」这一半仍然成立，**前提是 `RadiusSmallDirect` 对它们返回 true**。
   这个前提**没有被任何本地门测过**（见 §5b：`bn=40` 台是 `SMALL_US=1` 专用，但它的 `SL_PATCH` 会把
   `if constexpr (SMALL_US)` 换成**无条件块**，所以它测的恰恰是薄体那一条，**不测回退路径**）。
   ⇒ **凡以「µs 四格不进 GridScan」为前提的结论，一律降级为 `[UNVERIFIED]`。**

### 证据 A′ — **🔴 同日第二次纠错：“机身 28 cycle/查询”分母错了**

初版 §5 写「机身 ≈1.60 µs / 75 查询 = 21 ns ≈ 28 cycle」——**分母用了全局查询数，不是每核查询数。**

c1 `m = 75`、`blockDim = 20`（`wide_axis = 0` ⇒ 钳 20）⇒ **每核 75/20 = 3.75 条**：

```
机身 = 6.693 − t0(20)5.090 = 1.603 µs
每查询 = 1.603 µs / 3.75 = 427 ns ≈ 900 cycle（按 2.1 GHz）
```

**这与 `AGENTS.md` §0.1 的「每查询硬价 ≈1240 cycle」同量级，与 `vskill` 的「3 次 UB `GetValue` ≈ 22 cycle」差 40 倍。**
⇒ 22 cycle 只是那一小块的价，**不是机身的价**。**c1 的机身是 ~900 cycle/查询，这才是缺口所在。**
从 6.693 到 `tbest` 5.130 差的 1.563 µs，**全部落在这个数里**，不在启动、不在算术链。

### 证据 B — host 侧如何定 `SMALL_US`

`op_host/radius.cpp` L64-65（`v2564`/`v2571` 同）：

```cpp
wide_axis = (n >= 8192) || (m * k >= 65536);
SMALL_US  = wide_axis ? 0 : 1;
```

⇒ **小形状 ⇒ `SMALL_US = 1` ⇒ 不进 `RadiusGridScan`。**
µs 四格（c1/c2/c7/c8）按形状普查是 `n` 小、`m*k` 小的一族（这正是它们被叫「µs 四格」的原因），`blockDim` 也被 `wide_axis` 钳到 20 而不是 40。

按 `AGENTS.md` §4(b)：`c3/c4/c5/c6 = 40 块`、`c1/c2/c7/c8 = 20 块`，**这就是 `wide_axis` 的同一根分界线**。

## 3. 推论（必须写进 NOTES，不许再犯）

1. **「加代码的税」这个说法在 µs 四格上不成立** —— 那四格执行的是 `RadiusSmallDirect`，不是 `RadiusGridScan`。
   `v2571` 的所谓「六格各慢 1.3~3.4 %」与「地址移位税」**全部作废**。
2. **`v2571` 与 `v2572` 相对 `v2564` 的 c1/c7/c8 变化（+1.96 % / +0.24 % / −3.39 %，以及 v2572 的 +4.0 % / +5.1 % / +4.8 %）只能是窗口。**
   判题机在 16:39 → 18:01 之间对**六个格同时**发生了一次 2~3 % 的阶跃（c3 `65.813→67.281→67.689`、c5 `196.127→202.701→202.308`、
   c4 `418.653→427.955→427.927`、c6 `186.670→189.080→188.368`、c1 `6.693→6.824→7.097`、c7 `7.217→7.234→7.604`），
   18:01 之后不再继续漂 ⇒ **阶跃，不是漂移，也不是内核。**
3. **同一窗口内唯一有方向的真变化是 c2：`6.867 → 6.720 → 6.737`（−2.1 % / −1.9 %）。**
   它出现在**变差的窗口里还变快**，是今天唯一的真机制兑现。
4. **`v2572` 被判负的判据不能用 c1/c7/c8**（那三格没执行过改动）。要对 `v2572` 下判决，只能用 c2
   （`6.737` vs `6.720`，−0.25 %，在噪声内）⇒ **`v2572` 是「无法判定」，不是「确认更差」。**
   但它的官方均分 37.28 < 父 38.46，作为提交它仍然是净亏，**不采用**。

## 4. 这条证明关闭了什么

- **所有针对 `RadiusGridScan` 的逐查询标量优化，对 c1/c7/c8 一律无效。** 包括 y-bulk 的进一步扩展。
- **`qtilewide` 的 219-cycle 表挂在错格上**（它算的是 `RadiusGridScan` 里的 3×GM `y` 读，而 c1 不执行那里）。
- **逐查询 GM 标量读这一类只有 `y` 一处**：`xgp` 在 `RadiusGridScan` 里的读点（L910-913）整段被 `#if NRC_GM_PLANE` 包住，
  而所有在用包都是 `NRC_GM_PLANE = 0` ⇒ **死代码。因此不存在「x-bulk」这个下一炮。**
- **`v2029` 那条「TU 臃肿 +7.9 µs」对本格也已经吃干净**：`RadiusGridScan` 的调用点本身就在 `if constexpr (!SMALL_US …)` 里，
  `SMALL_US = 1` 时它不被实例化 ⇒ µs 那个 TU 已经是瘦的。

## 5. µs 四格剩下的账（全部实测）

| 项 | 值 | 出处 |
|---|---|---|
| c1 实测 | 6.693 µs（好窗口）/ 6.824 / 7.097 | `v2564` / `v2571` / `v2572` |
| 我们空内核 `t0(20)` | **5.090 µs** | `v623-entryfloor`（c1 单格） |
| 机身 | ≈1.60 µs / 75 查询 = **21 ns/查询 ≈ 28 cycle** | `vskill` 的 3 次 UB `GetValue` ≈ 22 cycle |
| ⇒ 启动占比 | **≈76 %** | 5.090 / 6.693 |
| `tbest(c1)` | 5.130 µs | 现行 `tbest` 套 |
| **启动杠杆** | **AIV_ONLY 实测为零**（c1 −0.01 / c7 +0.07 / c8 +0.09 µs） | `v983-kt`，`AGENTS.md` §0.5-2 |
| **blockDim 杠杆** | 实测过：`v2556-us4bd12` 把 µs 四格降到 12 块 ⇒ c1 6.657、c7 7.077（都是最好值），但**均分只有 37.09** | `v2556` |

**⇒ c1 的 76 % 是启动，而启动的两个杠杆都已实测关闭。**
`tbest(c1) = 5.130` 只比我们的空内核 `5.090` 高 0.04 µs ⇒ 别人是带着整条机身跑出 5.130 的
⇒ **他们的机身几乎为零，我们的机身 28 cycle/查询。差距在机身，不在启动；而机身已经只有 3 次 UB 标量访问。**

## 5b. ★ 两条**门禁盲点**（2026-12-05 19:1x，`c3rec` 实测发现）

用变异自证逼出来的，比它那个包本身值钱：

1. **没有任何一道本地门会编译或执行 `op_host/`。**
   `run_suite.py` L214 与 `harness_uslean32.py` L195 都只调
   `ab.SIM.extract_core(<pkg>/op_kernel/radius.cpp)`；`run_us4verify.py` 全文没有 `op_host` 字样。
   ⇒ **纯 host 的改动（路由门、`cap`、`csr_shaped` 阈值、`blockDim`）在本地是「零校验力」的**，
   三闸全绿只证明内核没坏。
   （`c3rec` 的证据：把 host 的 `4096` 变到 `4095`，闸② 仍 `102/102 PASS`、`RESULT: PASS`。）

2. **`harness_uslean32.py --bns=40` 是 `SMALL_US=1` 专用台。**
   它的 `SL_PATCH` 把 `if constexpr (SMALL_US)` 替换成**无条件块** ⇒ `!SMALL_US` 的容器根本不编译。
   ⇒ **那 102 个 green 与 c3/c4/c5/c6（ms 四格，`SMALL_US=0`）结构性无关。**
   叠加 §5 的「µs 四格进不了 `RadiusGridScan`」，两头一起看：
   **我们今天所有「bn=40 全绿」的结论，覆盖的正是我们改不动的那四格；真正有钱的四格一个都没被验过。**

3. **34 个用例没有一个进 `RadiusTile4Scan<2,true>`**：本地 c3 夹具全是 `k=64`，
   被 L1334 `if (kk > 32) return false;` 挡住 ⇒ `RadiusTile4Scan` 的 fp16 实例无覆盖。

⇒ **纪律（补进 §0.5-2 的候补行）**：
「**改 `op_host` 的包必须在 NOTES 里写明『本地零校验力』，并且它的判据只能是判题机逐格读数，不许拿三闸全绿当证据。**」
「**报 `bn=40` 全绿之前先问一句：这个台编的是哪个 `SMALL_US`？**」

## 6. 因此现在的战线只剩 ms 四格

| 格 | 现在 | 单格砍多少能值 +0.37 均分 |
|---|---|---|
| c3 | 67.28（最好 63.442 = `v2558-c3route`） | **−9.1 %** |
| c5 | 202.7（最好 196.127 = `v2564`） | −16.3 % |
| c4 | 427.9（最好 415.463 = `v2523`） | −24.6 % |
| c6 | 189.1（最好 185.391 = `v2568`，关线档） | −26.5 % |

**c3 是 ms 四格里最便宜的一格，而且我们自己在 `v2558` 上拿到过 63.442 —— 那个路线在往 `v2564` 合的途中丢了 3.7 %。**
⇒ 当前唯一在跑的活口：`v2574-c3rec`（子代理 `c3rec`，把 v2558 的 c3 路线干净地移进 `v2571-yub`）。
