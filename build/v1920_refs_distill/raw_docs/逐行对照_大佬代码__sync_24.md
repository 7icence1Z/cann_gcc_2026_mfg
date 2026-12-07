# sync_24 · 手册增补（来源：24 号文档，ceprei swi_glu.cpp 2426–3950）

> 编号：R4 案例库 K17-K20=k20、K21-K26=k21、K27-K31=k22、**K32-K38=k23（已落盘，见 sync_23.md/台账）**，
> 本文件从 **K48** 起顺延（K48-K56）。
> ⚠️ 编号曾出现两套并发改动（K48 起 vs K48 起），本文件按"先落盘者保留"原则统一为 K48-K56，
> 如与 team-lead 最新裁决不符，以裁决为准合并时顺延改号即可。
> 依据：`逐行对照_大佬代码/24_ceprei_Vector族逐行.md`（ceprei_Tnx swi_glu.cpp Vector/D1 族）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| batch bias 逐元素 scalar UB copy 循环 | 被证伪：换"每 bias 一发小 DMA + 向量 Cast"，且向量路连 V→S 握手一起省 | swi_glu.cpp:2497-2499（v126 注释）、2509-2512、3255-3265 |
| 批量路径 FP16 round-trip（bias 前显式落 FP16） | 被证伪：1e-2 容差下偏差 ≤~1e-4*scale，每 batch 省 4 条 Cast + 一条 barrier；cube 路的舍入由 Fixpipe 免费给 | swi_glu.cpp:2873-2876（v153 注释） |
| 全量 tiling 结构拷贝（小输出路径） | 被证伪：整包拷内嵌 full TCubeTiling，在该尺寸下压满 scalar 管道；改逐字段拷 9 项进 64B 本地结构 | swi_glu.cpp:2983-2990（v124）、3705-3716；反例 Vector 仍整包拷 :2434 |
| 多行 span 缓存跨 batch 复用 | 被证伪：两个多行 batch 首行必不同 ⇒ 强制重载零成本，还消灭脏行读（(8,44) defect） | swi_glu.cpp:3384-3388（comb90d） |
| DirectTiny 直通对窄 N 一刀切 | 被证伪：n=2 实测 ~+0.4 回归（联合 DeQue 卡 X span），门必须开在 3≤n<16 | swi_glu.cpp:3056-3062（c123 实测） |
| PIPE_ALL 兜底 fence（Cast 读→stage 复用冲突） | 被证伪：TQue 复用自带反向 V->MTE2 事件，PIPE_V 已是最窄 fence，PIPE_ALL 只串行化无关管道 | swi_glu.cpp:2700、3560-3564（c106/c107 注释） |
| d=1 小 chunk 一味打散 | 被证伪：512 chunk 让 >4096 输出 slice 单块化（与 key1 c97 同款单块红利）；小 chunk 只给小总量运行时档 | swi_glu.cpp:3862-3864（comb102）、3767-3768 |
| 对齐 fp16 参考靠手修数 | 被证伪（批量路）：CAST_NONE 对 float→half 选 RINT，即 numpy 的 round-to-nearest-even；CAST_ROUND 才是半远离零 | swi_glu.cpp:2518-2521 |

## R4 案例库新增

### K48 batch bias 独立队列早发晚用（c116）
- 专用 batchBiasQueue_：DMA 只 EnQue，消费排在 PackShortDots 之后，传输藏在 X/权重工作背后（24 号 §二.1，swi_glu.cpp:2552-2559、2945-2947）。

### K49 一块 FP32 大池 + 偏移切片替代 N 个 InitBuffer
- Vector 用 workFpBuf_ 单描述符（"one pool descriptor rather than fifteen"，:2454-2456）；Short 用固定偏移 Work<>() 模板 + static_assert 32B 对齐（:3158-3178）。8K 归约暂存复用为 16 行乘积瓦片，UB 零增长（:2579-2581）。

### K50 WholeReduceSum 的 dstRepStride 与 srcRepStride 口径不同
- float 的 dst 对齐 4B、dstRepStride=1 按 float 元素计；srcRepStride 按 32B 计——同一条指令两个 stride 单位（24 号 §二.5，swi_glu.cpp:2618-2619）。

### K51 Gather 修 16<k<32 且 k%8≠0 的非对齐权重
- 标量造行 0 索引（越界 lane 钳到 k-1）→ S_V 握手 → Adds 逐行加 k*sizeof(float) 字节偏移造 2D 索引表 → Cast 后 Gather 一次修整（24 号 §一.2c，swi_glu.cpp:3000-3001、3082-3092、3487-3501）。

### K52 DirectTiny：一趟 staging + 手工伪造缓存不变量复用 stock 流水
- 一趟 queue 手递手搬 [b1|b2|W1|W2|x-span]（:3297-3309），Cast 全转后手填 cachedWeightStart_/cachedWCols_/cachedXBase_/xPreloaded_ 四成员，stock PackShortDots 无感知复用——不写第二套点积流水（:3341-3346）。

### K53 缓存命中判断用范围而非等号（预载方案的前提）
- `start ∈ [cachedWeightStart_, cachedWeightStart_+cachedWCols_)`（:3527-3529）配合 PrefetchFullWeights 整 N 预载（count≥n 必摸遍全部 W 列，:3105-3107）；Vector 老版只会判等号（:2707）。

### K54 D1Raw 无 TPipe：LocalTensor(TPosition, offset, size) 直构 + 三事件手挂
- blocks≤2 专用（:7446）：裸 UB 五块（:3902-3906），MTE2_V 旗夹标量读、V_MTE3 旗护写回、循环尾 PIPE_ALL 等两个 buffer 使用者（:3913-3942）。

### K55 GM 标量读藏进 DMA 飞行（v124）
- 先发 x DMA 再做 4 个 GM 标量读：deepPipe 版 DMA(:3784-3787)→LoadScalars(:3788)；D1Raw 版 DataCopyPad(:3912)→SetFlag(MTE2_V)(:3913)→标量读(:3914-3919)→WaitFlag(:3920)。

### K56 多行 X span 一发 DMA + strided Cast 展开
- span 行距 ceil32(2k)=2*Align16(k) 字节，恰是 strided Cast 读的步距；队列容量按最坏 span 31/k+2 行预算防溢入相邻队列（(10,33) race）（24 号 §三.5/§三.6，swi_glu.cpp:3002-3006、3377-3404）。

## R5 触发器新增

| 看到这个现象 | 立刻想到 | 出处 |
|---|---|---|
| batch 尾只剩 1 个输出 | SetValue 单发直填 + S_V 握手，别让单输出付 batch 编排的钱 | swi_glu.cpp:2487-2491 |
| k>64 想批化点积 | x 广播 Mul + 64 分块 WholeReduceSum + 块间 Add；门槛 col 16 对齐 + 同行，不满足整体回落逐输出 | swi_glu.cpp:2795-2854 |
| 核内多队列相邻、DMA 容量贴边 | 队列容量按最坏 span 预算（31/k+2 行），否则溢出撞进相邻队列槽 | swi_glu.cpp:3002-3006 |
| 想"缓存一下省重载" | 多行 span 首行必不同 ⇒ 缓存条件反着写（span>1 强制重载）反而又快又对 | swi_glu.cpp:3384-3388 |
| V 写完的数要标量读 / 标量写完向量读 | 成对 V_S / S_V 握手；但 V 管道内部 RAW 链不挂 barrier（按序发射消费） | swi_glu.cpp:2745-2749、2877-2881（c119） |
| 想给闲核省事 | 先判 blockIdx>=usedCoreNum 早退，再建 TPipe；tiling 按 leanSlot 每 block 512B 直读 | swi_glu.cpp:7399-7408 |
| 形状只剩 1-2 块 | 框架开销与形状成反比 ⇒ TPipe/队列全拆，裸 LocalTensor + 手挂事件 | swi_glu.cpp:3902-3942 |

## R11 分诊表新增

| 你观察到的 | 先敲这条 | 判读 → 动作 |
|---|---|---|
| 小输出 case scalar 管道被 tiling 拷贝占满 | `grep -n "tiling_ = tiling" <kernel>` | 整包拷 ⇒ 改逐字段 + host 侧 leanSlot 直读（`R2`，:2983-2990、:7399-7402） |
| fp16 输出 inf/NaN 与参考不一致 | `grep -n "65520\|CAST_ROUND\|CAST_NONE" <kernel>` | 单输出路仍有显式修复（:2754-2763）；批量路靠 CAST_NONE=RINT，别用 CAST_ROUND 对 numpy |
| batch bias 路莫名慢/有握手开销 | `grep -n "PrefetchBatchBias\|batchBiasQueue_" <kernel>` | 查是否仍走 scalar 拷贝 + V→S 握手 ⇒ 换 DMA+Cast 免握手路（`R4-K48`，:2497-2512） |
| d=1 小总量核利用差 | `grep -n "vecChunkElements\|CHUNK" <kernel>` | 运行时 chunk 档（:3767-3768）；大总量要 512 单块化（comb102，:3862-3864） |
| 窄 N（<16）形状变慢 | `grep -n "DirectTiny\|n >= 3U" <kernel>` | n=2 直通实测回归 ⇒ 门开 3≤n<16（c123，:3056-3065） |
| Cast 后 stage 复用报数据竞争/变慢 | `grep -n "PIPE_ALL\|PipeBarrier<PIPE_V>" <kernel>` | PIPE_ALL 兜底 ⇒ 收窄 PIPE_V（TQue 自带反向事件）（c106/c107，:3560-3564） |
| 变更日志说 A 代码是 B | 日志只写到某版本号 | 逐条对照（24 号 §四核对表）：v122 修复删除说法与 RoundToHalf 现存冲突、113d ≤256 与 CHUNK=512 脱节 |
