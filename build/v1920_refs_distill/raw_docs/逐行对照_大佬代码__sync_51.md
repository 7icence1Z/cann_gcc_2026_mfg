# sync_51 · bitwiseleftshift 族手册增补（k51c）

## R2 死亡名单新增

- 51-Tangefly-Backup：广播 key4-7 四分支 `op.Process()` 全部注释（kernel L1013/1020/1027/1034），Init 后直接返回，输出无人写。
- 51-Tangefly-主版：key 8 空分支 `{}`（kernel L2153-2155），int64 末维广播静默无输出；同型问题从 Backup 复活。
- 51-meaningful：host 设 key 4（L72-78）但 kernel 只实现 key1/2/3（L409-431），一般广播不出数；源码尾注释自认 Case1 WA/Case3 Run failed（kernel L433-439）。
- 51-银银是小猫：广播 int8/int16 只把 other 复制 8 份（L213-215/L223-225）却消费 16 份（L272/L284），后 8 行乘未初始化 UB；int32 版本才补齐 16pd（L233-236）——同仓库三 dtype 自相矛盾。
- 51-NoOne：mode10 广播分支操作数互换（kernel L115-119，x1Gm 载入 x2Local、x2Gm 广播进 x1Local），算成 x2<<x1——镜像分支复制粘贴槽位没换。
- 51-Neptune8：int32 向量路径 floatOther 从未写入（L588-589 Cast 注释）却被 CompareScalar 消费（L618）；"处理 s≥32"整块注释（L602-606）；And 位清零代减法仅 s<32 成立且零注释。
- 51-ikuyo：CS3 x2Local32 双重 FreeTensor（L656 循环内 + L670 循环外），跨行收尾时 double-free。
- 51-榴莲真好吃：_sca.h Process L105 `iterSize=n_elements_per_iter` 无尾部截断（对照 _16.h L97 有 min），非整除时尾段越界读写 GM。
- 51-RequiescatInPace：host L71 `length += ((64-alignment)&(alignment-1))` 数学恒为 0，真圆整循环注释在 L70——假圆整 no-op。
- 51-彳亍口巴：host L31 分份数公式与 L41-42 硬编码 buffer 尺寸脱节（int8 走公式、其余写死 65280/65792）；BC_1 类（kernel L116-228）因 host 恒设 key1 而整体死代码。
- 51-int64 截 int32 五连：meaningful L168 / HustAga L140 / RequiescatInPace L456-458 / ikuyo L638 / 银银隐式 float32——x≥2^31 或 s≥33 高位全丢。
- 51-广播/通用调试残留三家：Tangefly 主版 ENABLE_PRINT=1（host L7）+ expand_shape off-by-one 越界写 vector（L198-204）；孵蛋 host 每次调用跑两段 GetXxxMaxMinTmpSize 探针打印（L73-92）；Neptune8 CMP_ELEM_ALIGN 死赋值（L516-517）。

## R4 案例库新增（K265-K272）

- K265【手法·Gather 幂表】逐元素移位标准件：Mins(钳位)→Muls(×元素字节)→Gather(33 项幂表取 2^s)→Mul；表尾 SetValue(n,0)+Mins 钳位使 s≥位宽恒 0（榴莲 _32 L53-57、_16.h L53-72、HustAga L218-257）。榴莲变体：不清表尾 31 号位、让 1<<31 回绕 INT_MIN 保模 2^32 语义（_32 L153）。
- K266【手法·浮点指数位】2^s 三式：①`(s+127)<<23` reinterpret float（彳亍口巴 L88-91，half 用 `(s+15)<<10`）②`Exp(s·log2e)`（NoOne L138-140）③指数位加法：`ShiftLeft(s,23)` 加到 float(x) 位模式（ikuyo L311-319 / meaningful L150-154 / 124 L317-320），省一次造 2^s 的 Cast；限制 |x|<2^24（前置 Cast 尾数）。
- K267【手法·双表 And 掩码】`(x mod 2^s)·2^s ≡ x<<s (mod 2^w)`：SHIFT_MASK 表（2^s-1 序列）先 And 截低位再 Gather MUL_FACTOR（2^s 序列）Mul，一举解决乘法溢出+越界移位；17 项表 64B 常驻 UB（Tangefly L415-418 + 表 L447-448）。int8 版另加 CompareScalar≥128→Adds(-256)→Select 手工补符号回绕（L601-613）。
- K268【手法·int64 双字位精确】124 三件套：`CreateVecIndex>>1<<3` 复制 shift 低字（L280-282）+ 5 轮二分 ShiftLeft/ShiftRight+带 mask 的 Or 并进位（L311-321）+ Duplicate(0)/Gather(mask 0xAAAA) 交织合并（L322-323）；榴莲 64 轮 Select 版（64_spec L203-235）与 Gather 交织版（L224-235）为另一实现。全族仅 124/榴莲/Tangefly 双字/孵蛋·NoOne 标量四路正确。
- K269【手法·广播物化两派】GM 物化派：124 把 other 沿广播维逐级 DataCopyPad 物化到 workspace/out 乒乓缓冲，CrossCoreSetFlag/WaitFlag 每轮全核同步（L388-423）；UB 复制派：银银 `Adds(dst[off],src,0)` 自拷贝倍增 other 行 ×16 一次 Mul 16 行（L213-245）——份量必须与消费侧配平（银银 int8/16 栽在 8 vs 16）。
- K270【结构·组级广播 tiling】Tangefly host L320-367：从尾向前找"广播模式相同"的连续维折成 group，组内连续 memcpy、组间并行，组数=核数；组内 X1BC/X2BC 任一广播维用 GetValue(1)+Duplicate(length) 免搬运；尾 tile 用 invalidLenPerResTile 精确截断 CopyOut（kernel L499-503）。
- K271【语义·越界移位】shift≥位宽四派：表尾 0+Mins 钳位（榴莲/HustAga/Tangefly，恒 0 最干净）；Mins 钳到位宽再截断（meaningful L112 int8，s≥8 归 0）；显式标量 if 清零（孵蛋 L245-247 / ikuyo / Tangefly BCV2 L1667）；不处理靠硬件（多数，翻车源）。浮点派 s≥15(half)/s≥128(float) 还会 inf——半精度上限比位宽更紧。
- K272【性能·周边小件】Neptune8 核数自适应减半 `while(totalBlocks<=5*nCores) nCores/=2`（host L88-89）；124 分数切分 `blocks*idx/dim` 均匀分核（L24-25）；彳亍口巴 MulCast 乘+降转一条指令（L81）；孵蛋 workspace 奇偶计数器反序访存跨调用换方向（L422-430）；ikuyo K_MAX_SHAPE_DIM 0 降栈（kernel L1-2）；Compare 需 256B 对齐——buffer 要按 256B 圆整（Neptune8 L381/Tangefly host L56）。

## R5 触发器新增

- 看到"逐元素移位/逐元素幂运算"→立刻想到"没有向量 Shl，2^s 怎么造"→下次先在 Gather 幂表/浮点指数位/Power 三者里按 dtype 和 s 范围选型，再动手写循环。
- 看到"Gather 查表"→立刻想到"下标是字节偏移、越界不炸只取垃圾"→下次写完表必须检查：表尾是否清 0、Mins 是否钳位、下标是否 ×sizeof(T)，三样缺一即 UB。
- 看到"int64 输入"→立刻想到"全族 8/14 家栽在截 32 位/float32"→下次禁止 `Cast<int32>(x1_int64)` 后再乘，双字拆分（GatherMask hi/lo）或标量回退二选一。
- 看到"广播分支"→立刻想到"这是最后补的、最容易烂尾"→下次逐个核对 host 全部 SetTilingKey 与 kernel 分发一一对应，并跑一遍"广播不实现"清单（Backup 注释 Process/主版 key8 空/meaningful key4 无 kernel 三案例）。
- 看到"指数位技巧"→立刻想到"half 上限 2^15、float 上限 2^127、|x|<2^24 才精确"→下次在函数头注释 s 与 x 的有效域，超域走钳位或标量。
- 看到"左移语义"→立刻想到"IEEE 派 vs C 回绕派 vs 清零派"→下次先定语义（PyTorch=截断回绕、HustAga/榴莲=清零），再选表尾值（清 0 vs 保留 1<<31）。
- 看到"复制 other 行到 UB"→立刻想到"Adds(0) 自拷贝份数 vs Mul 消费份数"→下次复制循环结束加一行 assert 或直接把份量提成 constexpr 共享常量（银银 8vs16 教训）。
- 看到"尾 tile 对齐"→立刻想到"padding 会跟着 CopyOut 写进 GM"→下次学 Tangefly invalidLenPerResTile 在 CopyOut 长度里减掉。

## R11 分诊表新增

- 症状：逐元素移位结果在 shift 大时随机错 → 命令：`grep -n "Mins\|SetValue(n, 0)\|Gather" op_kernel/*.cpp` → 判读：幂表法缺表尾清 0 或缺 Mins 钳位 → 动作：补 `Mins(other, 位宽)` + `表[位宽]=0`，重跑大 shift 用例。
- 症状：int64 用例 WA 且错误值是低 32 位正确 → 命令：`grep -n "Cast(.*int32_t>*(.*int64\|ReinterpretCast<float>" op_kernel/*.cpp` → 判读：截 32/float32 派（五连名单）→ 动作：换双字拆分（GatherMask hi/lo + 二分移位）或标量 GetValue 回退。
- 算子行为：某 dtype 完全无输出 → 命令：提取 host 全部 SetTilingKey，对照 kernel 的 TILING_KEY_IS 分支 → 判读：host 设了 kernel 没实现的 key（meaningful key4/Tangefly key8/彳亍口巴 key3），或整 dtype 分支被注释（孵蛋 int16）→ 动作：补分支或删 key。
- 症状：广播用例 WA → 命令：`grep -n "op.Process\|TILING_KEY_IS" op_kernel/*.cpp` → 判读：Process 被注释（Backup 型）/空分支（key8 型）/操作数互换（mode10 型）→ 动作：先接线再核镜像分支的槽位与下标。
- 症状：小数据用例性能差 → 命令：查 SetBlockDim 与总块数比例 → 判读：40 核摊不上数据（每核<1 块）→ 动作：Neptune8 式 `while(total<=5*nCores) nCores/=2` 自适应减核。
- 症状：tiling 阶段耗时异常 → 命令：`grep -n "cout\|printf\|GetPowerMaxMinTmpSize\|GetExpMaxMinTmpSize" op_host/*.cpp` → 判读：调试探针残留每次调度执行（孵蛋 L73-92/Tangefly ENABLE_PRINT=1）→ 动作：删探针或套 ENABLE_PRINT 宏置 0。
- 症状：Compare/Select 结果部分元素错乱 → 命令：查相关 buffer InitBuffer 尺寸是否 256B 对齐 → 判读：Compare 要求 256B 对齐，尾块越对齐边界 → 动作：尺寸按 256B 向上圆整（ceil_round 到 256/sizeof(T)），或对齐比较长度 curCmpElem。
- 症状：非整除 size 的用例崩溃或尾部污染相邻张量 → 命令：查最后 iter 的 iterSize 是否 min 截断 → 判读：榴莲 _sca 型漏截断、整 tile 写 padding → 动作：`iterSize=min(n_per_iter, size-off)` + CopyOut 用 DataCopyPad 精确长度。
