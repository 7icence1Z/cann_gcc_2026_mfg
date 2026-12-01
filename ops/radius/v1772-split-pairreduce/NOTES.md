# v1772-split-pairreduce —— `v1770-splitkey` + `v1771-d2-pairreduce` 合包

**状态：准备发炮（用户已授权合并 `v1770` + `v1771` 后发）。**

- 血统：基于 `v1765-c5-1pkt-fast`（四真机赢家合包：MTE2 前移 + Q=8 稀疏落盘 + c4 `10×8` + c5 动态 4096 单 packet），同时合入：
  1. `v1770-splitkey`：按 `SMALL_US = !wide_axis` 拆二维 `tiling_key`，物理隔离 µs 四格与 ms 四格（`.text` −31.4%）；
  2. `v1771-d2-pairreduce`：`RadiusGridScan<2, FP16>`（c2/c8/c3/c6）原地交错 `Duplicate(mask) + Sub + Mul + PairReduceSum<float>`，彻底消灭 `Gather` 解交错与 `ix` 字节偏移表。
- 两项改动完全正交（`tiling_key + op_host + RadiusRunRange` vs `RadiusGridScan<2>`），0 新增 UB。
