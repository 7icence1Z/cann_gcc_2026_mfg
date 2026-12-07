# sync_77 · 77 号文档（官方赛季剩余族 B：官方 swiglu 系 / gmm_swiglu_quant / transducer / reduce_all / linalgdet）手册增补

> 来源：77_官方赛季剩余族B对照注释.md（_cann_ref 官方参考库 + 59-swiglu 案例 + elec-ops-inspection / zip_prediction 官方赛包，独立实现 7 份约 10,200 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S77-1 | transducer op_kernel/optimized_transducer.h:352-356 | `Sync<HardEvent::MTE2_S>()` 写在 `return` 之后 ⇒ 永不执行的死同步，`GetTargetLabel` 内 targetsGm.GetValue 是裸读——同步语句必须位于所有依赖读之前，return 前后的死代码是同步 review 专查项。
- R2-S77-2 | reduce_all op_kernel/reduce_all.h:289-303 | 同核先 GM SetValue 写 workGm_、后 DataCopyPad 读同一 GM，中间不刷 cache ⇒ 读到初始化旧值全 1——GM 自读自写必须 `DataCacheCleanAndInvalid<..., DcciDst::CACHELINE_OUT>`，小 shape 测试可能不触发。
- R2-S77-3 | reduce_all op_kernel/reduce_all.h:323-325 + 143-171 | AtomicMin 汇合协议三处隐式配合：output 初始化 0x0101（单位元 1）、workGm 同、DataCopyPad padding 填 1——任何一处填 0 直接清零结果；原子语义下 pad 值必须选归约单位元。
- R2-S77-4 | gmm grouped_matmul_swiglu_quant_kernel.h:272-279 vs UpdateVecConfig:361 | AIV 侧 `pipe->Reset()` 后必须立即重 InitBuffer 且先 Alloc+EnQue 占位再进 barrier——Reset 与后续 InitBuffer 之间夹任何未消费 tensor 即内存错乱；A8W4 post 版（post.h:260）无 Reset 是因外层调度器已 Reset（pipeline.h:106），三处策略不可互相照抄。
- R2-S77-5 | swi_glu_tiling.cpp:295-323 | DataCopy stride 仅 16bit（≤65535）：colLen 非 32B 对齐时 `(colLen*2 - baseColLen)*dtypeLen > 65535` 强制 baseRowLen=1，且约束要同时覆盖 base 块（isInvalidBaseShape）与尾块（isValidTailCol）——长行算子 tiling 只查主块不查尾块会撞 stride 上限。
- R2-S77-6 | linalg_det.cpp:61-64 + det_detail:77-131 | 手写 Dekker/TwoSum 补偿算术必须配 `#pragma clang fp contract(off) / reassociate(off)`——编译器默认 FMA 合并会把 TwoSum 中间步骤优化掉、精度算法整体失效；4097 Split 魔数仅适用 binary32 正规数，NormalizePivot 位级捷径（167-169）必须带 lo==0 与指数域边界检查。

## R4 案例库新增（编号硬分配 K473-K480，最多 8 条）

- K473 | gmm utils_kernel.h:112-133 | 【全核屏障封装】官方注释明言 paired CrossCoreSetFlag/WaitFlag "only models one producer-consumer edge"——跨核 GM stage 同步统一封装 `SyncAll<false>`（普通阶段）/`SyncAll<true>`（workspace 复用），A8W4 流水每轮 3-4 次；我方单对 flag 当全核屏障的写法一律替换。
- K474 | gmm grouped_matmul_swiglu_quant_kernel.h:415-447 + 327-355 | 【行计数延迟换组】VecConfig.nextUpadteInterVal 按行递减，减到 0 才 DataCopy 下一组 channel scale——分组算子 vector 侧 scale 搬运频率从"每行"降到"每组"，配 unlikely 提示编译器；grouplist 累计式（curr-prev）分组直接复用此结构。
- K475 | swiglu_group op_kernel/arch35/swiglu_group_base.h:239-258 + perf.h:38,143 | 【TBufPool + 4 路累加】`TBufPool<VECCALC,12>` 一池给 groupIndex/weight/x0/x1/y 多 queue，groupIndex 求和阶段结束 `tBufPool.Reset()` 让池给计算阶段；求和本身 LargeVf 用 4 个 RegTensor 累加器 + `sum0+=sum1; sum2+=sum3; sum0+=sum2` 树形归并，大列数省 3/4 Add。
- K476 | swi_glu_tiling.cpp:403-420 + 244-267 | 【double buffer 量化判定 + base shape 贪心】DB 只在 `tileNumPerCore==2` 且关闭后单次搬运且核数不降时才关；base shape 五级比较链（核数→tile 数→baseSize→baseTileNum）+ `MustBeSingleBaseRowLen` 把 DataCopy stride 16-bit 硬限反推成数学判据——tiling 搜索框架整套可迁移。
- K477 | transducer op_kernel/optimized_transducer.h:245-252 + 300 | 【streaming logsumexp + UB 五分预算】跨 tile 合并 `globalSum = globalSum*exp(oldMax-newMax) + localSum` 数值稳定；UB 预算 `(ubSize-128)/5/32*32`（in×2+out×2+work×1）；批处理模式 finalBias 直接 `Adds(vInput, bias)` 从原输入重算，不经 exp 中间结果——长向量 softmax 分块标准件。
- K478 | linalg_det.cpp:945-965 + 924-938 | 【稀疏/稠密更新自适应】`width>256 || activeRows*2<rows` 选逐行 sparse 更新，否则 GatherMask 两级抽系数 + `(1-used)` 掩码乘 + Brcb 广播 + 64-lane 块状 Mul/Sub 的 dense 更新——同一更新操作按密度双实现选路；尾块 GM 重载用 Duplicate 本地生成恒零低半面省整块搬运（851-853）。
- K479 | reduce_all op_kernel/reduce_all.h:427-432 + 351-353 + 297-303 | 【先探后做 + AtomicMin 汇合 + 换阶段重建 pipe】每 tile `Cast→Abs→ReduceMin` 探零，min>0 跳过整 tile（bool 输入大加速）；多核汇合 `SetAtomicMin<int8_t>→DataCopyPad→SetAtomicNone` 免 barrier；两阶段 buffer 布局迥异时 `pipe_.Destroy(); pipe_.Init()` 重建——三件套整体迁移到 bool/极值归约类算子。
- K480 | linalg_det.cpp:19-54 + linalg_det_tiling.h + host 87-90 | 【ablation 留痕工程化】文件头 14 宏开关墙每宏一句收益说明 + tiling.h v28~v52 版本演进注释（改法/验证/回退条件）+ 两段式分核（perCore 先算再回算 used 免空核）+ AIV_ONLY key 省 16MB 系统 workspace（tiling.h:49-54）——竞赛代码可复盘性标杆，流程性范式。

## R5 触发器新增（三段式引导）

- R5-S77-1 | 触发词"GM SetValue 后读回是旧值/读到初始化值"或"偶发脏读、小 shape 不复现" ⇒ 查同核 GM 自读写是否夹 DataCacheCleanAndInvalid（R2-S77-2），以及多核汇合 pad 值是否单位元（R2-S77-3）。
- R2 触发词补挂 | 触发词"跨核 stage 同步后部分核读到未写完数据" ⇒ 查是否用单对 CrossCore flag 当全核屏障（K473），GM workspace 轮次切换统一 SyncAll 封装；"分组 scale 每行都搬/搬运量爆炸" ⇒ 查行计数延迟换组（K474）。
- R5-S77-2 | 触发词"长行 stride 报错/尾块越界 50xxxx"或"baseColLen 大时结果错" ⇒ 查 DataCopy stride 16-bit 判据是否覆盖尾块（R2-S77-5 + K476）；"DB 开了反而慢" ⇒ 查 tileNumPerCore==2 量化判定（K476）。
- R5-S77-3 | 触发词"float 乘积链溢出/补偿精度算法无效" ⇒ 查 fp contract/reassociate pragma（R2-S77-6）与 mantissa 周期归一（K478 的 LU 场景即 linalg_det.cpp:1296-1301）；"Kahan/TwoSum 结果和 naive 一样差" ⇒ 编译器 FMA 合并是首查项。

## R11 分诊表新增（四段分诊）

- R11-S77-1 | 症状"GM 读回旧值/原子汇合结果被清零" | → R2-S77-2 + R2-S77-3：刷 cache + 单位元 padding 协议（reduce_all.h:289-359 定案流程）。
- R11-S77-2 | 症状"跨核 workspace 复用数据竞争/流水轮次错位" | → K473 + R2-S77-4：SyncAll 封装 + Reset/占位协议（gmm utils_kernel.h:112-133 + pipeline.h:92-138）。
- R11-S77-3 | 症状"长行拷贝异常/尾块计算越界、tiling 在宽列下失效" | → R2-S77-5 + K476：stride 16-bit 判据 + base shape 搜索 + DB 量化判定（swi_glu_tiling.cpp:24-427）。
- R11-S77-4 | 症状"浮点补偿算法精度不达标/累乘链溢出" | → R2-S77-6 + K480：pragma 保护 + 位级捷径边界检查 + ablation 留痕（linalg_det.cpp:61-188 + tiling.h）。
