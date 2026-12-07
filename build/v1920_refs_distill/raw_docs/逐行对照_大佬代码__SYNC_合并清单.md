# R12 · 子代理案例增补（K17-K56，来源 sync_20~24 逐字合并，2026-11-17）

> **权威编号对照表（以各文件的 `### K` 定义为真值；文内行文引用可能是重编号前的旧值，以本表为准）：**
> - K17-K20 = sync_20（k20，whu pinv_stable 后段，4 条）
> - K21/K22 = 保留未用（撞号历史遗留）
> - K23-K27 = sync_22（k22，ceprei bulk/branch，5 条）
> - K28-K33 = sync_21（k21，beizhi impl1 三文件，6 条）
> - K41-K47 = sync_23（k23，qunzhongjia packed/pair，7 条）
> - K48-K56 = sync_24（k24，ceprei Vector/D1 族，9 条）
> 合计子代理新增案例 **31 条**；手册本体 72 条 ⇒ **全库 103 条**。
> R2/R5/R11 的增补在各 sync 文件同名小节内，逐字未改。

---


---

# [原文] sync_20.md

# sync_20 · k20（pinv_stable.h :206-2034）待合并条目

> 出处全部为 `whu_hyosungsink/code/pinv/op_kernel/pinv_stable.h` 行号。
> 注：本段注释无 µs/% 实测数据，R2 条目均为结构性证据（已在文档中声明）。

## R2 死亡名单新增

- 全列更新消元列矩阵——被证伪：主元列之前的列不再更新（:1028 `(p+1)/64*64` 起点；面板版 :1464-1465 `liveBegin/liveLimit` + `consumed` :1463），下三角工作纯浪费，零精度代价。
- 逐元素 SetValue 输出行结果——被证伪（对大 t.m）：AccurateSquare :647-651 每行 t.m 次 SetValue/GetValue 标量往返，同文件 :1228-1231 已示范 Gather 逆置换 + DataCopyPad 行输出；兜底路径叠加最慢输出是自我拖累。
- 失败路径直接 fallback 不回收——被证伪：RebudgetWaveScratch（:1564-1612）把 freedRows 连同 batchPrecision 区重切 12 slot，t.inverseTile 反而可能变大（:1573 `(12*initial+unused)/12` + :1575 整除校验）。

## R4 案例库新增（K17+）

- K17 方向性错误：跨核消元屏障"按角色"发放但漏了主元核。症状：主元交换后 tileHigh 偶发脏数据、随机错。根因：:1027 只对 `core != pivot%cores` 发 MTE2_V，主元核 :1006 的 DataCopy(MTE2→V) 之后 :1030 MulAddDst 直接读同一块，仅靠 :1024 PipeBarrier 隐式兜底。证据：:1004-1007 与 :1027 对照。修法：主元核同样发 MTE2_V，或证明 DataCopy 结果只经 V 管道消费。
- K18 方向性错误：两级归约掩码 0x5555 当无限扩展用。症状：t.cols>512 时选出的主元错/索引越界，无报错。根因：summaryMask 只有 8 个字节对（:1100/:1338），`(1<<(2*summaries))-1` 超位静默截断。证据：:1100 掩码定义。修法：ta­tiling 加 `summaries<=8` 约束，或超限时降级标量 else 分支（:1144-148 已有现成兜底）。
- K19 方向性错误：prepared 路径输出照常除 power。症状：精化结果整体偏差 power 倍。根因：prepared 时 result 存缩放域值，输出因子是三元 `valid ? 1.0f/power : 1.0f`（:1224/:1508/:1724），照抄"还原缩放"公式会二次缩放。证据：:1237 kPrepared 缓存的 power 语义。修法：精化域内统一，出口一次性还原。
- K20 方向性错误：模板函数内定义局部 `constexpr stride` 遮蔽成员。症状：同名字段两套语义，PAD 档位错一档 UB 越界。根因：:833 `constexpr uint32_t stride = 2*PAD+8` 遮蔽类成员 stride。证据：QuickLocalInverseLogicalGeometry 全函数。修法：局部量改名（padStride），或 static_assert(PAD 档位 ∈ {40,48,56,64})。

## R5 触发器新增

- 看到"每列找 max + 跨核交换"→ 想到：列 Gather + WholeReduceMax 位掩码一次归约；组内多 chunk 用两级归约，第二级掩码 0x5555 字节对，idx 解码 `/2`（:1130-1137）。
- 看到"病态但接近可用"的矩阵 → 想到：prepared 二档状态机——三标量 (total,inverseTotal,power) 存 GM kPrepared（:1237），kGroupFlags 编码 1/2/0（:1239），下一 kernel 读回直接精化（:1760-1766）。
- 看到"失败路径释放了 UB"→ 想到：Rebudget 式重切——candidate=(12*initial+unused)/12，while 校验整除（:1573-1575）。
- 看到"候选行要带元数据跨核传"→ 想到：8 float 包头打包进行本身一次 Store（:936-937），下游 Copy 一次收齐（:993-994），省 meta 往返+同步。
- 看到"逐行/逐元素 SetValue 输出"→ 想到：Gather 逆置换（:1501-1502）+ DataCopyPad 行输出（:1230）。
- 看到"旋转/Jacobi 每轮全量重算范数"→ 想到：changed < ratio*cols*(cols-1) 才开 cached 增量（:1850/:2006），cached 模式 a=d 存 s 槽增量更新（:1829/:1837-1841）。

## R11 分诊表新增

- 主元交换后偶发脏数据 → grep `MTE2_V` 于 pinv_stable.h → 查 :1027 是否覆盖主元核路径（:1006 DataCopy 后无屏障）。
- 大列数（>512）选主元错 → grep `0x5555`（:1100/:1338）→ 算 summaries=(cols+63)/64 是否 >8。
- 精化后结果整体差一个固定倍数 → grep `1.0f / power` → 查三元 `valid ? 1.0f/power : 1.0f`（:1224/:1508/:1724）走的是哪个分支。
- UB 越界且列数在模板分档边界（40/48/56/64）→ grep `2 \* PAD \+ 8`（:833）→ 确认局部 constexpr stride 是否遮蔽成员、档位路由（:908-914）。
- 分组求解后部分 batch 未处理 → grep `kGroupFlags`（:1054/:1239）→ 读回位图 `>1.5 → bit(peer+4), >0.5 → bit(peer)`（:1246-1247）核对 accepted 位是否拼对（valid=低 4 位，prepared=高 4 位）。


---

# [原文] sync_22.md

# sync_22 · 手册增补（来源：22 号文档，ceprei swi_glu.cpp 533–884）

> 编号说明（撞号裁决后终版，2026-11-17）：**K17–K20 = k20**（sync_20.md）、**K23–K27 = k22**
> （本文件）、**K28–K33 = k21**（sync_21.md，裁决记录见 sync_21.md 头注）。k22 起点 K23 无碰撞。
> 依据：`逐行对照_大佬代码/22_ceprei_bulk与branch逐行.md`（ceprei_Tnx swi_glu.cpp）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| W 每 tile 重搬（连续 tile 共享同一列块时） | **浪费 ~2/3 的 bulk 路径 MTE2 流量**；16Kx256 profile mte2 从 32.4us 降到 16.8us | ceprei swi_glu.cpp:546-550（v-wp 注释） |
| 把 BulkPrefetch 返回 false 当"错误"去回退重算 | **它是资格闸不是错误**（mTake>128/k>512 超限即 false，调用方直接放弃本 tile）——当错误处理会写出多余的回退路径 | ceprei swi_glu.cpp:570-572、620-622 |
| 两分支共用 A2 槽时无条件复用 | **仅 units==1 可复用**（`branch==1 && u==0 && units==1` 三重条件缺一不可）；units>1 时 branch 0 的 A2 会被覆盖 ⇒ WA | ceprei swi_glu.cpp:828-836 |

## R4 案例库新增

### K23 W 搬运频率按"复用范围"分级（每 half / 每列块 / 每任务）
- 连续 tile 共享列块 ⇒ W 常驻 L1 按列块重搬，A 才双缓冲；同一 profile mte2 32.4us→16.8us（22 号 §二.1，swi_glu.cpp:546-554、757-783）。

### K24 跨 K-half 的 L0 ping-pong 必须用全局 unit 计数器
- `l0slot = gsub & 1U`（gsub 跨 half 累加），写成 `u & 1` 会在半边界同槽挤两次装载 ⇒ 气泡（22 号 §二.3，swi_glu.cpp:659）。

### K25 一个 MTE2 flag 可护同管道上的多条 DataCopy
- BulkPrefetch 连发 A/W1/W2 三条 MTE2，调用方一个 `SetFlag<MTE2_MTE1>(set&1)` 即护全部——MTE2 按序完成（22 号 §二.4，swi_glu.cpp:586-594、623）。

### K26 branch 1 单 K unit 复用 branch 0 已填的 A2 槽
- 安全性来自"两发 Mmad 在同一 M 管道按序执行"；省一次 L1→L0（22 号 §三.5，swi_glu.cpp:828-836）。

### K27 同一个 m 有两个口径：Mmad 用对齐值、Fixpipe 用真实值
- `mp.m=mTotalAl`（fractal 补齐）vs `fp.mSize=mUse`（GM 行真实宽）；取错一个就是越界或脏数据（22 号 §三.6，swi_glu.cpp:695/719）。

## R5 触发器新增

| 看到这个现象 | 立刻想到 | 出处 |
|---|---|---|
| 大 M 小 K 上 Cube 仍慢，MTE2 占比高 | W 是否每 tile 重搬 ⇒ 改"W 常驻、按列块重搬"（参照 32.4→16.8us） | 22 号 §二.1 |
| K 拆半/分段后段与段交界处卡顿 | L0 ping-pong 槽号是否按"每段重置"写 ⇒ 改全局累加计数器 | 22 号 §二.3 |
| 一条 MTE2 流上连发多张面板 | 不必逐条挂旗 ⇒ 一个 SetFlag 护全部（同管道按序完成） | 22 号 §二.4 |
| 双分支/双输出只有一份 A | units==1 时第二分支直接复用 A2，不再装载（依据 M 管道串行性） | 22 号 §三.5 |
| Fixpipe 前写 M_FIX 的 SetFlag/WaitFlag 对 | 换 `fp.unitFlag=3` 硬件消费（catlass copyL0CToGm pattern, case 29/56） | 22 号 §二.9（swi_glu.cpp:866-868） |
| 想给实验引擎加 host 开关 | `tiling.reserved` 取一个 bit 即可，不必新增 tiling key | 22 号 §三.8（swi_glu.cpp:83） |

## R11 分诊表新增

| 你观察到的 | 先敲这条 | 判读 → 动作 |
|---|---|---|
| 大 M k≤256 case 上 bulk 引擎仍慢 | `grep -n "kBulkW1Wp\|BulkPrefetchWWp" <kernel>` | W 每 tile 重搬 ⇒ 上 W 常驻按列块版（`R4-K23`） |
| K 分段接力的引擎在段边界有气泡 | `grep -n "l0slot\|& 1U" <kernel>` | 槽号按段重置 ⇒ 改全局计数器跨段累加（`R4-K24`） |
| Mmad 正常、写 GM 越界/尾部脏数据 | `grep -n "mSize\|mp.m = " <kernel>` | 对齐值/真实值口径混用 ⇒ Mmad 用对齐、Fixpipe 用真实（`R4-K27`） |


---

# [原文] sync_21.md

# sync_21 · beizhi impl1 三文件手册增补（k21 产出，2026-11-17）

> 出处：`21_beizhi_impl1逐行.md`；源文件 pinv_tiny.h / pinv_jacobi_impl1.h / pinv_inverse199_impl1.h（beizhi/code/pinv/op_kernel/）。
> K 编号说明（2026-11-17 撞号裁决）：本文件初稿曾占 K17-K22（当时 sync_20 未落盘）；后 sync_20.md 落盘实占 **K17-K20**、sync_22.md 实占 **K23-K27**，本文件 6 案全部重编号为 **K28-K33**。最终占用：K17-K20=k20，K23-K27=k22，K28-K33=k21。
> R2/R4/R5/R11 的 playbook 本体未直接修改，本文件为增补清单。

## R2 死亡名单新增

- 「主元搜索必须先把活跃行 compact 再 reduce」不必要——WholeReduceMax 直接吃 64bit mask，位图摘除一行即可（tiny:160-161, 185）。
- 「fp32 向量点积精度不够就得换数据类型/上硬件 fp64」不必要——Dekker split(4097=2¹²+1) + 乘法余量 4 项回收 + 向量 TwoSum 归约，全 fp32 指令堆出 fp64 级精度（jacobi:195-227）。
- 「消除主元列要按行循环做 AXPY」不必要——一条 MulAddDst 带 repeat/stride 完成整块 rank-1 更新，64 列上限拆 4 象限（tiny:193；inverse199:29-32, 238-241）。
- 「标量域没有 Sqrt 就没法算单个平方根」不必要——单元素走 S_V→向量 Sqrt→V_S 借向量管道（jacobi:36-43）。
- 「Jacobi 旋转的 tan 公式照 Golub-Van Loan 直写就行」会溢出——|tau|>1e8 必须分岔 tt=0.5/tau，否则 1+tau² 溢 fp32（jacobi:104-109）。
- 「块消元迭代内的 Brcb scratch 复用要靠加屏障保序」不必加——多槽轮转（16/8/2 槽）+ 奇偶双缓冲即可，WAW 由空间换（tiny:190；inverse199:181-182, 224）。
- 「mask reduce 的 max 结果还要再扫一遍找下标」不必要——GetReduceMaxMinCount 的 indexBits 通道捎带下标，union 位重解释还原（tiny:165-174）。

## R4 案例库新增（K28 起）

- **K28** 非整 8 尾块输出压缩：预置 pattern 位图（~0ULL>>(64-N)）+ GatherMask 一步剔掉 padding 列，零 GM 往返（tiny:283-286, 332-337）。
- **K29** 动态范围失控的 2^k 预缩放：从范数浮点位图抠指数折半重组 2^(−exp/2)，精确无舍入；N≤16 时改用 2^±24 界限拦截（tiny:232-242, 228-230）。
- **K30** fp32 堆 fp64 点积：Dekker split + TwoProd 余量回收 + 向量 TwoSum 对半归约 + volatile 标量尾，约 40 条向量指令/次（jacobi:183-228；volatile 防 fast2sum 被折叠 :174）。
- **K31** 循环内 Brcb scratch 多槽轮转：((j+9)&15)·8 / (c0&7)·80 / 奇偶双缓冲，UB 换掉跨迭代 WAW 屏障（tiny:190；inverse199:181-182, 224）。
- **K32** 软流水藏 Gather：Gather 下一主元行插在 q0/q1 与 q2/q3 两次 MulAddDst 之间，延迟被消化（inverse199:152-160）。
- **K33** GM exchange 奇偶槽面板分发：owner 发布面板到 exchange[slot]，slot 按面板序号奇偶，Sync 次数从每列降到每面板（inverse199:267, 194, 257, 270）。

## R5 触发器新增

- 看到 N%8≠0（如 199）且要按行输出 ⇒ 查 K28（GatherMask+pattern 压缩，tiny:332-337）。
- 看到消元/归约的数值动态范围跨 2^±24 或测试点大小端结果都坏 ⇒ 查 K29（指数预缩放，tiny:232-242）。
- 看到精度卡在 1e-3~1e-6 且瓶颈在点积/累加 ⇒ 查 K30（补偿点积，jacobi:183-228）；注意我的 v189 refine 是 M 饥饿 GEMM，精度侧尚无补偿累加。
- 看到循环里 Brcb/Broadcast→MulAddDst 依赖链每轮都要 PIPE_V ⇒ 查 K31（槽位轮转）与 K32（软流水插 Gather）。
- 看到多核协作的分块结果要互相消费 ⇒ 查 K33（奇偶槽双缓冲 + 每面板一次 Sync）。
- 看到主元搜索代码在"reduce 后逐元素比对找下标" ⇒ 换 indexBits 通道（tiny:165-174）。
- 想给小矩阵快路径做入口隔离 ⇒ noinline + aligned(128) 函数包装（tiny:429-436）。

## R11 分诊表新增

- 症状：消元结果随矩阵尺度整体偏差（大小矩阵一好一坏）→ 特征：阈值/判据是绝对量 → 处置：改相对量判据（收敛 |ab|≤2e-7·√(aa·bb) jacobi:102；验收 max(atol,‖A‖·rtol)·‖A⁻‖<5 tiny:98-99）。
- 症状：大 N 消元中 NaN/Inf 扩散 → 特征：退化列 tau=0/0 → 处置：补 aa/bb≤0 与 aa+bb<tiny 的退化跳过分支（jacobi:100-101），tan 加 1e8 溢出闸（:104-109）。
- 症状：多核列分块的验收结果与单核不一致 → 特征：各核各判局部范数 → 处置：列块范数加总后统一判（‖·‖²_F 跨块可加，tiny:409-421）。
- 症状：小矩阵批处理慢 → 特征：GM 往返/逐元素主元 → 处置：全 UB 驻留单次算完（tiny:61-103）+ 位图主元搜索（tiny:160-161）。
- 症状：搬 beizhi 代码后性能反而差 → 特征：它的 Pair 内 ~8 次 PIPE_ALL/旋转（jacobi:84-93, 118, 132），屏障账本百 μs 级 → 处置：先按 R2 把 Fence 窄化成管道专属屏障再谈收益。


---

# [原文] sync_23.md

# sync_23 · 手册增补（来源：23 号文档，qunzhongjia packed_multi_block / pair_cube_common / packed_sub_block 后段）

> 编号说明：编号终裁（team-lead）：k20→K17-20、k21→K21-26、k22→K27-31，**k23 从 K41 起顺延（K41-K47）**。
> 依据：`逐行对照_大佬代码/23_qunzhongjia_剩余packed与pair逐行.md`。
> 本段源文件注释无 µs/% 实测数据，引用数字均为结构常量（repeat 数/字节数/偏移）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| 标量循环逐项建 gather/重排表 | 被证伪：规则段 10 条向量 Adds + mask 打包（0x1FFF→0x1FFF1FFF→0x1FFF1FFF1FFF1FFF）造完整表；不规则段相邻两偏移打包进一个 uint64，一次 SetValue 写两表项 | sub_block:374-385（mask 梯）、:400-405（`((c4+2)<<32)\|c4`） |
| 输出 padding 逐元素搬运/逐元素压缩 | 被证伪：输出侧 Gather 一次挑出活元素（key=12033/12801/13057），counter 模式 vreducev2 连索引表都省掉 | sub_block:256、:307-308、:311-315（注释原文"removes the output index table entirely"） |
| 等数据期间空等（WaitFlag 前空闲） | 被证伪：等待窗口塞累加器清零 + 常量预置（三处独立证据，同手法跨文件复用） | multi_block:32-33（:34 才 WaitFlag）、:165；sub_block:195-196、:365-366 |
| 逐 tensor 单独 Cast | 被证伪：W/x/bias 打包区一条 Cast 49 repeat 扫完（srcRepStride=4 吃 half 密度）；次优也是两刀 20U 中间夹计算 | multi_block:39（49U）、:82+ :91-94（20U×2 夹 WaitFlag/Gather） |

## R4 案例库新增

### K41 Gather 是三用途引擎：输入重排 / 广播重排 / 输出压缩
- 同一张偏移表分段服务：`[0,1280)` 排 W、`[1280,)` 排 x、`[1824,)` 取 bias；sub_block 用 `[448]` 段做输出压缩（23 号 §一.2/一.4，multi_block:35-37、:55-56；sub_block:197-199、:256）。

### K42 gather 偏移表有两种来源，按 key 选
- host 预计算写进 tiling 结构体（`tiling + offsetof(SwiGluTilingData, gatherOffsetsB/A)`，kernel 一次 DataCopy 搬表），或片上向量 Adds 现造（见 R2 第 1 条、K42）。前者适合表大且规则，后者省 host 协议耦合（23 号 §一.3，multi_block:224-225、sub_block:234-235、:245）。

### K43 等待窗口填充：WaitFlag 前必塞活
- 清累加器 / 预置 ones / 造偏移表，全部排在 WaitFlag(MTE2_V) 之前；S_V（标量→向量）事件也要认真发（23 号 §二.3/§三.9，multi_block:32-34；sub_block:365、:371）。

### K44 MTE2_V 按"数据到达序"拆 EVENT_ID0/1/2/3
- ID0=W+x、ID1=bias、ID2=W2 第二波、ID3=提前发起的 W1；每路到齐即放行对应计算，不并大旗（23 号 §二.4，multi_block:34、:54、:91、:156-159；sub_block:246、:249）。

### K45 门控 5 连有两种等价形态，按 key 人工择一
- 3-Mul：`Div(ones/sig)` 保 g；2-Mul：`Div(g/sig)` 消耗 g 省一条 Mul。成对出现在 multi_block(:60-65 vs :112-116) 与 sub_block(:211-213 vs :430-434)——选择依据是后续是否还要 g（23 号 §一.2、§四.2）。

### K46 cube 双缓冲槽号与事件号 = I%2 的 constexpr 旋转；B 预取插进 Mmad 缝
- `firstOff/secondOff = (I%2==1)?...:...`（:192-194）、`slot = I%2?ID1:ID0`（:225）、`cSlot = DoubleC?slot:ID0`（:226，无双缓冲时事件同步降级）；两条 Mmad 之间调 B 装载（:206、:274）（23 号 §二.7/二.8、§三.6）。

### K47 首拍豁免等待是流水灌满的关键（阈值按深度定）
- `if constexpr (I>0)` 才等 FIX_M（:200-202）、`I<2` 提前放 L0A（:228-230）、`I==0` 追等 ID2（:231-233）、`I>=2` 才等 FIX_M（:234-236）——与 pipelined_cube 的 `I>=4` 同思想，阈值=缓冲深度（23 号 §三.6）。

## R5 触发器新增

| 看到这个现象 | 立刻想到 | 出处 |
|---|---|---|
| 输出行有 padding 要挤掉 | 输出侧 Gather 或 vreducev2 counter 模式，别逐元素搬 | 23 号 §一.4（sub_block:256/:314-315） |
| 需要查表重排/压缩/广播 | Gather 三用途 + 一张表分段复用 | 23 号 §三.1（K41） |
| 表从哪来？ | 大而规则→host 预计算进 tiling（offsetof）；小/片上可得→向量 Adds 现造 | 23 号 §一.3（K42） |
| 写 WaitFlag(MTE2_V) 时 | 前面塞清零/置 ones/建表，等待窗口不许空 | 23 号 §二.3（K43） |
| 多路 DMA 到达时间不同 | MTE2_V 按 ID0/1/2/3 拆旗，到一路放一路 | 23 号 §二.4（K44） |
| g 和 sigmoid 都要保留 | 用 `Div(ones,..)` 3-Mul 形态；只有一处用就 2-Mul 消耗 g | 23 号 §四.2（K45） |
| CO1/L0 双缓冲槽号运行期算 | 换 I%2 constexpr 旋转，事件号同步编译期定死 | 23 号 §二.7（K46） |

## R11 分诊表新增

| 你观察到的 | 先敲这条 | 判读 → 动作 |
|---|---|---|
| 换 d 后小 case 输出错/越界 | grep `2178\|338\|xcFlat\|wp\|xp` <kernel> | DMA 字节数+pad 是与 d 咬合的魔数（multi_block:228-232、sub_block:236-241）→ 按新 d 整套重推，无推导链保护 |
| 某 tiling key 下行为和另一 key 不一致 | grep 该函数名全部 `#if TILING_KEY_VAR` 变体 | 同名函数多份预处理变体，改了一份没同步其余（23 号 §四.1）→ 逐变体核对 |
| 2-Mul 门控分支后 g 值异常 | grep `Div<.*sig, g, sig` | Div(sig,g,sig) 已覆盖 g（multi_block:115、sub_block:433）→ 后续逻辑改用 3-Mul 形态或换源 |
| 核数少于预期时输出静默缺行 | grep `blk >= ` | 早退守卫只防核多不防核少（sub_block:170-172）→ 核对 host blockDim ≥ 行数 |
| 向量 key 下改 pair_cube_common 无效果 | grep `11265UL\|12033UL\|12801UL` 头部卫语句 | 整文件对 4 个向量 key 是空翻译单元（pair_cube_common:20-22）→ 去 packed/double_buffered 家族找 |


---

# [原文] sync_24.md

# sync_24 · 手册增补（来源：24 号文档，ceprei swi_glu.cpp 2426–3950）

> 编号：R4 案例库 K17-K20=k20、K21-K26=k21、K27-K31=k22、**K48-K54=k23（已落盘，见 sync_23.md/台账）**，
> 本文件从 **K55** 起顺延（K55-K47）。team-lead 下发的"K48 起"与 k23 已占号冲突，按先落盘者保留、顺延避撞处理，已同步报告 team-lead。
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

### K43 DirectTiny：一趟 staging + 手工伪造缓存不变量复用 stock 流水
- 一趟 queue 手递手搬 [b1|b2|W1|W2|x-span]（:3297-3309），Cast 全转后手填 cachedWeightStart_/cachedWCols_/cachedXBase_/xPreloaded_ 四成员，stock PackShortDots 无感知复用——不写第二套点积流水（:3341-3346）。

### K44 缓存命中判断用范围而非等号（预载方案的前提）
- `start ∈ [cachedWeightStart_, cachedWeightStart_+cachedWCols_)`（:3527-3529）配合 PrefetchFullWeights 整 N 预载（count≥n 必摸遍全部 W 列，:3105-3107）；Vector 老版只会判等号（:2707）。

### K45 D1Raw 无 TPipe：LocalTensor(TPosition, offset, size) 直构 + 三事件手挂
- blocks≤2 专用（:7446）：裸 UB 五块（:3902-3906），MTE2_V 旗夹标量读、V_MTE3 旗护写回、循环尾 PIPE_ALL 等两个 buffer 使用者（:3913-3942）。

### K46 GM 标量读藏进 DMA 飞行（v124）
- 先发 x DMA 再做 4 个 GM 标量读：deepPipe 版 DMA(:3784-3787)→LoadScalars(:3788)；D1Raw 版 DataCopyPad(:3912)→SetFlag(MTE2_V)(:3913)→标量读(:3914-3919)→WaitFlag(:3920)。

### K47 多行 X span 一发 DMA + strided Cast 展开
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
