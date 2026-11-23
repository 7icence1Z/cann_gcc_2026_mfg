# 新算法路线（避开既有 36 点）

本文件只提出尚未出现在 `CANDIDATE_MATRIX.zh.md` 的路线。所有收益均为待 910B 真机验证；CPU 参考实现只能验证 exact 语义。

## N1：浮点有序键的 radix-select

**适用**：c4–c6、`m` 大且 K 小/中等，距离为 IEEE754 float。

把 `(distance,index)` 转成可排序的无符号整数键：对有限 float 做 sign-bit flip，负数整体按补码反转；index 作为低位 tie-break。按 4 bit/8 bit 做局部 histogram 和 prefix-sum，仅保留包含第 K 个元素的桶，然后对该桶递归。与 bitonic/heap 不同，它避免比较网络和全量候选搬运。

- 改动面：新增 `radix_select_exact(score,index,K)`，输出阈值后再单次扫描收集等于阈值的 index。
- 正确性风险：NaN、`-0/+0`、非有限值及 index 位宽；必须先复刻现有 comparator 的语义，不能直接使用硬件 totalOrder。
- 验证门槛：随机/对抗 32-bit float（含 NaN payload、±0、重复距离）逐字节 OUTBIN；K=1、K=m、K>m；失败自动回退现有 exact 路线。

## N2：分段 stable-compaction + 单次 scatter

**适用**：c3–c6，候选有效率低、存在 OUTBIN 空槽或过滤标记时。

每个 tile 先以 bit-mask 标记“可能进入 top-K”的候选，使用分段 prefix-sum 在 UB 内压紧 `(score,index)`，只把压紧后的连续段写回 GM；global merge 完成后按原始槽位一次 scatter。它不改变选择算法，只消除无效候选的写放大和多次 pack/unpack。

- 改动面：tile writer 增加 `mask→exclusive_scan→compact`，保留原始 slot id 以恢复 OUTBIN。
- 风险：prefix-sum 边界、跨 tile 顺序以及 sentinel 槽位；任何不确定时写入 shadow buffer 并走旧 writer。
- 验证门槛：有效率 0%、1%、50%、100%，跨 tile 的 slot 乱序、空输入和 canary；比较 OUTBIN 逐字节与旧 writer。

## N3：固定 fan-in loser-tree merge

**适用**：c4–c6，已有 local winners 但 merge fan-in 较高。

将各 tile 的已排序 K-list 视为有序流，使用固定 fan-in loser tree（胜者路径缓存）做 k-way merge。每次只更新从叶到根的一条路径，避免通用 heap 的随机访存；tie 使用 `(distance,index)`，树形结构固定以保证 deterministic。

- 改动面：新增 `merge_loser_tree(lists, K)`，K=4/8/16 编译成固定路径；不改变 local selection。
- 风险：列表为空、重复 index、NaN comparator；必须用 sentinel 作为最大键且禁止 sentinel 进入输出。
- 验证门槛：不同 fan-in、空 list、全相等距离、反序 index；与 CPU stable merge 逐字节比对，失败回退 heap/旧 merge。

## N4：共享 pivot 的 exact 残差分解

**适用**：c3–c5，多个 query 共享同一 database tile，D 较大。

为每个 tile 选一个固定 pivot 向量 `p`，预计算 `||x-p||²` 和 query 的 `||q-p||²`。距离展开为 `||q-x||² = ||(q-p)-(x-p)||²`，在同一 tile 内复用已加载的 `(x-p)` 分块；不做近似或量化，最终仍用 exact FMA 累加。与普通 query-block reuse 的区别是缓存的是中心化残差和其范数，减少每个 query 重复的原始向量转换/加载。

- 改动面：新增 tile-prep 阶段和 residual microkernel；pivot 由首个向量或固定均值产生，必须在 host declaration 中固定。
- 风险：减法造成额外舍入，可能改变边界 tie；提供“原始距离重算”边界模式，只有 margin 足够时才启用残差快路。
- 验证门槛：高相似/高抵消向量、D 非对齐、重复距离；任何 comparator 边界差异立即 exact 原始路径。

## N5：跨 query 的 lane-interleaved reduction

**适用**：batch query≥4、D 中等，c3/c4 受 launch/同步开销影响。

一个 kernel 内将相邻 query 映射到不同 lane，数据库 tile 只加载一次，按 `q_id` 分组做交错 FMA 和局部 top-K；通过固定轮询顺序避免单 query 的 reduction 顺序变化。与 candidate batching 不同，本路线不共享候选缓冲，而是共享 database load 并将 reduction pipeline 化。

- 改动面：`query_lane = lane % Qpack`，每个 lane 保存自己的 K 状态；Qpack 仅取 2/4/8 三个编译变体。
- 风险：寄存器压力、尾 batch、不同 query 的 NaN/OUTBIN 隔离；任一 query 溢出时按 query 单独回退。
- 验证门槛：batch=1/2/4/8/非整倍数，随机 shape 及 query 间强烈不平衡；逐 query OUTBIN/tie-break/canary 全通过后才允许上机计时。

## 统一 stop/go 规则

每条路线只做单变量 patch；先跑 CPU exact/reference 和 canary，再由 910B runner 在同 host declaration、同 fixture 下比较 c3/c4/c5/c6 配对中位数及 p50/p90/p99。任何 OUTBIN、tie-break 或 workspace 差异立即停止，不以一次 min 作为收益证据。
