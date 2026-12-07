# sync_40（手册增补，不改 playbook 原文件）

## R2 死亡名单新增

- 我方 T3CubeAIC MIX spike（v142.1-v142.3，本地 swi_glu.cpp L2092-2239）：host SetBlockDim(40) 违反 MIX 约定（blockDim=AIC 数，AIV=2×）→ 40 AIC+80 AIV 超订 → SyncAll 跨波次死锁；V142_AIC_CUBE=0 判死存档，合回时不带入（40 号确认）。
- 我方 v142.2 MmadParams 第 6 参 enUnitFlag=true（L2089-2090）：单发 Mmad 首拍置 unitFlag 无生产者 → AIC 内部挂死嫌疑，预先剪除；开链时必须 false。
- 台账凭记忆记行数：xju swi_glu.cpp 记 "1012 行" 实测 534（40 号校正）→ 死刑：交接行数一律 wc -l 实测后录入。
- ceprei L168-169 自注：单 tile 核开 nFast 序实测更慢 → 死刑：tile→core 映射优化不做网格前提判定全局开。

## R4 案例库新增（编号硬分配 K177-K184，共 8 条）

- K177：ceprei tiling.reserved 位掩码打包 5 路由开关（combined_=1024/combinedWide_=2048/residentK_=512/branchWideK_=128/wpWideK_=256，L80-84）——结构体零加字段扩展路由。
- K178：ceprei v154 nFastOrder_ N 最快序（L162-174）：每核两任务或 stride%nBlocks==0 时 N-fastest，W 常驻 L1、跨任务 A 预取掩盖取数；groupedProjection 强制关。
- K179：ceprei 有界 lookahead CrossCore 握手替代 SyncAll（L406-419：lookahead=8、ready 0/release 2、每 flag ≤4 token 在 DAV_2201 0..15 内；L1688-1697 组上限 8 token）——前提：workspace 不复用。
- K180：ceprei 迟一拍 Mmad + 三延迟守卫（L993-997 C5：先发本 unit MTE1_M 再发上一 unit Mmad；L1051-1076：l1GuardPending_/fixPending_ 挂到最晚必须等的点）。
- K181：ceprei W/A 同 MTE2 队列背靠背单等待（L923-925）——顺序队列内发射序=完成序，两道等待删成一道。
- K182：ceprei C3 bias 预取藏进 ready 等待之前（L467-471）——不可省 DMA 挪进"别人等我"的窗口。
- K183：ceprei AddBiasRows 批行偏置（L2170-2181）：BinaryRepeatParams{1,1,1,rowStride,rowStride,0}，rowStride=pitch/8，一条指令顶 rows 次 Add；出参 srcStride=(pitch-compactPitch)/16 处理 pad（L2311）。
- K184：MIX 路线复活三件套（40 号收官结论）：①per-key KERNEL_TASK_TYPE 声明（ceprei key 189/190/43/35/31/9/65/66/185/4=MIX_AIC_1_1，key 52/67/68/40/5=MIX_AIC_1_2，L7494-7618）②同一 kernel 内 ASCEND_IS_AIC/AIV 分支 + CrossCoreSetFlag/WaitFlag 有界握手（非 SyncAll）③host blockDim=AIC 数——判死的是我方用法（SetBlockDim 语义错读），不是 MIX 路线本身。

## R5 触发器新增

- 触发词"MIX 挂死/SyncAll 跨波次死锁"→ 分诊三连：host SetBlockDim 是否=AIC 数？同步是否 SyncAll（应换 CrossCore flag 握手）？MmadParams enUnitFlag 是否 true？
- 触发词"通知计数溢出/旗标失效"→ 查 lookahead 上界与"workspace 是否复用"隐含契约（ceprei L407-409）；组上限>8 即溢出 0..15 计数器。
- 触发词"合回大佬代码"→ 先 grep 我方死码旗标（V142_AIC_CUBE/V128_KERNEL_MATMUL/spinAcc 探针），死码段（约 210 行）不合回（40 号确认 33 号结论）。
- 触发词"极小 tile Mmad 异常"→ 查 unitFlag 链（中链 2/尾 3）+ (m/16)*(n/16)<10 是否补 PipeBarrier<PIPE_M>（ceprei L1016/1019-1020）。

## R11 分诊表新增

- MIX_AIC 路线问题 → ①host blockDim 语义（AIC 数，官方 split_ws.h）②SyncAll vs CrossCore 握手 ③enUnitFlag 无生产者 ④对照 ceprei K184 三件套。
- Kernel 效率怪异（仅小 tile）→ unitFlag 消费链 + PIPE_M 补洞阈值 (m/16)*(n/16)<10；DataCopy repeatTimes uint8 上限 255（ceprei L2319-2321）。
- 交叉核读行数交接 → 先 wc -l 回核（xju 1012→534 教训）；DirectCv 类代码先查 tiling.reserved 位掩码与旗标 ID 分区表（ready 0/1、release 2/3、slab 8、plane 9/10、SyncAll 保留 11..14，ceprei L1069-1073）。
