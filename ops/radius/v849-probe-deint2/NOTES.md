# v849-probe-deint2

**纯加法仪器：把解交错 `Gather` 做两遍，测「一遍全量解交错」的精确价。未发炮。**

## 指纹

- 血统 `ops/radius/v810-rowdma2-nof2`（md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包 md5 `39CF78DD20BB11B65E33BAF616A6C195`，131807 B（+428 B）
- 生成 `build/cloud24_mk849.py`

## 唯一变量

`RadiusCellLoad`（L1470）的 `for (int d=0; d<DD; ++d) { Gather(...); }` **原样再来一遍**。

- 同一 `src`/`table`/`offset`/`count`，写回**同一个** `u.plane(d)` ⇒ 幂等 ⇒ `u.plane` 逐位不变
  ⇒ 输出逐字节不变 ⇒ 预期 **8/8 Pass、precision 全 1**。
- 有副作用的 intrinsic 调用，优化器不会消除。

## 这条读数决定的事

cells 臂（c4/c5 专用）每格都把**全部 n 个点**重扫一遍：每 slab 一次 `DataCopy` + `DD` 次
`Gather` 解交错 + 盒距离 + `DD+1` 次 `GatherMask` 压实。按 §0.1 的 1.5 cycle/lane 摊，
解交错值 c4 ≈ 68 µs（10%）、c5 ≈ 153 µs（49%）；但那个单价从未在大块连续 lane 上量过
（`v844` 刚证明 650 次标量 GM 读几乎免费 ⇒ 单价假设不可靠）。

- **贵**（`c4 +40 µs` 以上 ∧ `c5 +100 µs` 以上）⇒ 立项「交错态盒测」：每 lane 一份 `lo/hi` 广播向量，
  `clamp` 后平方，相邻两 lane 相加 ⇒ 盒测不再需要解交错（`Gather` 次数砍掉一半以上）。
  这是 c5 唯一可能的 20%+ 杠杆。
- **便宜**（各 < 15 µs）⇒ 解交错不是成本项，cells 臂的成本表要重画；同时说明 §0.1 的
  gatherb 单价不能外推到长 lane 段。

## 预登记判据

记 `Δ_c = c_本包 − c_v810`（同发窗口用 c1/c2/c3/c6 的中位数归一）：

- `Δ_c4 ≥ 25 µs ∧ Δ_c5 ≥ 60 µs` ⇒ **贵**，立交错态盒测。
- `Δ_c4 ≤ 10 µs ∧ Δ_c5 ≤ 25 µs` ⇒ **便宜**，本线关闭。
- 任何格 WA / precision<1 ⇒ 探针失灵（先查是不是 `PipeBarrier<PIPE_ALL>` 被挪动导致读写别名）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS（纯加法）。
