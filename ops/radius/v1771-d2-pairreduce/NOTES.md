# v1771-d2-pairreduce —— `DD == 2` 原地交错 `Duplicate(mask) + Sub + Mul + PairReduceSum`（0 次 `Gather` 解交错）

**状态：`sid：未发`。基于纯净四赢家包 `v1765-c5-1pkt-fast`，在 `RadiusGridScan<2, FP16>`（直接覆盖 c2、c8、c3、c6 四个用例！）彻底消灭 `Gather` 解交错与 `ix` 字节偏移表。**

## 1. 血统与排重
- 父包：`ops/radius/v1765-c5-1pkt-fast`；`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与 `v940-c2vec` 逐字节相同；唯一改动文件 `op_kernel/radius.cpp`（LF-only，0 新增 UB）。
- 双表排重（`shotlog.tsv` + `shots_pending.tsv`）：`PairReduceSum` 交错域原地算 `d2` 在真机从未发过。
- API 出处：
  - `Duplicate` 逐 bit mask 模式：逐字照抄真机先例 `refs/others/code/op_kernel/pinv_dsl_compact.h:4`；
  - `PairReduceSum<float>` mask 连续模式：逐字照抄 CANN 910beta3 官方文档 `atlasascendc_api_07_0085.html`（Atlas A2 支持 `float`/`half`，`dstRepStride=1` 单位 128 B、`srcRepStride=8` 单位 32 B）。

## 2. 机制
- `DD == 2` 时，复用 `oC0+oC1` 作 `qvec[2*NB]`、复用 `oIX` 死槽用 6–8 条 `Adds<int32>` 造 `0..ntab-1` 恒等表 `ixi`（0 新增 UB，删掉 `ix64` 标量建表与 2 次 `Gather` 解交错）；
- 查询距离段：`Duplicate(qvec, yy0, maskEven)` + `Duplicate(qvec, yy1, maskOdd)` → `Sub(qvec, qvec, raw, 2*al)` → `Mul(qvec, qvec, qvec, 2*al)` → `PairReduceSum<float>(d2, qvec, al/32, 64, 1, 1, 8)` → `PipeBarrier<PIPE_V>()` → `CompareScalar`；
- 压实直接吃 `ixi`，消灭 `/ 8` 整数除法；`DD == 3`（c1/c7）保持原路。

## 3. `[UNVERIFIED]` 预期收益与预登记判据
- 预期 `[UNVERIFIED]`：直接砍掉 c2/c8/c3/c6 的 `Gather` 解交错墙与 `ix` 标量造表，预期 c2 `6.86 → ~5.5–6.0 µs`、c8 `7.33 → ~5.8–6.3 µs`、c3 `71.5 → ~45–55 µs`、c6 `389 → ~250–320 µs`，**若兑现，下一步立即推广到 `RadiusCellLoad/Exact` 攻克 c4 `559 µs`**！
- 预登记判据：8/8 Pass 且 c2/c8/c3/c6 中至少两格显著提速（>10%）为架构突破成立；若 `PairReduceSum` 编译报错则按编译日志调签名。
