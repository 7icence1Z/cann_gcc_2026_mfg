# sync_50（lcm 族 · 子代理 k50）

## R2 死亡名单新增

- Tangefly/04-Lcm/Backup op_kernel/lcm.cpp:687-715——广播 4 分支 `// op.Process();` 全注释，只 Init 不执行，广播路径整段空转（引用"备份版"前必须 diff 分派分支）
- 双点博物馆真好玩 op_kernel/lcm.cpp:163-290——KernelLCMBcast 整类从未实例化（分派只走 LCM/LCMint64/LCMBcast64）；:645-816 Process() 与 :517 process() 双版本并存只调后者
- 彳亍口巴 op_kernel/lcm.cpp:228——pre[65] 约数位掩码表定义后全文件零引用（与 HustAga:5 完全同表，队间流传抄了没用）
- meaningful op_kernel/lcm.cpp:374——LCMKernalScalar::Process 引用未声明变量 c/d（作用域仅 a/b），疑编译死路；:353-354 与 :358-359 shift 计算重复两遍后者覆盖前者
- 银银是小猫 op_kernel/lcm.cpp:109——非 int32 分支读 inputGm/otherGm（GM）而非已搬进 UB 的 x1Local/x2Local，UB 白搬一遍；:166-175 tmpBufferInput/Other InitBuffer 后零使用；:372-485 约 110 行注释掉的 Stein 调优残骸
- RIP host lcm.cpp:70——`length+=((64-alignment)&(alignment-1));` 对一切 2 的幂 alignment 恒等于 0，是被注释掉的 while 对齐循环的无效替身
- -1us op_kernel/lcm.cpp:29-33——TILING_KEY 2 分支整体注释空壳（host 侧 key2 生成也已注释才避免落入）
- 榴莲真好吃 lcm_broadcast_spec.h:377-379——`DataCopyPad(outGm...)` 连写两遍重复输出
- ikuyo Lcm_SP op_kernel/lcm.cpp:306-317——尾 tile 搬运长度仍用 tileLength 而非 calcLength，越界读写
- RIP/Tangefly 主版 host——OpDef 只 SetInferShape 未 SetInferDataType（RIP host:119、Tangefly host:547）

## R4 案例库新增（K257-K264）

- K257【pre[65] 约数位掩码表 O(1) gcd】pre[n] 第 d-1 位=1 ⟺ d|n，`gcd=64-clz(pre[a]&pre[b])`，a,b≤64 时 AND+CLZ 一步出解（HustAga lcm.cpp:5,65-67；meaningful:7；RIP:4）——标量 Stein 循环的免费短路分支
- K258【标量 Stein 磨到 float 精确带 + 向量 Fmod 收尾】标量段 `if(a<1<<24) break`（-1us spec3.h:215/ikuyo:618 用 2^23/RIP:608）把大数磨小后进向量域 20~32 轮并行欧几里得——float 仅 24 位精确，>2^24 直接 Cast 必失真（6 家独立收敛）
- K259【自适应欧几里得轮数】ReduceMax 探本 tile 量级 → `validDigits=(64-clz(max))*1.44+1`（log2×Fibonacci 增长率上界，OEIS A001333）（榴莲 lcm_int32.h:127-133）；互补方案：每轮 ReduceSum(a)==0 即 break，上限 30（Tangefly lcm.cpp:423-429）——固定轮数 <32 在 Fibonacci 互质对上必翻车（-1us 14 轮/彳亍口巴 10 轮/银银 10 轮全是赌评测数据温和）
- K260【公共 2 幂剥离防溢出收尾】`shift=ctz(a|b); (a>>shift)/gcd*b`——先拿掉 2^k 再除 gcd，乘法侧不易溢（-1us spec3.h:320-328、Neptune8:306-311、RIP:146-148、双点:481-494）；int32 域内先乘后除必溢，int64 中转才行（HustAga:104）
- K261【向量算+标量逐点复核双保险】int64 压 int32 进向量域算完后标量重算，`if(res_!=res)` 才回写差异点（Tangefly lcm.cpp:1231-1263）——把修正代价压到"只在出错时写"，任何向量近似+标量兜底场景通用
- K262【广播维标量化+分组共享】广播维不 DataCopy，标量 GetValue+Duplicate 进 UB（Tangefly:1156-1167）；N 核共享一份 other（银银 kernel:163 `blockIdx/4`、彳亍口巴 key3 `group/within` 二级寻址）——广播侧带宽压到 1/组核数
- K263【Gather 广播装载+向量化索引映射】mapIndex 用 Duplicate/Div/Cast FLOOR 全向量指令做坐标分解（榴莲 lcm_broadcast_sca.h:42-86）；源整块进 UB + 索引×4 + Gather 一次聚齐，配手工 V_MTE2/MTE2_V 事件对（榴莲 lcm_broadcast_spec.h:93-132）；配套 Mul_int64 拆 16 位半字乘法+Broadcast/Gather 拼 64 位（spec.h:198-275，注释"没有 scatter 就只能生成 index 用 gather"）
- K264【未收敛通道标量回退】向量欧几里得跑满 N 轮后按 mask bit 逐字节扫描，只对未收敛通道跑标量 gcd（RIP int16 lcm.cpp:380-391）；RIP 滚动计数器（:108-191）维护 i0/i1/i2/j0/j1/j2 免除法广播寻址亦同族可学——"向量为主、标量按 mask 补漏"比整体回退便宜一个量级

## R5 触发器新增（看到 X → 立刻想到 Y → 下次 AI 该怎么做）

- 看到向量欧几里得/任何固定轮数取模循环 → 立刻想到 int32 最坏需 ~47 轮（Fibonacci 增长率 1.44×log2）→ 下次 AI 先问轮数来源：无 ReduceMax 探量级或收敛检测者，直接标"赌评测数据"，改成 validDigits 自适应或每轮 ReduceSum 检测
- 看到 int32→float Cast 后做除法/Fmod → 立刻想到 float 仅 24 位精确，>2^24 失真 → 下次 AI 检查是否前置标量 Stein 磨小（1<<24/1<<23 带约束）或 ReduceMax 回退标量，两者缺一即标精度隐患
- 看到 `lcm = a*g*b` 或先乘后除 → 立刻想到 int32 域先乘必溢 → 下次 AI 统一改 `(a>>ctz(a|b))/gcd*b` 次序，并查 abs(INT_MIN) 边界是否显式特判（int8 不取 abs 或返回原值）
- 看到 Select(res, mask, a, res) 目标即源 → 立刻想到首循环读未初始化 UB → 硬件无害但别跨平台照抄，先 Duplicate 初始化或首轮特殊处理
- 看到广播实现 → 立刻想到 other 侧流量浪费 → 下次 AI 对表三招：广播维标量 GetValue+Duplicate（不搬数据）、N 核分组共享一份 other、Gather 一次聚齐；逐元素 per-dim 除法寻址一律视为待优化
- 看到"备份/Backup/旧版"目录被引用 → 立刻想到备份可能连主功能都没跑（Tangefly Backup 广播 4 分支 Process 全注释）→ 下次 AI 引用前 diff 分派分支确认分支可达
- 看到 host 里花哨的对齐表达式（`+=((64-a)&(a-1))` 类）→ 立刻想到可能恒等于 0 的无效替身 → 下次 AI 代入 2 的幂逐一验证，无效即删并恢复显式 while 对齐
- 看到 SetInferShape 而无 SetInferDataType → 立刻想到输出 dtype 推断断链 → 下次 AI 补齐 InferDataType 再谈别的（RIP/Tangefly 两家同犯）
- 看到生产提交含 ENABLE_PRINT/printf 洗不掉 → 立刻想到时间线污染与评测开销 → 提交前 grep printf/ENABLE_PRINT 全关
- 看到整类定义但 grep 无实例化、或 Process/process 双版本 → 立刻想到死类与调用错版本 → 删死类、确认实际调用的入口行号再写结论

## R11 分诊表新增（症状 → 命令 → 判读→动作）

- 症状：lcm 小数值通过、大数值/互质对 WA → `grep -n "for (int i = 0; i < [0-9]*; i" op_kernel/*.h | grep -i "fmod\|div"` → 固定轮数 <32 即根因 → 改 ReduceMax 探量级算 validDigits 或每轮收敛检测
- 症状：数值 >2^24 时结果错 → `grep -n "Cast.*float" op_kernel/*.cpp` 查欧几里得前有无 Stein 磨小 → 无磨小/无回退即 float 精度截断 → 前置 `if(a<1<<24) break` 标量段或 ReduceMax 超带回退标量
- 症状：INT_MIN/边界值 WA → `grep -n "abs\|-a\|INT_MIN\|neg" op_kernel/*.cpp` → 有 `a<0?-a:a` 无特判即根因 → int8 免 abs，其余 dtype 显式 neg==INT_MIN 返回原值
- 症状：广播用例全 0/未写 → `grep -n "Process();" op_kernel/lcm.cpp` → 广播分支出现 `// op.Process();` 即空转（Backup 型缺陷）→ 换主版或补上调用
- 症状：溢出值错（仅大乘积）→ `grep -n "\* b\|\*b" op_kernel/*.cpp` 查乘除次序 → int32 域先乘后除即根因 → 改先除后乘+2 幂剥离
- 症状：怀疑死代码/死类 → `grep -rn "类名" op_kernel/ | grep -v "class\|//" ` → 除定义外零命中即死类 → 删除并核分派表实际入口
- 症状：对齐不生效 → 手算 `((64-a)&(a-1))` 对 a=1/2/4/8/16/64 → 全为 0 即无效表达式 → 换显式 while 取模对齐
- 症状：性能不动/时间线抖 → `grep -n "printf\|ENABLE_PRINT" op_host/*.cpp op_kernel/*.cpp` → 生产路径命中即根因 → 全关重测
