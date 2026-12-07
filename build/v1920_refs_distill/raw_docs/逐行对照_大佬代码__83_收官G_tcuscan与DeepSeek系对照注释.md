# 83 · 收官G：tcuscan 系与 DeepSeek 系官方案例逐行对照注释

> 阅读对象：CANN 官方案例库 `_cann_cases_ref` 中 tcuscan 系 6 案例（60-65）+ DeepSeek 系 5 案例（16-20），官方最优实现。
> 阅读方法：主 kernel + tiling/host 全文逐行，公共辅助（constants.h / tcuscan_utils.h，各案例 md5 重复）只精读一次；README 与超大 host 文件扫描式覆盖。每案例实读行数与覆盖比例在本节开头注明。

---

## 一、实现方式（每案例一小节带行号）

### 63-tcuscan-sparse-matrix-vector（SpMV，实读 ≈3,100 / 10,377 行，覆盖 ≈30%）

**架构：SpMV v2 = CSR gather + Cube 行扫描 + 段求和回溯（SEGMV 论文算法的 Ascend 实现）**

- `code/spmv_v2.cpp:44-125`：`run_spmv_v2` 四阶段流水。① `run_scale_inplace`（spmv_v2.cpp:64）先做 `y = beta*y`，按 BLAS 约定 beta=0 覆盖不读；② `run_csr_gather`（spmv_v2.cpp:68）算 `z[i]=values[i]*x[cols[i]]`；③ AIC 上 `KernelRowScan`（spmv_v2.cpp:74-78）做块内前缀和；④ AIV 上 `KernelSegSumVecRevert`（spmv_v2.cpp:84-124）回溯出每段和。阶段间用 `sync::SyncGroup<FULL>()` + `AscendC::SyncAll<false>()` + `PipeBarrier<PIPE_ALL>()` 三连屏障（spmv_v2.cpp:71-82）。
- `code/spmv_v2.cpp:145`：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`——1 个 AIC 带 2 个 AIV 的混合任务模型，spmv_v2.cpp:86 处 `id = GetBlockIdx()/GetTaskRation()` 用同一 BlockIdx 折算核组 id。
- `code/spmv_v2.cpp:91-104`：**fused searchsorted**——每个 AIV 组用 `scalar::LowerBoundGM` 对整条 indptr 做二分，自己算出本块负责的段区间 `[segm_ind_offset, next_offset)`；`id>0` 时 `segm_ind_offset--`（spmv_v2.cpp:103-105）让段边界跨块重叠，靠原子加合并。
- `code/kernels/kernel_csr_gather.h:149-164`：快路径 gather——`ShiftLeft` 把列索引左移 `sizeof(T)/2` 变成字节偏移，一条 `AscendC::Gather`（kernel_csr_gather.h:158）从常驻 UB 的 `x_lt_` 取数再 `Mul`。
- `code/kernels/kernel_csr_gather.h:179-229`：**大 x 的分块 gather**——x 装不下 UB 时按 `x_buf_elems_` 分块：`Adds` 把列索引平移成块内索引（:204），`Maxs/Mins` 钳到 `[0,len-1]` 保证 gather 不越界（:206-207），`Compare EQ` 判断"钳位后没变"即属于本块（:209），gather 后 `ZeroWhereNotSelected` 清零其他块贡献（:220），逐块 `Add` 累加——每列恰属一个块，各块贡献相加即正确值。
- `code/kernels/kernel_csr_gather.h:69-75`：values 与 cols 都 `SetL2CacheHint(CACHE_MODE_DISABLE)`——流式读一遍不复用，旁路 L2 防污染。
- `code/kernels/kernel_csr_gather.h:244-255`：`ZeroWhereNotSelected` 对 `int16_t` 走 `ReinterpretCast<half>` 后 Select——位型清零技巧，half 的 0 位型等于 int16 的 0。
- `code/kernels/kernel_row_scan.h:20-46`：**用矩阵乘做前缀和**——把向量 reshape 成 M×K 矩阵 A，乘一个 K×K 全 1 上三角矩阵 B，B 的每行 i 有 i 个 1，行内累加即局部前缀和；`LoadBToL0`（kernel_row_scan.h:133-135）B 只加载一次常驻 L0。
- `code/kernels/kernel_row_scan.h:161-165`：fractal 尺寸由 dtype 决定：`GetFractalMN()=16`、`GetFractalK()=32/sizeof(T)`（tcuscan_utils.h:35-49），8-bit 输入 fractal K=32（kernel_row_scan.h:163-165 注释明说 16x32）。
- `code/kernels/kernel_seg_sum_vec_revert.h:188-264`：**"revert speculation" 段求和**——Cube 阶段算出的投机前缀和按 16 段一块读回（:205-208），`accumulation = -delta`（:230）回滚上一个段末值再继续；段末恰在 tile 边界时 delta 取 0（:221-224）防重复计；`UseAtomicWrite=true` 时 `SetAtomicAdd<T>()` 包住 CopyVecToGm（:256-263），跨块重叠段靠原子加收敛。
- `code/kernels/kernel_seg_sum_vec_revert.h:173-177`：双 AIV 分工——`GetSubBlockIdx()==0` 的子核做流水，另一个子核只空转同步 `SyncWithCubeNoop`（:181-187），因为 `GetValue` 标量读只能单子核干。
- `code/kernels/kernel_gather_spmv.h:93-138`：**稀疏 gather 三分支**——先看 tile 首索引是否为 0（CSR 段填充哨兵）；再看 `[start,end]` 值域跨度 <32768 则 `HandleSingleTile` 只把跨度窗口搬进 UB（:203）再做 Gather；否则 `HandleMultipleTiles` 用 `GatherMask` 按阈值区间滤出子索引集（:329-331，`{1,1,8,8}` repeat 参数 + `gathered_size` 回传命中数）分批搬。
- `code/kernels/kernel_gather_spmv.h:316-327`：`Compare` 必须跑满 `tile_len_`（uint32 按 float 位型比较），部分 tile 用 `And` 收尾裁掉——比较长度与逻辑长度的解耦。
- `code/kernels/tcuscan_utils.h:1135-1226`：**组内同步原语**——一个核组 = 1 AIC + 2 AIV，`SyncGroup<FULL>` 用 `ffts_cross_core_sync(PIPE_MTE3, conf)` / `wait_flag_dev(flag)` 交叉设旗等旗（:1199-1211），AIV 用 PIPE_MTE3、AIC 用 PIPE_FIX；flag id 11/12 硬编码，conf 编码 `1|(mode<<4)|(flag<<8)`（:1166-1168）。
- `code/kernels/tcuscan_utils.h:1220-1224`：`ScalarWaitForVec` 用 `HardEvent::V_S` 让标量单元等向量指令写完再 `GetValue`——解决标量读竞态。
- `code/kernels/tcuscan_utils.h:1377-1392`：`GetWorkDistribution` 均分 tile：每核 `CeilDiv(num_tiles, block_n)` 个，尾部核不足则补 0——所有 kernel 共用的负载均衡骨架。
- `code/kernels/tcuscan_utils.h:130-242`：**空核占位使能混合模式**——纯向量 kernel 想用跨核同步前，AIC 上跑 `KernelNoOpCube` 发一条 32×32 Mmad（:140-179），反之 `KernelNoOpVector`；`run_csr_gather.h:316-318` 的 `EnableCubeCores()` 即此用途。
- `code/kernels/tcuscan_utils.h:118-128`：tiling 用 uint32 循环逐字从 GM 拷进寄存器结构体，避开 DataCopy 的对齐与 Cache 一致性问题。

### 60-tcuscan-prefix-scan（前缀和，实读 ≈1,900 / 9,304 行，覆盖 ≈20%；constants.h/tcuscan_utils.h 与 63 案例重复只精读一次）

**架构：三层扫描——Cube 行扫描（trick）→ 每 tile 归约 → 广播加完整化（MCSCAN 两遍式）**

- `code/kernels/kernel_scan_single_core.h:33-135`：单核扫描 = `KernelRowScan`（AIC，上三角乘法局部扫描）+ `KernelCompleteRows`（AIV，把行扫描变全扫描）。AIV 版 `ReduceWithVec`（kernel_scan_single_core.h:91-109）：逐 `tile_height_` 行 `Adds(row, accumulation)`，然后 `accumulation = vec_buf.GetValue(offset-1)` 取行末值——标量行间接力，向量行内并行。
- `code/kernels/kernel_scan_single_core.h:163-175`：AIC 与 AIV 用**同一个输出缓冲**（`op_vec.Init(output_vec, output_vec)` in-place），靠 `SyncAfter/SyncBefore=true` 的组内逐 tile 乒乓同步——Cube 写一块、Vector 吃一块，微流水而非全量屏障。
- `code/kernels/kernel_scan_single_core.h:200-243`：尾部不足 `matmul_size^2` 时先 `KernelSimplePad` 填充进 workspace，再对主段跑扫描、对 workspace 尾段复用同一对 kernel 跑第二遍（:224-242）——避免为尾块写专门分支。
- `code/kernels/kernel_scan_multi_core.h:70-152`：多核扫描主控。**双分支**：不整齐时先 pad 再跑（:84-118）；整齐时**原地执行 phase2**（:119-151，注释明说"in place … utilize L2 better"）——inclusive 时中间结果直接写 output_vec，省一次 workspace 往返。
- `code/kernels/kernel_scan_multi_core.h:96-118`：三阶段流水——AIC `KernelRowScan` 与 AIV `KernelReduceTiles` **并行发**（前者吃输入、后者也吃原始输入算每块 tile 和，互不依赖），`SyncAll` 后 AIV `KernelCompleteRows` 广播前缀。这比串行"先扫后归约"多一倍并行度。
- `code/kernels/kernel_reduce_tiles.h:88-134`：**ReduceSum 支持性双路径**——编译期 `IsAscendReduceSumSupported<AccT>` 分支：支持则一条 `ReduceSum` + `GetAccVal<AccT>()`（:95-96）直接取累加器标量；不支持则手写三级 reduce（`ReduceVecAdd` red1→red2→`ReduceScalarAdd`，:102-132）。
- `code/kernels/kernel_reduce_tiles.h:138-168`：`LoadToAccT` 三分支 cast：8-bit 输入必须 intermediate half 中转（`REQ_INTERMEDIATE_CAST`，:150-158，uint8 直接 cast 不被 AscendC 支持，见 :185-192 注释）；同型时 `Cast` 是 no-op 会留未初始化内存，必须改 `DataCopy`（:159-163）——官方注释点名的坑。
- `code/kernels/kernel_reduce_tiles.h:182+21-24`：每个 tile 和写成 32B 向量（`MIN_VEC_SIZE = UB_ALIGNMENT/sizeof(AccT)`）——UB 对齐约束决定"标量也占一条向量"，后续用 `ReduceScalarAdd` 读。
- `code/kernels/kernel_complete_rows.h:29-110`：完整化 kernel（多核 down-sweep）。每核 `ScanReducedTiles`（:113-120）：把 sums 向量读回，`ReduceScalarAdd(sums_lt, GetBlockIdx())` 只累加**自己之前的核**的和——O(核数) 无需第二遍 scan。
- `code/kernels/kernel_complete_rows.h:99-109`：exclusive scan 处理：输出整体移位 1（`global_shift_=1`，:175），首元素单独由 Block 0 写 starting_value 并 `DataCacheCleanAndInvalid` 刷 CacheLine（:105-107）——防止别的核读到旧值。
- `code/kernels/kernel_complete_rows.h:33-35`：`MAX_TILE_SIZE=8192` 硬上限钳制 tile_height；`BUFFER_NUM = is_same_v<T,float> ? 1 : 2`——fp32 用双缓冲 UB 放不下，按 dtype 降级单缓冲。
- `code/kernels/kernel_scan_batch.h:39-156`：批量扫描把**一对独立向量**绑给一个 cube 核（:20-22 注释），`Process` 内层 `for i<num_vec_` 连发两个 tile 的 Mmad 再统一 SyncGroup（:94-99）——用 Cube 的 M×K 维度吃 batch。
- `code/kernels/kernel_scan_batch.h:243-249`：**双别名同一 buffer**（`vec_buf1 = vec_buf2 = work_buf_.Get()`）——注释明说"trick the compiler into considering operations independent"，规避编译器对别名访问的误优化。
- `code/kernels/kernel_scan_batch.h:226-227`：`vec_cube_ratio_==1` 时 `if (GetBlockIdx()%2) continue`——AIV 组里奇数子核直接跳过，模拟 1:1 核组配比。
- `code/kernels/tcuscan_utils.h:1846-1876`：`cube_unit::Multiply` 模板参数 `accumulate_c/free_a/free_b` 控制 Mmad 累加与 B 矩阵复用（B 常驻 L0B 就 `free_b=false`）。
- `code/kernels/tcuscan_utils.h:1974-1998`：`InitConstAllOnesL1`：int8 全 1 向量用 `InitConstValue<int16_t>` 写 `(int16_t)257=0x0101` 一次刷两个 int8（:1990-1993）——L1 填充的最小粒度是 16bit。

### 62-tcuscan-segmented-scan-sum（分段扫描/分段求和，实读 ≈1,300 / 8,823 行，覆盖 ≈15%）

**架构：投机扫描 + 扫描旗向量 + 段内回修（Blelloch 式 segmented scan 的 Ascend 化）**

- `code/kernels/kernel_seg_scan_single_core.h:44-50`：`matrix_tile_len_ = tile_len*tile_len/2`——注释明说 "half the matrix tile since S=128 overflows"：一次搬 S²=16384 元素会撑爆 UB/寄存器，官方按半矩阵 tile 走。
- `code/kernels/kernel_seg_scan_single_core.h:85-106`：**双子核乒乓**——`GetSubBlockIdx()` 0/1 号子核交替做 `VecIter`（本半 tile 出结果）与 `VecIterUpdateRunningSum`（只更新对侧 tile 的 running_sum）：0 号先算前半、1 号同步算后半的起点值，两个 16K tile 无依赖交错。
- `code/kernels/kernel_seg_scan_single_core.h:166-211`：段内回修主循环——先按 tile 末扫描旗值 `num_segments = flag_vec_lt(tile末)`（:184-185）得知本 tile 有几个新段；`first_flag==0` 才把 running_sum 加进来（:190-193，tile 头部恰在段中间时投机扫描已含跨 tile 累计）；再对每段 `GetDelta` 取"段起点前一个元素"的值（:271-281），`FixSpecInPlace` 用 `output -= (flag==seg)*delta` 向量化减掉投机污染（:363-393）。**delta==0 直接 return**（:376-378）——短路段全部跳过。
- `code/kernels/kernel_seg_scan_single_core.h:290-330`：**无比较指令的"找段起点"**——AscendC 没有 int16 向量比较，官方用位技巧：`Muls(-1)` → `Adds(threshold)` → `Not(uint16)` → `ShiftRight(15)` 抽符号位 → ReduceSum 数个数即段起点索引（threshold=seg_id-0.1 保证浮点整数比较安全）。
- `code/kernels/kernel_seg_scan_single_core.h:341-360`：`CustomCompareScalarEQ` 同款技巧实现向量等值比较（cast→减标量→取符号位），返回 0/1 half 向量。
- `code/kernels/kernel_seg_scan_single_core.h:220-261`：`UpdatePreviousRunningSum` **从 tile 尾部倒序**找最后一个含新段的 tile：遇到 `num_segments>0` 即 `acc += 末值-delta` 后 break（:240-247），else 继续累加——只需最近一次真实段边界就能修正 running_sum，不必扫全 tile。
- `code/kernels/kernel_seg_sum_single_core.h:37-67`：indptr 式分段求和 = pad → `KernelRowScan<T,true>`（AIC，SyncAfter 每 tile 同步）→ `KernelSegSumVecRevert<OutputT,true,UseAtomicWrite>`（AIV，SyncBefore）——与 63 案例 SpMV 共用同一对"投机扫描+回溯"底座，这就是 tcuscan 库的分层复用。
- `code/kernels/kernel_seg_scan_vec_single_core.h:130-177`：纯向量版分段扫描——**旗向量也被扫描**（:146-149，int8 旗 cast float 后 `VecScan`，再 cast 回 int32 得"已扫描旗"=段 id），数据/旗一次双扫描；标量 `GetValue` 前必须 `sync::ScalarWaitForVec()`（:161、:168，tcuscan_utils.h:1220-1224 的 V_S 事件）。
- `code/kernels/kernel_seg_scan_vec_single_core.h:167-170`：`num_elems == tile_len_` 才更新 running_sum——尾 tile 不满时 last value 不代表 tile 和，宁可丢弃也不传播错误值。

### 61-tcuscan-radix-sort（基数排序，实读 ≈1,600 / 8,299 行，覆盖 ≈19%）

**架构：16 位逐位稳定的"split 排序"——每轮提取一个 bit → 稳定二分（stable partition），无直方图/scan 标准三步**

- `code/radix_sort.cpp:63-98`：主流程——`run_arithmetic_progression<int32_t,0,1>` 初始索引 0..n-1（:63-64）；`run_radix_encode` 位翻转编码（:67）；16 轮循环 `_radix_sort_iter`（:75-92）：提取第 i 位 → `run_split_ind_uint16` 稳定二分（radix_sort.cpp:16-26）；数据与索引双缓冲乒乓交换（:85-91）；**最后一轮翻转 zeros_first**（:78-81，注释在 kernel_radix_enc.h:24-25：int16 radix-sort 本身已能排符号位，靠最后一轮反向恢复负数序）；结尾 `run_radix_encode(out,out)` 自解码还原（:96-97，enc(enc(x))=x）。
- `code/kernels/kernel_radix_enc.h:86-130`：**fp16→可排序 int16 的位变换**——`Not` 全体取反（:104）→ 正数减 1 负数减 0（`ShiftRight(15)` 抽符号 + `Sub`，:108-109）→ 负数翻转符号位（:113-115）→ 正数整体乘 -1 抵消前两步（:117-123）。效果：正数序不变、负数位型变"正序"，且编码自逆。全向量指令无分支。
- `code/kernels/kernel_radix_enc.h:89-93`：注释警示——`x_buf_` 以 half/int16 两个别名指向同一 UB，"Manual synchronization is needed!"，中间 `PipeBarrier<PIPE_V>()`（:101、:124）。
- `code/kernels/kernel_single_radix.h:63-89`：bit 提取——`Duplicate(compare_lt, 1<<bit_idx)` 复用常量位型（:73-75，跨 tile 不重灌）；`And` + `ShiftRight` 抽位（:104-105），再 int16→half→uint8 双段 cast 变 0/1 uint8（:109-112，int16 不能直接 cast 到 uint8）。
- `code/kernels/kernel_split.h:18-37`：稳定二分契约——输入 mask uint8、位置向量 pos = mask 的 inclusive scan（前缀和计数）、`zeros_first` 决定 0/1 谁在前；`WithIndices` 模板 + `std::enable_if` 双 Init/Process 重载（:108-138、:143-186）零运行时开销分派。
- `code/kernels/kernel_split.h:229-256`：**输出偏移的 O(核数) 计算**——每核读 pos 向量，`ReduceScalarAdd(pos_lt, GetBlockIdx())` 得本核之前的 1 计数（:237-239），`total_num_ones` 得全局 1 数（:240-242）；zeros_first 时 `ones_offset = total_num_zeros + num_ones_before`（:249-255）——ones 从后往前堆，zeros 从前往后堆，天然稳定。
- `code/kernels/kernel_split.h:258-279`：mask 处理——cast 到 fp16 再 `CompareScalar(...,CMPMODE::EQ,1)` 打包成 GatherMask 位型（:277-278）；注释明说 GatherMask 只认 2/4 字节元素（:78-79）且"Load a whole mask tile … GatherMask will ignore the uninitialized part"（:265-267）——短 tile 不补齐也能跑。
- `code/kernels/kernel_split.h:281-317`：`GatherAndStore`——`GatherMask(...,true,num_elems,{1,1,8,8},num_gathered)` 回传命中数（:295-296）；命中 0 则 FreeTensor 返回（:302-305）防无效写出；写出用 `DataCopyPad` + 精确 blockLen（:307-312）——非 32B 对齐的尾部安全落盘。
- `code/kernels/kernel_split.h:319-322`：`NegateMask` 一条 `Not` 反转打包 mask——零组收集复用同一 GatherMask 路径。
- `code/kernels/kernel_split.h:380-433`：`KernelReduce` 单核兜底归约（Block 0 才跑，:407），供 host 把每核计数并成全局计数。

### 65-tcuscan-topk（Top-K，实读 ≈1,100 / 8,293 行，覆盖 ≈13%）

**架构：值域二分（less_or_equal→split→按 L 与 k 关系收缩）+ Sort32 硬件中位数估计器给枢轴**

- `code/kernels/kernel_topk.h:69-141`：**值域二分 Top-K**——每轮取 `pivot=(min+max)/2`，`run_less_or_equal` 产 mask（:76-92），`run_split_ind_uint16` 把 ≤pivot 的（含索引）稳定二分到低位，返回 `num_ones`；`k<L` 只留低位段（:98-101）；`k>L` 把低位段拷进输出并收缩 k（:104-118，`split_output += L` 前移游标复用 workspace）；收敛判定 `same_values` 用 `fp16::next_after(current_min)>=current_max`（:122-127）——fp16 只能逐位相邻判断，int16 才用 +1；`MAX_ITERS=10000` 兜底防浮点区间不收敛死循环（:71-72）。
- `code/kernels/kernel_topk.h:139-140`：`scalar::Swap(split_input, split_output)` 指针乒乓——split 输入/输出双缓冲交替。
- `code/kernels/kernel_topk_pivot.h:24-65`：**Sort32 硬件排序单元做 k-largest 估计**（median-of-medians）——32 个样本一组 `AscendC::Sort32`（值+索引打包 8 字节，:80-83），`Extract` 拆出值（:122-124）；每个 32 组取第 `k_inner` 大写回（:131-134），再对这组"中位数"整体 Sort32 一次取第 `k_outer` 大作为估计 θ（:138-144）——θ 保证 ≤ 真实第 k 大值（:18-20 doc 注释），给二分法提供高质量初始枢轴。
- `code/kernels/kernel_topk_pivot.h:77`：`InitBuffer(in_q_,2,num_iters_*tile_len_)` 一次搬 `8*tile_len_` 深度队列——把 8 轮 tile 的输入整块预取，减少 GM 往返。
- `code/kernels/kernel_topk_pivot.h:53-64`：`k_inner/k_outer <32` 的 ASCENDC_ASSERT——估计器结构受 Sort32 硬件 32 路宽度硬约束。
- `code/topk.cpp:75-88`：pivot 估计器独立成 kernel（`topk_pivot_fp16`），tiling 里带 `num_samples/k_inner/k_outer` 三参数——host 侧可按 k 与分布调采样率。

### 64-tcuscan-stream-compaction（流压缩，实读 ≈1,200 / 5,039 行，覆盖 ≈24%）

**架构：mask 归约计数 → GatherMask 稳定压缩；Cube 归约变体 = 全 1 矩阵乘**

- `code/kernels/kernel_compress.h:252-274`：两阶段压缩——AIV 先 `KernelReduceTiles<int8_t>` 对 mask 按 `block_len = tile_len*tile_len/2` 计数（:258-265），`SyncAll` 后 AIV `KernelCompress` 用 pos 向量定位输出偏移。压缩本身不含 Cube，`EnableCubeCores()` 仅占位保混合模式可同步。
- `code/kernels/kernel_compress.h:138-149`：输出偏移计算——`num_elems_before_block_>0` 才读 pos，`ReduceScalarAdd(pos_lt, GetBlockIdx())` 取前面各核计数和——首核跳过 GM 读。
- `code/kernels/kernel_compress.h:159-161`：mask cast 前 `Duplicate(0)` 预清 tile——**与 61 案例 kernel_split.h:267 的"不清零"做法不同**：这里先填 0 再 cast 短 tile，防止上一 tile 残留影响 CompareScalar 跑满 tile_len。
- `code/kernels/kernel_compress.h:185-186`：`GatherMask(...,true,...,{1,1,8,8},num_gathered)`——第 5 参数 true 表示按 mask 收集、回传命中数；`{1,1,8,8}` 是 repeatStride 组。
- `code/kernels/kernel_compress.h:193-206`：命中 0 直接 FreeTensor 返回；写 GM 用 `DataCopyPad` 按字节精确 blockLen（:198-203）——压缩输出长度不定，绝不能整块 32B 对齐写。
- `code/kernels/kernel_where.h:101-112`：**where 不搬输入向量**——输入就是 `ArithProgression(global_offset,1,len)` 就地生成的索引等差数列（:104-105，TODO 注释自嘲本该用 kernel_arithmetic_progression），GatherMask 滤出的就是"为 1 的下标"——零数据搬运实现 `torch.where`。
- `code/kernels/kernel_cube_reduce.h:91-126`：**Cube 做块归约**——B 矩阵是全 1 的 S×16（`LoadAllOnesToL0` :161-167 用 `InitConstAllOnesL1` 直接在 L1 生成，不占 GM 带宽），A 按 S×S tile 连乘，L0C 累加（首 iter 不累加 :108-113），Fixpipe 出 S×16 矩阵；`PipeBarrier<PIPE_ALL>()`（:120）注释明说"Ensure Fixpipe has committed … before AIVs are released"。
- `code/kernels/kernel_cube_reduce.h:215-260`：`KernelCompleteCubeReduce` 收尾——AIV 读 S×16 矩阵首列归约成每核标量；`WriteOutZero`（:250-259）每个 AI 核的第一个 AIV 先写 0 占位，因为后续 atomic-add 需要已初始化内存。
- `code/kernels/kernel_cube_reduce.h:99-104`：`num_tiles_to_process==0` 的核也要参与 `SyncGroup<FULL>`（:100-103）——**空载核不能跳过同步**，否则对侧核永久等待。

### 17-deepseek-mla-prolog（MLA 前处理，实读 ≈2,600 / 9,876 行，覆盖 ≈26%）

**架构：四路流水（MM1+Cq→RmsNorm；MM2+CkvKr→RmsNorm/ROPE/Scatter；MM3+QcQr→Dequant/ROPE；MM4+Qn→DynamicQuant），AIC 全手动 L1/L0 事件双缓冲，AIV 批间软件流水**

- `code/mla_prolog/op_kernel/mla_prolog.cpp:20-56`：模板入口——`CacheMode/Scenario/QuantMode/...` 9 个编译期参数特化，`EMPTY_TENSOR_MODE::EMPTY_QUERY` 编译期直接 return（:53-56）；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`（:51）；`MLAPType<bfloat16_t,int8_t,...>` 按 dtype 组合实例化（:70-99）。
- `code/mla_prolog/op_kernel/kernel_mla_prolog_split_n.h:303-316`：核索引折算——AIV 的 `cvRatio_=GetSubBlockNum()`、`cubeBlockIdx_=blockIdx_/cvRatio_`；**编译态 cv1:1、运行态 cv1:2 的修正**（:312-316，vectorCoreNum_ 翻倍重算 token 均分）——同一份 kernel 二进制要适配两种调度。
- `kernel_mla_prolog_split_n.h:398-504`：MM 参数初始化的**人工 L1 容量反推**——`baseK = 128KB/(128*4*sizeof(type))`（:412 注释原文）；`(k/baseK)%stepK!=0` 时 stepK 从 4 降 3 支持 k=7680（:415-417）；FP8 场景 `baseN=128` 且注释"修改 baseN 会造成内存踩踏"（:472）；尾核 `n = headSize - singleCoreN*idx`（:400-404）。
- `kernel_mla_prolog_split_n.h:507-599`：**UB 预算记账**——每块 InitBuffer 都 `usedBytes += size`，最后 `shareBuffer_ = MAX_UB_SIZE - usedBytes` 且注释"shareBuffer 属临时申请、建议始终放最后防止越界踩前面固定内存"（:595-597）；brcb 的 deQuantScaleCq 空间按 `(stepBatchSize+7)*32` 预留（:560-564）；sincos 缓冲在 enableDequantOpt 下按"切 N 后复用 shareBuffer、只需一半 batch"算（:567-577）。
- `kernel_mla_prolog_split_n.h:601-633`：**AIC 侧裸事件双缓冲**——L1 A/B 各 2 份（`L1_A_SIZE*2`）、L0 A/B/C 各 2 份，Init 时一次性 `SetFlag<MTE1_MTE2>(A_EVENT0/1、B_EVENT0/1)`、`M_MTE1(L0A/L0B)`、`FIX_M(L0C)`、`SCALE_EVENT`——不用 TQue 而手写事件号管理，L1/L0 命中完全手动化（MMBufParams 直接存地址，:613-614）。
- `kernel_mla_prolog_split_n.h:646-698`：workspace 显式分区注释图（:635-645 画出 tokenX→mmCkvKrRes / mmCqRes→rmsNormCqRes→mmQcQrRes→dequant→mmQnRes 的张量链与 dtype）；queryNormFlag==0 时 rmsNormCq 结果放 workspace、dtype 不同无法共用则偏移一个 mmCqRes 大小（:665-680）。
- `kernel_mla_prolog_split_n.h:736-803`：Process 主循环——**BS 合轴**：外层 `for batchOffset` 步进 stepBatchSize，尾块 `UpdateStepBatchParams`（:770-778）；ActSeqState 增量推进 batch 游标（:759-769，结构体定义 :266-274：prevPrefix/curPrefix/prevIndexOffset/curIndexOffset——不用每 token 重扫 seqLen 前缀和）；结尾 AIC 逐个 WaitFlag 收干净所有 L1/L0 事件再等 `FINISH_VEC_CKVKR`（:786-802）——保证退出时资源全部归还。
- `kernel_mla_prolog_split_n.h:807-858`：AicProcess 四段——MM1 发完即 `SetFlag(FINISH_MM_CQ)`（:819）；**MM2 前先等 `FINISH_VEC_CKVKR`**（:823）——上一 batch 的 kv cache scatter 未完成前不能覆盖 mmCkvKrRes，批间软件流水的关键钩子；MM3 后 `PreloadQnAndSync` 预取 weightUK（:845）；MM4 与 DynamicQuant 融合循环（:846）。FP8 时 scale 不做双缓冲、`SCALE_EVENT` 前后手工置位（:842-848）。
- `kernel_mla_prolog_split_n.h:862-933`：AivProcess——`batchOffset==0` 才 `CopyGlobalParams`（:870-873，常量只搬一次）；RmsNormCq 后 **两次 WaitAllCore**（:877-881），注释明说"RmsNormCq 和 MatmulQcQr 的分核策略不一样，需要等所有 vector 上的 RmsNormCq 执行完成"——batch 切分与 N 切分的视图错位必须全局屏障弥合；之后等 `FINISH_MM_CKVKR` 做 RmsNormRopeScatterCkvKr 并回旗（:888-891）。
- `kernel_mla_prolog_split_n.h:1013-1047`：`MatmulSplitN` 三层守卫——emptyTensor 编译期跳过、`blockIdx_` 区间外直接 return（:1023-1025，单 kernel 内实现多 MM 任务分派）、A 整载优化开关（:1027-1035）；N 维按 baseN 循环调 `MatmulSplitK`。
- `kernel_mla_prolog_split_n.h:1070-1136`：`MatmulQcQr` 的 **A 整载复用**——`isAFullLoad` 时 A 一次进 L1（:1094-1097），N 维所有 tile 共享（M=32 的小 M 场景）；FP8 的 scale 从 L1B 后 64K 起始（:1088 注释）。
- `kernel_mla_prolog_split_n.h:1391-1450`：**PA 分页 scatter 偏移推导**——batch 游标推进到 token 所在批（:1413-1419）；`paBlkId = indexGm(indexOffset)`（:1426）、页内偏移 `tokenOffsetInPage`；**跨页 spill 处理**（:1431-1440）：本页剩余行数不够时记 `nextPageId = indexGm(indexOffset+1)`，CKV 与 KR 分别按各自 headSize 物化偏移（模板参数区分 PA_BLK_NZ 的 NZ 布局，:1443-1449）。
- `kernel_mla_prolog_split_n.h:1453-1598`：Ckv 量化分派树——int8: pertile→`QuantPerTile` / int32 累加→`QuantPerTensor` / 否则 `QuantPerChannel`；FP8: `QuantPerTileToFp8e4m3` / `QuantPerTensorToFP8e4m3`；标量读 `kNopeClipAlphaGm_.GetValue(0)` 前必须 `SetFlag/WaitFlag<V_MTE2>`（:1486-1488，等向量写完才准标量读）；scatter 按 cacheMode 四分支（ND/PA_NZ/PA_BSND/PA_BLK_NZ，:1556-1592）；pertile 的 scale 也跟着 scatter 进 cache 且用 `ScatterCacheUnAligned`（:1582-1585）。
- `kernel_mla_prolog_split_n.h:1552-1597`：scatter 前后的**成对流水事件**——`V_MTE3`（向量写完才准搬出）、`MTE3_V`+`MTE3_MTE2`（搬出完才准下一轮向量写/搬入），EVENT_ID0 复用。

### 19-deepseek-sgl-sparse-shared-kv-attention（稀疏共享 KV 注意力，实读 ≈2,400 / 9,465 行，覆盖 ≈25%）

**架构：SCFA（压缩 KV top-k 稀疏）与 SWA（滑窗）两套模板并存；Cube 只做两次 bmm，Vector 三阶段（Vec0 搬 KV 合并 / Vec1 softmax / Vec2 乘 V+更新），四对 CrossCore 旗号驱动三段流水**

- `code/op_kernel/sparse_attn_sharedkv.cpp:25-32`：编译期 `MODE==SCFA_TEMPLATE` 走 `SparseAttnSharedkvScfa`，否则 SWA——同一 host 按 tiling 出两套实例（:64-97 的 SAS_LAUNCH 宏按 dtype×layout×MODE 展开）。
- `code/op_kernel/arch32/sparse_attn_sharedkv_scfa_kernel.h:110-113`：**四级旗号流水**——`SYNC_V0_C1_FLAG=6 / SYNC_C1_V1=7 / SYNC_V1_C2=8 / SYNC_C2_V2=9`，Vec0(Cube1)→Vec1→Cube2→Vec2 环形握手；配合 `PRELOAD_NUM=2`（:106）与 `SAS_PRELOAD_TASK_CACHE_SIZE=3` 的 RunInfo 缓存（:108）做预取流水。
- `scfa_kernel.h:115-118`：**共享 KV 的形状常量**——`kvHeadNum=1`（MQA，全 head 共享一份 KV）、`headDim=512`、`dbWorkspaceRatio=PRELOAD_NUM`（workspace 按 2 份乒乓）。
- `scfa_kernel.h:455-482`：workspace 布局注释——`|Q--|mm1ResGm|vec1ResGm|mm2ResGm|vec2ResGm|`，每段按 `usedCoreNum*dbWorkspaceRatio*size` 编排（:459-475）；`kvMergeGm_` 每核 `512*512*4*sizeof(KV_T)`（:477-478）、`kvValidSizeGm_` 每核 2×128×4B（:480-481）——PA 分页 KV 合并的中间区与有效长度传递区。
- `scfa_kernel.h:504-515`：**metadata 驱动的负载均衡**——每核从 `metadataGm` 读自己的 `bN2Start/gS1Start/s2Start` 与三个 End（host 预计算的分核表），核心 0 例外处理；Process 入口 `hasLoad==0` 直接 return（:652-655）。
- `scfa_kernel.h:686-691`：AIC 在 ProcessBalance 开头**连发 4 次 SetFlag(3)**——为 4 级流水预置旗号（否则首拍 Cube 等不到自己发的旗）。
- `scfa_kernel.h:694-700`：**左闭右开区间的尾部修正**——bN2Start==bN2End 但 gS1/s2 不等时 `bN2End+=1`，注释"Adapt to a left-closed, right-open interval"——分核表语义与循环边界的一致性陷阱。
- `scfa_kernel.h:327-343`：`GetActualSeqLenQ` 双布局——TND 用相邻前缀和相减（:331-334），BSND 直接 qSeqSize 或 per-batch actualLen（:336-341）；TND 把 `actualSeqQPrefixSum` 存进 TempLoopInfo 供全核偏移复用（:333）。
- `scfa_kernel.h:366-378`：**稀疏长度推导**——先判 Ori 窗口是否含无效行（:369-373，Ori 无效则 Cmp 也无效，直接双清零）；`thresHold = (cmpMaskRight + s1EndIdx + 1)/cmpRatio`（:376）取 min(sparseBlockCount, threshold)——压缩比 cmpRatio 换算真实可比 KV 数。
- `scfa_kernel.h:539-547`：**AIV 双子核 M 轴对半分**——`mSizeV = mSize<=16 ? mSize : (CeilDiv(mSize,16)+1)/2*16` 向上取整到 16 再对半（:541），奇数子核从 mSizeVStart 接力（:543-546）——保证 GatherMask/向量指令 16 对齐约束下两子核均衡。
- `scfa_kernel.h:279-309`：`InitAllZeroOutput` 按 TND/BSND 分别推输出与 LSE 偏移（TND 用 `tBase=actualSeqLengthsQGm.GetValue(bIdx)` 累计偏移 :285-292）。
- `scfa_kernel.h:312-325`：`InitOutputSingleCore`——输出清零也按 `2*coreNum` 分片（AIV 数是 AIC 的 2 倍，:317-319），做完 `SyncAll()`（:323）。
- `code/op_kernel/arch32/sparse_attn_sharedkv_scfa_block_vector.h:128-139`：旗号复用矩阵——`SYNC_INPUT_BUF1=2/PONG=3/BUF2=4/PONG=5` 与 `SYNC_OUTPUT_BUF1=4/BUF2=5` **同一数字双用途**（输入用完即释放、输出侧再挂同名旗，:132-135），UB 只有 6 块 TBuf 却跑出双缓冲流水；`REPEATE_STRIDE_UP_BOUND=256`（:118）是向量指令 repeatStride 硬上限。
- `sparse_attn_sharedkv_scfa_block_vector.h:206-233`：**按需分配 UB**——`returnSoftmaxLse` 才分配 outputBuff2 1K；softmax 的 Max/Exp/Sum 三组缓冲各 `preLoadNum` 份预取深度；sinks 用 `MAX_N1_SIZE=128` 定长 + brcb 缓冲 256+N1（:228-230 注释）。
- `scfa_block_vector.h:142-143`：`SOFTMAX_MIN_NUM=-2e38`（不是 -inf，fp16 可安全表示）与 `R0=1.0f`（sink 行的 softmax 分母常数）。

### 18-deepseek-sgl-mla-preprocess（MLA 解码前处理 SGLang 版，实读 ≈2,300 / 8,996 行，覆盖 ≈26%）

**架构：源于 ascend-transformer-boost 的裸指令风格实现——Cube 侧手写 mmad/L1/L0 三级流水，Vector 侧 RmsNorm+Quant/ROPE/EinSum 量化；与 17 案例的 API 风格形成鲜明对照**

- `code/op_kernel/mla_preprocess_kernel.cpp:27-34`：入口先 `PRELOAD(2)`（双份 tiling 预取）、`SetAtomicnone/SetMasknorm`，Cube 分支再 `SetPadding(0)/SetNdpara(1,0,0)`（:31-34）——裸指令时代必须显式复位全局状态。
- `mla_preprocess_kernel.cpp:36-138`：**tiling 逐字段手抄进寄存器**（90 行赋值，无结构体直拷），`s1..s5` 五段 workspace 偏移由 host 算好（:134-138）；switch 按 `tilingKey`（dtype×cacheMode×quantMode）特化 6 个 MLAOperation 实例（:140-238），AIC/AIV 分别调 `ProcessCube/ProcessVector`。
- `code/op_kernel/mla_preprocess_mix_bf16.hpp:708-712`：RmsNorm 的标量往返——`SET_FLAG(V,S)` → `sum.GetValue(0)` → `SET_FLAG(S,V)` 求 `1/RMS`（:708-711）；per-token 量化取 `ReduceMax` 后 `scaleOut=max/127`（:743-745），descale 用 4 字节 nBurst 单点 `ub_to_gm_align` 直写（:756-774）——单标量落盘也走 MTE3 且前后 `S,MTE3 / MTE3,V` 成对旗（:753-776）。
- `mla_preprocess_mix_bf16.hpp:779-792`：量化链 `CastFrom32To16 → CastFromF16ToI8(quantMin_-128)`（:781-783），写 GM 按 `(num_col_ - input_stride_)/32` 精确块数（:788），尾后 `SET_FLAG(MTE3,MTE2)` 实现批间输入缓冲复用同步（:789-790，函数末尾统一 WAIT :792）。
- `mla_preprocess_mix_bf16.hpp:842-1065`：`EinSumQuant` 类——**[H,1] scale 经 `Cast` + `Brcb(padLen/8,{1,8})` 广播成 [H,8] fp32**（:912-915）再与 einsum 结果做列乘（:945-947，repeat 参数 `{1,1,0,calcRepeatStride,calcRepeatStride,1}`，colLoop 每 64 列一发）；核分配 `currentIdx=(GetBlockIdx()/2)*2+GetSubBlockidx()`（:863）——AIV 组内子核各自映射到独立 batch，前后核 frontCore/tailCore 两段（:864-872）。
- `mla_preprocess_mix_bf16.hpp:917-964`：EinSum 的**双缓冲事件编排**——进循环前先 `SET_FLAG(V,MTE2,EVENT_ID0/1)`（:919-920，"input copy in wait vector release ub"）与 `SET_FLAG(MTE3,V,EVENT_ID0/1)`（:921-922，"quant calc wait last result copyout"），每个 ubLoop `pingFlag` 交替（:964）；函数末尾四个 WAIT 收尾（:1010-1013）——首尾闭合防 UB 悬挂。
- `mla_preprocess_mix_bf16.hpp:1074-1085`：`PpMatmulEinSum` 用**模板别名封装裸指令**：`CopyGmToCbuf=gm_to_l1`、`LoadCbufToCa=l1_to_l0_a`、`Mad=mmad`、`CopyCcToGm=l0c_to_gm`（:1080-1085）——kernel/iterators/*.inc 是一层手写的指令抽象层。
- `mla_preprocess_mix_bf16.hpp:1144-1162`：Cube 主循环——`for loop_idx=core_idx; loop_idx<core_loop; loop_idx+=num_core` 的 **stride-num_core 分派**；`k_part_len = L0_PINGPONG_BUFFER_LEN/mn_max/16*16`（:1154）由 L0 容量反推 K 分段；`en_shuffle_k` 时 `(core_idx%tdim.k)` 打散 K 起点（:1155-1156）减少各核同时抢同一块 B。
- `mla_preprocess_mix_bf16.hpp:1190-1242`：**双份预取**——`tidx.k<tdim.k-1` 时用对侧 ping-pong 预载下一 K 块的 A/B（:1190-1211）；`tidx.k==tdim.k-1` 且还有下一 loop 时预载**下一个 tile** 的 A/B（:1213-1242）——L1 双缓冲跨任务延续。
- `mla_preprocess_mix_bf16.hpp:1244-1331`：L0 级三段微流水——A/B 交替 `WAIT_FLAG(M,MTE1)`/`SET_FLAG(MTE1,M)`（:1258-1311），Mad 的 `init_c=(tidx.k==0&&fidx.k==0)`（:1313-1316，首 K 块才清累加器），`PIPE_BARRIER(M)`（:1326）Mad 后强制流水隔离再放行 MTE1。
- `mla_preprocess_mix_bf16.hpp:1357-1390`：`GetBaseBlockIdx` 的 **swizzle 蛇形排布**——swizzleDirect 0/1 分别按 M/N 方向分块，`tile_block_idx%2!=0` 时反转该块内坐标（:1371-1373、:1385-1387）——L2 缓存友好的访问顺序。
- `mla_preprocess_mix_bf16.hpp:1346-1352`：退出前 7 个 WAIT 逐一归还 MTE1/MTE2/M/FIX 全部事件——与 17 案例相同的"退出清账"纪律。

### 20-deepseek-sparse-flash-attention（稀疏 Flash Attention MLA 版，实读 ≈2,200 / 7,020 行，覆盖 ≈31%）

**架构：nope(512)+rope(64) 双 GM 拼接进 MM1（K 维 576=288×2 固定两段）；稀疏索引驱动的 KV 装载；Vector 侧在线 softmax；`V_TEMPLATE/FLASH_DECODE` 双扩展**

- `code/op_kernel/sparse_flash_attention_kernel_mla.h:422-428`：AIV/AIC 索引折算与 19 案例同款（vec:0-47 → aiCoreIdx=idx/2；cube:0-23）——两案例出自同一代码族。
- `kernel_mla.h:463-489`：workspace 布局注释 `|Q--|mm1ResGm(存S)|vec1ResGm(存A1,A2)|mm2ResGm(存O)|vec2ResGm|`（:463-465）；**mm2ResInt32Gm 直接 reinterpret 同一物理地址**（:480，int32 与 fp32 双视图读写同一 workspace）；V_TEMPLATE 才分配 `kvMergeGm_`（512×576×4，d+rope 合并缓冲 :483-489）。
- `kernel_mla.h:491-497`：FLASH_DECODE 扩展区——accumOut + lseSum/lseMax（`logSumExpSize/2` 各半 :495）——split-KV 合并所需的状态外置。
- `kernel_mla.h:523-598`：**kernel 内自算负载均衡**（不像 19 案例 host 预算 metadata）——先累计 totalBaseNum（:532-538，`actBatchS1<qSeqSize` 即置 needInit 清零输出 :534-536），`avgBaseNum=CeilDiv(totalBaseNum,coreNum)`（:540-544），再 O(B×S1) 扫描定位每核 [targetStartBaseNum,targetBaseNum) 的 bN2Start/End（:556-577）；无块可分时回退 lastValid（:583-597）——**每个核都重复扫一遍全 batch 求自己的区间**，省 host 通信但多 O(N) 标量计算，规模小时划算。
- `kernel_mla.h:387-410`：sparseMode==3 时 `nextTokensPerBatch = curActualSeqLenOri - actS1Size`（:381-384）——对角线下方 token 数；`UpdateInner` 用 `Min(s1Offset+next+s1, curActualSeqLenOri)` 再 clamp 到 sparseBlockCount*Size（:406-408）推每行的 S2 终点。
- `kernel_mla.h:641-649`：AIV 双子核 M 对半（同 19 案例 :539-547 的 `(CeilDiv(mSize,16)+1)/2*16` 上取整技巧，此处写法 `(mSize+15)/16`）。
- `kernel_mla.h:659-673`：TND/BSND 前缀偏移——TND 用 `GetValue(bIdx-1)` 而非相邻相减（:661），BSND 用 `bIdx*qSeqSize`（:663）；rope 用独立 `headDimRope` 前缀（:676-678）。
- `code/op_kernel/sparse_flash_attention_service_cube_mla.h:574-579`：**MM1 的 K=576 硬编码**——`kL1Size=288、kL1Loops=2 // mla专用 这里不考虑d泛化`（注释原文）、`kL0Size=96、kL0Loops=3`——L1 装 288×N、L0 装 96×N 的三级 K 切分常数直接写死。
- `service_cube_mla.h:446-471`：`LoadDataMm1A` 用 **LoadData3DParamsV2 把 L1→L0 当卷积滑窗用**——`l1H=mSize/16、l1W=16`（:448-449），`padList[3]=255 // 尾部数据不影响滑窗的结果`（:453），filter 1×1、stride 1——用 3D 搬运指令实现 NZ 分形重排，避免逐 16 行循环。
- `service_cube_mla.h:484`：`LoadData2DParams.repeatTimes=(nSize+15)/16*kSize/(32/sizeof(KV_T))`——N 方向全载，repeat 数 = fractal 行数 × K 每 fractal 块数。
- `service_cube_mla.h:527-558`：`CalcTopKBlockInfo` **top-k 索引游标推进**——当前块没拷满时继续 `topKGm.GetValue(topKBaseOffset+topkidx)`，`sparseIndices==-1` 即 padding 哨兵 break（:540-542）；`blockBegin>=threshold` 的块 continue 跳过（:545-547）——稀疏块与实际序列长度的边界统一在游标里处理。
- `service_cube_mla.h:561-590`：ComputeMm1 四重循环骨架——M（nBufferDealM）×L1-M（M_SPLIT_SIZE）×L1-N（N_SPLIT_SIZE）×L1-K（288）×L0-K（96），`ka/kb` 是 A 4-buf、B 3-buf 的选择位（:584-585）——A 侧 buf 比 B 侧多一块（A 依赖 M 循环、B 跨 M 复用）。

### 16-deepseek-lightning-indexer（Lightning Indexer，实读 ≈1,900 / 3,950 行，覆盖 ≈48%）

**架构：全案例最小（3,950 行）却最精——Cube 侧 L1 5-buffer 流水（Key 3 buf + Query 2 buf），Vector 侧"逐 S1 行维护全局 top-k 归并排序"，权重门控 + Sort/MergeSort 精排两级**

- `code/op_kernel/lightning_indexer_service_cube.h:13`：文件头自述"use 5 buffer for matmul l1, better pipeline"——Key L1 3 缓冲（KEY_BUF_NUM=3）+ Query L1 2 缓冲（QUERY_BUF_NUM=2），**Key 与 Query 缓冲数不对称**（Key 流式换页、Query 一个基本块内常驻 :163-173 的"默认一块 buf 最多放两份"）。
- `lightning_indexer_service_cube.h:43-53`：事件号按 buf 数错开——`QUERY_MTE1_MTE2_EVENT = EVENT_ID5 // KEY_MTE1_MTE2_EVENT + KEY_BUF_NUM`（:47-48 注释直接写明算式），用同一 HardEvent 加偏移实现多缓冲独立旗。
- `lightning_indexer_service_cube.h:142-203`：ComputeMm1 四层循环——S2(L1) → S1g(L1) → S2(L0) → S1g(L0)；Key 每轮 MTE2 换 buf（:148 等旗、:200-201 放旗递增）；Query 只在 `isFirstS2InnerLoop && s2GmOffset==0` 时重灌（:163-169），后续用 `queryL1Mte1BufIdx_ = queryL1Mte2BufIdx_ - (CeilDiv(s1gProcessSize,M_BASIC_BLOCK)-1-(s1gGmOffset>0))`（:171-172）**反推当前该用哪块 Query buf**——Mte2 写与 Mte1 读游标分离，S1 维小步进复用。
- `lightning_indexer_service_cube.h:195-197`：Query L1 buf 归还条件——`s2GmOffset+S2_BASIC_BLOCK>=s2ProcessSize && isLastS2InnerLoop` 才 SetFlag 释放（:195-197），防止最后一块还在被 Mte1 读。
- `lightning_indexer_service_cube.h:206-239`：`KeyNd2Nz` 把 S2 行按 `S2_BASIC_BLOCK_L0(128)` 分成"前分型/后分型"两段在 L1 内不同排布（:214-216 判断、:223-227 dstNzC0Stride 三态、:231-234 目标偏移三态）——注释"方便后续 mte1 …暂时只支持两个分型"，LoadData2D 的 L1 源布局必须预先按 L0 分型排好。
- `lightning_indexer_service_cube.h:243-281`：PA 版 `KeyNd2NzForPA`——`s2BlkId/s2BlkOffset` 由整除/取模推（:248-249），`keyGmOffset = blkTableGm_.GetValue(...)*blkSize*kHeadNum*headDim + s2BlkOffset*headDim`（:250-252）；**跨页边界时 `s2Mte2Size` 被 clamp 到页尾**（:258-259）——一次 DataCopy 绝不跨页。
- `lightning_indexer_service_cube.h:306-336`：LoadData3DParamsV2 复用（l1H=CeilDiv(s1g,BLOCK)、padList[3]=255"尾部数据不影响滑窗的结果"）——与 20 案例同款技巧。
- `lightning_indexer_service_cube.h:354-369`：`ComuteL0c`——`mmadParams.cmatrixInitVal=true/cmatrixSource=false`（:361-362）初值置零；**小矩阵防指令堆积**：`(m/16)*(n/16)<10` 时补 `PipeBarrier<PIPE_M>()`（:366-368）——太小使得队列来不及排空，需强制隔离。
- `lightning_indexer_service_cube.h:372-389`：`Fixp` 直出 GM——`nz2ndEn=true` + `SetFixpipeNz2ndFlag(1,1,1)`（:382-385）L0C→GM 直接 NZ 转 ND，`reluPre=1` 顺手做 ReLU（ indexer 分数无需负值）；`dstStride=actualSingleProcessSInnerSizeAlign` 按 S2 对齐步进（:378）。
- `code/op_kernel/lightning_indexer_service_vector.h:155-172`：基本块初始化三步——`ArithProgression` 生成有序索引 0..s2BaseSize（:157）；sortOut 缓冲填 -inf/-1（:158-159）；**vec1ParamGm 的 per-(core,S1) 参数区清 -1**（:161-171，注释列出字段 `needFd, s2AcSeq, s2Start, s2End, isS2End, bn2idx, s1Idx`）——GM 上给 Cube 传运行时参数的约定通道。
- `lightning_indexer_service_vector.h:235-262`：`CleanInvalidOutput`——无效 S1 行输出 `INVALID_IDX` 填充索引与 0xFC00/0xFF80 **位型 -inf**（fp16/bf16 各自位型直接 Duplicate，:247-252）——绕开 Cast 写 inf 的繁琐。
- `lightning_indexer_service_vector.h:265-349`：ProcessVec 主循环——双子核 S1 对半（`cuS1ProcNumPerAiv = 偶CeilDiv/奇FloorDiv` :281-282，输出偏移 ldS1Offset 保证连续 :307-308）；G 维按 `groupInner_=16` 切（:289，注释"按 UB 空间强制为 16"）；每个 G 组 ping-pong `tmpUb_` 里 CopyIn→DoScale→回旗（:327-348，`SetFlag(V,MTE2,pingpong)` 归还缓冲）。
- `lightning_indexer_service_vector.h:356-390`：**两级 top-k 精排**——先 `Duplicate(NEG_INF)` → `Adds` 覆盖有效长度（:358-361），索引补 -1（:364-366）；`actS1Size>4 || isSparseCountOver2K` 走 `SortAll+MergeSort` 逐 S1 维护全局 top-k（:372-379，注释"actS1Size>4 则单核 s1>2，缓存方案无法处理"）；小场景走硬件 `Sort<float,true>` 累积 4 块 S2 后一次精排（:381-390，`globalTopkUbCacheIdx=(s2Idx-blockS2StartIdx_)%4`）——**用缓存延迟精排次数换吞吐**。

---

## 二、好在哪里（可学）

1. **矩阵乘做前缀和**（63 案例 kernel_row_scan.h:20-46）：向量前缀和 reshape 成 M×K 矩阵乘全 1 上三角矩阵，B 常驻 L0B 只加载一次（kernel_row_scan.h:133-135）——把 O(N) 的串行扫描变成 Cube 的 O(N²/16²) 并行 Mmad，充分利用空闲 Cube 单元；同一底座被 SpMV（63）、分段求和（62）、多核扫描（60）三个家族复用。
2. **分块 gather 的"钳位+判等+清零"套路**（63 案例 kernel_csr_gather.h:204-221）：目标向量装不下 UB 时，把索引平移→Min/Max 钳到窗口→Compare(EQ) 判归属→gather 后 Select 清零非本块贡献→逐块 Add。每条都是向量指令，无分支无标量循环，任意大的 x 都能 gather。
3. **三连屏障语义清晰**（63 案例 spmv_v2.cpp:71-82）：`SyncGroup<FULL>`（组内 AIC+2AIV 交叉旗）+ `SyncAll<false>`（全核）+ `PipeBarrier<PIPE_ALL>`（流水排空）各司其职，组合使用从未漏；对照官方"空载核也必须进同步"的纪律（64 案例 kernel_cube_reduce.h:99-104）。
4. **位技巧替代缺失指令**（62 案例 kernel_seg_scan_single_core.h:290-330）：AscendC 无 int16 向量比较/找段起点，官方用 Muls(-1)+Adds(threshold)+Not+ShiftRight(15)+ReduceSum 五条指令数出段起点——负数比较走符号位，浮点 threshold=seg-0.1 保证整数比较安全。61 案例的 fp16 可排序位编码（kernel_radix_enc.h:104-123）同族，且**编码自逆**，排序完再跑一遍编码即解码（radix_sort.cpp:96-97）。
5. **workspace 里用原子加实现重叠段归并**（63 案例 spmv_v2.cpp:103-105 + kernel_seg_sum_vec_revert.h:117-123）：每核边界段故意重叠 1 个，`SetAtomicAdd` 包住写出——多核下段求和无需二次同步，BLAS 的 alpha 乘在写出端保持分配律（kernel_seg_sum_vec_revert.h:46-49 注释）。
6. **GatherMask 当免费压缩器**（64 案例 kernel_compress.h:185-206 / 61 案例 kernel_split.h:295-315）：一次 GatherMask 完成按 mask 稳定抽取 + 回传命中数，`DataCopyPad` 按字节精确落盘；61 案例 radix 每轮的稳定二分就是两次 GatherMask（正/反 mask，kernel_split.h:164-175）。
7. **手写事件的多缓冲流水**（17 案例 kernel_mla_prolog_split_n.h:601-633；16 案例 lightning_indexer_service_cube.h:392-404）：Init 时把 L1/L0 每缓冲的 HardEvent 全部 SetFlag 预置，循环里 WAIT/SET 配对、退出逐一归还——比 TQue 更细粒度的三级（GM→L1→L0→Mmad→Fixpipe）流水，17 案例 AIC 侧连批间软件流水都靠一个 `CrossCoreWaitFlag(FINISH_VEC_CKVKR)`（:823）钩住。
8. **LoadData3D 把 NZ 重排当卷积滑窗**（20 案例 service_cube_mla.h:446-471；16 案例 :306-336）：`l1H=m/16、l1W=16、filter 1×1、padList[3]=255`——一条 3D LoadData 完成 L1→L0 分形重排，免去逐 fractal 循环；尾部 255 填充"不影响滑窗结果"。
9. **UB 预算记账 + shareBuffer 置尾**（17 案例 kernel_mla_prolog_split_n.h:507-599）：每 InitBuffer 都累加 usedBytes，剩余全部给临时区，注释明说防越界踩固定内存——可移植的 UB 管理纪律。
10. **host metadata 驱动分核**（19 案例 scfa_kernel.h:504-515 + 20 案例 :523-598 两种风格）：host 预算（metadataGm 读区间，kernel 零计算）与 kernel 自扫（O(B×S1) 重复扫描求自己区间，省通信）两种负载均衡，按 batch 规模取舍。
11. **精度分层积累**：ReduceSum 支持性双路径（60 案例 kernel_reduce_tiles.h:88-133，硬件累加器 GetAccVal 兜底手写三级 reduce）；8-bit 输入必须 half 中转（kernel_reduce_tiles.h:150-158）；fp16 扫描输出 fp32、int8 输出 int32（cube_unit::CubeOutType 类型映射，tcuscan_utils.h:1774-1821）。
12. **Sort32 硬件排序做枢轴估计**（65 案例 kernel_topk_pivot.h:110-147）：median-of-medians 两级采样（32 组内取第 k_inner，再对中位数排序取第 k_outer），θ 恒 ≤ 真实第 k 大——给值域二分提供几乎对半切分的枢轴。

---

## 三、不容易想到的（需要注意）

1. **int16 全 1 向量用 (int16_t)257=0x0101 一次刷两个 int8**（63 案例 tcuscan_utils.h:1983-1994）：L1 InitConstValue 最小粒度 16bit，int8 全 1 要按 int16 视角写 0x0101。
2. **fp16 排序负数要翻转、最后一轮 split 再翻回来**（61 案例 radix_sort.cpp:78-81 + kernel_radix_enc.h:18-25）：int16 radix 本身能排符号位，但编码方案只修数据位——依赖"最后一轮 zeros_first 取反"恢复负序，编码/解码/末轮翻转三者耦合，缺一即错。
3. **非 32B 对齐的 gather 列索引要先 ShiftLeft 成字节偏移**（63 案例 kernel_csr_gather.h:155-158）：`ShiftLeft(cols, sizeof(T)/2)`——Gather 的索引参数是字节地址不是元素下标，fp32 时还要再乘 2（half 系数 1/2 的来历）。
4. **CeilDiv(mSize,16)+1)/2*16 的双子核对半**（19 案例 scfa_kernel.h:541；20 案例 kernel_mla.h:643）：先把 M 上取整到 16 再对半，保证两个 AIV 各自的起点都 16 对齐（向量指令 repeat 约束），而不是简单 mSize/2。
5. **同一物理地址的双 dtype 视图**（20 案例 kernel_mla.h:480 mm2ResInt32Gm；60 案例 kernel_scan_batch.h:243-249 双别名 trick）：int32/fp32 互视图省 workspace，双别名 Get 同一 TBuf 骗编译器认定无依赖——都要配 PipeBarrier 手动同步，官方注释明说"Manual synchronization is needed!"（61 案例 kernel_radix_enc.h:89-90）。
6. **跨页/跨块 DataCopy 必须 clamp**（16 案例 lightning_indexer_service_cube.h:258-259；17 案例 ComputeBlkScatterOffsets :1431-1440）：PA 分页里一次 MTE 搬运不许横跨两个 page，官方统一在算偏移处按页尾截断再循环。
7. **exclusive scan 的首元素单独写 + Dcci 刷缓存行**（60 案例 kernel_complete_rows.h:102-108）：移位输出后第 0 个元素由 Block0 写 `starting_value`，还必须 `DataCacheCleanAndInvalid<CACHELINE_OUT>`——否则别的核读到旧值。
8. **top-k 索引流的 -1 哨兵**（20 案例 service_cube_mla.h:540-542；16 案例 :364-366）：稀疏索引不足 sparseBlockCount 时以 -1 填充，消费端遇 -1 break——索引与分数用同一约定，任何一侧忘记哨兵都会读飞。
9. **bf16 的 -inf 用位型 0xFF80 直接 Duplicate**（16 案例 lightning_indexer_service_vector.h:247-252）：比 Cast(float,-inf) 再 cast 回去少两条指令且无精度歧义。
10. **sort/mmad 的 unitFlag=0b11 与 SetFixpipeNz2ndFlag**（16 案例 :363、:383-385）：Mmad 与 Fixpipe 间用 unitFlag 硬件计数同步（替代 SetFlag/WaitFlag），`nz2ndEn` 让 L0C 直接以 ND 形态落 GM——裸指令层少两轮屏障。
11. **A 矩阵整载复用**（17 案例 kernel_mla_prolog_split_n.h:1086-1097；16 案例 :163-173）：M≤32 的小 M matmul 把 A 一次进 L1，N 维所有 tile 复用；16 案例更进一层，用"读游标反推缓冲号"让 Query 在 S1 小步进时跨 S2 循环复用。
12. **ReduceSum 取标量走 GetAccVal 而非再搬 UB**（60 案例 kernel_reduce_tiles.h:95-96；62 案例 kernel_seg_scan_vec_single_core.h:242-245）：累加器直读，但注意标量读前要 V_S 事件（tcuscan_utils.h:1220-1224）。

---

## 四、容易想错的（要避免）

### 4.1 官方自己写坏/绕弯的地方（引以为戒）

1. **Compare 必须跑满 tile_len、靠 And 裁剪**（63 案例 kernel_gather_spmv.h:316-327）：uint32 按 float 位型比较跑满 tile——依赖"越界数据凑巧无害"，可读性差；64 案例 kernel_compress.h:159-161 改成先 Duplicate(0) 再 cast，正确且清晰。同一库里两种做法并存，前者属于历史包袱。
2. **kernel_topk.h 的 MAX_ITERS=10000 兜底**（65 案例 kernel_topk.h:71-72）：fp16 区间二分理论不收敛（相邻 fp16 间隔大时 min/max 无法夹紧），官方塞了 1 万次循环上限而不是修收敛判据——`same_values` 判据（:122-127）只覆盖 min≥max-1ULP，仍有重复值场景退化，工程上应优先改判据而非加护栏。
3. **kernel_gather_spmv 的 VALUE_TILE_LEN=32768 固定 UB 大窗**（63 案例 kernel_gather_spmv.h:37 + :124-183 的三分支）：首索引 0 特判 + 值域跨度判窗 + GatherMask 细分，逻辑分支多、部分 tile 的 idx 重搬（:175-178）；对比 63 案例自己的 kernel_csr_gather.h 钳位法更简洁——同一案例内新旧实现并存，应学新的。
4. **kernel_where.h:101 的 TODO 自认绕路**（64 案例）：`ArithProgression` 在循环内逐 tile 现算索引（注释 TODO "generate arithmetic progression here"），本该用算好进 GM 的索引——官方自己标注的欠账。
5. **20 案例 kernel_mla.h:574-576 的 K=576/288/96 硬编码**：注释"mla专用 这里不考虑d泛化"——把 headDim 写死进循环结构，换模型必改内核；17 案例同位置全部参数化（tiling 下发），风格差距明显。
6. **18 案例 mla_preprocess_kernel.cpp:36-138 的 90 行 tiling 手抄**：逐字段赋值易漏易错（漏一个 esqTailCoreBatch 就是静默错分核）；17 案例用 `GET_TILING_DATA_WITH_STRUCT` 一次整拷——该案例是从旧框架移植的残留。
7. **19 案例旗号双用途复用**（scfa_block_vector.h:128-135）：输入 BUF2 与输出 BUF1 共用旗号 4——省旗号但可读性/可调试性差，初学者极易在这里断错流水；新手实现应学 16 案例的按 buf 错开编号（QUERY=KEY+N）。

### 4.2 读者容易踩的坑（对照官方代码防雷）

1. **SyncAll 与 SyncGroup 语义混淆**：SyncGroup 只同步 1 AIC+2 AIV 的核组（tcuscan_utils.h:1141-1145），SyncAll 才是全核——只发 SyncGroup 而数据被别的组消费必死锁/脏读；tcuscan 全家桶的范式是"先组内后全局"双保险（spmv_v2.cpp:71-82）。
2. **标量 GetValue 前忘 V_S/流水屏障**：`vec_buf.GetValue(offset-1)`（60 案例 kernel_scan_single_core.h:103）依赖前面向量指令完成；官方在 62 案例 kernel_seg_scan_vec_single_core.h:161 显式 `ScalarWaitForVec`、16 案例 :361 用 PipeBarrier<PIPE_V>——直接抄代码漏掉这些屏障就是随机错值。
3. **GatherMask 只认 2/4 字节元素**（61 案例 kernel_split.h:78-79 static_assert）：int8 输入必须先扩宽；mask 打包结构 `packed_mask_tile_size_` 最小 32B（UB_ALIGNMENT），短 tile 不足也要按 32B 分配（kernel_split.h:70-73）。
4. **DataCopyPad 与普通 DataCopy 的边界**：压缩输出长度不定必须 DataCopyPad+ExtParams 精确字节（64 案例 kernel_compress.h:198-203）；普通 DataCopy 整块写会污染相邻输出——GatherMask 命中 0 时官方宁可 FreeTensor 也不写（:193-196）。
5. **红区/尾块的三种处理务必对齐**：Pad 后主段+尾段两遍跑（60 案例 kernel_scan_single_core.h:221-243）；seg_sum 尾 tile 不满时**不更新 running_sum**（62 案例 kernel_seg_scan_vec_single_core.h:167-170）——半 tile 的 last value 不是 tile 和，传播即错。
6. **mmad init_c 只在首个 K 块置位**（18 案例 mla_preprocess_mix_bf16.hpp:1313-1316）：`(tidx.k==0&&fidx.k==0)` 才清累加器，K 内分块累加；忘清零 = 上一 tile 结果叠加。
7. **atomic-add 的输出区必须先初始化**（64 案例 kernel_cube_reduce.h:250-259 WriteOutZero）：原子加不能当首写，官方每 AI 核首 AIV 先写 0 占位——SpMV 的 beta=0 路径同理（63 案例 spmv_v2.cpp:61-65 注释 BLAS 约定）。
8. **CacheMode 按流式数据旁路 L2**（63 案例 kernel_csr_gather.h:70-75）：values/cols 读一遍不复用要 `SetL2CacheHint(CACHE_MODE_DISABLE)`——不关会把 L2 挤爆拖垮同核组其他数据。
9. **混合模式空核占位**：纯向量 kernel 想用跨核同步必须先 `EnableCubeCores()`（tcuscan_utils.h:130-229）发一条 dummy Mmad，否则 AIC 无任务、旗号机制不成立——漏掉就挂死。
10. **编译态/运行态核数不一致**（17 案例 kernel_mla_prolog_split_n.h:312-316）：cv1:1 编译、cv1:2 运行时 vectorCoreNum 必须翻倍修正——离线调好的分核上线换调度比例直接静默错分。
11. **ND2NZ 的 dstNzC0Stride/dstNzNStride 方向**：16 案例 lightning_indexer_service_cube.h:223-228 注释"对齐到 16 单位 block"——C0Stride 是按 fractal 行对齐 16，不是元素数；抄错单位导致 L1 布局整体错位。
12. **shuffle_k 打散 K 起点**（18 案例 mla_preprocess_mix_bf16.hpp:1155-1181）：`en_shuffle_k` 时各核从 `core_idx%tdim.k` 开始转圈——不同时抢同一块 B；关掉它所有核第一拍打同一 GM 地址，L2 带宽瞬间坍塌。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比表

| 维度 | tcuscan 系（60-65） | DeepSeek 系（16-20） |
|---|---|---|
| 代码风格 | 自建工具库（tcuscan_utils.h 统一 sync/scalar/cube_unit/copy 命名空间），TQue 风格，模板+static_assert 严密 | 三个流派并存：17/19/20 用 CANN 高级 API+事件号手管理，18 用裸指令（gm_to_l1/l1_to_l0/mmad 直调），16 是两者之间 |
| Cube 用法 | **非典型**：上三角乘法做扫描/段求和（60/62/63）、全 1 矩阵乘做归约（64）、不用 Cube 但空核占位保同步 | **典型**：MM1/MM2 QK^T 与 PV、MM3/MM4 prolog 四连，L1/L0 手动多缓冲 + 跨核旗号流水 |
| 同步原语 | ffts_cross_core_sync/wait_flag_dev 裸旗（tcuscan_utils.h:1199-1211）+ SyncAll 三连 | CrossCoreSetFlag/WaitFlag 命名旗（FINISH_MM_CQ 等）+ HardEvent 多缓冲事件号 + metadata 分核 |
| 多核协同 | tile 均分 GetWorkDistribution + 段重叠原子加 | host metadata 预算（19）与 kernel 自扫均衡（20）两种 |
| 数据搬运亮点 | GatherMask 压缩（64/61/65）、分块钳位 gather（63）、SetL2CacheHint 流式旁路 | Nd2Nz/L0adData3D 滑窗重排（16/20）、PA 分页 clamp（16/17）、A 整载复用（16/17） |
| 精度策略 | fp16→fp32 / int8→int32 累加器类型映射，ReduceSum 双路径 | int8/FP8 全链路量化（17 的 pertile/per-tensor/per-channel 四分支） |
| 典型反面 | kernel_gather_spmv 三分支复杂度失控；topk 10000 次迭代兜底 | 18 的 90 行 tiling 手抄；20 的 K=576 硬编码；19 的旗号复用 |

### 5.2 与我方可迁移清单

1. **上三角矩阵乘做前缀和/段求和**（60/62/63）——直接可用于我方累计和类算子（位置编码累计、mask 累计、KV 长度前缀），B 矩阵常驻 L0B 的用法照抄 kernel_row_scan.h:133-135。
2. **钳位+判等分块 gather 套路**（63 案例 kernel_csr_gather.h:179-229）——任何"索引 gather 且源装不下 UB"的场景（稀疏索引取 K/V、embedding lookup）可整段移植。
3. **GatherMask 稳定压缩三件套**（GatherMask 回传命中数 + 命中 0 免写 + DataCopyPad 精确落盘，64 案例 kernel_compress.h:171-208）——流压缩/where/topk 索引抽取通用。
4. **UB 预算记账 + shareBuffer 置尾**（17 案例 :507-599）——我方所有复杂算子的 InitBuffer 纪律模板。
5. **退出清账**（17 案例 :786-802 / 18 案例 :1346-1352）——AIC 结束前逐 WaitFlag 归还 L1/L0 事件，防下一次 launch 撞缓存状态。
6. **组内 SyncGroup + 全局 SyncAll 双保险范式**（tcuscan_utils.h:1135-1226）——我方 AIC/AIV 混合算子的同步骨架，含"空载核也进同步"与"标量读前 V_S"两条细则。
7. **位技巧三连**：int16 比较（62 案例 :290-330）、fp16 可排序编码自逆（61 案例 kernel_radix_enc.h）、int8 全 1 双写（tcuscan_utils.h:1990-1993）、bf16 位型 -inf（16 案例 :247-252）——我方缺向量比较指令时直接套用。
8. **LoadData3D 滑窗重排 + padList[3]=255**（20 案例 service_cube_mla.h:446-471）——L1→L0 分形重排一指令完成，适合我方 attention 类算子。
9. **PA 分页 clamp 模式**（16 案例 KeyNd2NzForPA :243-281 / 17 案例 ComputeBlkScatterOffsets :1391-1450）——我方任何分页 KV 读写必须抄的跨页截断写法；17 案例的 ActSeqState 增量游标（:266-274）顺带解决 BS 合轴前缀查询。
10. **host metadata 分核 vs kernel 自扫分核**（19 vs 20 案例）——我方可按 batch 规模二选一；小 batch 用 20 的 kernel 自扫免 host 往返。
11. **A 整载 + 读游标反推缓冲号**（16 案例 :163-173）——我方小 M matmul（M=1~32 的 decode 场景）性能要点。
12. **ReduceSum 双路径 + 8bit 中转 cast**（60 案例 kernel_reduce_tiles.h:88-168）——我方归约类算子的 dtype 分派模板。

---

*文档生成：子代理 k83b-tcusa-ds；11 案例逐行阅读，tcuscan 公共文件（constants.h/tcuscan_utils.h）跨案例 md5 相同只精读一次，行号均为原文行号。*

