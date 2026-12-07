# 62 · linspace / expand / replicationpad2d / splineconv / solve / lstsq 六小族对照注释

> 子代理 k62 · 2026-11-17。任务清单中 splineconv/solve/lstsq 三组 op 未在 `_算子族任务清单.json` 中（仅 linspace/expand/replicationpad2d 三组在册），按队名在 `官方参考/elec-ops-inspection/2026_elec_operator_competition/preliminary/submissioins/` 下定位补齐：splineconv 5 份、solve 5 份、lstsq 4 份，与任务口径一致。全部 23 路径有效，0 失效。
>
> md5 聚类（`tr -d '\r'` 归一后）：231 个 cpp/h 文件中仅 ReplicationPad2d 的 build_out/CPack 构建产物互为同源副本（4 组：autogen aclnn 头 49 行 ×2、op_proto.h 17 行 ×2、CMakeCompilerId.cpp 791 行 ×2、ascend310b 二进制目录下 kernel 472 行 ×2），已归并不计；**6 族 23 份真实源码全部独立实现，无跨仓库同源副本**。
>
> 总量预警：实际全量约 5.4 万行，远超预估 1.2 万（XDU lstsq 单份即 14,054 行）。按指示优先级读完 linspace/expand/replicationpad2d 全量（约 5,600 行），splineconv/solve/lstsq 读完小份+各份主干/分派/计划文件（jnu 4407 与 xjtu 2448 的支线头文件、njust 5855 中段、XDU 74 文件中 60+ 未逐行，**详见 1.23 节"未读清单"**），实际逐行读取约 14,300 行。

---

## 一、实现方式（每份一小节，行号均为各队本地行号）

### 1.1 linspace · TITR/JS_Template3（292 行，ascend310b）

- host `op_host/lin_space.cpp` L8-73：TilingFunc 计算三输入最大 shapeSize 为 total_length（L28-31），L33-36 按输入元素数判广播；按 dtype 给 `sizeofdatatype` 和 UB 段数 NUM（int8→8、int32→8、fp16→6、其余→6，L39-53）。
- **L59 `aivNum = 1;`** —— 计算了 core_size/core_remain 却强制单核（反面：L60-61 的分核参数成死配置）。
- L76-82 InferShape：`*y_shape = *x1_shape`（start 的 shape 直接当输出 shape）。
- L85-116 OpDef：start/stop 支持 fp32/int8/uint8/int32/int16/fp16/bf16，num_axes 固定 int32；L112 只挂 ascend310b。
- kernel `op_kernel/lin_space.cpp` L7-153：单类 `KernelLinSpace_Broadcast`，`if constexpr` 按 T 分 7 个 dtype 分支（L45-139），每分支都是"标量算 step（Sub→Duplicate(num-1)→Div）→ 标量循环 `Muls(j)→Adds(start)`→逐元素写 GM"（如 L52-56 fp32 分支）。
- **L110 int8 分支与 L128 uint8 分支 `fp32X2 = static_cast<float>(tmp1hf(0))`——X2 应取 `tmp2hf`（stop），写成 start 自己**，即 step=(start−start)/(num−1)=0，整条序列全为 start（写坏实锤）。
- int8/uint8 用 half 中转（L104-107 Cast 到 `tmp1hf/tmp2hf`），int16 走 int32→float（L87-90），bf16 走 bf16→fp32（L57-64）。
- TBuf 全用 `1 * sizeof(...)` 单元素缓冲（L17-29），无队列无 DMA，全程标量。

### 1.2 linspace · Tangefly（713 行，ascend310b）

- 自建宏框架 `op_kernel/kernel_inc.h`（ALLOC/ENQUE/DEQUE/FREE/GET/SET_GLOBAL/INIT_QUEUE_2/INIT_BUFF_N/CAST/TREAT_AS），host `host_inc.h` 提供 printDebugInfo/getOutputShape/getTilingInfo 模板工具。
- host `op_host/lin_space.cpp` L7-44：**`context->SetBlockDim(1)`（L8）单核**；L19-33 按 dtype 算每迭代字节数 SizePerIt（i8/i16/i32→2×dt、fp32→4×dt、fp16/bf16→2×dt+4、u8→8×dt），L36 `getTilingInfo(buffSize, yLength, dtSize, 512, 32)` 出 tileLength/tileNumber/reminder 三元组，L17 `SetTilingKey(1)` 单 key。
- kernel L3-209：按 TilingKey 分 4 个模板特化类（TK1 内再按 dtype 编译期分派 L215-224）：
  - TK1/fp32（L5-42）：`calc()` 标量 SetValue 循环 `output.SetValue(i, (init+i)*mulVal + start)`（L13-15），`copyUB2GM` DataCopy 出 UB；exec 里 `mulVal=(stop-start)/(step-1)` 标量预算（L31）。
  - TK1/int 类（L44-81）：同构，`(init + i*float(1.0))*mulVal + start`，float 提升防整型截断。
  - TK1/fp16/bf16（L83-160）：**start/stop 先 SetValue 进 UB 再 `Cast(f32_1, f16_1, CAST_NONE, 1)` 走向量通路转 fp32**（L129-134）；`TREAT_AS(int32_t)` 把 f32 槽当 int32 写 step-1 再 CAST_ROUND 转 fp32（L139-142，作者留 TODO）；标量↔向量间用 `TQueSync<PIPE_S,PIPE_V>`/`<PIPE_V,PIPE_S>` 成对同步（L98-100、L123-148 共 6 对）。
  - TK1/uint8（L162-208）：fp32→half→uint8 双段 `CAST_FLOOR`（L178-179）。
- 输出全程走 VECOUT 队列+DataCopy，tile 化（exec L30-41/69-79）。

### 1.3 linspace · grip_lab（370 行，ascend310b）

- host L8-89：L13 `context->GetInputTensor(2)->GetData<int32_t>()` **host 侧直接读 num_axes 值**做 totalLength（L25）；double 特判在 host 把 start/stop 读成 float 塞进 tiling（L46-53，fp32 精度托底）。
- **L38 `else if(dt == dt == ge::DT_BF16)`** —— `dt==dt` 恒真再与 DT_BF16 比较，实际恒假，bf16 分支死码（NUM=6 生效不了，落到 L54 else 走 fp32 档）。
- L64-65 按可用 UB 块数自适应核数 `aivNum = min(硬件核, totalLength/block_size)`，下限 1；L81 SetBlockDim(aivNum)。但 kernel 里 start/stop/num_axes 三个 GlobalBuffer 全部 `+ startPointer` 偏移（L25-27）——广播标量输入被核号偏移读错位（逻辑修正：grip_lab 的 Process 里 start_val 从 `Gm_start.GetValue(0)` 读的是偏移后位置，单核时无事，多核时 stop/num 读错）。
- kernel L6-202：`if constexpr` 按 T 分支；int8 用 half 中转 Duplicate/Muls/Adds+CAST_TRUNC（L94-101）；**uint8 分支最重（L103-137）：每元素 AllocTensor→DataCopy(GM→UB)→EnQue/DeQue→Cast→DataCopy(UB→GM)→FreeTensor 全流水走一遍，1 元素×循环**——正确但性能极差（反面示范：队列化单元素搬运用在标量循环里）。
- float/half/bf16 直接 `Gm_output.SetValue(i, value)` 标量写 GM（L155-171），不经 UB 队列。

### 1.4 linspace · 逻格创新（697 行，ascend310b）

- host L9-101：按 dtype SetTilingKey（bf16=100/int8=200/int32=201/uint8=202/int16=203/fp16=300/fp32=400，L35-66）；**L94-96 读 num_axes==1 时改 key=900 特化单点**；仍另算 CoreDataNum/TileNum 等常规分块参数（L70-100，kernel 实际不用——死配置）。
- kernel L476-520 入口 8 个 TILING_KEY_IS 分派 8 个类：
  - FP32/HALF（L391-447/L331-387）：`outputGm.SetValue(0,start)`、`SetValue(num_axes-1, stop)` 先写两端（L424-425），中间 `for k: start + k*interval` 标量循环直写 GM。
  - BF16（L6-73）：两端点直写后，中间值走 16 元素 TBuf `Cast(CAST_RINT)` 转 bf16（L50-56）——每元素一次向量 Cast，保 bf16 舍入。
  - INT8（L75-141）：**interval 先降 half 再算**（`half tmpfp16 = interval; interval = tmpfp16;` L111-112），Muls/Adds 全在 half 域（L114-116），CAST_TRUNC 落 int8——half 舍入先行，作者刻意为之。
  - UINT8（L143-208）：fp32→(CAST_RINT)→half→(CAST_TRUNC)→uint8 两段（L187-188）。
  - SP1（L450-474）：num_axes==1 只写 start。
- 共性：**端点单独直写保证端点精确**，中间标量循环——单核 310b 上的朴素正解。

### 1.5 expand · Estelle_Bright（499 行，ascend310b，int8/16/32/64）

- host L8-99：**广播维分解**（L26-55）从最后维向前扫，src dim==1 的连续段并入 repeat，遇非广播维结算一组 `(outer[j], inner[j], repeater[j])`，最多 3 组（tiling 定长数组）；L93-94 仅 j>1（需多轮广播）才给 workspace（output_size×dtype+1024）。
- kernel L50-306：核心是 **"dst 与 workspace 乒乓"多轮广播**（Process L83-115）：每轮按 `(total_outer_repeats&1)==((idx+1)&1)` 交替把 ws/dst 当 src（L88-101），idx==0 强制 src=输入（L102-106）——省去显式中间缓冲同步。
- 三种 broadcast 手法并存：
  1. **inner==1 单元素复制**（computeExpandVec L169-186）：int8 用 int16 视图 `Duplicate(0x0101×byte)` 半量填充（L177-178）；int64 拆高低 32 位用 masklow=0x5555…/maskhigh=0xaaaa… 隔位 Duplicate（L181-185，寄存器 32 位粒度的双表交错填充）。
  2. **小行 32B 补齐+倍增**（MyFillPad L144-155 标量复制到 ≥32B；MyCopy L132-143 用 `Adds(dst,pad区,src,0)` 向量自拷贝；L196-199 `while(filled*2<=all) MyCopy; filled<<=1`）。
  3. **step>1 多行 DataCopyPad 直通**（performTileBroadcast L237-249）：`DataCopyExtParams{step, inner*esz, 0, (repeat-1)*inner*esz}` 一次拷 step 行再按行距展开写 repeat 轮。
- L107-113 `step = max(1, min(outer, ub_buf_elems/inner))` 按 UB 容量决定每轮行数，多核 blockIdx 步进切 outer（L110）。
- L279 TQueBind<VECIN,VECOUT> 单队列进出复用；int64 全程 int32 视图重解释（dst32Gm/src32Gm）。

### 1.6 expand · 把题做队（537 行）

- host L（expand.cpp 250 行）：左补维对齐（startIdx 补 5 维，L20-35），`-1` 维还原为输入维（L32-34）；tiling 传 shapeList/expandShapeList/lastExpandDim/ubElemNum。
- kernel expand.h L16-232：**"逐维展开+GM 往返"迭代法**：
  - Process L204-231：先 `CopyG1ToG2(xGm, workGm, totalDimSize)` 把输入整个搬 workspace；再从 5-lastExpandDim 到 4 逐维，expandShape==0 的维只乘 curShape（L217-219），非零维先 `CopyG1ToG2(outGm, workGm, preLen)` 把上一轮结果回搬 workspace（L222），再 `DuplicateIn2Out(dimSize, curShape, expandShapeList[i])` 行复制。
  - CopyG1ToG2 L68-93：ubElemNum 分块 DataCopyPad 往返，每块后 `PipeBarrier<PIPE_ALL>()`。
  - DuplicateIn2Out L141-190 三档：rows×alignLen≤UB 一次全搬（L146-149）；alignLen≤UB 按 processRows 分批（L153-165）；alignLen>UB 按行×块三层循环（L166-187）。
  - DuplicatestrStrategy L94-140：**4095 行一批的 DataCopyExtParams{4095, copyLen} 批量拷入**+按 copyTimes 轮 `DataCopyExtParams{4095, copyLen, 0, (copyTimes-1)*copyLen}` 批量拷出（dstStride 实现行距展开）——DataCopy blockCount 上限 4096 内的最大批。
- 入口 expand.cpp L14-15：**int64 按 int32 处理（`ExpandKernel<int32_t, 2>`，operatorTimes=2 翻倍长度）**；bool 按 uint8（L17-18）；L5-11 workspace 判空直接 return。

### 1.7 expand · 经常帮助跷家人（291 行）

- host L9-107：**步长分层法**——inShape/outShape 按 5 维对齐后，`strideInput[i]=后缀积`（L38-42），L47-52 找出 `inShape[i]!=outShape[i]` 的维记 `(dimNum[cnt], loopCount[cnt]=out/in)`；L68-79 每个被广播维算 `(loopTime, patch=strideInput[dimNum[i]], tileDataNum, tileNum, tailDataNum)`，`inputSize *= loopCount[i]` 累乘供下一层。tiling 传 5 组数组。
- kernel L6-106：`for l in cnt: for i in looptime[l]: for k in loopCount[l]: for j in tileNum[l]` 四层循环 CopyIn→CopyOut（L64-74）——每层 patch 步长、tile 尾块单独处理；**层间把已展开的结果从 outGm 搬回 indicesGm（CopyInBack/CopyOutBack L50-60）当下一层源**（L75-85，`if (l != cnt - 1)` 才回搬）。
- L92 TQueBind<VECIN,VECOUT>；bool→uint8 特化（L110-114）；`SetBlockDim(1)`（host L102）单核。
- 与 1.6 同构（逐维+GM 往返），但 host 分层公式更清晰：patch=输入内层 stride，loopTime=外层批数。

### 1.8 expand · 逻格创新（545 行，3 类分派）

- host 按 shape 关系设 key：末维纯复制→100；一般竖向→200/201；任意广播→160。
- KernelExpand（expand.cpp L10-95，key100）：对每个源元素 SetValue 一行 32B 对齐（L51-53），DataCopy 按 `blockcount=(expand_times+align-1)/align` 段发（L69-71）——**1 元素→整行**最朴素路径。
- KernelExpandVertical（expand_vertical.h L2-113，key200/201）：tilelength 分块 `CopyData(src,dst)` 一次拷入后 `for k < expand_times: DataCopy(outGm[dst+k*stride], xLocal)`（L47-55）——**一次读入、expand_times 次写出**；尾块走 CopyDataTail：int64/bool 退标量循环（L58-64），其余 `DataCopyPad{1, len*esz}`（L66-77）。
- KernelExpandBroadcast（expand_broadcast.h L2-91，key160）：**逐元素下标映射**——GetPos（L42-70）按 shapefull/shape 双 shape 从高维往下除余分解坐标，逐维只累加"该维非广播"的偏移；Process 每输出元素 `xGm.GetValue(GetPos(i))→outGm.SetValue(i)`（L35-39）。**通用但 O(n·numshapes) 标量循环，仅兜底**。
- 16 维上限 shape[16]（L88-89），Init 里 16×2 个 int64 直拷 tiling（L14-17）。

### 1.9 replicationpad2d · 载流子（真实源码 558 行：host 102+tiling.h 14+kernel 472；build_out 产物归并）

- host L11-56：从 origin shape 取最后两维 x_h/x_w/y_h/y_w，channel_num=前面维积（L30-31）；`SetBlockDim(1)`（L50）单核；**padding 参数 pleft/pright/ptop/pbottom 不进 tiling，由 kernel 从输入 z（int32[4]）GetValue 读**（kernel L28-31）。
- kernel 双路径（Process L57-209）：条件 `(x_h%4==0) && (x_channel_data_num<32768)` 走优化路径，否则逐行路径：
  - **优化路径三板斧**：
    1. 左右 pad 一起算（L80-88）：`CopyIn_LR` 用 `DataCopyExtParams{x_h, 16*esz, (x_w-16)*esz}` **跨行抽最左 16 列/最右 16 列**（L277-281），`Compute_LR` 在 UB 里按行 Duplicate 左/右边界值（L296-313），`CopyOut_LR` 按 `dstStrideL=(y_w-pleft_align)*esz` 行距整列下发（L320-329）。
    2. 上/下 pad：一次 CopyIn 首行/末行，`Compute_T/B` 在 UB 里 `Muls(yLocal[i*x_w], xLocal, 1.0, x_w)` 复制 ptop/pbottom 行（L236-257），`CopyOut_T/B` 用 `DataCopyExtParams{ptop, blockLen, 0, dstStride=(y_w-x_w)*esz}` 一次多行下发（L258-269）。
    3. 原数据中半区搬运（L125-137）：`loopCount=channel_num*2` 奇偶分上下半，`CopyIn_Pad` 用 `DataCopyExtParams{blockCount=x_h/2, x_w*esz}` 行块搬，`Compute_Pad` `Adds(yLocal, xLocal, 0)` 原样过向量（L419-434）。
  - **逐行路径**（L166-208）：ptop 行→x_h 行→pbottom 行逐行 CopyIn/Compute(Muls 1.0)/CopyOut；左右 pad 退化为**标量 SetValue 读边界值再逐列写**（L194-208，`padvalue_left = yGm.GetValue(offset+pleft)` 读的是已写好的中间区）。
- 注释直书设计权衡：L272 "因为 pleft 不一定 32B 对齐，必须先把左边 pad 放到 yGm 之后，再放中间的"；L271 标题"以下代码用了会更慢"。
- 对齐参数集中预算：x_w_align=(x_w+15)/16*16（L33）、y_w_align 按 32B（L34）、pleft/pright_align 32B（L35-36）。

### 1.10 splineconv · NJPJI_NJPJI_ELEC（571 行）

- tiling：numNodes/numEdges/cIn/cOut/dim/numBasis/numKernel/degree/aggrMean/tileNodes/edgeTile/ks0-2/open0-2（op_kernel/spline_conv.cpp L40-61）。
- kernel 分派（L104-228 Process）：**按节点分核**（L111-117 每个 core 认领 [lo,hi) 节点区间），UB 里 acc（tileNodes×cOut fp32）与 deg 度数数组清零（L119-122）。
- 主循环按边扫（L128-202）：edgeTile=512 条边一批 DataCopyPad 进 UB（dst/src/attr 三个缓冲，L130-135），**每条边 `dstNode 落在本核区间才处理`（L141-143）**：
  - CalcBasis（L254-283）：dim≤3 的混合进制分解，`BSpline` 1/2/3 次闭式多项式（L235-251），`(fl+kMod) % ksD` 负数回绕，`wi += idx*off; off *= ksD` 拼权重下标。
  - 权重线性组合（L157-175）：`Muls(wEff, wSrc, basis[0]); 其余 Axpy(wEff, wSrc, basis[s])` 合成 `W_eff = Σ basis_s·W_s`；**UB 权重缓存**（L82-87）：`numBasis*wElems ≤ 64KB` 才启用 wCache，`cachedW_[s] != widx[s]` 才重新 DMA（L159-166）。
  - 消息+聚合（L178-198）：src 行 x 取进标量数组 xv[cIn]（L183-186），`Axpy(accRow, wEff[ci*cOut], xv[ci], cOut)` 逐输入通道累加（L189-192）；度数标量自增（L194-195）。
- 收尾：aggrMean 时按 deg 除（L205-218）；**整块一次写出**（L220-228 注释直书"原来每条边一次 DataCopyPad（边多时 DMA 次数是主开销）"，改为单核一块 acc 全量下发）。
- 手写 HardEvent 同步：MTE2_S/MTE2_V/V_MTE2/S_MTE2/V_MTE3/MTE3_V 六对（L136-227）。
- 限制：cIn/cOut >128 直接 return（L108-110）。

### 1.11 splineconv · ceprei_Tnx（1,225 行，"target-owned CSR + 补偿聚合"）

- 模板 `KernelSplineConv<T, USE_CUBE>`（kernel L31-659），`SplineMatmul<CUBE>` 条件挂 Matmul（L22-28）；入口 L665-685：USE_CUBE 时 `REGIST_MATMUL_OBJ`，`if ASCEND_IS_AIC return`、`GetSubBlockIdx()!=0 return`；**L668-673 注释直书："TPipe 必须在算子类之外创建（官方优化指南：放在类内会阻断标量折叠优化）"**。
- **target-owned CSR**（BuildIncoming L283-286 = CountIncoming L220-243 + ScatterIncoming L245-281）：每核两趟扫描——第一趟数本核节点入边数（前缀和进 off_），第二趟把 (source, p0, p1, p2) 四元组记录**先在 UB stage_ 攒一个 SPLINE_EDGE_TILE 批再批量下发**（L245-277 注释"整 tile 的记录先在 UB 攒好，再一次性下发一批 DMA，同步只做一对，而不是每条边一对"）。
- ProcessRange（L417-449）：逐目标节点按 CSR 记录序处理，`SelectSource` 同源节点复用已载入的 x 行（L288-296）；Kahan 补偿求和 KAdd（L584-597，注释"只保留在『同一节点的多条入边』这一层长求和上"）；首条边 DataCopy 直赋、后续 KAdd（L436-441）。
- **热循环消整数除法**：BuildSlotTables（L489-513）预计算 slotTab_（槽 s 在各维的基函数下标）与 idxTab_（`((b+k) mod ks)*stride`），注释 L486-488"把热循环里的整数除法全部消掉……每核初始化时算一次"。
- dim==2&&degree==1 快路：BuildSlotList 直接 4 项展开（L326-348），f00/f10/f01/f11 非零才登记。
- ApplyWeights（L368-398）：权重按 `[C_in, pitch]` 行块批量搬（IssueWeight L465-470，行尾 DataCopyPad 补零到 32B），fp16/bf16 批量 Cast 转 float（L383-388），内层"通道在外、槽在内" `Axpy(msg_, wSrc_[dstOff+rowBase], xc*bReg, cOut)`（L389-395）。
- 权重 UB 全量预热 cachedK（L118-144，4095 行一批）；Host 决定 cachedX/cachedK（见 README）。
- 输出：WriteOutput（L608-622）fp32 直发，half/bf16 先 CAST_RINT Cast。

### 1.12 splineconv · xju_aodebiao（1,080 行，"原子加 scatter"）

- 双聚合模式（InitDerivedParams L93-124）：`localAggregate_ = GetBlockNum()==1 && n*localAccStride<=4096` 单核小图全 UB 聚合（ProcessLocalAggregate L536-569，acc/degree 常驻 UB）；否则 **GM workspace accGm/degGm + SetAtomicAdd<float> 原子累加**（AccumulateEdgesAtomic L570-611）：每核认领边区间（SplitCoreRange L261-268 `(total*coreIdx)/coreNum`），**度数也走 `DataCopyPad(degGm[dst], one, {1,4B})` 原子加**（L600-602）。
- 三阶段全局同步（Process L46-72）：ZeroWorkspace（分核清零 L250-258）→ SyncAll → 原子累加 → MTE3_S 等 DMA 完 → SyncAll → **`DataCacheCleanAndInvalid<float, CacheLine::ENTIRE_DATA_CACHE>` 双缓冲一致化**（L69-70）→ FinalizeNodes 分核归一。
- B 样条：Basis1D 闭式（L190-222，1/6 用乘法 `(1.0f/6.0f)` 替除法）；PrepareEdgeTables（L223-241）每维 4 槽 basisTable[12]/indexTable[12]，`ScalarCast<float,int32_t,CAST_FLOOR>` 有符号取整。
- **合并基函数表**：BuildMerged2D/3D（L343-376）把 (degree+1)^dim 个槽先合并进 mergedBasis[kernelCount]（同槽求和），CollectActiveBasis（L464-473）只留非零槽——零基函数槽的权重矩阵整个跳过。
- 权重双档：cacheWeights（L389-413 流式经队列装载到 UB 缓存，预算 32768/36864 元素）vs BlendStreamedTiles（L487-504，**队列双缓冲预取：算 slot[i] 时已 EnQue slot[i+1]**）。
- ciTile 分块（L517-534）：`WEIGHT_TILE_ELEMS/cOut` 行一批，`effective` 每批重合成再 `ComputeWeightTile` 与 x 相乘累加（L318-331，`scale != 0` 跳过零标量）。
- bf16 专属路径：weightRowStride 按 32B 对齐、DataCopyPadExtParams 右补 pad（L303-317）、输出 CAST_RINT Cast（L621-638）。

### 1.13 splineconv · jnu_op-dhltat（4,407 行；本次逐行读 kernel 入口 92 + tiling_key 141 + host 260，其余 11 个策略头文件抽读）

- **模板特化矩阵**（tiling_key_spline_conv.h L17-137）：`ASCENDC_TPL_SEL` 七轴（MODE/DIM/DEG/CI/CO/ES/NN+dtype），文件头自注"Complete 462 entries: 252 FP32 and 210 BF16"（L17）——编译期按 CI/CO 对齐桶特化。
- 入口（kernel spline_conv.cpp L22-67）按 MODE 分派 9 种策略类：UnitCubeSingleEdge / GeneralSingleEdge / CachedCoordinateSingleEdge / CachedFloatSingleEdge / RuntimeSparseGraph（paired/separate-zero/coowned/cached 变体）/ RuntimeSingleEdge / StaticEdgeGraph / KernelSplineConv 兜底。
- **绕过系统 workspace**（L73-82）：非调试/非 dump 构建下 `#define SetSysWorkspaceForce SplineNoSystemWorkspace`、`#define GetUserWorkspace SplineRawUserWorkspace`——"基础向量操作无需库系统 workspace……仅 owned-row fallback 使用"。
- **入口对齐属性**（L89-92）：`__NPU_ARCH__==2201` 时给自动生成的入口声明 `__attribute__((cce_kernel, aligned(512)))`——"同一入口的指令地址一致对齐"。
- host 分派（op_host L60-320）：`FastStrategy` 结构体逐档判定（L244-320），优先级注释直书（L242-243）"runtime sparse -> static bucket -> small single -> general single -> unit cube"；`ChannelsFitVectorFamily()` 要求 CI/CO 均为 2 的幂（L261-264）；coowned 用 64-bit 行占用掩码限定 intervalRows≤64（L287-293）；`PackSparseMetadata/PackSingleMetadata` 位打包进 64 位 tiling（L221-235）；校验链 ValidKnotAxis/ValidGraphExtent（L88-130）。

### 1.14 splineconv · xjtu_qingmengyaxinghe（2,448 行；本次读 tiling_key 139 + kernel L1520-1740 分派区，主干抽读）

- 8 参数模板（tiling_key L57-66）：DT_X/SCHEDULE/PADDED_ROWS/EDGE_MODE/NODE_LOG(97 值)/FULL_WORKERS/HALF_WORKERS/HALF_MEAN_MODE；**NODE_LOG 编码节点规模**（L25-27 注释"NODE_LOG 1..12 describes geometric layouts; 16+N describes every small N"，`StaticSplineNodes<NODE_LOG>` L1564-1571 解码）。
- SplineDispatch::Run（L1591-1597）五档：Single（单边）/Full（满 worker 波次）/Half（半波）/Resident（常驻）/General（兜底读 tiling）。
- **分段编译期特化**：Full 档按 NODE_LOG 区间选 KernelSplineNativeConsumerReadiness / KernelSplineCompactOwner / KernelSplineEdgeOwnerLate（L1628-1634）；SPLINE_FULL_STATIC_NODE_MODE 表示"完整向量 tile"（8×4=32 行一组），SPLINE_FULL_COMPACT_NODE_OFFSET=32 起为 8 行整数倍紧凑行（L40-48）。
- **HalfNumeric 预载分工**（L1637-1648）：`GetBlockIdx()<4` 的核预载坐标与半块权重（PreloadSplineHalfCoordinates/PreloadSplineHalfWeightsHalfBlocks），其余核跑 KernelSplineHalfOriginalSeparateZero 清零——预载/计算核分组。
- 通用 KernelSplineConv（L1520-1545 抽读）：CSR 用 head_（UB int32）+next_（GM int32）链表；**message/messageComp、dot/dotComp 双槽补偿累加**（Accumulate），逐槽 `DotMatrix→Muls(product, dot, coefficient)→Accumulate`。
- L1735-1740 注释"CANN 9 emits TEMPLATE_PARAMS before the wrapper's initialization call. Instrumented builds retain the original system-workspace initialization"——对框架生成顺序的适配 hack。

### 1.15 solve · xju_aodebiao（664 行）

- kernel `LuKernel`（L20-165）单类：**batch 维分核**（L31 `for batch=GetBlockIdx(); batch<t.batch; batch+=t.blocks`），每 batch 走 Factor→Back→Refine→StoreOutput。
- 单一 TBuf 大缓冲切 11 个区（L25-27）：`ar/pr/tmp/orig/br/bp/bt/col` + `piv(uint32)` + result；所有访问走 Read/Write 包装（L38-47）**成对 SetFlag/WaitFlag 全同步**（S_MTE2/V_MTE2→MTE2_S/MTE2_V 等）。
- Factor（L79-111）：A、B 先搬 workspace 分行存储；**列分块 DataCopyPad 提整列**（`DataCopyExtParams{n-j,4,(p-1)*4}`，L88-89）选列主元；行交换连同 B 一起换（L95-98）；`diagonal==0 → AscendC::Trap()`（L100-102）；消元 `Muls(tmp, pr, factor)+Sub`，**L 系数就地写回 a[j] 位置**（L103、L107 `ar.SetValue(j, factor)`）。
- Back（L150-160）：倒序回代，`d==0 → Trap()`（L153-154 注释"A singular system has no unique solution; do not divide or fabricate one"）。
- **Refine 两次迭代补偿精化**（L118-149）：残差 r=b−Ax 用标量双积（`Accumulate` L113 TwoSum 分支补偿 + `ProductError` L114-117 Dekker 乘积误差），行置换→前代→Back→`x += delta`（L136-147）。
- InputOffset（L49-57）按 batchDims/strides 支持任意 batch rank；rightSide 标志支持 A^T 布局（L58-67 标量按列读）。
- host（162+156 行）与 tiling_key（29 行）含 4 分派档（见 tiling_key_linalg_solve.h）。

### 1.16 solve · hit_op-samerberry（2,208 行；逐行读 1-330 + 1841-1960，中段抽读）

- **五档分派**（L1937-1960）：SHAPE==1 TinySolver（N≤16,K=1）/ 2 BatchSolver（N≤64,K≤8 增广矩阵）/ 3、4 CoopGJ（协作 Gauss-Jordan，true/false 两版）/ 其余 Solver（大矩阵通用）。
- **底层 intrinsic 直写**：`GatherNoMask` 封装 `vgather`（L29-37）、`FastBrcb` 封装 `vbrcb`（L40-45）、`FastSum/FastMax` 分段 WholeReduceSum/Max 二级树（L47-86，尾组掩码 `0x5555…` 取 value-index 交错对）。
- TinySolver（L94-306）：**列主序 16 列寄存块布局**（LoadAndTranspose L97-136：`TransDataTo5HD` 转置 + n<16 时 Adds(0) 补齐）；**active 位掩码消元**（`active[0]&=~(1ULL<<pivot)`，L146；ReduceCol16 的 WholeReduceMax 传 active 作掩码，L176）；**主元门限启发**（SelectPivotN16 L180-202：候选=candidate/ctz(active)，j==0 时从两元素绝对值的 IEEE 位型估 `pThresh`（L189-191，`m-0x3e800000u` 直接在指数域比较），仅当候选值 < pThresh 才花一次全列归约找真主元）；消元用 `MulAddDst` 广播乘加（L213，repeat 参数 {1,1,1,2,2,0}）+ volatile UB 指针直写标量（L140-148）。
- 大矩阵 Solver（L1843-1935 抽读）：job 波次分派（L1914），`CheckAndRefineJob` **残差门控选择性精化**（L1869-1909：`rn < 1e-14 && rn < bNorm*1e-10` 则跳过；多 part 时经 GM shared 标志汇总 any 后再精化），`GlobalBarrier` = `CrossCoreSetFlag<0x0,PIPE_MTE3>(2)+CrossCoreWaitFlag(2)`（L88-92）。
- 输出 Pack（L1843-1867）：按 tile 对齐 Gather 打包下发，fp32 直发、half/bf16 CAST_RINT。

### 1.17 solve · zju_ruby0451（3,181 行；读 linalg_solve.cpp 132 全 + solve_column_dispatch.h 151 全，其余抽读）

- **列主序 Gauss-Jordan**（KernelColumnSolve::Process L23-72）：矩阵按列驻留 UB（`mat[(j-firstResident)*na]`），驻留列容量外的列走 GM spill（`firstResident` 界，L52-58 每主元步先把 GM 段搬进 UB 更新再搬回）。
- **主元选择全程向量化**（L36-50）：`CreateVecIndex×Muls(na*4)` 造跨步索引、`Abs→Mul(active掩码)→WholeReduceMax(ORDER_VALUE_INDEX)` 逐 64 段归约，标量侧只对每段 1 个值比较——主元搜索零标量循环。
- 协作模式（ProcessCooperative L74-113）：`workers` 核认领一批，lane 分工（rhsLane 专职 RHS 列，L77），FactorPaired 联合消元后 SyncAll，**残差分片**（tileRows=16/32 按行切片，L90-97）+ 按 k≤workers 时每 lane 负责一个 RHS 修正（L99-106）；FAMILY==3（n=256）走 ProcessBlocked（L115-149，`localJoins` 特化 local fence 代替 SyncAll，L119-122）。
- 入口（linalg_solve.cpp L20-97）TASK_MODE 分派：64-79 档把 batch 元数据打包进模板参数（L66-72）；2/3 档 KernelSmallFixed<N,1>（N=15 时 capacity 特化 `KernelSmallFixed<15,1,true>`，L22-31）；7/8 档 RunCapacitySolve（n==256&&k==3 精确匹配 vs PARTIAL_CAPACITY 模板，L40-50）。
- **系统开销裁剪宏**（L102-131）：小/中 AIV 模式 `#define SetSysWorkspaceForce(workspace) SolveSetSysWorkspaceForMode...` 条件跳过 SetSysWorkspaceForce/set_ffts_base_addr/icache_preload——注释"Small/medium AIV entries use only explicit A/B/X pointers and private UB"。

### 1.18 solve · zju_littlefairy（4,908 行；读入口 137 全 + tiling_key 38 全，其余抽读）

- **KERNEL_PATH 五类**（tiling_key L22-37）：9-26 档 MIX_AIC_1_2（AIC+AIV 双核协作）、0/1/27/28 AIV_ONLY、2/3/5/6/7 MIX_AIV_1_0。
- AIC/AIV 协作范式（linalg_solve.cpp L55-101）：`if ASCEND_IS_AIC {NormalInverse<N,32,2,Grouped>::Service(...)} if ASCEND_IS_AIV {op.Run(...)}`——AIC 跑 Cube 面板服务，AIV 跑向量侧；`PrepareCubeEntry` 把 TCubeTiling 按字复制（L44-53）。
- **batch 波次循环**（RunCubeEntry L86-101）：`resident=GetBlockNum()/2` 每波 resident 个 batch，波间 `SyncAll<false>()`。
- 向量路径族：SmallSquare<16/32/56/64>（L110-115 按 n 分档）、RefinedSquare<208/256/160,16/32>（L105-109）、TinyColumns/SmallColumns（L124-125）；Cube 路径族：CubePanel/DirectPanel/NormalInverse（求逆路线）/Orthogonal/NarrowOrthogonal（QR 路线）。
- KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)（L120）+ InitSocState()。

### 1.19 solve · njust_njust666（6,116 行；读 L20-170 与 L5696-5855，中段抽读）

- **MODE 12 档分派**（L5781-5855）：MODE5 TinyExact<16>、7/8 SmallExact<64/50> **失败后 rescue 换 SmallComplete**（L5803-5804 `bool ok; {SmallExact op; ok=op.Process();} if(!ok){SmallComplete rescue;...}`——精确快路+兜底链）；MODE15 走 **Lanen64 三段链**（L5785-5791：CachedJacobi20 快路 → 失败 SplitGJ16Factor 重分解 → Lanen64_SplitNeedsFallback 判魔数 `0x53474a46`("SGJF") 决定 fallback Solver 或 SplitGJSolver）。
- **Gauss-Jordan 增广 [A|I]**（L66-127）：`Muls(mat, aa, 1.0, {1,1,RP/8,D/8})` 布局 + 单位阵 SetValue 对角线（L85）；逐列 `Gather(coef,mat,colIndex)` 取列→`Abs→WholeReduceMax` 找主元→行交换→`Muls(1/diagonal)` 归一→**`Muls(coef,-1)+Brcb 广播+MulAddDst(mat,broad,row)` 一次消全列**（L121-124，Brcb 造 N 行系数块 + MulAddDst repeat 参数 {1,0,1,RP/8,1,0} 行块乘加）。
- **Dekker 4097 拆位残差**（Residual L128-170）：`Muls(xh, xt, 4097.0)` → 逐级 Sub 拆 hi/lo（4097=2^12+1，乘法拆位免 FMA 依赖），乘积误差逐项分解（L139-146），4 级 shiftIndex 折半树归约（L147-160）——双精度模拟残差。
- **Lanen64_CachedJacobi20 混合核**（L5706-5776）：AIC 侧 21 步 `Mvm`（CacheA 用 Nd2Nz/LoadData 转 NZ + Mmad 矩阵-向量，L5768-5771），AIV 侧 4 quad 各认领 56/56/56/32 行做 Jacobi 迭代（L5726）；CrossCoreSetFlag/WaitFlag 流水（L5719-5721）；**Gate() 数据驱动定向**（L5735-5741：比较正/反对角最小模长选 flip 翻转行序 + "固定前 8 行样本代价启发式；最终 original-A 残差与完整 fallback 仍强制执行"）；FinalDecision 残差门 `rs<=1e-10*bs`（L5745-5752）。
- 精化后 Gather 回解（L88-96）：`Gather(x, mat, colIndex)` 抽解向量、`inverse` 抽单位阵块、残差修正一轮。

### 1.20 lstsq · zju_FalseShare（3,142 行；读入口 44 全 + tiling_key 43 全，其余抽读）

- **KERNEL_PATH 9 档**（tiling_key L18-43）：0/5/8 档 MIX_AIC_1_2（Orthogonal/NarrowOrthogonal QR）、1/2/7 AIV_ONLY（ResidentElimination<16/64>/Lstsq）、3/4 MIX_AIV_1_0（RefinedSquare<128/256,32>）、6 AIV_ONLY（ResidentElimination<64,false,false,false,true> 变体）。
- 入口（L19-43）：`__attribute__((aligned(4096)))` 入口对齐；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` + `InitSocState()`；`if ASCEND_IS_AIC {NarrowOrthogonal::Run<true>(...)} if ASCEND_IS_AIV {Run<false>(...)}` 双核同函数两态。
- 与 zju_littlefairy solve 同骨架（RefinedSquare/Orthogonal/ResidentElimination 命名对应），**多 outputs：solution + residuals 双出**（入口签名带 residuals）。

### 1.21 lstsq · gcw_OTnEiQgj（3,590 行；读 lstsq_plan.h 361 全，其余抽读）

- **Host 侧"计划器"范式**（lstsq_plan.h）：`Plan` 结构（L98-105）承载 tiling/outputs/batch_shape/vector_rhs/tensor_bytes/per_core_bytes；`make()`（L134-177）从 shape 推 m/n/k、判 vector_rhs（`b=={m}` 或 batch 后缀匹配，L148-155）、`rhs_batch_stride=0` 广播识别（L156-164）、残差输出按 `m>n || LSTSQ_SQUARE_RESIDUAL` 决定 shape（L172-174）。
- **内存上限守卫**（L27-69）：`require(bool, msg)` 抛异常式校验，multiply/add 溢出检查（"lstsq allocation exceeds 1 GiB"，L35/L41），empty_shape/zero dim 语义处理（L53-65）。
- workspace 三档预算（configure_plan_workspace L107-132）：方阵 n≤64,k≤8 全 UB 零 workspace；方阵 n≤256,k≤8 `scratch=(n*pad_n+4096)*4` 每核对齐 64B；一般 `scratch=(m*pad_n+2*m*k+m)*4` + staged_x/staged_r。
- tiling 主函数 `tile()`（L316-360）：异常包 GRAPH_FAILED；p8_panel 判定（L341-342，n∈[184,208]∪[232,256] 且 k≤8）时 `blocks=batch*8` **batch×8 分核**；`user_ws=16384+blocks*per_core_bytes`（L346）；`context->GetTilingData<TemplateTilingData>()` 直取结构体指针（L349-350）。
- InferShape 保守推断（L243-274）：matrix_rhs/vector_rhs 冲突时返回不推断（L264），`apply_inferred_outputs` 只填非常量 shape（L232-241）。

### 1.22 lstsq · XDU_XDU-BTD（14,054 行，74 文件；本次读主入口 linalg_lstsq.cpp 335 全 + 目录结构，其余抽读）

- **数值核心**（L25-91）：`CompensatedArithmetic<Rounding>` 策略模板——`VolatileRounding`（volatile 强制每次访存完成舍入）与 `NoContractRounding`（`#pragma clang fp contract(off) reassociate(off)`，L38-51）双策略；`Sum` TwoSum（L55-58）、`Product` Dekker 拆位（L62-67）、**`Divide` 除法 Newton 两轮修正**（L68-79，`Pair p=Product(q,b); err=(r.hi+(r.lo-p.lo))/b; q+=correction`）；`scalar_math`/`square_math` 双实例（L82-83）。
- 入口（L294-334）：**按 tiling key 阈值换核型**——`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY); KERNEL_TASK_TYPE(1280, MIX_AIV_1_0); KERNEL_TASK_TYPE(3840/4352, MIX_AIC_1_2)`（L298-301），key 大于阈值走混合核。
- **cold/fast 双路径**：`LstsqCold15/16/50/64OutOfLine`（L122-156）全部 `__attribute__((noinline))` 抽出冷路径——**把回退分支挪出热函数体控制 I-cache/体积**；`RunSmallSquareTasks`（L198-220）`KernelFastContext64.TryTask64(task)` 返回 false 才进 cold；`RunTiny`（L253-288）`KernelTinyFastContext15.ProcessFastSingle(batch)` 同构。
- **QR 统一域判定**（RunMixedQr L159-196）：`qr_factor_probe::Run<N,Rhs>` 先探测，AIV 侧 `SyncAll` 后 `KernelLargePipe256.QrUniformDomain(...) → QrCubeDecision(accepted) → accepted ? ProcessQrCubeRhs : fallback`（L175-194）——QR 走 Cube 与否由设备侧数据决定。
- 目录即分派：tiny/（n=15/16 fast context+fallback+scalar triangular）、packed/（50/64 fast transport+compute+context）、square/（64/200/256 pipe+dispatch+residual+refine）、qr/（cube/vector200/vector256 factor+solve+transport+diagnostic）、legacy/（兜底）；共享层 lstsq_shared_*（workspace/residual/refinement/triangular_solve/tiny_fallback）。
- KERNEL_TASK_TYPE 数值注释（L304）"The host selects these keys only for doubled small-batch Tiny16 dispatch"。

### 1.23 lstsq · qunzhongjia（2,147 行；读 L20-140 与 L1717-1856，中段抽读）

- **六 CASE 分派**（L1827-1855）：CASE1 RowGj<16,16,1>（16×16 行 GJ）、CASE2 SmallLu<64,64,2>、CASE3 BlockLu256<256,3,8>（8 列宽块）、CASE4 RowGj<15,16,1>（15 行 16 容量）、CASE5 SmallLu<50,64,2>、CASE6 BlockLu200<200,4,10>（10 列窄块）、其余 Solver<Wide> 通用；KERNEL_TASK_TYPE 阈值 768/1536 升 MIX_AIV（L1823-1825）。
- **BlockLu 双宽变体**（L41-48）：`P = Wide ? 8 : 10` 每核列数、`C=N/P` 列块数、`MP = Wide ? 264 : N` 行距（Wide 布局 264 行距装 256 列+8 余量）、`static_assert(N % P == 0 && C % PANEL == 0)`。
- **主元读取用官方 API**（ReadPivot L29-39）：`GetReduceRepeatMaxMinSpr<float>(maxBits, row)` 直接取归约副产物下标，零额外扫描。
- Householder QR（RunTile26/27 L1717-1776）：逐列 `Adds(v,col)→Duplicate(v,0,j+1)` 取尾段、`Dot(v,v)` 模方、`ComputeHouseholderScale(tail2,lead,alpha,tau)`、`Axpy(rh, v, -tau*dot)` 施加反射；PAR 分栏时 splitCol 前的列走 GM 交换（L1745-1755）。
- 补偿精化（Run L1778-1816）：rh/rl/ah/al/ph/pl/bh/bl/w/g 十槽 double-double 预算（L1783-1792），Refine 逐 RHS 列跑后 StoreRhs。
- 输出注释（L1829）"All specialized paths solve square systems with an empty residuals output"——特化档 residuals=nullptr 直传。

### 1.24 未读清单（如实交代）

- jnu/splineconv：spline_row_owner.h(463)、spline_single_edge.h(490)、spline_sparse_graph.h(493)、spline_static_graph.h(481)、spline_support_math.h(443)、spline_grid_single.h(265) 等 11 个策略头共约 3,900 行未逐行（类名/分派语义已从入口与 host 覆盖）。
- xjtu/splineconv：kernel 1-1519 主干（KernelSplineSingle/Resident/EdgeOwner 系列）未逐行。
- hit/solve：L330-1840（BatchSolver 中段、CoopGJ、Solver 主体）未逐行。
- zju_ruby0451/solve：solve_small.h(467)、solve_column_window_1/2(517)、solve_column_residual.h(404) 等未逐行。
- zju_littlefairy/solve：linalg_solve_normal_inverse.h(442)、linalg_solve_qr.h(458)、linalg_solve_cube_panel.h(372) 等 12 个头未逐行。
- njust/solve：L170-5696 中段（ColumnFactor/PairBlockedFactor/Lanen256/Lanen200 系列）未逐行。
- XDU/lstsq：74 文件中除主入口外 73 个头未逐行（tiny/packed/square/qr/legacy 全部只读目录与命名）。
- qunzhongjia/lstsq：L140-1717 中段（BlockLu 消元主体）未逐行。
- gcw/lstsq：lstsq_common.h(433)、lstsq_large_lu.h(432)、lstsq_p8_lu.h(370)、lstsq_qr.h(318) 等 kernel 头未逐行。

---

### 1.25 同源对照表

| 份 | md5 聚类结论 | 关联 |
|---|---|---|
| linspace×4（TITR/Tangefly/grip_lab/逻格） | 4 份 kernel/host md5 全异 | 无同源；均为 2024 冠军赛 310b 同题独立解 |
| expand×4（Estelle/把题做/跷家人/逻格） | 4 份全异 | 把题做队与跷家人同用"逐维+GM 回搬"骨架但代码无逐行同源；TQueBind 手法 3 家共用（框架惯用法，非抄） |
| replicationpad2d×1（载流子） | kernel 与 build_out 内 2 份副本 md5 全同 | 仅构建产物自拷贝，已归并 |
| splineconv×5（NJPJI/ceprei/jnu/xjtu/xju） | 5 份全异 | xju 与 NJPJI 共享"B-spline 闭式系数"数学（常数一致，实现分叉）；jnu/xjtu 同用 ASCENDC_TPL_SEL 模板机制（框架 API，非同源代码） |
| solve×5（xju/hit/ruby0451/littlefairy/njust） | 5 份全异 | zju 两队（ruby0451/littlefairy）与 FalseShare lstsq 命名体系相近（SmallSquare/RefinedSquare/Orthogonal），疑同社区教程衍生，无逐行同源 |
| lstsq×4（FalseShare/gcw/XDU/qunzhongjia） | 4 份全异 | gcw 计划器与 XDU 的 host/设备分工思想同向，代码异构 |

---

## 二、好在哪里（可学）

1. **载流子 ReplicationPad2d 的"跨行抽列"DMA**（kernel L277-281）：`DataCopyExtParams{x_h, 16*esz, (x_w-16)*esz, 0}` 一次指令从每行行首抽 16 元素攒成列——把"取左/右边界列"从逐行循环压缩成单条跨行 DMA，左右 pad 各一次拷入。
2. **载流子的 UB 内多行复制+行距批量下发**（L240-252 + L258-269）：`Muls(yLocal[i*x_w], xLocal, 1.0, x_w)` 在 UB 里叠 ptop 行，`DataCopyExtParams{ptop, blockLen, 0, dstStride}` 一次写多行——上下 pad 的"行复制+散布写出"各只有一对 MTE 指令。
3. **Estelle_Bright expand 的 dst/workspace 乒乓**（kernel L88-106）：多轮广播不需要第三块缓冲——按轮次奇偶在输出与 workspace 间交替源/汇，idx==0 强制源=输入；workspace 只需一份，host 还只在多轮时才申请（host L93-94）。
4. **Estelle 的 int8/int64 位型广播**（L175-185）：int8 单元素复制重解释成 int16 填 `0x0101×byte` 半量填充；int64 拆两个 32 位用 0x5555/0xaaaa 掩码隔位 Duplicate——把 8/64 位元素复制化归为 16/32 位向量指令，指令数减半。
5. **把题做队 expand 的 4095 行批量 DataCopyPad**（expand.h L104-137）：`DataCopyExtParams{4095, copyLen}` 顶格 blockCount 拷入 + `{4095, copyLen, 0, (copyTimes-1)*copyLen}` 按 dstStride 行距展开拷出——一进一出两条 DMA 完成"读 N 行、写 copyTimes×N 行"。
6. **NJPJI splineconv 的权重 UB 缓存+变化才换**（kernel L82-87、L159-166）：`numBasis*wElems≤64KB` 启用缓存，`cachedW_[s]!=widx[s]` 才 DMA——伪坐标相近的连续边大量命中，wElems 级 DMA 消失。
7. **NJPJI 的整块输出替代逐边写出**（L220-228 注释自证）：acc 攒满 tileNodes×cOut 后一次 DataCopyPad——"原来每条边一次 DMA 是主开销"的实测教训直书。
8. **ceprei 的 target-owned CSR**（kernel L220-281）：每核只为本核节点建 CSR，两趟扫描全程 UB 计数；记录先在 UB stage 攒一批再批量下发（注释 L245-246"同步只做一对，而不是每条边一对"）——边→核归属判定一次完成，后续零 GM 往返。
9. **ceprei 的查表消整数除法**（L485-513）：slotTab_（混合进制分解）与 idxTab_（`((b+k) mod ks)*stride`）在 Init 算一次，热循环查表——模运算全消。
10. **ceprei 的 Kahan 只加在长求和层**（L584-597 注释）：补偿求和只用于"同一节点多条入边"的累加链，权重合成层不补偿——精度花在刀刃上。
11. **xju splineconv 的 SetAtomicAdd scatter**（L570-611）：消息向量与度数标量都走 GM 原子加，多核免汇聚树；配合 `DataCacheCleanAndInvalid<ENTIRE_DATA_CACHE>`（L69-70）解决原子写后的跨核可见性——原子聚合的完整标准件。
12. **xju 的合并基函数表跳零槽**（BuildMerged2D/3D L343-376 + CollectActiveBasis L464-473）：先把 (degree+1)^dim 个槽按权重下标合并求和，再只留非零槽——B 样条局部支撑性转化为权重矩阵 DMA 数量减少。
13. **hit solve 的主元门限启发**（TinySolver L189-201）：先取"乐观候选"（active 掩码 ctz），仅当其绝对值位型低于 pThresh 才花一次 WholeReduceMax 全列归约——多数步省掉归约指令。
14. **hit 的 active 位掩码消元域**（L146、L176）：`active[0]&=~(1ULL<<pivot)` 把"已消行"从数据流中剔除，WholeReduceMax 直接吃位掩码——不搬数据、不置零、不分支。
15. **hit 的 vgather/vbrcb intrinsic 直写**（L29-45）：绕过高层 API 直接 vgather 按列取元素、vbrcb 广播主元行——Gather/Broadcast 延迟最优。
16. **ruby0451 的全向量化主元搜索**（dispatch L36-50）：CreateVecIndex×Muls 造下标→Abs→Mul(active)→WholeReduceMax(ORDER_VALUE_INDEX) 逐段归约，标量侧只比较每段一个值。
17. **ruby0451 的系统开销裁剪宏**（linalg_solve.cpp L102-131）：小 AIV 模式条件替换 SetSysWorkspaceForce/set_ffts_base_addr/icache_preload 三个框架钩子——免掉系统 workspace/FFTS/ICache 预热三笔固定开销。
18. **njust 的 Brcb+MulAddDst 全列消元**（L121-124）：`Muls(coef,-1)→Brcb 广播→MulAddDst(mat,broad,row,{1,0,1,RP/8,1,0})` 一条乘加指令把主元行乘系数加到全部 N 行——消元内层循环折叠成单指令。
19. **njust 的 4097 拆位残差**（L128-146）：`Muls(x,4097)` 拆 hi/lo（2^12+1 免 FMA 依赖）逐项算乘积误差——fp32 上模拟 fp64 残差的标准配方（与 XDU 的 Dekker 拆位同宗）。
20. **XDU lstsq 的 noinline 冷路径**（linalg_lstsq.cpp L122-156）：fast/cold 双路径把回退分支整体抽成 noinline 函数——热路径 I-cache 驻留、分支预测稳定。
21. **XDU 的除法 Newton 修正**（L68-79）：`q=a/b` 种子后两轮 `q += ((a-q*b) 的 hi+lo)/b`——设备端无高精度除法指令时的补偿除法标准件。
22. **gcw 的 host 计划器+异常校验**（lstsq_plan.h 全文）：Plan 结构集中 shape 推断/workspace 预算/溢出守卫（require+1GiB 上限）/输出 shape 复核——host 复杂度集中一处，kernel 只认 tiling。
23. **qunzhongjia 的 GetReduceRepeatMaxMinSpr**（L29-39）：直接取归约指令副产物中的最大值下标——主元搜索零二次扫描。
24. **zju_FalseShare 的入口 4096 对齐**（linalg_lstsq.cpp L20）：`__attribute__((aligned(4096)))` 入口函数——与 jnu/xjtu 的入口对齐 hack 同向，多队独立收敛。

---

## 三、不容易想到的（需要注意）

1. **linspace 的 step 应在 fp32 域一次性算死，循环里只做乘加**（Tangefly L31/70：`mulVal=(stop-start)/(step-1)` 一次预算；对照 TITR L52-55 每轮 Muls+Adds 两指令且 fp32 中转，grip_lab L93-176 每元素重复算）——"先算步长再循环"比"每步乘除"指令数差一倍。
2. **端点直写保端点精确**（逻格 linspace L424-425 `SetValue(0,start)/SetValue(num-1,stop)`）：`start+k*step` 累乘浮点误差在两端最大，先把两端钉死、中间循环不含端点——linspace 精度的免费保险。
3. **int8 域的 interval 先降 half 再算**（逻格 L111-112）：`half tmpfp16=interval; interval=tmpfp16;`——half 只 10 位尾数，先降位让 Muls/Adds 的舍入行为与最终 CAST_TRUNC 一致，避免 fp32 算出的值 TRUNC 后跳变不均。
4. **`dt == dt == ge::DT_BF16` 型连写比较**（grip_lab host L38）在 C++ 里是 `(dt==dt)==DT_BF16` 即 `(true)==2` 恒假——分支静默死码不报错。dtype 分派逐支写 `dt==ge::DT_XX`，不要链式。
5. **广播标量输入被核号偏移读错**（grip_lab kernel L25-27 三个 GlobalBuffer 都 `+startPointer`）：start/stop/num_axes 是 1 元素张量，多核时核 1 起就偏出合法区——分核改造时输出侧偏移与标量输入侧偏移必须分开处理。
6. **Tangefly 的 `TREAT_AS(int32_t)` 标量→向量中转**（L139-142）：fp32 UB 槽按 int32 写入整型再 CAST_ROUND 转回——设备端"整型数进向量通路"的标准桥，比 SetValue 标量往返少一次标量域同步。
7. **PIPE_S/PIPE_V 成对 TQueSync**（Tangefly L98-100、L123-148）：标量写（S）与向量读（V）跨流水必须成对同步，且方向不能省——单边 SetFlag 会随机挂死或读到旧值。
8. **expand 多轮广播的中间结果落点选择**：把题做队/跷家人用 GM 回搬（正确但多两趟 DMA），Estelle 用 workspace 乒乓（少一趟），逻格 Broadcast 用逐元素下标映射（零中间物但 O(n·dims) 标量）——三条路线覆盖"轮数×数据量"权衡，选型依据是广播轮数 cnt：cnt≥2 才值得 workspace。
9. **int64 在 310b 按 int32 处理**（把题做队 expand.cpp L14-15 `ExpandKernel<int32_t,2>`；Estelle kernel L181-185 拆高低位）：310b 向量单元 32 位为主，64 位元素一律拆半或重解释——模板参数带 `operatorTimes` 把"元素数×2"折进编译期。
10. **DataCopyPad 的右补 pad 填 dtype 特定值**（xju splineconv L298-316）：float 补 0.0f、bf16 补 `ToBfloat16(0.0f)`、补齐数 `(8-cOut%8)%8` 按 8 元素向量粒度——pad 数与 dstStride（32B 块差）是两个独立参数，混用必错。
11. **原子加后必须 Cache 一致化再读**（xju L63-70）：`SetAtomicAdd` 写完 GM，别的核要读——`SyncAll + DataCacheCleanAndInvalid<ENTIRE_DATA_CACHE>` 双管齐下，缺一读旧值（CacheLine 参数按数据量选 SINGLE/ENTIRE）。
12. **权重行尾 pad 到 32B 后行距用 pitch 而非 cOut**（ceprei L465-470、xju L99-101）：DataCopyExtParams.dstStride 按 `(rowStride*esz - roundedRowBytes)/32` 算——dstStride 单位是 32B 块不是字节（ceprei 除以 32，xju 也除 32），字节直填必越界。
13. **TPipe 放类外**（ceprei L668-673 注释）：官方优化指南——TPipe 在算子类内创建会阻断编译器标量折叠优化；XDU/jnu 等同此法。
14. **Host 不能读张量数据做逻辑分支的边界**：jnu host L183 注释直书"This function reads descriptors/attributes only...tensor values (including edge endpoints and coordinates) stay on device"——但 linspace 各队（grip_lab L13/逻格 L87-96）都读了 num_axes（标量属性性输入）——**元数据型小张量 host 读是惯例，数据型大张量 host 读是禁忌**；边界要自己判。
15. **solve 奇异性的两种处置**：xju `AscendC::Trap()`（L100-102/L153-154，注释"do not divide or fabricate one"）直接炸核；hit 用 `1e30f` 哨兵值（L272）标记残差失败让上层回退——Trap 简单粗暴但评测环境可能不给容错，哨兵+回退链更工程化。
16. **Jacobi/迭代法的"数据驱动定向"**（njust Gate L5735-5741）：比较正/反对角最小模长决定行序翻转（flip），再统一走固定门限 `least>=2.25*off`——迭代法收敛域靠输入重排扩张，而门限本身保持常量。
17. **快路必须带完整 fallback 且 fallback 结果要标记**（njust L5698-5703 `Lanen64_SplitNeedsFallback` 魔数 0x53474a46"SGJF"/`Lanen64_MarkFallbackIR` 写 0x4e324952"IR2N"）：多段链式回退用 workspace 魔数传递状态——"哪条路成功了"是跨核共享信息。
18. **lstsq 残差输出是否存在的两种表达**：gcw 用 `m>n || LSTSQ_SQUARE_RESIDUAL` flag（L172）+ 空输出 shape{0}（L174）；qunzhongjia 特化档直接 residuals=nullptr（L1829 注释）——设备侧判"residuals 是不是有效指针"两种途径：tiling flag 与 host 拒绝分配。
19. **XDU 的 KERNEL_TASK_TYPE 阈值分级**（L298-301）：同一入口按 tiling key 数值换 AIV_ONLY→MIX_AIV_1_0→MIX_AIC_1_2——核型是 tiling 的一部分不是编译期常量，host 按规模选档。
20. **gcw 的 `context->GetTilingData<TemplateTilingData>()` 直取结构体**（L349-350）：省 GET_TILING_DATA 宏的序列化——host 侧结构体直接指针写入，与 `GET_TILING_DATA_WITH_STRUCT` 设备侧配对。

---

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（反面实录）

| # | 位置 | 问题 |
|---|---|---|
| 1 | TITR/lin_space.cpp kernel L110（int8）、L128（uint8） | `fp32X2 = static_cast<float>(tmp1hf(0))` 应为 `tmp2hf`——stop 读成 start，step=0，整序列恒 start；两分支同错，作者复制粘贴改漏 |
| 2 | grip_lab host L38 | `dt == dt == ge::DT_BF16` 连写比较恒假，bf16 档 NUM=6 死码，静默落到 fp32 档 |
| 3 | grip_lab kernel L25-27 | start/stop/num_axes 三个 1 元素 GlobalBuffer 全 `+startPointer` 偏移——多核时标量输入读错位（单核测试掩盖） |
| 4 | TITR host L59-61 | 算了 core_size/core_remain 分核参数，`aivNum=1` 强制单核——死配置（tiling 体积白增） |
| 5 | grip_lab host L46-53 | double 输入在 host 读值转 float 塞 tiling——fp64 精度被 host 侧截断成 fp32，kernel 拿不到原值 |
| 6 | 逻格 linspace host L70-100 | 为 8 个特化类算 CoreDataNum/TileNum/TailDataNum 全套分块参数，kernel 全部不用（特化类只做标量循环）——死 tiling |
| 7 | 逻格 linspace kernel L518-519 | key900（SP1）分支 `op.Init(...)` 后**没有 op.Process()**——单点场景 Init 完直接返回，输出区未写（对照其他分支都有 Process） |
| 8 | 载流子 kernel L114/L181/L188/L239 | `Muls(yLocal, xLocal, DTYPE_X(1.0f), ...)` 用乘 1.0 做类型搬运——X/Y dtype 不同时靠 Muls 隐式转换（能跑但依赖框架标量提升语义，Adds(0) 更规范） |
| 9 | 逻格 expand_vertical.h L34 | `stride_loop = stride / tilelength` 若 stride < tilelength 则 0——循环体不跑，只剩 tail 路径；tilelength > stride 时（host 未约束）主数据静默丢失 |
| 10 | 逻格 expand_vertical.h L58-64 | 尾块 int64/bool 退标量逐元素循环且**循环内每元素重复 GetValue 同一地址**（k 与 m 双层但 tmp 只依赖 k）——写法正确但把最贵路径放在最常见尾块上 |
| 11 | Estelle expand kernel L182 | `uint8_t tmp = (filled+31)/32*32;` 变量名类型与用途（元素数）不符且赋给 8 位——filled>255 时截断（实际 ub_buf_elems 受限时未触发，潜伏雷） |
| 12 | xju solve kernel L92 | 列提取 `col.GetValue((i-j)*8)` 用 **8 元素步长读 n-j 行的列块**——依赖 DataCopyPad 按 32B 块落地的副作用（真实行距 (p-1)*4 字节＝(p-1) 个 float，.GetValue 步长 8 隐含每行 2 个 32B 块，仅 p=16 成立）；p≠16 静默读错 |

### 4.2 读者容易踩的坑（解读陷阱）

1. **"单核 SetBlockDim(1)"不一定是偷懒**：linspace/expand/replpad 六份单核全是 310b 平台（标量输出量小、核间同步开销不划算）；solve/lstsq 全家多核——平台决定核数，别拿 310b 代码当 910B 模板。
2. **TILING_KEY_IS 与 GetTilingData 的配对**：逻格 linspace key900 分支漏 Process（4.1#7）就是"加分支忘配执行体"——每加一个 key 先 grep kernel 侧同名分支有没有执行体。
3. **31 的偏差**：`4095`（DataCopy blockCount 上限 4096 减 1，把题做队 L104）与 `4096`（元素计数）混用是大批量 DMA 经典 off-by-one；把题做队用 4095 行+尾部单独一批的写法是安全范式。
4. **lstsq 的 m/n 语义**：A[m×n]（m≥n），解 x[n×k]；但 solve 的 A[n×n]——两个族变量名相同含义不同，抄代码先对 shape 约定（gcw L147 `require(c.m >= c.n)` 是 lstsq 独有校验）。
5. **residuals 输出可能根本不存在**：gcw shape{0}（L174）、qunzhongjia nullptr（L1829）——kernel 里写 residuals 前必须判 tiling flag 或判空，方阵特化档直接不写。
6. **QR/UL/求逆三路线与 pinv 的关系**：solve 族 5 家全部 LU（部分极小规模走 GJ/求逆），lstsq 族 4 家全部 QR（Householder）或"方阵退化走 LU"（qunzhongjia BlockLu 专供方阵）——**lstsq≠solve+pinv 的实现拼装，而是 QR 一条龙**；09/21/26/32 号 pinv 族的 SVD 路线在此零复用。
7. **"增广矩阵"两义**：solve 的 [A|B]（消元时 B 跟着走，TITR/xju 是分开存 B 再同步行交换）与 GJ 的 [A|I]（njust L85 直接造单位阵求逆）——GJ 求逆路线内存翻倍但消元后直接 Gather 解，两种增广别混淆。
8. **原子加的 dtype 限制**：`SetAtomicAdd<float>` 通用，但 half/bf16 原子加支持有限（xju 全 fp32 累加、输出才 Cast 回 bf16）——中间量升 fp32 是原子聚合的前提。
9. **320B/4096 的 UB 预算错觉**：Estelle L10 `UB_BYTES=240*1024`（注释写 248KB）是"向量可用区"而非物理 UB——InitBuffer 前先扣系统占用，各队预算数字全不同（ceprei 按 tiling 传，xju 按 cacheLimit=32768/36864 元素）。
10. **XDU 的 Zq1/Zq2/Zq3/Zq5 等短类型名**是构建期宏注入的别名（obfuscation），读代码先还原成 int8_t/int32_t 等——直接按字面理解会误判模板参数。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 linspace 族对比（4 份，全 310b）

| 维度 | TITR | Tangefly | grip_lab | 逻格创新 |
|---|---|---|---|---|
| 核数 | 1（L59 死配置） | 1（L8） | 自适应多核（L64） | 1（隐含） |
| 输出通路 | 标量直写 GM | UB 队列+DataCopy | 标量直写/uint8 走队列 | 标量直写 GM |
| step 计算 | fp32 逐轮 Muls/Adds | fp32 一次预算 | fp32 一次预算 | fp32 一次预算+int8 降 half |
| 端点保障 | 无（累乘） | 无 | 无 | **两端直写**（L424-425） |
| dtype 覆盖 | 7 类 | 8 类（含 double 桩） | 8 类 | 7 类+单点特化 key900 |
| 重大缺陷 | int8/uint8 stop 读错（L110/128） | uint8 双 CAST_FLOOR 精度可疑 | L38 死分支+标量输入错偏移 | key900 漏 Process |
| 特色 | 全 dtype 分支模板 | PIPE_S/V 同步教学 | host 读 num_axes | 端点直写+特化单点 |

### 5.2 expand 族对比（4 份，全 310b，全单核）

| 维度 | Estelle_Bright | 把题做队 | 跷家人 | 逻格创新 |
|---|---|---|---|---|
| 广播分解 | (outer,inner,repeat)×3 段 | 5 维 shapeList+lastExpandDim | stride 分层 5 组 | shape/shapefull 双数组 |
| 中间物 | dst↔workspace 乒乓 | GM 回搬×每维 | GM 回搬×每维 | 无（逐元素映射） |
| 复制手法 | 位型 Duplicate/倍增/多行 Pad | 4095 行批量 Pad | 逐 tile CopyIn/CopyOut | 1 行×对齐段 / 整块×expand_times |
| int64 | 拆 32 位掩码填充 | operatorTimes=2 按 int32 | 未特化 | 尾块标量循环 |
| 性能档 | 3 档自适应（step>1 快路） | 三档 UB 容量分派 | 单一循环 | 3 类分派 |
| 适合场景 | 多维任意广播 | 大张量逐维展开 | 中小张量分层复制 | 少量维+大行宽 |

### 5.3 splineconv 族对比（5 份，910B 电力赛）

| 维度 | NJPJI | ceprei | xju | jnu | xjtu |
|---|---|---|---|---|---|
| 分核 | 按节点区间 | 按节点区间（多轮 wave） | 按边区间+原子聚合 | 模板分派 9 策略 | 按节点/边 owner 波次 |
| 聚合 | UB acc 每核自有 | UB acc+Kahan | **GM 原子加** | CSR 归核+多种 zero owner | 补偿双槽累加 |
| B 样条 | 闭式 BSpline（L235） | 闭式+查表消模 | 闭式+合并跳零槽 | 同 xju 数学 | Polynomial 逐次 |
| 权重管理 | UB 缓存 64KB | UB 全量预热+批量槽 | UB 缓存 36KB/流式双缓冲 | 各策略自持 | 流式/常驻分档 |
| 精度 | fp32 累加 | **Kahan 长求和** | fp32 原子 | fp32 | **双槽补偿** |
| 规模上限 | C≤128 | slots≤64 | kernel≤64 | CI/CO≤128 桶 | NODE_LOG≤96 |
| 特色 | 整块输出 | TPipe 类外+CSR | SetAtomicAdd+Cache 一致化 | 462 模板项+workspace 裁剪 | KERNEL_TASK_TYPE 分级 |

### 5.4 solve 族对比（5 份，910B 电力赛）

| 维度 | xju | hit | ruby0451 | littlefairy | njust |
|---|---|---|---|---|---|
| 算法 | 行主序 LU+列主元+2 轮精化 | 5 档（Tiny/Batch/CoopGJ/GJ/大 Solver） | 列主序 GJ+spill 分层 | LU 面板/求逆/QR 多路线 | GJ[AI]+Jacobi20+Dekker 残差 |
| 分核 | batch 步进 | batch/job 波次 | batch+协作 lane | batch 波次+AIC/AIV 分工 | batch+quad 行分片 |
| 主元 | 标量扫描列块 | **active 位掩码+门限启发** | 全向量化 ORDER_VALUE_INDEX | 各面板自持 | WholeReduceMax 取 index |
| 精度 | TwoSum+Dekker 精化 | 残差门控精化 | 残差精化 | 精化各档 | **4097 拆位+残差门控** |
| 奇异处置 | Trap() | 哨兵 1e30+回退 | 无显式 | 无显式 | Gate 数据定向+fallback 链 |
| 核型 | AIV | AIV | AIV | AIC+AIV 混合 | AIV+AIC 混合 |
| 行数 | 664 | 2,208 | 3,181 | 4,908 | 6,116 |

### 5.5 lstsq 族对比（4 份，910B 电力赛）

| 维度 | FalseShare | gcw | XDU | qunzhongjia |
|---|---|---|---|---|
| 主算法 | QR(Orthogonal)+驻留消元+精化 | LU/QR 多头（p8_panel） | QR 统一域+LU 面板+补偿 | Householder QR+BlockLu 方阵特化 |
| host 设计 | 常规 | **Plan 计划器+异常校验+1GiB 守卫** | 复杂 tiling（74 文件分层） | 六 CASE 直配 |
| 精度 | fp32 | fp32 | **Dekker 全家桶+Newton 除法** | double-double 十槽 |
| 残差输出 | 全档支持 | shape{0} 语义 | 全档支持 | 方阵特化档 nullptr |
| 核型 | AIC+AIV | AIV | AIV→MIX 分级 | AIV→MIV 分级 |
| 特色 | 入口 4096 对齐 | GetTilingData 直取 | noinline 冷路径+TryTask | GetReduceRepeatMaxMinSpr |

### 5.6 与我方可迁移清单（按收益排序）

1. **原子聚合标准件**（xju splineconv L570-611）：`SetAtomicAdd<float>` scatter + `SyncAll` + `DataCacheCleanAndInvalid` 收尾——我方任何多核 scatter-reduce（散点聚合、图算子、histogram 类）直接套用；比"UB 聚合+CrossCore 归并树"少一个同步阶段。
2. **跨行抽列 DMA**（载流子 L277-281）：`DataCopyExtParams{行数, 抽取宽, 源行距}` 一次抽多行固定列——我方 transpose/列采样/pad 边界场景标准件。
3. **Brcb+MulAddDst 全列消元**（njust L121-124）：GJ/LU 消元内层折叠单指令——我方若做矩阵分解类算子必抄；配套 active 位掩码（hit L146）省置零与分支。
4. **主元门限启发**（hit L189-201）：乐观候选+位型门限判"是否值得全列归约"——pivot 搜索类开销折半的通用思路，与 5.6#3 组合使用。
5. **TwoSum/Dekker 补偿库**（XDU L53-90 全套 + xju solve L113-117 + njust 4097 拆位）：三队独立收敛的 fp32 补偿算术（Sum/Product/Divide 三件套+volatile/no-contract 双策略）——我方所有"fp32 长累加精度不足"场景的现成答案；Kahan 只加长求和层（ceprei L584 注释）是配套纪律。
6. **noinline 冷路径分离**（XDU L122-156）：fast/cold 双路径把回退分支抽离热函数——我方所有"TryXxx 失败才走全量"结构的标准写法；配套 XDU TryTask 返回值+KERNEL_TASK_TYPE 阈值分级（L298-301）。
7. **权重/查表 UB 缓存+变化才换**（NJPJI L82-87）：`缓存容量≤64KB 才启用 + index 变了才 DMA`——我方 weight-stationary 类算子（卷积权重复用、查表激活）通用。
8. **4095 行顶格批量 DataCopyPad**（把题做队 L104-137）：blockCount 上限安全用法+dstStride 行距展开——我方 expand/tile/重复填充场景省 90% DMA 条数。
9. **dst/workspace 乒乓多轮展开**（Estelle L88-106）：多轮广播免第三缓冲——我方多维广播/多级 scatter 场景省 workspace 一半。
10. **host Plan 计划器+require 校验链**（gcw lstsq_plan.h 全文）：shape 推断/workspace 溢出守卫（1GiB 上限）/输出复核集中一处——我方 host tiling 复杂度超过 100 行时按此重构。
11. **系统开销裁剪宏**（ruby0451 L102-131 + jnu L73-82）：小 AIV 模式条件替换 SetSysWorkspaceForce/set_ffts_base_addr/icache_preload——我方小算子省三笔框架固定开销。
12. **GetReduceRepeatMaxMinSpr 直取归约下标**（qunzhongjia L29-39）：argmax 类归约零二次扫描——替代我方"归约后标量重扫"。
13. **端点直写+步长一次预算**（逻格 linspace L424-425 + Tangefly L31）：linspace/等差生成类（我方若做 position embedding/arange）的精度保险。
14. **`dt == dt == DT` 连写比较反例**（grip_lab L38）：代码评审 checklist 加一条——dtype 分派禁链式比较。
