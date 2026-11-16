# 提速 playbook：AscendC 自定义算子「耗时砍半」手法清单（Radius / 910B4）

> **口径（先读这 5 行）**
> - 【原文】= 有出处，URL 在条目里；【推断】= 我按本仓读数和官方原理推的判断，**未真机验证**。
> - 所有倍数是**对 TP1 = 45.3~49.2 µs 的推断**；按 AGENTS §5，未实测的 Δ% 一律不许当结论。
> - 内部读数全部来自 `ops/radius/LEDGER.md`（v01–v11 十一次提交）与本仓 `docs/01`。
> - 红线照旧：32 B 写粒度、`PipeBarrier<PIPE_V>`、workspace=0、只上传 4 个文件、编译 <390 KB。
> - 本文**没有改代码、没有提交判题**。

## 〇 先认清战场（这一节决定后面所有排序）

**我们自己的地板已经被量出来了**：v04 探针只改了 `r2 = -1.0f`（`v11/op_kernel/radius.cpp:256` 同位置），
扫描整段不执行、输出照旧全额填 `(-1,-1)`，实测 **10.893 µs**；而 tbest = **9.16 µs**。

| 分解 | 值 | 依据 |
|---|---|---|
| 启动 + 取 tiling + 全额填 -1 | **10.9 µs** | v04 探针（LEDGER 第 13 行） |
| 扫描（M×N 对点） | **≈34.7 µs（76%）** | v07 45.57 − v04 10.89 |
| 目标 | 22 µs（对半）/ 9.16 µs（tbest） | CONTRACT §4 |

⇒ **“砍半”只能从扫描里出**；且 tbest 已经等于我们的“零扫描地板”，说明**冠军的扫描成本≈0**，
即他们不是把标量循环调快，而是**根本不在标量上扫点**。【推断】

⚠️ 两个内部单价互相矛盾，引用前必须标定：任务卡给的「GM 标量读 ≈0.48 µs」与 eigh 旧账的
「裸标量 GM 11.5 ns/次」（`refs/eigh-project/AGENTS-旧项目交接全文.md` §2.x）**差 40×**，
且前者在本仓 grep 不到出处。**同一操作不可能既是 480 ns 又是 11.5 ns**，先当“未标定”。

## 一 内部已有经验盘点：入了账但我们还没用上的

| # | 已有条目 | 出处 | 我们现状 | 缺口 |
|---|---|---|---|---|
| 1 | **整矩阵常驻 UB + 自写 bump 分配器** | `docs/01` §9.2 #20（B 号 L37–55） | **一行 UB 都没有**：v11 全程 `__gm__` 标量读写，无 `LocalTensor`/`TPipe` | 最大的结构性缺口，正是“每对点 2~3 次 GM 读”的来源 |
| 2 | **vector 粗扫 + strip 内标量细扫** | `docs/01` §9.1 #6（`WholeReduceMax` 粗扫 + 标量细扫） | 未用 | 这个模式**和我们半径搜索同构**：粗扫证伪一大片，只在有命中的小段里做标量 |
| 3 | **mask 常量表替代上百处 `SetVectorMask`** | `docs/01` §9.1 #2 | 未用 | 向量化后每个 tile 都要设 mask，用常量表能把 per-tile 开销压成常量 |
| 4 | **`Brcb`/stride-0 广播标量** | `docs/01` §9.1 #1/#5 | 未用 | query 的 y[0..2] 要广播成整向量，别用循环 `SetValue` |
| 5 | **tiling 直读 / 结构体最小化** | AGENTS §5（3.0 µs）+ 官文“拷贝耗时为 us 级别” | 仍在用 `GET_TILING_DATA_WITH_STRUCT`（L300） | 3.0 µs = 全时的 6.6%、地板 10.9 µs 的 27% |
| 6 | **细粒度跨步 DMA 是陷阱** | `docs/01` §10.4（C 实测 **−11 µs 变 +65 µs**） | — | 直接否掉“用 stride `DataCopy` 做 3 交错拆包”这个最省事的方案 |
| 7 | **加代码会惩罚没碰的 shape** | AGENTS §5.5（n=16 语句数逐位不变却慢 38 µs） | — | 每次都必须与**同夜基线**逐格比，不许和几天前的台账比 |

## 二 外部检索到的、有出处的手法

官方 Ascend C 开发指南（`asc.gitcode.com`，由 `cann/asc-devkit` master 自动构建）里有整整一章
「SIMD 算子性能优化」，共 27 条；下面是**与我们这道题直接相关、且有原文依据**的 9 条：

| # | 手法（一句话原理） | 出处 | 原文要点 | 落在我们代码哪 | 预估 | 风险 |
|---|---|---|---|---|---|---|
| E1 | **纯 Vector 算子 blockDim 设成 AIV 核数（如 40）** | [hiascend Tiling 优化](https://www.hiascend.com/developer/techArticles/20240920-1) | “针对仅包含 Vector 计算的算子，blockDim 用于设置启动多少个 Vector（AIV）实例……某款处理器上有 40 个 Vector 核，建议设置为 40” | host `radius.cpp:70-76` 一行 | **0~5×**【推断】 | 极低；但官方另有反调（E2） |
| E2 | **µs 级算子反而要减核** | [设置合适的核数和 Kernel 类型](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html) | “头开销会随着使用的核数增加而增加……对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量” | 同上 | 同上 | **E1/E2 冲突 ⇒ 只能扫描 blockDim**，不能照抄 |
| E3 | **TilingData 拷贝是 µs 级** | [限制 TilingData 结构大小](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html) | “调用 GET_TILING_DATA 宏后……期间会有拷贝开销，由于 GM 访问效率较低……**拷贝耗时为 us 级别**，在小 shape 的场景下收益更明显” | kernel `L299-300` | 省 1~3 µs | 低；我们结构体已只有 40 B |
| E4 | **同核数下，多核撞同一 512 B 窗口会被串行** | [避免同地址访问](https://asc.gitcode.com/guide/project/simd_operator_optimization/memory_access/avoid_same_address_access.html)（A2 系列明确适用） | “MTE2、MTE3、**Scalar** 等单元访问 GM 时，其地址请求会按照 **512 字节粒度**对齐后处理……落在连续 512 字节范围内时，多个请求会被**串行**处理……核数越多劣化越严重”；解法是“调整数据访问顺序” | `Process()` 的查询切分 L278-283 | **可能是 8 块没有 8× 的原因**【推断】 | 中；改顺序不能破 first-K |
| E5 | **标量单元很弱，尽量少 if/else 和变量运算** | [计算单元](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0009.html) | “Scalar……计算能力较弱，重点用于发射指令，**性能调优时尽量减少 if/else 及变量运算**”；“Vector……源和目的都必须在 UB，且**首地址和操作长度 32 Byte 对齐**” | 扫描主循环 L125-173 | — | 这条就是 32 B 红线的官方出处 |
| E6 | **GetValue/SetValue 走 PIPE_S，与向量差一个数量级** | [cannbot-skills PR#1496](https://gitcode.com/cann/cannbot-skills/pull/1496) | “把 per-channel 系数取数写成逐元素标量通路（**PIPE_S，吞吐率差数量级**）” | 若按 E8 改成 UB 内取数时 | 纠偏用 | — |
| E7 | **一次搬 ≥16 KB 才吃满带宽；双缓冲隐藏搬运** | [尽量一次搬运较大的数据块](https://asc.gitcode.com/guide/simd_operator_optimization/memory_access/transfer_larger_data_blocks.html) / [开启 Double Buffer](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/pipeline_scheduling/enable_double_buffer.html) | “单次搬运数据长度 **16 KB 以上**时，通常能较好发挥带宽”；双缓冲要求“单核数据能切成≥2 块、UB 装得下两组” | 配合 V1 | 1.2~1.8×【推断】 | 中（UB 预算） |
| E8 | **`Compare`/`CompareScalar` + `Select` + `GatherMask`（支持用户自定义位图）做批量筛选** | [比较与选择 概述](https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/overview.html) / [GatherMask](https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.html) | “Compares：逐元素比较 tensor 与 scalar……生成掩码”；“GatherMask：以**内置固定模式或用户自定义输入的 Tensor 数值**对应的二进制为 mask，压缩有效元素” | 新增 tile 扫描 | 是 V1 的“取命中”手段 | 中高（位序需探针） |
| E9 | **同语义官方实现：BallQuery（PointNet++ 球查询）** | [cann/ops-math PR#4210](https://gitcode.com/cann/ops-math/pull/4210)（已合入） | “对每个查询中心点……在 xyz[b] 中**按 k=0..N-1 顺序**查找满足距离判定条件的点，**收集前 sample_num 个点的索引**”；切分维度 = `totalQueryPoints`，`PER_CORE_MIN=64` 下限保护，**SIMT VF kernel + Grid-Stride** | 整体设计参考 | 拓扑同构 | ⚠️ 其 kernel 是 `__simt_vf__`，目标 **Ascend 950**；910B4(dav-2201) 能否用需先核实——**不要默认可用** |
| E10 | **SetAtomicAdd 用不上（含证据）** | [SetAtomicAdd](https://asc.gitcode.com/api/SIMD-API/basic_api/atomic_operations/SetAtomicAdd.html) | A2 系列支持的数据类型：`int8_t/int16_t/half/bfloat16_t/int32_t/float` —— **没有 int64** | — | 0 | 我们的 `out` 是 int64 ⇒ 物理上不适用 |

**“能解释对半砍”的四类候选，逐个判生死**（这是任务里问的核心）：

1. **把每对点 2~3 次 GM 读改成“一批搬进 UB 再扫”** —— ❌ **单做不值【推断】**。
   UB 里的标量读还是 PIPE_S（E6），指令条数一条没少；而顺序扫描本来就有 DataCache 兜着（64 B 行 = 5~8 个 D=3 的点，
   官方 [Scalar 读写数据](https://asc.gitcode.com/guide/technical_appendix/concepts_and_terms/memory_access/scalar_read_write.html) 明说“执行完 GetValue(0) 后前 8 个元素进入 DataCache”）。**这条只修延迟、不修条数 ⇒ 收益上限 ~10%。**
2. **用向量指令一次算 64/128 个点** —— ✅ **唯一进 2× 的一类，但有硬工程障碍**。
   64 lane vs 1 lane 是数量级差（旧账实测 910B4 一个 AIV ≈64 fp32/cycle、0.5546 ns/cycle）。
   **障碍**：`x` 是 `(N,D)` 交错存储，D=3 时步长 12 B，而**向量/搬运的 stride 以 32 B 为单位**（E5），
   12 B 步长写不出来。三条出路都必须先做 5 行探针：(a) `GatherMask` 自定义位图压缩（E8，首选）；
   (b) `DataCopyPad` 按字节 blockLen 拆包（⚠️ 撞 `docs/01` §10.4 的“细粒度跨步 DMA 陷阱”）；
   (c) 大块连续 `DataCopy` 进 UB 后在**片内**重排一次、多 query 复用。
3. **`Duplicate`+`CompareScalar`+`Where` 批量筛选、只把命中点标量回写** —— ✅ **配合 2 用**。
   我们命中极稀疏（见下），`min(d²) > r²` 的 tile 直接跳过，是收益的大头；`GatherMask` 压出的紧凑命中表只需再标量扫一遍。
4. **8 块改更多块 / 把 query 分块改成 x 分块共享** —— ⚠️ **只做“更多块”可能白干**：
   E4 说所有核同时撞同一 512 B 窗口会被串行，而我们的各核**必然同时从 `xb` 起步**（first-K 要求顺序扫，不能轮转起点）。
   改 x 分块则必须跨核合并前缀，**workspace=0 下做不到**（BallQuery 用了 system workspace，我们不能）。

**我们这道题独有的“形状红利”【推断，但算术很硬】**：v04 探针 582 个失配 = `2·H` ⇒ **TP1 全部命中只有 H=291 个**，
而槽位有 `M·K = 2400` 个。⇒ 命中率极低、“大面积证伪”是最便宜的操作，这与手法 2+3 完全同构。

## 三 按「预估收益 / 落地成本」排序（前 5 条到行级）

> 行号基准是 `ops/radius/v11/op_kernel/radius.cpp`（306 行）与 `ops/radius/v11/op_host/radius.cpp`（128 行）。
> ⚠️ 并行会话已经建出 `ops/radius/v12/`，结构与 v11 相同但**行号整体 +1**（`RadiusScanQuery` 从 L113→L114）。
> 改之前按**函数名**核对行号，不要按数字硬跳。

**V1｜内层扫描向量化 + 空 tile 跳过（唯一进 2× 的项）** — 预估 **45 → 18~22 µs（2.0~2.5×）**，风险中高
- 新增 `RadiusTileScan<DD,FP16>()`（插在 `RadiusScanQuery` 前，+80~110 行）；
  把 `RadiusScanQuery` 的 `L122-174` 主体（约 50 行）替换为 tile 循环（约 30 行）：`DataCopy` x 一块 → `Sub/Mul/Add` 出 d² →
  `ReduceMin` → `GetValue` 一次 → `if (minD2 > r2) continue;` → 命中 tile 才按 E8 的掩码**按 lane 升序**标量 emit。
- `KernelRadius::Init` `L242-248` +15 行：`TPipe` + `TBuf` 若干（xTile 3×TILE、yVec、cmpBuf、dupBuf），全静态分配。
- 必须做的 3 件事：① 每轮 `PipeBarrier<PIPE_V>()`（AGENTS §4.2）；② 尾块 `DataCopyPad`/标量补；③ TILE 取 64 的倍数且 3×TILE×4 B 是 32 B 倍数。
- ⚠️ **先花 1 次提交做 5 行探针**：只验“把 12 B 步长的 3 交错拆成 3 个连续向量”这件事能不能在 910B4 上正确算出 d²；拆包方案不成立则本条作废，退回 V5。

**V2｜把 `(-1,-1)` 填充向量化** — 预估 **−3~4 µs**，风险中
- 改 `RadiusScanQuery` `L176-180`（4 行）：UB 里常驻一块 `-1` 模板（Init 里 `Duplicate` 一次），
  用 `DataCopy` 写 `k & ~3` 个槽，剩下 `k & 3` 个槽（≤3 个）继续标量写。
- ⚠️ **32 B 落盘粒度**：`DataCopy` 按 32 B 落盘、不按 `calCount` 截断（AGENTS §4.1）。**K 不是 4 的倍数时整块写会越界改掉下一个 query 的槽位 ⇒ 必须“整块+尾部标量补”**。
  （LEDGER §910B4 第 4 条已经点明：“输出是 8 字节标量 GM 写，不触发 32 B 落盘粒度红线，**改成 `DataCopy` 才会触发**”。）
- ⚠️ **别顺手改语义**：台账登记的下一个判据单点是「未填满槽位 golden 可能写 `(i,-1)`」（LEDGER §v11 之后 第 1 条），
  它改的是**同一段 4 行**。两件事必须分两次提交，否则又得到一个“改了语义的读数”（AGENTS §5.6）。
- 这也解释了 v04 地板的 3~4 µs：填 2400 槽 × 2 行 = 4800 次 8 B 标量写，换成两次 `DataCopy` 就是几十条指令。【推断】

**V3｜blockDim 探针（1 行，回答一个战略问题）** — 预估 **0~5×**，风险极低
- 台账 §910B4 写「`blockDim` **写死 8**」，而 host 代码是 `min(GetCoreNumAiv(), m)`（`L70-76`）——**这两句话对不上**：
  现状那个 8 到底是 `m = 8` 还是 `GetCoreNumAiv()` 返回 8，**没有人知道**。⇒ 探针必须先做，否则 V1 的并行度假设全悬空。
- 改 `op_host/radius.cpp` `L70-76`：`int32_t block_dim = 40;`（保留 `if (block_dim < 1)`）。
- 依据 E1（纯 Vector 建议 40 核）+ 官方保证 `blockDim` 就是 AIV 实例数；多出来的核在 `kernel L281-283` 立即 return，**无正确性风险**。
- 读数只有两种含义，都值钱：**变快 ⇒ 之前少用核，白赚**；**不变 ⇒ m ≤ 8，查询轴已榨干**，那就只能靠 V1 让“每核更快”。

**V4｜`GET_TILING_DATA` 换 GM 直读** — 预估 **省 1~3 µs**，风险低
- 改 kernel `L299-300`（2 行）：`auto td = *reinterpret_cast<__gm__ RadiusTilingData*>(tiling);`，`SetTiling` 加一个 GM 指针重载（+8 行）。
- 依据 E3；另官方 [避免同地址访问](https://asc.gitcode.com/guide/project/simd_operator_optimization/memory_access/avoid_same_address_access.html) 保证“核函数入参（包括 Workspace/**Tiling**）的地址 **512 字节对齐**”，我们能安全地按 struct 解引用。
- 我们的 tiling 只有 40 B（`n,m,d,k,bx,by,isFp16,ignoreSame,r,r2`）⇒ 落在**一个 64 B cacheline** 里，直读最多 1 次 miss。

**V5｜x 分块 `DataCopy` 进 UB + 双缓冲（V1 的配套，单独做不值）** — 预估 **1.2~1.8×（仅在与 V1 合并时）**，风险中
- 每块 8~16 KB（E7），Ping/Pong 两组；`Init` 里 `InitBuffer(que, 2, size)`。
- **单独做预计 <10%**（理由见第二节候选 1），不要为了它单独发一个包。

**再往后（不进前 5，登记备查）**：⑥ 用低延迟归约（二分累加 + `ReduceRepeat`，官方案例 172 vs 242 cycle，
[出处](https://asc.gitcode.com/guide/simd_operator_optimization/vector_compute/low_latency_instruction.html)），只在 V1 落地后做微调；
⑦ 设置 L2 CacheMode（x 被 M 个核重复读，M 大时有用）；⑧ 编译期把 D/K/TILE 特化（`docs/01` #14，已是我们的现成做法）。

## 四 我们验证过不行的（别再踩）

| 方向 | 证据 | 结论 |
|---|---|---|
| **靠精度/判据侧解释 13 个失配** | v08（`volatile` 关 FMA）**+10.5 µs**、v09（fp16 RNE）**+5.2 µs**、v10（`<` vs `<=`）、v11（searchsorted side）**四次读数一位不差**（分母 4800 ⇒ 13 个元素） | 不是舍入、不是等距贴边、不是批归属。**这三条以后再试都是纯亏** |
| **`volatile` 控舍入** | v07 45.57 → v08 56.09 µs，结果逐位同 | 纯亏 +23%，永久黑名单 |
| **fp16 模拟逐运算舍入** | v07 → v09 = 50.75 µs，结果逐位同 | TP1 走 fp32 路径；模拟舍入纯亏 |
| **“只输出 `(-1,-1)` 就能到 9 µs”** | v04 = **10.893 µs > tbest 9.16** | **我们的启动+填充地板已经比 tbest 慢**：不向量化就不可能追平 |
| **`SetAtomicAdd` 做输出** | E10：A2 支持表里**没有 int64** | 物理不支持，不用再想 |
| **workspace ≠ 0（含跨核合并前缀和）** | AGENTS §3 实测 **+920~1020 µs** | 小用例直接归零；x 分块 + 跨核归并这条路被红线封死 |
| **MIX / AIC 参与** | AGENTS §4.4：MIX 下 `blockDim` 计 **AIC** 数、AIC 白付启动费；官方也建议显式设 Kernel 类型 | 保持 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` |
| **细粒度跨步 DMA 做 12 B 拆包** | `docs/01` §10.4：C 号实测 **−11 µs 变 +65 µs** | 首选 `GatherMask`，`DataCopyPad` 只作探针 |
| **host 侧读 `ptr_x` 内容做 tiling** | host 注释 L6-7（一次 D2H 同步就吃掉 µs 级用例） | 别碰 |
| **“改完更快”的快读数** | v06（强制 `ignSame`）= 34.674 µs 比基线快 10.6 µs，但失配从 199→205 | **一个改了语义的读数不是速度数据点**（AGENTS §5.6），先排除退化分支 |
| **预测 Δ<2% 的收益** | AGENTS §5.3（1.4% 的语句数下降符号是反的） | 只认“一次删掉几百条已执行指令”或“换算法” |

---

**如果只做一件事**：做 **V1（内层扫描向量化 + `min d² > r²` 的整 tile 跳过）**。
它是唯一覆盖那 76% 时间的手法，且形状对我们极度有利（TP1 全部命中只有 291 个，绝大多数 tile 可以被一次 `ReduceMin` 证伪）。
**但在写那 200 行之前，先花一次提交做 5 行探针**验证“12 B 交错 → 3 条连续向量”能不能正确拆开（E8 的 `GatherMask` 自定义位图）。
拆包方案若在真机上不成立，就退回 V2+V3+V4 的“无向量化保底包”（合计预估 −4~7 µs，风险接近零），并把结论记回本文件。
