# sync_84 · 84 号文档（CANN 官方案例 MoE 系七案例 + quant 系四案例）手册增补

> 来源：84_收官H_MoE与quant系对照注释.md（MoE 系 37/30/42/39/41/43/44：finalize/gmm-finalize/init-routing/gating-topk/init-routing-quant/token-permute/token-unpermute；quant 系 48/24/23/22：quant-batch-matmul/dynamic-quant/dequant-swiglu-quant/dequant-rope-quant-kvcache。11 案例约 63,000 行，逐行精读约 15,000 行；48 大件覆盖核心 tiling 与 pertoken 主链，覆盖率已在文档各小节注明）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S84-1 | 37 moe_finalize_routing_v2_bf16.h:410,451-457 + 42 moe_v2_gather_out.h:110 + 44 moe_token_unpermute.h:232,250 | **MoE 哨兵行三处判据必须成对**：expandSrcToDstRow 的 -1（INVALID_ROW_INDEX，droppad 丢弃行）、dropless 的 `outIndex >= activateRows`、unpermute 的 `prob_value != 0` 剪枝——finalize/permute 侧漏判则写飞 GM，unpermute 侧漏判则把无效行加进累加（-1 索引 × hiddenSize 直接越界）；三表布局契约（[K,N] 转置 vs [N*K] 平铺，由 dropPadMode 区分，37:350-355）跨算子必须核对。
- R2-S84-2 | 42 moe_v2_src_to_dst_op.h:96-107 + 43 moe_index_copy.h:125 | **scatter 写目标行号的 UB/GM 行宽两套制**——UB 内行宽是 colsAlign（32B 对齐）、GM 行宽是 cols（真实宽度），43 官方注释直书 `src 索引用 colsAlign、dst 索引用 cols`；42 srcToDst 的 4B 散写 `DataCopyPad(gm[outOffset], outLocal[idx*INT32_ONE_BLOCK_NUM], {1,4})` 也是同错高发区，统一行宽必错位。
- R2-S84-3 | 41 moe_quant_gather_out.h:130-136 + 24 dynamic_quant.h:180-186 + 23 dequant_swiglu_quant.h:755-760 + 22 dequant_rope_quant_kvcache.h:580-584 | **float→int8 禁止一条 Cast 直达**——官方固定三级链 CAST_RINT→int32(或 int16)→SetDeqScale(1.0)→half→int8，fp32 直 cast 大值饱和到 -128 无报错；22 变体用 int16 中转（fp32 Div 后值域小），链路长度可调但**中转不可省**。
- R2-S84-4 | 30 grouped_matmul_finalize_routing.h:162-166 + a8w4_msd.h:133-145 | **workspace 布局公式 host/kernel 两端逐字节一致**——deterministic 区起点 `parallNum*baseM*baseN*sizeof(int32)*coreNum`、withOffset 区 xRowSum 前缀 `xRowSumCount*sizeof(float)`，host 与 kernel 各写一份公式，改一侧漏一侧即读写错区且无报错。
- R2-S84-5 | 39 moe_gating_top_k_softmax_k_fullload.h:295-298,338-341 | **softmax 全 -inf 输入产出 NaN，indices 必须兜底**——`(sum & 0x7f800000)==0x7f800000 && (sum & 0x7fffff)>0` 位判 NaN（half 用 0x7f80/0x7fff），NaN 时 indices 置 0..k-1；finished==1 时置 col（越界哨兵，39 perf.h:632）。漏判则下游 gather 用 NaN 行的随机索引散写。
- R2-S84-6 | 24 dynamic_quant_base.h:123-125 + 37 membase:145-149 | **可选输入判空必须双条件**：`GetOptionalInputDesc == nullptr || GetShapeSize() == 0`——graph 里 shape 为 0 的"空 tensor"指针非空；24 用"offset 输出指针是否为 null"决定对称/非对称模式，同样会被空 shape 骗过。
- R2-S84-7 | 42 moe_init_routing_v2_tiling.cpp:697-698 | **fullload 预算的 perCoreXRows 必须 +2**——官方注释原文"Max xRows need add 2 becauseof the left and right row may be another row"（排序后相邻输出行的源 token 可能跨界）；按精确均值算 UB 的实现会在边界 shape 上溢出。
- R2-S84-8 | 30 grouped_matmul_finalize_routing.cpp:58-60 + 42 moe_init_routing_v2.cpp:56,66,73 | **一 kernel 多阶段必须逐段 Destroy TPipe**——30 a8w4 预处理后 `pipe.Reset(); pipe.Destroy(); pipe.Init()` 三连；42 每阶段 Destroy；41 三阶段全不 Destroy（反面，41 cpp:51/65/71）多 pipe 并存累积 UB 占用。

## R4 案例库新增（编号硬分配 K521-K528，共 8 条）

- K521 | 42 moe_v2_sort_multi_core.h:99,109-113,134,216 + tiling:454 | 【expert 排序全家桶】ArithProgression 生成 0..N-1 行号作 value；int32→float ReinterpretCast + Muls(-1) 负号升序（Sort32 只升序）；Sort32 按.ONE_REPEAT_SORT_NUM=32 对齐分块；核数取 4 的幂 `pow(4, CeilLog4(needCoreNum))` 保证归并树整除；双 workspace ping-pong（srcWsIndex=(srcWsIndex+1)%2）防读写冲突；4 路归并 MAX_MRGSORT_LIST=4 逐轮 listNum 收缩。expertIdx 排序/路由表生成的完整底座。
- K522 | 42 moe_v2_expert_token_out.h:152-204 + src_to_dst_op.h:59-68 | 【前缀和 AtomicAdd 拼装 + 递增模板散写】多核各扫排序后一段，只算段内相对计数，输出 SetAtomicAdd<int32_t> 加到全局同位（依赖排序后全局有序）；顺带借本阶段 SyncAll 完成 expandedRowIdx 的 -1 哨兵初始化（InitLocal:85-86 注释）；srcToDst 用预置递增模板 GM 常量 assist + Adds(blockIdx*perCoreRows) 一次生成整段行号。
- K523 | 37 moe_finalize_routing_v2_bf16.h:337-494 + common.h:58-93 | 【K 维乒乓 4 事件集】MTE2_S×2（EVENT_ID0/1 给 GM 索引 GetValue）+ V_S×2（EVENT_ID2/3 给 UB 标量取值），每个 j 迭代乒乓两路"读索引→DataCopyPad→Cast→(+bias)→Muls(scale)→Add 累加"；首路用 Muls 直写累加缓冲省一次清零（initFlag_ 机制 :450-457）；尾块单路整段展开。多 expert 加权汇聚（finalize 类）的标准流水骨架。
- K524 | 30 grouped_matmul_finalize_routing.cpp:49-76,78-105 + a8w4_msd.h:334-381,495-512 | 【A8W4 MSD 两步反量化 + 段间 FIX 累加】预处理把 int8 权重拆高低两个 int4（M 方向翻倍、Vector 侧全程 /2 还原）；反量化 `hi + lo*16`（RIGHT_MOVE=16.0f，向量单元无位指令的等价实现）；Cube 侧按 quantGroup 循环 K，`GetTensorC(offset, loopK==0?0:1, true)` 第一段覆盖、后续 FIX 累加；bias 预乘 8（float bias "for 8*weight"）；L1Opt 变体 aT 用 TPosition::TSCM。
- K525 | 48 quant_batch_matmul_v3_basic_tiling.cpp:577-633,782-831,931-1010 | 【matmul 基础块四指标搜索】访存比 `baseM*baseN/(baseM+baseN)` 越大越好；第一轮 L2 加载量 + 行列冲突双指标决定 baseM/N 是否交换（betterRatio=0.75/0.85 经验值，1.3 倍优势下限）；BT/FB 约束（bias int32→baseN≤256/128，scale uint64→≤512/128）；"L0A 写速度是 L0B 的 2 倍，M,N 相近时 baseM 更大"；L1 depthA1/B1 超限砍半 + 小 K 拆 DB 防 MTE2 串行。标量建模搜索 matmul tiling 的完整范本。
- K526 | 48 quant_batch_matmul_v3_pertoken.h:148-151,442-537,539-592 | 【pertoken 反量化主链】cT 用 `TPosition::VECIN` 骗 matmul API 落点检查 + `Iterate<false>` 同步产出直写 GM（:148-149 注释）；GM→UB 2D 带步长拷贝→AscendDequant(perChannel)→BroadCast(pertoken 双对齐：32B 的 computedAivN 与输出的 ubResAlignedN 并存)→对齐相同合并单条 Mul→CAST_RINT 直出 fp16/bf16；反量化遍历顺序跟随 iterateOrder（DequantMOuterSplit/DequantNOuterSplit）保证 GetTensorC 相邻块 L2 友好；同一 TBuf 三段复用靠手工 MTE2_V/V_MTE3 事件对。
- K527 | 23 dequant_swiglu_quant.h:101,155-156,319-342,594-638 | 【融合算子队列合并 + Gather 抽交错布局】x 与 activationScale 共用 xActQueue 一块 UB 前后区段（ReinterpretCast 复用），输出 y+scale 同队列；act/gate 前后位置由 actRight 属性换算 offset（`actOffset_ = actRight*UbFactorDimy`）；swigluMode==1 交错布局用 `ArithProgression(xOffset,0,8,len)` 生成 Gather 索引表 + `Gather(dst, src, xOffsetU32, 0/4, n)` 基址 0/4 双抽 act/gate；组内分核在 kernel 做（blockDimxFactor=ceil(realCount/maxCoreNum)，分块依据在 GM 数据时必须下沉）。
- K528 | 24 dynamic_quant_base.h:88-105,204-231 + moe.h:113-123 | 【动态量化三件套】ReduceMaxInplace 原地折叠（Max(src,src[64],src,64,reps-1,{dstRepStride=8}) + 尾块单 Max + WholeReduceMax 收口，省独立缓冲）；127/1-127 常量预 Duplicate 进 quantTemp 四区段热循环直用；moe 分组 smooth 按 group_index 顺扫切换（GetSmoothIndex 均摊 O(1)，行级循环内联换组 Free→CopyIn→DeQue）；非对称 `scale=max((max-min)/255,1e-12), offset=127-max/scale`；对称存 1/scale、非对称存 scale 的约定差异。

## R5 触发器新增（三段式引导）

- R5-S84-1 | 触发词"MoE 路由/专家排序/token 重排" ⇒ 迁移 K521（负号 Sort32 + 4 幂核数归并树）+ K522（AtomicAdd 前缀和）；路由表跨算子对接先查 R2-S84-1（双表两布局 + 三处哨兵判据）。
- R5-S84-2 | 触发词"int8/int4 量化输出乱值/饱和" ⇒ 按 R2-S84-3 排查 cast 链（禁止 fp32→int8 直达）；"量化后精度损失" ⇒ 查 41 反面（half 域做 scale，应统一 float 域）；"pertoken 反量化形状错位" ⇒ K526 的双对齐并存（computedAivN/ubResAlignedN）。
- R5-S84-3 | 触发词"matmul tiling 选不出/性能不达" ⇒ K525 四指标搜索（访存比+L2 加载+冲突数+BT/FB 约束）；"确定性输出位级不一致" ⇒ AtomicAdd 只保值收敛不保位级确定，需 30 FRDeterministic 式 workspace 暂存+固定顺序分片+窗口 SyncAll；"MIX 核号分块错" ⇒ GetTaskRation 折算（30:171-173、48:39-40）。

## R11 分诊表新增（四段分诊）

- R11-S84-1 | 症状"MoE 链下游算子读飞/写错行，shape 换了才触发" | → R2-S84-1 + R2-S84-2：三处哨兵判据成对核查 + UB/GM 双行宽制（43:125 官方注释是最小样例）；布局契约查 dropPadMode 分支（37:350-355）。
- R11-S84-2 | 症状"量化算子输出随机错/大值全变 -128" | → R2-S84-3：cast 链不完整（int32/int16 中转 + SetDeqScale 缺一）；对称/非对称的 scale 存法不一致 → R2-S84-6 判空双条件先核。
- R11-S84-3 | 症状"gating NaN 行导致下游随机散写" | → R2-S84-5：softmax NaN 位判 + indices 兜底（39 k_fullload:295-298），finished 越界哨兵 col（perf.h:632）。
- R11-S84-4 | 症状"matmul+反量化融合块间数据错位/慢" | → K526 + K525：反量化遍历顺序与 iterateOrder 一致（48:539-592）+ workspace 每核独立段公式两端一致（R2-S84-4）；性能不达查 0.8 带宽利用率/0.8L2 命中/448KB/160KB 四个经验阈值（48:209-229）。
