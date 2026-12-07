# sync_86 · 86 号文档（收官 J：_cann_ref 优化参考库 + 官方赛题样例 + CANN 案例三大件 04/48/25）手册增补

> 来源：86_收官J_cannref与三大件对照注释.md（_cann_ref 04 优化参考库 + elec-ops 三仓库样例 + 04-all-gather-matmul / 48-quant-batch-matmul / 25-ffn，实读 ≈9,600 行精读 + 结构扫描，md5 排重避开 75/81/82 号）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S86-1 | vf_story README.md:1133 | **归约跨块折叠默认 ZEROING 会清 mask 外 lane**，抹掉前面块已折进的数据——跨块 Max/Add 必须显式 `MaskMergeMode::MERGING`；只有 ra 轴（行循环内 mask 恒定）可用默认 ZEROING。我方所有 VF 归约立即排查。
- R2-S86-2 | vf_story README.md:1134 | `StoreUnAlign` 与 `StoreUnAlignPost` **必须成对**，Post 冲刷尾残留——漏 Post 则最后一行输出不落盘（官方原文"高频 bug 点"）。
- R2-S86-3 | scalar_story README.md:370-372,512 | **结构体内动态下标数组阻断整个结构体的常量传播且沿嵌套向上污染父结构体**——`event_t arr[2]` + 运行期下标这种"看似无害"写法让编译器放弃全成员常量折叠，Load/Store 暴涨；数组成员必须拆独立标量。
- R2-S86-4 | quant_batch_matmul_v3.cpp:161-173 | SPLITK 路径**先 `BmmDequantInitOutput` 清零 y 再新建 `TPipe tPipeOp`**——两个 TPipe 有顺序依赖，共用 pipe 或漏清零都错；同族改写时清零步骤不可挪到并行段。
- R2-S86-5 | all_gather_matmul_tiling.cpp:183-190,595 | AllGatherMatmul 的 gatherIndex/isTransA/commTurn **实际只接受唯一值**（0/false/0），接口文档显示可配但 tiling 直接拒绝——按文档传其他值不是"慢"而是直接 GRAPH_FAILED。
- R2-S86-6 | all_gather_matmul_full_mesh.h:223-225 | MC2 Finalize 前必须 `CrossCoreSetFlag<0,PIPE_FIX>(EVENT_ID_6)+Wait` 全 AIC 屏障——漏屏障则 HCCL 引擎提前退出可能冲掉未落盘的 C 写，且该 bug 只在多核大 shape 间歇性复现。
- R2-S86-7 | bf16_opt.h:445-462 + swi_glu glu_tiling_kernel.hpp:29-34 | DataCopy stride 上限 65535（uint16）且**单位二义**：32B 对齐时按 data block、非对齐按 Byte——两种语义各踩一次，超限时官方降级为逐行循环搬运，我方长 stride 场景照抄需带降级分支。
- R2-S86-8 | ffn_base.h:402-410 | **无 Sync 收尾时 mm2 尾块核故意放弃对齐起点换均匀负载**（Ceil(singleN,64)>Ceil(curSingleN,64) 时改从 n-singleN 起算，64 是注释标明的实验阈值）——"尾块必须对齐起点"的直觉在异步收尾场景是错的，且阈值是调出来的不是推导的。

## R4 案例库新增（编号硬分配 K537-K544，共 8 条）

- K537 | all_gather_matmul_full_mesh.h:88-93,140-164 + all_gather_matmul_tiling.cpp:563-578 | 【分片流水 AllGather 融合骨架】非阻塞一次登记主/尾两 handle → per-tile `hccl_.Wait(handle)` 后立即算该片（:147 旋转起点 `rank=(rankId+j+GetBlockIdx())%rankDim` 多核错峰、:154 片内矩阵编号公式）→ :223-225 FIX 屏障后 Finalize；host 侧 algConfig 按 A2 fullmesh / A3 doublering 分派 + skipBufferWindowCopy（gatherOut 有效直写用户内存省一次拷贝）。
- K538 | mc2_matmul_compute.h:78,130-132,202-218 | 【MC2 Matmul 三件套】`PRELOAD(4)` 预取流水 + 每次 Iterate/GetTensorC 后 `SetFlag/WaitFlag<HardEvent::FIX_M>`（与 82 号 R2-S82-3 呼应，两处官方实现都强制）+ L2 切片蛇形遍历与 `preCoreStartIdx=(index*preCoreNum)%usedCoreNum` 尾核起始对齐——MC2 场景的 Compute 封装可直接抄为模板。
- K539 | quant_batch_matmul_v3_tiling_key.h:24-39 + quant_batch_matmul_v3.cpp:197-435 | 【4 位编译期模板 key】TRANS(2bit)×TEMPLATE_TYPE(TBE/BASIC/OPT/PPMATMUL,2bit)×PERTOKEN(1bit)×OPTION_ATTRS(NONE/ATOMICLEAN/AICAIV_1_2,2bit) 全 if constexpr 分派零运行时分支；host GetTilingKey 位定义一一对应；宏名拼写 `MATMUl`（小写 L）是官方原样勿修。
- K540 | quant_batch_matmul_v3_bf16_opt.h:77-79,146-148,248-300 | 【量化 bmm 细节三连】m≤baseM 时 `SetL2CacheHint(CACHE_MODE_DISABLE)` 防 A 挤占 B；`CMatmulType<TPosition::VECIN>` 骗过模板检查但实际 GM 中转（官方注释 :146-148）；ND/NZ 双套偏移公式按 trans 展开 K0_INT8=32/BMM_BLOCK_NUM=16 对齐 + M 轮回退 N 偏移的增量式算法（:302-335）。
- K541 | FFN算子设计介绍.md:89,93,105-125 + ffn_base.h:142-168,402-410,486-499 | 【FFN 专家并行全套】最优 base 128/64/256（官方实测）；K 轴分核被官方实测否决；m≤baseM 专家进 tokenCache 凑对、选 m 相近并行；CheckSyncBeforeMM1 用"MM2 块数 vs MM1 核数"预判 SyncAll 必要性；mm2WaitStatus 状态机把 WaitIterateAll+End 延迟到下一轮 MM1 前实现重叠；零 token 专家 kernel 内直接清零跳过 GEMM。
- K542 | FFN算子设计介绍.md:43-53 | 【float32 scale→uint64 Gather 位拼接】CreateVecIndex 0..2n-1 → ShiftRight 1 位得 0,0,1,1.. → ×4 字节地址 → 逐 bit mask 0x5555555555555555 → Duplicate 清零 → Gather 填低 32 位——dequant scale 类型转换一条指令流完成，量化算子通用。
- K543 | scalar_story README.md:439-454,456-492 + matmul_performance.md:156-220,429-442 | 【ScalarBound 诊断决策树 + Matmul Bound 四公式】Load/Store>30%→寄存器 Spill 路线（七条编码铁律 :498-855）；PC-Cycle 长水平线→icache 预取；分支失败率高→主尾块分离；MTE2/MTE1 Bound 条件 `(1/baseN+1/baseM)×sizeof×16³×核数×频率`、FIXPIPE 与 K 成反比——按 Bound 类型选模板（CubeBound→SWAT+尾轮均衡 / MTE2→StreamK / FIXPIPE→UnitFlag / 停顿→DoubleBuffer）。
- K544 | matmul_performance.md:317-359 + vf_story README.md:557-565,699-704 | 【确定性 StreamK + 归约加速定律】切 K 累加禁 atomic（AIC 结束顺序随机→结果不确定），改每核独立 workspace + AIV 逐次累加，tileK=⌈K/singleCoreK⌉×ratio(AIC:AIV=1:2)，DPSK 把尾轮提前实现 AIC/AIV 并行；归约 latency-bound：耗时≈串行步数×L，多累加器藏延迟（串行步数越多回报越大，+29.8%~51.9%）、可结合用二分（≈2×）、`#pragma unroll` 对归约无效。

## R5 触发器新增（三段式引导）

- R5-S86-1 | 触发词"VF 归约结果错/部分列丢了/末尾数据不对" ⇒ 先查 MERGING（R2-S86-1）再查 StoreUnAlignPost 成对（R2-S86-2）——两个都是 vf_story 标注的高频 bug 点。
- R5-S86-2 | 触发词"Scalar 耗时异常高/指令数暴涨/常量没被优化" ⇒ 查结构体动态下标数组（R2-S86-3→K543 决策树）+ 成员变量改局部 + tilingdata 免拷贝，官方实测三件套可砍 Scalar 33%~50%。
- R5-S86-3 | 触发词"AllGather/MatMul 融合怎么写/HCCL 怎么和算子重叠" ⇒ 迁移 K537 分片流水骨架 + K538 MC2 Compute 三件套；对照 82 号 K508（ReduceScatter 版）补全双向家族。
- R5-S86-4 | 触发词"量化矩阵乘模板怎么组织/pertoken/perblock 怎么分派" ⇒ 迁移 K539 编译期 key + K540 优化细节；checker 类（48 号 quant_matmul_checker.h:20-75）作为校验层范本。
- R5-S86-5 | 触发词"MoE 分核不均/专家并行/SyncAll 空转" ⇒ 迁移 K541 FFN 专家并行全套（tokenCache 配对 + 同步预判 + 状态机接力）。
- R5-S86-6 | 触发词"reduce_sum 想再快/#pragma unroll 为什么没用" ⇒ 迁移 K544 归约定律：先判 elemwise（throughput-bound 不展开）还是 reduce（latency-bound 手写多累加器/二分）。

## R11 分诊表新增（四段分诊）

- R11-S86-1 | 症状"VF 归约尾部数据错/列丢失" | → R2-S86-1 + R2-S86-2：MERGING + StoreUnAlign/Post 成对（vf_story:1131-1136 定案流程）。
- R11-S86-2 | 症状"ScalarBound 端到端拖慢/Load Store 占比高" | → K543 决策树：msprof instr_popped_log 统计占比 >30% 走 Spill 七铁律，PC-Cycle 图走 icache 预取（scalar_story:456-492）。
- R11-S86-3 | 症状"切 K 结果不确定/多次运行结果不同" | → K544：禁 atomic，每核独立 workspace + AIV 顺序累加（matmul_performance.md:331 确定性累加协议）。
- R11-S86-4 | 症状"MC2 通信融合挂死/HCCL 提前退出丢写" | → R2-S86-6 + K537：Finalize 前 PIPE_FIX 全 AIC 屏障 + 分片 Wait 流水（full_mesh.h:217-227 定案）。
