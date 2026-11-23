# v634-flags2 —— 三处 `PIPE_ALL` 换定向旗（建在 `v633` 上）

**血统**：`v633-fillk64`。内核 md5 `7A3A7961E1A01F44A8C93191A3E7C5FE`。
唯一变量 = `RadiusGridScan` 活路径上三处全屏障 → 定向旗，**零数据改动**（与 `v625-flags` 同三处、同改法，
只是底座换成含向量铺底的 `v633`，好让两个机制可加）。

| 行 | 原来 | 现在 | 依据 |
|---|---|---|---|
| 表后 | `PipeBarrier<PIPE_ALL>()` | `SetFlag/WaitFlag<HardEvent::S_V>(0)` | 标量造表 → 向量 `Gather` 读表 |
| y/qct/qfl 后 | `PipeBarrier<PIPE_ALL>()` | `SetFlag/WaitFlag<HardEvent::S_V>(0)` | 标量写 → 向量读 |
| `GatherMask` 后 | `PipeBarrier<PIPE_ALL>()` | `SetFlag/WaitFlag<HardEvent::V_S>(0)` | 向量写 `sel` → 标量读 |

## 为什么现在打这一处（`v632` 探针刚判下）

| 段 | c1 µs |
|---|---|
| 块准备地板（`v624`） | 6.687 |
| **每查询链 + 命中 drain**（`v632` 9.333 − 6.687） | **2.646** |
| 落盘（2 次 `DataCopyPad` + 2 对旗） | **0.010** |

⇒ 落盘免费（`v628-padmerge` 线关闭）；**2.646 µs 全在每查询体**，而那几个同步点正坐在里面。
第三处（`GatherMask` → 标量读 `sel`）是**每查询一次**的全屏障：它不只等 V，还要等 MTE2/MTE3 上
还挂着的 tiling DMA 与原始点搬运 ⇒ 换成 `V_S` 只等向量 pipe。

## 预期与反证

- 预登记：c1/c7 **−0.3 ~ −1.0 µs**、c8 −0.2 ~ −0.8、c2 0（不进本函数）、ms 格 ±0.3%。
- **反证判据**：c1 + c7 合计 ≥ 0（即在噪声内没动或更慢）⇒ 屏障线关闭，不再发任何屏障类包；
  差额只能来自 `GetValue` 串行读本身（每查询 4 次）与 `GatherMask` 的固定延迟，
  下一步转向「把 4 次 `GetValue` 压成 1 次批量读」或「每查询一次 `GatherMask` 改成每块一次」。

## 门禁

`python -X utf8 -B build\_suite_vec.py v634-flags2` ⇒ **`RESULT: PASS (0 个用例不一致 / 共 29)`**。
同 `v625-flags` 的诚实声明：本地 shim 的 `PipeBarrier`/`SetFlag`/`WaitFlag` 只是计数器 ⇒
这条门禁对同步语义零信息，只证数据路径没动；真实风险靠「同文件 L619-620/L647-648 同形态旗已被 8/8 Pass 反复验证」。

sid：**未发**。
