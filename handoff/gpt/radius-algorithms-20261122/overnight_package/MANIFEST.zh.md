# Overnight algorithm package

这是可移植的 CPU 参考实现与回归包，用来把 10 条候选路线压成可上机的单变量 patch 规格。它不是 AscendC kernel，也没有声称 910B 编译或计时通过。

## 十个候选包

1. `tile_local_topk`：tile 内保留 K+δ，再 global merge。
2. `fused_insert`：distance→select 融合，固定 K 插入，不写中间距离矩阵。
3. `fixed_network`：K=1/2/4/8/16 专用 compare-exchange/插入网络。
4. `delayed_sqrt`：比较平方距离，最终输出才转换。
5. `query_norm_reuse`：复用 query/database norm 与 scale 项。
6. `query_block_reuse`：query block 内复用候选加载。
7. `tail_specialized`：完整 tile 与尾块分开，主循环去掉尾部 mask。
8. `pair_key`：`(distance,index)` 作为唯一有序 key，固化 tie-break。
9. `shape_dispatch`：按 shape 选择专用路线，不匹配时 exact fallback。
10. `fused writeback`：将 selector 直接按 OUTBIN 顺序写回，平台实现时与 2 合并。

## 新增四条路线（本轮）

11. `bbox_prune`：对候选 tile 建 AABB，用平方距离下界安全跳过不可能命中的 tile。
12. `heap_tile_merge`：每个 tile 产生有序 winners，再做 K-way heap merge，避免全池排序。
13. `duplicate_query_cache`：批内完全相同 query 复用 exact 结果；`ignore_same` 时自动回退 baseline。
14. `two_phase_compact`：先做向量化 predicate compaction，再仅对 survivors 选择和写回。
15. `query_stripmine`：candidate-major query strip-mining，一次加载候选 tile 服务多个 query。
16. `dimension_outer_soa`：SoA 维度外循环累加，减少重复索引与地址计算，保持 exact 语义。

## 运行

```bash
cd radius_out/overnight_algorithms
python3 selftest.py
```

当前 selftest 只证明参考算法之间的 exact OUTBIN 等价，不证明 NPU 性能。上机每个包必须以同 host declaration、同 fixture、同 binary discipline 做 A/B，并保留逐字节 OUTBIN、tie-break、canary 与 c4/c5/c6 配对中位数。

## 平台交付前置检查

`./platform_runner.sh` 会先运行逐字节 CPU exact regression，再生成 `PACKAGE_MANIFEST.json`（源码 SHA-256、大小、Python/平台信息）。manifest 明确写入 `npu_status=PENDING_PLATFORM_RUNNER`，不会把云端 CPU 结果冒充 910B 编译或计时结果。将目录/zip 上传到平台后，应在同一 host declaration 与 fixture 下替换该字段为真实 runner 产物，并保留 OUTBIN、tie-break、canary 和配对中位数证据。
