# sync_80 · 80 号文档（CANN 官方案例库：32-incre-flash-attention / 29-grouped-matmul）手册增补

> 来源：80_CANN案例_increFA与groupedmatmul逐行.md（_cann_cases_ref 官方案例库两案例，精读约 10,700 行，覆盖核心代码约 55%）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S80-1 | 32 op_kernel/arch32/incre_flash_attention_split_Bbn2s2_Us2.h:2500-2508 + 166-176 | PA 回调参数必须在 Vector 侧打包 64B UB、经 S_MTE3/MTE3_S 事件落 GM 再 SetSelfDefineData 给 Cube，64 位地址拆高低 32 位（DataCopy 不支持 64 位拷贝）——回调跨核传参不能直接传指针，回调执行在 Cube 侧参数在 Vector 侧，内存视图不同。
- R2-S80-2 | 32 op_host/incre_flash_attention_tiling.cpp:2641-2645 + 3664-3668 | tiling 下沉（actualSeq tensor data 指针为空）时 sInnerSize 基块不得按真实 seq 收缩，否则下沉期算出的 workspace 小于运行期真实所需——下沉/非下沉两条路径的 tiling 参数约束集必须显式分开维护。
- R2-S80-3 | 32 op_kernel/arch32/incre_flash_attention_split_Bbn2s2_Us2.h:3974-3982 + 2423-2431 + 2446-2454 | MSD 快路把 antiquant offset 吸收进预处理后，所有对外输出 lse 的路径（FA/FD/SysPrefix 三处）都要 Muls+Add 补回 qRowSum*scale 项——数学优化动了中间量，每个对外承诺都要回溯修正，漏一处即精度 bug。
- R2-S80-4 | 29 op_kernel/grouped_matmul_quant_mixcore.h:207-209 + 243 | CV 槽流水的双向限流不可省：AIC 写满 PIPELINE_NUM 格才 CrossCoreWaitFlag，AIV 每消费一格 SetFlag 还槽；PostCompute :167-173 还要把收尾未消费的槽等完——省掉任一方向 flag 都是数据竞争。
- R2-S80-5 | 29 op_host/op_tiling/grouped_matmul_tiling.cpp:1950-1951 + 2047-2052 | `return ge::GRAPH_PARAM_INVALID; // continue A8W8` 用错误码当控制流信号驱动外层回落路由——错误码第二语义会在新增中间状态时误路由，回落只能靠显式返回值字段。
- R2-S80-6 | 29 op_kernel/grouped_matmul_utils.h:94-97 | `offsetof` 黑魔法 `(size_t)(&((tilingType*)0)->member)` 把 tiling 结构体布局与 GM 二进制强耦合，加成员不重编译静默读错位——GM tiling 寻址用框架宏或 CONST_TILING 编译期形态。
- R2-S80-7 | 29 op_kernel/arch32 变体 antiquant_a16w8_msd.h:29 + 177-187 | 流水尾 POST_SKIP_ITER_NUM=3 是与 MM 流水深度隐式耦合的魔数，改 PRE_LOAD/流水深度必须同步改且无编译期联动——流水参数必须与 preload 档位同源定义。
- R2-S80-8 | 32 op_kernel/incre_flash_attention_arch32.h:207 与 214 | `KERNEL_TASK_TYPE_DEFAULT` 同一入口连续声明两次为历史合并残留；任务类型只在入口声明一处，双声明掩盖了"谁真正生效"的审查视线。

## R4 案例库新增（编号硬分配 K489-K496，共 8 条）

- K489 | 29 op_kernel/grouped_matmul.h:266-276 | 【跨组连续核间调度】`curBlock = coreIdx>=count ? coreIdx : coreIdx+coreNum; curBlock += coreNum; count = curCount % coreNum` 把全部组的分块串成全局编号流——组边界核不空转；分组算子（gmm_quant/eigh 大档）直接替换"每组独立分核"。
- K490 | 29 op_kernel/grouped_matmul_quant_mixcore.h:26,200-212,232-244 | 【CV 4 深轮转槽】`workSpaceOffset = baseM*baseN*(coreIdx+(cubeNum%4)*coreNum)` + 双向 CrossCore flag 限流，全程无 SyncAll——Cube↔Vector 经 workspace 耦合的标准解，替代单槽同步。
- K491 | 29 op_host/op_tiling/grouped_matmul_tiling.cpp:557-593 + 64 | 【0.95 利用率动态分块】枚举 singleN 取 `curTaskNum/AlignUp(curTaskNum,aicNum) >= 0.95` 首解（EFFECTIVE_TASK_RATIO，注释列 DSKV3/Qwen3/30B 实测依据）——多目标 tiling 问题化成一维"尾圈利用率"搜索。
- K492 | 29 op_host/op_tiling/grouped_matmul_tiling.cpp:1298-1366 | 【L1 满载三步贪心】FullLoadK（K 全载）→ TryFullLoadA（A 全载）→ 缩 baseM（+16 防不均），每步带显式容量不等式——L1 分档链的可复用骨架，StepKa/Kb 互除取整 :1360-1364 保 A/B 节拍一致。
- K493 | 32 op_host/incre_flash_attention_tiling.cpp:2580-2656 | 【sInnerSize 按流水失衡分档】非 GQA 8192 / GQA 非伪量化 8192（cube 发大块减通信）/ GQA 伪量化 1024（cube 发小块让 vector 被 mte2 掩盖）/ 32MB workspace 约束三档——分档必须写明带宽-算力推理。
- K494 | 32 op_host/incre_flash_attention_tiling.cpp:2086-2116 + 2118-2159 | 【负载均衡线段分核】(b,s1,s2,n2) 展开成线段累进封核，切在 S2 中间才计规约份数；FD vector 侧 `剩余负载/剩余核数` 动态重算上限——贪心+重算优于静态均分，可迁 eigh 大档与 gmm 稀疏 seq。
- K495 | 32 op_kernel/arch32/incre_flash_attention_split_Bbn2s2_Us2.h:137-261,382-397 | 【PA 零拷贝回调协议】CFG_MDL_EXCEED_INIT_CALLBACK 回调内逐 block table 拼非连续 B 矩阵直进 L1（bmm1BaseN==blockSize 整块直拷 :237-239）——非连续输入不预拼 buffer 的标准解。
- K496 | 32 op_kernel/arch32/incre_flash_attention_split_Bbn2s2_Us2.h:3730-3731,2679-2690,3236+ | 【softmax 跨块状态机】max/sum 常驻 UB 初始化一次 + SoftmaxFlashV2 resume 续算 + Bmm2 结果 exp(max_new-max_old) 重标定合并——"只算新增段"的增量机制，可迁任何 running 归约（FD/LSE 合并 :2340-2375 与 :3885-3924 为其 GM 版）。

## R5 触发器新增（三段式引导）

- R5-S80-1 | 触发词"分组算子组边界核空转/小组专家负载不均" ⇒ 查跨组全局块号调度（K489）；"Cube/Vector 经 workspace 交接出现数据竞争或流水断档" ⇒ 查 4 深轮转槽双向限流协议（K490 + R2-S80-4）。
- R5-S80-2 | 触发词"tiling 下沉后 workspace 不够/下沉场景跑挂" ⇒ 查下沉与非下沉的 sInnerSize 约束分离（R2-S80-2）；"伪量化输出 lse 差一个 scale 量" ⇒ 查 MSD offset 补回三处是否齐全（R2-S80-3）。
- R5-S80-3 | 触发词"非连续 K/V 想预拼 buffer" ⇒ 先评估 PA 回调零拷贝协议（K495）；"分块归约每块都全量重算" ⇒ 查 softmax 状态机 resume + exp 重标定（K496）；"GQA 场景 UB 溢出" ⇒ 查 Bmm1 M 维是否漏乘 msdIterNum（文档 B4）。

## R11 分诊表新增（四段分诊）

- R11-S80-1 | 症状"分组矩阵乘部分核空转/不等长组负载失衡" | → K489 + K490：全局块号调度 + CV 槽流水（grouped_matmul.h:247-280 + quant_mixcore.h:200-244 定案流程）。
- R11-S80-2 | 症状"PA/paged 场景 KV 预拼耗时大或 workspace 爆" | → K495 + R2-S80-1：B 矩阵回调零拷贝 + 64B 参数槽协议（split_Bbn2s2_Us2.h:137-261）。
- R11-S80-3 | 症状"decode 长序列每轮重算 softmax 或 FD 合并数值溢出" | → K496：跨块状态机 + LSE 域 Max→Exp→Div 合并（split_Bbn2s2_Us2.h:2679-2690, 3885-3924）。
- R11-S80-4 | 症状"tiling 分档拍脑袋改了变慢/错误码驱动回落误路由" | → K491 + K493 + R2-S80-5：0.95 利用率搜索 + 失衡方向分档注释 + 禁止错误码第二语义（grouped_matmul_tiling.cpp 定案流程）。
