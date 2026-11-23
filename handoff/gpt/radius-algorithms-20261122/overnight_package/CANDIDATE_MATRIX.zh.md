# 36 个可提速点与最小 patch 规格

以下是可直接拆成平台单变量 A/B 的规格，不含收益承诺。每项都必须以 exact fallback 保底。

|#|提速点|主要作用域|最小改动|主要风险|
|-:|---|---|---|---|
|1|tile-local K+δ|c4-c6|tile 内保留 K+δ 后 merge|截断丢候选|
|2|两级 local→cluster→global|c4-c6|增加 cluster merge|workspace/证明复杂|
|3|distance-select 融合|c3-c6|取消中间 distance tensor|精度/寄存器|
|4|K 专用插入网|K≤16|固定 compare-exchange|spill|
|5|bitonic K=8/16/20|固定 K|编译期展开|tie 顺序|
|6|平方距离延迟 sqrt|所有|最终 K 才转换|语义差异|
|7|norm/scale 预计算|D 大|复用 query/database norm|舍入|
|8|block threshold broadcast|c4-c6|共享 kth 阈值|过早剪枝|
|9|cheap lower bound|D 大|先 bound 后精算|边界召回|
|10|pair-key comparator|所有|`(distance,index)` 一次比较|NaN/-0|
|11|直接 OUTBIN writeback|c4-c6|取消 reorder/pack|stride/endianness|
|12|冷/热字段拆分|c4-c6|中间结构只留 score,index|补字段遗漏|
|13|index/score 压缩|候选缓冲|受限宽度存储|溢出|
|14|query 放 UB/L1|多 query|tile 内复用 query|占用冲突|
|15|query-block reuse|batch|共享候选加载|输出隔离|
|16|candidate batching|batch>1|多个 query 同时算|occupancy|
|17|SoA/tile-major layout|D 大|lane 连续读取|重排成本|
|18|D 对齐 padding|常见 D|尾部单独 kernel|覆盖率|
|19|tail 专用 kernel|尾块小|主循环无 mask|额外 launch|
|20|UB double-buffer|c4-c6|DMA/compute overlap|barrier|
|21|chunk reduction|距离累加|减少 spill|归约顺序|
|22|只在 tile 边界同步|c4-c6|减少 barrier|跨组可见性|
|23|subgroup local reduce|选择阶段|一次写 shared/UB|平台 primitive|
|24|branchless inner loop|固定 shape|移出 per-element if|NaN 分支|
|25|compile-time shape|固定 D/K/m|constexpr stride/bounds|variant 爆炸|
|26|restrict/alignment|固定布局|提示 no-alias|别名假设|
|27|workspace 生命周期复用|中间缓冲|复用同一 UB/GM|覆盖时序|
|28|persistent kernel|多 tile/batch|摊薄初始化|fairness/occupancy|
|29|grid-stride tail|尾块|统一循环|小尾块反而变慢|
|30|K=1/2 argmin path|小 K|专用 reduction|tie-break|
|31|K≈m full-reduce path|高 K/m|避免 heap|选择边界|
|32|选择性重算|低复用|不存 distance matrix|算力/带宽 tradeoff|
|33|粗量化 prefilter+exact refine|分布有 margin|低精度预筛|召回风险|
|34|软件 cache candidate blocks|重复候选|缓存 tile|容量/一致性|
|35|postprocess fusion|有后处理|合并 normalize/remap|语义差异|
|36|shape-signature autotune|多 shape|缓存 tileD/merge fan-in/prefetch|只可用真机数据|
|37|tile AABB 下界|c4-c6、半径稀疏|tile 前计算逐维 AABB 下界并安全跳过|NaN/边界下界错误|
|38|K-way winners merge|c4-c6|每 tile 保留 winners 后 heap merge|tile winner 截断证明|
|39|duplicate-query cache|batch 中重复 query|按 query bytes memoize exact 结果|ignore_same 下标语义|
|40|predicate compaction|候选稀疏|先 mask/gather 再 select/writeback|mask/stride 与 NaN|
|41|query strip-mining|多 query batch|candidate-major 加载并服务 query strip|query 间隔离/寄存器压力|
|42|dimension-outer SoA|D 中等且布局稳定|维度外循环累加，减少地址计算|累加顺序/NaN|
|43|bbox tile prune (float64 bound)|c3-c6、半径稀疏|用保守 float64 AABB 下界跳过 tile|下界/NaN 边界|

## 统一平台交付门槛

- 同 host declaration、同 fixture、同 binary SHA；只改一个变量。
- `OUTBIN` 逐字节相同，含 sentinel、空槽、跨 tile、NaN/边界输入。
- tie-break 必须是无 epsilon 的 `(distance,index)`，并单测 `-0`/非有限值。
- canary、workspace 上下界和尾块均检查；失败立即 exact fallback。
- c3/c4/c5/c6 用配对中位数及冷/热分列，不能拿一次 min 冒充收益。
- 任何平台数据必须由用户真机 runner 产生；本包的 CPU PASS 仅证明参考语义。

