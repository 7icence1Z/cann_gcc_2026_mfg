# KuaaMU —— radius 设计文档原文摘录

> 源：`build/opscomp/_up/04_tasks/01_community-task-2026/tasklist/08-7-radius/KuaaMU/docs/design.md`
> （320 行 / 22 073 B，2026-08 社区任务，Ascend 950PR）
> 每条块首 `## src L###` 是**源文件行号**；正文**逐字**，未翻译、未改标点、未补字。
> 该目录下只有 `docs/design.md` 一个文件，**没有代码**，故本文所有"实现"字样均为其设计自述，本手册无法核对。

## src L39
1. **输出布局**：`edge_index[0] = y 中查询点索引`，`edge_index[1] = x 中邻居索引`。
2. **距离判定**：`Σ_d (x[j,d]-y[i,d])² <= r·r`（含边界；直接比较平方距离，避免开方）。

（按：上面这条是 KuaaMU 与另外三份以及任务书都不同的一处——它取 `<=`，任务书正文写 `< r`，而官方自测 golden 写的是 `dist <= r * r`。）

## src L41
4. **超限处理**：命中数超过 `max_num_neighbors` 时，当前实现按**扫描顺序前 K 个**确定性截断（与 torch_cluster CPU/CUDA 参考一致），任务书允许非确定性随机采样，集合等价为验收判据。

## src L119
`radius` 采用 **SIMT（Ascend C 单指令多线程）+ 空间网格剪枝** 方案：查询点按 SIMT 线程并行分派，每个查询点由单一线程处理（无原子操作）；3D 输入构建空间网格，kernel 只探测 27 邻域 cell 的候选点，并用升序 top-K 数组 + early-break 保证输出为 CPU 参考顺序。`feature_dim==3` 且 `K<=64` 且网格密度适中时启用空间网格，否则回退暴力扫描。

## src L125
`RadiusTilingData` 结构体（n、m、feature_dim、batch_size、max_num_neighbors、r²、ignore_same_index、use_grid、core_num、workspace_pairs、grid_cell_count、config_ptr）以原始字节拷贝到 GM，kernel 逐字段读取。SIMT 启动路径不按值传聚合结构（已证实不可靠），改由 GM 指针传递。网格构建结果（reordered_x、orig_idx、cell_starts、config）作为独立 GM 数组传入，kernel 按 cell_offsets 稠密寻址，无需二次 tiling。

## src L129
按 `PlatformAscendCManager::GetCoreNumAiv()` 取全部 AIV 核（56 个）启动 kernel。查询分派：块 `b` 负责连续区间 `[b*queriesPerBlock, (b+1)*queriesPerBlock)`（`queriesPerBlock = ceil(m / blockNum)`），块内 1024 线程 stride 步进。相比全局 grid-stride（`q = globalTid`，只用到前 m/1024 个块），连续区间让全部 AIV 核参与，避免 7/8 核空闲（实测 kernel 4.4ms → 1.5ms）。

## src L133
- **Host 侧 CPU 配额**：容器 cgroup CPU 配额 32 核，torch 默认 128 线程在 grid 构建的 min/max/sort 爆发时触发 ~78ms 周期冻结。构建期间将 intra-op 线程池限制到配额（`NumThreadsCap`），用后恢复。
- **Device 侧网格构建**：单 batch 路径 min/max、cell、sort、index_select、offsets 全部在 NPU 执行，消除 `x.cpu()` 往返和 CPU `torch::sort`（cgroup 下 N≥32K 退化至 ~8ms，device 上 ~0.07ms）。

## src L135
- **输出压缩在 device 执行**：`repeat_interleave` + `masked_select` 在 NPU 上 将稠密 `m*K` 缓冲压缩为 `[2, E]`，只 D2H 拷贝压缩结果（避免 16MB 全量拷贝）。

## src L139
算子内部按 `feature_dim==3` 且 `K<=64` 且网格密度适中时启用空间网格（`use_grid=1`），否则回退暴力扫描。无需外部 tiling 多档 key。

## src L166
**Compute 阶段**（每个查询点）：
1. 定位查询点 cell（`(y-origin)/cell_size` 取整，clamp 到网格边界）。
2. 探测 27 邻域 cell，先 AABB 最小距离拒绝（整 cell 不可能含邻居则跳过）。
3. 扫描 cell 内候选：逐轴早拒绝 → `dist² <= r²` → 升序 top-K 线性插入，`idx >= top[K-1]` 时 early-break。
4. 写出 out_row0/out_row1（升序）+ counts。

## src L172
**CopyOut**：kernel 直接写 GM 结果，无 UB 中间缓冲；host 后续用 device 侧 `repeat_interleave`/`masked_select` 压缩后 D2H。

## src L176
**搜索**：查询点确定所在 batch（对 `ptr_y` 二分），扫描 `[ptr_x[b], ptr_x[b+1])`（batch_size==1 时扫描全量）。`dist² <= r²` 接受（含边界，与上游一致）；`ignore_same_index && i==q` 跳过。

## src L178
**空间网格（3D 主路径，`use_grid=1`）**：点按 (batch, cell) 排序，`cell_starts[cell_id]` 稠密偏移表 O(1) 寻址。kernel 对每个查询点探测其所在 cell 的 **27 邻域**，先做 AABB 最小距离拒绝。

## src L180
**排序数组 top-K + early-break**：每个查询维护**升序有序数组 top[64]**，用线性插入维护 `top[K-1]` 门槛；cell 内候选按 index 升序扫描，一旦 `idx >= top[K-1]` 即 break（早停，剪枝 4.8x）。数组天然升序 → 输出直接为 CPU 参考顺序（官方 `torch.equal` 通过）。

## src L182
**逐轴早拒绝**：候选先做逐轴范围检查（`|dx|,|dy|,|dz| <= cell_size`）再算 dist²，减少无效 fma。

## src L184
**回退暴力扫描**：feature_dim≠3、N/M<8、K>64 或网格过密（>4M cells）时，回退全量扫描 + early-exit 截断（扫描顺序前 K，确定性）。

## src L219
9. 网格路径（feature_dim==3 且 K<=64 且网格不超密）下邻居按 x-index 升序输出；回退暴力路径按扫描顺序输出。两者均与 CPU 参考顺序一致。

## src L230（精度口径）
radius 输出 int64 索引（整型索引算子），《生态算子开源精度标准》明确“整型计算类算子需按各算子实际业务场景单独制定标准，不在本标准讨论范围内”（experimental_standard 第 0 节）。任务书 §8 自定义精度判据：**L1 邻居集合与 CPU 标杆一致，超限随机截断时集合等价（固定 seed 下 bit-wise）；L2 float64 CPU 回退 bit-wise**。本实现精度更严：非超限场景与 CPU 参考**逐位（bit-wise）一致**（matched_ratio 1.0、绝对误差 0）

## src L233
**性能基准与实测**（Ascend 950PR，2026-08-07，官方均值口径 warmup20/iters100/perf_counter，K=32，随机 3D 坐标 randn，与官方 benchmark 数据分布一致）：

预算 = A100 耗时 / 0.6；预算占用率 < 100% 即 PASS。

## src L239
| 场景 | A100(us) | 预算(us) | NPU(us) | 预算占用 | 判定 |
| --- | ---: | ---: | ---: | ---: | ---: |
| N=8K, r=0.8 | 2118 | 3530 | 2644 | 74.9% | PASS |
| N=16K, r=0.5 | 3916 | 6527 | 3228 | 49.5% | PASS |
| N=32K, r=0.3 | 8446 | 14077 | 5125 | 36.4% | PASS |
| N=64K, r=0.2 | 20830 | 34717 | 7959 | 22.9% | PASS |
| N=64K, r=0.3 | 20902 | 34837 | 9481 | 27.2% | PASS |

## src L249
| 场景 | A100(us) | 预算(us) | NPU(us) | 预算占用 | 判定 |
| --- | ---: | ---: | ---: | ---: | ---: |
| N=8K, r=0.8 | 2269 | 3782 | 2941 | 77.8% | PASS |
| N=16K, r=0.5 | 4424 | 7373 | 3427 | 46.5% | PASS |
| N=32K, r=0.3 | 10082 | 16803 | 5251 | 31.3% | PASS |
| N=64K, r=0.2 | 28418 | 47363 | 8636 | 18.2% | PASS |
| N=64K, r=0.3 | 28470 | 47450 | 10424 | 22.0% | PASS |

## src L257
全部 10 行通过预算（NPU 耗时 <= A100耗时/0.6）。8K 为最薄余量行（ratio 0.78-0.94，多轮稳定），16K/32K/64K 均有充足余量。

## src L260
1. **SIMT 并行（每查询点一线程）**：M 可到 64K，天然高并行；AIV 核 SIMT 通道 × 核数提供充足线程；线程内无原子操作（候选写入按查询点独立槽位）。
2. **空间网格剪枝**：3D 场景候选评估量从 `M·N_b` 降至 `M·27·avg_cell_pts`；针对 randn 分布（中心密集、边缘稀疏），kernel 用稠密 `cell_starts` 直接寻址（O(1) 定位，无 GM 二分查找）。
3. **AABB 拒绝**：先做整 cell 最小距离检查，不可能含邻居的 cell 直接跳过。

## src L263
4. **排序数组 top-K + early-break**：`top[K-1]` 门槛使 cell 内扫描按 index 升序早停（剪枝 4.8x），输出天然为 CPU 参考顺序（`torch.equal` 精确通过）。

## src L264
5. **Device 网格构建**：单 batch 路径 min/max、cell、sort、index_select 全在 NPU 执行，offsets 用 bincount+cumsum，消除 CPU `torch::sort`（cgroup 配额下 N≥32K 退化至 ~8ms）。

## src L266
7. **输出压缩在 device**：`repeat_interleave` + `masked_select` 在 NPU 上压缩 `m*K` 缓冲为 `[2, E]`，只 D2H 拷贝压缩结果。

## src L268
9. **网格自动回退**：网格在 cell 数超 4M 时自动回退暴力扫描（细网格无收益）。

## src L306
2. 已完成 950PR 环境功能开发与性能优化（实测 10/10 达标）。
