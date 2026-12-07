# zhouzirui —— radius 设计文档原文摘录

> 源：`build/opscomp/_up/04_tasks/01_community-task-2026/tasklist/08-7-radius/zhouzirui/docs/design.md`
> （747 行 / 41 646 B，四份里最长；2026-08 社区任务，Ascend 950PR / dav-3510）
> 每条块首 `## src L###` 是**源文件行号**；正文**逐字**，未翻译、未改标点。
> 该目录下只有 `docs/design.md` 一个文件，**没有代码**。

## src L138
| r | float，无默认值 | 严格搜索半径 | 必须有限且 `r>0`；比较平方距离与 `r²`。 |

## src L160
返回值统一为输入设备上的 `torch.long`、二维 contiguous Tensor，shape 为 `[2,E]`。E 等于所有查询点
最终邻居数之和，满足 `0<=E<=M*K`。结果不承诺跨 seed 的边顺序；固定 seed、输入和调用序列下要求可复现。

## src L189
令 $K=\mathrm{max\_num\_neighbors}$，并以 $\mathcal{U}_K(S_j)$ 表示从 $S_j$ 中无放回均匀采样的 K 元子集，
则每个查询点的最终邻居集合为：

$$
T_j=\begin{cases}
S_j, & |S_j|\le K,\\
\mathcal{U}_K(S_j), & |S_j|>K.
\end{cases}
$$

## src L200
radius 的输出边集为 $\{(j,i)\mid i\in T_j\}$，因此第一行是 query、第二行是 neighbor；
radius_graph 再依据 `flow` 调整两行。距离判定严格使用 $d^2(i,j)<r^2$，边界 $d(i,j)=r$ 不入边。

## src L336
| Key | 条件 | 行为 |
| --- | --- | --- |
| EMPTY | N/M/K 为 0 | 不启动 kernel。 |
| CPU_F64 | float64 | CPU 回退。 |
| BRUTE_FORCE | F>3、小规模、hash 不经济或静态索引/workspace 条件不满足 | batch 内全扫描。 |
| HASH_GRID_F1/F2/F3 | F=1/2/3 且规模达到 profiling 阈值 | hash-grid + 3/9/27 邻 cell。 |

## src L343
小规模阈值由 950PR profiling 形成并写入 Host 策略表，设计文档不预填未经实测的常量；选择只影响性能，
不改变结果。分派顺序固定为 EMPTY → CPU_F64 → 安全性检查 → 代价路径选择。只要 hash 所需的维度、cell、
索引或 workspace 条件不满足，就选择 BRUTE_FORCE，而不是缩小搜索范围。

## src L371
- Query：一个 SIMT thread 处理一个 y，按 M/AIV 数配置 block，grid-stride 覆盖尾部。
- BuildHashGrid：一个 thread 处理一个 x，原子插入 bucket 链。
- brute-force 通过 ptr 只扫本 batch；hash-grid 将 batch 编入 hash 并二次核对。
- 小 M 减少 block，大 M 使用平台查询到的可用 AIV；设计不写死核数。

## src L376
Query 和 Build 统一采用全局 grid-stride，不再叠加 block 连续区间。设每个 block 的 SIMT 线程数为 T，
则全局线程 id 与步长为：

$$
tid=blockIdx\times T+threadIdx,\qquad stride=blockDim\times T
$$

## src L384
query 之间没有写冲突，因为每个 query 只写自身 `[j*K,(j+1)*K)` 的 padded 槽位。Hash build 仅在
bucket_head 上发生原子竞争，next/cell 元数据由各 x thread 独占写入。T 和 blockDim 从 950PR 平台能力及
profiling 取得，并写入 Host 策略表。

## src L392
| row/col | int64，各 `M×K` | padded 输出，初始化 -1。 |
| valid mask | bool/uint8，`M×K` | 紧凑化。 |
| priority | uint64，`M×K` 或分块 | 随机 top-K。 |
| bucket_head | int32，`H≈nextPow2(2N)` | bucket 链头。 |
| next | int32，N | x 链表。 |
| cell/batch | int64 `N×F` + int32 N | 保存 F<=3 的真实 cell tuple 和 batch，碰撞后精确核对。 |
| fallback flag | int32 标量 | cell 溢出时切 brute-force。 |

## src L400
该算子是非规则 SIMT 搜索，不把整个 x tile 搬进 UB。线程连续读取一个点的 F 元素；常用 K=32 时 heap
优先放寄存器/LocalTensor，大 K 使用 GM 分块。所有规模乘法用 int64 预检，OOM 明确报错。N 超过
`INT32_MAX` 时禁用 int32 链表并回退使用 int64 索引的 brute-force，不能发生索引截断。

## src L404
令 $P=M\times K$，不含框架 allocator 元数据时，padded 主路径的显式 workspace 上界为：

$$
W_{padded}=P\times(8+8+1+8)\ \text{bytes}
$$

## src L412
不以理论上界盲目分配。若 workspace 超出 allocator 或地址空间限制，功能层返回 OOM，不允许降低 K 继续运行。

## src L420
Host 不同步回读 E，也不新建私有 stream。返回 Tensor 持有其 storage，临时 workspace 的生命周期由当前 stream
和框架 allocator 管理。

## src L429
每个 y thread 由 ptr_y 定位 batch b，扫描 `[ptr_x[b],ptr_x[b+1])`，累加 dist2，执行严格半径和
ignore_same_index 谓词。该路径覆盖任意 F，也是 grid 安全回退。

## src L438
```text
    topk = empty max-heap ordered by (priority, i)
    for i in [ptr_x[b], ptr_x[b + 1]):
        if ignore_same_index and i == j: continue
        dist2 = fp32_sum_f((x[i,f] - y[j,f])^2)
        if isfinite(dist2) and dist2 < radius2:
            insert_or_replace_largest(topk, priority(seed, offset, j, i))
    sort_selected_by_priority(topk)
    write padded slots j*K ... (j+1)*K
```

## src L454
cell 边长为 r，`cell_f=floor(coord_f/r)`。Build kernel 生成含 batch 的 64-bit hash，并用 atomic
exchange/CAS 把 x 插入链表，同时保存真实 `(batch,cell tuple)`。Query 访问本 cell 和每维 -1/0/1 的
邻 cell；hash 命中后仍核对 tuple，再计算精确距离。碰撞只增加工作量，不改变集合。

## src L459
NaN/Inf x 不插入、NaN/Inf y 返回空，与距离比较结果一致；有限坐标除 r 后若不能安全表示 int64 cell，设置
fallback flag。后续 Query Kernel 在设备侧读取该 flag，并让全部 query 执行 brute-force 分支；Host 不为该条件
同步回读标量。这样即使 BuildHashGrid 已产生部分 bucket，也不会使用不完整索引。

## src L462
hash-grid 不漏边的依据是：若 $d(i,j)<r$，则任一维均满足 $|x_{i,f}-y_{j,f}|<r$。cell 边长为 r 时，
两个点在该维的 cell 编号之差至多为 1，因此 F=1/2/3 分别扫描 3/9/27 个邻 cell 可以覆盖全部合法候选。
hash 值只定位 bucket，真实 batch 和 cell tuple 的二次核对消除碰撞假阳性，随后精确距离比较消除立方邻域中的
非球形候选。由此 hash 碰撞和遍历顺序只影响性能，不影响候选集合。

## src L494
对每个候选分配独立同分布随机优先级时，取 K 个最小优先级等价于对候选集合随机排列后取前 K，因此满足
无放回采样。K=32 等常用值使用线程局部 max-heap；大 K 使用 GM 分块 heap/merge。写出前按
`(priority,i)` 排序选中项，使固定 seed 的 edge 顺序稳定。禁止固定 seed、共享所有 query 的同一随机序列，
或按遍历顺序截前 K。

## src L520
- CUDA 1.6.3 是 brute-force/前 K；本实现增加 hash-grid 和任务要求的随机 K。

## src L527
每个 query j 的 padded 槽位固定为 `[j*K,(j+1)*K)`。被选中的第 t 个邻居写入：

```text
row[j*K+t]   = j
col[j*K+t]   = i
mask[j*K+t]  = true
```

## src L535
剩余槽位 mask 为 false，row/col 的占位值不会进入结果。compaction 对两行使用同一 mask，因此输出的第 e 个
row 与 col 始终来自同一 padded 槽位。

## src L590
| 截断 | degree=K，均为真值候选；固定 seed bit-wise；多 seed 非固定前 K。 | 任务书 |

## src L596
| 8K/0.8 | 3.530 | 3.782 |
| 16K/0.5 | 6.527 | 7.373 |
| 32K/0.3 | 14.077 | 16.803 |
| 64K/0.2 | 34.717 | 47.363 |
| 64K/0.3 | 34.837 | 47.450 |

## src L660
性能只在 Ascend 950PR、CANN 9.1.0-beta.1+ 目标环境执行。报告记录硬件、驱动、CANN、PyTorch、torch_npu、
ops-gnn commit、dtype、shape、r、K、batch、路径和 workspace。

## src L665
每组执行 20 次 warmup 和 100 次正式测量，使用 NPU event 或等价设备计时测量公开 Python API；计时开始前
完成输入构造并同步，计时结束后同步对应 event，防止只记录异步 launch 时间。warmup 不计入结果。

## src L696
1. 小规模/F>3 走单 kernel brute-force，避免建索引开销；大规模 1D/2D/3D 通过 profiling 选择 hash-grid。
2. hash bucket 数按负载因子约 0.5 规划，tuple 二次核对保证碰撞只影响性能。
3. 一 thread 对一 query，F=1/2/3 合并读取；batch ptr 限制无效扫描。
4. K=32 使用局部 heap，减少 GM priority 访问；padded compaction 全程留在 NPU 当前 stream。

## src L736
精度、性能及兼容性验收证据统一由 Ascend 950PR、CANN 9.1.0-beta.1+ 目标环境生成。
