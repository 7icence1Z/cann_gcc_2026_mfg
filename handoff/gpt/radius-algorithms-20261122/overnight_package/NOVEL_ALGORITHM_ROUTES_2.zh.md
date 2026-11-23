# 第二批新 exact 算法路线

以下路线避开已有 14 variants，以及 radix-select、stable-compaction、loser-tree、pivot residual、lane-interleave。收益仅待 910B 真机验证。

## N6：cache-oblivious 递归选择树

把候选区间递归二分，叶节点用固定小 K selector，内部节点只合并两侧各自的 K 个 winners。递归顺序采用较大子树优先并在 UB 中复用同一 merge buffer，避免显式构造完整多级 workspace。与已有 hierarchical partial top-k 的区别是：它是 cache-oblivious 的二叉递归布局，不依赖固定 tile/cluster fan-in，也不需要全局 cluster 中间数组。

- 适用：c4–c6，候选数 m 很大、GM workspace/搬运占主导。
- 改动面：新增 `select_tree(begin,end,K,scratch)`，叶节点和内部节点都使用同一 exact `(distance,index)` comparator。
- 风险：递归深度、scratch alias、非 2 的幂次候选数；采用固定最大深度和显式 fallback。
- 验证：m=0/1/非 2 次幂、K=1/K=m、全重复距离、随机 NaN/±0；输出与平面 reference 逐字节一致，检查 scratch canary。

## N7：方差排序的 exact 维度早停

对每个 database tile 预计算维度方差/绝对幅度排序，并固定该排序用于距离累加。先累加最有区分度的维度；当当前部分和已经大于本 query 的第 K 阈值时，剩余维度无需计算。为保证 exact，只有“严格大于阈值”才能早停，等于阈值或含非有限值必须完整重算。它不是普通 cheap lower bound，而是通过离线/host 统计选择维度执行顺序，提高早停触发率。

- 适用：c3–c5，K 小且距离分布有明显 margin。
- 改动面：tile metadata 增加 `dim_order[]`，distance kernel 增加 threshold checkpoint 与完整计算 fallback。
- 风险：维度排序元数据成本、阈值随 tile 变化、浮点累加顺序改变；提供 canonical order 模式用于边界复核。
- 验证：高/低方差反例、所有距离相等、阈值恰好相等、NaN/Inf；对每个早停结果用 canonical full recompute 对拍，任何不一致禁用该 tile 路径。

## N8：Morton（Z-order）query/database 访问遍历

将 query-block 与 database tile 的二维坐标映射为 Morton code，按 Z-order 遍历，令相邻 query/tile 在 UB/片上缓存中保持更高时空局部性。选择和 comparator 不变，只改变 GM 访问顺序与 scratch 生命周期；每个 query 的输出仍按原始 id 做 deterministic scatter。与已有 tile-major/SoA 布局不同，本路线不重排数据格式，仅重排访问轨迹，可在不改 host 数据布局时验证。

- 适用：batch 多 query、c3/c4 受 GM latency 影响且 tile 复用明显。
- 改动面：增加 Morton index iterator 与边界 mask；保留 row-major fallback。
- 风险：非方形网格、尾块、cache alias、输出乱序；所有输出写入 query-id 显式槽位，禁止依赖执行顺序。
- 验证：batch=1、质数尺寸、非整 tile、乱序 query id；逐 query OUTBIN/tie-break/canary 对拍，并用相同 launch 配置比较 GM 访问统计。

## 统一验证门槛

每条路线先 CPU exact/reference 对拍，再由用户 runner 在同 host declaration、同 fixture 下测 c3/c4/c5/c6 的配对中位数。任何 OUTBIN、tie-break、非有限值或 canary 差异立即回退，不以单次 min 证明收益。
