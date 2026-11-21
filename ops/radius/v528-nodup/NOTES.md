# v528-nodup —— 整块时那三条 `Duplicate(VEC_FAR)` 是死写，只在尾块才需要

- 血统：`ops/radius/v526-surowner`（**未发**，04:47 档）← `v511-f2cast`（第 511 炮，8/8 Pass，均分 **24.867**，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`）
- 本包内核 md5：`3C2D85E39D0B32410CC1866D5410590A`（111668 → **112001 B**）
- 本包 sid：**未发**
- 目标格：**c4**（fp32/D=2/K≥64，1342.9 µs，±0.02% 极可读）与 **c3**（76.280 µs，±2.4% 可读）

## 1. 唯一变量

块载入段（`RadiusGridScan`，`Gather` 之前）：

```cpp
Duplicate(c0, GRID_FAR, NB);
Duplicate(c1, GRID_FAR, NB);
if (DD == 3) { Duplicate(c2, GRID_FAR, NB); }
```
⇒ 外面套 `if (valid < (int64_t)NB) { … }`。`PipeBarrier<PIPE_V>()` 与后面三条 `Gather` **逐字未动**。

## 2. 为什么等价（不是"放宽语义"）

- 三条铺底的存在理由：`Gather(dst, raw, ix, off, nvu)` **只覆盖 `[0, nvu)`** ⇒ `[nvu, NB)` 必须预先留 `GRID_FAR`
  （它们是 `GRID_FAR = 1e30`，平方成 `inf`，永不进半径）。
- 整块时 `valid == NB` ⇒ `nvu == NB`、`al == NB` ⇒ `Gather` 覆盖整块、`CompareScalar` 的 `al` 也覆盖整块
  ⇒ **没有任何一条 lane 的最终值依赖铺底值** ⇒ 跳过它们，那些 lane 的值仍完全由 `Gather` 写定。
- 尾块（`valid < NB`）逐字走原路。
- 逐位可判：A/B 两列（定义/不定义 `RADIUS_HAVE_VEC`）在同一份用例上逐字节相等，
  而**用例里同时有整块和尾块**（`n=257/1025/2049/4097/16385` 全部除不尽 `NB`；`n=2048` 恰好整块）。

## 3. 预估与判据

| 项 | 数 |
|---|---|
| 省下的向量工作 | 3 条 × `NB/64` lane-step = 96（`NB=2048`）或 24（`NB=512`）≈ **150 cycle/整块** |
| c4 每查询 | ≈2045 cycle（2.55e6 cycle / 1248 查询/核），其中约 2.2 个整块 ⇒ 省 ≈330 cycle ⇒ **−16%** |
| 预估均分 | c4 **+0.10**、c3 **+0.3~0.6**（同机制，块壳占比更高） |

**判据**：c4 ≤ 1150 µs（−14%）⇒ 机制成立、留；c3 ≤ 71.5 µs（−6%）⇒ 同上；
c4/c3 都落在 ±1% 内 ⇒ 块壳里"铺底"这一项被高估了（或与 `Gather` 重叠），**关线**，别再加同类小改。
WA/RE ⇒ 立刻回滚 + 75 min 门（但对拍已 29/29 + burst 10/10，且不碰 DMA/屏障/写端 ⇒ 概率很低）。

## 4. 与已封方向的关系

不是"删 DMA"、不是"删屏障"、不是"改写端"、不是"向量化造表" —— 只是**不会再被读到的整块写入**。
`v381-nb512`（`NB=512`）与本包正交：它改块宽，本包只删死写。

## 5. 门禁

- `python -B build\_suite_vec.py v528-nodup` ⇒ **PASS 29/29**
- `python -B build\_run_v372_burst.py v528-nodup` ⇒ **PASS 10/10**
