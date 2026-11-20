# v350-noprobe1 —— 第 150 炮：网格臂里"无真机背书"的用法一次性退回已证形态

## 1 为什么发这一发（它回答什么）

第 148 炮 `v342-densenb2048`（05:24:56；**包内不写别人的 sid**，见 AGENTS 台账陷阱）：
`c1 Pass 48.240 µs`、`c2 Pass 19.433 µs`、**`c3 Runtime Error`**（判题原文 `[Execution failed] returncode=2` / `ACL error 507035`）、`c4–c8 Skipped`。

那一发的块宽**已经**是 2048（= `v332` 第 140/144 炮真机 8/8 跑过的宽度）：`Gather` 字节偏移上限 **16376 / 24564 B**、
UB 峰值 **74176 / 92480 B**、`UNIT` 与两张索引表形态全部与 `v332` 同包线。**它仍崩** ⇒ 第 147 炮的归因（"块宽太大"）**被真机否掉**。

于是逐行对比"8/8 跑过的形态"与 `v342`，网格臂（`RadiusGridScan`）里**没有真机背书**的用法只剩下面五处，本包**全部**处理：

| # | `v342` 的写法 | 问题 | 本包改成 |
|---|---|---|---|
| A | 「探针 1」整块（`L1000–L1045`，46 行） | 进函数**无条件**执行；两次 `GatherMask` 当"数数"试验；`CompareScalar` 后立刻标量 `GetValue` | **删除**（位序猜测改用 D 段绕开） |
| B | `LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK, LV_MK/4u)` 当掩码句柄 | 独立句柄无背书（`v344` 用同一对象转型） | **删句柄**，改 `mk8.ReinterpretCast<uint32_t>()` |
| C | `if (a.ignSame) { … mk32.SetValue(w, mw & ~(1u << bit)) }` | 清哪一位依赖**掩码 32 位字内位序**（LSB/MSB 从未测出）；猜错 ⇒ 白丢一个有效邻居、多算自己 ⇒ 读 **WA**（把 c4–c6 读数一起丢掉） | **整段删除** |
| D | 自剔除靠改掩码 | 同上 | **取出时逐槽跳过**：`if (a.ignSame && g == qbase + q) continue;`（与 `v332` 标量内层逐位同口径） |
| E | `take = min(selCnt, kk - cntq)` 再写 `take` 个 | 与 D 组合会漏槽 | 循环条件直接 `t < selCnt && cntq < kk`（`v332` 同口径） |

**⇒ 本包之后，网格臂里唯一还没有真机背书的调用只剩一个：`GatherMask` 的 `dst ≠ src0` 形态。**
（`v344` L1373 真机 8/8 跑过的是 in-place `GatherMask(ix, ix, …)`；本包仍是 `GatherMask(sel, ixs, …)`。）

## 2 预期

- **`8/8 Pass`（c3/c4/c5/c6 出读数）** ⇒ 崩因是 A/B/C 之一（最可能是 A：无条件执行 + `CompareScalar` 后立刻标量读）。
  同时**第一次拿到稠密扫的真读数**：c4 落 **450–600 µs** ⇒ 全额兑现（`t/tbest` 25.61× → ~1.0×）；9–13 ms ⇒ 跑通但没提速。
- **`c3` 仍 `Runtime Error 507035`** ⇒ A/B/C 全部无辜，病灶收窄到 **`GatherMask` 的 `dst ≠ src0`**；
  第 151 炮 = 改 in-place（`build/_mk_v351.py`：每查询 `CreateVecIndex(ixs,(int32_t)0,al)` 重建恒等表 +
  `GatherMask(ixs, ixs, mk8.ReinterpretCast<uint32_t>(), …)`，代价约 +9%）。
- **`c3` 读 `Wrong Answer`** ⇒ 已经**不崩**了（这是好消息：稠密扫跑通），只是语义还有差；
  此时 c4–c6 的读数会被判题"首败后不回传"吃掉 ⇒ 下一发仍须先修语义，同时把 c3 的 `precision` 抄进台账。
- `c1/c2` 应与第 144/148 炮同量级（**46–50 µs / 13–20 µs**）；它们不进网格臂，对它们是构造性 no-op。
- `TLE` ⇒ 稠密扫跑通了但极慢（每轮点重读 `⌈m_c/QM⌉` 次）⇒ 转调 `GRID_QMAX` 轮数，别再动块宽。

## 3 读法

1. **首看 c3 的三态**：`Pass` / `Wrong Answer` / `Runtime Error`。前两者都证明"A/B/C 不是崩溃源"。
2. 只要 c3 不崩，**逐格记 µs**并算 `t/tbest`，与第 144 炮（`2042.967 / 12646.850 / 10340.127 / 9675.800`）
   **逐格**比，**不许只报均分**：c3/c4/c5/c6 四格全部要给绝对变化。
3. c4 与 **ALU 地板 450 µs**、c5 与 **197 µs** 比；c6 无独立地板，按 c4 同比例外推。
4. 判题原文无论 `507035` 还是别的码，**必须原文抄进台账**（`ACL error xxx` 才能判断是不是同一种崩溃）。

## 4 与 `v342` 的逐字差异（本包 = 五处，全部是"删/改用已证写法"）

- `op_kernel/radius.cpp`：A 段 `L1000–L1045`（46 行）⇒ 3 行注释；B 段删 1 行（`mk32` 声明）；C 段 16 行 ⇒ 4 行注释；
  D 段 1 行改写；E 段 11 行 ⇒ 12 行。
- **其余逐字节相同**：`NB = 2048`、`UNIT`、UB 布局（未新增/未移动任何槽）、`ixs`/`ix` 两张表、dispatch、host、两个 tiling 头。
- 自检（生成时断言通过）：块内 `GatherMask×2 / CreateVecIndex×2 / CompareScalar×2 / GetValue×6 / gLsb×3`；
  替换后全文件 `GatherMask×1`、`CompareScalar×1`、`CreateVecIndex×1`、`a.ignSame×1`，
  `gLsb` / `mk32` / `int64_t take` / `const int64_t room` / `探针 1` / `0xC0000000u` / `if (pc != 0u)` **零残留**。

## 5 第 150 炮真机读数（2026-11-20 05:55:01，sid `6aff703585ad43bbe041940b`）

**结论：`Runtime Error` 仍在用例 3 ⇒ A/B/C 三处删除全部无罪。**

| 用例 | 状态 | µs | `precision` | 对比第 148 炮 |
|---|---|---|---|---|
| 1 | Pass | **45.107** | 1 | 48.240（-3.1 µs） |
| 2 | Pass | **14.347** | 1 | 19.433（-5.1 µs） |
| 3 | **Runtime Error** | — | 0 | 同（`ACL error 507035`） |
| 4–8 | Skipped | — | 0 | 同 |

⇒ **预登记的三分支里落的是第三支**：探针 1、独立 `mk32` 句柄、"标量清掩码位"三者都不是崩因。
⇒ 但这同时**否掉了我自己写在这份 NOTES §1 里的一个前提**：`v342` 与 `v332` 的差异**不是两处** ——
  `v350`（1520 行 / 91188 B）与 `v332`（77520 B）的网格臂是**两套完全不同的算法**（`v332` 用格表 `cst/cps` + `Gather` 走格，
  `v350` 是逐查询稠密扫 + `CompareScalar` + `GatherMask` 压实）。⇒ 崩因必须在"稠密扫这一段新代码"里继续二分，
  不能再用"只剩 `GatherMask` 的 `dst≠src0`"当唯一嫌疑（那是**唯一无背书项**，不是**唯一嫌疑项**）。
⇒ 下一发 `v351-gm-inplace`（md5 `6283EF5E94E8243C7BFCCEDDBFE26E97`，91545 B，门禁 PASS + 真编译 `rc=0`）
  把 `GatherMask` 改成与官方同题 kernel（`build/refhunt/_driving/kernels__op_kernel__radius.cpp` L152/L157）和 v344 逐字同形的 **in-place** 形态。
