# 73 · treelinemindistance 族 8 份对照注释（25,804 行 → 实测 30,929 行）

> 题面语义（全族一致）：`tree_points[B,N,3]`（树障点云）对 `line_segments[B,M,2,3]`（输电线段端点对，
> 内存布局 6 元组 ax ay az cx cy cz），输出 `min_distance[B,N]`（真实欧氏距离）+
> `nearest_segment_idx[B,N]`（argmin，平局取最小索引）。核心数学 = 点到线段距离：
> `t = dot(AP,AC)/|AC|²` 钳位到 [0,1]，`d²=|AP−t·AC|²`。fp16 输入提升 fp32 计算，输出前降精度。
> 支持范围各家一致：B≤8、N≤16384、M≤1024、fp32/fp16、ascend910b。
> md5 聚类：**8 份全部独立实现，无同源副本**（CRLF 归一后 8 个不同 md5）。

---

## 一、实现方式（每份一小节，带行号）

### 1.1 xju_aodebiao（323 行，最小实现，纯标量暴力）

- **host**（op_host/tree_line_min_distance.cpp，198 行）：
  - `CheckShapes` L25-36：校验 `[B,N,3]` 与两种线段布局（`[B,M,6]` packed 或 `[B,M,2,3]` endpoints）。
  - `CheckLocalMemory` L61-75：用 `aligned=(m+7)/8*8` 精确算 UB 需求 `aligned*68+...`，超容量直接 GRAPH_FAILED——全族最简单的 UB 预算校验。
  - `FillBlockDim` L77-86：`jobs=(batch*n+15)/16`，每核一次处理 16 个点。
- **kernel**（op_kernel/tree_line_min_distance.cpp，76 行）：
  - `Init` L22-28：`arena` 一个大 TBuf 切 17 个 `ma` 宽平面（`F(i)=arena.Get<float>()[i*ma]` L60），`ma=(m+7)/8*8`。L27 用 `CreateVecIndex+Muls(24.0)` 预建 0,24,48,... 字节偏移表（Gather 段表用）。**L26 的 `bitmap` buffer 分配了但全文没用——死代码**。
  - `Load` L61-68：把一个 batch 的 M 条线段预载成 6 个平面（A 点 + 方向 D=C−A），逐元素 `SetValue`/`GetValue` 标量搬。
  - `Process` L30-58：点轴分核（步长 `blocks*16`），每点 L39-47 **标量循环**遍历 M 条线段：L43 `t=((px-ax)*dx+...)/l` 除以长度平方再钳位，L46 `if(d<best)` 平局自然保最小索引（严格小于）。零长度段 L42 `if(l>0)` 跳过投影，t=0。
  - L48-49：结果逐点标量写 `minResult`，标量域做一次 `Sqrt(red,red,1)` 再读回——每点一次 V/S 往返。
  - L52-55：fp16 用 `Cast(CAST_RINT)`，fp32 直接 `DataCopyPad`，16 点一批写回。
- 同源对照表：无同源副本（8 份 md5 全不同）。

### 1.2 NJPJI_NJPJI_ELEC（506 行，点轴向量化 + 三段掩码）

- **kernel**（op_kernel/tree_line_min_distance.cpp，344 行）：
  - 文件头 L6-13 注释即设计要点：向量化轴=树障点（TILE_PT=1024，L22），线段标量循环；片上维护 `curMin`(距离平方)+`curIdx`(fp32 存储)，**不落地 (B,N,M) 距离矩阵**。
  - `Init` L51-89：约 20 个独立 TBuf（真机约束 L12："每个中间量独立 TBuf"）。
  - `Process` L92-301：`tilesPerBatch=(N+tilePt-1)/tilePt`（L98），连续切分让同核复用线段 tile（L100 注释）。点 tile 搬入后 L122-127 标量抽取 3 个坐标 plane（px_/py_/pz_）。
  - **三段掩码法**（L167-231，全族唯一的"不钳位 t 而是用三段权重合成"实现）：
    - L174-180：`w2_=mB(t>1)`、`jVec_=mA(t<0)` 用 `Muls(±1e30)→Maxs(0)→Mins(1)` 从 t 造 0/1 掩码（不用 Compare/Select，L13 注释明说"不用 Compare/Select 造布尔"）。
    - L186-202：dA²=|AP|²、dB²=|PC|² 各乘掩码；
    - L203-222：**内部段用叉积公式** `dI²=|AP×AC|²/L`（L204 注释："与 t 的舍入无关"），`dist_=1−mA−mB` 作选择器。
    - L224-231：零长度段退化到 |AP|²。
  - **谓词 argmin**（L239-268）：
    - L240-244：容差比较 `d2 < curMin − 1e-7·curMin`（L244 注释："容差取大会引入 δd≈ε·d/2 的系统误差"——只约 1 ulp）。
    - L248-252：`Muls 1e30 → Maxs 0 → Mins 1` 造谓词 p；L255-261 `curIdx += p*(j−curIdx)` 增量更新索引。
    - L263-266：**curMin 用向量 Min 精确取小**，注释（L264-265）："不能用 curMin += p*(d2−curMin)，当首条线段很远时 ulp(curMin)≈0.5 会把 d² 误差放大到 δd≈0.5/(2d)（实测 1.1e-3）"——全族唯一带实测误差数字的反面教训注释。
  - L275：平方根只在输出时做一次。
- **host**（162 行）：L38-61 分核自适应——先定目标核数再反推 tilePoint（L39 注释："原来 tilePoint 下限 64 会让小 totalPts 只用几个核"），L49 8 元素对齐。

### 1.3 ceprei_Tnx（1122 行，四路径分派 + 双 context 乒乓）

- **kernel**（827 行）：
  - L36-62 常量区：`POINTS_PER_GROUP=256`；L48 `PLANE_STRIDE=PLANE_SIZE+64`，注释 L47："Keep the empirically faster 256-byte separation used by the 17/17 baseline"（实测校准的 256B 平面间隔）；L53-56 注释解释 15 平面 = 7 段常驻 + 3 私有 + 2 共享。
  - **路径选择**（L123-155）：三路 + 一路多核：
    - `useScalar`：points≤8 且 segments≤32 → `ProcessScalarPoint` L286-332 标量循环（L292-294 点和段两次 DMA 一次等待，注释 L289-291 "two GM latencies overlap"）。
    - `vectorizePoints`（点轴向量化，L142-144）：条件含 `corePointCount/2 > segmentsPerBatch_`——注释 L124-141 详细对比两种轴向的成本模型（"point axis wins once corePointCount > 2*segmentsPerBatch"）。
    - 否则段轴向量化 `ProcessSegmentVectorRange`：**WholeReduceMin 索引编码**——L553-563 `IssueReduce`，L656-659 `0x5555555555555555` 偶数槽 mask 选 value，L588-593 `tileIndex=(pairPosition>>1)*64+localIndex` 两级解码。整条 tile 段一次 reduce 出 (min,argmin)。
    - `ProcessGroupReduce` L702-726（多核合作一个点，host L108-113：`pointCount<availableCores && segmentsPerBatch>=4096` 才启用）：每核写 32B 隔离的 partial 槽（L676），`SyncAll()` 后 lane0 标量合并（L684-696）。
  - **双 context 标量-向量重叠**（L601-641 `ProcessPreparedTilePoints`）：点 i 的几何计算（context0）发出后立即发点 i+1（context1），再回头收 context0 的 reduce 结果——L625-632 交错 `IssuePointCompute<1>→WaitAndUpdate<0>→FinishPointReduce<1>→IssuePointCompute<0>→WaitAndUpdate<1>→FinishPointReduce<0>`。全族唯一的 reduce/compute 流水重叠。
  - **MulAddDst 融合**（L500-522，`TREE_LINE_USE_MULADD` 开关）：注释 L503-506："A vector instruction costs about 1.3 core cycles per vector operand it touches，dst+=src0*src1（四访问）beats separate mul+add（六访问）… from 22 instructions and 61 operand accesses per pair to 18 and 53, a 13 percent cut"——全族唯一带指令数/访存数的量化注释。
  - `PrepareSegmentTile` L462-485：段 tile 一次算好 1/|V|²（L483-484 `Div(1.0,V²)`），L477 `Maxs(V²,1e-30)` floor，注释 L479-482："a zero-length segment still yields projection 0 because W·V is exactly zero"。
  - `ExtractColumns` L265-283：fp32 直接 Gather 到目的平面；fp16 用 8 个私有 staging 平面（L267 `PLANE_STAGE_BASE=8`），注释 L252-257："removes the per-column Gather→barrier→Cast serialisation"。
- **host**（238 行）：L100-121 `ComputeSchedule`（多核合作判定）；L178 workspace 按核 32B 隔离槽精确分配。

### 1.4 SEU_seu-sage（1711 行，手写 UB 布局 + 矩阵路径）

- **kernel**（1449 行）：
  - **不用 InitBuffer**：L117-158 全部手写字节偏移常量（`kSegmentInputOffset=33024`、`kGeometryOffset=98560`…），L153-158 `static_assert` 编译期验证布局互不越界（含 `kWorkspaceBytes<=184*1024` L43）。`LocalTensor<T>(TPosition::VECCALC, offset, size)` 直取（L191-344 一组 accessor）。
  - **魔法数除法**（host L23-35 `MakeDivisionMetadata` + kernel L514-519 `DivideWithMetadata`）：`(uint64(value)*multiplier)>>32` 再移位，把 core/batch 边界除法编译成乘法——kernel 主循环里零除法指令。
  - **五路分派**（L402-421 `PrepareRegularPath`）：
    - tiny（TINY_MODE=1，L381-389）：`GetBlockIdx()==0` 单核做完一切，注释 L383-384 "parallel tiny blocks would share the output cache line"；L1432-1434 注释 "A tiny dispatch reads seven tiling scalars, which costs less than staging the whole structure"——只拷 5 个标量不走 COPY_TILING。
    - `useScalarGeometry`（corePoints*segments≤8）→ 标量（L899-978）。
    - `usePointVectors_`（段少点多）→ few-points 路径（L1009-1157）：点 tile 512 宽 Gather，段标量循环 + `Compare/Select(VSEL_CMPMASK_SPR)` argmin（L1143-1154）。
    - `useScalarPointBroadcast_`（点数≤4 且 M>64，L417-419）→ wide-point 路径（L1170-1226）：标量广播点坐标进 8-lane 组（L746-761），段轴 64/chunk，`WholeReduceMin(..., ORDER_VALUE_INDEX)`（L1192-1202），GatherMask 抽 value/index（L188-189），Gather 二次归约跨 chunk（L1199-1202）。
    - 默认矩阵路径（L861-897）：Brcb 广播点（L836-846）× 段 64/chunk → `ComputeDistances`（L1228-1283，完整 repeat 参数矩阵运算，`MulAddDst` 融合 L1278-1282，注释 L1277 "its UB bank class differs from both squared residuals"）→ 每点每 chunk `WholeReduceMin(ORDER_VALUE_INDEX)`（L875-883，`count` 传重复次数一次归约 64 点行）。
  - **分组归约**（L1318-1348 `MergeGroupedChunkResults`）：chunk≥8 时先 `Gather` 成 (points×chunks) 矩阵再行内 `WholeReduceMin`（L1332-1334，`repeats=pointCount, stride=rowElements/8`），比逐 chunk Select 合并少一轮谓词。
  - **零长度段**（L707-713）：`Maxs(scale, kFloatMin=1.175494351e-38)`，注释 L709-711 "keeps the reciprocal finite and maps that case to the distance from the segment start without a mask"；标量路径 L955-958 用 `denominator = len² + (len²==0 ? 1 : 0)`。
  - 点 tile 双缓冲 + 预取（L44-47、L506-512、L728-744），输出双缓冲乒乓（L1350-1400，`MTE3_V/V_MTE3` 事件对）。
- **host**（192 行）：L79-105 `ComputeBlockDim` 按 point-vector/matrix 两 regime 算 workPerBlock（512 点或 4096 对）；L137-139 `tinyOnly` 进 tiling key。

### 1.5 gcw_OTnEiQgj（1976 行，14 路 PATH 模板 + fp16→fp32 两阶段精算）

- **kernel 主入口**（59 行）：`PATH 0-13` 编译期分派到 5 个实现文件：tiny（7/9）、one_segment（1）、one_point（4）、short（5/6）、pairs（2/3/10-13）、pairs_1024（8）。
- **tree_tiny.h**（293 行）：标量极小形状。L254-266 **volatile 预读**：`reinterpret_cast<const volatile __gm__ uint64_t*>(points_addr)[0]` 等 3-5 个 uint64 读后 `(void)pre_p0` 丢弃——预先把首批 cache line 拉进 GM cache，消首轮 DMA/标量读延迟。特化 1 段（L111-131）/2 段（L134-171）/通用（L173-205）；`point_seg_dist2_sc` L42-65 用 `dot<=0 / dot>=length` 提前分支免钳位。
- **tree_pairs.h**（329 行，通用主力）：
  - L22-30 手写 UB 偏移（`seg_at=256…q0_at=164096`，整 32KB 对齐）。
  - `prepare_segments` L73-105：AoS→SoA 六列 Gather + 方向/长度预计算，L94 `Maxs(vx, bits_float(0x00800000u))`（=最小正规数 1e-38）floor 后 `Div` 出单位方向向量 u/|V|。
  - `eval_chunks` L107-150：Brcb 广播点 × 64 段/chunk，`WholeReduceMin(ORDER_VALUE_INDEX)`（L145-148，valid==64 走 `false` mask、尾块走 `true` mask 覆盖）。fp16 输入有 **HAS_TAIL1 特化**（L98-104 + `eval_tail1` L152-179）：当 `n%64==1` 时把最后一条线段 Brcb 成独立尾处理，主循环全部按满 64 段编译——消尾块谓词分支。
  - `merge_chunk_winners` L181-213：`GatherMask(idx,dst,1/2 号选择位)` 从 reduce 结果抽 index/value（L188-189），chunk 索引 `Adds(c_idx*64)` 修正（L194-197），跨 chunk `Compare+SelectCal` 用裸 `__ubuf__` 指针走 SPR 谓词（L203-211）。
  - 调度：L215-236 `resolve_task`——batch 派生除法用 `inv_d`（`(0x100000000+per_batch-1)/per_batch-1`，host L128/L132 预计算） `(task*inv_d+task)>>32` 免除法；L270-288 `Schedule` 支持 BATCH_PINNED（一 batch 多核 wave 编码进 `c.k` 的 48/40/32 位字段，host L129 `c.k=(full_waves<<48)|(tail_tile<<40)|(cores_per_batch<<32)|inv_d`）。
- **tree_pairs_1024.h**（336 行，M=1024 大形状专用，两阶段近似）：
  - `compute_coord_scale` L93-111：全程坐标 max，取指数位 `exp_bits` 钳到 [0x1f800000,0x5f800000] 后 `coord_scale = bits_float((254-(exp>>23))<<23)`——构造 2 的幂缩放因子把坐标压进 fp16 安全范围。
  - `prepare_1024_segments` L113-151：fp16 段表（L135-149 缩放后 `Cast(CAST_RINT)`，L147-148 `±65504` clamp）。
  - `screen_1024_fp16` L153-198：**fp16 全量粗筛**——8 组×128 段 `WholeReduceMin<half>` 出每点 top value；L189-192 `GatherMask` 取胜者 index、`+0x3800` 加回 1.0、`Compare(NE ramp)` 造"次优保留"掩码、`SelectCal` 把非最优候选置 inf（L195），再 `WholeReduceMin` 得次优——即取每点前 2 优的谓词法。
  - `sort_1024_candidates` L200-222：把 8 组候选的 1024 个 (value,index) 用 int16 Min/Max 归并成全局前 16 候选，index 编码 `(candidateLocal<<log2(8))|chunk`（L214-221）。
  - `eval_16_candidates_fp32` L224-259：**fp16 得 index，fp32 得精确值**——16 候选索引 Gather 回 fp32 段表精算（L230-238），保证精度不降级。
  - `reduce_16_candidates` L261-273：16 路谓词合并 + `ShiftRight(best_index,2)` 解码（L272）。
  - 点预取双缓冲（L275-286 + L317-322：`has_next` 时先 `SetFlag<MTE2_V>` 再下一轮等）。
- **tree_short.h**（203 行，M≤8/32）：8 宽用三轴打包 repeat（L28 `s_ux=work[24]` 三轴塞 24 lane，`seg_3axis{1,1,0,8,8,1}` L36）；32 宽标准四 repeat。`WholeReduceMin(result, dx_p, seg_n, count, 1,1,1)` 一次归约全 tile（L54/L102）。
- **tree_edges.h**（352 行）：单段（M=1，L97-166，段常量标量化 `tree_one_segment_eval` L34-67 全 Adds/Muls/Axpy 无向量除法）与单点（N=1，L168-350，1024 段一 tile，`tree_one_point_reduce_and_store` L240-278 两级 reduce + `(slot/2)*64+GetValue(slot+1)` 解码 L274）。
- **host**（211 行）：L73-113 `SelectTreePath`——(points≤3 && n≤6)、n==1、m==1、n≤32&&points≤64、m≥256&&n≥64 的完整决策树，`SelectLargeTreePath` L73-79 定 8/12/13/3；L115-138 `EncodeTreeSchedule` 把调度参数位打包；L76 `n==1024&&m>=2048&&(m&63)==0` 才走 pairs_1024。

### 1.6 jnu_op-zxfj（4168 行，13 级调度树 + Morton 排序 SAT 剪枝）

- **kernel 主入口**（488 行）：`ALGORITHM` 数值编码形状/路径进模板参：`FixedPoint<T,M>`（5-12）、3（short tiles）、4（spatial）、35-57（tiled/packed 布局）、512/608/768+（static scalar 域）。51-bit 布局描述符（L179-199 `LoadLayoutTemplateMetadata`）：batch(3b)|points(14b)|segments(10b)|worker(6b)|UB bytes(18b)，单次 `GetValue(0)` 读 5 个字段。
- **tree_line_device_common.h**（199 行）：
  - `DeviceOffsets/SeedDeviceOffsets/ExpandDeviceOffsetSeeds` L26-61：8 元素标量种子 + 倍增 `Adds` 扩展建 offset 表（比 CreateVecIndex 便宜且可与 DMA 重叠，L43-44 注释）。
  - `PointSegmentSquaredDistance<ClipEndpoints>` L68-106：三轴平行特判（L73-78 `AxisIntervalResidual` 钳位——轴向段不投影，"without a divide"）。
- **tree_line_spatial.h + spatial_index.h**（844 行，**全族唯一空间剪枝**，ALGORITHM=4）：
  - **Morton 排序**（spatial_index.h L37-76 `BuildMortonKeys`）：坐标归一 [0,1023] → `Cast(CAST_FLOOR)` 10bit → **Spread 位扩展向量化**（L20-34：4 轮 `ShiftLeft+Or+And`，mask 表 0x030000ff/0x0300f00f/0x030c30c3/0x09249249）→ 三轴 Or 成 Morton 码 → `Sort<float,true>`（L113，硬件排序指令）+ `Extract` 取秩。点按 Morton 序排列后相邻点空间聚簇。
  - **空间 cell**（spatial.h L432-439）：cellShift 从 30 递减，目标"每 cell ≥32 点、≤64 cells"（`maximumSpatialCellCount=64`，L23）；`FindCellEnds`（index L79-98）标量二分找 cell 边界。
  - **SAT 分离轴下界**（spatial.h L176-200 `RankSeparatingAxes`，m≥8 时启用）：6 个分离轴（3 坐标轴 + 3 个 D×坐标轴叉积轴），point-box 与 segment-box 的最小间隙平方 = 该 box 内所有点到该段距离的**保守下界**；L134-147 预计算 `perpendicularInverse[axis]`（|D|²−D_axis² 的倒数，`Maxs 1e-20` floor）。m<8 退化用 `RankProjection`（L203-239，投影法下界）。
  - **两轮候选精算**（spatial.h L442-475 `RefineCandidates`）：key=−bound（负号使 min=最大下界）；`Compress(threshold)`（L272-285，`CompareScalar EQ 0 + GatherMask` 压缩存活段索引）→ 64/chunk `ComputeCandidateChunk` 精算 → `WholeReduceMax(best)` 得当前上界 → L468 阈值 `bound + 0.000032f*(scaleBound+bound+1.0f)`（相对 3.2e-5 容差）再 Compress 二轮精算。L452-457 注释："Exceptional bound arithmetic still evaluates every segment"——下界失效时兜底全算。
  - `UpdateClosestRows` L201-234：`GatherMask(x,red,1)` / `(y,red,2)` 抽 value/index（L210-211），平局 `Compare EQ` + `Min(z,bestArg)` 取最小索引（L226-231）。
  - `PackedCandidateChunk<8/16/32>`（L320-365）：短候选列表按 lane 复制展开多点行填满 64-lane（`Copy(tmp[segmentLanes],tmp,{1,1,segmentLanes/8,0})` L300-301）。
  - workspace 中转：`keepPoints`（L423-424）按 UB 预算决定排序后的点留在 UB 还是 workspace；`Restore` L378-412 用 `Sort/Extract` 反向恢复原顺序输出。
- **tree_line_vector.h**（467 行，通用点×段 tile）：
  - **位技巧修零长度**（L128-132）：`Mins(len.asInt,1)`→`Muls(-0x3f800000)`→`Adds(0x3f800000)`→`Or(len.asUint16)`——len==0 时强制最低指数位为 1，无谓词无分支。L120-125 fp16 特化改用 Compare+Select（fp16 位运算会碰 subnormal）。
  - `SquaredDistances` L322-340：t 约定 [-1,0]（`Maxs -1 Mins 0`，L329-330），残差 `d=P−A+t·D`。
  - `ReduceDistances` L342-360：width>64 时 chunk 间 `spacing=(chunks==2?4:2)` 编码 + mask 位组装两级 reduce。
  - `StoreRowMinima` L362-393：`Gather(outLocal[offset],red,red[1024],0,live)` 向量化抽 8 行 reduce 结果（L364-367）；宽段解码 `(arg/spacing)*64+GetValue(128+r*pitch+arg+1)`（L385-388）。
  - 单段路径 `PointVector`（single_segment_vector.h L114-169）：段常量标量缓存 `usesScalarM1Invariants`（fp32 且 w≥512），L119-122 A64 bank 间隙 plane pitch（`w+64`）。
- **tree_line_tiled.h**（480 行，大 M 点 tile 复用段表）：
  - L328 注释 "Separate the four dense planes by 256 bytes to vary their UB bank origins"（x/y/z/dot 平面 8256 元素间隔）。
  - `usesResidualGeometry`（L456 `end-start)*64<=4096`）选择残差公式变体（residualY 缓存复用 dense plane 上半，L97-118）。
  - 尾块三档（L411-428）：≤3 段标量 `Tail`（L262-312，注释 L281-283 "Match the residual formula and sum order of full chunks, including ties"——**尾块与主循环保持同一浮点表达式顺序保证平局一致**）；≤32 段 `TailPacked<8/16/32>`（L204-254，短段打包进全宽向量）。
- **tree_line_packed.h**（520 行，段宽 2/4/8/16/32 打包）：
  - **InterleavedQueryTile**（L22-136）：3 个点 slot 交错塞进 64 lane（lane=3*seg+slot），`slot0/1/2` mask `0x9249…/左移1/左移2` 独立 reduce（L118-120）；index 解码 **`Muls(43)>>7` = 除以 3**（L127-129 注释 "floor(43*lane/128) is exactly lane/3"）。
  - `usesCompensatedDivision`（L166，lane<8 启用）：**补偿除法**（L324-328）`tmp=dot/L; dot−=tmp*L; dot/=L; t=tmp+dot`——两步恢复被舍入丢弃的低 24 位。
  - 2-lane 时 index 解码用 `ShiftLeft/ShiftRight(31)` 抽模（L297-303）。
- **host**（487 行）：13 级决策函数链（L409-416 `ChooseInitialWorkers→ConsiderSpatialOrdering→ChooseTiledWorkers→ChooseSegmentWidth→ConsiderPackedRows→ConsiderEightLanePacking→ConsiderSmallTables→LimitScalarWorkers`），每级都带 UB 字节预算核算（如 L96-97、L117、L165-166）；L370-385 `PackLayout` 把 51-bit 描述符拆两个字写 tiling；L422 tiling key = `(declarationIndex<<8)|dataType`。

### 1.7 xdInternet（5345 行，21 模式 + fp16 筛选容差验证 + 评测形状打表）

- **host**（318 行）：
  - **硬编码 16 条特殊规则表**（L90-107 `kRules[]`）：`{b,n,m,dtypeFilter,tile,blocks,mode}`，如 `{1,1,1024,-1,64,10,6}`（单点 1024 段）、`{1,16384,1,-1,512,40,7}`（16384 点单段）、`{4,8192,1024,-1,64,40,4}`（prune 大形状）、`{8,16384,1024,0,64,40,11}`（fp32 才走 lookahead）——直接对着已知评测形状命中专用模式，未命中才走 `ComputeGeneralTiling` 决策树（L137-192）。
  - mode 语义：0/1 通用、2 小形状、3 多 batch、4 prune、5-12 静态特化（形状写死在 `constexpr TreeLineMinDistanceTilingData kTiling{...}` L73-112）、16-20 编译期 tiny（`kTinyN/kTinyM` L53-55 编译常量）、21 pair32。
- **kernel 主入口**（179 行）：MODE 编译期分派；静态模式不读 tiling（L144-156）。
- **tree_line_common.h**（428 行）：共享原语。`ComputeSegmentNegMu` L179-211（1e-30 floor + `Div(negOne,len)` 预计算 −D/|V|²）；`EvalSplitHeavySubAndDot/ResidualAndReduce` L322-385 手写大偏移 scratch（16448/20544/24640...）分段算，L379-384 `WholeReduceMin(pairs[2*(bStart+k)], ..., dstStride,1,8, ORDER_VALUE_INDEX)` 按 block 落对；`DecodeHierarchicalMin` L387-424：`valueMask=0x5555…&((1<<(2*numBlocks))-1)` 二次 reduce + Gather 双抽 value/index + `(outIdx<<5)+local` 全向量解码。
- **tree_line_prune.h**（479 行声明 + prune_screen.h 489 行 + prune_verify.h 480 行，MODE 4/11）：
  - 三级漏斗：**fp16 粗筛**（`coordScale_` 取 2 的幂：`UpdateCoordScaleFromMax` L350-376，指数钳 [−120,120] 构造缩放；screen 内 16 组×段 chunk `WholeReduceMin<half>` 打分）→ **容差验证**（`VerifyTileVector`：`tileMaxPairs` 上界 + surviveBits 存活掩码）→ **精确阶段**（surviving 候选 fp32 全宽精算 + dup 合并）。
  - `ExtraDecodeState`（L80-88）：`ptDupCnt[64]`/`seenDup0-2` 位图处理同一 tile 内重复点分组合并，`kMaxDupSlots=4`；超限 `dupOverflow` 回退 FallbackFullFP32。
  - `ProcessPruneBatch` L109-137：点 tile 队列双缓冲（`pointQueue_ depth 2`）+ lookahead chunk（`kLookaheadChunks=1`）预筛下一 tile。
  - MODE 11（lookahead 版）在 8 核 fp32 大形状启用。
- **其余模式文件**（static_batch_modes/specialized_static/general_modes/general_compute/pair32/small_modes/mode3，约 3600 行）：同一 `EvalSplitHeavy` 风格的各形状特化；`KernelTreeLine513Static`（MODE 12）处理 2×1003×513 特例。

### 1.8 xjtu_qingmengyaxinghe（17,878 行，SCHEDULE 0-32 + 多 limb 精确有理数 argmin）

- **kernel 主文件**（2130 行）：
  - `SCHEDULE 0-32` 编译期巨型分派（L1750-2041 五层 always_inline 委托链）：tiny（14/15/16/24+n）、pairs（1/2/9/18/19）、batch（7/10/12/17）、batch packed（18/19/22）、batch spatial（6/21）、单点单段（20）、native pair tile（23/24/25-32）。`RESIDENT_OWNERS` 第二模板参把 owner 预算编进实例（L1929-1943）。
  - **多 limb 精确有理数**（`tree_float_rational16.h` / `tree_packet_rational64.h`）：
    - fp32 路径 `TreeFloatRational16`（L104-236 `RefineWideFloatRowsBody`）：L127 `limbs=(maxExp-minExp+28+11)/12`，base-2^12 位包在 16-lane 向量 packet 上做多精度加减/比较；先算 `maxExp`（L165-176 位提取指数 + 三级 `WholeReduceMax`）与 `minExp`（`FilterZeroMagnitudeExponents` L178 处理 subnormal/±0，L177 注释 "Magnitude bits distinguish subnormals from signed zeros without FTZ"）。
    - fp16 路径 `TreeHalfRational64 = TreePacketRational64<4,24>`（L497）：注释 L494-496 "Finite binary16 coordinates are integral after multiplication by 2^24. Base4096 digits fit exact binary32 multiply/add packets: the maximum normalized product plus destination and carry is 2^24-1"——fp16×2^24 变精确整数，base-4096 limb 用 fp32 包络无溢出。
    - 精确阶段只对**平局/近平局行**触发：`TreeHalfPendingRows`（L499-539）比较分数 `score*1.00006103515625 + limit*4` 造保守 pending 位图（L510-512，1+2^-14 相对膨胀），popcount 式位压缩（L530-535）提取待精修行号。
  - **共线平局证书**（L255-421 `CheckCollinearInteriorTies8/CorrectCollinearInteriorTies8`）：等支撑线内点距离相同 → 必须精确判平局；叉积用误差界证书（L286 `Muls(…,3.0517578125e-5F)` = 2^-15，L287 `Compare(LE)`——叉积小于误差界才算可能共线，"a rounded cross product never accepts a tie" L272）；证明确实共线后 `CorrectExactLineScores` 复用 winner 的精确分数（L319-321）。
  - **零距离轴向证书**（L450-491 `CorrectTinyZeroScores`）：score==0 且坐标在 [min(a,c),max(a,c)] 且 a==c（轴向）的组合用位模式判定（L481-484 `bounded*0x0102040810204080ULL>>56` popcount 打包），axial pair 直接置 0 距离（L485-486），其余送 `CorrectCollinearZeroScores` 精确包。
  - tiling 直接按 word 读（L2031 `words=reinterpret_cast<__gm__ const uint32_t*>(tiling)`），部分 SCHEDULE 连 `GET_TILING_DATA` 都不进（N/owners 编码进模板常量）。
- **host**（339 行）：13 个 `Select*` 函数级联（L262-277）：`SelectSmallTiles→SelectSingleSegmentTile→SelectWideTiles→SelectGrid→SelectTail→SelectHalfPacket→SelectTwoSegmentPackets→SelectSingleQueryPackets→SelectFloatSpatial→SelectHalfSpatial→SelectBoundedEntries→SelectPrefixEntry→SelectResidentOwners`。
  - L267 **UB 硬门槛**：`if (ubSize < 184U*1024U) return ge::GRAPH_FAILED;`（注释 L266 "Includes the low parts of coordinate differences for accurate argmin comparisons"）。
  - SCHEDULE 21（全局空间分区）：fp32 条件 L135-137（paddedSegments==1024 且 points/owners≥2048 且每 owner ≤4096 点），`context->SetScheduleMode(1)` 换硬同步调度；workspace 按核 `(6*4096+14*1056+1024)*sizeof(float)`（L227）。
  - ASCENDC_TPL_SEL_PARAM 三参实例化 `(dtype, SCHEDULE, RESIDENT_OWNERS)`（L219）——按形状维度爆实例数量，这正是 17,878 行的来源（每个 (schedule,owner) 组合一份展开代码）。

---

## 二、好在哪里（可学）

1. **argmin 永远用 `WholeReduceMin(ORDER_VALUE_INDEX)` 硬件归约，而不是软件 Select 链**——ceprei L553-563、SEU L875-883、gcw L145-148、jnu L288、xdInternet L379-384、xjtu L260。一次指令同时给出 value+index，value/index 交错槽用固定 mask `0x5555555555555555`（偶数槽）抽 value、奇数槽抽 index，两级解码 `(slot/2)*64+GetValue(slot+1)`（ceprei L593、gcw L274、SEU L387）。这是本族最大公约数：**谁把 argmin 交给硬件 reduce，谁就赢**。
2. **平局保最小索引有三种可靠实现**：a) 严格小于标量循环（xju L46）；b) `Compare(LT)+Select`（jnu tiled L152-154 用 `Compare` 后 `Min(bestArg int32)` 再 `Select` 保证 EQ 时取小索引，L226-231）；c) 硬件 `WholeReduceMin` 的 index 语义本身就是先到者胜（升序遍历时天然最小索引）。xjtu 更进一步用精确有理数消除 fp 伪平局（见三-1）。
3. **点/段双轴成本模型决定向量化轴向**：ceprei L124-141 写成显式判据 `corePointCount/2 > segmentsPerBatch`；jnu 用 `ConsiderPackedRows/ConsiderEightLanePacking`（host L157-203）按 lane 数选打包宽度；gcw 按 (m,n) 组合选 14 路。**小 M 向量化点、大 M 向量化段、中间打包双行**是三段式共识。
4. **预计算段不变量、点循环零除法**：ceprei L483-484（`Div(1,V²)` 一次/tile）、gcw L94-97（预除单位方向）、xdInternet L179-211（预乘 −D/|V|²）、jnu tiled L81-91（inv=1/V² 预乘）。段侧不变量每 batch 只算一次，点循环全是 Mul/Adds/Axpy。
5. **offset 表"种子+倍增"生成**（jnu L26-39、SEU L554-577、gcw L52-71、xdInternet L232-237）：8 个标量种子 → `Adds(dst[filled],dst,filled*stride,filled)` 倍增扩到任意长度，比 `CreateVecIndex` 少一条全宽指令且可与前一 DMA 重叠（jnu L43-44 注释）。Gather 段表 byte 偏移（×24）、点偏移（×12）各建一份复用整轮。
6. **双缓冲无处不在但粒度不同**：jnu tiled `PrefetchFirstTile/GatherNextTile`（L346-403，点 tile 128 预取 + 段表跨 batch 缓存 `oldBatch`）；NJPJI `cachedBatch/cachedSeg`（L138-146）；ceprei 双 context 事件（L622-641）；xdInternet 点队列 depth2（L101）。共同点：**batch 换界检测 + 首轮发射不等**。
7. **用 float 位域当 int 用省一条 Cast**：jnu L128-132（Or 整数位修零长度）、gcw `bits_float(0x00800000u)`（最小正规数常量）、`bits_float(0x7f800000u)`（+inf）、xjtu L74-75 `ramp_i16.SetValue(i,0x3800+i)` 直接构造 fp16 1.0+i/1024 ramp。SEU L63-69 用 `Mins(int32)→Muls(−0x3f800000)→Adds(0x3f800000)→Or(uint16)` 全整数管道修 len==0。
8. **hierarchical 两级归约**：段数>64 时先按 64/chunk `WholeReduceMin` 落 (value,index) 对，再对对齐槽位二次 reduce——ceprei L555-564、SEU L1192-1202（`Gather` 收拢 + `WholeReduceMin(CandidateValues, chunkCount)`）、jnu L348-359（spacing 4/2 编码）、xdInternet L387-424（`DecodeHierarchicalMin`）。mask 位组装 `0x5555…&((1<<(2*blocks))-1)` 是标准写法。
9. **输出写回的 stride-DMA 合并**（jnu `TryStorePairedFloatResults` L205-229）：fp32 距离和 int32 索引宽度相同，若两输出 GM 地址间距 ≤4GB，用 `DataCopyExtParams{2,4,0,gap-4,0}` 一个双块 DMA 同时写两个输出——省一半 MTE3 请求。
10. **分核免除法**：SEU magic division（host L23-35 预算 multiplier/shift）；gcw `inv_d` 打包进 `c.k`（L128）；jnu `AssignedPoints` 用 `total*idx/workerCount`（除数是编译期常量的场景让 host 算好）。除法指令在标量域每次几十 cycle，tile 循环里能省则省。

## 三、不容易想到的（需要注意）

1. **xjtu 的精确 argmin 是"因为必须"而不是炫技**：`nearest_segment_idx` 平局取最小索引，但 fp32 计算的两个"数学上相等"距离可能因舍入顺序不同而不等（或反之）——判卷时 argmin 错位直接丢分。解法是把"分数相等性"变成精确整数问题：fp16×2^24 是精确整数（L494-496 注释）；fp32 用 `limbs=(maxExp−minExp+28+11)/12` 个 base-2^12 位包覆盖完整尾数+进位（L127）。近平局探测用相对膨胀 1+2^-14（L510）保守圈定候选行再精算——**精确算术只花在疑似平局上，摊薄成本**。
2. **共线平局的浮点证书**（xjtu L272-291）：判断点是否在线段"内部投影重叠"不能直接比叉积==0（舍入永远不为 0），改比"叉积 < 误差上界"，误差上界=共线分量绝对值和×2^-15（L283-287）。注释反复强调"necessary condition only, exact certificate decides"——粗筛可以误报，裁决必须精确。
3. **SAT 分离轴下界做段级剪枝**（jnu spatial L176-200）：线段-包围盒最近距离的 6 个分离轴下界（3 坐标 + 3 个 D×轴叉积）是解析保守界，`Maxs 1e-20` floor 保证除法安全（L144-146）；下界失效（异常算术）时回退全算（L452-457 注释）。配合 Morton 排序让"近点聚簇、远段整批剪掉"，两轮 Compress（阈值 `0.000032f*(scaleBound+bound+1)` 相对容差）只精算幸存者。**这是全族唯一突破 O(N·M) 的实现**。
4. **尾块与主循环的浮点表达式必须逐项一致**（jnu tiled L281-283 注释 "Match the residual formula and sum order of full chunks, including ties between a full chunk and this scalar tail"）：尾块若用 `A²+B²+C²` 而主块用 `MulAddDst` 融合链，同一数学点的 d² 位模式不同 → 平局判定漂移 → argmin 抖动。NJPJI L203-222 选叉积公式也是同因：`dI²=|AP×AC|²/L "与 t 的舍入无关"`。
5. **零长度线段的三种处理层级**：标量分支（xju L42 `if(l>0)`、gcw tiny L51）；`floor 最小正规数` 无谓词（SEU L711 `Maxs(kFloatMin)`、ceprei L477 `Maxs(1e-30)`、gcw L94 `bits_float(0x00800000u)`）；整数位 Or 强制指数位（jnu L128-132）。fp16 场景第三种不能用（subnormal 位模式不同），jnu L120-125 明确换回 Compare+Select——**fp16 位技巧要重新审视**。
6. **fp16 大坐标溢出靠 2 的幂缩放**（gcw L93-111）：全 batch max 的指数钳到 [64,2^31] 后构造 `bits_float((254-(exp>>23))<<23)` 缩放因子，坐标×scale 后 RINT 转 fp16 永不溢出（再 `±65504` clamp L147-148 兜底）；方向向量先按 |V|² 归一再转 fp16（L144-149）。**缩放因子选 2 的幂保证 RINT 无舍入误差**。
7. **`__ubuf__` 裸指针 + SelectCal SPR 谓词绕过 LocalTensor 抽象**（gcw L203-211、L268-270、jnu xdInternet 大量 `uint32_t(scores.GetPhyAddr())` 直接传地址）：SelectCal 走比较掩码 SPR 不需要显式 mask 张量，指令数更少——但绕过框架检查，偏移必须自己保证 64 对齐。
8. **volatile 预读预热**（gcw tiny L254-266）：极小形状下单核启动后第一批 `GetValue` 全是 cache miss，`volatile` 读 3-5 个 uint64 把输入首行拉进缓存再开始算——`(void)pre_p0` 明确告诉编译器这是有意为之。
9. **多个点行打包进一个 64-lane repeat 的 index 解码要选对位数**：jnu `43*lane>>7`=÷3（L127-129，2 lane/3 slot 交错）、`ShiftLeft(31)/ShiftRight(31)` 取 lane%2（L297-303）、`(arg/spacing)*64+…`（宽段 L385-388）。**除以 3 的魔法数 43/128 位对齐写法比 Div 快且无精度问题**。
10. **Workspace 可以当"第二块 UB"用**（jnu spatial L414-440）：Morton 排序后的点坐标、原顺序、cell 边界全放 workspace（`coordG/orderG`），UB 只留当前 cell 的 64 行——把 O(N) 排序状态外置，UB 预算只随 cell 大小（≤64 点）走。xjtu SCHEDULE 21 的 workspace 按核 `(6*4096+14*1056+1024)*4` 字节精确分配（host L227）。
11. **硬件 `Sort` 指令 + `Extract` 取秩做 device 端排序**（jnu spatial_index L113-116）：`Sort<float,true>(sortedPoints,keys,idxf,scratch,k/32)` 直接用硬件双调排序，`Extract(keys,order,sortedPoints,k/32)` 取回索引——不用自己写归并。
12. **编译期形状特化可以完全跳过 tiling 读取**（xdInternet L144-156 静态模式 `constexpr kTiling{...}`；xjtu L2031 直接按 uint32 word 读；SEU tiny L1432-1443 只拷 7 个标量 "costs less than staging the whole structure"）：特化实例连 `GET_TILING_DATA` 都省掉。

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（真实缺陷/隐患）

1. **xju 死代码与无效分配**：op_kernel L26 `pipe.InitBuffer(bitmap,(ma+255)/256*32)` 分配了 bitmap 但全文未使用——白占 UB。L48-49 每点一次 `SetFlag(S_V)+Sqrt(1)+WaitFlag(V_S)` 标量域往返，16 点循环 16 次 barrier，MTE3 又逐批 Sync——小形状能跑，吞吐天然受限。
2. **NJPJI 每条线段都要过一遍 20 条向量指令的掩码梯子**（L167-231）：三段掩码法数学优雅，但 M=1024 时每点 tile 要跑 1024×20 条指令；内部段用叉积公式多 9 条指令，而多数点其实落"投影内部"——它没有为"大多落在内部"的常见情形做快速路径（对比 jnu/gcw 直接钳位+残差只需 12 条）。且 L174-180 用 ±1e30 放大造谓词，若 t 恰好 ±1e30 级别（坐标 ~1e15）会精度丢失——常规坐标无碍但输入范围无校验。
3. **SEU 矩阵路径的 fp16 精度塌缩**：L820-824 点坐标 Gather 到 fp16 staging 后才 Cast（L832），但 L1183 `ComputeDistances` 的 repeat 参数 `{1,1,0,8,8,0}` 假定 broadcast 平面与 geometry 平面同 pitch——`kMatrixPlane1=4160`（L59）与 `kPointBroadcastElements=512`（L34）混用两种 pitch，L1244-1251 的 `broadcast[pointOffset]` 偏移依赖 L841-845 的 Brcb 布局，任何一处改动都会静默错位（全靠 static_assert L153-158 兜住布局，公式改动则兜不住）。fp16 输入在 L1183-1287 全 fp32 中间量算——正确但 L720-723 的"fp16 输出前才降精度"意味着 fp16 输入的收益只有带宽，计算全 32 位。
4. **gcw pairs_1024 两阶段筛选的正确性依赖坐标范围**：fp16 粗筛在坐标动态范围 >2^24 时（coord_scale 钳到 0x1f800000 下限，L107），缩放后小坐标全部落在 fp16 粗化台阶上——`Mins(sortedPoints,1023)`（L61）后 `CAST_FLOOR` 的 10bit 量化会让不同点聚到同一 Morton 桶，`screen_1024_fp16` 的"前 2 优"谓词可能把真实最近段挤到第 3 位漏筛。它用 fp32 精算 16 候选兜底精度，但**候选集本身来自 fp16 排序，漏筛即错**。好在 host L76 只在 `m==1024 && m>=2048 && (m&63)==0` 才启用，且 1024 段全量 fp16 复算不现实——是刻意接受的工程折中，读者不可盲目搬到大动态范围场景。
5. **xdInternet 16 条硬编码规则表是双刃剑**（host L90-107）：对已知评测形状直接命中专用 mode（包括 dtypeFilter 区分 fp32/fp16），未命中形状走通用决策树——比赛有效，但规则表与 kernel 的 constexpr kTiling（L73-112）是隐式耦合：改表里 `{1,19,7,...,21}` 的任何字段而 kernel 侧 `kTiling` 不同步，静默算错。通用路径的 `ComputeGeneralTiling`（L178-192）里 mode 3 的多 batch 判定 `total/16<=cores` 与 kernel `TryComputeBatchRange`（prune.h L157-179）的 chunks 分配公式必须逐字一致——两处独立维护同一除法。
6. **jnu spatial 路径的 workspace 惰性依赖**：`BindSpatialWorkspace`（L414-440）按 `t.unifiedBufferBytes` 决定 keepPoints/keepOrder——host 端 `ConsiderSpatialOrdering`（L78-102）的 UB 核算公式 `(sortPrefixElements+6*sortCapacity+3*pointsPerWorker)*4+8192` 与 kernel 侧 `initialSize=2*pitch+7*k+3*n`（L421）是两套独立表达式，若平台 UB 尺寸变化（>184KB 的其它 910 系列核），两侧判断不一致时 kernel 侧 `stateSize<userSize` 的分支会用到未分配的 workspace 区间。
7. **xjtu 的编译期实例爆炸**：17,878 行里大部分是 `(SCHEDULE,RESIDENT_OWNERS)` 组合展开；host L205-220 `SelectResidentOwners` 的每个分支对应一份 always_inline 展开——改任何 Select 条件都可能触发新实例编译（比赛机器上单算子编译时间显著；且 `#if defined(DTYPE_TREE_POINTS)` 双通道使 fp32/fp16 各一套）。维护时无法只看主文件。

### 4.2 读者容易踩的坑（读代码时的误解）

1. **"树"不是树结构**：本算子的 "Tree" 是树障（树木障碍物），输入是点云不是节点/边表；"树的最小距离"是"树障点云到输电线段的距离"。没有任何 KD 树/树编码进张量——**任务描述里的"树结构怎么编码进张量"在本题不存在**，不规则结构对齐只有"点 tile 尾块 padding + 段 tile 64 对齐 + inf/最小正规数填充"三种（gcw L309-311 尾块填 inf；NJPJI L131 `Duplicate(curMin,BIG_INIT)` 初始化即 padding；xdInternet L260-265 `Duplicate(1.0e18f)` 段尾 padding）。
2. **argmin 平局语义≠取先遍历者**：判卷要求"距离相同取最小索引"，而 `WholeReduceMin` 的 index 恰是升序先到者——这是**利用**硬件语义，不是巧合。自己实现时若用 `d2<=best`（非严格小于），平局会被后到的更大索引覆盖，直接错。
3. **距离输出是开根后的真实距离，不是平方距离**：所有实现都在最后 `Sqrt` 一次（xju L48、NJPJI L275、ceprei L778…）。中途比较全用 d²（argmin d ≡ argmin d²，NJPJI L9 注释明说），只有写回才开根。读者若在中间开了根，每段多一条 Sqrt 且引入舍入差。
4. **fp16 输入必须提升 fp32 计算**：8 份实现无一例外（xju L37 `static_cast<float>`、NJPJI L11 注释、xjtu `TreeHalfRational64` 注释）。在 fp16 域直接算距离平方会溢出（65504²≈4.3e9 > fp16 max）且精度不足。fp16 的收益只在带宽与筛选阶段。
5. **t 的符号约定各家不同，读公式前先看约定**：主流 `t∈[0,1]`（xju/NJPJI/SEU/gcw）；jnu 用 `t∈[-1,0]`（`Maxs(-1) Mins(0)`，L81-82/L329-330），残差公式 `P−A+t·D` 的 t 直接取负——照搬 jnu 公式到 [0,1] 框架会把残差算反。
6. **`ORDER_VALUE_INDEX` 的输出布局是 2 元素对**，不是 64 元素一组：`repeat stride=8` 参数（`WholeReduceMin(dst,src,64,repeats,1,1,8)`）中 dstStride 参数各文件不同（xdInternet 传 `dstStride` 变量 L380-383；SEU 传 `count` L875-883）——抄参数不看语义会把相邻点的结果叠写。
7. **GatherMask 的"选择位"是 1-based 槽位选择，不是字节偏移**：`GatherMask(dst,src,uint8_t(1)…)` 抽每个重复内第 1 个元素（value），`uint8_t(2)` 抽第 2 个（index）（jnu L210-211、SEU L210-211、gcw L188-189）。误当字节偏移会得到全 0。
8. **两轮精算的阈值是相对容差不是绝对容差**：jnu L468 `bound+0.000032f*(scaleBound+bound+1.0f)` 中 `scaleBound` 是全坐标幅值平方（L109），大坐标场景容差随坐标放大——照抄 `+1e-5f` 绝对值会在大坐标下漏筛/过筛。
9. **8 份实现的 host 校验都是"失败即 GRAPH_FAILED"**（不回退、不 clamp）：B>8/N>16384/M>1024 直接拒绝。真实工程想要超界回退得自己加路径。
10. **`ASCENDC_TPL_SEL_PARAM` 的参数个数就是实例维度**：xdInternet 两参 `(dtype,mode)`、xjtu 三参 `(dtype,SCHEDULE,residentOwners)`、SEU 两参 `(dtype,tinyOnly)`——理解一份代码先看这一行，实例展开规模一目了然。

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比

| # | 实现 | 行数 | 路径数 | 向量化策略 | argmin 手法 | 剪枝/加速 | 精度特技 | host 决策复杂度 |
|---|------|------|--------|-----------|-------------|-----------|---------|----------------|
| 1 | xju_aodebiao | 323 | 1 | 无（全标量） | 标量严格< | 无 | 无 | 最简（1 级） |
| 2 | NJPJI | 506 | 1 | 点轴 1024/tile | 谓词放大+Min | 无 | 相对容差 1e-7 平局 | 1 级 |
| 3 | ceprei_Tnx | 1,122 | 4 | 点/段双轴自适应+多核共点 | WholeReduceMin 索引编码 | GM 延迟重叠、双 context 乒乓 | 1e-30 floor | 3 级（Schedule） |
| 4 | SEU | 1,711 | 5 | 点 512/段 64/矩阵 64×64 | ORDER_VALUE_INDEX+Gather | 点/输出双流水、magic div | kFloatMin floor | 2 级 |
| 5 | gcw | 1,976 | 14 | 8/32/64/1024 宽特化 | reduce+GatherMask | **fp16 粗筛→fp32 精算**、HAS_TAIL1 | 2 的幂 coord_scale、补偿除法 | 决策树+位打包调度 |
| 6 | jnu_op-zxfj | 4,168 | 13+ | 打包 2/8/16/32 行 | GatherMask+Min 平局 | **Morton 排序+SAT 下界两轮剪枝** | 位技巧修零、尾块表达式一致 | 13 级链+51bit 描述符 |
| 7 | xdInternet | 5,345 | 21 | fp16 筛选+分块 heavy | 分级 reduce+dup 合并 | fp16 筛选、lookahead、dup 合并 | 2 的幂 coordScale+容差验证 | 16 条硬编码表+决策树 |
| 8 | xjtu | 17,878 | 33 | 16-lane 精确包 | **多 limb 精确有理数** | 空间分区(Sch21)、ICachePreLoad | 精确 argmin+共线证书+零距离证书 | 13 个 Select 级联+3 参实例 |

**最快手法**（按形状）：tiny → gcw/xjtu 编译期特化 + volatile 预读；小 M 大 N → ceprei 点轴向量化 + 双 context（reduce/compute 重叠是独门）；大 M → SEU/gcw 矩阵路径 + ORDER_VALUE_INDEX 一轮全 tile 归约；超大（N≥512×M≥512）→ jnu Morton+SAT 剪枝（唯一亚线性）；M=1024 → gcw fp16 筛选两阶段；平局敏感评测 → xjtu 精确有理数（唯一数学保证）。
**独立收敛点**：①argmin 全员收敛到硬件 WholeReduceMin(ORDER_VALUE_INDEX)；②段不变量预计算+点循环零除法全员收敛；③双缓冲/预取全员实现；④零长度段全员有显式路径。
**各家翻车/痛点**：xju 白占 bitmap+逐点 barrier；NJPJI 掩码梯子无快速路径；SEU 手写 pitch 混用；gcw fp16 筛选漏筛风险；xdInternet 表-内核隐式耦合；jnu 双侧 UB 核算独立维护；xjtu 实例爆炸。

### 5.2 我方可迁移清单（按性价比排序）

1. **`WholeReduceMin(ORDER_VALUE_INDEX)` + `0x5555…mask` 两级解码**（ceprei L553-593 / SEU L875-883 / gcw L145-148）：任何"多候选取最小+索引"的算子（最近邻、top-1、argmin 归约）直接套用，一段 64-lane 一次出双结果。
2. **段不变量预计算 + 点循环零除法**（ceprei `PrepareSegmentTile` L462-485）：`1/V²` 每 tile 一次 Div，点循环纯 Mul/Adds；配 `Maxs(1e-30)` floor 免谓词。
3. **offset 表种子+倍增生成**（jnu `DeviceOffsets` L26-39）：替代 CreateVecIndex，可与前置 DMA 重叠。
4. **点/段轴向自适应判据** `corePointCount/2 > segmentsPerBatch`（ceprei L142-144）：一行代码决定向量化轴向，适用于所有"成对距离"类算子。
5. **fp16 粗筛 → fp32 精算两阶段**（gcw pairs_1024）：大候选集场景先降精度全量筛（8×WholeReduceMin<half>），再对 top-K 用 fp32 精算——注意 4.1-4 的动态范围前提，配 2 的幂 coord_scale。
6. **双 context reduce/compute 事件重叠**（ceprei L601-641）：EVENT_ID0/1 乒乓让向量归约与下一组几何计算重叠，适合"per-item 短计算+per-item 归约"节奏的算子。
7. **尾块/主块浮点表达式逐项一致**（jnu L281-283）：任何 argmin 精度敏感实现都要审计尾块公式顺序——一行注释换判卷平安。
8. **fp16×2^24 整数化精确比较**（xjtu `TreeHalfRational64` L494-497）：平局敏感的 fp16 场景可直接搬（base-4096 4 limb 包络）；fp32 场景学其思想——先保守圈近平局候选（1+2^-14 膨胀），精确算术只花在候选上。
9. **stride-DMA 双输出合并**（jnu `TryStorePairedFloatResults` L205-229）：同宽双输出地址间距可测时一个 DMA 写两个输出。
10. **Morton 排序 + SAT 盒下界剪枝**（jnu spatial，844 行）：大 N×大 M 的最近邻类算子唯一亚线性方案；工程量大（排序+cell+两轮压缩），只在超大形状收益成立——若只取一件，取 `RankSeparatingAxes` 的 6 轴下界公式（spatial.h L176-200，纯公式可单独用于粗筛）。
11. **不迁移**：xdInternet 硬编码规则表（判卷形状会变，工程债务）；xju 全标量（教学价值）；NJPJI 三段掩码（在多数点落内部时劣于钳位法）。
