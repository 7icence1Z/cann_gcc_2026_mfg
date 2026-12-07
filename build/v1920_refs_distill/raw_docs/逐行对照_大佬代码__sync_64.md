# sync_64 · 22 小族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：64 号滚动批 B（asinh/nonzero/softmax/xlogy/globalavgpool/groupedmatmul/asstrided/mish/gelu/lerp/triu/tril/asinhgrad/reducesum/cumsum/div/eye/truncsample/threenn/dawsn/histogram/scatterelements，22 份独立实现，核心源码约 7,446 行，实际逐行读取约 7,100 行）。行号均为各队本地行号。

## R2 死亡名单新增

- TITR/NonZero transpose 两分支逐字相同（non_zero.cpp:61-90）：transpose 属性整条无效；x_val 循环外只读一次（:53），count 逻辑退化为全保留/全丢弃；只实现 max_dim==1（:44），多维输入全部空转。
- TITR/NonZero TilingKey 0 空 kernel 静默返回（host:41-46 → kernel:113-114）：输入 >500000*100 元素时"成功"产出全 0/无输出，比赛框架不报错——审查时不能假设"有 kernel 就有计算"。
- 载流子/ScatterElements axis0/1 空分支（kernel:71-76、Compute_0/Compute_1 :97-99）：3 维输入 axis==0 时 host 原样放行（host:79-87）→ 静默空跑；axis==2 路径 DataCopy 长度用 var_num 全量而基址按行推进（:89），progress≥1 越界读。
- 从蓉应队/Eye ProcessMidM 未声明变量即赋值（eye_n_d.h:119 `offsetLastOne = ...`）：key 201 路径编译期风险；ProcessLargeM 全函数死码（:150-183）；host InferShape 空函数不写输出 shape（host:64-67）。
- 从蓉应队/Dawsn 生产 kernel 4 处 .Print()（dawsn_n_d.h:277/280/295/305）：mask/x 张量打印打进 Compute 主路径，输出流量直接吞掉收益；同批 softmax/div/scatter_elements host 侧 printf/cout 残留成批（softmax host:16/41-44、div.cpp:26-48、scatter_elements host:16-41）。
- 从蓉应队/ReduceSum·Cumsum fp16 累加器：Add(t1, x, t1) 的 t1 类型 = 输入类型（reduce_sum_n_d.h:186、cumsum_n_d.h:207），fp16 长轴累加精度塌陷；同队 globalavgpool 已改逐块 fp32 累加（global_avg_pool_n_d.h:97-111），同仓两套标准。
- 从蓉应队/Xlogy 尾部对齐垃圾出界写：CopyOut 写 alignCopyCount（xlogy_n_d.h:99、:134-137），32B 对齐尾巴连同垃圾 DataCopy 进 yGM 尾部。
- 这次一定/TruncSample int32 过 fp32 中转 + 假多核：Cast fp32→CAST_TRUNC 回（trunc.cpp:127-136），|x|>2^24 精度损（与 58 号 trunc 族同款翻车）；host 多核 aivNum 公式全套存在却被 SetBlockDim(1) 覆盖（host:141）；inputNum 从 GetInputShape(1) 读单输入算子（host:27-28 错位）。
- 载流子/AsinhGrad half 张量 ReinterpretCast<float> 原地 Exp（asinh_grad.cpp:116-121）：借队列双缓冲第二槽空间把位宽翻倍，改 BUFFER_NUM 即炸；三个 GlobalTensor SetGlobalBuffer 长度全给 1（:18-20）形同虚设。
- 从蓉应队/AsStrided uint64 吞负 stride（as_strided_n_d.h:46-47）：sizeShape/strideShape 用 uint64_t 承接 int32 GM 值，负 stride 回绕成巨数直接飞出张量——shape 元数据容器必须用有符号类型。

## R4 案例库新增（K369-K376，编号硬分配，本批恰好 8 条）

- K369 [载流子 asinh] 符号函数三条向量指令：`Maxs(mask,x,−1e-7)→Mins(mask,±1e-7)→Muls(mask,×1e7)`（kernel L67-69 fp16 / L83-85 fp32）得 ±1，替代 Compare+Select，不占 mask 寄存器；主式 ln(|x|+√(x²+1)) 用 Abs/Mul/Adds/Sqrt/Add/Ln 五连（L71-77）。触发词：sign/signbit/符号函数/钳位三连。
- K370 [从蓉应队 mish] 8.8 钳位 tanh 恒等式：softplus=Exp→Adds(1)→Ln（mish_n_d.h:150-152），tanh=(e^2x−1)/(e^2x+1) 且先 Mins/Maxs ±8.8（:119-129）——8.8 是"fp16 e^x 不溢出 + tanh 误差<1e-7"的现成边界，一条 Exp 替代 Tanh API。触发词：tanh/softplus/mish/饱和近似。
- K371 [从蓉应队 gelu] 秦九韶 7 阶多项式链：x² 复用一次，Adds/Mul 交替 13 条向量指令完成 P7(x)，仅末尾 1 次 Exp（gelu_n_d.h:143-167）；饱和区间 [−13.25, 5.75]（:140-141、:24-25）防 Exp 溢出且区间外多项式恒定。触发词：gelu/erf/多项式/秦九韶。
- K372 [从蓉应队 lerp] 双基点稳定式一份 mask 两连 Select：w<0.5 时 y=end+(end−start)(w−1) 否则 y=start+(end−start)w，Compare(w,0.5,LT) 后 Select 两次（lerp_n_d.h:150-154），Muls(−1)/Add/Mul/Add 四步收尾（:155-158）——w≈1 无灾难性精度损失。触发词：lerp/插值/数值稳定/双基点。
- K373 [从蓉应队 threenn] ReduceMin(true) 伴随索引 + 抹位重扫 top-3：距离平方和一次归约，索引藏 GetPhyAddr(1) reinterpret int32（three_nn_n_d.h:209/215/221），已取位 SetValue(4e38) 后再 ReduceMin 共三轮（:210-221），跨 chunk 用 CmpBest 有序归并 + indexOffset 全局下标（:226-243、:283-285）；缓冲预算 (3−BUFFER_NUM) 片与两路径精确咬合（:92-93、:190-192、:248-251）。触发词：top-k/argmin/ReduceMin true/伴随索引。
- K374 [从蓉应队 histogram] 对称 bin 边界公式：`next<halfWay ? min+stride*next : max−stride*(bins−next)`（histogram_n_d.h:134/228）高端不漂；bin×ReduceSum 计数（:130-142）、min==max 特例 Compare(x,x,EQ) 后 Select 常量再测（:113-122）；fp16 原始数据放 float 缓冲上半区复用（CopyInX :189-192）。触发词：histogram/分桶/bin 边界/量化刻度。
- K375 [彳亍口巴 groupedmatmul] ListTensor 两端解码 + int8 GEMM workspace 后处理：host GetData<int64_t>()[0]/[1] 直读 group_list 拆 M1/M2（host:13-14）；device 端 ListTensorDecodeData 按 offset>>3 解指针（kernel:38-44）×6 输入（:171-176）；两段 IterateAll 写 workspace 错位排布（:47-54），行级 Adds(bias)→原地 Cast fp32→Mul(scale)→Muls(token)→CAST_RINT（:124-135）DataCopyPad 收尾（:117-142）。触发词：groupedmatmul/group_list/list tensor/量化 GEMM。
- K376 [载流子 softmax] 官方 SoftMax API n 行打包判据：m*k≥4096 且 k==Alignk 时从 1..64 挑最大 n 使 n*k≤8192（host:31-40），一次 SoftMax 处理 n 行 srcShape={n,k/n,n,k/n}（kernel:98）；GetSoftMaxMinTmpSize({n,k}) 按"打包后"shape 查最小 tmp 再回填 tiling（host:51-54）。触发词：softmax/官方 API/n 行打包/最小 tmp。

## R5 触发器新增（三段式引导）

- 写 sign(x)/±1 决策时：先问"是否非要用 Compare+Select"→ 查 K369 三连（Maxs/Mins/Muls）与 mask 寄存器占用 → 收益：省 mask 缓冲，且符号与主计算可同轮发射。
- 写 tanh/softplus/gelu/erf 类激活时：先问"能否钳位后用 Exp 有理式替代官方超越 API"→ 查 K370 的 8.8 边界与 K371 的 [−13.25,5.75] 区间 + 13 条指令链 → 收益：fp16/fp32 共用一套、无 ERF 依赖。
- 写 lerp/加权插值时：先问"w 接近 1 时 (end−start)*w 是否灾难"→ 查 K372 双基点式 → 收益：一份 mask 两次 Select，精度数量级提升。
- 需要无排序 top-k/argmin 时：先问"ReduceMin/Max 的 index 输出在哪"→ 查 K373 GetPhyAddr(1) 伴随索引 + 抹位重扫 → 收益：向量单元一次出值+索引，跨 chunk 有序归并可扩展到 top-n。
- 写 histogram/分桶/量化刻度时：先问"bin 边界高端是否会漂"→ 查 K374 对称公式 + min==max 特例 → 收益：边界误差不随 i 累积；另查 64 号反面 fp16 累加器（reduce_sum_n_d.h:186）。
- 处理 group_list/list tensor 输入时：先问"host 能否直读定参、device 如何解指针"→ 查 K375 两端解码 → 收益：M1/M2 在 TilingFunc 就确定，不占 workspace 通信。
- 使用官方 SoftMax/高阶归约 API 时：先问"能否多行打包 + 最小 tmp 是否按打包后 shape 查"→ 查 K376 判据（m*k≥4096、n*k≤8192、n≤64）→ 收益：吞吐放大 n 倍，避免 tmp 给小。
- 写 2D/ND 行宽非 32B 对齐的搬出时：先问"对齐尾巴写进 GM 会怎样"→ 查 64 号反面 reduce_sum_n_d.h:192-203 标量补写 vs xlogy_n_d.h:99 对齐垃圾出界写 → 收益：不越界不脏写，免回滚。

## R11 分诊新增（症状→命令→判读→动作）

| 症状 | 命令/出处 | 判读 | 动作 |
|---|---|---|---|
| 激活函数精度分歧 fp16/fp32 | mish_n_d.h:119-129、gelu_n_d.h:140-167 | 是否钳位+多项式路线 | 钳位边界抄 8.8/5.75/−13.25，主链改 Exp 有理式 |
| top-k/argmin 性能差 | three_nn_n_d.h:206-243 | 是否标量逐元素扫描 | 改 ReduceMin(true)+GetPhyAddr(1)+抹位重扫 |
| histogram 大输入精度差 | histogram_n_d.h:134/228、reduce_sum_n_d.h:186 | bin 边界浮点漂移 / fp16 累加器 | 对称边界公式；累加器升 fp32 |
| 输出尾部偶发脏数据 | xlogy_n_d.h:99/:134-137 | CopyOut 是否写了对齐尾巴 | 改标量补写（reduce_sum_n_d.h:192-203） |
| group 类算子 M 拆分拿不到 | grouped_matmul host:13-14 | 是否假设 host 读不到张量内容 | TilingFunc 直 GetData<int64_t>，device 解码查 kernel:38-44 |
| SoftMax 吞吐低 | softmax host:31-40 | 是否逐行调用官方 API | n 行打包判据三条件缺一不可（对齐、4096、8192） |
| 审查他人提交怀疑空跑 | non_zero kernel:113-114、scatter_elements.cpp:71-76 | TilingKey 分支是否有空体 | 逐 TilingKey 核对分支非空 + host 键值映射 |
| 负 stride/负轴类输入崩 | as_strided_n_d.h:46-47 | shape/stride 容器是否 uint64 | 全部改 int64_t；负值回绕在 GetValue 前即修正 |
