# 27 · whu_hyosungsink pinv —— DSL 剩余调度逐行（compact / half_pipeline / peer_tiles / block_atomic / local / peer_rows / block_local）

> 基目录：`官方参考\elec-ops-inspection\2026_elec_operator_competition\preliminary\submissioins\whu_hyosungsink\code\pinv\op_kernel\`
> 本文覆盖 8 个文件共 4,951 行：pinv_dsl_compact.h(1374)、pinv_dsl_half_pipeline.h(759)、pinv_compact.h(706)、pinv_dsl_peer_tiles.h(572)、pinv_dsl_block_atomic.h(549)、pinv_dsl_local.h(507)、pinv_dsl_peer_rows.h(263)、pinv_dsl_block_local.h(221)。
> 前置文档：12 号（pv_* 原语层、gemm_v0、Producer 消元内核）、25 号（pinv_dsl_window.h 四调度变体）。
> 行号均指原文件行号。凡由代码形态反推、未读调用链验证的结论一律标注【结构性推断】。

---

## 一、实现方式

### 1.1 总览：七种调度 + window 四变体的关系

这批文件与 25 号读过的 pinv_dsl_window.h 是同一生成器的不同"形状档位"输出，全部复用 12 号读过的 pv_*/bl_*/lv_* 原语层与跨核同步原语（pv_sync_init / pv_all_barrier / pv_cross_set0 / pv_cross_wait / pv_cross_set1 / pv_sync_all / pv_cross_wait2 / pv_cross_set2）。逐档对应关系（【结构性推断】依据：入参签名、调用点bid映射、UB大小、硬编码尺寸）：

| 文件 | 入口函数 | 解决的形状档位 | 并行粒度 | 精度 | 落点 |
|---|---|---|---|---|---|
| pinv_dsl_compact.h | PvStageCompact (L23) / PvStageCompactAligned (L704) | 方阵 m==n≤32（16 精确展开、15 特例打包） | 单 AIV 核一 job 串行 GJ | fp32 + 定点原语 | 快路径 |
| pinv_dsl_local.h | PvStageLocal (L16, 模板 tiling-key) | 方阵 33≤n≤64（33-56/57-63/64 三分支） | 单核一 job，in-place GJ | fp32 | 快路径 |
| pinv_dsl_half_pipeline.h | PvStageHalfPipeline (L683) | 中大方阵，window 化 | 每 job 2 选择者 + N 行工作者 | fp32 + **fp16 选择者** | 流水档 |
| pinv_dsl_peer_tiles.h | PvStagePeerTile (L460) / PvStagePeerPipeline (L387) | **n=200 硬编码**（13 个 16 行 panel） | 每 job 9 行工作者 + 4 列带生产者 | fp32 | 大方阵档 |
| pinv_dsl_peer_rows.h | PvDslPeerTileRows (L4) | n=200 的行侧工作者 | 与 peer_tiles 生产者配对 | fp32 | 大方阵档 |
| pinv_dsl_block_atomic.h | BlockRaw (L257) + Cube 内核×4 | n 可整除 64 的大矩阵 | AIC 64×64 块级消元 + AIV 调度 | fp32，Cube 核 | 大方阵/大 batch |
| pinv_dsl_block_local.h | BlockQuick (L4) / BlockRowGemm (L181) | 64×64 快速分解探针 / 通用 64×256 行 GEMM | 被 block_atomic 与 window.h 复用 | fp32 | 公共件 |
| pinv_compact.h | class Pinv<TAIL,PAD> (L7) | DSL 全部失败后的**手写 Jacobi 兜底** | 按 batch 分核 | fp32 + 双浮点补偿 | 最终回退 |

关键差别不在"算法"（全部是部分主元 Gauss-Jordan 求 [A|I]^{-1} 或 in-place 求逆 + 0.81 门限验收），而在**并行分工方式与核间通信机制**：
- compact/local：单核独占一个矩阵，核内串行（对照 window 变体的"分窗"思想，这里是"不分窗"）；
- half_pipeline / peer_*：**列带分工**——把矩阵按列切成列带（core 各持一竖条），每 16 列一个 panel，由"当前 panel 的 owner"把消元因子打包经 GM 工作区广播，其余核用 pv_mad_strided 把因子应用到自己的行块；
- block_atomic：**Cube 核分工**——AIC 做 64×64 块级三重 GEMM 消元，AIV 负责选块（BlockQuick 代价探针）与排布，靠 SetAtomicAdd 原子累加消除写冲突；
- half_pipeline 与 peer_tiles 的 PvStagePeerPipeline(L387) 形状、验证逻辑完全同构（对照 L683-754 与 L387-458 逐段一致），差异只在最终绑定的行内核：宏 pv_pipeline_rows/pv_pipeline_peer 在 half_pipeline.h 尾部 L756-759 被 `#undef/#define` 重绑为 common.h 的 PvDslPipelineRows/PvDslPipelinePeer（common.h L946-947 同名定义），因此 **PvStagePeerPipeline 实际调用的是 window 流水族，而 PvStagePeerTile 直接点名 PvDslPeerTileRows/PvDslPeerTileProducer**【结构性推断：依据 include 顺序与宏定义位置】。

### 1.2 pinv_dsl_compact.h（1374 行）

**cp_* 整型伪装原语（L1-21）**：把 fp32 tensor ReinterpretCast 成 int32 调整型 API。cp_zero_pad(L4) 用 Duplicate + 掩码 {0x8000800080008000,0}（每 64 元素段首置 0）；cp_scale(L8)=Muls 整型乘 4、cp_shift(L16)=ShiftRight 4 位、cp_iota(L20)=CreateVecIndex。本文件只用了 cp_zero_pad（L463/L1135，n==15 的补零路径），其余四个是死代码【结构性推断：供 8bit 定点管道用的半成品】。

**PvStageCompact（L23-702）主流程**：
- L24：`GetBlockIdx() >= batch` 直接退出；L25 InitSocState；L45 池张量 1440 float @VECCALC，L49 indices 64×uint32 @字节偏移 5760（=1440×4）。
- L71-76：AIV 判定 + job 循环 `job += blocks`。
- L80-81：`(m==n && n<=32)` 且 `15<=n<=16` 内层；**n==16 全展开分支（L82-406）**：
  - L88 `pv_load_rows(pool[0], A[offset], ..., 16,16,0,24,false)`：dstGap=24 → 行距 16+24=**40** float，即 16 数据列 + 24 空隙；
  - L91-98 求全矩阵绝对值最大：两级 sr_max（L93 按 64 宽 ×10 轮，L95 归并），V_S 同步后 GetValue(1368) 取标量；
  - L100-105 **量级防护**：magnitude<1e-1 或 ≥1.701412e+38（FLT_MAX）判 invalid；否则位运算取 2 的幂：`power_word = (bits + 8388607) & 2139095040`——8388607=0x7FFFFF（尾数掩码），2139095040=0x7F800000（指数掩码），把最大元的浮点表示向上凑到指数边界，得到 ≥magnitude 的最小 2 的幂（【结构性推断】"+尾数掩码再截指数"等价于把尾数凑满进位）；
  - L106 `pv_scale(1/power)` 归一；L108-110 pv_mul+ns_sum 算 total（Frobenius²）；
  - L114-117 **单位阵以 [A|I] 方式内联**：`pool.SetValue(i*41+16, 1.0)`，41i+16 = 40i + (16+i)，即第 i 行第 16+i 列——恒等阵从第 16 列起内嵌在 40 宽行槽里；L116 indices[i]=i*160=40×4 字节行偏移；
  - L121-124：pv_gather 按 indices 取列 0 → divisor；L125 主元门槛 `3.906250e-03f = 2^-8 = 1/256`；
  - L129-376 **16 次消元全展开**（divisor_0..divisor_15，偏移 1416..1431 = 1416+i）：每次 gather 第 c 列（base=c*4 字节）→ 判零 → `pv_scale(pivot行剩余段, -1/divisor, 32/24/16)` → `pool.SetValue(1416+c, 0)` 清掉已消列 → `pv_brcb_rows` 把因子广播到 40 宽行 → `pv_gj_update(pool[X], pool[Y], pool[640], cols, 16, 40)` 秩一更新。**缩放区间按 8 列对齐收缩**：c<8 时 32 宽、8≤c<16 时 24 宽（L129 的 32 vs L241 的 24），说明已完成的 8 列块不再触碰；
  - L377-390 验收：square_padded_rows + ns_sum + ns_acc 得 inverse_total；`cutoff = max(total*rtol², (atol/power)²)`；门限 **0.81 = 0.9²**（L388 `8.1e-1 <= inverse_total*cutoff`）；
  - L392-403 末次 `pv_scale(-1/power)` 还原量纲 → pv_store_rows(X[offset], pool[16], 16,16,24,0)：srcGap=24 从 pool[16] 起按 40 行距读 [I] 块写回 X。
- **n∈[15..16] 非 16 分支（L408-559）**：n_1 变量版；n_1==15 走特殊装载（L416 按 1 行 225 元素平铺）+ 32 条 indices.SetValue 手工展开的 gather 表（L423-454：偶数槽 i*4 字节、奇数槽 i*60 字节 → bl_index_brcb(L457)/bl_index_matrix(L459)/pv_gather_bits(L461) 重组 15×15 矩阵）+ cp_zero_pad(L463) + pv_copy_ub_rows(L465) 对齐；输出走 pv_pack15(L539/L1211) 压回 225 连续元素。
- **列主元兜底分支（L561-686）**：accepted==0 时重做全主元版本——L605 pv_mask_begin 建立活跃掩码，L610-636 pivot 循环用 pv_gather_bits+pv_abs+pv_mask_reduce+pv_reduce_scalars 选主元，**行置换编码进 uint64**：L625 `permutation |= pivot_tile << (pivot*4)`（每行 4 bit，n≤16），L659-663 输出前按 permutation 逐行 pv_copy 重排；L646-652 这里 cutoff 用 pv_sqrt(total)*rtol 而非 rtol²（等价但多一次开方，生成器不一致点）。
- L688-694：仍失败则串行调 pv_module_resident_accurate → pv_module_resident_rectangular；L696 AIC 侧调 pv_module_rectangular（12 号已读）。

**PvStageCompactAligned（L704-1374）**：整体复制品，差异（这是生成器的"对齐感知"变体）：
- L782 上界改 **6.553600e+04f = 2^16**（比 Compact 的 1.7e38 严苛 22 个数量级——只接受量级温和的矩阵）【结构性推断：Aligned 只用于已知分布温和的数据档】;
- L787-789 主元门槛动态化：`pivot_floor = power * 3.906250e-03`（随 power 缩放而非固定 1/256），并预置 `total = 256*magnitude²*1.000010`（1.000010 是全局出现的安全膨胀系数）；
- L791 单位阵写 **-1.0**（负恒等阵），因此 L1065-1070 输出前**不做** -1/power 还原（符号折叠进恒等阵）；
- L1054 用 lv_square_packed_rows + ns_sum(256)（固定 256 元素）替代 pv_square_padded_rows+ns_sum(640)；
- 消元用 pool[672] 做 brcb 缓冲（L809 等，Compact 用 pool[640]，错开 32 float 避免读写撞区）。

### 1.3 pinv_dsl_half_pipeline.h（759 行）

**hp_* 半精度原语（L10-24，同一段在 L304-318 重复一遍——两处 include guard 嵌套展开，生成器把"公共头"整段内联了两份）**：hp_mad(L14) 用 MulAddDst half 版、stride 取 pitch/16；hp_store_header/hp_load_header(L19-20) 把 GM float 指针 ReinterpretCast 成 __gm__ half 搬 16 位头块。

**PvDslHalfRows（L35-291）——行工作者**：
- L45 UB 196352 字节（192KB）；L54 pool 49088 float。
- L63-67：k= roundup8(n)，wide=roundup64(k)，`owned = ((n+cores-1-core)/cores)`（反序分配，core 大的少拿），factor_rows=roundup8(owned)，packet_stride=k+16；
- L68-82：UB 布局逐段累加：packets(owned*stride) → output(16*packet_stride) → factors → meta(64) → norms/vector/product/accumulator/scratch/red(各 wide) → row_indices/packet_indices/mapping；
- L83-89：载入自己拥有的行块（srcGap=(cores-1)*n 跳过其他核的行，dstGap=stride-k 补齐行距）；
- L93-105：condval 分支填 row_indices（i*stride*4 字节）与 packet_indices（16 条 packet_stride*4）；
- L114-245 **panel 主循环**（16 列一步，⌈n/16⌉ 轮）：
  - L117-128：从 GM W 的 meta 区（metadata = all_batch*2*n*stride + job*8192，L82）读 64 float 头块；头块 [+34]≤0.5 判 invalid、[+32] 是 power（由选择者写好，见 Selector L646-652）；
  - L137-145：panel 0 时把自己行块按 16320 chunk 乘 1/power（16320=255×64，MulAddDst 单轮上限）；
  - L148-159：读头块里 16 个选中行号 selected，**按 `selected % cores == core` 判定该行归谁**：持有者把本行从 first 列起打包成 packet_stride 宽行，写 GM `W[work + packet_begin + column*packet_stride]`（L155），并在自己 norms 槽写 -(first+column+1) 作为最终输出行号记录（L150）；
  - L161-189：cross 同步后所有核把 16 个 packet 载回 UB（L164），逐列：gather_offsets 取列向量 → `reciprocal=-1/pivot`（L171）→ 缩放 packet → brcb 因子 → **pv_mad_reuse(L30 定义，L180 调用)**：MulAddDst 64 宽 × (packet_stride/8) 轮，把 packet 逐行减到后续 packet 上（packet 内部先做 16 行的 GJ）；
  - L190-226：再把消元结果应用到自有行块：gather_offsets 从 pool[0] 取行 → brcb → **live 窗口**（L195-209）：`consumed = (column%8==7 || 最后列)`，condval_2/condval_3 生成 live_begin/live_limit——**未完成的 8 列块之后的列保持活跃、已消费块跳过**，64 宽 chunk 用 pv_mad_reuse + 尾块 pv_mad_strided（L215/221）；
  - L223-225：`selected % cores == core` 者把 packet 写回自己行区；
  - L228-244 **window 推进**：到 window_end 时把已消好的窗口列整块搬运到 GM 输出行区（L236），cross 标志 2/3/4 三连，window_end += window。
- L246-282 收尾：mapping 区 norms*=-4 再 -4 再 RINT 转 int（L253-257，把"负行号×(-8)-4"折成字节偏移），逐行 gather 出 output、算 inverse 平方和（L261-272）、按 -1/power 缩放、按 meta 记录的行号散写到 X（L273-280）；L283-287 把 valid/inverse 写回 W metadata+2048+core*8。

**PvDslHalfSelector（L329-674）——双角色半精度选择者**：
- L377 `role = core - workers`（role∈{0,1}）；L380 `split = roundup32(n)/2`（先对齐 32 再对半），L382-391 各自列宽/行距（role≠0 加 16 前缀空隙）；
- L409-455：载入本角色列带 → 分块求 local_scale/local_total → **local_power 用 while×2/×0.5 双循环凑到 2 的幂**（L429-437，与 compact 的位运算法不同实现），写 GM 8 float 汇报（L456）→ cross1 标志 4/5 两核互读（L457-470）→ 合成全局 magnitude/total/power（L464-488，`total = (sum0*ratio0² + sum1*ratio1²) * 1.000010`）；
- L494：**整带 Cast 成 half**（matrix 区 24576 half @UB 字节 131072=128KB 起，L359）；
- L505-641 panel 循环，与 Rows 最大的不同：**主元搜索在半精度列向量上做**——L545 hp_gather 取对角线起点 (pivot*(pitch+1))*2 字节；L549-566 **双段 WholeReduceMax**（remaining>128 时先 128 宽、再余段 128 宽错位比较 L555-565，用 GetReduceRepeatMaxMinSpr 同时拿值和索引，hp_index 从 bits 解出段内偏移再拼全局下标 L564-565）；主元门槛 **1.000000e-06f**（L568，fp16 场景下比 compact 的 1/256 严 250 倍【结构性推断：补偿 half 的 10 位尾数】）；
- L580-600 消元：hp_copy/hp_scale 管因子行 → hp_brcb 广播 → **hp_mad 按 128 列 × 255 行切块**（L590-594，255=MulAddDst half 行上限）→ 行交换（L596-599）；L602-641 panel 结束把剩余列带收拢（hp_rows L623）、permutation 平移、owner 交接（L609-618）；
- L519-537 **头块（16×16 pivot 块）经 GM 半精度通道互换**：owner 用 hp_store_header 写 W+3072（L521），另一角色 hp_load_header 读回（L531），cross1 标志 7/9 握手；
- L642-655 每 panel 的 power/total/valid 写进 records 表（panel*64 + records），role==1 者落盘（L649-653）——这正是 Rows 侧 L120 读的 meta 头。

**PvStageHalfPipeline（L683-754）编排器**：
- L706 **角色分配**：`if ((blocks*2/batch) <= (bid % per) + 2)` → 每 job 的最后 2 个 bid 槽做 Selector（peer），其余做 Rows【结构性推断：bid%per ∈ [0,per)，+2 ≥ per 即最后两槽】；
- L713-739 验收：逐 batch 读每核 valid/inverse（W metadata+2048），inverse_total 求和；读 power/total（L727-728）；`cutoff = max(sqrt(total)*rtol, atol/power)`；三重门限：`inverse_total*cutoff² ≥ 81` 或 `total*inverse_total ≥ 3.6e9` 判败（L736）——**81 = 9² 与 3.6e9 是流水档专属阈值**（compact 档是 0.81，此处松弛 100 倍，因为多核半精度误差更大）【结构性推断】；
- L744-750 失败则全员 pv_sync_all 后 bid<batch 的核转 pv_module_rectangular 兜底（12 号的 Producer 消元内核）。

### 1.4 pinv_compact.h（706 行）——唯一手写文件

非生成代码：`class Pinv<TAIL, PAD>` 模板类，include pinv_cube_residual.h / pinv_wide.h(L62) / pinv_vector_precision.h(L125)。TAIL=尾块（cols%8==7）、PAD=编译期定宽特化。
- L19-20 VS()/SV() 同步对；L21-41 Load/Store（DataCopyPad + 全套 HardEvent）、ReadRow/SaveRow（t.local 时 UB 内 DataCopy，否则走 GM work）；
- L42-47 Dot：r8≤64 用 WholeReduceSum 否则 ReduceSum；
- L48-57 CacheNorms：并行时按 `PinvVectorBlockCount()` 步长分摊列，把 ‖row‖² 存到行尾 s 槽（L52 x.SetValue(s,a)）；
- L127-146 **BatchEliminate——Dekker/TwoProd 补偿消元**：kSplitFactor 拆高地位（L129-133 bh/bl、qh/ql），12 个 Mul/Add 项重组 u*h 的精确积（L134-140），x 的误差全部进 y 尾数（L141-145）——这是双浮点单核消元的标准展开；
- L148-282 CompactInverseLegacyLanes<LANES>：[A|I] GJ。vectorQuick 路径（L176-219）：Gather 列 + **WholeReduceMax 掩码选主元**（L185-187 pivotMask=`((1<<n)-1) & ~((1<<p)-1)` 同时取值与下标）+ Brcb/MulAddDst 一步完成 n 行秩一更新（L211-216）；非 quick 走 t.inverseTile 分块 + 标量因子（L220-231）。PAD>0 时 L285-288 转发到 `LANES=PAD-1`（cols%8==7 → 15 列特化，与 DSL 的 n==15 特例同一动机）；
- L290-428 CompactInverseBody：多出 **logicalPivot**（L316/L326-360）：vectorQuick 且非尾块时不做物理行交换，用 `available` 位掩码标记已用行（L354）、pivotOrder 记录（L355），输出前 L415-421 按 pivotOrder 用 lowMatrix 做目标行搬移——省去每步两次 rowLength 的 DataCopy 行交换；
- L429-488 AccurateLocalInverseBody：全双浮点版（stride>64 时用，L570-571）；
- L489-562 CompactQuickLogical<PAD>：编译期 pitch=2*PAD+8 的紧布局特化，TAIL 版用 GatherMask(matrix, lowMatrix[PAD], uint8_t(7), true, n, ...) 压缩输出（L552）——与 DSL peer/local 的 bl_gather+lv_pack_mask 同源手法；
- L563-574 LocalInverse 分诊：PAD 特化 → stride≤64 ? CompactInverse*Body : AccurateLocal；
- L576-617 Init：按 t.parallel/t.localInverse/t.rows≤32 条件分配 6 个 TBuf，batchCalc[8] 每片 areaSize=t.inverseTile*stride；
- L618-705 Process 主流程（**单侧 Jacobi SVD 兜底**）：逐 batch 建增广行（m≥n 时按列 Gather 取 A 的第 i 列，L626-630）→ scale==0 直接零输出（L636-639）→ 归一 → Jacobi 扫描（L653-679）：discorard 由 kJacobiDiscardMargin/kJacobiRoundoffFloor 双重夹逼（L649-651），旋转角 tau/z/c/sn 标准公式（L663-666），norm 缓存切换按 `changed < kJacobiNormCacheRatio*cols²`（L678）→ 阈值裁剪 kept/1/(a*scale)（L684-690）→ **rows≤32 且全保留且 scale<0.001 时走 AccurateFull 双浮点全量重做**（L691）→ 最终 X = Σ inv_i · row_i 投影（L692-702）。

### 1.5 pinv_dsl_peer_tiles.h（572 行）——n=200 专用档

**pp_mailbox 原语（L5/L9）**：pp_mailbox_cache = `DataCacheCleanAndInvalid<float, SINGLE_CACHE_LINE, CACHELINE_OUT>`（让本核对 GM 邮箱槽的写立刻冲出 L1/L2），pp_mailbox_load = `*reinterpret_cast<const volatile __gm__ float*>(phyAddr)` 直读。**这是全工程唯一的" volatile GM 自旋锁"实现**，其余档位都靠 pv_cross_set/wait。

**PvDslPeerTileProducer（L17-381）列带生产者**（n=200 全硬编码）：
- L68-87：role=core-9；k=200；own_width 按 role 0/1/2/3 = 64/48/48/40（列带宽度 64+48+48+40=200 ✓）；**L86 `pitch = 72` 强制覆盖前面算的 pitch**（魔法数：72=64+8，实际行距定死）；capacity=72*200=14400；
- L94-97：初始化两个邮箱槽 W[(all_batch*182400 + job*8192 + role*32) + 6656]（**owner 完成标志**）与 +6848（**角色消费标志**）并立即 cache 冲刷；
- L104-112：source_column 0/64/112/160（各列带起点）；
- L117：载入列带 `pv_load_rows(..., 200, actual_width, 200-actual_width, pitch-own_width)`；
- L123-185：本地 scale/total/power（同 Selector 的 while 凑幂法），写 GM +6400 区 8 float（L149）→ cross0 标志 4 → 四带互读合成 magnitude/total（L157-181）；
- L192-369 **13 个 panel**（⌈200/16⌉=13）：owner 判定 L196-204（panel≥4→1、≥7→2、≥10→3，即 4+3+3+3=13 ✓）；
  - L217-231 panel>0 时**对四个角色的消费邮箱自旋等待**：`observed < panel && polls < 10000` 循环，**polls≥10000 判 valid=0（超时看门狗）**；
  - L232-240 owner 把本 panel 的 16 列宽头块写 GM +3072（`pv_store_rows(W[...+3072], pool[matrix], size=剩余行, 16, pitch-16, 0)`），MTE3_S 同步后写邮箱 +6656=panel+1 并冲缓存；
  - L241-258 非 owner 自旋等 +6656 达到 panel+1（同样 10000 次上限），再 MTE2 载回头块进自己的 matrix 区；
  - L263 所有人写自己的消费邮箱并冲缓存；
  - L265-314 消元：pv_iota/pv_scale_indices 建列偏移表（pitch*4=288 字节/行，L267）→ 逐 pivot：gather_offsets 取列（L272，(pivot*(pitch+1))*4）→ whole_max 选主元 → **records 表记 permutation 与 1/divisor**（L291-292）→ 因子行 scale/brcb（L295-301）→ **pv_mad_strided 64 列 × 255 行分块**（L303-307）→ 交换行（L309-312）；
  - L315-353 panel 收束：drop=block（owner）/0，own_width-=drop，next_owner 按 (block/16+panel) 与 4/7/10 比较（L325-333）——**owner 身份在 panel 内部随列推进而交接**；
  - L359-368：power/total/valid 写 records 表 panel*64+records+32..34，role==3 者落盘 GM（L362-365，与 HalfSelector 的 role==1 落盘不同）。
- L370-378 收尾：valid 写 W+2048+core*8（每核 8 float 槽）。

**PvStagePeerPipeline（L387-458）**：与 PvStageHalfPipeline 逐行同构（角色分配 L410-414、验收 L417-443、兜底 L448-454），仅宏绑定不同（见 1.1 表）。

**PvStagePeerTile（L460-572）——9+4 编排器**：
- L486-496 bid 映射：`bid < batch*8 且 bid%2==0` → 生产者（core = bid%8/2 + 9）；其余 → 行工作者（worker_index = bid-batch*4 或 bid/2，job=wi/9, core=wi%9）【结构性推断：batch*8 个偶数槽当生产者、batch*9 槽当行工，超出 batch*9 的 bid 只参与 cross 信号】；
- L497-512：core≥9 → PvDslPeerTileProducer；否则 PvDslPeerTileRows；job≥batch 的富余核**空转 13 轮 cross0 标志 0/1 set+wait**（L506-511）补齐屏障次数；
- L515-547 验收（bid<batch）：读 13 panel × 8 float 的 valid/inverse（L516-525），power/total 在 W+...（L529-530），同样 81 / 3.6e9 双门限（L538），结果写 W+7040 每 batch 8 float（L544）；
- L549-557 全局 valid 聚合（任一 batch 失败即全败）→ bid==0 写 S[0]/S[31]（L558-561）→ 失败兜底 pv_module_rectangular（L562-568）。

### 1.6 pinv_dsl_peer_rows.h（263 行）——行侧对偶

- L32-46：k=200、owned=(208-core)/9（**208=200+8 冗余**，core 0..8 分摊）、packet_stride=216（200+16）、行距 **456**（packets 区 owned*456，L37/47——456=200+256？行槽 200 数据 + 256 尾隙【结构性推断：给 window 写出留 256 列缓冲】）；
- L51：载入 `A[job*40000 + core*200]`（40000=200²）起 owned 行、srcGap=1600（=8*200 跳 8 行）；
- L57-69：row_indices=i*1824（=456*4 字节）、packet_indices=16 条；
- L80-212 panel 循环与 Producer 对偶：读 panel 头块（W all_batch*182400 + job*8192 + panel*64，L84）、[+34] valid、[+32] power；**panel 0 缩放**（L101-109，chunk 步长 16320）；写 packet（L112-124，`selected % 9 == core` 判归属）；读 packet 做包内消元（L127-145，`max(panel*16,184)` 是尾部不足 16 列的裁剪）；把消元应用到自己行块（L146-193，live 窗口同 HalfRows、**mad_strided stride 参数 57=456/8**，L186）；
- L195-211 window 写出（到 W job*91200 + core*k 起，91200=456*200）；
- L213-251 收尾：mapping 区 norms*-4 -4 cast + **pf_shift(+k*4 字节)**（L220-227，把行号折成 456 行距字节偏移）→ pf_indices/pv_gather_offsets 整块取出 → mul/reduce_sum 得 inverse（×1.000010，L242）→ -1/power 缩放 → 按 meta 行号散写 X（L246-249，40000=200²）；
- L252-256 valid/inverse 写回 all_batch*182400 + job*8192 + core*8 + 2048。

### 1.7 pinv_dsl_block_atomic.h（549 行）——Cube 核块级消元

**ba_atomic_on/off（L5-6）**：`SetAtomicAdd<float>()` / `DisableDmaAtomic()`——让随后的 Fixpipe/Fix 对 GM 写变成硬件原子加。

**BlockInplacePanel（L10-46）**（AIC）：64×64 D 块 × P 的 64×128 面板 → 写回 P 同址（br_load_a_shape(L35) → copy_gm_to_l1(L36) → gemm_v0(L38) → copy_l0c_to_gm(L40)），无原子。行/列数用三元裁剪 `64<=...?64:(0<...?...:0)` 处理边界（L36/40）。

**BlockAtomicRows（L50-90）**（AIC）：64×64 因子块 × P 256 宽面板，结果**原子加**回 P（L81 ba_atomic_on → L82 copy_l0c_to_gm → L84 off）。L75 跳过 start_row 对角块。

**BlockChainRows（L100-162）**：链式两 GEMM：F(64×64)·Dinv(64×64) → **bc_store(L96, Fixpipe CFG_ROW_MAJOR V220) 存 Tmp** → 再 Tmp·P(64×256) → 原子写 Y（L150-157）；对角块直接 D 进第二级（L143-145）。

**br_late（L171）**：`CrossCoreSetFlag<2,PIPE_FIX>(12)`——lookahead 提前放行标志。

**BlockLookaheadRows（L176-253）**：先做 lead 64 列（L210-235），**pc_done(L236) 放行 Vector 侧后再做 tail 192 列**（L237-250）——把 AIV 侧工作与 Cube 尾块重叠。

**BlockRaw（L257-548）全流程编排**：
- L289-296：lookahead 仅当 `batch*n == blocks*64`（恰好一 stage 一轮核数）；row_tile = blocks*64 ≤ batch*n ? 32 : 8；
- **AIC 侧 L299-320**：n/64 个 stage，cube_swap 双缓冲（stage 奇偶换 source/swapped 基址），`pv_cross_wait2(8)` 等 Vector 侧 → br_lookahead_chain/br_chain → br_late / pc_done。
- **AIV 侧 L321-546**：
  - L327-352：每 job 每核分段求矩阵最大元 → 写 S[batch*32 + bid*8]；
  - L354-378：bid<batch 汇总出 power（<1e30 防护，L363）写 S[bid*32]；
  - L383-397：按 power 缩放行块 → 双写 W[source+row*n] 与 W[(batch*n*n)*11 + row*n]（**11 份矩阵区之一**，双副本供 stage 间乒乓）；
  - L399-511 **stage 主循环**（n/64 轮）：
    - L406-414：quick 探针索引（lookahead 时按 (bid/2) 重排、奇数 bid 闲置）；
    - L415-429：**br_quick_strided(W, source+job*n*n+position*n, quick 缓冲, blocks, n)**（宏在 pinv_dsl_window.h:2389 定义，映射到 block_local.h 的 BlockQuick，实参把 pitch 定为 64）对每个候选 64 列块做快速分解，产出 admitted/cost（读 W[...449 区 + qi*32]，L419-423），成本写汇总表（+448 区，L427）；
    - L436-459：bid<batch 逐行块挑 cost 最小的候选块 `chosen`（L442-450），行首者把 (best, position) 写 S[stage*batch*32 + ... + 512]；
    - L460-502：**构建因子块与换位矩阵**：读 64 列 → 对角区间填 0、其余乘 -1（L471-475）→ 写 F 区（+384 偏移）；对角行在换位矩阵里放 1.0（L485-489，下标公式 `(n*(lane+1) + row%in + lane - stage*64 - 64)`）→ 双写 swapped 区与 D 区（L492-501）；
    - L505-510：sync_all → cross_set2(8) 通知 Cube → cross_wait2(10)；
  - L515-543 **最终列重排**：读 S[512] 里每 stage 的 chosen，手工选择排序把 21200 起的列号表换序（L528-533），按序搬列到 (batch*n*n)*8 输出区（L534-541）。

### 1.8 pinv_dsl_local.h（507 行）——方阵 33..64 in-place 档

- L11-15：`template<uint32_t PvLocalKey = TILING_KEY_VAR>`（**用编译期 tiling key 特化整棵内核**，TILING_KEY_VAR 由宏注入）；
- L29：UB 77344 字节；pool 19136 float @32、indices 64×u32 @76576、order 128×u32 @76832；
- L109-492 三分支：
  - **33..56（L111-235）**：行距 120（56 数据 + 64 单位阵），dma_pad=roundup8(n)；li_abs_packed(L124，56 宽打包绝对值) 求最大元；位运算取 power（L135）；lv_index_iota/lv_index_scale(480=120*4 字节) 建列偏移（L145-147）；主元循环（L160-192）：gather 列 → mask_reduce/reduce_scalars → **order[pivot]=(pivot_tile*4) 与 order[56+pivot_tile]=(pivot*480+224)** 双向置换表（L174-175；224=56*4 字节，单位阵列区行内偏移）→ 因子缩放（active=64，L183-187）→ brcb+pv_mad_strided(64 宽, stride 15=120/8, L190)；验收（L193-203，0.81 门）；输出：bl_index_brcb/bl_index_matrix/bl_gather（L211-215，用置换表对 56×56 结果做全矩阵 gather 重排）→ n%8≠0 时 lv_pack_mask(L218，GatherMask uint8_t(7) 模式压前 n 列) → 两种 store（L223-227）；
  - **n==64（L237-357）**：行距 80（64+16，**无独立单位阵区**）；**in-place GJ**：L301 `pool[pivot*80+pivot_tile] = divisor + 1.0`（对角元加 1.0 = 恒等阵对角叠加进 A 本体），**recovered/previous 延迟写**：L302-304 先把上一轮 pending 的 recovered 写到 previous 行的 pivot_tile-1 处，再令 recovered=-1/divisor、previous=pivot*80——即主元行的 -1/divisor 到下一轮才落到正确位置（【结构性推断】把 [A|I] 消元折进 in-place，省 64×64 单位阵区）；lv_mad_factor16（L8，dstStride=2 的 MulAddDst，pitch=10=80/8，L315）；验收同上；输出 bl_* 重排（L341-345）+ store（L349）；
  - **57..63（L359-489）**：行距 72（64 数据 + 8 隙），列偏移 288=72*4（L394/422），mad_strided stride 9=72/8（L440）；in-place 同 64 档（L426-429）；验收这里改用 sqrt(total)*rtol 版 cutoff（L460-464，与 compact 兜底分支同款）；输出（L472-480）。
- L493-499：失败转 pv_module_resident_accurate/rectangular；L500-502 AIC 侧 rectangular。

### 1.9 pinv_dsl_block_local.h（221 行）——公共件

- **BlockQuick（L4-170）**：64×64 快速求逆探针（被 window.h:2389 的 br_quick_strided 宏以 `pitch=64, job=0` 调用）。流程与 local 的 64 档完全一致（in-place GJ、recovered/previous 延迟写 L96-99、bl_* 重排 L146-150），差异：
  - L55 装载用 `max(m-64,0)` srcGap（从 job*4096 起的 64×64 块）；
  - L60 **不算 abs 最大元**（跳过量级防护，直接假设已归一——探针场景 power=1 固定）；
  - L127 `condition = total*inverse_total`（**用谱条件数估计当质量指标**）；L134-138 rejected 还检查 inverse_total 的指数位是否全 1（**溢出→inf 判据**，`bits & 0x7F800000 == 0x7F800000`，L135-137）；
  - L162-167：accepted/condition 以 int 位图案写 S[job*32]、S[job*32+1]（float/int union 重解释，L165-166）。
- **br_cube_sync（L177）**：`CrossCoreSetFlag<0,PIPE_FIX>(6); CrossCoreWaitFlag<0,PIPE_MTE2>(6)`——Cube 核间标志 6。
- **BlockRowGemm（L181-220）**：通用 64×256 GEMM 三件套，三维网格 iteration（batch × rows/64 × cols/256，L206-207），A 以 `inner` 为主距的**列序块**（br_load_a_shape 以 inner 作 K 步，L208），C 写回同行距（L213）。宏 br_row_gemm(L221) 绑定偏移。

### 1.10 调度对比表（核心问题正面回答）

| 维度 | compact | local | half_pipeline | peer_tiles/rows | block_atomic(+block_local) | window(25号) |
|---|---|---|---|---|---|---|
| 形状 | 方阵≤32 | 方阵33..64 | 方阵中大 | n=200 硬编码 | n%64==0 大阵 | 通用窗口 |
| 分工 | 单核整阵 | 单核整阵 | 2 选择者+K 行工 | 4 列带生产者+9 行工 | AIC 块消元+AIV 调度 | 行窗/生产者窗 |
| 单位阵 | [A\|I] 内嵌（col16 起） | in-place（对角+1.0，延迟写） | [A\|I]（packet+k 区） | [A\|I]（packet+k 区） | 块级 [F\|I] 换位阵 | Prepared 预置 |
| 主元 | 固定对角+全主元兜底 | 全主元(mask_reduce) | 半精度双段 reduce | whole_max+看门狗 | **BlockQuick 代价探针选块** | 窗内全主元 |
| 核间通信 | 无 | 无 | GM meta 头+cross | **GM 邮箱自旋(10000 上限)** | atomic add+cross2 | cross 三连 |
| 验收门 | 0.81 | 0.81 | 81 + 3.6e9 | 81 + 3.6e9 | 无（交给上层） | 81 系 |
| 兜底链 | resident_accurate→rectangular | 同左 | rectangular | rectangular | （由宿主层） | 同层 |

---

## 二、好在哪里

1. **位运算取 2 的幂一步到位**（compact L104-105/L486-487/L590-591，local L135-136）：`(bits + 0x7FFFFF) & 0x7F800000` 把最大元的指数向上取整为 2^k，替代 while 乘除循环（HalfSelector L429-437 用的恰是慢版）。配合"先 1/power 归一再 -1/power 还原"，全流程数值范围可控，同时 total 用 power 折算到同一量纲做验收。
2. **[A|I] 不真建 I**：compact 把恒等阵塞进行尾空隙（41i+16=40i+(16+i)，L115）；local/block_local 干脆 in-place（对角 +1.0 加进 A 本体，local L301/426、BlockQuick L96），配 recovered/previous 延迟写把 -1/divisor 精确落到位——UB 省 64×64，且消元与求逆同循环完成。
3. **8 列块 live-window**（HalfRows L195-209、peer_rows L152-186、compact 的 32/24 宽收缩 L129/L241）：消元按 8 列一组推进，组内列保持活跃、完成即冻结——把 Brcb 广播开销摊到 8 列，还顺带避免了重复消已消列。
4. **主元搜索的硬件原语利用**：WholeReduceMax 用 64 位掩码既取最大值又取下标（pinv_compact L185-187），>128 时双段比较+GetReduceRepeatMaxMinSpr 拼 index（HalfSelector L549-566）；mask_begin/mask_reduce/mask_remove 维护活跃列集（compact L605-623）。
5. **看门狗自旋锁**（peer_tiles L221-229/L245-253）：GM 邮箱 + DataCacheCleanAndInvalid 单缓存行冲刷 + volatile 直读，poll 上限 10000 后置 invalid——死锁可观测、可降级，比裸自旋安全。
6. **代价探针选块**（BlockQuick + BlockRaw L415-459）：对每个候选 64 列块先跑一次廉价分解，用 total*inverse_total（条件数代理）选最优块再做正式消元——把"选主元"升级成"选块元"，Cube 核利用率和数值稳定性双收。
7. **lookahead 重叠**（BlockLookaheadRows L236-250）：lead 64 列算完即 pc_done 放行 Vector 侧，tail 192 列与 AIV 工作并行；配 br_late 的 PIPE_FIX 标志（L171）。
8. **验证门限按精度档分级**：compact 0.81（0.9²）vs 流水档 81（9²）+ 3.6e9 条件数硬顶（L736/L440）——承认多核+half 的误差预算，宁可降级兜底也不冒险输出。
9. **手写兜底类的工程化**（pinv_compact）：norm 缓存按 changed 比例动态切换（L678）、scale<0.001 且 rows≤32 时自动升级双浮点全量（L691）、vectorQuick/logicalPivot 两级开关（L315-316）——快慢路径不靠调用方选，靠数据自身性质现场分诊。

## 三、不容易想到的

1. **宏重绑定实现"同形不同核"**：half_pipeline.h 尾部 L756-759 把 pv_pipeline_rows/pv_pipeline_peer 从 PvDslHalfRows/Selector 重绑到 common.h 的 PvDslPipelineRows/Peer（common.h L946-947）；于是 PvStageHalfPipeline(L683) 编译时绑的是 Half 族，而同样代码形状的 PvStagePeerPipeline(peer_tiles L387) 绑的是 Pipeline 族——**同一个编排器源码通过 include 顺序换实现**，一处修改两档受益。想模仿必须先理解 #undef 位置即绑定时刻。
2. **41i+16 的来历**：不是行距 41，而是 40i+(16+i)——[A|I] 布局下第 i 行单位阵对角在第 16+i 列（compact L115）。同样 480/320/288 分别是 120/80/72 行距的字节数（local L147/273/394），224=56*4 是单位阵区行内偏移（local L175）。这批下标全是"行距×4"与"区起点×4"的复合展开。
3. **16320 = 255×64**（HalfRows L138、peer_rows L102）：MulAddDst 单次 rows 上限 255、列块 64，分块循环边界全部由此派生；hp_mad 的 255 行上限同理（HalfSelector L591-592）。
4. **行号复用为数据**：HalfRows 把"输出行号 -(first+column+1)"写进 norms 槽（L150），收尾时 `*=-4, -=4, RINT` 折成字节偏移（L253-257）——排序信息不占额外空间，藏在归一化向量里。
5. **inbox 邮箱的三重语义**（peer_tiles）：+6656 是"owner 的 panel 完成号"、+6848 是"各角色消费到的 panel 号"、+6400 是四带的 scale/total 汇报——一个 8192 字节/job 的 GM 元数据区被切成 3 类邮箱 + records 表（panel*64），全部手工定址。
6. **负恒等阵折叠**（CompactAligned L791 写 -1.0）：省掉收尾一次全池 pv_scale(-1/power) 之外的符号翻转，把符号并进单位阵初值。
7. **condval 结构化分支**：生成器把所有 `if/else` 编译成 `uint32_t condval_N = cond ? a : b;`（HalfRows L94-100/L129-135、peer_rows L58-64/L153-185、peer_tiles 的 owner 判定）——向量核里消除真正的分支跳转，全部变成可向量的选择；六连 condval_4/5/6（peer_rows L168-185）把同一个 consumed 布尔在三个操作数位置各展开一份。
8. **填充核的伪装**（pv_compact 头 cp_*，L4-20）：用整型 API 通道做 fp32 运算（Muls/ShiftRight int32），是给"按位处理"场景预埋的原语；cp_zero_pad 的掩码 {0x8000800080008000,0} 让 Duplicate 只清每段第 1/17/33/49 元素——一种"每 64 元素清 4 个"的稀疏填充。
9. **验收指标的三种写法并存**：compact 主路 `inverse_total * max(total*rtol²,(atol/power)²)` vs compact 兜底/local 57-63 `inverse_total * max(sqrt(total)*rtol, atol/power)²`（多一次 V 管道 sqrt）vs 流水档 `81 与 3.6e9` 硬顶——同一数学判据 (‖A⁺‖ 相关界) 的三种实现，生成器没有统一。

## 四、容易想错的

1. **Compact 与 CompactAligned 不是对齐/不对齐的装载差异**：Aligned 分支改了量级上界（2^16，L782）、主元门槛（power*2^-8，L787）、恒等阵符号（-1，L791）、验证面积（256 而非 640，L1056）——是**更严苛的验收档**，不是排版优化。
2. **peer_tiles 的 pitch=72 覆盖**（L86）：前面 L79-85 按 own_width+16 算出的 pitch 直接被 `pitch = 72` 覆盖，64 带的行距也是 72——代码顺序上像 bug，实际是刻意的统一行距（三带共列区）。照前几行"理解"会得出错误行距。
3. **owned=(208-core)/9 的 208**：不是 200，加 8 是让 core 0..8 分摊后自然覆盖 200 行（core 8 得 22 行？(208-8)/9=22，实际最后一组只有部分有效行）。照 200 推会算错分摊。
4. **window 参数为 0 时 packet_begin 恒 0**（HalfRows L129-135 condval）：window==0 时所有 panel 写同一 GM 区（逐 panel 覆盖）——这不是"关窗口"而是"全量直写"，两语义共存一个 condval。
5. **BlockRaw 的 448/449 相邻偏移**：quick 探针结果区起点用 `batch*n*449 + qi*32`（L419/422），汇总表用 `batch*n*448`（L427/436）——相差整一个 n。是生成器区间端点的 off-by-one 风格排布，不是笔误；照"同一个表"理解会读错成本数据来源。【结构性推断：449 区放每块 32 float 的原始结果，448 区放选优后的 8 float 汇总】
6. **Br 的 (batch*n*n)*N 大偏移**：W 里 2/4/6/8/11 倍矩阵区并存（L294-301、L394、L478、L495、L539），是 source/swapped 双缓冲 + F/D/P/Tmp/Y 多区段的扁平手工分配；11 区（L394）是缩放矩阵的第二副本，不是笔误多写。
7. **HalfSelector 的 1e-6 主元门槛**（L568）远严于 compact 的 1/256：half 尾数 10 位，直接搬 1/256 会在半精度里放进垃圾主元——两档门槛不可互换。
8. **生成代码的死变量陷阱**：compact L67-70 best_1/pivot_1/shift_1/shift（部分未用）、HalfRows 的 peak（L59，赋值 L214 后从未用）、local 的 condition=1e30（L115/240/362，从未比较）、peer_tiles 的 best/chunk 只在探针循环里用——**照变量名猜语义会带进幻觉**，这些是生成器模板槽位未填满的残骸。
9. **local 的 accepted_slot 中转**（L108/L235/L357/L488/L491）：三分支的 valid 各自写 UB int 槽再统一读出——照寄存器变量理解会在跨分支处接错链；本质是生成器把"分支汇合点"显式物化。
10. **模板 PvLocalKey（local L11-15）与 TAIL/PAD（pinv_compact L6）是两套特化机制**：前者按 tiling key 展开整内核（DSL 生成），后者按尾块/定宽展开（手写类）。同名"特化"不同入口。
11. **br_quick_strided 定义在 window.h（L2389 宏）而实现在 block_local.h（BlockQuick）**：跨文件宏+函数拼装，单独读任何一个文件都会以为它未定义或无调用方。
12. **成本探针不算 abs 最大元**（BlockQuick L58-59）：power 固定 1，直接 pv_mul 求平方和——照 compact 流程预期"先防护后归一"会以为漏了代码；探针场景输入已被上层归一（BlockRaw L390 先做过 1/power）【结构性推断】。

## 五、与我方对照

以 06 号（我方 snnu_致远队 v154）为基准：
1. **主元策略差距**：我方 DSL 快路径以固定对角+线性扫描选主元为主；对方三档齐备——位运算 2 的幂防护（可整段移植，纯标量位操作）、WholeReduceMax 掩码选元（pinv_compact L185-187 一行顶我方一层循环）、块级代价探针（BlockQuick）。建议优先移植位运算取幂与 WholeReduceMax 双返回值选元。
2. **[A|I] 布局**：我方普遍显式开辟单位阵区；对方的"行尾空隙内嵌 I"（compact 40 宽行）与"in-place 对角 +1.0 + recovered 延迟写"（local L301-304）都能省一块 64×64 UB。我方 64×64 场景可直接套 in-place 方案。
3. **验收门限分级**：我方单一 0.9² 门；对方"单核 0.81 / 多核 half 81+3.6e9 / Aligned 更严"的分档思路值得照抄——门限应与实际误差预算（核数、精度、算法）绑定，而不是全局常数。
4. **核间同步选型**：我方跨核协调基本靠 SetFlag/Atomic；对方的 GM 邮箱（cache 冲刷 + volatile 读 + 10000 看门狗）在"owner 轮转"类分工下比我方方案多一层超时保护，可作 AIV 侧大规模分工的模板。
5. **生成代码的可读性代价（反面教材同样重要）**：condval 六连（peer_rows L168-185）、两份重复的 hp_* 头（half_pipeline L10-24 与 L304-318）、死变量、pitch 覆盖（peer_tiles L86）、448/449 偏移——我方手写调度若借鉴其分工思想，务必保留命名与注释；对方这套代码没有文档几乎不可维护，四、节列出的每个坑都可直接进我方 code review 清单。
6. **手写兜底层的价值**：pinv_compact.h 的 Jacobi 兜底 + 双浮点升级 + norm 缓存是"快路径失败也不塌方"的保底设计；我方目前快路径失败后直接走慢路径，缺一个介于两者之间的中间档（vectorQuick/logicalPivot 这种按数据性质现场分诊的开关）。
7. **可立即借用的三行级技巧**：`(bits+0x7FFFFF)&0x7F800000` 取幂；`pivotMask=(1<<n)-1 & ~((1<<p)-1)` 配 WholeReduceMax 一步选元；`16320=255*64` 的分块上限常数。
