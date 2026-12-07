# sync_36 — cuhksz 主体逐行手册增补（来源：36_cuhksz_主体逐行.md）

## R2 死亡名单新增

- [R2-cuhksz-1] "Silu 融合进单条指令"是伪命题：ApplySilu 是 Muls→Exp→Adds→Div 4 条指令序列（swiglu_vector_math.h:22-28），全库 15 处调用全部展开（如 k256_cube.h:336、wide_cube.h:246）。07 号文档"Silu 融合指令"提法如被理解为单指令即证伪。
- [R2-cuhksz-2] "5 级 fp16 归约"数字错误：逐行只找到 4 级 fp16 舍入链（dot→half、+bias half、SiLU→half、Mul half，swiglu_resident_vector.h:74 注释原文列出四级；swiglu_vector_math.h:44-58）+ 3 级 fp32 归约树（swiglu_compact_vector.h:154-158）。"5 级"未复现，应降级表述。
- [R2-cuhksz-3] unitFlag=3 不是自由加速项：mc 非 16 倍数时必须退回 M_FIX/FIX_M 软件事件对（swiglu_wide_cube.h:80 fineSync 判定、L84/L88/L100 软件同步路径）。无对齐检查直接套 unitFlag 会在尾块翻车。
- [R2-cuhksz-4] 跨核 ACK 提前依赖"MTE3 只读 out"前提（swiglu_wide_cube.h:242-245、swiglu_k256_cube.h:176）：抄调度不改前提即数据竞争。

## R4 案例库新增（K145-K152）

- K145 编译期 shape 固化的 tiling 协议：STATIC_D 22 档+ACTIVE_BLOCKS 挪用为行数/job 数编码（tiling_key_swi_glu.h:19-24；swi_glu.cpp:123-128 rows=13+4*range+ACTIVE_BLOCKS 常量化进模板），运行时仅按偏移直读标量（swi_glu.cpp:267-269）。
- K146 Mmad→Fixpipe 硬件同步（unitFlag 成对）：Mmad p.unitFlag=3 + FixpipeParamsV220 f.unitFlag=3 后零软件同步，仅剩一针 CrossCoreSetFlag<2,PIPE_FIX> 给 AIV（swiglu_short_cube.h:260-272；swiglu_k256_cube.h:93-103、278-284、411-415）。
- K147 unitFlag 分级累加：K256 拆 4 段 KH=64 Mmad，前三段 unitFlag=2、末段=3，页释放延迟换双缓冲（swiglu_k256_cube.h:94-97 注释 "Deferred page release allows the other page's next MTE1 load"）。
- K148 三级 fp32 归约树 + K 尾 fma 直累：datablock→pair→pair 每次 repeat 手工分片 ≤240，K 尾不进树、asc_fma 直累 prefix 保 fp32 精度（swiglu_compact_vector.h:152-158、165-175）。
- K149 K64 两级 BlockReduceSum 特判：dim==64 时先 64 行块归约再 8 行合并，其余走 WholeReduceSum，编译期参数切换双路线（swiglu_resident_vector.h:365-379）。
- K150 空消费者仍参与握手：尾块 rows==0 时仍执行 READY wait+ACK set+flag 归还，防对方死等（swiglu_k256_cube.h:162-168 注释 "Empty tail consumer still participates in both READYs and ACK join"）。
- K151 C2 传输与 SiLU 重叠：ApplySilu 排在等 C2 的 CrossCoreWaitFlag/DataCopy 之后、bias2 Add 之前，exp/div 流水藏进 MTE2 等待（swiglu_k256_cube.h:336-338；swiglu_wide_cube.h:246-249）。
- K152 tiling ABI 用 offsetof 焊死+宏劫持 clearWorkspace：static_assert(offsetof(...,blocks)==28) 配指针直读（swi_glu.cpp:41、242、249、267），MMAD/Fixpipe 家族经宏重定向免 KFC 初始化（swi_glu.cpp:383-408，NotifyEvent<PIPE_MTE3> L394）。

## R5 触发器新增

- [R5-cuhksz-1] 触发：评审/转述材料出现"融合成单条指令""单指令 SiLU/exp"类说法 → 动作：要求给出内建算子名或指令行号；cuhksz 案例中该说法已被 4 指令序列证伪（swiglu_vector_math.h:22-28）。
- [R5-cuhksz-2] 触发：材料出现"N 级归约/N 级舍入"但无逐级行号 → 动作：按 compact_vector.h:154-158（3 级 fp32）与 resident_vector.h:74（4 级 fp16 舍入链）逐级点名，对不上即降级表述。
- [R5-cuhksz-3] 触发：拟在 Mmad/Fixpipe 间引入 unitFlag → 动作：先检查 m 维是否 16 对齐（wide_cube.h:80），未对齐必须退软件事件对；同时确认尾块路径。
- [R5-cuhksz-4] 触发：复制跨核提前 ACK 调度 → 动作：核对"MTE3 只读 out"前提是否仍成立（wide_cube.h:244 注释），stage 缓冲若被 MTE3 触碰即回退到完成后再 ACK。

## R11 分诊表新增

- AIC/AIV 双进程 + GM workspace scratch 类问题（UB 装不下两条投影）→ 先读 36 号文档第二节第 7 条与 wide_cube.h:28-29，再对照 k256_cube.h VectorJob 的握手序。
- "精度对不上参考输出"类问题 → 先查四级 half 舍入链位置（vector_math.h:44-58、resident_vector.h:387-401），再查 K 尾是否漏出归约树（compact_vector.h:165-175）。
- "尾块死锁/卡 flag"类问题 → 先查空消费者是否参与握手（k256_cube.h:162-168），再查 #pragma unroll 1 是否被误删（k256_cube.h:309、350）。
- "小 D shape 性能异常"类问题 → 先确认是否走对 STATIC_D 档（swi_glu.cpp:111-145 分流表），compact 索引固定开销在小 D 才回本（compact_vector.h:90-103）。
