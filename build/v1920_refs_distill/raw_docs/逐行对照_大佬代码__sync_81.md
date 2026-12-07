# sync_81 · CANN 官方 quant/MoE 三案例对照注释（来源：81 号文档；R4 编号硬分配 K497-K504，最多 8 条）

> 来源：`逐行对照_大佬代码/81_CANN案例_quant与moe三案例逐行.md`（_cann_cases_ref 官方案例库 67-weight-quant-batch-matmul / 11-community-w8a8-fused-moe-a2-pr-13426 / 36-moe-dispatch-combine，分层通读 ≈12,600 行，覆盖比例 26%/20%/17% 如实注明）。本文仅为增补提案，未改 playbook 原文件。

## R2 死亡名单新增

- R2-S81-1 | 67 msd_split_k.h:528-529 | 硬件同步寄存器最多可连续 set 16 次，官方把同步周期 clamp 到 8 防卡死——AIV↔AIC 流水每轮 CrossCoreSetFlag 超上限不复位会以极隐蔽方式挂死，"同步周期"是容量约束不是调优旋钮。
- R2-S81-2 | 36 combine_v2.h:1027-1029 / dispatch_v2.h:1142-1154 | 窗口状态清零由消费端（等待方）执行，且必须配 `DataCacheCleanAndInvalid<..., CACHELINE_OUT>`（:1366 等）——改成"发送端下轮覆盖"后自旋求和读到脏 flag 误判就绪；本卡 cache 不回写则对端永远读旧值，症状是偶发组合不就绪挂死。
- R2-S81-3 | 36 window_layout.h:47-74 | legacy 布局 "safe only when normal and V2 low-latency operators are never deployed against the same HCCL window"，V2 状态区被 dispatch/combine 顺序复用不是独立槽——窗口偏移是部署级约束，单算子内改布局必炸其他算子。
- R2-S81-4 | 11 dispatch_ffn_combine_kernel.hpp:117-158 | Sort 指令固定降序，expertIdx 须取负 + 尾块填 MIN_FP32 才能升序，且 rowIdx 还要二次排序还原（:141-158）——拿 Sort 单次输出直接当 rowIdx 用，gather 方向整个反掉。
- R2-S81-5 | 67 msd_split_k.h:532-539 | MSD 还原除数 HighPrecise={1/127, 1/(127*254), 1/(127*254²)} 与 HighPerformance={1/127, 1/254, 1/254²} 不同——按"c1/127 + c2/254"直觉合成残差量化结果，第二三尺度系统性偏大。
- R2-S81-6 | 11 dispatch_ffn_combine_kernel.hpp:2058 | `(id & 1) == 0` 取余必须加括号（官方注释自证踩坑）——`&` 优先级低于 `==`，裸写 `id & 1 == 0` 编译不报错但逻辑全错。
- R2-S81-7 | 36 combine_v2.h:1230-1243 | expert_id 空间按 moe/zero/copy/const 四段分派，零计算专家剪枝用 uint16 mask 与既有 token mask **And** 再 GatherMask（dispatch_v2.h:850-860）——直接覆盖 mask 会丢掉前一级 token 级筛选结果。

## R4 案例库新增（编号硬分配 K497-K504，最多 8 条）

- K497 | 67 msd_split_k.h:505-542 + 1245-1358 | 【MSD 多尺度残差量化】A 矩阵按 maxA 归一量化出 multiScaleTimes 份（int8=2 份因子 {127,254}、int4=3 份 {7.49,14.98,14.98}），第 i 份是残差；Cube 全程 int8×int8 出 int32 部分和写 workspace（:1593-1604），AIV 后处理按 divFactors 双精度档合成——动态量化与 Cube 算力解耦的标准件，准入边界 m≤64/k>13696||n>32000 见 tiling_msd.cpp:94-168。
- K498 | 67 kernel_tiling_key.h:86-178 + v2.cpp:127-371 | 【20 位编译期 tiling key】ASCENDC_TPL_ARGS_DECL/SEL 把算法族/量化粒度/转置/NZ 等 20 个决策位编进 key，kernel 侧全 `if constexpr` 精确匹配（含 PLACEHOLDER 保留位是协议一部分，:79-84）——host 出 key + kernel 零运行时分支，算子族分发范式整体可迁移。
- K499 | 67 msd_split_k.h:517-530 + tiling_msd.cpp:257 | 【同步周期容量反算】vectorToCubeSyncCycle_ 由 workspace 容量除以数据量反算并 clamp≤8；singleNSize=16MB/(kBlockNum*order_*m*sizeof(int32)) 向下 256 对齐，"C1C2 在 workspace 上多份避免同步开销引起性能裂化"（tiling_msd.cpp:256-258 注释）——同步频率与缓冲份数联动设计。
- K500 | 36 dispatch_v2.h:987-1005 + 67 msd_split_k.h:1050-1072 | 【ReduceMax/Sum 原地折叠归约】`Max(src, src[64], src, 64, reps-1)` 自折叠 + 尾块单独一次 Max + WholeReduceMax 收尾，无临时 buffer 无二次读；67 版是乒乓双 buffer 折半 + 尾块 Copy 补齐（ProcessReduceTail:1221-1237）——行内归约两套标准件按是否有空闲 buffer 选。
- K501 | 11 dispatch_ffn_combine_kernel.hpp:62-66 + 694-731 | 【tagged publication 免清零】count 发布端 Adds(+0x4D000000) 打 magic 高字节、消费端按 cache line 轮询 `(observed & MASK)==MAGIC`、读后 Adds(-magic) 归一——HCCL window 复用免整矩阵清零，杜绝上一波残留 count 误判就绪；分布式流水通用。
- K502 | 36 dispatch_v2.h:436-438 + 1124-1139 + window_layout.h:11-86 | 【窗口半区 ping-pong + 超时探针】combine 用前半窗、dispatch 用后半（`winDataSizeOffset_ = dataState_*(totalWinSize/2) + ...`），本卡状态区记 dataState 防两波互踩；等待循环自旋计 cycle 超 50000us 向全 rank 探针位写 8 float 供 dump 定位死锁——MC2 算子排障标配，窗口分区用常量+static_assert 锁死。
- K503 | 11 dispatch_ffn_combine_kernel.hpp:487 + 533 + 597 | 【跨组轮转负载均衡】`startLoopIdx = ((coreIdx < startCoreIdx)?(coreIdx+coreNum):coreIdx) - startCoreIdx; startCoreIdx = (startCoreIdx+coreLoops)%coreNum`——分组矩阵乘每组不从核 0 重开，接着余量轮转，零开销抹平专家间 token 数差异；GMM1/GMM2/CombineV2 三处同构。
- K504 | 36 dispatch_v2.h:1008-1057 ↔ 67 MSD 全族 + 11 :226-239 | 【量化落点=带宽贵跳之前】36 在 dispatch 发送端动态量化（scale 尾随 int8 同缓冲一次搬出，:1056），combine 端 Brcb 还原，通信流量减半；67 在 HBM→L1 载入前残差量化；11 在 GMM1 epilogue 内联 SwiGLU+PerToken 量化——决策法：先画数据流带宽热图，量化放最贵那一跳之前，聚合在 fp32 域做只对最终写出 CAST_RINT。

## R5 触发器新增（三段式引导）

- R5-S81-1 | 触发词"多核流水偶发卡死/等待永不满足、换核数才复现" ⇒ 先查 CrossCoreSetFlag 连发次数是否超 16（R2-S81-1/K499），再查状态清零方与 DataCacheCleanAndInvalid 是否成对（R2-S81-2）。
- R5-S81-2 | 触发词"残差量化/MSD 结果偏差随 k 增大放大"或"int8 份合成误差超阈值" ⇒ 查 divFactors 是否按精度档取对（R2-S81-5），以及 per-group sumA/maxA 布局与写侧是否一致（67 :990-996 vs :1131-1137 两种 gmOffset 公式）。
- R2 触发词补挂 | 触发词"window 复用第二波误就绪/上一波数据残留" ⇒ 查 tagged publication（K501）；"MoE 专家间负载不均、部分核空转" ⇒ 查跨组轮转（K503）；"通信量大想砍" ⇒ 查量化是否放在通信前（K504，注意聚合必须在 fp32 域）。

## R11 分诊表新增（四段分诊）

- R11-S81-1 | 症状"AIV↔AIC 流水挂死/同步超限" | → R2-S81-1 + K499：同步周期容量反算 + clamp≤8 + workspace 多份数联动（67 msd_split_k.h:517-530 定案流程）。
- R11-S81-2 | 症状"MC2 多卡偶发脏读/组合不就绪、无法定位" | → R2-S81-2 + K502：消费端清零 + cache 回写 + 半区 ping-pong + 50000us 超时探针（36 dispatch_v2.h:1124-1202）。
- R11-S81-3 | 症状"量化精度不达标/量化位置选错" | → K497 + K504：先按带宽热图定量化落点，再按因子表与 divFactors 精度档核对合成公式（67 :505-542；36 dispatch_v2.h:1008-1057）。
- R11-S81-4 | 症状"模板家族 if-else 膨胀/tiling 缓存命中错模板" | → K498 + R2-S81-7：20 位 key 编译期匹配，保留位与老 key 兼容性一并核查（67 kernel_tiling_key.h:86-178）。
