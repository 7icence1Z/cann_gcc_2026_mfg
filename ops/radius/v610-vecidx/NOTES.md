# v610-vecidx · 造表：`ntab/2` 次标量 `SetValue` → `CreateVecIndex` + `Muls`

## 血统
基线 = `v599-bdms20`（榜上 29.19；内核 md5 `578a5f72d1078ab46483e2db7076e1da`，与 `v592-bdknob` 同一个内核；host = `v603-bxheadsafe` 那版 `92cb63a6…`）。
本包 = 基线整目录复制后**只改** `op_kernel/radius.cpp` 的造表段。

## 唯一变量（具体到行）
`op_kernel/radius.cpp` 的 `RadiusGridScan` 内：
- L1047 表改型 `LocalTensor<int32_t> ix`（原 `uint32_t`）：`Muls` 的 dst/src 必须同型。`Gather` 的第三参在 API 里是 `uint32_t`
  ⇒ 三个调用点（L1222–1224）加 `.ReinterpretCast<uint32_t>()` —— 纯类型双关，字节与语义零变化。
- L1119–1129 原「`ntab/2` 次 `ix64.SetValue(...)` 64 位并写」→ **`CreateVecIndex(ixi,0,ntab)` + `Muls(ix, ixi, DD*4, ntab)`** 两个向量原语；
  源槽 = `oIX`（v427 后已无消费者的空槽，64 B 对齐）⇒ 不新增 UB 布局、不动任何偏移。
- 删 `ix64` 声明（唯一消费者是旧循环）；`GatherMask` 的 src0 去掉多余的 `.ReinterpretCast<int32_t>()`。
- 另一处 64 位并写造表（L1522/1597，`RadiusRunRangeBlocked` 里的 `stb` 那版）**一字未动**。

## 为什么不是已封方向
- **不是** v157（`v365-vtab`，真机 case 1 RE）：那一发是 `ReinterpretCast<int32_t>` + int32 `Muls` 写进 `oIX` 槽。本包把目标表改型为 int32，
  但 `Muls` 仍落**同一个位置** ⇒ **RE 风险仍在**（我按 50% 估，不掩饰）。
- **不是** v355：那一发把 `CreateVecIndex` 当死代码**摘掉**（`ixs` 无消费者），从未执行过。
- `CreateVecIndex` 的真机先例只有 `v326-vecgate` / `v344-seggm-grid`（8/8 Pass），位置都在**向量门控臂内**。

## 预期增益 [UNVERIFIED]
造表账单：`n ≥ NB(=2048)` 时每核 1024 次 int64 `SetValue`，按 ENTRY_DECOMP 的 4.9 ns/次 ⇒ **~5 µs/核**。
吃这张表的判题格 = `c1/c3/c7/c8`（fp32/fp16 的 `!seg` 都进 `RadiusGridScan`；`c2` 是 `bx>1` 走 seg，**不进**本函数）。
若向量原语成立，量级预期：c1 9.885→~5.5（分 38.2→~55）、c7 10.258→~5.9（37.5→~54）、c8 7.278→~3.5（47.6→~63）、c3 109.2→~104（26.1→26.7）
⇒ **均分 +3~+6**（实际取决于各格 `n` 是否 ≥ NB，未知）。
**反证条件**：① 判题 RE（case 1）⇒ 该位置对向量原语有毒，回退到标量并写；② 8/8 Pass 但均分不动 ⇒ 造表不是真开销，"4.9 ns/次"模型作废。

## 门禁
`python -B build\_suite_vec.py v610-vecidx` ⇒ **RESULT: PASS（29 用例 0 不一致）**。
**真机未验**（用户 2026-11-23 11:5x 关机器）⇒ 本包只有本地 A/B 双列对拍，**没有** OUTBIN 逐字节对拍、没有真机 `rc=0`。这是本项目第一次在"无真机编译"的情况下发炮，风险自负。

## 台账
第 ? 炮，sid：未发
## 5. 判下（2026-11-23 11:41:43，sid `6b03b5f785ad43bbe08cdb93`）

**Runtime Error**：case 1 直接崩，后 7 格 `Skipped`，`returncode=2`，判题侧原文：
`[Execution failed] returncode=2 ... ACL error 507015`。拿不到任何 `time_us` / `precision`。

### 5.1 为什么崩 = 位置有毒，不是我的写法有漏
我原以为凶手是「计数没按 64 对齐」或「缺 `PipeBarrier<PIPE_V>`」。**两条当场都被排除**：
第 157 炮 `v365-vtab` 在**同一个位置**用的是**逐字相同**的形态，而它两个条件都满足：
`CreateVecIndex(ixw, int32_t(0), (int32_t)NB)`（`NB=2048`，64 的整数倍）+ `PipeBarrier<PIPE_V>()` + `Muls(ixw, ixw, DD*4, NB)` —— **照样 RE**。
反过来，同一段代码在 `RadiusVecGateScan`（向量门控臂）里 `v326-vecgate` / `v344-seggm-grid` **8/8 Pass**。
⇒ 口径与 AGENTS 一致：**`CreateVecIndex`/`Muls` 这两个 API 可用，"`RadiusGridScan` 的造表位置"有罪**。
该位置累计 **5 发 0 成**：v157（int32 `Muls`）、v159（`Cast`）、v160（`ArithProgression<int32_t>`）、v365（vtab）、本节（v610）。

### 5.2 收益预估**作废**（比 RE 更该记的一条）
用 `ENTRY_DECOMP` 的真机单价 **8.4 ns/表项**重算（不是我在 §4 里用的 4.9 ns）：
`ntab = 2048` ⇒ 一核造表 ≈ **16.7 µs**；v429 的 64 位并写减半后 ≈ **8.5 µs**。
- **c3**（`n` 大）：8.5 / 109.2 = 7.8%，全免 ⇒ c3 26.1 → 28.3，**均分 +0.21**；
- **c1 / c7 / c8**（总时长 7–10 µs）：**2048 项本身就要 8.5 µs > 它们全格时长** ⇒ 它们的表最多几百项，
  造表**不是它们的病** ⇒ 收益 ≈ 0；
- ⇒ §4 里写的「均分 **+3~+6**」**作废**，正确量级 **+0.2**，**低于 +0.5 的发炮门**。

**⇒ 双重错误，我认：① 撞了一个已有 4 发证据封死的方向；② 收益高估 15~30×（用了没验证的单价 + 把"造表"当成了 µs 格的病）。**
**⇒ 连带结论：c1/c7/c8 的 6.0 / 6.4 / 3.4 µs 自造工时与造表无关，榜首 0.6–1.3 µs 的差距只能来自启动/装载/唤醒这类固定项。**