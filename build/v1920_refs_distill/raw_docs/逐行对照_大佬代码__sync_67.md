# sync_67 · 收官批 E 前半（bitwiseleftshift2/copysign备份01·03·04·05·06/glujvpbak/logsumexp/reducelogsumexp_zip/_zip/glujvp_submit/nyquispei/groupnorm_zip/lpc6033）手册增补（不直接改 playbook 原文件）

> 来源：67 号收官批 E 前半，独立实现 11 份 + 空壳 1 份 + host 补充 3 份，实际逐行读取约 10,700 行。行号均为各队本地行号。同源核实：05≡06（md5 全同）；旺仔非 unzip 的 zip 副本 ≡ 已覆盖主版（跳过）；GluJvpBak host ≡ 已覆盖主版（仅 kernel 差异）；nyquispei/lpc6033 的 op_kernel 已在 reduce_log_sum_exp/logcumsumexp 族覆盖（本批只补 host）。

## R2 死亡名单新增

- Tangefly/copysign 备份 03 广播分支空跑（03-Copysign/Backup/03-Copysign/op_kernel/copysign.cpp:413-419、:425-431）：TILING_KEY 3（broadcast+float）与 5（broadcast+bf16）的实现被整段注释，dispatch 空过不写输出——这两个 shape 直接出空结果；04 版才补全（:344-359）。"删实验分支必须核所有 TILING_KEY 有实现"。
- 旺仔/ReduceLogSumExp_unzip 空壳提交（ReduceLogSumExp_unzip/ReduceLogSumExp_zip/op_kernel/reduce_log_sum_exp.cpp:30-37）：Process() 唯一逻辑是空 if 分支，无任何计算；host 只传 4 个字段（op_host:41-54）还 SetBlockDim(coreNum)——"host 完整 + 目录齐全"的又一空壳样本（与 sync_66 旺仔 sort 同款）。
- 晟/glujvp_submit 负轴取绝对值（op_host/glu_jvp.cpp:20）：`dim = (dim<0) ? -dim : dim`，dim=-1 应映射 dim_num-1，结果语义直接错；同文件 glu_out 输入收了参数但 kernel 从未 SetGlobalBuffer（op_kernel:12、:46-51）——死输入。
- Nyquispei host 数组越界读（op_host/reduce_log_sum_exp.cpp:43）：`inputLength` 声明 `[1]` 却判 `inputLength[1]`——input_num=1 时是未定义行为。
- 摆烂队/GroupNorm 大组版半精度静默空跑（GroupNorm_zip/op_kernel/group_norm.cpp:277-290、:297-318）：KernelGroupNorm_1 的 Compute1/Compute2 只有 `if constexpr (float)` 无 else，interval>15872（host:30-33 设 key 1）时 half/bf16 输出是未初始化 yLocal；host 还留有"使第一个样例错"的 512×512 特判注释（host:23-28）。
- 载流子/logsumexp 栈上 max_list[2048]（log_sum_exp.cpp:49、:281）：输出位置数 >2048 即栈溢出；case1/2 靠标量 GM 逐元素循环求 max/sum（:52-110），单核 SetBlockDim(1)（host:140）性能垫底；Exp 结果经 CAST_TRUNC 回写 half（:162）系统性偏小。
- HPC+AI/ReduceLogSumExp 裸 Exp 无稳定化（ReduceLogSumExp_zip/op_kernel/reduce_log_sum_exp.cpp:86-97）：无 x-max 减法，x>~88 即 inf；负轴伪归一化 axes<0 一律置 0（op_host:166-170）；同文件 host:163-164 host 侧直读 axes GM——动态 shape 下不成立。
- Tangefly/copysign 备份 03 构造函数名写错（03-Copysign/op_kernel/copysign.cpp:331）：`class KernelCopysignBC2 { KernelCopysignBC() {} }` 被当普通成员函数，隐式默认构造兜底才没炸——成员初始化逻辑静默失效。
- Tangefly/bitwiseleftshift2 尾块循环多算（op_kernel/bitwise_left_shift.cpp:57-62 等 4 处）：`for(i<bufferNum) CopyIn(lastTileLength)` 把同一尾 tile 搬/算 bufferNum 遍——正确但白做 bufferNum-1 遍；另有 2 个从未 dispatch 的死类（:8-131、:134-296）与 3 处注释 resTileNum 循环。
- LPC6033 host 核数硬编码（op_host/logcumsumexp.cpp:35）：`SetBlockDim(20)` 写死，不查平台核数——换平台即核数错。

## R4 案例库新增（K393-K400，编号硬分配，本批 8 条）

- K393 [Tangefly bitwiseleftshift2] Gather 查表移位三步法：截断 shift（Mins 8/16/32）→ ×元素字节数当索引（Muls 2/4）→ Gather 查 SHIFT_MASK/MUL_FACTOR 常量表（bitwise_left_shift.cpp:447-448、:410-418、:562-613、:727-730）；int8 溢出回绕补 CompareScalar(≥128)+Adds(-256)+Select（:597-613）。触发词：移位/位运算/Gather 查表/无 Shifts 指令。
- K394 [Tangefly bitwiseleftshift2] int64 拆半：GatherMask 定步距抽高/低 32 位 `{1, repeatTimes, 8, 8}`（:903-905），高低位各自 And 掩码 ×2^n，跨字移位退标量 GetValue/SetValue 循环（:936-954）再交错写回（:958-967）。触发词：int64/64位拆分/GatherMask 步距。
- K395 [Tangefly copysign 05] 单 repeat 掩码 + repeat 重载：掩码张量只铺 dataNumPerRepeat（256B），And/Or 用 `128, repeatTimes, {1,1,1,8,8,0}` 重载每 repeat 重读掩码（Backup/05-Copysign/op_kernel/copysign.cpp:58-65、:108-109）——大 tile 省数百 KB UB。触发词：常量张量/repeat 掩码/UB 瘦身。
- K396 [Tangefly copysign 05] BCExpand 广播批组打包：tileNum 个 group 拼一个大 tensor 一次 Compute（CopyInV2 localOffset 累进 :438-471），CopyOutV2 按组对齐与否走整块/逐组 DataCopyPad（:504-525）；模板 <T1,T2,X1BC_,X2BC_> 编译期裁广播分支（:340、:453-469）。触发词：广播/broadcast/组打包/BCExpand。
- K397 [载流子 logsumexp] 稳定化三件套：全局 max 上界（ReduceMax 全 tile，:578-589，exp(x-M)≤1 免分组 max）+ 向量化 Kahan 补偿（Sub/Add/Sub/Sub/Adds 五指令，:612-618）+ 标量写 GM 后 DCCI 刷缓存行（DataCacheCleanAndInvalid ENTIRE_DATA_CACHE/CACHELINE_OUT，:150、:179）。触发词：logsumexp/softmax/Kahan/GM 中间态/310b 一致性。
- K398 [GDUFS_ZSYD _zip] 超越函数高精度模板：策略模式 KernelFresnelCos<T,ComputeStrategy>（fresnel_cos.cpp:5-6）+ Cephes 四段互斥区段 Or 合并（:237-241、:346-348）+ π 四段 Cody-Waite（pi_0..pi_3 :477-480）+ k 高低 2048 拆分防大数丢精度（:538-544）+ Mins/Maxs 限幅（:587-588）。触发词：cos/sin/三角/大角度归约/Cody-Waite/分段函数。
- K399 [晟 glujvp] 激活 JVP 双路线与同 GM 拆半：jvp=v_A·σ(B)+A·σ'(B)·v_B 直算（glu_jvp.cpp:125-134）；x_A/x_B 绑同一 GM 偏移 +halfRowSizeNum（:46-47、:96-97），输出基址 globalBufferIndex/2（:51）；output_dataNum 累加器定位（:83、:149）；大小核行均分 tiling（op_host:71-80）；对照 NoOne/GluJvpBak "读前向输出 g 做 Div 重构 σ'"路线（glu_jvp_impl.h:56-67）——省一次 Exp 多一路 GM 搬运。触发词：JVP/GLU/梯度/激活重算/前向复用。
- K400 [摆烂队 GN] 统计归一两版对照：小组单遍 E[x²]-mean²（一次拷入，:119-162）vs 大组两遍法（pass1 ReduceSum 累进 tmpSum[8]/[16] 槽位 :272-291，pass2 归一化 :292-319）；TBuf 槽位当多标量累加器 Add(tmpSum[8],tmpSum[8],tmpSum,1)+SetValue(24,N)（:282、:286、:233）；阈值 15872 按 UB 反推（host:30-37）；对照 seven 全标量 Welford 版（seven GN :130-138，数值最稳但慢）。触发词：GroupNorm/LayerNorm/方差/两遍法/Welford/TBuf 槽位。

## R5 触发器新增（三段式引导）

- 写整型移位/位运算算子时：先问"平台有无向量 Shifts 指令"→ 查 K393 三步法与 K394 int64 拆半 → 收益：标量循环全换向量 Gather/And/Mul；截断与表尾 0 项别漏。
- 写符号类算子（copysign/sign/abs 组合）时：先问"能否位运算三连"→ 查 K395 单 repeat 掩码 → 收益：零数值指令 + 大 tile UB 瘦身；float 掩码用 uint16 双份（2*length）。
- 写广播二元算子时：先问"多 group 能否打包一次 Compute"→ 查 K396 BCExpand 与对齐/不对齐双 CopyOut 路径 → 收益：搬运次数骤降；对照 K390（sync_66）尾维折叠，两法可叠加。
- 写 Exp 类求和归约（logsumexp/softmax/扫描）时：先问"稳定化三件套齐不齐"→ 查 K397 全局 max + Kahan + DCCI → 收益：310b 系"GM 中间态"不读旧值、长序列误差受控；half 回写选 CAST_RINT 别用 TRUNC（载流子反面）。
- 写三角/超越函数时：先问"大角度归约精度够吗"→ 查 K398 π 四段 + k 高低拆分 + 互斥区段 Or → 收益：大输入不糊；策略模式让多精度策略复用同一骨架。
- 写激活 JVP/梯度算子时：先问"存前向中间量还是重算激活"→ 查 K399 两路线 → 收益：按"多一次 Exp vs 多一路 GM 搬运"选边；glu_out 死参数、负轴取绝对值两个反面都在 R2。
- 写 GroupNorm/LN 类统计归一时：先问"组数据量过不过 UB 阈值"→ 查 K400 两版对照 → 收益：小组单遍省一次 GM 重读，大组两遍法必须显式实现全 dtype（摆烂队 half 空跑反面）；追求极限精度用 Welford。
- 审查他人提交时：先问"每个 TILING_KEY 的分支都在算吗"→ 查 copysign 03 空跑 key3/5 与旺仔 unzip 空壳（R2 在册）→ 收益：dispatch 注释残留/空 if 是空壳两大特征，host 完整 ≠ 实现完整。

## R11 分诊新增（症状→命令→判读→动作）

| 症状 | 命令/出处 | 判读 | 动作 |
|---|---|---|---|
| 移位/位运算算子结果错或标量慢 | bitwise_left_shift.cpp:410-418/:562-613/:897-967 | 索引未乘元素字节数 / 未截断 shift / int64 跨字没处理 | 套 K393 三步法 + K394 拆半；表尾 0 项兜底 |
| 广播 shape 输出为空/随机 | Backup/03-Copysign/op_kernel/copysign.cpp:413-431 | TILING_KEY 分支被注释空跑 | 逐 key 核对分支非空（对照 04 版 ：344-359 补法） |
| logsumexp 大输入 inf 或精度差 | log_sum_exp.cpp:578-618/:150 | 无稳定化 / 无 Kahan / 标量向量缓存不一致 | K397 三件套；half 回写 CAST_RINT |
| cos/sin 大角度结果糊 | fresnel_cos.cpp:477-480/:538-565 | π 单段减 / k 本身丢精度 | K398 四段 Cody-Waite + k 高低拆分 |
| 梯度算子多算 Exp / 多占带宽 | glu_jvp.cpp:125-134 vs GluJvpBak glu_jvp_impl.h:56-67 | 重算路线与存前向路线未权衡 | 按 Exp 成本 vs GM 带宽选边（K399）；负轴须 +dimNum 归一 |
| GroupNorm 大组 half/bf16 输出垃圾 | GroupNorm_zip/group_norm.cpp:277-318/:30-37 | 两遍版只有 float 分支 | if constexpr 补 else 或强制走单遍版；阈值 15872 按 UB 重推 |
| 广播算子 UB 不够 / 常量张量占满 | Backup/05-Copysign/copysign.cpp:58-65 | 掩码/常量铺满 tileLength | K395 单 repeat 掩码 + repeat 重载 |
| 标量写 GM 后向量读旧值（310b） | log_sum_exp.cpp:150/:179 | 缺 DCCI | DataCacheCleanAndInvalid ENTIRE/CACHELINE_OUT |
| "host 完整但 kernel 无输出" | 旺仔 unzip RLSE :30-37；Nyquispei host:43 | 空壳提交 / 越界读 | 冒烟全 tiling key；数组长度与 input_num 对齐 |
| 多核数错（换平台核数不对） | LPC6033 op_host/logcumsumexp.cpp:35 | SetBlockDim 写死 | 换 GetCoreNumAiv() 查询 |
