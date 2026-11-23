# c3–c6 W/GM traffic：新增三条路线（V2）

以下路线避开已有的 handle-only merge、bitmap 空槽、环形顺序写回、score-only refine、query multicast、dirty-range、局部 delta 索引和 write-budget fallback。

## V2-A：持久化跨 tile threshold protocol

**适用 shape**：c4–c6，`m` 大、K 小（K≤16），tile 数≥8，且 score 分布有明显 margin。

**核心**：为每个 query 维护单调收紧的全局 threshold。tile 先用只读 threshold 筛选，只有可能进入 top-K 的候选才写入 local buffer。threshold 更新采用两阶段协议：第一轮产生候选上界，第二轮在所有 tile 完成后执行 exact replay，避免竞态漏解。

```text
tau = +INF
for tile in persistent_grid:
    bound = cheap_tile_bound(tile)
    if bound >= tau: continue
    local = exact_select_under(tile, tau)
    publish(local)                 # bounded candidate stream
    tau = monotonic_kth_upper(local)
barrier()
if !proof_complete: exact_replay_all_tiles()
```

**W 来源**：不把每个 tile 的完整候选快照写 GM，只发布可能改善当前阈值的短流。**风险**：阈值更新时序、浮点边界、首轮 bound 过松。**门槛**：全相等 score、近阈值 `nextafter`、NaN/Inf，逐字节对照 exact baseline，并统计 `published_candidates / all_candidates`。

## V2-B：分段 radix-select 的寄存器/UB 流水

**适用 shape**：c3–c5，距离已量化为固定宽度 key（16/24/32 bit），K 中等（16≤K≤128）。

**核心**：不建立 `scores[m]` 或 `(score,index)[m]` 数组。按高位 radix 段扫描，片上只保存当前段计数和必要候选 key；确定目标段后丢弃其他段，再递归处理下一位。

```text
segment = all_keys
for bit_group in MSB_to_LSB:
    hist = count_digits_streaming(segment, bit_group)
    d = first_digit_containing_Kth(hist)
    segment = stream_filter(segment, digit == d)  # UB only
emit_exact_topk(segment)
```

**W 来源**：从写完整 score/index 数组加多次 global merge，变为每轮只写直方图和窄候选流。**风险**：量化 key 与原始浮点排序不等价、tie-break、hist spill。**门槛**：只有在 key 可证明保持 `(distance,index)` 全序时启用；对 `-0`、NaN、重复 score、最大 index 逐字节对照，否则回退 exact comparator。

## V2-C：重复候选 canonical-owner 消除

**适用 shape**：数据库存在重复向量，多个 tile 会产生同一全局 index 或同一 canonical record；c4–c6 的中间结构包含重复元数据。

**核心**：为候选生成稳定 `canonical_id`（由全局 index 或预先建立的 alias 表给出），每个 canonical 只允许 owner tile 发布一次；非 owner 只发布 `(distance,index)` key，不重复写冷字段和元数据。

```text
id = canonical_id(index)
if owner_tile(id) == tile:
    publish(score, id, cold_fields)
else:
    publish(score, id)              # key-only duplicate
global = exact_merge_by(score, index)
materialize_cold_fields(global)
```

**W 来源**：重复记录的冷字段和元数据只写一次，避免跨 tile 重复搬运。**风险**：canonical 映射成本、alias 表一致性、近重复不能错误合并。**门槛**：重复率 0/1/10/100%，同 score 不同 index，alias 变更；必须证明 canonicalization 不改变输出 index/tie-break，无法证明时禁用。

## 统一 gate

每条路线单独 patch，固定 host declaration、fixture、binary SHA。记录 GM read/write bytes、候选发布数量、fallback/replay 次数、c3/c4/c5/c6 的配对中位数及 p50/p90/p99。CPU 参考通过不等于 910B/NPU 实测。
