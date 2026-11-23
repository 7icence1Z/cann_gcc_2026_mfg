# c3–c6 W 降低：新增可证伪路线（不重复既有 36 点）

本文只提出减少中间结果写回、候选搬运或工作区流量的路线。所有路线都必须保留 exact fallback，收益数字留待 910B runner 测量。

## W1：分层候选句柄（handle-only merge）

**适用**：c4–c6、tile-local top-k 已启用且候选结构含冷字段。

**想法**：local 阶段只输出 `(score,index,tile_id,slot)` 16B 句柄；global merge 需要完整向量/元数据时再按最终 K 个句柄 gather。禁止把整条候选记录写入 GM。

```text
for tile:
    h[tile] = local_topk(score, index, tile_id, slot)  # handle only
global_h = merge(h[0:n_tile])
for k in 0:K:
    out[k] = gather_cold_fields(global_h[k])
```

**收益来源**：中间 W 从 `record_size * candidates` 降为 `16B * winners`。**风险**：slot 生命周期、跨 tile 索引重建。**门槛**：随机 tile 数/重复 index/尾块，OUTBIN 逐字节一致；canary 检查 gather 越界。

## W2：bitmap/区间化空槽编码

**适用**：候选槽位大量为空或 K 小于固定输出宽度的 c4–c6。

**想法**：不为每个空槽写 score/index sentinel；每个 tile 写一个 occupancy bitmap 与紧凑 winners，最终 kernel 扩展为原有 sentinel 格式。

```text
mask = 0
packed = []
for j, cand in enumerate(local):
    if cand.valid:
        mask |= 1 << j; packed.append(cand)
write(mask, packed)                 # one bounded record
expand_to_outbin(mask, packed, out)  # exact sentinel placement
```

**收益来源**：空槽写流量由 `O(tile*K)` 降至 `O(tile + winners)`。**风险**：mask 位序、非对齐写、NaN 被误判 invalid。**门槛**：全空/半空/全满、NaN/-0、跨 32/64 位边界 fixture；与旧 OUTBIN 比较。

## W3：单生产者顺序 OUTBIN 环形缓冲

**适用**：输出 tile 顺序固定、当前存在 selector→reorder→writeback 多次 GM 往返。

**想法**：每个输出 shard 分配固定环形 buffer；selector 直接产生按最终 key 排序的短记录，DMA 只在 buffer 满或 shard 完成时顺序刷出。

```text
ring = ub_alloc(R)
for cand in stream:
    ring.push(cand)
    if ring.full(): dma_burst_outbin(ring); ring.clear()
if ring.size(): dma_burst_outbin(ring)
```

**收益来源**：消灭 reorder 临时矩阵与随机小写。**风险**：环形 flush 次序、尾部 barrier。**门槛**：R=1/2/4、非整除 shard、抢占/多 query；检查 DMA 区间不重叠。

## W4：双阶段 score-only→index refine

**适用**：c3/c4 中 score 计算占主导、最终仅需少量 K 个 index。

**想法**：第一阶段只保留每 tile 的 K 个 score（不写 index/冷字段）；第二阶段仅对入选 score 的候选回读并恢复 index，再按 `(score,index)` 做 exact tie-break。该路线与 norm precompute/延迟 sqrt 不同，核心是减少候选索引写回。

```text
scores = tile_select_scores(x, q, K)
ids = refine_ids_only(x, q, scores)  # bounded reread
emit(pair_key_sort(scores, ids))
```

**收益来源**：中间 index/元数据 W 减少；**风险**：重复计算与 score 相等时候选集合不完整。**门槛**：构造大量相等 score、重复向量、NaN；若候选集合不能证明覆盖 exact tie-break，强制 fallback。

## W5：跨 query 的 read-once candidate multicast

**适用**：batch 内多个 query 共享 database tile，且 query 数 ≥ 4。

**想法**：一个 loader 将 candidate tile 读入 UB/片上缓存，随后按 query lane multicast；各 query 只写自己的 K 句柄区，禁止共享输出区。

```text
tile = load_once(db_tile)
for qblk in query_block:
    scores = distance(qblk, tile)
    local[qblk] = select(scores)   # disjoint write ranges
```

**收益来源**：database tile 的 GM read/W 被 query 数摊薄。**风险**：缓存容量与 query lane 隔离、barrier。**门槛**：batch=1/2/4/8，输出地址 sanitizer，验证不同 query 不串写。

## W6：可证明的 dirty-range writeback

**适用**：迭代 selector 仅少数槽位发生变化。

**想法**：维护每个 tile 的 dirty bitset，仅回写被更新的 score/index 槽；最终结束时一次性补齐未写 sentinel。与 occupancy bitmap 不同，本路线服务于“重复迭代中的局部更新”。

```text
dirty = 0
for cand in tile_stream:
    j = replace_if_better(heap, cand)
    if j >= 0: dirty |= 1 << j
write_slots(heap, dirty)
```

**收益来源**：迭代写回从每候选一次降至每 dirty 槽一次。**风险**：dirty 位与 heap 重排不同步。**门槛**：更新率 0%、1%、50%、100%，验证每个槽最终只出现一次合法值；失败则全量写回。

## W7：分片压缩索引（局部基址 + delta）

**适用**：候选 index 在 tile 内连续或近连续，且 index 宽度为 32/64 bit。

**想法**：每 tile 写一个 32/64 bit base，winner index 仅写受限宽度 delta；解码后恢复原 index。不同于一般 index 压缩，这里只对局部坐标编码，跨 tile 合并不改变语义。

```text
base = tile_first_global_index
delta = winner.global_index - base
assert 0 <= delta < tile_span
write(base, delta)
```

**收益来源**：中间 index 写宽度减半或更低。**风险**：tile_span 溢出、负 delta、跨 tile tie-break。**门槛**：最大 tile、乱序 index、边界 delta=0/max，逐字节 OUTBIN 对照。

## W8：写回预算触发的 exact fallback

**适用**：任一路线可能因数据分布退化，导致压缩/dirty 失效。

**想法**：在 kernel 内统计写回预算 `w_est`；若超过阈值，直接切换基线全量路径，避免优化路线在坏分布上更慢或溢出。

```text
if estimated_writes > BUDGET or !can_prove_bounds:
    return exact_baseline(args)
return optimized_path(args)
```

**收益来源**：把风险限制在可控预算内，保证最坏情况不劣于 baseline。**风险**：估计器本身开销、分支一致性。**门槛**：阈值扫描、最坏随机分布、fallback 计数与 OUTBIN 逐字节检查。

## 统一验证要求

每条路线单独 patch；固定 host declaration、fixture、binary SHA。记录 GM read/write bytes、UB spills、fallback 次数、c3/c4/c5/c6 配对中位数和 p50/p90/p99。任何 CPU PASS 只能证明 exact 语义，不能替代 910B 编译、计时或 Judge 结果。
