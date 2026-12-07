# gcw_HFxe2py0 —— radius 设计文档原文摘录

> 源：`build/opscomp/_up/04_tasks/01_community-task-2026/tasklist/08-7-radius/gcw_HFxe2py0/docs/design.md`
> （547 行 / 31 595 B，2026-08 社区任务，Ascend 950PR）
> 每条块首 `## src L###` 是**源文件行号**；正文**逐字**，未翻译、未改标点。
> 该目录下只有 `docs/design.md` 一个文件，**没有代码**。

## src L109
**空输入**：`x.numel()==0` 或 `y.numel()==0` 时返回 `torch.empty(2, 0, dtype=torch.long, device=x.device)`。

## src L124
同 batch 内搜索：查询点 `y_i` 只与 `[ptr_x[b], ptr_x[b+1])` 范围内的 x 点比较距离；`batch_x`/`batch_y` 须 sorted；允许跳过空 batch（`x_start==x_end` 或 `y_start==y_end` 的 batch 不产生边）。

## src L132
- 命中数 ≤ `max_num_neighbors`：全部返回（按 x 扫描序写入，顺序确定）。
- 命中数 > `max_num_neighbors`：**随机采样**（与 GPU 一致，非确定性）。设计为**蓄水池采样（Reservoir Sampling）**：
  - 前 `max_num_neighbors` 个命中直接写入槽位；
  - 第 k（k > max）个命中以概率 `max_num_neighbors / k` 随机替换已有槽位中的一个（均匀）；
  - 每个查询点独立 PRNG 状态，种子由 host 传入（默认派生自 `torch.manual_seed`，便于固定 seed 复现）。
- 验收判据为**集合等价**（超限场景不要求 edge 顺序一致；固定 seed 下要求 bit-wise 一致）。
- 说明：实现层通过 tiling 标志 `useReservoir` 可切换为"确定性截断"（与当前 master 分支 `break` 语义一致），默认按任务书要求启用随机采样；最终以验收环境实际安装参考版本的采样语义为对齐基准，该开关保证两种语义均可复现。

## src L195
| **Tier 1：SIMT 暴力搜索** | `F > 4`、点云稀疏、`r` 与点云尺寸可比（网格剪枝失效） | 每查询点一线程，遍历同 batch 全部 x 点 |
| **Tier 2：均匀网格加速** | `F ∈ {2, 3}`（对标性能基准 3D 场景） | 空间网格（边长 = r）剪枝，只评估相邻 `3^F` 个 cell 内候选 |

## src L200
```
est_brute  = M · N_b
est_grid   = M · min(3^F · avg_cell_pts, N_b)
```

## src L205
`r` 较大或 `avg_cell_pts` 接近 `N_b` 时自动回退 Tier 1。两模式共用同一搜索/采样/压缩逻辑，仅候选集来源不同。

## src L240
1. **分核**：`coreNum = min(GetCoreNumAiv(), M)`（AIV 满核优先）；查询点按 batch 边界对齐均分到各核，避免跨 batch 拆分（保证核内 batch 局部性）；`yPerCore = ceil(M/coreNum)`，尾核 `yTail = M % coreNum`。
2. **块内 tile**：每核每次处理 `queriesPerBlock` 个查询点（UB 容量约束），x 候选按 `xTileSize` 分块流入（双缓冲）。
3. **模式参数**（Tier 2）：cell 边长 = `r`，各维 extents = `ceil((coord_max - coord_min) / r) + 1`，`invCellSize = 1/r`；网格按 **batch 独立**构建（每个 batch 一个网格，cell 索引自 batch 内局部坐标计算，天然满足同 batch 搜索约束）。
4. **PRNG seed**：`seed = host 从 c10 RNG 状态派生（torch.manual_seed 可复现）`；每查询点状态 = `hash(seed, i, b)`。
5. **tilingkey**：`useGrid`（模式）、`useReservoir`（采样模式）、`ignoreSameIndex` 等布尔位合并为 tilingkey，kernel 侧按位分支，避免重复实例化核。

## src L248
| 缓冲 | 大小 | 说明 |
|------|------|------|
| `candRow` / `candCol` | `M × max_num_neighbors` × int64 | 每查询点候选邻居（x 索引）缓冲 |
| `counts` | `M` × int64 | 每查询点命中总数（≤ max 时即有效邻居数） |
| `offsets` | `M+1` × int64 | counts 前缀和（压缩阶段复用） |
| `edge_index` | `2 × E` × int64 | 最终输出 |
| Tier2: `cellIds`(N) / `cellOffsets` / `perm`(N) | 各 N 级 | 网格构建临时 |
| UB 内 | `queriesPerBlock×F` + `xTileSize×F`（双缓冲） | 数据搬运粒度 |

## src L257
内存峰值约 `M·max_num_neighbors·16B`（候选缓冲），M=64K、max=32 时约 32MB，可接受；与 CUDA 参考（同规模 row/col 缓冲 + mask）量级一致。

## src L315
线程映射：**每个 SIMT 线程处理一个查询点** `i = blockIdx*threadNum + threadIdx`（核内连续区间），与 CUDA 参考的"一 query 一线程"完全同构，可无缝迁移搜索逻辑。

## src L327
```text
  for j in [ptrX[b], ptrX[b+1]):
      xPtr = x + j*F
      dist2 = 0
      for d in 0..F-1:                        // 展开 + 向量化（fp32 累加）
          diff  = (fp32)xPtr[d] - (fp32)yPtr[d]
          dist2 += diff * diff
      if dist2 < r2 and !(ignoreSame && j == i):
          if count < maxK:
              candRow[count] = i;  candCol[count] = j;  count++
          else if useReservoir:
              k = count + 1
              if PrngFloat(prng) < (float)maxK / k:      // 概率 maxK/k 替换
                  s = PrngInt(prng) % maxK               // 均匀选槽位
                  candRow[s] = i;  candCol[s] = j
              count++
  counts[i] = count                          // 供压缩阶段使用
```

## src L345
复杂度 O(M·N_b) 距离评估；每评估仅 3 次减法、3 次乘加 + 1 次比较（F=3），分支简单，SIMT 吞吐高。

## src L352
```
① CellBuildKernel    对 x：cell = 由局部坐标 floor((coord - min) * invCellSize) 编码为
                     cellId（多维 → 一维，stride 乘积）；对每 batch 做 cell 计数（直方图）
② CellOffsetKernel   每 batch 内对 cell 计数做前缀和 → cellOffsets，并求总点数
③ CellReorderKernel  按 (batch, cellId) 稳定重排 x 坐标 → xSorted（perm 数组写入 candRow 暂存）
④ RadiusSearchKernel 对查询点 i：cell_q = 由 y_i 局部坐标计算
                      for 相邻 3^F 个 cell（含自身，坐标为 cell_q ± 1）：
                          for j in [cellOffsets[b][c], cellOffsets[b][c+1]):
                              恢复原始 x 索引（perm）→ 距离判定（同 Tier 1）
```

## src L362
- 候选由 `N_b` 降至 `≤ 3^F × avg_cell_pts`，3D 场景约减 1~2 个数量级；
- 距离判定保持**严格 `< r²`**（cell 边长 = r 保证不遗漏 `dist < r` 的点，相邻 cell 覆盖足够）；
- `perm` 同时用于输出正确性：edge_index 中邻居索引必须为**原始 x 索引**。

## src L370
- 候选缓冲按查询点定长（`maxK`），超限替换只发生在蓄水池模式；
- PRNG 使用轻量级确定性算法（如 SplitMix32 / LCG，32 位状态即可），生成 `[0,1)` 浮点与 `[0,maxK)` 整数两个例程；
- 采样决策与 GPU 一致为**非确定性**；固定 seed 下每个查询点序列确定，可满足"固定 seed 下 bit-wise 复现"验收。

## src L378
```
CompactKernel(counts, candRow, candCol, offsets, edgeIndex, tiling)
  ① 对 counts 求前缀和（SIMT 并行：块内扫 + 块间偏移链）→ offsets，E = offsets[M]
  ② 每查询点 i 的有效条数 k = min(counts[i], maxK)
     目标写入区间 [offsets[i-1], offsets[i-1] + k)
     逐条 edgeIndex[0][t] = candRow[i*maxK + s]
               edgeIndex[1][t] = candCol[i*maxK + s]   // 原始 x 索引
```

## src L385
输出天然为 `[2, E]` 紧凑布局，无需 host 侧 `masked_select`（避免 torch 图外算子引入的性能与内存开销）。`radius_graph` 的行列重组在 Python 层完成（`torch.stack`）。

## src L395
| 场景 (点数, r) | A100 fp32 基准 | NPU 目标（≤ 基准/0.6） |
|----------------|----------------|-------------------------|

## src L397
| N=8K,  r=0.8 | 2.118 ms | 3.53 ms |
| N=16K, r=0.5 | 3.916 ms | 6.53 ms |
| N=32K, r=0.3 | 8.446 ms | 14.08 ms |
| N=64K, r=0.2 | 20.830 ms | 34.72 ms |
| N=64K, r=0.3 | 20.902 ms | 34.84 ms |

## src L406
2. **grid/cell 候选剪枝（Tier 2）**：3D 场景候选评估量从 `M·N_b` 降至 `M·27·avg_cell_pts`。以 N=64K、r=0.2、单位立方体为例：每 cell 约 512 点，27 cell 约 1.4 万候选/查询 → 总评估约 8.8e8 次（较暴力法约 4.3e9 次降低 ~5×），配合 fp32 向量化可落至约 10~20 ms，满足目标。

## src L414
**达标分析**：Tier 2 在基准 5 组场景下评估量均落在 SIMT 核可达吞吐区间（单 AIV SIMT 有效距离评估吞吐预估 ≥ 5e10 次/s），估计 8~20 ms 区间，满足 ≤34.7 ms 目标；r=0.8（N=8K）等大半径场景自动回退 Tier 1（M·N_b = 6.4e7 次，亚毫秒级）。最终以实测为准，预留 `useGrid` 阈值调参位。

## src L418
| 支持的芯片版本 | 涉及勾选 |
| --- | --- |
| Ascend 950PR（AIV/SIMT） | √ |
| Atlas 800I/T A2（兼容验证，非验收目标） | 可选 |

## src L517
- 边界规避：用例构造避免 `dist ≈ r²` 的边界点（避免精度舍入导致集合分歧）；如需覆盖边界，使用 ATK 双标杆策略兜底；
