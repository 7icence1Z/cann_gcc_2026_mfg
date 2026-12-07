# sync_73 · treelinemindistance 族 8 份对照蒸馏

## R2 死亡名单新增

- [R2-k74-1] argmin 平局写 `d2<=best`（非严格小于）：硬件归约后平局被后到的更大索引覆盖，判卷"距离相同取最小索引"直接错；必须严格小于，或用硬件 WholeReduceMin(ORDER_VALUE_INDEX) 的升序先到者语义（xju kernel:46、NJPJI kernel:9）。
- [R2-k74-2] 距离中途开根：每段多一条 Sqrt 且引入舍入差使 d² 平局判定漂移；全族 8 份都在中间域比较 d²，只在写回前 Sqrt 一次（NJPJI kernel:275、xju kernel:48）。
- [R2-k74-3] fp16 域直接算距离平方：65504²≈4.3e9 溢出 fp16 max 且精度不足；fp16 输入必须先提升 fp32（Cast CAST_NONE），收益只留带宽与筛选阶段（NJPJI kernel:11 注释、xjtu kernel:494-497）。
- [R2-k74-4] 整数位技巧（Or 修零长度、位域缩放）在 fp16 域照搬 fp32 版本：fp16 subnormal 位模式不同，jnu L120-125 明确为 fp16 换回 Compare+Select；Morton 量化、coord_scale 也都按 dtype 分通道（jnu vector.h:128-132、gcw pairs_1024:107）。
- [R2-k74-5] 尾块与主块用不同浮点表达式顺序：MulAddDst 融合链 vs 逐项 Add 产生的 d² 位模式不同，平局判定在 chunk 边界抖动；尾块标量路径必须逐项复刻主块公式顺序（jnu tiled.h:281-283 注释原文 "Match the residual formula and sum order of full chunks, including ties"）。
- [R2-k74-6] fp16 筛选的候选集直接当最终答案：fp16 排序在大动态范围（coord_scale 触 0x1f800000 钳位）会让小坐标聚同一 Morton 桶、真实最近段被挤到 K 之外漏筛；两阶段只能"fp16 定候选、fp32 定值"，且候选集要留冗余（gcw 取前 2 优×8 组=16 候选，gcw pairs_1024:93-111、4.1 节事故）。
- [R2-k74-7] 两轮剪枝阈值写绝对值：jnu 用 `bound+0.000032f*(scaleBound+bound+1.0f)` 相对容差，scaleBound 是全坐标幅值平方；照抄 `+1e-5f` 绝对值在大坐标场景漏筛/过筛（jnu spatial.h:468）。
- [R2-k74-8] host 与 kernel 各自独立维护同一套 UB 预算公式：jnu host `ConsiderSpatialOrdering` 的核算式与 kernel `BindSpatialWorkspace` 的 `initialSize` 是两套表达式，平台 UB 变化（>184KB 核）时 kernel 会用到未分配区间；SEU 用 static_assert 编译期锁死布局才是对的做法（jnu host:96-97 vs spatial.h:420-424；SEU kernel:153-158）。

## R4 案例库新增（编号硬分配 K441-K448，最多 8 条）

- K441 WholeReduceMin(ORDER_VALUE_INDEX) 索引编码 argmin：一段 64-lane 一次归约出 (value,index) 交错对，value 用 mask `0x5555555555555555`（偶数槽）抽、index 抽奇数槽，两级解码 `(slot/2)*64+GetValue(slot+1)`；8/8 份实现全部收敛到这一招，是族内最大公约数（ceprei kernel:553-593、SEU kernel:875-883、gcw tree_pairs.h:145-148、jnu spatial.h:288、xdInternet common.h:379-384）。
- K442 点/段轴向自适应判据：`corePointCount/2 > segmentsPerBatch` 时向量化点轴（每乘数变标量、每项折叠 FMA、增量维护 argmin 无 reduce 无握手），否则段轴（一次 WholeReduceMin 出整行）；ceprei 把成本模型写成显式注释（点轴赢在摊销覆盖标量读），一行判据适用所有成对距离类算子（ceprei kernel:124-144）。
- K443 双 context 标量-向量事件乒乓：点 i 几何（ctx0）发出后立即发点 i+1（ctx1）再回头收 ctx0 的 reduce 结果——reduce/compute 重叠消每点一次 V/S 往返；EVENT_ID0/EVENT_ID1 各配一对 SetFlag/WaitFlag，独立 reduce 缓冲（ceprei kernel:601-641，全族唯一 reduce 流水重叠）。
- K444 fp16 粗筛→fp32 精算两阶段 + 2 的幂 coord_scale：全 batch max 的指数钳 [0x1f800000,0x5f800000] 构造 `bits_float((254-(exp>>23))<<23)` 缩放因子，RINT 转 fp16 无舍入误差；fp16 域 8 组×128 段 WholeReduceMin<half> 筛 top-2（GatherMask 取胜者 index、+0x3800 加回 1.0、Compare NE ramp 置非最优 inf），归并 16 候选后 Gather 回 fp32 段表精算——值永远来自 fp32，fp16 只决定候选集（gcw pairs_1024.h:93-273）。
- K445 Morton 排序 + SAT 盒下界两轮剪枝（唯一亚线性最近邻）：坐标 10bit 量化 → Spread 位扩展 4 轮 ShiftLeft/Or/And 向量化 → 硬件 Sort+Extract 取秩；空间 cell（≤64 cells、每 cell≥32 点）内对每段算 6 轴分离轴下界（3 坐标轴 + 3 个 D×轴叉积，|D|²−D_axis² 倒数预除，1e-20 floor）作为保守距离下界，GatherMask 压缩候选 → 64/chunk 精算 → 上界 `+0.000032f*(scaleBound+bound+1)` 相对容差二轮压缩（jnu spatial.h:176-200、442-475；spatial_index.h:20-76）。
- K446 多 limb 精确有理数 argmin（平局数学保证）：fp16×2^24 是精确整数 → TreePacketRational64<4,24> base-4096 位包在 16-lane 向量上无溢出精确加减比较；fp32 用 limbs=(maxExp−minExp+28+11)/12 个 base-2^12 位包覆盖全尾数；精确算术只花在疑似平局行（score×(1+2^-14) 膨胀圈定 pending 位图）；共线平局用叉积误差界证书（<共线分量和×2^-15 才可能共线，rounded cross product never accepts a tie）（xjtu kernel:104-236、494-557、255-421）。
- K447 offset 表种子+倍增生成与编译期形状特化：8 个标量种子 → Adds(dst[filled],dst,filled*stride,filled) 倍增扩表，可与前置 DMA 重叠（比 CreateVecIndex 少全宽指令）；(SCHEDULE,RESIDENT_OWNERS)/MODE 编进模板参数后静态实例连 GET_TILING_DATA 都跳过（SEU tiny 只拷 7 个标量），xcu volatile 预读 3-5 个 uint64 预热 cache（jnu device_common.h:26-39、xdInternet kernel:144-156、SEU kernel:1432-1443、gcw tree_tiny.h:254-266）。
- K448 stride-DMA 双输出合并与 host 侧魔法数除法：fp32 距离与 int32 索引同宽，两输出 GM 地址间距 ≤4GB 时用 `DataCopyExtParams{2,4,0,gap-4,0}` 一个双块 DMA 写两个输出省一半 MTE3 请求；host 预算 multiplier/shift（`(1<<32)*(2^s-d)/d+1`）传 kernel，core/batch 边界除法全变乘移（jnu kernel:205-229、SEU host:23-35 + kernel:514-519）。

## R5 触发器新增（三段式）

- [R5-k74-1] 触发：要实现"多候选取最小+索引"（最近邻/top-1/argmin 归约） → 想到 8/8 份 treeline 全收敛到 WholeReduceMin(ORDER_VALUE_INDEX)+0x5555 mask 两级解码（K441） → 下次不再手写 Compare/Select 链；先确认所用 Reduce API 的 value/index 段位与 repeat stride 语义再抄参数。
- [R5-k74-2] 触发：点×段（或任意成对距离）想定向量化轴向 → 想到 ceprei 判据 `点数/2 > 段数` 才向量化点轴（K442） → 下次按摊销模型一行判据选轴向，双 context 乒乓（K443）消 reduce 握手；别学 NJPJI 给每段跑 20 条掩码指令还不留快速路径。
- [R5-k74-3] 触发：大候选集（≥512）想全量 fp32 精算 → 想到 gcw fp16 筛选+fp32 精算与 coord_scale 溢出事故（K444、R2-k74-6） → 下次 fp16 只定候选集（留冗余候选）、fp32 定值；coord_scale 用 2 的幂保 RINT 无舍入。
- [R5-k74-4] 触发：argmin 平局判定担心 fp 伪平局/伪不等 → 想到 xjtu 多 limb 精确包与"候选圈定再精算"（K446） → 下次先膨胀圈 pending（1+2^-14）再精确算；fp16 场景直接 ×2^24 整数化，别自己发明 epsilon 比较。
- [R5-k74-5] 触发：大 N×大 M 最近邻想突破 O(N·M) → 想到 jnu Morton+SAT 两轮剪枝（K445） → 下次至少先上 6 轴分离轴下界公式做粗筛（spatial.h:176-200 纯公式可单取）；阈值必须是含 scaleBound 的相对容差（R2-k74-7）。
- [R5-k74-6] 触发：写 argmin 的尾块/标量回退路径 → 想到 jnu 注释"Match the residual formula and sum order of full chunks, including ties"（R2-k74-5） → 下次尾块逐项复刻主块公式顺序（含 MulAddDst 融合与否），并审计中间域永远 d²、只写回前 Sqrt。

## R11 分诊表新增（症状 → 定位 → 判读 → 动作）

- 症状"argmin 结果索引随机错/平局点错位" → 定位 xju kernel:46、NJPJI kernel:9 → 判读：比较用了非严格小于，或中途开了 Sqrt 引入舍入漂移 → 动作：中间域严格 d² 比较 + 硬件 ORDER_VALUE_INDEX；尾块公式顺序与主块逐项一致（R2-k74-1/2/5）。
- 症状"fp16 输入结果溢出/精度塌缩" → 定位 NJPJI kernel:11、xjtu kernel:494-497 → 判读：在 fp16 域直接算距离平方（65504² 溢出）或位技巧没分 dtype → 动作：Cast 提升 fp32 计算输出前降回；位域技巧按 dtype 分通道（R2-k74-3/4）。
- 症状"fp16 筛选偶尔漏掉真实最近段" → 定位 gcw pairs_1024.h:93-111 → 判读：大动态范围下 coord_scale 触钳位、fp16 量化聚桶 → 动作：候选集留冗余（top-2×多组）、fp32 定值；超范围输入回退全量 fp32（R2-k74-6）。
- 症状"两轮剪枝大坐标输入漏筛" → 定位 jnu spatial.h:468 → 判读：阈值抄成绝对容差 → 动作：改相对容差 `bound+0.000032f*(scaleBound+bound+1)`；下界失效兜底全算（R2-k74-7）。
- 症状"改了 host 分核/UB 核算后 kernel 越界写 workspace" → 定位 jnu host:96-97 vs spatial.h:420-424 → 判读：两侧独立维护同一预算公式 → 动作：预算公式单点维护 + kernel 侧 static_assert 锁布局（SEU kernel:153-158 范式）（R2-k74-8）。
- 症状"平局被要求最小索引但硬件归约给了别的" → 定位 ceprei kernel:553-593、SEU kernel:875-883 → 判读：reduce 结果 index 段位/交错槽读错，或 0x5555 mask 用错块数 → 动作：value 偶数槽、index 奇数槽，两级解码 `(slot/2)*64+GetValue(slot+1)`；多 chunk 时先修 chunk 基址再加（R11 旧条目 K433 同族）。
- 症状"编译时间爆炸/二进制过大" → 定位 xjtu 17,878 行、xdInternet 21 mode → 判读：(SCHEDULE,RESIDENT_OWNERS) 组合实例展开过多 → 动作：评估判卷形状集合后收敛实例维度；通用库场景收敛到运行时分派（R4-K440 反面教训同源）。
