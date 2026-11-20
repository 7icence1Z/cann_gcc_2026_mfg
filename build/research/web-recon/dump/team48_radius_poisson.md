# 48 · 我方 radius 与 poisson 逐行对照（k48）

> 对象 A：radius 两版 kernel —— agent/local（393 行，早期）与 cand/hist8788（813 行，最终候选）
> 对象 B：第四题 PoissonNllLoss —— zip 模板 + work/code 真实实现（419 行 kernel.h + 216 行 tiling.cpp，45.61 分版）
> 对照：PoissonNllLoss_优化经验总结.md（2,898 行）逐条落行号
> 本文档的特殊结论先说：**zip 里的 poisson 代码不是大佬实现，是题目发放模板（kernel 全 TODO 空壳）；任务描述中的 1,952/1,035 是字节数不是行数。第四题真正被逐行解读的对象是我方 45.61 分版的 work/code。**

---

## 一、实现方式

### 1.1 radius 两版关系（diff 结论）

演化方向：**agent/local → cand/hist8788，是彻底重写而非渐进修改**。两版无共享代码段（kernel diff 718 行，结构、常量、缓冲全不同）；agent/local 时间戳 17:01，cand 17:10。两版 tiling_key_radius.h 完全相同（仅差文件末尾换行）。

| 维度 | agent/local（393 行） | cand/hist8788（813 行） |
|---|---|---|
| 架构 | workspace 预转置平面：先 BuildPlanes 把 x 拆成 d 个 fp32 连续平面写 GM workspace（agent:193-221），再逐查询扫描 | 参考官方 loss/chamfer_distance：候选块（被查 x 段）在外、查询点 tile 在内，候选块从 GM 只搬一次服务整个 tile（cand:2-5） |
| 切分 | 每核均分查询数（agent:80-88），逐查询 ScanQuery（agent:231-263） | 每 tile qTile 个查询（cand:259-265），chunk 指数增长起步 128（cand:375、417-420） |
| fp16 | 模板只分 float/fp16，无 fp16 特殊处理（实际模板未实例化 fp16 路径的解码） | fp16 用 uint16 原始位 + 手工位解码 RadiusHalfToFloat（cand:21-41），整块只做一次 Cast（cand:553-561） |
| 列提取 | 预转置平面 + DataCopy 直接读列（agent:265-280） | Gather 偏移表（cand:564-579）+ 自校准：字节/元素两种步长各试一次，都不行退标量建列（cand:616-637） |
| mask 位序 | 假定 LSB-first + `__builtin_ctz`（agent:303-334） | 位序自校准：浮点逐元素扫描为权威计数，反推 mask 位序 mode_ 0/1/2（cand:680-703），无命中时校准回退继续等下一块（cand:690-692） |
| 大 k | CAP=512 攒批 FlushOut 流式写（agent:148-189） | k>slotCap 走 ProcessBig 满缓冲即落盘（cand:443-538） |
| 对 host 的信任 | 全信 tiling | kernel 侧自纠：outE 复核 k（cand:76-81）、ptr 末位权威 N/M（cand:109-121）、xSz 复核 d（cand:122-127）、k 只信属性（cand:128-129 注释）、防早退兜底（cand:137-149） |
| tiling 结构体 | 14 字段全 4 字节，含 planeStride/blockNum（agent_tiling.h:12-26） | 26 字段，r2 放首字段（"尾部字段有被截断/清零的风险"，cand_tiling.h:7），增加 layout/forceK/pMode/dbg/gMode 等调试与实验开关 |

### 1.2 poisson 文件清单（带行号）

zip 模板（PoissonNllLoss_problem_2348_template.zip，解压用 cp437→GBK 修正中文路径）：

- `op_kernel/poisson_nll_loss.h`（77 行）——**全 TODO 空壳**：Init:47-50、CopyIn:53-56、Compute:59-62、CopyOut:65-68、Process:71-74 五个函数体只有 `// TODO`。BUFFER_NUM=2（:18）。
- `op_kernel/poisson_nll_loss.cpp`（29 行）——入口 + 模板分派 schMode 0=half / 1=float（:19-28）。
- `op_kernel/poisson_nll_loss_tiling_data.h`（14 行）——3 字段 totalNum/blockFactor/ubFactor。
- `op_host/poisson_nll_loss_tiling.cpp`（100 行）——TODO 骨架：tiling 数据全 0（:73-75）、SetBlockDim(1)（:77）、仅按 dtype 选 key（:80-87）。
- `op_host/poisson_nll_loss_def.cpp`（46 行）——输入 output_x/target、输出 loss、四属性 log_input/full/eps/reduction，AddConfig("ascend910b")（:42）。
- `op_host/poisson_nll_loss_infershape.cpp`（37 行）——模板骨架，输出 shape 直接抄输入。

我方真实实现（work/code，即 45.61 分版，经验总结 §4.1 行数表与之一致）：

**op_kernel/poisson_nll_loss.h（419 行）函数清单：**

| 行号 | 函数 | 内容 |
|---|---|---|
| 19-24 | 常量 | BUFFER_NUM=3、REDUCE_SLOT=8、MAX_CORE=64、WS_CNT_OFFSET=0、WS_SLOT_BASE=8、STIRLING_C=0.5·ln(2π) |
| 77-171 | Init | 读 tiling（81-88）、防 0 兜底（90-95）、算本核区间 thisStart_/thisNum_（97-107）、SetGlobalBuffer（109-112）、队列/缓冲分配（114-123）、按路径偏移布局 bufA-E/Acc（125-156）、归约时 0 核清计数区（159-170） |
| 174-179 | ScalarSync | V_S 事件对 |
| 182-200 | CopyIn | 整块 DataCopy / 尾块 DataCopyPad 分支（187-196） |
| 203-213 | CopyOut | 同上分支；DataCopyPad 无 padParams 重载 |
| 216-285 | ComputeTile | dtype 分派 fp32 免 Cast（230-239）、dst 落点 none 时直写输出队列（241-247）、exp/log 两路（249-258）、full Stirling 8 条指令（260-272）、先 FreeTensor 再 Cast/EnQue（274-284） |
| 288-374 | ReduceAcrossCores | 块内折半 2048→8（291-296）、标量读 partial（297-301）、单核出口 mean/SetValue（303-309）、多核原子到达计数（311-373，**未验证**） |
| 377-416 | Process | 三叠流水：序幕 CopyIn（382）、预取下一块（389-393）、写上一块（397-401）、算当前块（403）、尾声 CopyOut（406-410）、归约收尾（413-415） |

**op_host/poisson_nll_loss_tiling.cpp（216 行）决策段：**

| 行号 | 决策 |
|---|---|
| 26 | WS_SYS_SIZE=2048（注释：16MB 实测耗时涨 300 倍） |
| 27-38 | 常量区：MIN_SPLIT_THRESHOLD=512、ALIGN_ELEM=64、MAX_CORE_NUM=64、BUFFER_NUM=3、REDUCE_MULTI_MIN=65536 |
| 40-51 | 平台查询：只用 GetCoreNumAiv()（:46 注释：不要 Aic*2 兜底，会超时） |
| 53-59 | workspace = 2KB + 64核×32B |
| 62-72 | FloorPow2（折半归约要求 2 的幂） |
| 89-117 | 属性解析（reduction 字符串→0/1/2） |
| 134-139 | UB 预算公式 perElemBytes = calcBufNum*4 + 1 + (BUFFER_NUM*2+outQueueNum)*dtypeSize；ubSize*8/10 |
| 142-168 | 多核切分：needCores 封顶、blockFactor 64 对齐、归约 N<65536 强制单核（165-168） |
| 187-189 | SetBlockDim(usedCores)；注释：SetScheduleMode(1) 实测暴涨 300 倍故不启用 |
| 196-203 | tilingKey 只按 dtype 分 |

**op_host/infershape（47 行）**：:23-30 按 reduction 属性判断 keepShape；none 同输入 shape，否则输出 [1]（:40-41）。比模板版（直接抄输入）多了属性判断——这是校验段唯一实质差异。

**op_host/def.cpp（46 行）**：与模板版完全一致（逐行比对无差异）。

---

## 二、好在哪里

### radius（cand 版）

1. **kernel 侧自纠，不信 host**（cand:76-149）。host tiling 阶段读到的 outE 可能是垃圾，会把 k 覆盖成错值导致整表错位（:128-129 注释原话）；ptr 末位 = 规格约定的 N/M 权威来源（:109 注释）。四处交叉验证 + 防早退兜底（bx/by/k/d 为 0 时置 1，:137-149），保证 kernel 一定产出。
2. **qTile 只缩不扩**（cand:150-163）。`if (qt < qTile_) qTile_ = qt;` 注释点破：yBuf_ 已按原 qTile_ 分配，扩大越界。这是"分配先于决策"的防御顺序。
3. **chunk 指数增长**（cand:375、417-420）。`cur` 从 128 起步每块翻倍至 blk_ 上限：小输入不浪费大搬运，大输入快速收敛到满块。
4. **校准未完成前一律走标量建列**（cand:391-396）。注释："避免先用错表算错块"。语义确定但慢的路径做安全网，自校准（ProbeGather/Calibrate）成功后才切快路径——快慢双轨的切换顺序想清楚了。
5. **两次 UB→GM 之间强制屏障**（cand:437）。注释："两次 UB->GM 之间必须挡住，否则先发的会被后发的覆盖/丢弃"。这是用真机丢数据换来的结论。
6. **WAR 事件的精准安放**（cand:641）。CalcFromCols 开头 SyncSV，注释："上一轮 Extract 用标量读过 aBuf_/mBuf_，此处向量要覆写：WAR"。读-写方向反转处的同步，多数实现只管写-读。
7. **row0/row1 全填 -1 再覆写**（cand:7-8、331-334）。输出契约"查询 i 独占槽位 [i*k,(i+1)*k)"先立后填，未命中槽位天然正确，不需要事后补写。

### poisson（work/code）

1. **所有决策在 host，kernel 零决策**（tiling.cpp:133-174 vs kernel.h:379-410）。kernel 循环里只剩 `(cur+63)/64*64` 一次对齐（403），除法被编译器转移位。
2. **宏共享 host/kernel 规则**（tiling_data.h:20-23）。PNL_CALC_BUF_NUM 宏两端共用——host 侧 C++11 编译，constexpr 函数只允许单 return 语句，宏是唯一可靠选择（经验总结 §8.2 实测报错 `body of 'constexpr' function not a return-statement`）。
3. **归约时不分配输出队列**（kernel.h:116-118）。省 3×ubFactor×sizeof(T) 字节，直接让归约路径 ubFactor 从 2048 涨到 4096（经验总结 §4.4 实测）。
4. **fp32 免 Cast 直用输入张量**（kernel.h:233-235）+ **none 时直接算进输出队列**（kernel.h:242-247）。每 tile 省 3 条全宽指令。
5. **Stirling 路径去 Maxs 靠 -inf 语义**（kernel.h:260-272）。直接 ln(t)，t=0 时 0.5·(-inf)=-inf 不是 NaN（乘数 0.5 非 0 是关键），CompareScalar(t>1) 为 false 时 Select 取 0 丢弃。8 条指令完成原 10 条的活。
6. **先释放输入再做 Cast/EnQue**（kernel.h:274-284）。FreeTensor 提前让 MTE2 立刻搬下一块。
7. **折半折叠**（kernel.h:291-296）。ubFactor 为 2 的幂，8 条 Add 完成 2048→8，然后只标量读 8 个数（299-301），对比逐元素 GetValue 累加 2048 次慢一个数量级。
8. **实测数字支撑每个决策**：BUFFER_NUM 2→3 = +2.3 分（唯一跨噪声收益，score 噪声仅 ±0.1）；calcBuf 精简 = +0.1；Select 复用 bufD = +0.05；三叠流水 = ±0（经验总结 §8.6 归因总表）。框架固定开销 3.742、内核净耗时 0.4、噪声 ±0.26——先测天花板再动手。

---

## 三、不容易想到的

1. **mask 位序不能假定，要自校准**（cand:680-703）。Compare 输出的 bit-packed 掩码位序（LSB-first 还是字节反序）依赖硬件实现。radius 的做法：浮点逐元素扫描做权威计数 h0，再试 CountBits(n,1)/CountBits(n,2) 反推 mode_；该块无命中时 h0=0 位序不可判，calibDone_ 回 false 留到下一块再校准（cand:690-692）。agent 旧版直接假定 LSB-first（agent:317 `__builtin_ctz`）—— cand 版是被真机结果逼出来的演进。
2. **Gather 偏移表的单位也要自校准**（cand:616-637）。同一份 Gather 指令，偏移表按字节（×4）还是按元素（×1）解释因平台而异。ProbeGather 以第 1 个点的标量 d2 为基准（:619），字节步长、元素步长各试一遍，误差 1e-6 相对容差（:630）内才算成功，都不行退 gmode_=3 标量建列。
3. **tiling 结构体把 r2 放首字段**（cand_tiling.h:7）。注释："尾部字段有被截断/清零的风险，会静默变成零命中"。r2 被截断不会崩、只会输出全 -1——这类"静默零"比崩溃难查得多，所以把最要命的字段放最前。
4. **归约输出 1 元素 = 零容错**（经验总结 §1.3 推论）。逐元素判定 `|a-g|<=atol+rtol·|g|` 且超差比例 ≤1% 通过；none 下元素多 1% 是真容错，sum/mean 下输出只有 1 个元素，1%×1=0.01 → 一个元素都不允许超差。这条口径推论决定了所有精度取舍（fp16 全程 half 必挂的根因）。
5. **workspace 大小本身就是性能变量**（tiling.cpp:24-25 注释）。16MB 系统 workspace 让 launch 管理开销暴涨 300 倍（time 4.1→1346）。SyncAll 需要 16MB → 想用官方同步就得上大 workspace → 大 workspace 本身把分扣光。三步因果链全部实测（经验总结 §9.1-9.2）。
6. **MIX 模式下 1 block = 1 AIC + 2 AIV**（经验总结 §9.5）。24 AIC/48 AIV/split 平台上，AIV_ONLY 反而把并行度减半（1 block = 1 AIV）。纯 Vector 算子保持默认 MIX 更快——与直觉相反。
7. **归约按真实长度累加，按对齐长度计算**（kernel.h:403 vs 283）。cntA 对齐 64 给向量指令（掩码类指令 count 非 64 倍数时行为异常，尾部取未初始化 UB），cnt 真实长度给写回和累加。两套长度贯穿全 kernel。
8. **原子到达计数的"最后到达者汇总"设计**（kernel.h:311-373）。不依赖 FFTS/SyncAll、不依赖到达顺序：各核写 32B 槽位（:322）→ SetAtomicAdd 给计数区 +1（:334-336）→ 读回计数 == coreNum_ 者汇总（:348-373）。计数初值由 0 核在 Init 清（:161-169）、最后到达者复位供多轮复用（:366-373）。构建通过但仿真无法验证原子语义，从未上板（经验总结 §9.10）。

---

## 四、容易想错的（op_lint 视角终检：死路径 / 循环内 PIPE_ALL / 标量往返）

1. **【死路径】poisson 多核归约整段是未验证代码**（kernel.h:159-170 清计数 + 311-373 原子计数）。tiling.cpp:165-168 现行条件 `reduction != 0 && totalNum < REDUCE_MULTI_MIN(65536)` 才强制单核，**N≥65536 的归约仍会走多核原子计数路径**——这版直接提交等于赌一次未验证代码。经验总结 §14.1 明确要求回到 45.61 需把 :165 改成"归约一律单核"。**教训：实验性路径不能留在主干默认分支里。**
2. **【注释与代码矛盾①】radius row1 索引口径**（cand:708 vs 714/721）。注释说"row1 写批内局部索引 j - ptr_x[b]"，代码实际写 `jg = p + i`（全局索引）到 dst1。注释描述的是 golden 口径，代码写的是全局 j——二选一是对的，但两者并存说明这段经历过口径摇摆，正式版必须消除歧义。
3. **【注释与代码矛盾②】poisson tiling.cpp:24-25 注释说"改用票号自旋屏障"**，而 kernel 实现是原子到达计数（kernel.h:311-373）。票号法已被证伪（顺序依赖，经验总结 §9.9），注释却还留着票号字样。注释滞后于最后一次架构调整。
4. **【调试残留】cand:425 `o1.SetValue(0, 12345)`**。注释自述"[LOCAL] 标记：判断 DMA 是否真的拷了 o1"。若正式版漏删，输出 row1 首元素恒为 12345——典型的探针残留混入候选版。
5. **【循环内 PIPE_ALL】cand ProcessTile 主循环**：:423（chunk 循环后一次性）没问题，但 :344/349/351 pMode 分支与 :427/437-439 写回段的 PIPE_ALL 都在 tile 循环（:259-265）内、每 tile 一次。写回段三次屏障是必要的（丢数据教训），但意味着每 tile 至少 3 道全流水屏障——elementwise 大量小 tile 时这是主要开销，poisson 的 TQue 内建同步方案（无显式 PIPE_ALL）是更优解。
6. **【标量往返】cand BuildColsScalar**（:582-596）：nPro×d_ 次 GetValue+SetValue 双向标量往返，每 chunk 一次。作为兜底正确，但若自校准失败常驻（gmode_=3），性能塌方——标量建列路径没有任何计数/告警，静默降速难察觉。poisson 的标量读仅限归约尾段 8 个数（kernel.h:299-301），且前有折半把往返次数压到常数——两版的标量使用纪律差距明显。
7. **【易错点】DataCopyExtParams.blockLen 单位是 Byte，DataCopyParams.blockLen 单位是 32B block**（经验总结 §4.5）。两套参数类型混用是高频错误；UB→GM 的 DataCopyPad 没有 padParams 重载（kernel.h:210 注释区），写多了被丢弃。
8. **【易错点】GetWithOffset 第一参是元素数、第二参是字节偏移**（kernel.h:126-156 + 经验总结 §19.2）。单位不同，是高频错误源；kernel 偏移布局顺序必须与 host 宏计数顺序严格一致，错一位即 bufE 类 bug（kernel.h:148-151 与 tiling_data.h:22-23 逐项对齐）。
9. **【反面教材】radius agent 旧版 BuildPlanes 的标量 GM 写**（agent:201-206）：标量 GetValue 读 GM 再标量 SetValue 写 UB——把 GM 当随机访问内存逐元素读，N 大时每核串行 n×d 次标量 GM 读，是整版最慢段。cand 版改为 DataCopyPad 整块进 UB 后标量只碰 UB（cand:541-548），方向正确。
10. **【反面教材】poisson 空 kernel 探针白扔一次提交**（经验总结 §11 错误 4）：探针 reduction != none 时对未 InitBuffer 的 outputQueueY 调 AllocTensor 挂死。探针也是代码，也要过本地仿真。

---

## 五、经验总结 vs 代码实证对照表

> 逐条把 PoissonNllLoss_优化经验总结.md 的结论落到 work/code 行号。实测数字全部抄原文。

| # | 经验总结结论（出处） | 代码行号 | 判定 |
|---|---|---|---|
| 1 | BUFFER_NUM 2→3 唯一明确有效，+2.3 分（§0.2-3、§8.1） | kernel.h:19 `=3`；tiling.cpp:31 `=3` | ✅ 证实（常量两端一致；+2.3 来自提交记录 43.15→45.46，代码只能证状态不能证增量） |
| 2 | 框架固定开销 ≈3.7，内核净耗时 0.4，噪声 ±0.26（§0.2-1、§6.2） | 无代码对应（探针实验数据：空 kernel case1=3.742、完整 4.14、榜首 3.482） | ✅ 证实（数字自洽：榜首比空 kernel 还低 0.26 即噪声下界） |
| 3 | tilingKey 只按 dtype 分，不按属性分（§4.3） | tiling.cpp:196-203；kernel/poisson_nll_loss.cpp:19-28 if constexpr 两实例 | ✅ 证实 |
| 4 | reduction!=0 不分配输出队列（§4.4 要点1） | kernel.h:116-118 `if (reduction_ == 0)` 才 InitBuffer | ✅ 证实 |
| 5 | calcBuf 按 PNL_CALC_BUF_NUM 精确分配（§8.2） | tiling_data.h:20-23 宏；kernel.h:120-121、125-156 布局 | ✅ 证实（宏三参与 kernel 分配顺序逐项一致） |
| 6 | maskBuf 多留 256B 防 CompareScalar 对齐写踩踏（§4.4 要点3） | kernel.h:122 `ubFactor_ + 256` | ✅ 证实 |
| 7 | 整块 DataCopy / 尾块 DataCopyPad 分支（§4.5） | kernel.h:187-196（CopyIn）、206-211（CopyOut） | ✅ 证实 |
| 8 | fp32 免 Cast 直接复用输入张量（§8.4-1；Cast<float,float> 不存在的修法 §5.1） | kernel.h:233-235 `xf = xLocal` | ✅ 证实 |
| 9 | fp32+none 直接算进输出队列（§8.4-2） | kernel.h:242-247 `dst = yLocal` | ✅ 证实 |
| 10 | Stirling 8 条指令、去 Maxs、t=0 得 -inf 非 NaN（§4.6） | kernel.h:260-272：Ln/Adds/Mul/Sub/Adds/CompareScalar/Select/Add 恰 8 条 | ✅ 证实（:261 注释原话"t=0 得 -inf 也不是 NaN"） |
| 11 | Select 目标改 bufD 修 bufA 未分配 bug（§8.3） | kernel.h:270 `Select(bufD,...)`；:269 注释"bufD 在 Mul 之后已空闲"；:315 注释"bufD 恒分配（bufE 只在 full 路径存在）" | ✅ 证实 |
| 12 | 折半折叠 2048→8 共 8 条 Add + 标量读 8 数（§4.7） | kernel.h:291-296 折半循环；299-301 标量累加 | ✅ 证实 |
| 13 | coreNum_<=1 单核出口 mean 除以 totalNum_（§4.7） | kernel.h:303-309 | ✅ 证实 |
| 14 | 三叠流水：预取下一块/写上一块/算当前（§4.8） | kernel.h:384-404；:395-396 注释"原来放在 ComputeTile 之后" | ✅ 证实（实测 ±0 亦在总结 §8.5 记录，代码与"理论收益被噪声吞掉"并存） |
| 15 | UB 预算公式与 8/10 系数（§4.9） | tiling.cpp:136-139 `ubSize*8/10` | ✅ 证实（:2595 手算校验 41B/元素→3836→FloorPow2=2048 与公式一致） |
| 16 | MIN_SPLIT_THRESHOLD=512、REDUCE_MULTI_MIN=65536（§4.9） | tiling.cpp:27、:37、:149-168 | ✅ 证实 |
| 17 | 归约小 shape 强制单核（§4.9） | tiling.cpp:165-168 | ⚠️ **部分证伪**：总结 §14.1④ 引用片段为 `if (reduction != 0 \|\| FORCE_SINGLE_CORE)`（归约一律单核），实际代码是 `if (FORCE_SINGLE_CORE \|\| (reduction != 0 && totalNum < REDUCE_MULTI_MIN))`——大归约仍走多核。总结引用的是回退目标代码，非当前代码；**当前主干仍挂着未验证的多核路径**（见第四节第 1 条反面） |
| 18 | WS_SYS_SIZE=2048，不要 16MB（§13.3、§9.2 ×300） | tiling.cpp:26 `2048ULL` | ✅ 证实 |
| 19 | 不调用 SetScheduleMode（§7.5、错误 7） | tiling.cpp:188-189 注释"实测让耗时暴涨 300 倍故不启用" | ✅ 证实（注释留痕） |
| 20 | 只用 GetCoreNumAiv() 不兜底（§9.11） | tiling.cpp:45-46 注释"不要用 GetCoreNumAic()*2 兜底，实测会把 blockDim 顶到超限导致超时" | ✅ 证实 |
| 21 | 原子到达计数已实现未验证（§9.10、§7.5-4） | kernel.h:159-170、311-373；布局注释 :22-23 | ✅ 证实（构建通过未提交的描述与"代码在 work/code"吻合） |
| 22 | 到达计数三残留风险（§9.10） | kernel.h:330 只让首元素为 1 其余 0（风险 3 已规避）；计数区[0..7]/槽位[8..]错开一个 32B block（:22-23，风险 1 已规避）；复位与读取竞争无保护（:366-373，风险 2 仍在） | ⚠️ 证实但更新：3 风险中 2 个已在代码层规避，仅竞态未解 |
| 23 | count 对齐 64 计算、真实长度写回（§5.2） | kernel.h:403 `(cur + 63) / 64 * 64`；:279/283 用 cnt；:267 注释"cntA 恒为 64 倍数" | ✅ 证实 |
| 24 | 归约标量输出 SetValue 不用 4B DataCopyPad（§5.3） | kernel.h:307、:365 | ✅ 证实（全文无 UB→GM 短字节 DMA） |
| 25 | 先释放输入再做 Cast/EnQue（§19.7） | kernel.h:274-275 FreeTensor 先于 :279 Cast、:281 EnQue | ✅ 证实 |
| 26 | host 侧 C++11 constexpr 单 return 限制 → 用宏（§8.2） | tiling_data.h:19-23 宏 + 注释"host tiling 与 kernel 必须一致" | ✅ 证实 |
| 27 | 经验总结 §15.5 行号索引表 | kernel.h:19 ✓；114-123 ✓；125-157 ✓；159-170 ✓；182-200 ✓；202-213 ✓；215-285 ✓；287-374 ✓；376-416 ✓；tiling.cpp:26 ✓；31-38 ✓；40-51 ✓；133-139 ✓；141-174 ✓ | ✅ 全部证实（唯一偏差：§4.1 行数表 217/420 vs 实际 216/419，差 1 行为计数口径） |
| 28 | "45 分与 85 分差距主要在大规模归约单核"（§14.3） | 代码无法证（需上板）；旁证：kernel.h:311-373 多核方案已备而未验证 | ❓ 需真机 |
| 29 | 原子加写 32B 是否踩槽位/原子性覆盖 8 float（§9.10 残留风险 1/3） | kernel.h:330 只 1 个非零元素规避了覆盖问题；32B 边界靠 :22-23 布局错开 | ❓ 需真机（布局已规避但原子写粒度语义未经设备验证） |
| 30 | 票号自旋屏障顺序依赖死锁（§9.9） | tiling.cpp:25 注释仍写"票号自旋屏障"，kernel 无票号代码 | ✅ 结论证实（票号已弃用）；⚠️ 注释滞后未清理 |

**汇总：证实 25 条；部分证伪 2 条（#17 主干残留未验证多核路径、#22 风险已部分规避）；证伪 0 条硬错误；需真机 2 条（#28、#29）；注释滞后 1 处（#30）。**
经验总结的行号索引（§15.5）与实际代码高度吻合，说明总结写于代码定型之后；唯一系统性偏差是 §14.1④ 的"回退操作"片段引用了目标态而非当前态代码，照抄会误判主干状态——**读总结前先 grep 当前代码核对，不能信引用片段**。

### radius 侧的反面（经验总结外的独立发现）

- cand:708 注释与 :714/:721 代码的索引口径矛盾（见四-2）——同类算子无经验总结兜底时，注释可信度要单独核验。
- cand:425 调试标记 12345 残留（见四-4）。
- agent 旧版预转置平面方案的隐性代价：BuildPlanes 写 workspace 是全局 barrier 语义（所有查询都要用），但两版都未做跨核协调——单核跑 x 平面全部转置一次，多核时各核重复转置或依赖 host 只派 0 核转（agent 版实际按查询数分核，BuildPlanes 每核各跑一遍全量，重复劳动）。

---

*读取统计：radius cand 813 行全读 + agent 393 行全读 + 两份 tiling.h/tiling_key；poisson zip 模板 6 文件（324 行）+ work/code kernel.h 419 + tiling.cpp 216 + tiling_data.h 26 + infershape 47 + def 46；经验总结 2,898 行全读。经验总结结论落行号 30 条。*
