# 60 · groupnorm 族 + reducelogsumexp 族 + reduce_log_sum_exp 族对照注释（15 份，S5/S6 获奖仓库公开实现）

> 读取对象（全部逐行，单次 Read ≤900 行；md5 均 `tr -d '\r'` 归一后聚类）：
> - **reducelogsumexp 6 份**（S5 基础性能，ascend310b）：Tangefly（kernel 318+host 307）/ U（658+164）/ 只有我（233+85）/ 彳亍口巴（381+116）/ 旺仔小Mantle（61+117）/ 经常帮助跷家人（172+125，**经 diff 核验与官方基底 `ref\s5base\op_kernel\reduce_log_sum_exp.cpp` 逐字节相同**，md5 d9aa2e27，47 号文档已逐行注释，本文只记一行）
> - **reduce_log_sum_exp 3 份**（S5 基础性能）：354（kernel 1700+host 344）/ Nyquispei（721+174）/ 白兰队（621+104）
> - **groupnorm 6 份**（S6 基础性能）：GDUFS_ZSYD（410）/ 天雷滚滚（62+193+208+202+110，dtype 拆 4 文件）/ 把题做队（25+324+308）/ 经常帮助跷家人（155）/ 超人的小手子（726+194）/ 逻格创新（228+116）
> - 全部路径有效，无失效。实际逐行读取约 **9,000 行核心源码**（另有 47 号我方主文件档案为对照锚）。
> - 本文用途：reducelogsumexp / reduce_log_sum_exp 是我方主攻算子 2349 的**同题公开实现**——第五节直接给 2349 行动清单。

---

## 一、实现方式（每份一小节带行号 + 同源对照表）

### 1.0 同源对照表（md5 聚类结果）

| # | 队伍/路径 | kernel 行数 | host 行数 | md5(kernel) | 判定 |
|---|---|---|---|---|---|
| 1 | Tangefly/01-ReduceLogSumExp | 318 | 307 | dbfc43f9 | 独立 |
| 2 | U/ReduceLogSumExp | 658 | 164 | 4e78853d | 独立 |
| 3 | 只有我/ReduceLogSumExp | 233 | 85 | 9347d34f | 独立 |
| 4 | 彳亍口巴/ReduceLogSumExp | 381 | 116 | 411cc112 | 独立 |
| 5 | 旺仔小Mantle/ReduceLogSumExp | 61 | 117 | 9f5448db | 独立但**空壳**（§4.1） |
| 6 | 经常帮助跷家人/ReduceLogSumExp | 172 | 125 | d9aa2e27 | **=官方基底 s5base 原样提交**（47 号已注） |
| 7 | 354 | 1700 | 344 | 007fd5ad | 独立（全库最精 RLSE） |
| 8 | Nyquispei | 721 | 174 | bc690829 | 独立 |
| 9 | 白兰队 | 621 | 104 | 736c7a48 | 独立（47 号已做过与我方逐行差异对照） |
| 10 | GDUFS_ZSYD/GroupNorm | 410 | 131 | 4f6e7670 | 独立 |
| 11 | 天雷滚滚/GroupNorm | 62+193+208+202 | 110 | 4084f555 等 | 独立，但**骨架与 #12 高度同构**（见 §1.12 尾注） |
| 12 | 把题做队/GroupNorm | 25+324 | 308 | 3279431e | 独立 |
| 13 | 经常帮助跷家人/GroupNorm | 155 | 122 | 2655ff5b | 独立 |
| 14 | 超人的小手子/GroupNorm | 726 | 194 | c57ef412 | 独立，与 #11 同骨架衍生 |
| 15 | 逻格创新/GroupNorm | 228 | 116 | 91a534af | 独立 |

15 份 md5 全部互异、无整文件同源副本；同源关联仅两条：#6 = 官方基底原样（一字节未改）；#11↔#14 是"同一教程模板衍生出的两份独立改稿"——`compute1`（天雷滚滚 kernel_op_fp32.cpp L58-92 ↔ 超人的小手子 L70-107）、`compute303/compute2` 两趟结构、手动 SetFlag 序列（MTE2_V→V_MTE3→MTE3_MTE2）、5×TBuf 命名 tmpbuf1-5 全部逐段同构，差异只在 key 编号（101/103 vs 1/2/3）与 wrapper 组织。**读其一即可懂二**，下文 #11 与 #14 合并叙述。

### 1.1 Tangefly ReduceLogSumExp（op_kernel 318 行 / op_host 307 行）

- L4-5：BUFFER_NUM=2、BytesPerRepeat=256（后者实际零使用，死常量）。
- L7-145 `KernelReduceLogSumExp`（fp32）：**无 max-shift**。Process L42-105 三层循环 batchNum×tileNum×groupNum；L48-49 每输出 tile AllocTensor+Duplicate(0) 做 sumTensor 累加底；L50-55 内层逐 group `CopyIn→Compute`；L56-58 `Ln(sumTensor)→EnQue→CopyOut`。Compute L115-122：`Exp(xLocal)→Add(sumTensor)`——直接对原值 Exp，fp32 溢出边界 88.7。
- L147-295 `KernelReduceLogSumExpForHalf<half,float>`（fp16）：同构，Compute L263-271 改为 `Cast(tempTensor, xLocal, CAST_NONE)→Exp(fp32)→Add`——**fp16 输入靠升位 fp32 累加**，仍无 max-shift，fp32 Exp 对 x>88.7 仍溢出；L201-202/L220-221 Ln 后 `Cast(yLocal, CAST_ROUND)` 回 half。
- L297-319 入口：`TILING_KEY_IS(0)` fp16 非-末轴、`(1)` fp32 非-末轴有实现；**`(2)/(3)`（axis==末轴，host L155/L163 设置）对应 kernel 分支 L314-318 为空体**——末轴归约静默不产出。
- host：L112-114 `const int32_t* px = context->GetInputTensor(1)->GetData<int32_t>(); int32_t axis = *(px);`——**host 直接读 axes 数据**（只读首个元素=单轴假设）；L115-117 负轴归一；L132-192 axis==last 分支算好 tiling 设 key 2/3（白算）；L193-255 非-末轴分支设 key 0/1；L122-123 `yShape[axis]=1` 固定 keep_dims=true 语义，但 L266-271 InferShape `*y_shape = *x1_shape` 直接复制输入——**tiling 输出长度与 InferShape 输出 shape 不一致**；L257 `SetBlockDim(1)`；L295 `keep_dims` 属性注册后全文零消费。
- L30-56 `computeSingleTilingArgs`：tileLength 按 `ubSize/dataNum/BUFFER_NUM/BLOCK_SIZE` 折算（L34），tileNum 对齐 BUFFER_NUM（L43-44），尾块 invalidLength/resTileNum 修正（L51-53）。

### 1.2 U ReduceLogSumExp（op_kernel 658 行 / op_host 164 行）

shape 特化型：8 个类按 rank+归约轴硬编码，每类一个 `Process(uint32_t shapeInf[])` 从 tiling 传 shapeInf 数组在 kernel 里用。

- L22-66 `KernelReduceLogSumExp_OneDim`（key1）：整张量归约，L44-49 `Exp(x)→ReduceSum(x,x,tmp1)`，L51 `Ln(y,x,1)`，L54 `DataCopy(Gm_y[0],y,tileLength)` ——**把 1 个标量结果按 tileLength 整块写回**（靠写大覆盖无害化）。
- L68-140 `ThreeDim_R0`（key30，轴0）：L82 tileLength=10240 定值；L98-127 逐 c 循环 `Duplicate(tmp2,0)→CopyIn→Cast(fp16→fp32)/Add(fp32 直通)→Exp→Add(tmp1)` 累加，L117 `Ln(tmp1)` 整 tile 一起 Ln。L106-110 `if constexpr (IsSame<TYPE_X,float>)` 分流升位。
- L141-213 `ThreeDim_R1`（key31，轴1）：tileLength=w（L155-156 **`tileLength % 16 ? 16 : 0` padding 公式错**，见 §4.2#1）。
- L215-284 `ThreeDim_R2`（key32，轴2）：L255-257 `Exp→ReduceSum→Ln` 标量化路径。
- L286-341 `FourDim_R0`（key40，轴0）：**在 TYPE_X（half）上直接 `Exp(x,x)`（L321）累加进 TYPE_Y**——无升位无 max-shift，half 输入 x>11.09 即溢出；L318 地址 `i*c*h*w + bo*tileStep`。
- L342-399 `FourDim_R1`（key41，轴1）同构（L378 同款裸 Exp）。
- L400-464 `FourDim_R2`（key42，轴2）：tileLength=2048，L436 地址带 `l*tileLength` 分段。
- L465-556 `FourDim_R3`（key43，轴3）：L522 `Exp→ReduceSum(tmp2)→Add(tmp3,tmp3,tmp2,1)` 标量逐段累加；**L536 `DataCopy(Gm_y[j*h*c+bo], y, 16)` ——16 元素最小 DMA 写标量**，后续迭代覆盖前段垃圾、最后一个 (j,bo) 尾部 15 个元素越界写 GM。
- L558-606 `KernelReduceLogSumExp_test`：只 CopyIn+DataCopy 直通（调试桩），key 999。
- L609-658 入口按 key 分派 8 路。
- host：L17-21 **host 读 axes** `axes_data[0]`；L27 读 keep_dims 属性后零消费；L57-78 按 `shapeInf[0]`(rank) 与 axis 设 key 30-43/1；L94-95 aivNum 自适应 `min(aivNum, total_length/block_size)`，**但 shape 特化 kernel 无任何 blockIdx 偏移**——aivNum>1 时所有核重复全算（§4.1#2）；L97-99 core_size/core_remain 算了喂给 kernel 当"总长"用（L32-33 `blockLength = core_size + core_remain` 再对齐）。

### 1.3 只有我 ReduceLogSumExp（op_kernel 233 行 / op_host 85 行）

**公开 5 份有效 RLSE 里唯一做 max-shift 的**，但只有高轴路径做。

- L9-43 Init：L14-15 **kernel 侧从 GM 读 axes** `axesGm(0)`，L17 `axes %= dim` 负轴归一；L20 SIZE=3968 定值 tile；L26-28 accumulate/temp/max 三块 float TBUF；L38-42 按 typeSize 算 ReduceSum 工作区大小 InitBuffer(workQueue)。
- L45-107 低轴（`axes >= dim-1`，末轴）：L63-91 逐 k（输出）×逐 tile：`DataCopy→Exp(temp)→ReduceSum→sum += GetValue(0)` 标量累加（**无 max-shift，且 Exp 在 DTYPE_Y=输入 dtype 上做**——fp16 输入时 L74 `Exp(temp,temp)` 在 half 域，x>11.09 溢出）；L94-103 `Duplicate(accumulate, sum)→Ln(…,32)→DataCopy(yGM[k], accumulate, 32)`——**Ln 只算 32 lane、写出 32 元素**（32B 最小写覆盖法）。
- L108-181 高轴：L131-151 **第一趟**逐 j（轴内）：`DataCopy→Max(max, temp, max)` 累积逐 tile max（L147-149 max 经 `maxQueueFloat.EnQue/DeQue` 往返一次做同步）；L138 max 初值哨兵 **-3000.0f**；L154-167 **第二趟**重读 GM：`Sub(temp,temp,max)→Exp→Add(accumulate)`；L168-169 `Ln(accumulate)→Add(accumulate,accumulate,max)`；L172 写出（整 tile 写）。
- L128-129/L178-179 accumulate/max 两块 TBUF 在函数首 Alloc、函数尾 Free——**跨整个 Process 循环持有**（省反复 Alloc 的开销，也把队列当普通缓冲用）。
- host L11-27：dim/input_shape/data_type/size 进 tiling；**L27 `SetBlockDim(8)` 但 kernel 无 blockIdx 分核**——8 核重复全算（§4.1#3）。

### 1.4 彳亍口巴 ReduceLogSumExp（op_kernel 381 行 / op_host 116 行）

三路径类 + host 资格链，是 5 份有效 RLSE 里**唯一把 DMA 对齐资格判定做进 host** 的。

- L6-67 `KernelReduceLogSumExp_1`（key1，interval==1 即末轴）：L23-27 逐 tile `CopyIn(DataCopyPad)→Compute`；Compute L37-57：fp16 `Cast→Exp→ReduceSum→Ln(1)→Cast 回→yGm.SetValue(offset, GetValue(0))`，fp32 直通同构——**标量结果 SetValue 直写 GM**（不走队列不走 DataCopyPad）。
- L68-201 `KernelReduceLogSumExp`（key2，interval>1 且大）：三层 repeat×loopCount×cycles，CopyIn L157-163 地址 `offset*cycles*interval + step*tileDataLenght + cycle*interval` 跨轴 strided；Compute L164-179 逐行 `Cast(fp16)→Exp→Add(yLocal)`；L180-185 CopyOut 按 processDataLenght DataCopyPad。fp32 分支 L176 `Add(yLocal, yLocal, xLocal.ReinterpretCast<float>())`。
- L202-358 `KernelReduceLogSumExp2`（key3，interval 小且对齐）：**整块装载**——InitBuffer 按 `tileDataLenght*interval`（L218-219），CopyIn L317-321 一次 DataCopy 连续块；Process L226-315 装载后 **lane 折叠**：L245-248 `for(i=1;i<tileDataLenght;i++) Add(tmp2, tmp2, tmp2[i*interval], interval)` 把 tileDataLenght 行折进第一行，L249 `Ln(tmp2,…,interval)`，L250 Cast→CopyOut。fp32 分支同构（L267-270）。loopCount==0 尾块分支 L277-314 复制同逻辑。
- host：L9 **host 读 axes** `GetData<int32_t>()[0]`；L14-25 repeat(轴前积)/cycles(轴长)/interval(轴后积) 三参数；**L27-47 资格链：interval==1→key1；`interval<=15872 && (interval*inputBytes)%32==0`→key3（整块装载要求 DMA 32B 对齐）；否则 key2**；L67 `SetBlockDim(1)`。

### 1.5 旺仔小Mantle ReduceLogSumExp（op_kernel 61 行 / op_host 117 行）

- **空壳**：Process L30-37 只有 `if(dataType==1 && dimension==3 && axes==-2){ /*注释掉的 while(true)*/ }`，无任何计算；Init L10-29 分了 7 块 Buffer（accumulate/temp/max Float + accumulate/temp Half）全是死配置。L32-35 注释里还留着 `while(true){printf}` 调试桩。
- host 完整（dtype/dimension/inputShape/dataSize 进 tiling，L61 SetBlockDim(coreNum)）——host 配好了枪，kernel 没装弹。

### 1.6 经常帮助跷家人 ReduceLogSumExp（=官方基底，172 行，详见 47 号 §1.9）

- 两族 `Compute()`（half L60-104）/`Compute32()`（L105-141），`if constexpr` 分派（L38-44）；逐输出×逐 tile，第一趟逐行 CopyIn 求 maxn（L75-83），第二趟**再逐行 CopyIn** 减 max、Exp、累加（L85-95）→Ln+Add（L96-97）；rank≤5 硬上限（L164-165）；tiling 全由 host 算好（L19-22），kernel 不自规划。我方 47 号已把它当对照锚逐行分析过，此处不重复。

### 1.7 354 reduce_log_sum_exp（op_kernel 1700 行 / op_host 344 行）——全库最精 RLSE

L9-11 公共常量：`blkEleNum=32/sizeof(DTYPE_X)`、`repEleNum=256/sizeof(DTYPE_X)`、**`padVal = half ? -65504 : -INFINITY`（L11）——dtype 化哨兵**（与我方 47 号 L40-48 同思路，但 float 用 -INFINITY 而非 -3.0e38）。

**KernelColwisePerLine（key1，shapeSizeZ>tileLenMin，逐线在线合并）**：
- Init L18-57：stride(轴后积)/interval=每输出占的 tile 数/tailLength/loopCnt 按核均分（L24-41 尾核偏移修正与把题做队 groupnorm host 同款公式）；L45-46 xGm/yGm 按核窗口 SetGlobalBuffer（**GM 窗口绑定而非算偏移**）；L48-55 五块 TBuf（in/out/res/tmp/tmp×2 for half/maxVal）。
- Process L59-85：`offset_in/out` 双游标推进；L63-84 外层逐输出 tile、内层 `for j<axisLength: CopyIn(offset_in+j*stride, len)→SumExp(j,len)`，然后 `Log(len)→CopyOut`；L80-83 `offset % interval == 0` 时 offset_in 跳过 stride*(axisLength-1)——**游标跨组推进无除法**。
- CopyIn L90-101：DataCopyPad（padParams{true,0,0,0} 补 0——**此处补 0 而非哨兵**，因为 sum 累加 0 无害）。
- CopyLen L102-112：`DataCopy(dst,src,len)` + 尾部 `Copy(dst[对齐段], src[对齐段], 余数, 1, {1,1,8,8})` 双段复制——**非对齐长度的 UB→UB 精确拷贝标准件**。
- SumExpInner(half) L113-129：**在线 (m,s) 合并链全向量化、零标量往返**——tmp2←旧max；`Max(maxVal, xLocal, maxVal)`；`Sub(x,maxVal)`；`Cast→Exp` 新段进 tmp[tileLength]；`Sub(tmp2, maxVal)`=旧max-新max；`Cast→Exp` 缩放因子进 tmp；**`FusedMulAdd(res, tmp, tmp[tileLength], len)` = res*exp(旧max-新max)+exp(新段)** 一条指令完成合并。fp32 版 L130-143 同构（FusedMulAdd(res,tmp,xLocal)）。
- SumExp L156-181：progress==0 首块 `CopyLen(maxVal,x)→Duplicate(res,1)`（res 初始=exp(0)，配 maxVal=首块 max，语义自洽）；后续走合并链；L177 注释 `//SumExpInner(xLocal,len)` 留着弃用调用。
- Log L191-199：`LogInner`（fp16 Cast→Ln / fp32 直 Ln）+ `Add(yLocal, yLocal, maxVal)` 加回 max，EnQue。

**KernelColwiseMultiLines（跨线批量装载版，key1 同类另一形态）**：
- L234-481。Init L238-277：itersIn（一次装载的行数）/itersOut（一次写出的行数）/origStride(真实行宽)/stride(补齐行宽)。
- CopyIn L315-326：**`DataCopyExtParams{iters, origStride*sizeof(X), 0, 0, 0}` 多 block 一次 DMA 搬 iters 行** + `DataCopyPadExtParams{true, 0, stride-origStride, 0}` 右侧补齐到 stride——**跨行批量 DMA+右补哨兵（0）一条指令**。
- ProcessInner L436-444：行数跨界处理（组边界跨越 iters 时 `LogSumExp(xLocal[itersUse*stride], iters-itersUse)` 拆两半）。
- Log L408-417：**输出摞批**——curItersOut 计数，yLocal[curItersOut*stride] 逐行落位，满 itersOut 才 EnQue 一次写出。
- SumExpFirst L347-361 / SumExpOthers L387-398 + RollingMulAdd L362-386：多行同时在线合并（Max 树→Sub/Exp→Sum→FusedMulAdd 滚动缩放）。

**KernelColwiseMultiBlocks（key2-6，宏生成三档 Inner）**：
- L542-580 `PROCESS(Key3,1)/PROCESS(Key5,2)/PROCESS(Key6,3)` 与 L582-633 `PROCESS(Key2,1)/PROCESS(Key4,3)` 两组宏，生成 InitKeyN/ProcessKeyN/ProcessWholeN/ProcessFirstN/ProcessOthersN——**宏复用三档数值策略的骨架**。
- SumExpInner1（stride>repEleNum）L666-682：Max 逐行树→逐行 Sub→**`Exp(src, src, this->stride*iters)` 一条指令对整块连续 Exp**（Sub 后整块连续，Exp 可整段）→SumInner1 逐行加。
- SumExpInner2（stride≤repEleNum 且 iters≤cnt=repEleNum/stride）L775-783：**repeat-stride 语法一条指令处理多行**——`Max(maxVal, src, maxVal, origStride, iters, {1,1,1,0,stride/blkEleNum,0})` repeatTimes=iters、srcRepStride=stride/blkEleNum，行间跨 repeat；Sub/Exp/Sum 同款。L767 注释"精度转换后不能超出repeat长度, cnt >= 2"。
- SumExpInner3（stride≤repEleNum 且 iters>cnt）L928-966：**mask 打包**——cnt 行塞进一个 256B repeat，GenMask L815-887 生成两段 uint64 位掩码（half 按 16bit 元素、fp32 按 32bit 元素复制原 stride 宽度 mask），`Max/Sub/Exp(…, mask, repCnt≤255, {…})`；L934 注释"需确保repCnt不能超过255"；L944-948 `cnt>1` 时 maxVal 折半归并+Copy 复制回填。
- SumOthersInner3 L967-1008：合并链同样 mask 化（Cast 交错进 src1 复用空间 L973 注释"节省空间，此处假定至少2个Repeat"）。
- ExpLocal1_test L734-760：**L733 注释"实测下来性能不行"**——被实测毙掉的 repeat-stride 方案，留在源码里当反面记录。

**KernelRowwiseMultiBlocks（key100-103，末轴/行内归约四档）**：
- L1186-1537。CopyIn L1261-1274：`DataCopyExtParams{iters, origStride*esz, 0, (stride-origStride)/blkEleNum, 0}`（srcGap 以 block 计）+ `DataCopyPadExtParams{true, 0, (stride-origStride)%blkEleNum, padVal}`——**padVal=-65504/-INF 哨兵补尾**（与 47 号我方 L389 思路同）。
- SumExpBlock（key100，origStride≤32）L1311-1324：`SetVectorMask<DTYPE_X>(mask[1], mask[0])` + `BlockReduceMax(maxVal, src, repCnt, mask, 1,1,8)` → `Brcb(tmp, maxVal, repCnt, {1,8})` 广播 → `Sub/Exp(src, mask, repCnt)` → `BlockReduceSum(dst, src, …)` → `ResetMask()`——**SetVectorMask 自定义掩码 + Block 级归约**，逐 32B 块出结果再树折。
- SumExpRepeat（key101，≤256）L1331-1355：`WholeReduceMax(maxVal, src, mask, iters, 1,1,8, ORDER_ONLY_VALUE)` 一次出 iters 行 max → `Sub(tmp,0,max)` → **逐行 `Adds(src[i*stride], src[i*stride], tmp.GetValue(i), mask, 1, …)` 标量广播减 max**（L1341-1345）→ Exp → WholeReduceSum。L1338 注释 `// TODO: MASK RESET??`。
- SumExpBR（key102，两级 Block→Repeat）L1356-1383：先逐行 `BlockReduceMax(tmp[repEleNum*i], src[stride*i], repCnt, mask, 1,1,8)` 压成块 max 数组，再 `WholeReduceMax(maxVal, tmp, mask2, iters,…)` 跨行折——**两级树**。
- SumExpRR（key103，大行）L1384-1422：同 RR 但 pad 段先 `Duplicate(src[offset+i*stride], padVal, padCnt)` 填哨兵（L1392-1396）、Exp 后填 0（L1414-1418）再归约——**pad 双填法**。
- Log L1423-1437：Ln→Add(max)→摞批写出（curItersOut 按 blkEleNum 对齐步进，curEleNum 记有效数）。
- CopyOut L1477-1512：**GatherMask 压缩**——尾块非对齐时（L1482 判 `curItersOut > blkEleNum && curEleNum != curItersOut`），half 用 `uint16 mask=(1<<itersIn)-1`、fp32 手工扩成 4 通道 mask，`GatherMask(yLocal, yLocal, tmp, false, 0, {1, repCnt, 8, 0}, rsvdCnt)` 把摞批里的有效标量抽成连续（L1484-1500）——L1481 注释"不对齐，尾块数据处理复杂，转换为连续"。

host（344 行）：
- L10-14 常量：GM 目标 512B 对齐、rep 256B、blk 32B；L29 `tileLenMin = 512*32/dataTypeSize`。
- **L34 host 读 axes** `*context->GetInputTensor(1)->GetData<int32_t>()`。
- L51-53 **`if (shapeSizeY==1)` 特判被 `if(false)` 替换，注释"why crash??"**——key200/KernelJustCopy 整条死路（§4.1#5）。
- L75-101 key1（Z 大）：`SetBlockDim(min(aivNum, shapeSizeZ/tileLenMin*shapeSizeX))`（L78-80 自适应缩核）；L82-86 **UB 预算公式 `tileLenMax = ubSize/aivNum/dataTypeSize` 再 `half /=12、fp32 /=8`**——按临时缓冲倍数留余量。
- L102-147 key2/3（Z 中）：stride 对齐 blk；itersOut 按 tileLenMin 摞批（L109-116）；itersMax 扣除 `itersOut*2*stride*esz + 3*stride*4` 再除 2/stride（L117）——**精确 UB 记账**；shapeSizeY>itersMax→key2（轴内分段）否则 key3（轴内整批）。
- L148-196 key4/5/6（Z 小）：同构分档，L175 `shapeSizeY*stride <= repAlignLen` → key5（一次 repeat 装下整组）否则 key6。
- L197-264 key100-103（Z==1 末轴）：按 shapeSizeY 四档 `blkAlignLen/repAlignLen/blk*rep/rep*rep`，itersMax 公式各档不同（L220/227/234/241）；L248-249 iters 对齐 blkAlignLen。
- **L272-302 InferShape 完整实现 keep_dims**：`keep_dims` 时 `AppendDim(1)` 且 `SetDimNum(原 rank)`，否则 `SetDimNum(rank-1)`——**15 份里唯一实现 keep_dims 语义的**。
- L303-308 InferDataType 输出=输入。

### 1.8 Nyquispei reduce_log_sum_exp（op_kernel 721 行 / op_host 174 行）

shape 特化 8 类（Broadcast 系命名，实为按 rank+axis 特化）：
- L7-66 key1（rank1）：整张量 `Exp→Add→ReduceSum(tmp1,tmp1,tmp2,shapeInf[1])→Ln(1)→DataCopy(Gm_y[0],y,16)`——16 元素覆盖写（同 U 的 32 元素 trick）。
- L67-164 key30（3维轴0）：tiling_length 按 dtype 分档（half 15840 / fp32 10576，L78-82）；L96-122 half 分支 `Cast→Exp→Add(tmp1)` 跨 c 累加→Ln→Cast 回→整 tile 写出；fp32 分支 L123-149 直通。**无 max-shift**。
- L165-253 key31（3维轴1）：tiling_length 由 host 传入（host L95-99 按 w 补齐 8）；逐 k(批)×i(高) 累加。
- L254-362 key32（3维轴2）：L303 `ReduceSum(tmp1,tmp1,tmp2,shapeInf[3])→Ln(1)` 标量化。
- L363-440 key40（4维轴0）：tiling_length=15872 定值；tiling_remain 尾块独立处理（L405-423）。**Exp 直接在 TYPE_X（half）上做**（L395）——fp16 溢出风险同 U FourDim。
- L441-505 key41（轴1）：tiling_length=256 定值。
- L506-574 key42（轴2）：三层循环 j×k×i，L539 地址五项拼。
- L575-654 key43（轴3）：L624-627 **`for(i=0;i<tiling_length;i++) sum += y(i)` 标量逐元素求和**——全库最慢求和写法；L628-633 Duplicate+Ln(1)+DataCopy(…,16) 覆盖写。
- host：L76-78 host 读 axes；L84 `*context->GetAttrs()->GetBool(false)`——`false` 即 0 当索引（可编译但可读性差）；L86-115 按 rank+axis 设 key，**全部 `SetBlockDim(1)`**；L50-53 还留 int8 分支（sizeofdatatype=1、NUM=12）但 OpDef L149 只注册 half/fp32——死配置。

### 1.9 白兰队 reduce_log_sum_exp（op_kernel 621 行 / op_host 104 行）

按 dataType(0=fp32/1=half) × dimension(1/3/4) × axis 三因子手工分支：
- Init L9-45：**kernel 侧读 axes**（L15-16 `axesGm(0)`）；SIZE=3968；fp16/half 双套队列（L21-32 预留 Float/Half 两套，fp32 分支用 Float 套）；L38-44 按 typeSize 算 workQueue 大小。
- half 路径全部 `DataCopy(tempHalfLocal)→Cast(tempFloatLocal, CAST_NONE)→Exp(fp32)→Add`（L68-79 / L116-131 / L165-178）——**升位累加**；fp32 路径直接在 DTYPE_Y 上 `Exp→Add`（L265-277）。
- 末轴（axes==2/-1 或 3/-1）走 `ReduceSum(accumulateLocal, tempFloatLocal, workLocal, inputShape[2])` 单行归约（L224-225 / L356-357 / L571-572）；非末轴走跨行累加（L100-145 / L250-289 / L386-456 / L493-541）。
- 每输出收尾 `Ln→Cast→EnQue/DeQue→GetValue(0)→DataCopy(yGm[…], accumulateHalfLocal, this->SIZE)`——**整 SIZE 写出覆盖法**（每标量结果带 3968 元素垃圾写）。
- L17 `AscendC::printf` 在 Init 里（调试残留，每核每次启动都打印）；host L46-50 std::cout 调试残留。
- host：不读 axes（axis 由 kernel 读）；L55 `SetBlockDim(8)` **同样无分核**（8 核重复全算）；keep_dims 注册未实现（InferShape L62-67 复制输入）。

### 1.10 把题做队 GroupNorm（op_kernel group_norm.cpp 25 行 + group_norm.h 324 行 / op_host 308 行）

**编译期模板特化型**：`template<typename T, int32_t tilingKey> class GroupNormKernel`（group_norm.h L16），tilingKey 是模板参数——三档路径编译期展开，运行期零分派。

- 归一化记法：`(N,C,H,W)→(batchSize=N*numGroups, dimSize=组内元素数)`（host L137-138）。
- **key1（dimSize==1）恒零快路**（h L32-46）：单元素组 mean=x、var=0 → 输出恒 `(x-x)/sqrt(0+eps)=0`——直接 `Duplicate(xTensor, 0)` 后整批 DataCopyPad 写 0，**连读 x 都省了**（AllocTensor 不 CopyIn）。
- key2（组整进 UB，h L47-56→Calculate L166-171→Compute1 L194-238）：
  - CopyIn L173-193：二维 DataCopyPad `copyParams{rows, cols*sizeof(T), (dimSize-cols)*sizeof(T), 0,0}` ——**一次 DMA 搬 rows×cols、行间跳 dimSize**（与 57 号 K313 同款）；L179-189 fp32 走 xQue、半精度走 yQue 再 Cast（CastInput L301-314）。
  - Compute1：L205 `WholeReduceSumImpl(meanTensor, inputTensor, rows, cols)`（L270-287：逐行 `ReduceSum(dst[i*8], src[i*alignTCols], workSpace, cols)`，dst 按 8 对齐槽位）→ L206 `Muls(meanTensor, -1/cols)` → L208-210 逐行 `Adds(inputTensor[i*alignTCols], …, meanTensor.GetValue(i*8), cols)`；L213-214 `Mul(tempTensor, inputTensor, inputTensor)→WholeReduceSumImpl(stdTensor,…)`（**两趟都在 UB 内，x 只读一次**）；L219-220 `Adds(stdTensor, eps)→Sqrt`；L225-231 逐行 `Muls(yTensor, …, 1.0f/stdTensor.GetValue(i*8))`；L232-234 半精度 `Cast(yTensor, CAST_ROUND)`。
- key3（dimSize 超 UB，h L57-101）：两趟扫描 + 标量合并——第一趟逐 tile `Compute2`（L240-251：`WholeReduceSumImpl(mean)→Mul 平方→WholeReduceSumImpl(var)`）把各 tile 的 sum/sum² 摞进 `meanSum/varSum` 数组（L73-74 `SetValue(j, resultTensor.GetValue(0/8))`，result[0] 存 sum、result[8] 存 varSum 双槽复用）；批末 L86-94 二级归约：`Muls(varSum, 1/dimSize)→WholeReduceSumImpl(varSum,1,num)→WholeReduceSumImpl(meanSum,1,num)→mean=GetValue/dimSize→varSum SetValue(0, var-mean²+eps)→Sqrt→std=1/GetValue(0)`；第二趟 L95-100 `NormalizeInput`（L253-268 重读 GM：Adds(negMean)→Muls(divStd)→Cast 写出）——**E[x²]-E[x]² 单趟矩 + 二级归约摞批**。
- host（GroupNormTiling 类封装 L34-244）：
  - L105-140 InitFromInput：校验 numChannels==C（L127-130）、C%numGroups==0（L132-135）——**属性一致性校验进 host**（全族唯一）。
  - L74-92 BaseTiling 核间分配：`formerCoreNum = batchSize % coreNum; tailBatchSize = batchSize/coreNum; formerBatchSize = tailBatchSize+1`（L78-80）——**前核多摊 1 组**的均衡切法（与 47 号我方 L1459-1465 等分不同）。
  - L147-168 SetTilingKeyMode：key1 dimSize==1；key2 `alignTDimSize < ubProcessNum/((BUFFER_NUM*2+2)*4)/16*16`；否则 key3 `ubProcessNum/(BUFFER_NUM*2*4)/16*16`——**按 UB 记账公式分档**。
  - L196 `coreNum = min(batchSize, GetCoreNumAiv())`——**按 batchSize 缩核**；L198 workspace 16MB（实际 kernel 未用）；L211 SetBlockDim(coreNum)。
  - L207 `OP_LOGD(_tilingContext->…)` 引用不存在的 `_tilingContext`——因 OP_LOGD 空宏 `{}` 吞掉实参才没编译报错（§4.2#6）。
- BUFFER_NUM=1（h L4）——单缓冲，靠 Compute1 内部屏障保序。

### 1.11 经常帮助跷家人 GroupNorm（op_kernel 155 行）

**Three-Pass 教科书式**（每输出组三趟读 GM）：
- Init L12-34：tileNum/tileDataNum/tailDataNum/patch(=组元素数)/eps 全由 host 传入；L20-24 in/out 队列 + indices32/work/mean/var/tmp 五块 TBuf（mean/var 各只 4 字节！）。
- Compute L56-127（每组）：**第一趟** L62-79 逐 tile `CopyIn→Cast(fp32)→ReduceSum→Add(mean,1)`——mean 是 1 元素 UB 张量做累加器（L60 `Muls(mean, 0.0f, 1)` 清零）；L78 `Muls(mean, 1.0f/patch)`；L79 `float meanVal = mean(0)` 取标量。**第二趟** L81-101：重读 GM `Adds(local32, -meanVal)→Mul→ReduceSum→Add(variance)`；L101 `varianceVal = variance(0)+eps`。**第三趟** L103-126：再读 GM `Adds(-meanVal)→Muls(1.0f/sqrt(varianceVal))→Cast(CAST_ROUND)→CopyOut`。
- L117 `1.0f / sqrt(varianceVal)`——**标量 sqrt + 标量除**（std::sqrt 设备端编译）。
- fp16/bf16 统一 Cast fp32 算、CAST_ROUND 回写（L68-71/L110-121）。

### 1.12 超人的小手子 GroupNorm（op_kernel 726 行 / op_host 194 行）—— 与天雷滚滚同骨架

3 个 dtype 类（float L8-232 / bf16 L234-436 / half L438-669）× key 1-9（dtype×rank）：

- **整组进 UB 版**（compute1 L70-107 fp32 / compute3 L297-338 bf16 / compute5 L499-540 half）：`DataCopyGM2UB(DataCopyPad 封装 L207-221)`→手动 `SetFlag/WaitFlag(MTE2_V)→ReduceSum(buf2)→Div(buf3, buf2, buf3(=len), 1)→mean=buf3(0)→Mul(buf2, buf1, buf1)→ReduceSum(buf4)→sum2→var=(sum2-len*mean²)/len（L90/L320/L522）`→归一化段 `Duplicate(mean)→Sub→Duplicate(eps)→Add→Sqrt(buf4)→Div(buf1, buf1, buf4)（L95-101）`→（half/bf16 `Cast(CAST_RINT)` 回 L332/L402/L534）→`V_MTE3→DataCopyUB2GM→MTE3_MTE2`。
  - **E[x²]-E[x]² 单趟矩**（x 只读一次），5 块 TBuf 流转，无 TQue 无双缓冲，全靠 SetFlag/WaitFlag 手排。
  - **Sqrt+Div 组合替代 Rsqrt**（L100-101 等）——归一化是 `Div(x, sqrt(var+eps))` 两步。
  - **eps 硬编码 1e-5**（L79/L132/L307/L354/L509/L566）——tiling 传来的 eps 被覆盖。
  - **affine 参数收下但零实现**（Init L14-15 收 affine，全文件无 weight/beta 输入）。
- **大组两趟 GM 版**（compute2 L109-206 fp32 / compute4 L340-410 bf16 / compute6 L542-643 half）：第一趟按 NN 行批（fp32 NN=8 / half NN=2 / bf16 NN=H）`DataCopyGM2UB→ReduceSum→Add(buf3,1)` 累 sum、`Mul→ReduceSum→Add(buf4,1)` 累 sum²（L135-153）；mean/var 标量算出（L154-157）后第二趟逐段 `Sub→Sqrt→Div→写出`（L179-204）。L159-178 整段注释着被弃用的"(x-mean)² 直累 var"两趟变体。
- host L10-138：dtype×dimN 设 key 1-9；attr 读 num_groups/num_channels/eps/affine（L117-121）；L133 `SetBlockDim(1)`；L190 `AddConfig("ascend910b").AddConfig("ascend310b")` 双平台。
- **天雷滚滚同构注**：天雷滚滚 kernel_op_fp32.cpp L58-92 compute1 与上述 compute1 逐段同构（Var 公式 L77 相同、SetFlag 序列 L68-91 相同）；其 key303/compute303（fp16 L98-183）对应超人的小手子 compute6。差异：天雷滚滚 eps 是成员初始化 1e-5（fp16 L207 `float eps = 1e-5;`）不做逐行覆盖；**天雷滚滚入口 group_norm.cpp L57-60 bf16 key203 的 Process203 调用被注释掉**——bf16 4 维（key203）进来后 Init 完直接空跑（§4.1#6）。

### 1.13 GDUFS_ZSYD GroupNorm（op_kernel 410 行）

三 dtype 类（fp32 L6-128 / half L130-244 / bf16 L246-386）**Three-Pass + 两级归约**：
- 每 tile `DataCopy→(Cast fp32)→ReduceSum→calcLocal.SetValue(i, GetValue(0))`（L40-50），tileNum 个标量摞进 calcLocal（对齐 8，L25-26），**L51 `ReduceSum(calcLocal, calcLocal, calcLocal, tileNumAlign)` 一条指令完成二级归约**→`mean=GetValue/blockLength`（L52）。
- var 趟同构（L53-70），`rstd = 1.0f / sqrt(var/blockLength + eps)`（L70/L198/L340）。
- 归一化趟逐 tile `Adds(-mean)→Muls(rstd)→(Cast)→写出`；fp32 尾块 L88-93 **标量循环 `xGm.GetValue→yGm.SetValue` 逐元素处理非对齐尾**（全库最贵的尾处理）；bf16 尾块改用 SetValue 把 pad 段清 0 再 ReduceSum（L285-287/L318-320）。
- fp32 类 in/out 队列 BUFFER_NUM=1（L23-24），bf16 类=2（L263-264）——同文件三种配置。

### 1.14 逻格创新 GroupNorm（op_kernel 228 行 / op_host 116 行）

- Three-Pass（Process L49-97），三函数分工：ComputeSum L133-153 / ComputeVar L155-179（`Adds(0-mean)→Mul→ReduceSum`）/ ComputeNorm L181-200（`Adds→Muls(reci_stdvar)→Cast(CAST_RINT)`）。
- L80-82 `var_eps = var+eps; stdvar = sqrt(var_eps); reci_stdvar = 1/stdvar`——**标量倒数而非向量 Rsqrt**。
- fp16/bf16 全部 Cast fp32 中转（QueueTmpX），CAST_NONE 进 CAST_RINT 出。
- CopyIn/CopyInTail 双路：对齐 tile 用 DataCopy、尾块用 DataCopyPad（L103-117）——与我方 47 号对齐双路 DMA 同思路。
- host：L13-17 attr 读法 `GetInt(0)`、`GetFloat(2)`（**eps 按属性序号 2 取**）；group_length = C/numGroups×∏(H,W)（L24-27）；L60 `SetBlockDim(1)`。
- L99-102 `RoundUp(a,b)` 实现是 `(a+b-1)/b`——名字叫 RoundUp 实为 CeilDiv（命名坑，未引发 bug 因调用处语义恰好是除）。

### 1.15 天雷滚滚 GroupNorm host（110 行）

- L15-18 N/C/H/W 按 dimN 提取；L20-43 dtype→key 101/103/201/203/301/303（dimN==4 加 2）；L45-47 channels_per_group=num_channels/num_groups；L57 `SetBlockDim(1)`。
- **未读 tiling.h 与 bf16/其余 kernel 细节（193/202 行只抽读 fp32 与 fp16 主干），标注为部分读取**。

---

## 二、好在哪里（可学）

1. **354 的在线 (m,s) 合并链全向量化**（kernel L113-129 half / L130-143 fp32）：`Max→Sub→Cast/Exp→Sub(旧max-新max)→Cast/Exp→FusedMulAdd(res, 缩放因子, 新段)` 一条 FusedMulAdd 完成"旧和缩放+新段累加"，**收尾零 GetValue、零标量往返**——这是 15 份里唯一把 max-shift 合并做到每 tile 零标量交互的实现。我方 47 号 4.6#1 列的"每输出 2 次标量往返"问题，354 有现成解。
2. **354 的 repeat-stride 多行一指令**（L775-783 Inner2）：`Max(maxVal, src, maxVal, origStride, iters, {1,1,1,0,stride/blkEleNum,0})` 用 repeatTimes=行数 + srcRepStride=行距/块元素数，一次指令横扫多行 max——把"逐行循环"折叠成"一条 repeat 链"。
3. **354 的 mask 打包窄行**（L815-887 GenMask + L928-966 Inner3）：stride<256B 时把 cnt=repEleNum/stride 行塞进一个 repeat，GenMask 生成重复位掩码喂 `Max/Sub/Exp(…,mask,repCnt)`——窄行归约的带宽利用率拉满，且 L934 明确注释 repCnt≤255 上限。
4. **354 的跨行批量 DMA**（L315-326 MultiLines）：`DataCopyExtParams{iters, origStride*esz, 0,0,0}` 一次搬 iters 行 + `DataCopyPadExtParams{true,0,stride-origStride,0}` 右补——跨轴装载一条 DMA（57 号 K313 的 RLSE 版）。
5. **354 的 GM 窗口绑定**（L45-46 PerLine Init）：`xGm.SetGlobalBuffer(x + 窗口基址, 窗口长)`——核间分片用 GlobalTensor 窗口表达，Process 内地址全是局部偏移，无一处全局偏移加法。
6. **354 host 的 keep_dims 完整 InferShape**（L272-302）：keep_dims 真→AppendDim(1)+保持 rank；假→SetDimNum(rank-1)。15 份唯一实现，且是 47 号 audit #8（keep_dims 全链断头）的现成答案。
7. **354 host 的 UB 精确记账**（L82-86 tileLenMax half/12 fp32/8；L117 `itersMax = (ubSize/aivNum - itersOut*2*stride*esz - 3*stride*4)/esz/2/stride`）：把 out 摞批、res/maxVal/tmp 各缓冲的精确字节数扣出来再定每核行数——我方 47 号 InitBuffer 是拍常量。
8. **把题做队 groupnorm 的编译期 tilingKey 模板**（h L16 `template<typename T, int32_t tilingKey>`）：三档路径编译期展开，运行期零分支；key1 恒零快路（L32-46）连读输入都省。
9. **把题做队的二维 DataCopyPad**（h L177 `copyParams{rows, cols*esz, (dimSize-cols)*esz, 0,0}`）：rows×cols 行跳搬运 + Compute1 全程 UB 内两趟（L205-220）——x 读一次 GM 完成 mean+var+归一化。
10. **把题做队 host 的属性一致性校验**（L127-135 numChannels==C、C%numGroups==0 返回 GRAPH_FAILED）与**缩核**（L196 coreNum=min(batchSize, AIV)）。
11. **超人的小手子/天雷滚滚的手排流水**（超人的小手子 L81-106：MTE2_V→V_MTE3→MTE3_MTE2 三对 SetFlag/WaitFlag）：TBuf+显式事件替代 TQue 队列，流水线可见可控——小规模算子（每组一次搬一次算）比队列更省 UB。
12. **GDUFS_ZSYD 的两级标量归约**（L40-52）：每 tile ReduceSum 出标量→SetValue 进对齐数组→一条 ReduceSum 收总——避免长向量单次 ReduceSum 的 repeat 串行。
13. **354 的 CopyLen 双段复制**（L102-112）：DataCopy 整段 + 尾部 `Copy(dst[对齐段], src[对齐段], 余数, 1, {1,1,8,8})`——非对齐 UB→UB 精确拷贝标准件（我方 MergeLanes 类操作可参考）。
14. **354 的实测毙案留痕**（L733 `// 实测下来性能不行` + ExpLocal1_test 整段保留）：把失败实验留在代码里注明原因——与我方 47 号"切列慢 3.5x"注释同风格。
15. **354 的 padVal 哨兵 dtype 化**（L11 `half?-65504:-INFINITY`）：fp32 用 -INF 让 Max 免疫 pad 段（比 -3.0e38 更语义正确）。

---

## 三、不容易想到的

1. **host 能读 axes 数据**：Tangefly host L112-114、U host L17-21、彳亍口巴 host L9、354 host L34、Nyquispei host L76-78——五家公开实现全部在 TilingFunc 里 `GetInputTensor(1)->GetData<int32_t>()[0]` 直接读轴号，并且是 S5 获奖提交。我方 47 号 host L5-7 注释"axes 是运行时 int32 设备张量，host 不可读"的前提**在这套评测框架下不成立**（至少 axes 只有几个 int、data 在 host 侧可见）。这直接解锁：keep_dims/输出 shape 修正、host 资格判定、Rk/Ck/Ik/PK/G 上移 host。
2. **kernel 也能读 axes**：只有我 L14-15、白兰队 L15-16 用 `axesGm(0)` 在设备侧读——与我方 47 号 Init L184-195 从 GM 逐个 GetValue 相同。两条路都有人走，host 读更省（axes 无需拷给 kernel）。
3. **标量结果的大块覆盖写**：U L54 `DataCopy(Gm_y[0], y, tileLength)`、只有我 L101 `DataCopy(yGM[k], accumulate, 32)`、U L536 `DataCopy(Gm_y[bo],y,16)`、Nyquispei L311 `DataCopy(Gm_y[j], y, 16)`、白兰队 L89 `DataCopy(yGm[0], accumulateHalfLocal, SIZE)`——DataCopy 有 32B 最小长度限制，解法不是 DataCopyPad 而是故意写满最小粒度、靠后续迭代覆盖垃圾段。**最后一个输出会越界写**（白兰队写 SIZE、U 写 16），靠输出张量尾部恰好有空间或对 GM 尾部无害才成立。
4. **E[x²]-E[x]² 单趟矩在 groupnorm 里是主流**（6 份里 3 份：超人的小手子 L90、天雷滚滚 L77、把题做队 key3 L92）：代价是减法消去误差（var 小时相对误差放大），S6 评测数据下够用；Three-Pass（x-mean 平方差，经常帮助跷家人/逻格/GDUFS）精度最稳但 x 读三遍。**没有一份用 Welford**。
5. **全族零 Rsqrt**：归一化的除法根号有三种写法——Sqrt+Div 两向量指令（超人的小手子 L100-101、天雷滚滚 L87-88）、标量 `1.0f/sqrt()`（GDUFS L70、经常帮助跷家人 L117、逻格 L82）、向量 `Muls(x, 1/std)`（把题做队 h L227 先标量求 1/std 再广播）。**没有一份调 Rsqrt 接口**——R10 的"获奖包零用 Rsqrt"在本族再次成立，替代方案是"标量倒数 + 向量 Muls"，一次标量往返换掉整条 Div。
6. **repeat-stride 语法处理"行距"是窄行归约的钥匙**（354 Inner2/Inner3、Rowwise 四档）：`{1,1,1,srcRepStride,dstRepStride,0}` 里 stride 以"块元素数"计（stride/blkEleNum），且 repCnt≤255（L934）——255 上限靠外层再分段（L938-941 `repCnt/255` 循环）。
7. **SetVectorMask + BlockReduceMax/Sum**（354 L1311-1324）：先 `SetVectorMask(mask[1],mask[0])` 设自定义掩码再调 Block 级归约，`ResetMask()` 收尾——掩码是全局状态不是参数默认，忘 Reset 会污染后续调用（354 自己在 L1338 留 `// TODO: MASK RESET??`）。
8. **GatherMask 压缩摞批输出**（354 L1481-1500）：非对齐标量摞进对齐槽位后，用 GatherMask 按掩码抽成连续再 DataCopyPad——"先对齐写、后压缩读"的输出整形套路。
9. **把题做队的双槽 result 复用**（h L71-74 注释"result[0] 存sumTensor result[8]存varSum"）：一次 Compute2 同时产出 sum 和 sum²，用 [0]/[8] 两个 8 对齐槽位分别落——ReduceSum dst 必须按块对齐，双槽是最省的排布。
10. **key 编号即资格链**（彳亍口巴 host L27-47）：`interval*inputBytes % 32 == 0` 这种 DMA 对齐资格判定放在 host 设 key——kernel 三类各只管一种形态，对齐性由 host 保证。我方 47 号把形态判定全放 kernel BuildPlan，资格链上移 host 后 kernel 更薄。
11. **groupnorm 的组维重排视点统一**：6 份全部把 (N,C,H,W) 折成 (N*numGroups, 组内元素数) 一维组序列（把题做队 host L137-138 最明确），归一化变成"逐行 LayerNorm"——GroupNorm 的实现难度由此坍缩成"行归约 + 广播缩放"。

---

## 四、容易想错的

### 4.1 这份代码自己写坏的（反面实锤）

| # | 位置 | 问题 |
|---|---|---|
| 1 | Tangefly kernel L314-318 | axis==末轴时 host 设 tiling key 2/3（host L155/L163），kernel 对应分支**空体**——末轴归约静默不产出，测试必挂；两个分支的 tiling 计算（L132-192）白做 |
| 2 | U host L94-95 + kernel 全部类 | `SetBlockDim(min(aivNum, total/block_size))` 自适应多核，但 shape 特化 kernel（ThreeDim/FourDim 八个类）**无任何 GetBlockIdx 偏移**——多核时全体重复算全量、重复写同一输出。aivNum>1 时性能=1 核还多付启动成本 |
| 3 | 只有我 host L27 + kernel 全文 | `SetBlockDim(8)` 同样零分核——8 核重复全算 |
| 4 | 白兰队 host L55 | `SetBlockDim(8)` 同病 |
| 5 | 旺仔 kernel L30-37 | Process 空壳（if 空体），host 配置齐全但 kernel 无计算——提交即无效 |
| 6 | 天雷滚滚 entry L57-60 | bf16 key203 的 `Process203()` 调用被注释掉——bf16 4 维输入 Init 完空跑 |
| 7 | U L156 / L230 | padding 公式 `tileLength % 16 ? 16 : 0`——想写 `16-(x%16)` 写成 `16`，x%16=k(k≠0) 时得 x+16 仍不对齐（1+16=17，17%16=1），补齐完全无效；R2 的 `%8` 版（L230）同病 |
| 8 | 只有我 L74/L87 | 末轴路径 Exp 在**输入 dtype（half）域**做（temp 是 DTYPE_Y=half），x>11.09 溢出；且无 max-shift——同文件高轴路径有完整 max-shift（L138-169），精度处理自相矛盾 |
| 9 | U L321/L378 + Nyquispei L395 等 | FourDim_R0/R1、Broadcast_4_x 在 TYPE_X(half) 上直接 Exp——同病，且这几条路径连升位都没有 |
| 10 | Tangefly L122-123 vs L266-271 | tiling 里 yShape[axis]=1（keep_dims=true 语义）而 InferShape 复制输入 shape——输出 buffer 大小与实际写区域不一致，靠评测宽松才没爆 |
| 11 | 超人的小手子 L79/L132/L307/L354/L509/L566 | `eps = 1e-5` 硬编码覆盖 tiling 传参——题面改 eps 即错 |
| 12 | 超人的小手子 全文件 | affine 属性收下零实现（无 weight/beta 输入）——affine=true 的用例必错 |
| 13 | 354 host L51-53 | `if (shapeSizeY==1)` 因 crash 被替换成 `if(false)`，注释"why crash??"——问题没定位，整条 key200/KernelJustCopy（kernel L1539-1608）变死码；**用 if(false) 探针是对的，但 crash 根因没查** |
| 14 | 354 host L98/L144/L193/L261 | tiling 热路径里留 4 处 `printf`（"shape1 %u" 等）——每次 tiling 调用都打；白兰队 host L46-50 std::cout 同病；白兰队 kernel L17 AscendC::printf 在 Init 里每核每次启动都打 |
| 15 | Nyquispei L624-627 | `for(i=0;i<tiling_length;i++) sum += y(i)` 标量逐元素求和——全库最慢写法（对比 GDUFS L51 一条 ReduceSum） |
| 16 | Nyquispei host L50-53 | int8 分支配置（sizeofdatatype=1、NUM=12）但 OpDef 只注册 half/fp32——死配置误导维护者 |
| 17 | 逻格创新 L99-102 | `RoundUp(a,b)` 实现是 `(a+b-1)/b`（CeilDiv）——命名与语义反了，调用处恰好当除法用才没炸 |
| 18 | 把题做队 host L207 | `OP_LOGD(_tilingContext->…)` 引用不存在的 `_tilingContext`——空宏 `{}` 吞掉实参才编译通过；宏一恢复真打印立即编译错 |
| 19 | 354 L414/L1086 | `Log` 里 `Add(yLocal…)` 前用 `\t` 缩进混排（L413/L1086 行首 tab+空格混用）——纯风格问题但提示手改痕迹多；另 L177 `//SumExpInner(xLocal,len)` 弃用调用留痕 |

### 4.2 读者容易踩的坑

1. **max-shift 不是免费的**：354 的合并链每 tile 要 2 次 Cast/Exp + FusedMulAdd（约 5 条指令/元素）；Tangefly/彳亍口巴/Nyquispei/白兰队直接 Exp+Add（1-2 条/元素）+fp16 升位。评测数据范围温和时"无 max-shift + fp32 升位"更快——**先测数据范围再决定上不上 max-shift**；fp16 输入无论如何要升位或 max-shift 二选一（half 域 Exp 在 11.09 就爆）。
2. **fp16 累加溢出三道门**：Exp 域（x>11.09）、累加和域（axes_size 大时 sum>65504）、Ln 输入域——升位 fp32 累加只解决后两道，第一道必须 max-shift（354/只有我）或保证 |x|<11（其余各家赌评测数据）。
3. **DataCopy 最小 32B 粒度**：标量输出写回必然带垃圾段——DataCopyPad（彳亍口巴 L47 yGm.SetValue 直写、354 CopyOut L201-211）是正路，"写满最小粒度靠覆盖"（U/只有我/Nyquispei/白兰队）是赌运气，最后一个输出的垃圾段会出界。
4. **E[x²]-E[x]² 的消去误差**：组内 var≪mean² 时（如数据近乎常数）fp32 也可能出负 var——把题做队 key3 L92 `varSum - mean*mean + eps` 靠 eps 兜底变正，但若 eps 也兜不住（mean² 误差>eps）Sqrt 出 NaN。评测数据有病态组时换 Three-Pass。
5. **SetBlockDim 与 kernel 分核必须成对**：公开 15 份里 4 份（U/只有我/白兰队/超人的小手子/天雷滚滚）SetBlockDim>1 而 kernel 零分核——重复计算不报错，性能白亏。我方 47 号 5.2 节"空核治理缺失"是同一审计点。
6. **掩码全局状态**：SetVectorMask 后必须 ResetMask（354 L1323），否则后续普通接口按自定义掩码执行——354 自己都留 TODO。
7. **repeat-stride 参数单位是"块元素数"**：`{1,1,1,repStride,…}` 里的 stride 要除以 blkEleNum（32B/元素大小），写元素数会越 repeat 边界；repCnt≤255 忘分段会静默截断。
8. **InferShape 与 tiling 的输出形状必须同源**：Tangefly 两处不一致（#10）；正确姿势只有 354 一家（host L272-302 在 InferShape 里读 axes 算真输出 shape）。
9. **宏调试是双刃剑**：把题做队 OP_LOGD 空宏吞实参掩盖了幽灵成员（#18）；裁剪调试宏时要全量编译验证或删调用点。
10. **groupnorm 的 H/W 折叠视点**：超人的小手子 compute1 的 `len = channels_per_group*H`（L77）隐含 W 被折叠进"组内步长"——读者容易以为 len 漏了 W；实际 host 按 dimN 分 key，W 的角色在各 key 不同（key3 才显式用 W）。跨队对照时先对齐各自的折叠约定再比行号。

---

## 五、横向对比表 + 对我方 2349 的直接行动清单

### 5.1 横向对比表

| 维度 | Tangefly | U | 只有我 | 彳亍口巴 | 354 | Nyquispei | 白兰队 | 官方基底 |
|---|---|---|---|---|---|---|---|---|
| max-shift | 无 | 无 | **高轴有** | 无 | **全程向量化** | 无 | 无 | 有（两趟逐行） |
| fp16 策略 | Cast→fp32 | Cast→fp32（4维裸 half） | half 域直算 | Cast→fp32 | fp16 哨兵+在线合并 | 3_x 升位/4_x 裸 half | Cast→fp32 | half 域两趟 |
| 收尾标量往返 | 无（Ln 整 tile） | 无 | Ln(32)+整写 | SetValue 直写 | **零**（FusedMulAdd 链） | 逐元素循环（4_3） | GetValue+整写 | 每输出 0 次（Ln 整 tile） |
| 多行/窄行优化 | 无 | 无 | 无 | **整块装载+lane 折叠** | repeat-stride+mask 打包 | 无 | 无 | 无 |
| host 读 axes | ✓L112 | ✓L17 | kernel 读 | ✓L9 | ✓L34 | ✓L76 | kernel 读 | host 全算 |
| keep_dims | 假实现 | 未实现 | 未实现 | 未实现 | **完整** | 未实现 | 未实现 | 未实现 |
| 分核 | 1 核 | 自适应但**无偏移** | 8 核**无偏移** | 1 核 | **自适应+真分核** | 1 核 | 8 核**无偏移** | host 定 |
| 资格判定位置 | kernel key | host 按 rank | kernel 分支 | **host 对齐链** | **host 七路树** | host 按 rank | kernel 分支 | host 全算 |
| 输出 shape 正确性 | 两处不一致 | InferShape 复制 | 复制 | 复制 | **正确** | 复制 | 复制 | 官方定 |

groupnorm 横向（简表）：

| 维度 | 超人的小手子/天雷滚滚 | 把题做队 | 经常帮助跷家人 | 逻格创新 | GDUFS_ZSYD |
|---|---|---|---|---|---|
| mean/var 算法 | E[x²]-E[x]² 单趟矩 | key2 单趟 UB 两遍 / key3 单趟矩+二级归约 | Three-Pass | Three-Pass | Three-Pass+两级标量归约 |
| RSQRT 替代 | Sqrt+Div | 标量 1/std→Muls | 标量 1/sqrt | 标量 1/sqrt | 标量 1/sqrt |
| 半精度 | Cast fp32 全程 | CastInput 分层 | Cast fp32 | Cast fp32 | Cast fp32 |
| 分核 | 1 核 | **min(batchSize,AIV) 真分核** | host 定（未读 tiling.h） | 1 核 | host 定 |
| 流水组织 | TBuf+手排 SetFlag | TQue+PipeBarrier | TQue 双缓冲 | TQue 单缓冲 | TQue 混配 |
| eps/affine | eps 硬编码、affine 未实现 | eps 进 tiling、affine 未实现 | eps 进 tiling | eps 进 tiling | eps 进 tiling |

### 5.2 对我方 2349 的直接行动清单（每条：公开实现行号 → 我方缺什么 → 预期收益）

我方主文件现状见 47 号：host 躺平（恒满核、5 个断头字段、keep_dims 全链断）、kernel 六条死路径、收尾段每输出 2 次标量往返、L1488/L1545 语法死结。以下按预期收益排序：

1. **【最高优先】host 读 axes + keep_dims InferShape**：354 host L34（`*GetInputTensor(1)->GetData<int32_t>()`）+ L272-302（InferShape 按 keep_dims 造输出 shape）；旁证 Tangefly L112-114、U L17-21、彳亍口巴 L9、Nyquispei L76-78 → 我方 tiling L5-7 注释宣称"host 不可读 axes"、infershape L29 `*output_shape=*in_shape` 直接复制（47 号 audit #8/#9）→ **直接修好 audit #8（keep_dims 全链断头）与 audit #9（0 维输出 shape），并解锁第 2/3 条的全部 host 侧改造**。若框架实测确实读不到（不同赛题 host 数据可见性可能不同），退路是 354 式"kernel 读 axes + InferShape 按 attr 保守推导"。
2. **收尾零标量往返（在线合并链）**：354 kernel L113-129/L130-143（Max→Sub→Cast/Exp→FusedMulAdd(res, 缩放, 新段)）→ 我方 RunCaseABig L733-744 每输出 ReduceMax→SyncVS→GetValue + ReduceSum→Ln→Adds→SyncVS→GetValue 两轮（47 号 4.6#1）、RunCaseABatched L657-660 stg.SetValue ×2n → **每输出省 2 次标量往返 + 摞批 SetValue 全链**；RunCaseABig/Batched 两条主路径可整体替换收尾段，预期省掉全部 SyncVS/SyncSV 收尾对（47 号全文 20 处同步的大头）。
3. **形态判定上移 host（资格链）**：彳亍口巴 host L27-47（interval 对齐资格链设 key1/2/3）+ 354 host L75-264（shapeSizeZ 七路树）→ 我方分派全在 kernel Process L1458-1547、host 只写 dims（tiling L144-146）→ host 算好 Rk/I/PK/G（host 读 axes 后全部可算）与 path key 传下去，**kernel 的 BuildPlan（L200-266）瘦身成纯校验**；同时 host 可做缩核资格（354 L78-80 `min(aivNum, 组数)`、把题做队 groupnorm host L196 `min(batchSize, AIV)`）——修掉我方"恒满核"差距（47 号 §5 对照表第 4 行）。
4. **窄行 mask 打包**：354 L815-887 GenMask + L928-966 SumExpInner3（cnt 行塞一个 repeat，repCnt≤255）→ 我方 RunCaseABatched 的 rows 上限 32（L624-627）与 lane 布局 [RN=32][64] → 窄 Ck 组（Ck≤128 half）可用 mask 打包把多输出并进一个 repeat，**收尾连 SetValue 都不用**（直接 ReduceMax/Sum 出整批）。
5. **repeat-stride 多行一指令**：354 L775-783 Inner2 → 我方 RunCaseARow 死码里的 mask 化归约（47 号 L537-544，思想同源但没接 repeat-stride 参数）→ 复活 RunCaseARow 时按 354 的 `{1,1,1,stride/blkEleNum,0}` 参数化，**一次指令横扫多行 max/sum**，配合 Brcb 广播零 GetValue。
6. **SetVectorMask+Block 归约处理末轴**：354 L1311-1324（BlockReduceMax/Brcb/Sub/Exp/BlockReduceSum）与 L1356-1383 两级 BR → 我方 RunCaseBWideOne 的 lane 重映射 + 折半树（L1056-1148，全文件最烧脑段）→ 末轴归约可换成"Block 两级树"，**代码量减半且免 Lw 2 的幂约束**（47 号 §3#5 的雷直接拆除）。
7. **GatherMask 输出压缩**：354 L1477-1512 → 我方 OUT_STAGE 摞批写出（L34、L746-753）的对齐死结 → 摞批后一次 GatherMask 抽有效标量再 DataCopyPad，**省掉 stg.SetValue 逐个落位的 6 处**（47 号 4.6#4）。
8. **UB 精确记账公式**：354 host L82-86（half/12、fp32/8）+ L117（itersMax 扣除式）→ 我方 IN_TILE=2048 等拍脑袋常量（47 号 L29-37）→ 换成按 aivNum 与缓冲倍数推导，**大 shape 时 tile 更大、小 shape 不溢 UB**。
9. **CopyLen 双段精确拷贝**：354 L102-112 → 我方 MergeLanes L474（死）与各处 UB→UB 拷贝（47 号 4.6#2 共 15+ 处 DataCopy）→ 非对齐段用 `Copy(dst[对齐], src[对齐], 余数, 1, {1,1,8,8})` 精确收尾，**避免整块重拷**。
10. **padVal 哨兵升级**：354 L11（float 用 -INFINITY）→ 我方 SentValue fp32 用 -3.0e38（47 号 L38/L40-48）→ -INF 在 Max/Exp 语义下无边界歧义，**改一行**。
11. **反面吸收（不抄这四家的错）**：U L156/L230 padding 公式错（§4.1#7）——我方 effTile 对齐计算（L1371-1376）自检一遍 `x+a-(x%a)` 类表达式；只有我 L74 half 域 Exp（§4.1#8）——我方两趟分支（L1297-1320）确认 Exp 全在 fp32 域；Tangefly key2/3 空体（§4.1#1）——我方 6 条死路径要么接线要么删除，别留"host 配了 kernel 没接"的断链；把题做队 host L207 幽灵成员（§4.1#18）——我方空宏检查。
12. **Welford 不必补**：全族零 Welford、零 Rsqrt（§3#4/#5）——我方若在 2349 里计划上 Welford/Rsqrt，先过实测；groupnorm 侧 RSQRT 替代的标准件是"标量 1/sqrt + 向量 Muls"（GDUFS L70 + 经常帮助跷家人 L117）。

### 5.3 实测数字注释（抄原文）

- 354 kernel L733：`// 实测下来性能不行`（ExpLocal1_test 的 repeat-stride 全宽方案被毙）。
- 354 host L51：`// why crash??`（shapeSizeY==1 特判 crash 后改 if(false)，根因未查）。
- 354 kernel L934：`// 需确保repCnt不能超过255`。
- 354 kernel L767/L791：`// 精度转换后不能超出repeat长度, cnt >= 2`。
- 354 kernel L973：`// 节省空间，此处假定至少2个Repeat`。
- 354 kernel L1481：`// 不对齐，尾块数据处理复杂，转换为连续`。
- 354 kernel L1169/L1522：`// TODO: tmpBuf是否会影响并发？？`（作者自己也不确定的共享 TBuf 并发疑点）。
- 354 kernel L1338：`// TODO: MASK RESET??`。
- 只有我 kernel L20：`// this->SIZE = 3968; // 每个block处理的元素数量`。
- 只有我 kernel L110：`// high轴情况. 不使用归约, 而是采用累加. 更低的维度视为展平成向量…`。
- 彳亍口巴 host（无注释实测数字）；旺仔 kernel L32-35：注释掉的 `while(true){printf("terst\n")}` 死循环调试桩。

> 本文档行号均为各队本地文件行号（Read 工具行号，与文件物理行一致）。47 号引用见 `逐行对照_大佬代码/47_我方RLSE_2349主文件逐行.md`。
