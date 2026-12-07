# sync_72 — det 族 7 份对照注释（来源：72_det族7份对照注释.md；R4 编号硬分配 K433-K440）

## R2 死亡名单新增

- [R2-k73-1] workspace 按 SetBlockDim 报"刚好够"：NJPJI 实测按 2 核报 528KB 时 kernel 收到 nullptr、n>216 streaming 全返回 0，n=256 卡边界；框架实际启动核数可大于 blockDim，必须按框架最大核数 × 每核段 + 16MB 系统保留（NJPJI host:81-88）。
- [R2-k73-2] 多核标量写 GM 非 32B 对齐地址：NJPJI 真机 910B 实测"只有 m=0 会写成功"；多核输出必须每核 8 对齐区间攒 UB 一次 DataCopyPad，或像 hfnu 用精确 8 字节 MTE3 写入每核私有 16-float 槽 + DataCacheCleanAndInvalid<ENTIRE_DATA_CACHE>（NJPJI kernel:14、75-93；hfnu local.h:138-155）。
- [R2-k73-3] 倒数乘代替除法：hfnu v85 实测先算 -1/pivot 再乘分子，近奇异样本倒数先溢出 → 全 0；铁律 = 先 Muls(-1) 取负分子再 Div 直接除（hfnu packed.h:255-258、resident_det.h:177-178）。
- [R2-k73-4] 零主元直接返回 0 而无部分主元前置：免主元 LU 里零主元只说明该步不能免主元，不是奇异证明；zju_liantian 用 NegativePivotReciprocal 生成 NaN 传播、DetAbnormal 检测后同调用内 noinline 回落重算，不执行除零（zju_liantian:24-34、69-72、1653-1659）。
- [R2-k73-5] subnormal 对角元直接除：指数域为 0 的 pivot 使消元因子推向 inf；ruby0451 先整体乘 2^24（16777216.0f）归一再除，指数拆解函数补 e==-127 修正分支（ruby0451 det_resident.h:27-31、det_common.h:47-52）。
- [R2-k73-6] double-double 补偿项不加 volatile：NCEPU TwoSum/Dekker 分裂的中间量被编译器折叠后补偿精度归零；Pair 算术所有中间量 volatile（NCEPU linalg_det.cpp:436-457）。
- [R2-k73-7] 多核协议 singular 提前终止只走一次 SyncAll：lagging 核停在错误 barrier phase 死锁；hfnu 的 singular 分支与回落路径入口都补成双 SyncAll 对齐 phase（hfnu multicore.h:58-61、134）。
- [R2-k73-8] ReduceMax/WholeReduceMax 的 index 段位置混用：ORDER_VALUE_INDEX 下 value[0]/index[ReinterpretCast 后 [1]]，hfnu ReduceMax(true) 也是 [0]=max/[1]=index；抄错布局直接读错主元行号（ruby0451 det_resident.h:95-97、hfnu resident_det.h:207-211）。

## R4 案例库新增（编号硬分配 K433-K440）

- K433 位域指数拆解替代移位循环：`(u>>23)&255-127` 拆指数、`(u&0x807fffff)|(127<<23)` 拆 mantissa，乘积恒在 [1,2)；终值三分支 exponent>127→±inf、<-150→0、-126..-150 用 (e+151)<<23 再乘 2^-24 补偿。4/7 份独立收敛到同一写法，比 xju 的 128/149 次移位循环快一个量级（ruby0451 det_common.h:41-64、NCEPU:84-95、ecjtu m01.h:67-126）。
- K434 活动位图免交换符号：uint64 active 位图记存活行，选中主元摘位，置换奇偶 = 摘位前低位存活数的 popcount 奇偶，`DetParity1` 64→16 位折叠 + 0x6996 nibble 查表 4 条异或出结果——"row permutation is logical, not copied"，零搬运拿 sign(P)（ruby0451 det_resident.h:86-110、det_common.h:41,75）。
- K435 免主元快路径 + NaN 传播分级回落：量级门槛（magnitude 1e-20/1e20、pivot<1e-4·mag、risky<0.0625·mag）检出危险样本；异常分级——阶数>16 时溢出结果接受（只剩符号可比）、有限/零/NaN 才重算；PivotedFallback 同 kernel noinline 不换任务不重启（zju_liantian:66-72、188-199、1653-1659；NCEPU:188-199、329）。
- K436 2 的幂列均衡：列驻留前每列乘 2^-scale（位域取列最大指数，scale 夹 ±120）把因子指数域拉安全；精确 2 的幂不损 mantissa、det 值不变（NCEPU:511-521）。
- K437 三角矩阵捷径 + 多核协同验证：先 O(n²) 探测上/下三角命中即对角积返回；多核版低/高行配对均分（odd 中心行挂最后 slab 不加第三次 DMA）、每核 8 字节 MTE3 发布私有槽、block0 只归约 owners 个乘积而非 n 个对角元；捷径命中后不再加第二个 SyncAll（只会串行化成功路径）（hfnu small.h:37-66、local.h:264-318、multicore.h:119-135）。
- K438 Gather 抽列 + 带索引 ReduceMax 主元搜索：ArithProgression 造步进索引 → Gather 抽列 → Muls(-1)+Max 取绝对值 → 固定 512→8 二分归约，消元后顺手预扫下一列最大值缓存 nextBest/nextR0 省整列重扫（NJPJI:273-288、358-380；hfnu resident_det.h:200-211）。
- K439 2×2 block pivot 配对消元：两行两列一组用 delta=a00·a11-a10·a01，c00=-a11/delta… 一次更新两行，主元步数减半、同步摊薄；尾块 4×4 有 24 项展开 + Guard 版消相检测（result<1e-4·scale 判不可信）；`#pragma clang fp contract(on/off)` 逐函数手控防 FMA 融合破坏舍入一致性（zju_liantian:74-101、390-424；ruby0451 det_resident.h:126-149）。
- K440 bound singleton 模式裁系统调用：只用 UB 的单例 kernel 用 if constexpr 裁掉 SetSysWorkspaceForce/set_ffts_base_addr/icache_preload，ASCENDC_DUMP/oom/cpu_debug 宏开启时保留；(n,batch) 编进模板参数时 tiling 传输为零（ruby0451 入口:64-100、host:39-51）——仅限评测小集合，通用库会编译时间爆炸（反面：ecjtu 80+ 路由表手算魔数偏移，host:27-57）。

## R5 触发器新增（三段式）

- [R5-k73-1] 触发：想用"倒数乘"省一条除法（factors = col * (-1/pivot)） → 想到 hfnu v85 近奇异实测全 0、pinv 45 号同结论 → 下次一律 Muls(-1) 分子 + Div 直接除；除法只在因子构造处，热循环外。
- [R5-k73-2] 触发：多核 kernel 要在 GM 上发布标量/元数据 → 想到 NJPJI"只有 m=0 写成功"与 hfnu 同 cache line 踩踏注释 → 下次用每核私有 16-float 槽 + 精确 8 字节 MTE3 + DataCacheCleanAndInvalid，或 8 对齐区间攒批一次 DataCopyPad；动手前先算地址 32B 对齐。
- [R5-k73-3] 触发：host 算 workspace 想按 SetBlockDim 精确报够 → 想到 NJPJI 528KB nullptr / n=256 边界实测 → 下次公式 = 框架最大核数 × 每核段 + 16MB 系统保留，并在注释里记录实测症状。
- [R5-k73-4] 触发：累乘/连乘可能溢出想写移位循环归一 → 想到 4/7 份 det 用位域拆指数、乘积恒 [1,2) → 下次直接抄 DetMultiply1 三段式（拆指数、mantissa 相乘、终值三分支含 subnormal）。
- [R5-k73-5] 触发：主元搜索写标量 GetValue 循环 → 想到 Gather+ReduceMax 带索引一次归约、消元后还能预扫下一列缓存 → 下次列驻留布局配 ArithProgression+Gather+ORDER_VALUE_INDEX；先确认两种 Reduce API 的 index 段位置。
- [R5-k73-6] 触发：想省掉行交换（列驻留/免交换布局里） → 想到 ruby0451 位图奇偶 = 置换奇偶（K434） → 下次用 active 位图 + DetParity1(低位) ^ DetParity1(低块)，不搬任何数据拿 sign(P)。

## R11 分诊表新增（症状 → 定位 → 判读 → 动作）

- 症状"kernel 收到 workspace 空指针 / streaming 路径全返回 0" → 定位 NJPJI host:81-88 → 判读：workspace 按 blockDim 报不足，框架实际核数更大或系统保留区挤压 → 动作：按框架最大核数 × 每核段 + 16MB 重报。
- 症状"多核输出只有 0 号核数据落地 / 输出偶发缺块" → 定位 NJPJI kernel:14、75-93 → 判读：标量写 GM 非 32B 对齐地址不可靠 → 动作：改每核 8 对齐区间攒 UB 批量 DataCopyPad。
- 症状"近奇异样本 det/solve 结果全 0 或 inf" → 定位 hfnu packed.h:255-258（v85 事故） → 判读：倒数先溢出 → 动作：改先取负分子再 Div；仍异常则上 double-double（NCEPU Pair，volatile 必留）。
- 症状"免主元 LU 结果与部分主元版不一致 / 病态样本静默出错" → 定位 zju_liantian:69-72、92-98 → 判读：免主元误差放大或尾块消相 → 动作：接入 NaN 传播 + DetAbnormal 分级回落；4×4 尾块用 Guard 版（result<1e-4·scale）。
- 症状"多核 LU 在奇异样本上死锁" → 定位 hfnu multicore.h:58-61 → 判读：提前终止路径 SyncAll 次数与正常路径不一致，核停在错误 phase → 动作：所有分支（含 singular、fallback 入口）保持相同 SyncAll 次数与位置。
- 症状"subnormal 输入列消元因子变 inf" → 定位 ruby0451 det_resident.h:27-31 → 判读：指数域 0 的 pivot 直接除溢出 → 动作：先乘 2^24 归一；指数拆解函数补 e==-127 修正。
- 症状"主元行号随机错 / Reduce 后 index 读出垃圾" → 定位 ruby0451:95-97 vs hfnu resident_det.h:207-211 → 判读：两种 Reduce API 的 value/index 布局不同混用 → 动作：按所用 API 核对 [0]/[1] 段位，ReinterpretCast 后读。
