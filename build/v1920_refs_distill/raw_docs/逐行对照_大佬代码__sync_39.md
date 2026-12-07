# sync_39 · 手册增补（来源：39 号文档，qunzhongjia swiglu 剩余 dispatch 与变体全家桶）

> 编号说明：R4 编号硬分配 **K169-K176**（team-lead 指定）。
> 依据：`逐行对照_大佬代码/39_qunzhongjia_剩余dispatch与变体.md`。
> 本段源文件无 µs/% 实测数据，引用数字均为结构常量（行数/字节数/flag 号）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| 按文件名猜"_1/_2 是副本" | 被证伪：44 文件 md5 全不同，diff 差异 419-666 行≈全文——`_impl_1/_2` 是互斥 TILING_KEY_VAR 编译分支（每 key 只编译一个），删任一即断链；多分支复制式演化反而会漏初始化（sub_block_gemv4.h:93 vs :157-171，7cc 分支缺 Duplicate(ones)） | 39 号 §1.0 对照表；pipelined_cube_swi_glu.h:20-28（同名类两套签名） |
| 运行时 if 分派可涵盖所有路径差异 | 被证伪（对我方）：52 PATH→12 Route 全 `if constexpr`（dispatch_impl_1:410-434），且 tiling_key_swi_glu.h:24-34 用 ASCENDC_TPL_SEL 把未命中 key 的 PATH 从编译单元剔除——不选的代码不进二进制 | dispatch_impl_1:157-175、:410-434 |
| 等待窗口只能空等 | 再证（新增 3 处独立证据）：Duplicate 清零/参数预载排在 WaitFlag 之前成惯例 | aligned_row_gemv32.h:56-57；scalar_feature:39-42（MTE2_S 前 4×Pad）；packed_multi impl_2:35-37 |
| sigmoid 必须先算完再乘回 | 被证伪：`Div(sig, g, 1+exp(-g))` 一步出 g·sigmoid，省一次 Mul（注意：与 12033 的 `Div(ones,...)`+双 Mul 是按数据特性分选，不是等价改写） | projection_stream_case3.h:122-125 vs pipelined impl_2:216-221 |
| 尾轮同步照发 | 被证伪：`I+OutSlots<Iterations` 才 SetFlag 回旗——尾轮省一对 Set/Wait，三处复用 | common_1:58-60（MTE3_V）、:88-90（V_MTE2）、common_2:192-194（Consumed） |

## R4 案例库新增

### K169 编译期分派树 + key 裁剪枚举
- 52 PATH 用 `if constexpr` 二叉树分 12 Route（dispatch_impl_1:410-434），`ASCENDC_TPL_SEL` 按 key 保留 11 个或全部 52 个 PATH 值（tiling_key_swi_glu.h:24-34）——host/kernel 两端枚举同一份声明，漏一个 key 直接编译失败兜底。

### K170 同名类按 key 换签名
- 同一头文件里两个 `class PipelinedCubeSwiGlu` 参数个数不同（11265 多 TailIterations/FullCores），互斥 `#if` 各自编译（pipelined_cube_swi_glu.h:20-28；double_buffered_pair_cube.h:20-34 三选一）——模板签名本身编码 shape 特性，成员函数表也随之增减（pipelined.h:53-111）。

### K171 4 槽双工 crosscore 协议
- Ready 用 flag 0x6/0x7/0xB/0xE（PIPE_FIX）、Consumed 用 0x8/0x9/0xC/0xF（PIPE_MTE3）（cube_slot_sync.h:30-80）；SlimDirect 主循环 slot=local%4、AIC 收尾补等 Min(local,4)（slim_direct_cube.h:67-92）——4 槽流水 + 不丢尾。注意 flag 号只在编译单元内唯一（0xC 在 common_2:138 与 :310 两套并存）。

### K172 gather 表内嵌 tiling 一次下发
- `alignas(32) uint32_t gatherOffsetsB[2000]` 直接做 tiling 结构体成员（swi_glu_tiling.h:38-43），kernel 用 `tiling + offsetof(SwiGluTilingData, gatherOffsetsB)` 取表（packed impl_2:99-100）；片上 Adds 链造表（:129-141）作为另一分支并存——表大且规则走 host，规则简单走片上。

### K173 Fixpipe/Mmad unitFlag 跨管线配对
- `mad.unitFlag=3`（double_buffered impl_2:156）与 `fix.unitFlag=3`（:331）必须成对，Mmad 链里还能交织下一轮 B2 LoadData（:163）——unitFlag 是跨管线单元协议，不是局部开关；另见 Fixpipe 前挂 crosscore 等待（common_2:336-339）。

### K174 g/u 双流错峰（workspace 中转）
- AIC 两段 Mmad 分别 Fixpipe 进 workspace，g 完成先发 flag 0x6（projection_stream_case3.h:80-81），AIV 等 0x6 后立刻算完整条 sigmoid 链，再等 0x7 取 u 做最后的 Mul（:113-131）——AIC 的第二段计算时间被 AIV 的向量计算完全覆盖。

### K175 等待窗口填充 + 无关运算垫缝
- WaitFlag 前必塞活（K43 扩展）：除累加器清零外，还有"Duplicate 排 WaitFlag 前"（aligned_row_gemv32.h:56-57）、"四参数 Pad 排 MTE2_S 前"（scalar_feature:39-42）、"标量 S_V fence 单独成对"（scalar_channel.h:61-62）。

### K176 极小 case 的代价分层谱系
- d=4 用 x 按 uint64 标量读+SetValue 复制+16 元素 MulAddDst（sub_block_gemv4.h:54-75）；d=1 用 GetValue/SetValue+SetVectorMask(0,1)+仅 block0 干活（scalar_channel.h:48-60, :92-94）；d 极小多列用每 block 一个输出元素（16 宽向量算 1 MAC，tiny_columns.h:83-85，利用率 1/16 反面）——**case 越小越要换"指令形态"而不是缩参数**。

## R5 触发器新增

- 看到 `#include` 一堆 `_impl_N.h` 且 md5 不同 → 先 diff 判定是否互斥编译分支（`#if TILING_KEY_VAR`），别当副本清理，也别当新算法重读两遍（39 号 §1.0）。
- 看到头文件里同名类声明两次 → 查互斥 `#if`：是按 key 换签名，不是重定义冲突（pipelined_cube_swi_glu.h:20-28）。
- 看到 `Div` 出现在 sigmoid 链 → 检查分母：`g/(1+exp(-g))` 直除形态可省一次 Mul，但 g 含负数时与 `ones/sig` 形态不可互换（projection:125 vs pipelined impl_2:219）。
- 看到裸 `vreducev2` 带非常规参数（5,1,0,0,0）→ 硬件 counter 模式有"只消费 N 项"坑，需手工 bitmap（packed impl_2:169-176）。
- 看到 `if constexpr (...) { }` 空体 → 分支演化残留，记录但不急于改（double_buffered impl_2:158-159、:213-214、:268-269）。
- 看到入口文件 `#define` 平台 API（GetUserWorkspace）或 kernel 属性宏（cce_kernel aligned/section）→ 记入"提交版 vs 调试版行为不同"清单，调 DUMP 宏会整体失效（swi_glu.cpp:71-93）。
- 看到 TM==48 或非均匀分段 → A2/CO1 偏移可能硬编码（32*D、80*D），不是 I*sizeof 公式（double_buffered impl_2:457/:479）。

## R11 分诊表新增

| 场景信号 | 走法 | 依据 |
|---|---|---|
| 大量小 shape，单文件超 4k 行且每分支结构雷同 | 拆 key→模板参编码（fixedD/Single/Resident 等做模板实参），dispatch 树 if constexpr，参考 K169/K170 | dispatch_impl_1:245, :261-262, :391-394 |
| AIC+AIV 双算、中量数据 | workspace 中转 + g/u 错峰双 flag（K174），不要单 flag 全局栅栏 | projection_stream_case3.h:80-131 |
| host 可预计算的大索引表 | gather 表内嵌 tiling 下发（K172）；表规则则片上 Adds 链现造 | swi_glu_tiling.h:38-43；packed impl_2:129-141 |
| 每 key 容量约束易踩 | 五级 static_assert（L0A/L0B/L0C/UB/对齐）编译期锁死，改动参数即报错 | pipelined_cube_swi_glu.h:152-174 |
| 尾轮同步冗余 | 回旗条件带 `I+N<Iterations` 编译期判断，尾轮免 Set/Wait（三处模板） | common_1:58-60、:88-90；common_2:192-194 |
