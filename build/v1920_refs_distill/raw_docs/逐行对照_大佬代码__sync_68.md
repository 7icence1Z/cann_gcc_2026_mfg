# sync_68 · 收官批 F（expand_zip/白兰队/ez9999/fresnel_cos/02-copysign/powsv1/code/hpc6033/lpc9033/ieu小队/glu_jvp/fmp3d_grad/nobi小兔/gather_v3）手册增补（不直接改 playbook 原文件）

> 来源：68 号收官批 F，12 份独立实现（3 份 gcd kernel 与 59 号重复复读核实、host 新增；3 条目级归并），实际逐行读取约 5,300 行。行号均为各队本地行号。

## R2 死亡名单新增

- EZ9999 gcd 40% 死代码（gcd.cpp:5-202）：自由函数 `kernel<T>()` 约 200 行完整实现从未被入口调用（:517 只走 Kernel 类）——废案未删且 host 还引着仓库里**不存在的 `tiling_algorithm.h`**（host:4，sokmak 所在），离仓编译必炸。
- EZ9999 gcd 除零 UB（gcd.cpp:470-474）：`while(x%y!=0)` x2 元素为 0 时 y=0——gcd(x,0)=x 约定未实现。
- Tangefly 02-copysign 广播路径多核重复全量写（host:276 vs :279）：分支内 `SetBlockDim(1)` 被分支外 :279 `SetBlockDim(aivNum)` 无条件覆盖；BC kernel 无 blockIdx 分块（kernel:170-198）——所有核算同一全量写同一片 GM，写同值侥幸不脏、白慢核数−1 倍；`resTileNum` 传遍全程无人消费（host:88）。
- 白兰队 reduce_log_sum_exp InferShape 抄输入（host:62-67）：reduce 类输出形状没算，axes 收缩语义缺失；`inputShape[4]` 只回填 4 维（:34-39）>4 维 tiling 元数据截断；std::cout 打印 tiling（:46-50）评测日志刷屏。
- PowsV1（昇腾算子开发）size 判等冒充 shape 判等（host:21）：`(x1Size!=x2Size)&&(x2Size!=1)`——(2,3)vs(3,2) 误判非广播走错索引，SelectV1 同款坑（66 号 R2）在同作者工程复现；x^y 用 Ln(x1)（tensor/scalar.h:66-78）x1≤0 直接 NaN；广播 key3 单核全标量（broadcast.h:39-67）。
- PowsV1 KernelBroadCast 越界读不设防（broadcast.h:28-30）：`SetGlobalBuffer(ptr,1)` 第二参数只是文档性声明，GetValue(5) 照样读。
- ieu小队 fmp3dgrad 交白卷 InferShape（host:101-107）：形状赋值整段被注释；`random_sample` 输入与 `bufSize` 参数全程未消费（kernel:47/host:17）。
- 摆烂队 Expand_zip 尾块无 pad 直搬（kernel:80）：KernelExpand_1 CopyOut 按元素数 DataCopy 无对齐保护，cycles 非 32B 倍数时 GM 写越界/错位，靠用例恰对齐掩护；60% 文件是被注释的废案（:95-272,:360-531）。
- 载流子 NMS code 条目：清单指向的 code_unzip 目录不存在，实际 code.zip 与已覆盖主版 md5 全同（66 号实锤）——纯副本条目。
- Debug 输出残留三处（白兰队 std::cout、Tangefly 02-copysign host:152,169-175 十余处 printf、HPC6033 host:32 printf）——提交前全局搜 printf/cout 应入提交检查单。

## R4 案例库新增（K401-K408，编号硬分配，本批 8 条）

- K401 [摆烂队 expand] DMA stride 广播：`DataCopyExtParams{blockCount=N行, dstStride=(cycles−1)*行距/32}` 一次 DMA 把 N 行铺进 cycles 个广播槽（expand.cpp:305-324），repeat×cycles 广播零向量指令；单元素小 dtype 用 (x<<8)+x 位打包 Duplicate 半次数（:43-51）、int64 借 int32 Duplicate+Cast 一鱼两吃（:68-76）。触发词：expand/broadcast/复制广播/replicate/DMA 广播。
- K402 [LPC9033 gcd] REP 可证明的向量化减法 gcd：减法 gcd 最坏=连续 Fibonacci，int32 值域最坏 F(46)=1.8e9 恰 45 轮收敛，REP=50=45+余量（gcd.cpp:135-142+README:24+sim.py 分布图）；Not+Adds 取负+Max 取 Abs 三指令（:128-133）；half/float 位模式比较做冻结掩码（:139,:149-153）。触发词：gcd/最大公约数/减法迭代/收敛轮数/向量化取模。
- K403 [太二 fresnel_cos] 分段 LUT+Gather 查表 Chebyshev：64 段 t_min/t_max+7 阶系数编译期常量全驻 UB（fresnel_cos.cpp:16-65），x*(4/0.159375)→Mins/Maxs 钳位→FLOOR→Gather 9 表一次取齐（:229-274），Tn=2yT1−T0 宏递推（:336-353）；渐近段主动删 exp 修正项换速度（:375-384）。触发词：fresnel/查表/LUT/Gather 查找/切比雪夫/超越函数。
- K404 [HPC6033 glu_jvp] blockCount=2 双段一次 DMA：`srcStride=(halfLength−tile)*sizeof(T)` 跳段，一次 DataCopyPad 搬 GLU 的 a/b 两半（glu_jvp.cpp:276-285）；fp32 计算缓冲 9 段 offset 预布局、va/vb 空间 Stage1 预留 Stage2 使用（:130-138）；输入 1 输出 2 非对称双缓冲（:4,:235-237）。触发词：glu/chunk/split/双段搬运/GLU 梯度/流水配平。
- K405 [Tangefly 02-copysign] 位运算 copysign 三指令：x1&0x7fffffff | x2&0x80000000（float 走 uint16 视图 2×length 次 And/Or，copysign.cpp:99-110），掩码常量 Init 时 Duplicate 一次全程复用（:59-60）；尾块跑 BUFFER_NUM 遍是 host 把 lastTileLength 除以了 BUFFER_NUM 的配套设计非 bug（:71-76↔host:56-60）。触发词：copysign/符号位/位运算/And Or 掩码。
- K406 [ieu小队 fmp3dgrad] 跨核 GM 清零五步+单值 AtomicAdd 借 32B 槽：分段 InitGlobalMemory（bf16 走 uint16 视图）+syncGlobal 清零+MTE3_MTE2 flag+SyncAll（fmp3dgrad.cpp:69-91），SetAtomicAdd 包裹 DataCopy(lcLen=32/sizeof) 写 32B 槽散布单值梯度（:125-147）——k65 跨核清零理论的实战落地。触发词：反向池化/scatter-add/跨核同步/SyncAll/原子加。
- K407 [EZ9999 gcd] CRTP 广播语义模板：BroadcastingSemantics<DERIVED,DIM> 双实现 broadcastWithIndex/withOffset（stride 按 pytorch 语义）+模板递归展开+SPLIT_DIM 切维（gcd.cpp:205-315,440）——通用广播骨架一处写处处用；反面：200 行废案 kernel() 死代码+缺 include+除零同文件（R2 在册）。触发词：广播骨架/CRTP/通用 broadcast/pytorch stride。
- K408 [Nobi小兔 gcd] 余数给大核均衡切分：bigCoreNum=data%40 大核多拿 1 个任务、kernel 双段 offset 配套（gcd.cpp host:22-34/kernel:33-39）；x1 进 UB 逐元素算、x2 直读 GM 免搬运（kernel:64）。触发词：多核均衡/大小核/tiling 切分。

## R5 触发器新增（三段式引导）

- 写 expand/replicate 类广播算子时：先问"广播能否压进 DMA stride"→ 查 K401 dstStride 公式与位打包 → 收益：repeat×cycles 全程零向量指令；interval 超 UB 再切 K401 的 key3 分块档。
- 写 gcd/模运算/整数迭代时：先问"最坏轮数能否被值域证明"→ 查 K402 Fibonacci 上界法与位模式掩码 → 收益：REP 从经验值变证明值；int64 路径记得重算上界（50 轮不够）。
- 写查表类超越函数（fresnel/erf/bessel）时：先问"LUT 是否全驻 UB+一次取齐"→ 查 K403 钳位→FLOOR→Gather 九表连发 → 收益：查表开销收敛为 9 条 Gather；索引不钳位必越界。
- 写 GLU/chunk/split 类两段拼接输入时：先问"能否 blockCount=2 一次搬"→ 查 K404 跳段 srcStride 与 fp32 预布局 → 收益：DMA 次数减半，Stage1/Stage2 天然流水。
- 写 copysign/abs/neg/signbit 类符号操作时：先问"能否 And/Or 位拼接"→ 查 K405 三指令与掩码常量复用 → 收益：免 Compare/Select 全套；尾块循环先核 host 长度定义再判 bug。
- 写 scatter-add/多核共享 GM 时：先问"清零与同步五步齐不齐"→ 查 K406 InitGlobalMemory→flag→SyncAll→AtomicAdd → 收益：裸 SyncAll 读到别核未落盘初值的坑不复现；单值散布借 32B 槽 DMA。
- 写通用广播骨架时：先问"是否值得收成 CRTP 模板"→ 查 K407 withIndex/withOffset 双实现 → 收益：广播类算子复用一套骨架；警惕同文件死代码/缺 include/除零三连（R2）。
- 写多核均分 tiling 时：先问"余数给谁"→ 查 K408 大核多拿 1 个任务的双段 offset → 收益：负载均衡；对比 59 号族内"首核吃余数"各写法选型。
- 审查他人提交时：先问"kernel 入口真的在算吗+include 都在吗"→ EZ9999 200 行死函数+仓库缺 tiling_algorithm.h（R2 在册）→ 收益：离仓可编译性也是交付物；InferShape 白卷（ieu小队/白兰队）重点扫。

## R11 分诊新增（症状→命令→判读→动作）

| 症状 | 命令/出处 | 判读 | 动作 |
|---|---|---|---|
| 广播算子慢/向量化收益低 | 摆烂队 expand.cpp:305-324 | 是否逐次 DataCopy 重复广播 | 套 K401 dstStride 铺槽；小 dtype 先位打包 |
| gcd/迭代算子 WA 或轮数玄学 | LPC9033 gcd.cpp:135-142 | REP 是否拍脑袋或 int64 抄 50 | 按值域算 Fibonacci 上界+余量（K402） |
| 查表函数精度抖/越界 | 太二 fresnel_cos.cpp:229-274 | 索引是否未钳位/LUT 是否驻 UB | Mins/Maxs 双向钳位后再 Gather（K403） |
| GLU 类输入搬运次数翻倍 | HPC6033 glu_jvp.cpp:276-285 | 是否 a/b 两段各搬一次 | blockCount=2+srcStride 跳段一次搬（K404） |
| copysign 类指令数偏高 | 02-copysign.cpp:99-110 | 是否走 Compare/Select 全套 | And/Or 位拼接+掩码常量复用（K405） |
| 多核写 GM 初值随机 | ieu小队 fmp3dgrad.cpp:69-91 | 是否裸 SyncAll 无 MTE3 栅栏 | 五步模板：分段清零→flag→SyncAll（K406） |
| 广播 shape 特例结果错 | PowsV1 host:21 / SelectV1 | 是否 size 判等冒充 shape 判等 | 逐维比对广播维（R2 在册双坑） |
| 离仓编译失败/输出刷屏 | EZ9999 host:4 / 白兰队 host:46-50 | 是否缺 include 或 printf/cout 残留 | 提交前 find 头文件+全局搜输出语句 |
