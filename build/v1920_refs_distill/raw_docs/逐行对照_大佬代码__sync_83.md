# sync_83 · 83 号文档（CANN 官方案例 tcuscan 系六案例 + DeepSeek 系五案例）手册增补

> 来源：83_收官G_tcuscan与DeepSeek系对照注释.md（tcuscan 系 60-65：前缀和/分段扫描/SpMV/radix 排序/topk/流压缩；DeepSeek 系 16-20：lightning indexer/mla prolog/sgl mla preprocess/稀疏共享 KV 注意力/稀疏 flash attention。11 案例约 93,536 行，逐行精读约 23,000 行，公共文件 constants.h/tcuscan_utils.h 跨案例重复只精读一次）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S83-1 | 63 kernel_csr_gather.h:89-93 + kernel_radix_enc.h:89-93 + 60 kernel_scan_batch.h:243-249 | **同一 UB 多别名视图必须手动 PipeBarrier<PIPE_V>**——half/int16 双别名（tcuscan 的标准位操作手法）、fp32/int32 双视图（20 kernel_mla.h:480 mm2ResInt32Gm）、双 Get 同一 TBuf 骗编译器（60 kernel_scan_batch.h:246-248 注释原文"trick the compiler"），漏屏障即随机错值；官方在别名处全部就地注释"Manual synchronization is needed!"。
- R2-S83-2 | 64 kernel_cube_reduce.h:99-104 + 63 spmv_v2.cpp:71-82 | **空载核（num_tiles_to_process==0）也必须进 SyncGroup/SyncAll**——64 案例空核专设 `if constexpr(SyncAfter) SyncGroup<FULL>()` 后才 return；对侧核等不到旗即挂死，小 shape 才不触发。
- R2-S83-3 | 62 kernel_seg_scan_vec_single_core.h:161,168 + tcuscan_utils.h:1220-1224 | **标量 GetValue 前必须 ScalarWaitForVec（HardEvent::V_S）或 PIPE_V 屏障**——向量写完才准标量读；16 lightning_indexer_service_vector.h:361 的 `Adds` 前也补 PipeBarrier<PIPE_V>；直接读累加/行末值漏 V_S 是随机错的头号来源。
- R2-S83-4 | 63 spmv_v2.cpp:61-65 + 64 kernel_cube_reduce.h:250-259 | **原子加目标区必须先初始化**——WriteOutZero 每核首 AIV 先写 0 占位（注释"Write zero since later atomic-add is used"），SpMV 的 beta=0 走覆写不读路径（BLAS 约定）；把 atomic-add 当首写用必错。
- R2-S83-5 | 16 lightning_indexer_service_cube.h:258-259 + 17 kernel_mla_prolog_split_n.h:1431-1440 | **PA 分页读写一次 MTE 搬运不得跨页**——页内剩余量 clamp（`s2Mte2Size = kCacheBlockSize - s2BlkOffset`）后循环续传；17 案例跨页 spill 记 nextPageId 双页分别物化偏移；抄走任何一处忘了 clamp 就是读飞/写飞。
- R2-S83-6 | 65 kernel_topk.h:71-72,122-127 | **fp16 值域二分存在不收敛场景**——官方 MAX_ITERS=10000 兜底自证；`same_values` 判据只夹 min/max 到相邻 ULP，重复值分布下退化成万次循环；自研 topk 禁止照抄判据，应加"pivot 命中真实值提前退出"或改采样收缩。
- R2-S83-7 | 17 kernel_mla_prolog_split_n.h:312-316 | **编译态 cv1:1 / 运行态 cv1:2 的核数修正**——vectorCoreNum 必须按 GetSubBlockNum() 翻倍重算 token 均分，否则分核静默错位（无报错，输出按核错乱）；任何依赖 GetBlockNum 分核的算子都要防编译/运行调度比例漂移。
- R2-S83-8 | 61 radix_sort.cpp:78-81 + kernel_radix_enc.h:18-25 | **fp16 radix 排序的负数序依赖"最后一轮 zeros_first 取反"**——位编码只修数据位、符号位交给 int16 radix 天然序 + 末轮翻转；三处（编码、解码、末轮）耦合，只抄编码不抄末轮翻转则负数排序全错。

## R4 案例库新增（编号硬分配 K513-K520，共 8 条）

- K513 | 63 kernel_row_scan.h:20-46,133-135 + tcuscan_utils.h:1846-1876 | 【上三角矩阵乘做前缀和】向量 reshape M×K 乘全 1 上三角 K×K 矩阵，B 常驻 L0B 一次装载（`free_b=false` 的 Multiply 模板参数），Mmad 行内累加——O(N) 串行扫描变 Cube 并行；fp16→fp32/int8→int32 累加器类型映射（cube_unit::CubeOutType）成对迁移。
- K514 | 63 kernel_csr_gather.h:179-229 | 【分块钳位 gather 套路】源向量装不下 UB 时：Adds 平移索引→Maxs/Mins 钳到窗口→Compare(EQ) 判归属→Gather→Select 清零非本块→逐块 Add——每列恰属一块、全向量指令零分支；配套 ShiftLeft(cols,sizeof(T)/2) 把元素索引转字节偏移（:155-158）。
- K515 | 64 kernel_compress.h:171-208 + 61 kernel_split.h:281-322 | 【GatherMask 稳定压缩三件套】GatherMask(...,true,{1,1,8,8},&count) 回传命中数 + 命中 0 直接 FreeTensor 免写 + DataCopyPad 按字节精确落盘；61 案例 radix 每轮的稳定二分就是正/反 mask 两次 GatherMask（Not 打包 mask 即零组）——流压缩/where/topk 索引抽取通用。
- K516 | 17 kernel_mla_prolog_split_n.h:507-599,601-633,736-803 | 【MLA prolog 工程三件套】UB 预算记账（usedBytes 累加 + shareBuffer 置尾防踩踏注释原文 :595-597）；AIC 裸事件双缓冲（L1 A/B 各 2、L0 A/B/C 各 2、Init 时全量 SetFlag 预置 :607-628）；BS 合轴批间软件流水钩子（MM2 前等 FINISH_VEC_CKVKR :823——上一批 scatter 未完不得覆盖 mmCkvKrRes）。
- K517 | 19 scfa_kernel.h:110-113,686-691,694-700 + 16 lightning_indexer_service_cube.h:43-53 | 【多缓冲事件号编排两式】16 式：KEY 3 buf/QUERY 2 buf 不对称 + 事件号错开（QUERY=KEY+KEY_BUF_NUM 注释直书）+ 读游标反推缓冲号（:171-172）；19 式：四级旗号环形流水 V0→C1→V1→C2→V2（SYNC_V0_C1..C2_V2=6/7/8/9）+ AIC 开局连发 4 次 SetFlag(3) 预置 + 左闭右开区间尾部 bN2End+=1 修正。
- K518 | 20 service_cube_mla.h:446-471 + 16 :306-336 | 【LoadData3D 滑窗重排】LoadData3DParamsV2（l1H=m/16、l1W=16、filter 1×1、stride 1、padList[3]=255"尾部数据不影响滑窗的结果"）一条指令完成 L1→L0 NZ 分形重排，免去逐 fractal 循环；B 侧配 LoadData2DParams（repeatTimes=(n+15)/16*k/(32/sizeof) N 方向全载）。
- K519 | 17 kernel_mla_prolog_split_n.h:1391-1450 + 16 lightning_indexer_service_cube.h:243-281 | 【PA 分页偏移推导双式】17 式：ActSeqState 增量游标（prevPrefix/curPrefix/prevIndexOffset/curIndexOffset :266-274）+ 跨页 spill 记 nextPageId 物化双段偏移；16 式：整除取模推 s2BlkId/s2BlkOffset + 页尾 clamp；两者都含"ckv 与 kr 各自 headSize 分别物化"。
- K520 | 62 kernel_seg_scan_single_core.h:290-330 + 61 kernel_radix_enc.h:86-130 + tcuscan_utils.h:1983-1994 | 【位技巧四连】Muls(-1)+Adds(threshold)+Not+ShiftRight(15)+ReduceSum 数段起点（无向量比较指令时的标准解）；fp16 可排序位编码（Not→符号减 1→翻符号位→正数乘 -1 抵消，自逆）；int8 全 1 用 (int16_t)257=0x0101 双写；16 案例补充 bf16 -inf 位型 0xFF80 直接 Duplicate（lightning_indexer_service_vector.h:247-252）。

## R5 触发器新增（三段式引导）

- R5-S83-1 | 触发词"前缀和/累计和/段求和要多核并行" ⇒ 迁移 K513（上三角乘法 + B 常驻 L0B）；结果段跨核重叠 ⇒ 配 63 spmv_v2.cpp:91-105 的 fused searchsorted + SetAtomicAdd 写出。
- R5-S83-2 | 触发词"随机错值/换个 shape 就错" ⇒ 按 R2-S83-1→2→3 顺序排查：多别名屏障 → 空核同步 → 标量读前 V_S；"原子加结果偏小/首块错" ⇒ R2-S83-4（输出区先写 0）。
- R5-S83-3 | 触发词"PA/分页 KV 读写越界或乱页" ⇒ R2-S83-5 + K519（页尾 clamp + spill 双页偏移）；"cv 比例改了以后分核全乱" ⇒ R2-S83-7；"fp16 排序负数乱序" ⇒ R2-S83-8（末轮翻转）。

## R11 分诊表新增（四段分诊）

- R11-S83-1 | 症状"扫描/段求和类算子多核结果错位或段边界多算" | → K513 + R2-S83-4：上三角乘法底座 + 段重叠原子加需先初始化输出（kernel_seg_sum_vec_revert.h:117-123 的 UseAtomicWrite 包 CopyVecToGm 定案流程）。
- R11-S83-2 | 症状"随机错值且与 shape 相关/UB 残留上轮数据" | → R2-S83-1 + R2-S83-3：别名屏障与 V_S 事件（62 kernel_seg_scan_vec_single_core.h:161 是最小可复现样例）。
- R11-S83-3 | 症状"PA/BS 合轴场景读飞 KV 或跨 batch 前缀错" | → K519 + R2-S83-5：ActSeqState 增量游标 + 页内 clamp；BS 合轴尾块另查 17 :770-778 的 UpdateStepBatchParams。
- R11-S83-4 | 症状"topk/radix 类排序结果不稳定或死循环" | → R2-S83-6 + K515：二分判据修正（65 kernel_topk.h:122-127 的 next_after 收敛 + MAX_ITERS 反例）+ GatherMask 稳定抽取（61 kernel_split.h:229-256 的输出偏移 O(核数) 计算）。
