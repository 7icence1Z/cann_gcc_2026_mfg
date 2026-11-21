# v504-f2bucket —— F2：一维计数排序桶索引 + 保序修复（**生产包 / 判题候选**）

> sid = **未发**（本包从未发射，也没借用过任何别的炮的 sid）
> 全部时间与收益一律 `[UNVERIFIED]`：本仓**无 NPU、无判题额度**，本文只给"预期值 + 依据 + 反证条件"。
> 本地 `_suite_vec.py` / `f2ab.py` 只证**语义**，**不是性能证据**。
> 实现细节、逐项对照、预算表、错误日志见 [`build/research/f2/REPORT_IMPL.md`](../../build/research/f2/REPORT_IMPL.md)。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v468-mixaiv`（整目录复制，**只改 `op_kernel/radius.cpp`**） |
| 内核 md5 | `473BE1DA0185CCBD90AF6C8BBD6CC6F2`（v468）→ `04E7FBAA923312F77D79F74B91FB9EAE`（本包） |
| `op_kernel/radius.cpp` | 107 792 → **140 747 B**（+32 955 B，全部是注释 + F2 段） |
| `op_host/radius.cpp`、两个 tiling 头 | **字节未变**（零 ABI 变动、零 host 改动、编译 key 数不变） |

**唯一变量**：`op_kernel/radius.cpp` 里新增**一个带闸臂**（+ `#define V504_F2_OFF` 逃逸门，仅供本地 AB）：

```cpp
// radius.cpp:1896 附近（`RadiusRunRange` 的 fp32 单批向量入口内，`RadiusGridScan` 之前）
#ifndef V504_F2_OFF
        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
#endif
```

**它只增不替**：闸不过 ⇒ `return false` 且**一个字节的输出都没写** ⇒ 原地继续走 `v468` 的
`RadiusGridScan`/`RadiusScanQuery`，行为与血统包逐字节相同（`f2ab.py` 的 `C==D` 列就是这件事的仪器）。

## 2. 它做什么（一句话）

把 `[0,n)` 的点按 **x1 轴** 做**一维计数排序**分桶（桶宽 ≥ 1.001r ⇒ 任何命中必落在查询自身桶 ±1 的
三个桶里），查询期只扫这 3 段（实测 `cand/n` 中位 **0.051**）并用 **3 路归并**恢复 j 升序，
取前 K 个落盘；空槽 `(-1,-1)`、`ignore_same_index` 与血统包同口径。

保序（题面 L255「按扫描序取前 K」）的修复**不在查询期做**：建表期每 (桶,块) 段起点 8 元素对齐、
段尾填充槽投毒（`x0=1e18 ⇒ d2=inf`），段按块号排列 ⇒ **每桶天然是一条 j 升序序列**；
查询期只比较 3 个 run 头。修复成本上界见 REPORT §2.2（填充槽 ≤ 2688 个 + 建表期 ≤ 2.7e3 次标量，摊薄 ~1.1%）。

## 3. 为什么这不是已封方向

已封的是 **`v332-gridtile-fp32`（2 维 27 格网格桶）**：它死在「**每点 3 次 `GetValue` 标量复核**」
+ 「**每 2048 点重建**」+ 「54 次 `GetValue`/查询/轮」。本包三条全部反着来（REPORT §3 逐项表）：

| 已封的做法 | 本包 |
|---|---|
| 2 维 27 格，窗口 9 格 | **1 维 `ns ≤ 64` 格，窗口 3 段** |
| 每 2048 点重建 | 每核**一次**建完（`n ≤ 8000`, `nblk ≤ 6`） |
| 逐点标量 `GetValue` 复核命中 | **段内向量掩码位扫**（`CompareScalar` + 位操作），查询期**零逐点标量** |
| 每查询 54 次 `GetValue` | 约 13 次 |

另外三条**已判死、本包不碰**的方向（别混进来）：造表向量化（第 157 炮 RE）、
写端攒批三连（第 169–172 炮，`WRITEEND_CLOSED.md`）、`NB` 一刀切（第 169 炮）。

## 4. 预期增益与判据（`[UNVERIFIED]`）

**依据（本地实测，非性能）**：`f2ab.py` 探针列在 c4 反解形状（`n=5700, m=256, K=64, D=2, fp32, 单批`）
上读出 `cand/n = 0.051`（3 段合计 ~300 点 / 5700 点）、`H`（窗口内命中）= 0.2（r=1）/ 4.0（r=6）/ 91（r=30）、
`ns = 64`（r≤6）/ 14（r=30）。

**模型（`[UNVERIFIED]`）**：c4 反解 4360 cycle/查询，基线稠密全扫 `n·0.648 ≈ 3694` cycle/查询；
F2 换成 3 段 × 7 条向量指令 × ~300 lane ≈ 500–700 cycle + 归并/空槽填充（与基线同量级）
⇒ **1.4–2.0×**（c4：1572 µs → 800–1100 µs 量级）。

**判据（真机 devlab）**：
1. `bisheng` 编译 `rc=0`；2. c4 档形状 `OUTBIN` 与 `v468` **逐字节相同**（语义零漂移）；
3. `v504-f2count` 读回 `cand/H/ns`；4. c4/c5 档 median A/B。
- `cand/n ≤ 0.10` 且 `median ≥ 1.2×` ⇒ 继续（下一步松 `ns ≥ 8` 做扫频）；
- `cand/n > 0.30`（`ns` 落到 8–14 档）⇒ 上限 ~1.1×，**关闭 F2 线**（不调参）；
- `OUTBIN` 不同 ⇒ 语义 bug，先 `_suite_vec` + `f2ab.py` 复现，**不许发炮**。

**发炮判定：现在不该发。** 按模型 c4/c5 的均分增益 ~`+0.1~0.5`，落在 AGENTS「只发预期均分 > +0.5」的门槛
边缘；而 c5（fp16 + D=3）在本臂**结构性不可达**（no-op），c4 的真实 `n` 与 `r` 又都是反解值。
⇒ 本包的当前身份是**测量仪器**，先花 1 发额度读 `cand/H/ns`，再决定要不要发第二发。

## 5. 本地验证（0 额度，纯 CPU）

| 仪器 | 结果 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v504-f2bucket` | **PASS 0/29** |
| `python -X utf8 -B build\research\f2\f2ab.py` | **反例 0 条**；23 例中 10 例进臂、13 例原路；`A==B` 与 `C==D` 全 OK |
| `AB_MSB=1`（掩码位序换成 MSB-first → 走 `RadiusF2Rev32`） | **反例 0 条** |

⚠️ **门禁不是空跑**：`v504-f2count`（同一内核 + `F2_COUNT=1`）在 `_suite_vec` 上 **FAIL 4/29**，
四个格是 `n=256/2049`、`K=64/128`、`D=2`、fp32、单批 —— 它们**进臂**；本包在这 4 格上与 oracle 逐字节相同。
⇒ 29 格里确实有 4 格在打这条臂。

⚠️ **本地踩过的 5 个 bug 全在门禁全绿时存在**（含一个让整臂变 no-op 的遗留对账），
逐条见 REPORT §8 —— 读这份包之前先读那张表。

## 6. 边界 / 已知缺口

- 真机 API 名与语义（`GatherMask` 5 参数形态、`CompareScalar` 位序、`dp` 广播）**仍是 `[UNVERIFIED]`**
  （抄的是本仓 `docs/research/vector_api.md` 里真机跑过的形态，但 F2 是**新组合**）。
- 对 **c5 恒为 no-op**（fp16 + D=3 进不了闸）；对 c1/c2/c7/c8 恒为 no-op（K<64 或 D=3 或单批不成立）。
- `n > 8000` 或 `nblk > 6` 或单桶点数 > 2048 或 `ns < 8` ⇒ 交回老路（fail-closed，语义安全但无收益）。
- 本包**没有**任何 µs 读数；表里出现的所有 cyc/µs 都是模型值。

## 7. 复现

```powershell
python -X utf8 -B build\_suite_vec.py v504-f2bucket
python -X utf8 -B build\research\f2\f2ab.py
$env:AB_MSB='1'; python -X utf8 -B build\research\f2\f2ab.py
```
