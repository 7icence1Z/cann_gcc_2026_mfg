# sync_61 · fresnelcos/fmax3d 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：61 号（fresnelcos 4 份 + fractionalmaxpool3d 3 份 + fractionalmaxpool3d_zip 1 份 + fractionalmaxpool3dgrad 4 份，核心源码约 8,866 行，实际逐行读取约 6,450 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- xt5/FractionalMaxPool3DGrad fp32/fp16 分支整体空跑：entry L144-146 `if (TILING_KEY_IS(1)) { return; ... }`——host L43-48 给 fp32/fp16 设 key1，kernel 对应分支第一行就 return，float/half 的 grad 输出既不清零也不写、完全未初始化；return 后 6 行完整实现成弃用尸体。host 配枪 kernel 没弹的提交级反面（与 60 号 Tangefly 末轴空 kernel 同型，但这次连正确性都没有）。
- 摆烂队/FractionalMaxPool3D half/bf16 类丢 indices 输出：kernel L494-762（half）/L763-1081（bf16）两个类只有 outQueueOut 没有 indices 队列，且入口 L1141-1171 按 dtype 选类时不看 return_indices——half/bf16 + return_indices=true 用例静默丢输出。
- 经常帮助跷家人/FresnelCos 假并行：host L43 `SetBlockDim(coreNum)` 但 kernel 全文件零 GetBlockIdx 偏移——多核全算同一份全量数据、重复写同值不报错；另 kernel L32-38/L222-228 xBuf/yBuf/zBuf 等 7 个 TBuf 声明后从未使用。
- NoOne/FractionalMaxPool3DGrad 提交版残留：host L47-50/L61 三处 printf（"AdaptivePool debug print"，从别的算子抄来）；kernel L98-152 FastProcess 55 行死码且 L97 自注释 "fast but 存在误差"——按输出分核破坏每核独占通道前提，作者自己知道不能用。
- xt5/FractionalMaxPool3DGrad bf16 类 tiling 断链：bf16.h L16 `size = blockSize` 硬置，L18-24 被注释掉的原分块逻辑（smallSize/incSize/formerNum）全部失效——host L63-72 辛苦算的分块参数 kernel 一个都没用，纯靠 GM 地址不越界兜底。
- Tangefly/FresnelCos 移植残留：kernel L269-278 COEF_SN/COEF_SD 全套系数 + L254-255 SN_COUNT/SD_COUNT 定义后全文件未用；L117 `Or(uint16Tmp2,…)` 合并后的掩码无人消费，纯烧一条指令。
- U/FresnelCos π 截断：kernel L256 `THRESHOLD_PI = 3.1415926535f`（11 位有效数字）——别家全是 3.14159265358979323846…；L167 注释 "[最终修复] 修正多项式计算的循环顺序" 自曝霍纳方向曾写反。
- 彳亍口巴/FresnelCos 阈值挪用：kernel L69/L92 区间阈值改 1.6（Cephes 配套误差界选的 2.5625），渐近链又无 >36974 短路——x 大时 θ=πx²/2 巨大而 sinCompute.h SinRound 只做一次 2π 归约，精度随 x 增长崩坏，赌测试集 x 范围小。
- 拿了橘子跑/FractionalMaxPool3D NaN 语义孤派：kernel L335/L342 −inf 位型初值（0xff800000/0xfc00）+ Max 归约 → NaN 恒被丢弃；NoOne L185 `value>ans || value!=value` 主动传播——同题两派语义相反，golden 含 NaN 必翻一边。
- 拿了橘子跑/FractionalMaxPool3DGrad 死码与重复：kernel L66-75 SetZero() 整函数被 L106 注释弃用；L3/L5 `#define BUFFER_NUM 2` 重复定义；host L83-90 对齐修正切核整段注释弃用。

## R4 案例库新增（K345-K352，编号硬分配）

- K345 [HustAga fmax3d] 2D 条带一次搬运 + W 向 Gather 滑窗：`DataCopyExtParams{kernelSize[0], W·KH·esz, (H−KH)·W·esz, 0,0}` 把 (T,H) 窗口条带整块进 UB（kernel L68/:102），此后整条 plane 沿 W 只做 `Gather(bin, in, off, poolW·esz, count)`+`ReduceMax(bin,bin,bin,count,true)`（L106-107），W 滑窗零重搬；偏移表 off[p]=(i·stride+j·W+k)·esz 预生成（L54-59），stride 按 32B 上取整——输入读次数 O(输出行) 而非 O(窗口元素)。触发词：分数池化/2D 条带/Gather 滑窗。
- K346 [HustAga fmax3d] ReduceMax 第四参附赠 argmax + 16 位索引低半字拆包：`ReduceMax<T>(bin,bin,bin,count,true)` 后 bin.GetValue(1) 即最大值元素的窗口内索引（L107、L349-350），half/bf16 用 `*reinterpret_cast<uint16_t*>(&maxIndex)` 从低 16 位拆出再按 K 展开（L352-361）——Max 与 argmax 一条指令，省整条 Compare+Select 链。触发词：argmax/ReduceMax true/索引拆包。
- K347 [拿了橘子跑 fmax3d] 变偏移 Gather 行向量化 + 同掩码维护 argmax：interval 三轴全序列向量化生成（CreateVecIndex→Adds(u)→Muls(α)→Cast TRUNC→Adds(−trunc(u·α))，L134-219）；sequenceW 预乘 2/4 成字节偏移表（L239-242）；每条输入行 `Gather(gather, in, seqWmulst, j·esz, outputW)`——每个输出位窗口起点不同由 per-lane 偏移解决，`Compare(mask,out,gather,LT)`+`Max`+`Select(idx,mask,newIdx,idx)` 用同一张 mask 同步维护 Max 与索引（L267-289）；bf16 先 Cast fp32 在 fp32 域归约（L268-277）。触发词：不规则窗口/变偏移 Gather/argmax 同步。
- K348 [摆烂队 fmax3d] H 先折 + W 打包 BlockReduceMax + 字节位 mask：先 `DataCopyPad{KH 行, W·esz}` 搬 KH 条行、`Max` 折成一条 W 向量（L202-206），T 向逐行续折（L215-218）；W 向为每输出槽造 8 连槽 Gather 偏移表（L135-143 `(w_start+j)*4`），`BlockReduceMax(out, tmp, (outW+7)/8, mask, 1,1,8)`，mask 按窗口宽 switch 出字节位型 0x01…0xFF（L79-91）只放行窗口内槽——小窗口批量归约一次指令完成；half/bf16 用 16 对齐 + 双 uint64 mask（L554-566/L823-835）。触发词：BlockReduceMax/字节 mask/8 连槽打包。
- K349 [彳亍口巴 + 经常帮助跷家人 fresnel] 超越函数三省钱：①cos 不单独实现——sin(θ+π/2)（彳亍口巴 genericFresnelAsymp.h L147-149）或 sin(π(0.5−x²/2))（经常帮助跷家人 L165-168）复用同一 sin；②热路径霍纳全手工展开零循环（彳亍口巴 genericFresnelCos.h L16-45 全指令体）；③half/bf16 符号位 ShiftRight(15)/ShiftLeft(15) 造掩码、算完 `Or` 注入结果（彳亍口巴 kernel L88-98）零浮点开销。配套：先归约半径再定级数（U L211-251 归约 ±π/4 后泰勒只 3/2 项 + 象限翻转 8 连 Select L243-250；经常帮助跷家人 L266-335 CORDIC 12 轮纯向量）。触发词：Fresnel/超越函数/sin/cos 复用/象限翻转。
- K350 [经常帮助跷家人 fresnel] 命中计数器求补集掩码：三分支只造两张比较表——分支命中处 `Select(counter, mask, 1, 0, SCALAR_MODE)` 写 1 否则 0（L116/L128），两张计数相加（L129）后 `CompareScalar(mask, counter, 0, EQ)` 即得"其他"分支掩码（L139）——免费补集，省第三张比较。触发词：掩码补集/命中计数/多分支向量化。
- K351 [xt5 grad] bf16 无原子多核散射两式 + 16 元素垫片：①按目标地址位分核 `if((index & 31) == GetBlockIdx())` 每个输入位置只被一个核提交（bf16.h L76），代价全量读索引（32×读放大）；②提交时 `Duplicate(outLocal,0,16)` 后槽 0 放 grad，`SetAtomicAdd<bf16>` + `DataCopy(outGm[index], outLocal, 16)` 凑最小搬运粒度（L59-80）；③清零 bf16 用 int16 视角 Duplicate（L97-107）+ core0 清全部 + SyncAll（L88-116）。同族备选：HustAga grad L66-87 按目标区间分核（每核扫全部索引只提交落本核区间的）；NoOne L54/L57-68 按 NC 通道独占 + `GlobalTensor<half>` 别名清 bf16。触发词：bf16 散射/无原子/目标地址分核。
- K352 [多家 fmax3d] bf16 golden 逐舍入模拟 + 输出 shape 直读：interval/stride 每步算术 Cast RINT 回 bf16 再继续（NoOne L65-100、HustAga get() L229-236、拿了橘子跑 L138-199、摆烂队 L575-581 连 stride 都按半精度算）；输出形状直接 `GetOutputShape(0)` 读框架推好的结果（拿了橘子跑 host L102-113），比按 ratio 重算少一层属性分支；窗口边界兜底三派——末位钉死 D−k（HustAga L186）、显式 min/max 钳位（NoOne L141-150）、向量化后标量 nrma 负偏移（拿了橘子跑 L175）。触发词：bf16 对齐/逐舍入/adaptive 池化。

## R5 触发器新增（三段式引导）

- 见到"每元素窗口起点不同"的池化/采样/动态访存 → 想到 Gather 的偏移张量可逐 lane 不同 + 常量偏移叠加（K345/K347）→ 下次照拿了橘子跑 L267-289 抄"变偏移 Gather+Max+同掩码 Select"，禁逐元素 GetValue 标量循环。
- 见到需要 Max+argmax 成对输出 → 想到 ReduceMax 第四参 true 硬件附赠索引、16 位类型索引藏在低 16 位（K346）→ 下次先试这条，免 Compare+Select 链；拆包记得按 sizeof 分派 reinterpret。
- 见到小窗口（≤8 或 ≤16）批量归约 → 想到 Gather 8 连槽复制 + BlockReduceMax + 字节位 mask 裁槽（K348）→ 下次按窗口宽 switch 出 0x01…0xFF 掩码套摆烂队 L79-91，half/bf16 用 16 对齐双 uint64。
- 见到 sin/cos/超越函数无硬件指令 → 想到"归约半径决定级数"（先压 ±π/4 再泰勒）+ cos 用 sin 平移复用 + 霍纳手工展开 + half 符号位 Or 注入（K349）→ 下次按 U L211-251 与彳亍口巴两份头文件抄，禁把 Cephes 阈值当自由参数改。
- 见到多分支向量化 Select 链 → 想到命中计数器相加后 EQ 0 得补集掩码（K350）→ 下次 N 分支只造 N−1 张比较表。
- 见到 bf16/half 需对齐 CPU golden → 想到"每步算术都 Cast RINT 回低精度"且 stride/α 也要按半精度算（K352）→ 下次数一数自己的舍入次数是否与 golden 路径一致，只回舍最终结果不够。
- 见到无原子类型（bf16）多核散射 → 想到按目标地址位分核（index&31）或按目标区间分核，原子散射用"16 元素 1 有效 15 零"垫片（K351）→ 下次先清零+SyncAll 再散射，核数相关的共享区大小禁硬编码（HustAga grad workGm 320 反面）。
- 见到 SetBlockDim>1 → 想到 grep GetBlockIdx 对账偏移（经常帮助跷家人 FresnelCos 假并行在册）→ 下次零偏移即降核或补切分；NC 通道独占分核时，RMW 写法隐含"独占"前提，改切核方式必须连带改累加原语（拿了橘子跑 grad 反面）。

## R11 分诊表新增（症状→命令→判读→动作）

- 症状：某 dtype/分支输出是随机值或全零 → 命令：`grep -n "TILING_KEY_IS\|SetTilingKey\|return;"` 对 host/kernel 两侧 → 判读：分支首行 return 空跑（xt5 grad fp32/fp16 在册）或分支无输出通道（摆烂队 half/bf16 无 indices 队列）→ 动作：空分支删 key 或补实现；可选输出通道先 grep 类内是否有对应队列/GlobalTensor。
- 症状：多核耗时≈单核×核数倒数不成立甚至更慢 → 命令：`grep -c GetBlockIdx` 与 SetBlockDim 来源对账 → 判读：零偏移假并行（经常帮助跷家人 FresnelCos 在册）或全量扫索引读放大（xt5 grad 32×）→ 动作：补 blockIdx 切分或降 SetBlockDim(1)；读放大换无原子时先算放大倍数是否回本。
- 状态：含 NaN 输入与 golden 对不齐 → 命令：grep 初值 Duplicate/位型 0xff800000/0xfc00 与比较条件 → 判读：−inf 初值+Max 归约不传播 NaN（拿了橘子跑），传播派要 `value>ans||value!=value`（NoOne L185）→ 动作：先确认 golden（CPU）语义属哪派再改，两派不可混用。
- 症状：bf16 结果与 CPU golden 小差且随计算步数累积 → 命令：trace interval/stride 计算链上的 Cast 次数 → 判读：golden 侧每步算术（含除法求 α、stride）都按低精度舍入（K352 四家在册），少一次舍入就漂 → 动作：逐步补 CAST_RINT 回舍，末位边界钉死 D−k 或钳位对齐 golden 派。
- 症状：大 x 输入超越函数误差爆炸 → 命令：查区间阈值与渐近链的归约次数 → 判读：阈值缩小（彳亍口巴 1.6）扩大渐近域 + 大 x 无短路 → 动作：保 Cephes 配套阈值 2.5625 + 补 36974 短路（经常帮助跷家人 L121-127）；θ 归约只做一次 2π 时确认 x 上界。
- 症状：散射累加类算子偶发丢加/结果少一份 → 命令：查清零与散射之间有无 SyncAll、RMW 是否依赖独占分核 → 判读：清零未同步（HustAga grad L31-41/xt5 L88-116 正例）或 RMW 的"每核独占"前提被切核方式破坏 → 动作：清零后上屏障；改分核必须连带改原子原语（K351 两式）。
- 症状：window/条带搬运后 UB 段含脏数据 → 命令：核对 DataCopyExtParams 的 srcGap 字节数与 repeat 256B 对齐 → 判读：行间 gap 符号/单位错（HustAga L68 (H−KH)·W·esz 正例）或 Compare/ReduceMax 长度未按 256B 上取整（Tangefly L35-38/L100）→ 动作：gap=跳过的字节数；length 上取整到 256/sizeof 再算。
- 症状：提交版日志噪音/性能测试被 printf 拖累 → 命令：`grep -n "printf\|cout" op_host op_kernel` → 判读：NoOne host 三处、xt5 host std::cout、Tangefly ENABLE_PRINT 宏默认开（L7）在册 → 动作：提交前清零；宏开关默认 0。
