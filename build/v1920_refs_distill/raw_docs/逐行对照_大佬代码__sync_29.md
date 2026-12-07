# sync_29 · nju fire 模块化阅读增补（→ playbook R2/R4/R5/R11，只增补不改动原文件）

> 来源：29 号文档（nju fire 30 头文件逐行，实读 4,413 行）。

## R2 死亡名单新增

- R2-nju1：给 vnchwconv 的 VA 地址表塞非 32B 对齐偏移——条目只保 13 位、丢低 5 位（fire_tensor_common.h:24-25），低位静默丢失不报错；所有参与转置的缓冲必须 32B 对齐（fire_storage.h:41-42 有断言）。
- R2-nju2：VA 表当可写数据在相位 >0 复用/重建——FireAdvanceVA 是"原地平移"，只对 phase-0 只读表合法，资格由 VA_PHASE_ADDS/VA_GROUP38 断言锁死（fire_frame.h:153-155、fire_pair_address.h:147-148）；普通布局下手动平移会搬错平面。
- R2-nju3：在 half pair 存储上用 V_MTE3 方向的 Wait（fire_storage.h:105-106 的约定）——该存储输出事件是 MTE3_V（fire_pair_storage.h:148-155），方向相反，等错即死锁/漏等；两套事件约定并存，不可混用。
- R2-nju4：把 fire_small_common.h:35 激活内的 WaitFlag<MTE2_V>(1) 当笔误"修掉"——它是索引表 DMA 的独立事件（:101 注释"activation only requires the first fence"），恰好挡在第一次 Gather 前；删掉后 Gather 读旧表。
- R2-nju5：以为宏索引表全局只定义一次——fire_index_segments.h 被刻意反复 include + 反复 undef（:16 注释自曝；fire_indices.h:178-183、fire_small_indices.h:32-37），跨头引用这些宏必挂编译。

## R4 案例库新增（编号硬分配 K89-K96）

- K89：整型加法替代浮点取负——fp32 位型加 INT_MIN（fire_pair_driver.h:216-218）、fp16 位型加 -32768（fire_half_pairs.h:103-104、:221-222），一条 Adds 换一条 Muls；适用前提是输入本身符号位编码（A2F6Add 模式）。
- K90：地址表向量化平移——VA 表存 phase-0 一份，用 asc_add_scalar 给 int16 地址项加相位常数 ×4 次，5 相位共用一张表（fire_pair_address.h:62-73、fire_frame.h:395-416、fire_a2_rows.h:84-93），省 4/5 表存储与标量建表时间。
- K91：8 元素广播 Div——BinaryRepeatParams{1,0,1,8,0,8} 让 8 元素 ones 在 repeat 维度循环复用（fire_frame.h:356-357 ×48 次、fire_activation.h:37-38 ×78 次），ones 只建 8 元素（fire_frame.h:442），替代全长 ones 向量。
- K92：现造 tiling 替代读 tiling——几何编译期已知时栈上构造 FireFrameTilingData（fire_dispatch.h:44、:155、:202-208、:220），仅 1 路真读 host tiling（:239）；省 tiling 结构体读取与 host 依赖。
- K93：score 借住 ones 缓冲尾部——SCORE_IN_ONES 时 sigmoid 分母写 Ones()+64 起，score 相乘直接读该处（fire_frame.h:68-69、:78-80、:233-235），省一整个 STRIDE 平面 UB；布局记账换空间。
- K94：指针数值即状态——不存"当前槽号"成员，用 rf.GetPhyAddr()==RawFixedSlot(0) 比较选槽（fire_frame_phases.h:93-97），状态失同步一类 bug 被结构性消灭。
- K95：轮转起步对冲访存热点——pair=(iteration+cohort)&3、cohort=block&3（fire_pair_driver.h:255、fire_half_pairs.h:39），39 核分 4 组错开先做的 pair，4 对数据相距 2*N 不撞同一 cache line 邻域。
- K96：常量索引表链进 bin + 编译期 dtype 换算——alignas(256) __gm__ const 表三张（fire_indices.h:21-176，尺寸逐一 static_assert），fp16 时同一宏自动 v/2（:26-36），"per-launch 建表"归零、运行期 dtype 分支归零。

## R5 触发器新增

- R5-nju1：见到 `>>5 & 0x1fff` / vnchwconv / VA 表字样 → 先查 fire_tensor_common.h:20-82（13 位粒度、32B 对齐前提），再查 fire_storage.h:41-42 对齐断言。
- R5-nju2：见到 QUALIFIED_ 前缀模板参数 → 不是普通 bool，是资格锁；先读对应 static_assert 墙（fire_pair_driver.h:33-65、fire_frame.h:150-174、fire_a2_rows.h:38-57）再决定传值。
- R5-nju3：见到 using 别名形式的 kernel 名（KernelFirePair576 / KernelFireA2F5Pair 等）→ 顺着别名链追到 KernelFireFixedPair + MODE 枚举（fire_pair_driver.h:20-25），别按名字猜行为。
- R5-nju4：见到 #undef 收尾的表宏头 → 该头是"定义-展开-undef"一次性模板，二次使用靠重复 include（fire_index_segments.h:16），不要把宏当全局常量。
- R5-nju5：见到同类名三兄弟（KernelFireFrame / KernelFireFrameStock1112 / KernelFireA2Rows）→ 结构 80% 相同但资格断言与 barrier 编排不同（fire_a2_rows.h:202-216），修一处必查另两处。

## R11 分诊表新增

- R11-nju1：症状"转置后数据错位、无报错" → 分诊到 R2-nju1（13 位地址低位丢失/32B 对齐），核对所有参与 vnchwconv 的缓冲基址。
- R11-nju2：症状"相位 >0 的转置搬错平面" → 分诊到 R2-nju2（VA 表平移资格），核对 VA_GROUP28/38、VA_PHASE_ADDS 是否与实例资格匹配。
- R11-nju3：症状"half pair 路径挂起或提前放行" → 分诊到 R2-nju3（MTE3_V 与 V_MTE3 方向混用），核对该存储类的事件约定。
- R11-nju4：症状"小档 Gather 读到旧索引表" → 分诊到 R2-nju4（激活内 WaitFlag<MTE2_V>(1) 被误删），恢复双事件分离（fire_small_common.h:35、:101-110）。
- R11-nju5：症状"想抄 UB 布局但拿不准水位" → 不抄注释抄断言：fire_pair_storage.h:31-34（精确值 182752/182912/183136、红线 188416）、fire_a2_rows.h:146-153（VA_BASE 精确到字节），把数字变成 static_assert 再改。
- R11-nju6：症状"32 候选小档跨 prior 行读越界" → 分诊到 fire_small_common.h:347-350 wraps 逻辑（priorStart 归 0、priorCount=t.n）与 fire_generic.h:160-163/177-195 的 count 截断（pos += count 步进可变）。
