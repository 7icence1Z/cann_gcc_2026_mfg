# sync_85 · 85 号文档（CANN 官方案例 Norm 与 rope 小案例群 ~27 案例：Norm 系 7 + rope/杂项 6 + causal/NSA/lora/gdn/mhc 11 + 空案例 3）手册增补

> 来源：85_收官I_Norm与rope小案例群对照注释.md（Norm 全家族 + rope 三代实现 + attention/conv 杂项，~77,000 行，逐行精读 ~24,300 行 ≈ 32%，小案例全文、大案例核心逐行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S85-1 | 14-mhc-sinkhorn mhc_sinkhorn.cpp:68 + 05-causal-conv1d fn_tasks.h:247-249 | **SyncAll 死锁条件实测**："SyncAll is a cross-core barrier and deadlocks whenever batch is not a multiple of coreNum"——任何核在 barrier 点之前可能 return（无效任务早退）就不能用 SyncAll；05 号把 SyncAll 放在早退判断之前是对的；14 号全案只用核内 PipeBarrier。
- R2-S85-2 | 14 mhc_sinkhorn.cpp:15-26（三轮试错记录）+ 09 vllm_mhc_expand.cpp:78 | **DataCopy stride 单位两侧不同**：GM 侧 gap=字节（burst 按 blockLen+gap 推进）；UB 侧 gap=32B 块数且 blockLen 已计入 pitch（值=pitch/32−1）。第一版两侧都用字节失败（n=4 偏差 0.25→0.125 单改 store 侧即变化）——跨侧移植必静默错位而非报错。
- R2-S85-3 | 49 whole_reduce_sum.h:161-164 + reduce_common.h:59-77 + 51 common.h:110-133 | **repeat/掩码上限双护栏**：WholeReduceSum/BlockReduce 系 repeat 上限 255 必须分段（`calc_row_num/255` 外层再分）；64 位掩码 NORMAL 模式跨 repeat 时尾段参数不同（InterleavedInversion 尾段 {1,1,1,1} 而非 {1,1,8,8}）。
- R2-S85-4 | 02 base.h:239-243 + 05 causal_conv1d.h:416-421 + 06 rearrange_qkv_dma.h:16-17 | **借用槽位与 per-slot 事件**：02 号把 smooth cast 进 `yLocalFp32[(nums-1)*align]` 批尾槽（满批时越界，靠预留兜底）；05 号双缓冲槽用 `inputMte2ToVEvent_[slot]` 每 slot 独立事件，单一 EVENT_ID0 管两槽会互相卡死；06 号单缓冲才用全局 EVENT_ID0/1。
- R2-S85-5 | 03 add_rms_norm_quant.h:172-175 | **bf16+beta 精度往返特例**：fp32 加和必须 `Cast(CAST_RINT)→bf16→Cast 回 fp32` 再做 norm——直接用 fp32 加和会让 x 输出与 norm 计算走不同舍入路径，输出对不上（官方注释明写"有beta的bf16场景"）。
- R2-S85-6 | 23 dequant_swiglu_quant.h:568-595 | **ComputeReduceMax 两段 Max 顺序**：必须先尾段并进头段（remain>0 首条 Max）、再头段间折叠（vectorCycles>1）——顺序反了尾段丢失；dstRepStride=0 in-place 语义不能改。
- R2-S85-7 | 47 qkv_rms_norm_rope_cache_b16_pa_nz_quant.h ScatterUpdateNZWithQuant | **PA cache index 负数守卫**：`pageOffset>=0` 必须判（padding 页 index=-1 写飞）；pageId/tokenOffset 拆分要求 blockSize 整除 32（host :160 校验）；dstGap=(blockSize-1)*D0*sizeof(T1) 才能跳到下一 token 槽。
- R2-S85-8 | 33 welford_tiling.cpp:27-30 + 49 rms_norm_merge_n.h:130 | **未启用模板与 SoC 门卫**：Welford 模板 IsCapable 恒 false（实现完整但不打开）；MergeN CopyIn 注释"only support v220"，低代 SoC 走 MergeN 选型必须保留 isSoc910B 守卫（tiling :192）。
- R2-S85-9 | 40 msd_pipeline.h:110,118,127 | **跨轮流水必须 pipe->Reset**：AIV 在三轮错位（pre n+1 / mid n / post n−1）间不 Reset 队列会积累未消费 tensor 报 UB 超限；但 Reset 只许 AIV（AIC 的 mm 状态不能清）；且循环尾再 SyncAll<false> 收口。
- R2-S85-10 | 52 scaled_masked_softmax_v2.h:189-193 | **SelectWithBytesMask 三轴不能省**：firstAxis/srcLastAxis/maskLastAxis 必须填且三个 tensor 手动 SetSize——直接传会按 UB 分配大小算 shape，pad 行为错；bf16 的 scale 乘必须过 fp32 域（half 域乘丢精度）。

## R4 案例库新增（编号硬分配 K529-K536，共 8 条）

- K529 | 49 rms_norm_base.h:112-219 + reduce_common.h（50/02/03 同源）+ 50 rms_norm_grad_common.h:107-149 | 【归约工具箱四档】半区间折半自加（findPowerTwo 起步 bodyCount/=2）｜64 列折叠 Add（src1RepStride=0 广播累加器）→SetMask(64)→WholeReduceSum<float,false>｜BlockReduceSum 版（结果落 32B 块，dst 每 repeat 前进 8）｜V2 直读版（ReduceSum+V_S+GetAccVal 转指针，count≤16320）——统一替换手写 reduce。
- K530 | 05 causal_conv1d.h:280-336,348-475 | 【cast-once 环形缓冲】ring 同一块 UB 前半 fp32、后半原始 T（ReinterpretCast 偏移）；weight/bias/初始态进域 cast 一次整任务复用；卷积核 Mul(首 tap)+MulAddDst(后续 tap) fp32 MAC；写出 CAST_RINT 回 T；SlotCurr/SlotPrefetch 双槽 + per-slot 事件数组——fp16 卷积精度与性能双收。
- K531 | 01 add_layer_norm_kernel.h:23-38 + 03 add_rms_norm_quant.cpp:37-45 + 05 tiling_key.h:20-52 + 13/14 tiling_key 头 | 【tilingKey 位段→模板参数】旧版：key 十/百位在类内宏解码（IS_NORMAL_CASE=((key%100)/10==0) 等 13 宏，36 key 一类覆盖）；新版 ASCENDC_TPL_ARGS_DECL/SEL：`ASCENDC_TPL_UINT_DECL(name,位宽,UI_LIST,候选…)`+`ASCENDC_TPL_SEL(组合表)`，host 只剩 GET_TPL_TILING_KEY 一行；bool 参数（BACKWARD）与 dtype 参数（C_DT_FLOAT16/BF16）都有现成 DECL——选择表条目顺序即真机 sub-kernel 分发顺序，不能乱排。
- K532 | 33 layer_norm_v4_tiling.cpp:22-25 + welford_tiling.cpp 全文 | 【tiling 模板注册表】主入口一行 `TilingRegistry::GetInstance().DoTilingImpl(context)`；每模板 `REGISTER_OPS_TILING_TEMPLATE(LayerNormV4, XxxTiling, 优先级)` 实现 IsCapable/DoOpTiling/DoLibApiTiling/PostTiling/GetTilingKey 五接口；welford 版示范高阶 API 查询 temp buffer（GetWelfordUpdateMaxMinTmpSize 等）+ tileLength 64 步进试探上限——多模板选型直接抄这套。
- K533 | 02 normal_kernel.h:338-358 + 40 msd_post.h:55-105 + 23 :641-700 | 【动态量化标准序列】Abs→逐行 ReduceMaxInplace→V_S→scale=quantMaxVal/max→outScale 存正 scale（反量化乘数）→S_V→Muls(×scale) 原地→四段 cast 链（CAST_RINT→int32、SetDeqScale(1.0)、int32→half、half→int8 CAST_TRUNC）出 int8；int4 GM 偏移 /2；per-token y 与 scale 一次 EnQue 同块写出。
- K534 | 51 rotate_interleaved_common.h:87-133 + 23 :606-639 + 47 Rope 函数 | 【RoPE 奇偶互换三技法】Gather 法：索引表前 8 个手写 i^1 + while 倍增 Adds + Muls(srcSizeof) 按字节放大，0x5555 掩码 Muls(−1) 补符号翻转（fp16/bf16 必须过 fp32 三缓冲）；Copy-stride 法：`Copy<float,true>(real, src, half, rows, {dstRep=half/8, srcRep=len/8})` 拆半无 Gather（47 号）；sin 取负法：BND 布局 sin 直接 Muls(-1) 连换位都省（51 rotate_half.h:112）。
- K535 | 40 msd_pipeline.h:93-141 + 28 s1s2_bn2gs1.h:560-641 | 【跨核/跨任务错位流水两式】式一（40）：三段类 pre/mid/post 大循环错位——SyncAll<false>→mid(n)→pre(n+1)→AIV pipe->Reset+SyncAll<true>→post(n−1)→tempConfig=config→SyncAll<false>，workspace 按 mLimit 分轮 ping-pong；式二（28）：extraInfo[3] 三槽环形，bmm 发射错 2 拍消费（ProcessVec1((i+2)%3)/ProcessVec2((i+1)%3)），multiCoreInnerLimit+=2 空转两拍收尾。
- K536 | 55 tensorutils.h + recurrent_gated_delta_rule_kernel.cpp:203-341 + 45 nsa_compress.h:160-175 | 【跨核同步与归约三件】手写 SPSC 信号量类（Init/setall/wait/set/release 包 CrossCoreSetFlag 0x0/0x2）管理 B×NV 任务表 + lastProcessedBatch 守卫同 batch 复用 CopyIn；ReduceSum_AR_64x128 三段（Add 上下半区→DataCopy 自体折叠 64×64→64×8→BlockReduceSum counter 掩码×2，零额外 buffer）；ReduceBlock 折半自加（getCeilPower2/2 起步、维度×行数版 ReduceSumHalfInterval）。

## R5 触发器新增（三段式引导）

- R5-S85-1 | 触发词"SyncAll 挂死/部分核没进 barrier/结果时对时错" ⇒ 查是否有核在 SyncAll 前早退（R2-S85-1）；查 groupList/任务数与核数关系（40 号 splitFactor 需乘 AICAIV_RATIO_2）。
- R5-S85-2 | 触发词"DataCopy 搬运结果错位/隔行错/单侧偏差" ⇒ 查 stride 单位：GM 侧字节、UB 侧 32B 块（R2-S85-2 → 14 号三轮试错记录定案）；GM→UB 与 UB→GM 分别核对。
- R5-S85-3 | 触发词"reduce 结果尾块错/大 batch 错值/尾段丢失" ⇒ 查 repeat 255 分段（R2-S85-3）与 ReduceMax 两段顺序（R2-S85-6）；查掩码尾段 repeat 参数（51 号 {1,1,1,1} 特例）。
- R5-S85-4 | 触发词"int8 量化输出越界饱和/反量化对不上" ⇒ 查 cast 链收口 ROUND（CAST_TRUNC for int8、CAST_RINT for bf16）与 outScale 语义（K533）；bf16+beta 场景查精度往返特例（R2-S85-5）。
- R5-S85-5 | 触发词"多轮流水 UB 超限/队列 EnQue 报错" ⇒ 查 AIV 侧 pipe->Reset 位置（R2-S85-9）与槽位借用是否越界（R2-S85-4）。
- R5-S85-6 | 触发词"写 PA cache 花屏/写飞/kv cache 偶发污染" ⇒ 查 index 负数守卫与 dstGap 公式（R2-S85-7）；pageId 拆分前提 blockSize%32==0。

## R11 分诊表新增（四段分诊）

- R11-S85-1 | 症状"跨核 barrier 卡死/多核结果不可复现" | → R2-S85-1 + K536：早退核与 SyncAll 位置；确定性需求走 50 号双路（SetAtomicAdd vs workspace 分块+SyncAll+taskId 静态重归约，host 按 GetDeterministic 双尺寸预留 workspace）。
- R11-S85-2 | 症状"搬运类 bug（错位/隔行/尾块）" | → R2-S85-2 + R2-S85-3：先对 stride 单位表，再对 repeat/掩码上限；14 号头部注释是完整排查脚本。
- R11-S85-3 | 症状"Norm/量化数值对不上官方" | → K529（归约选档：行宽≤2000 MergeN/大 D SplitD/混精 SingleRow）+ K533（量化序列与 cast 链）+ R2-S85-5（bf16 特例）；对照 49/02/03 三案的同名函数逐行 diff。
- R11-S85-4 | 症状"多模板算子选型混乱/UB 超限" | → K531 + K532：tilingKey 位段宏或 ASCENDC_TPL_SEL 收编分派；多模板用注册表 IsCapable 链；UB 预算按 33/50/45 注释表格在 host 逐项累加校验，kernel 加 buffer 必须同步 host（13 号"加深环要先动 host 预算"）。

