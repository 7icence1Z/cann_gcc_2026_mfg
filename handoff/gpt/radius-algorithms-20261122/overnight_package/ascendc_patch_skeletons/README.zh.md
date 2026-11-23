# AscendC patch skeletons（待真机编译）

这些文件把两条优先路线拆成接近 AscendC 的 kernel 边界，但**不是 910B 编译/计时结果**。只定义数据流、workspace 和正确性门槛，避免把离线参考实现冒充平台通过。

## A. `radius_partial_topk.h`

`RadiusPartialTopK` 对每个 query 将 candidate tile 内的 `(squared_distance, index)` 保留为 `K+delta`，随后在 UB 中做确定性 merge。只有 tile winners 进入后续搬运，目标是减少 c3–c6 的全量候选写回。`delta` 必须满足实现的 merge 证明；默认 `delta=0` 仅在每个 tile 已保留至少 K 个局部最优且 merge 逐 tile 进行时安全。

## B. `radius_fused_distance_select.h`

`RadiusFusedDistanceSelect` 在同一循环中完成 GM→UB 搬运、距离累加、半径过滤、固定 K 选择和 OUTBIN 写回，不产生中间 distance tensor。K=1/2/4/8/16 可替换为专用 compare-exchange 网络，其他 K 使用 bounded insertion。

## C. `radius_segmented_write_combine.h`

每个 candidate tile 只向连续 scratch segment 写入 K 个 winners，后续 merge 只扫描这些 compact segments，避免全量候选写回。适合 c3–c6 的 W 路径，但需要平台确认 scratch 容量与 segment 生命周期。

## D. `radius_query_persistent.h`

query-major persistent worker 让固定 worker 连续处理 query batch，在 UB 中复用 candidate tile，并按 query 顺序直接写 K 个结果。它与 query-block reuse 不同之处在于 worker 生命周期和 query 调度固定，目标是降低反复 launch/GM 读写开销；收益必须通过同声明配对实验确认。

## 上机硬门槛

* 同 host declaration、同 fixture、同编译选项；
* OUTBIN 逐字节一致，距离相等时 candidate index 较小优先；
* NaN/负半径/`ignore_same`/尾块均通过 canary；
* c3/c4/c5/c6 采用配对中位数和 p50/p90/p99，不用单次最优值；
* 任意 kernel 失败立即回退 exact baseline，不改 main/Judge。

## 建议接入点

将 skeleton 放在现有 radius op 的 `Compute`/`ProcessTile` 边界，先只替换 c4–c6 的 W 路径。不要同时改 blockDim、host declaration 或 OUTBIN 编码，以保持单变量实验。
