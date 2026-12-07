# sync_58 · trunc 与 logcumsumexp 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：58 号（trunc 8 份：NPU124/TITR/Tangefly/XJTU-MIV/grip_lab/昇腾算子开发/载流子/逻格创新；logcumsumexp 5 份：LPC6033/iamzz/ikuyo/拿了橘子跑/镇魂曲，核心源码约 6,100 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- 镇魂曲 野指针：op_kernel/logcumsumexp.cpp L235 `tmpBuffer5.Get<uint8_t>()` 取 Select 掩码缓冲，但 tmpBuffer5 从未 InitBuffer（L69-79 只初始化 1-4）——未定义行为，大 tile/换 dtype 随时崩。
- 载流子 队列契约违约：op_kernel/trunc.cpp L125-134 int32/int16 直通分支 CopyOut 用 `AllocTensor`+再 `EnQue` 而非 `DeQue`——CopyIn 侧 tensor 永不释放，写出的是新分配未初始化 buffer；对照逻格 DC 类 L49 规范 DeQue，属踩 TQueBind 隐式转运边缘的侥幸代码。
- TITR 中转位宽错误：op_kernel/trunc.cpp L57-58 half 经 **int16** 中转 CAST_TRUNC——half 范围 ±65504 超 int16 ±32767，大值溢出回绕；同族 NPU124 用 int32、grip_lab/逻格用 int64 是正确参照。
- NPU124 标量循环+假多核：op_kernel/trunc.cpp L44-64 整数域 Init 内逐元素 GetValue/SetValue 拷贝全量（比 DataCopy 直通慢一个量级）；op_host L90 `SetBlockDim(N)` 而 kernel 无任何 GetBlockIdx 切分——N>1 时全核重复算全量。
- XJTU-MIV 复制残留：op_kernel/trunc.cpp L5 类名 `KernelGelu`（Gelu 工程复制未改名）——排查引用/报错定位会被类名带偏。
- iamzz 自赋值+死代码：op_kernel L27 `this->size = size;` 成员自赋值（参数表无 size、后续未用）；L227-243 外层 `if constexpr(...&&false)` 包着 `for m<200000000` 双层死循环实验区；L288 作者自注 TODO "intervalPad is not uint64_t, so it may be wrong"。
- ikuyo 空函数+未记原因回退：op_kernel L287/L616 `fast_exp` 函数体为空且自注"现在这个方法有问题，不知道为什么"（若误调用返回垃圾值）；L434-486 KEY 1（fp16/bf16 末维）向量化版整段注释、生效版退回标量——回退原因未记录，只能由 KEY 2 生效推断是 fp16 CumSum 精度不足。
- 拿了橘子跑 闲置移植：op_kernel L429-652 `#if 0` 掉"全局 max+CumSum 向量化"旧版（两遍扫描 IO 翻倍弃用），连带 mymath.h L158-232 移植的 myexpf 也一并闲置（Compute 内 #if 0 L339/L361）——200 行库函数白搬。
- 昇腾算子开发 组织混乱：op_kernel/trunc.cpp L17-18 直接 `#include "trunc_.cpp"` 把 cpp 当头文件；L27 `is_former` 计算未用；kernel 无 GetBlockIdx，多核分工全靠 host 参数自洽。
- 全族调试打印残留：逻格 host L74、LPC6033 host L34、镇魂曲 host L24、拿了橘子跑 host L97-113（ENABLE_LOG 开关链）——std::cout/printf 进 tiling 路径，每次调度都执行。

## R4 案例库新增（K321-K328，编号硬分配）

- K321 [Tangefly/XJTU-MIV] trunc 直转两步法：f32→f32 `Cast(CAST_TRUNC)` 一步取整（Tangefly L23/XJTU L84，全族仅 2 家敢直转，其余 6 家默认过 int32）；bf16/f16 升 f32 内 TRUNC 再 CAST_RINT 降回（Tangefly L26-28）；整数域 `TQueBind<VECIN,VECOUT>` 模板特化整类直通零 Vector 指令（Tangefly L63-96）。触发词：trunc/直转/整数直通。
- K322 [grip_lab/逻格创新] trunc 中转位宽阶梯：f32→int64 TRUNC 杜绝 |x|>2^31 溢出（grip_lab L82-84/逻格 L125/L280）＞ int32（6 家默认）＞ int16（TITR L57 反例，65504>32767 溢出）；配套 `SetDeqScale(1.0)` 做 int32→half 转换孤本（grip_lab L89-90）；UB 紧张时用输出缓冲 ReinterpretCast<int32> 原地当中转（载流子 L96-97/昇腾 trunc_f32.cpp L59-67）。触发词：中转位宽/int64/SetDeqScale。
- K323 [ikuyo/拿了橘子跑] 官方 CumSum 前缀和与跨块标量传递：`CumSum<float, CumSumConfig{true,false,false}>` + `CumSumInfo{1, alignLen}` 两输出张量一步出前缀和（ikuyo L745-747）；块间状态压成 `exp(cum_prev - block_max)` 标量，块内 `Adds(+expCumSubMaxx)→Log→Adds(+maxx)`（ikuyo L754-756/762-763）——fp32 末维全族最快路径；fp16/bf16 同结构精度不足须退标量或换概率域（ikuyo KEY1 注释版教训）。触发词：CumSum/跨块状态/分块前缀和。
- K324 [镇魂曲] 概率域 Kahan 向量前缀和：presum 存 Σexp(·) 本体、premax 存 running max 向量、每步 `presum*=Exp(oldmax-newmax)` 修正 + Kahan 四连 `y=temp-tempc; x=presum+y; tempc=(x-presum)-y; presum=x`（L163-213）+ 输出 `Ln(presum)+premax`（L210-211）——max-shift 防溢出与 Kahan 防漂移叠加，全族唯一带补偿实现，长链精度天花板最高。触发词：Kahan/概率域/长链累加。
- K325 [iamzz] 向量化无分支分段函数 + 长链分桶：`Log1p` 用 `s=Sign(|x|-1e-5)*0.5+0.5` 合成 `s*log(1+x)-(s-1)*(x-x²/2)` 一条表达式免 Compare+Select（L97-116）；cycles>500000 时每 100 步把 temp1 归并进 base 分桶防漂移（L75-79/L477-481）——Kahan 的替代方案，不改累加公式只"定期结转"。触发词：Sign 选择器/分段函数/分桶。
- K326 [LPC6033] device 手写超越函数全套：exp(x) 范围缩减 `k=(int32)(x*INV_LN2-0.5f)`（负数减 0.5 等效 round）+ 5 阶霍纳 + 指数位直写 `(k<<23)+0x3F800000` + `x<-87.3f` 下溢早退（L28-66）；log1p 用 atanh 恒等式 `2*atanh(f/(2+f))` 4 阶霍纳（L74-99）——device 无标量数学库时的标准件；另一条路是 fdlibm 移植（拿了橘子跑 mymath.h L59-232 mylog1pf 库级精度）与"SetValue 1 元素借向量单元算"（ikuyo L178-189）。触发词：手写 exp/log1p/范围缩减/位操作。
- K327 [镇魂曲/iamzz] lce 并行策略双模板：双策略分核"批数≥块数并行批维、否则并行 interval 块"（镇魂曲 L91-159，任意 shape 自适应）；批维均分公式 `start=per*id+min(id,rem)` 前余后均（镇魂曲 L101/iamzz L43-49）；dim==0 无批维可并行须强制单核（拿了橘子跑 host L116-121）+ dim<0 归一化（iamzz L30-31）。触发词：分核策略/dim 边界。
- K328 [镇魂曲] fp32→半精度溢出显式注入：`CompareScalar(LE,65504)+Select` 注入 +inf、`GE,-65504` 注入 -inf、`Compare(EQ, self)` 补集注入 NaN（L250-262，bf16 同构 L277-286）——不依赖 Cast 静默饱和，与 IEEE 语义对齐；适用于一切 fp32 中间计算+半精度输出的算子。另附反面：同文件 L235 tmpBuffer5 未分配野指针（R2 在册）。触发词：溢出注入/inf/NaN。

## R5 触发器新增

- 见到 trunc/朝零取整类算子 → 想到 f32 可先试 `Cast(f32→f32, CAST_TRUNC)` 直转一步（K321，仅 2 家用），不行再退 int32/int64 中转 → 下次按"直转→int32→int64"顺序试，中转位宽按输出 dtype 动态范围选（half 忌 int16，K322）。
- 见到整数 dtype 的"取整类"算子 → 想到整数域是恒等映射，零 Vector 指令的 TQueBind/DataCopy 直通才是最优（K321）→ 下次禁写标量 GetValue/SetValue 循环（NPU124 反例），CopyOut 侧必须 DeQue（载流子反例）。
- 见到沿轴前缀和/累计类算子 → 想到官方 CumSum API 两输出 + 跨块状态压成一个标量 exp 差值（K323）→ 下次 fp32 直接套 ikuyo L744-763 三行样板，fp16/bf16 先跑精度用例再选概率域 Kahan（K324）或分桶（K325）。
- 见到 device 侧需要标量 exp/log1p → 想到三条路：借向量单元算 1 元素（ikuyo calcExp）、手写泰勒+位操作（K326）、fdlibm 移植（拿了橘子跑）→ 下次按精度需求二选一，手写必须带下溢早退边界（x<-87.3 返 0）。
- 见到长链累加精度 WA → 想到 max-shift 只防溢出不防漂移，要叠加 Kahan 四连（K324）或定期结转分桶（K325）→ 下次概率域存储 presum+Kahan 是天花板最高的组合。
- 见到 log 域初始哨兵 → 想到用 -1e30/-1e38 这类大负数而非 -inf/-FLT_MAX（-inf 减 -inf 出 NaN），且哨兵值要与特判阈值配套（LPC6033 L151）→ 下次改哨兵值时 grep 特判同步改。
- 见到 fp32 结果写半精度 → 想到 Cast 是静默饱和不是 IEEE 语义，三段 Compare+Select 注入 ±inf/NaN 才对（K328）→ 下次 softplus/logsumexp 类输出 half/bf16 时套镇魂曲 L250-262。
- 见到任意 dim 的 lce/分段归约 → 想到分核双策略（批多并行批、块多并行块，K327）与 dim==0 强制单核、dim<0 先归一 → 下次 host 先做 dim 三态分诊再定 SetBlockDim。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| trunc 负小数用例 WA（-2.7→-3） | 是否用了 Floor 或回程 Cast 写成 FLOOR | trunc=朝零不是 floor | 去程/中转全链改 CAST_TRUNC（K321） |
| trunc 大值（|x|>2^31 或 half>32767）错值 | 中转位宽是 int16/int32 | int16 上限 32767、int32 上限 2^31 | 换 int64 中转（grip_lab L82，K322） |
| 整数输入 trunc 性能极差 | 整数分支是否标量循环 | GetValue/SetValue 循环慢一个量级（NPU124 L44） | 改 TQueBind/DataCopy 直通（K321） |
| int32 直通分支输出垃圾/死锁 | CopyOut 是否 AllocTensor 代 DeQue | 队列契约违约（载流子 L125） | 照逻格 DC L49 规范 DeQue |
| fp16 末维 cumsumexp 精度 WA | 是否直接套 fp32 的 CumSum 路径 | fp16 CumSum 精度不足（ikuyo KEY1 回退） | 换概率域+Kahan（K324）或分桶（K325） |
| 长链（>10 万步）结果系统性偏小 | 是否只做 max-shift 无补偿 | max-shift 不防舍入漂移 | 加 Kahan 四连（K324）或 100 步分桶（K325） |
| 链头/首元素输出 NaN | 哨兵是否 -inf 或哨兵与特判阈值不配套 | -inf−-inf=NaN | 哨兵改 -1e30 级并同步特判（LPC6033 L151/L170） |
| device 编译报 log1p/exp 无符号 | 是否直接调 host 数学库 | device 不能调 host API（拿了橘子跑 L138 注释） | 套 K326 三选一（借向量/手写/移植） |
| half 输出超大值被吞成 65504 | 是否只 Cast 未做溢出处理 | Cast 静默饱和非 IEEE 语义 | 三段注入 ±inf/NaN（K328） |
| dim==0 或负 dim 用例崩/空转 | 批维均分公式是否退化 | dim==0 无批维、dim<0 未归一 | dim 三态分诊+dim0 强制单核（K327） |
| 多核重复计算且 SetBlockDim=N | kernel 内是否出现 GetBlockIdx | 零出现=假并行（NPU124） | 补 blockIdx 切分或 SetBlockDim(1) |
| 换 dtype/大 tile 后偶发崩 | 自定义 TBuf 是否全部 InitBuffer | Get 未分配 buffer=野指针（镇魂曲 tmpBuffer5） | 补配对 InitBuffer 并核对块数与 UB 预算除数 |
