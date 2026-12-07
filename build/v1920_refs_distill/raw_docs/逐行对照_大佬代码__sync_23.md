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
