# 52_copysign族13份对照注释

> 族路径：`_算子族任务清单.json "op":"copysign"`，13 份（S5 挑战性能 12 + S5 基础性能 1），全部路径有效无失效。
> 核心代码（op_host + op_kernel，剔除 cmake/scripts/build_out）约 10,038 行，全部逐行读完。
> md5 盘点结论：**无整文件同源副本**（13 份所有核心文件 md5 互不相同）；但存在"同手法同源"：见一节末尾对照表。
> 实际读取行数：约 10,038 行核心代码（含 1 份 unzip 包内 run 文件跳过、cmake 模板只扫标题）。

---

## 一、实现方式（每份一小节带行号 + 同源对照表）

### 1.1 -1us（S5/挑战性能/-1us/Copysign）—— 5 个 tiling key，位运算派，host 维度压缩

**kernel 入口** `op_kernel/copysign.cpp`（42 行）
- L14-41：`TILING_KEY_IS(0/1/2/3/4)` 五路分流，每路 `GET_TILING_DATA_WITH_STRUCT` 取不同 tiling 结构后实例化对应模板类。

**common.h（op_host，32 行）**
- L23-28：`template<typename T> using U = conditional<sizeof(T)==2, int16_t, int32_t>`——按类型宽度选整数域，全族通用的类型重解释工具。

**CopysignSpec0（copysign_spec0.h，154 行）—— 同 shape 向量快路径**
- L31-39：`totalBlockNum = (totalNum+blockSize-1)/blockSize`，`blockDiv/blockMod` 分核，**余数块分给前 blockMod 个核**（L34-35：`blockBegin = coreIndex*blockDiv + (coreIndex<blockMod ? coreIndex : blockMod)`）。
- L41：`shiftBits = sizeof(T)*8-1`（15 或 31）。
- L54-56：`InitBuffer(X1Que/X2Que/YQue, BUFFER_NUM=2, ITER_BYTES_SIZE_0+32)`，ITER=8192B。
- L105-106：`ShiftRight(x2, shiftBits); ShiftLeft(x2, shiftBits)` ——移位往返把 x2 的符号位提取到最高位（整数域，不用 And）。
- L108：`Abs(x1Local, x1Local, calNum)`——x1 清符号位。
- L122-124：`if constexpr (sizeof(T)==4) calNum <<= 1;`——**Or 只有 16 位版本，float 要按 uint16 粒度算 2 倍个数**。
- L125：`Or(yLocalUint16, x1LocalUint16, x2LocalUint16, calNum)`——16 位域 Or 拼接。

**CopysignSpec1（spec1.h，125 行）—— 同 shape 标量慢路径**
- L85-94：逐元素 `GetValue` + `reinterpret_cast<U<>>` + `(valMask & x1) | (signMask & x2)` + `SetValue`（L89-91）。L49-50：`signMask = 1<<(bits-1); valMask = ~signMask`。标量版纯整数位运算。

**CopysignSpec2（spec2.h，149 行）—— 3 维广播，x2 复用**
- L24-38：按 batch 切核（第 0 维），`x2BatchSize=shapeInf[2]`，`x1BatchSize=shapeInf[1]*x2BatchSize`。
- L59-77：外层 batch 搬一份 x2（L79-88 `CopyInX2`），内层 `for j<shapeInf[1]` 循环搬 x1 行、`Compute(x2Local)`（L64-73）——**一份 x2 反复用 shapeInf[1] 次**。
- L106-114：标量位运算（同 Spec1 手法）。

**CopysignSpec3（spec3.h，179 行）—— 中间维广播，行批处理**
- L5：`ITER_ROW_NUM 8`——一次搬 8 行 x1。
- L43-47：float 时 `calNum = shapeInf2Pad*2`（同 Or 16 位 trick）。
- L67-79：每行 x2 预提符号（`ComputeX2` L104-108 ShiftRight/ShiftLeft），8 行 x1 一起 `Abs`（L121），L136-141 逐行 `Or` 拼接。
- L95-99/L149-151：`DataCopyExtParams{rowNum, ...}` 2D 搬入/搬出。

**CopysignMultSca（mult_sca.h，160 行）—— 任意广播通用标量版**
- L55-70：从尾向头算 stride：某维 `x1shape==1` 则 `x1stride=0`（广播维零步长）。
- L100-125：逐元素循环 `addr1/addr2` 展开（L107-110），`Cal` 标量位运算（L137-144），**WRITEBACK=1024 攒批**：攒满 1024 个结果才 `EnQue`+`DataCopyPad` 一次（L101, L116-124）。

**host（op_host/copysign.cpp，184 行）**
- L44-68：**相邻同广播状态维度合并（zip）**：`tag` 记录当前维是 x1 大还是 x2 大，同 tag 相邻维 `zipInf1[p] *= shapeInf1[i]` 压缩成一个维度（L52-68）——把多维广播折叠成最多 3 段。
- L94-110：全等 → key0/1；L115-129：`zipDimNum==3 && 中间维不同` → key2/key3（第 0 维≥40 用第 0 维切核，否则第 1 维切核）；L134-151：其他 → key4 任意广播。
- L11：`CORENUM = 40`（910B AIV 数）。

**NaN 语义**：位运算手法（ShiftRight/Left+Abs+Or 或 valMask/signMask），NaN payload 原样保留、符号位来自 x2，**天然正确**。

### 1.2 Neptune8（S5/挑战性能/Neptune8/Copysign）—— 3 类模板，大核小核二级分核

**kernel（416 行）**
- CopysignOpBroadcast（L12-137，任意广播标量版）：L25-36 大核/小核二级分核（`nAcores` 个核多分 1 block，`globalIndex` 修正 L32）；L39-46 `dimSuffix` 后缀积数组；L92-114 逐元素：每元素按维展开算 other 偏移（L96-98：`shapeInput[j]>shapeOther[j] ? 0 : curDimensionInput`），位运算 `(valMask16 & a) | (signMask16 & b)`（L103-111，16/32 位两分支）。
- CopysignOpBroadcastOne（L144-273，单维广播向量版）：L196-204 主循环按 `nPerCopy=4` 批处理；L232-250 Compute：`ShiftRight/ShiftLeft`（15/31）提 x2 符号 → `Abs(input)` → `Or(outUint, ..., batchDataSize)`；float 时 `Or(..., batchDataSize*2)`（L249）。
- CopysignOp（L281-393，无广播向量版）：L345-357 同手法；L349-351 先算 other（省一拍），`DataCopy(inputLocal, inputGm[...], curElem)` 手动进队列再 DeQue（L351-353）。
- 入口 L395-416：key0/1/2 三路。

**host（184 行）**
- L14-16/L85：`TENSOR_NUM/BUFFER_NUM` 按场景调整；L85 `maxBlockPerIter = ub_size/BUFFER_NUM/TENSOR_NUM/BLOCK_SIZE`——用真实 UB 大小反推每次迭代块数。
- L57-80：`needBroadcast>1 → key0`，`=1 → key1`（记录 `broadcastDim/batchDataSize`），`0 → key2`。
- L89-90：`while (totalBlocks <= 5*nCores && nCores > 1) nCores /= 2;`——**数据量小就减半核数**，避免 40 核切小数据。
- L106-107：batch 数小于核数时用 batch 数当核数。

### 1.3 NoOne（S5/挑战性能/NoOne/Copysign）—— And+Or 派，x2 标量常驻 UB

**kernel（326 行）**
- KernelCopysign（L6-160）：mode 0/1/10/11 四种（L89-107：11=双广播全标量搬；1=x2 广播；10=x1 广播反向复用；0=都连续）。
- L62-83：`getIndexX1/getIndexX2` 广播索引展开（`if(xShape[i]!=1)` 才累加 stride）。
- L118-123（float 分支）：**And+Or 法**——`Abs(x1)` → `Duplicate(yLocal<uint32>, 0x80000000)` → `And(yU16, x2U16, yU16, num*2)` → `Or(yU16, x1U16, yU16, num*2)`；L118-119 注释：**"And 和 Or 不支持32位运算，需要转换为16位"**。
- L124-131（half 分支）：`Duplicate(yU16, 0x8000)` → `And` → `Or`，num 个。
- KernelCopysignSingle（L162-278，x2 标量场景 key20）：Init 一次性 `Duplicate(x2Local, x2Gm.GetValue(0), tileDataNum)`（L202）+ `And(x2, 0x8000/0x80000000)` 提符号（L203-211），**x2Local 用 TBuf 常驻**（L268），后续每 tile 只算 x1 侧（L242-252）。

**host（166 行）**
- L58-68：`x2Size==1 → key20`；`x1NeedBroadcast && x2NeedBroadcast → key11`；只有 x1 → key10；只有 x2 → key1；都不 → key0。
- L76-98：`tileBlockNum = ubSize/BLOCK_SIZE/BUFFER_NUM/3` 反推 tile 大小；L82-85 大核小核切分（tailBlockNum 个核多一块）。

### 1.4 RequiescatInPace（S5/挑战性能/RequiescatInPace/Copysign）—— 从 gcd/lcm 算子魔改，ShiftLeft/Right 代替 Abs

**kernel（411 行）**
- 类名 `KernelGcd`/`LcmKernalFastBroadCast`、宏 `GcdLikely16/GcdLikely32`——**直接从 gcd/lcm 算子复制改名**。
- GcdLikely16（L87-97）：`ShiftLeft(a,1); ShiftRight(a,1)`——**左移 1 位再右移 1 位 = 清最高符号位，位模式等价 Abs，且不占浮点单元**；`ShiftRight(b,15); ShiftLeft(b,15)` 提符号；`Or(c, a, b, TILE_SIZE)`。
- GcdLikely32（L99-112）：Shift 在 uint32 域（t31=31），**Or 仍转 uint16 域 `2*TILE_SIZE`**（L111）。
- ProcessFast（L128-136）：`for i=GetBlockIdx()*TILE_SIZE; i<sizeX1; i+=TILE_SIZE*GetBlockNum()` 跨步分块。
- LcmKernalFastBroadCast（L151-370，status==1 广播路径）：L278-289 起点 3 维坐标展开算 `idx2`；L290-358 步进维护 `i0/i1/i2/j0/j1/j2/idx2`（L335-357：内层维走完 `idx2-=s0` 回退），每段 `CopyInX1(i,sz)+CopyInX2(idx2,sz)+Compute+CopyOut`。
- 入口 L371-411：`status==1 → 广播版，else → KernelGcd`。

**host（115 行）**
- L46-50：任一维 `n1[i]!=n2[i] → status=1`（广播）；L51：`size <= num_cores*alignment → status=0`（单核小数据）。
- L55-57：`length = (size-1)/num_cores+1; length += ((64-alignment)&(alignment-1));` 对齐到 64B。
- L59-65：`status==0 → SetBlockDim(1)`，否则满核。

### 1.5 Tangefly（S5/挑战性能/Tangefly/03-Copysign/Copysign）—— 9 个 tiling key、And+Or repeat-stride、模板编译期广播开关

**kernel（701 行）**
- KernelCopysignBits（L10-148，无广播）：L40-50 float `tileRepeatTimes=(2*tileLength+127)/128`，half/bf16 `(tileLength+127)/128`——**And/Or 用 repeat-stride 形式，128 元素每 repeat**；L56-67 预 `Duplicate(CONST_TENSOR1=0x7fffffff/0x7fff)`、`CONST_TENSOR2=0x80000000/0x8000` 到 TBuf；L110-116：`And(u16Tensor1, u16Tensor1, constTensor1, 128, repeatTimes, {1,1,1,8,8,0})`——**And 的 repeat-stride 高级用法**（128 每 repeat + 8 stride），比普通循环 And 少指令；`Or(u16Tensor3, ..., 2*length)`。
- KernelCopysignBC（L150-340，广播组版）：L224-234 组索引经 `yStrides/x1Strides/x2Strides` 展开；L232-233 `X1BC==1 ? groupIndex : groupIndex*groupLength`——广播端偏移不乘组内长度；L265-285 CopyIn：**广播端 `GetValue(1个)+Duplicate(length个)` 代替 DataCopy**（L270-271, L277-278）；Compute 与 Bits 相同（L287-312）。
- KernelCopysignBCExpand（L342-571，小批合并版）：L342 `template<..., int32_t X1BC_, int32_t X2BC_>` **广播开关做成模板参数**（编译期分支零开销）；L438-435 CopyInV2：`groupLength==groupLengthAligned` 时 x1 一次 `DataCopy(count*groupLengthAligned)` 连续大块（L454-457）；L459-466 x2 广播端逐组 Duplicate；L531-552 CopyOutV2：对齐时一次搬回，不对齐逐组 `DataCopyPad` 并 `localOffset += groupLengthAligned` 跳过 padding。
- 入口 L573-701：key0/1/2（三 dtype 无广播）、key3/4/5（广播）、key6/7/8（小批展开，按 X1BC/X2BC 四组合实例化模板，L616-640）。

**host（623 行）**
- L40-102 `computeTilingArgs`：对齐 32B×BUFFER_NUM → 核间 head/tail → 核内 tile（L55-59：`repeatBytes=512` 对齐注释"为了512字节对齐搬运效果最佳"）。
- L143-163 `broadcastShape/getStrides`：广播维 stride=0（L176-177）。
- L308-323：**去掉尾部全 1 维**（L310-319 flag 技巧）；L322-323 `X1BC/X2BC` 由末维是否为 1 决定。
- L330-337：**相邻广播状态相同的维折叠成 group**（`!( ( !(a_tt^a_t) && !(b_tt^b_t) ) )` 时 break）。
- L355-358：groupNum 分核 head/tail。
- L410-502 vs L503-578：`groupLengthAligned*2 <= bufferLength → MINI BATCH（key6/7/8）`，多个 group 合并进一个 tile 一次算；否则 NORM BATCH（key3/4/5）。
- L10：`ENABLE_PRINT=1` 宏控打印（提交版忘关——host 侧 printf 代价小，但仍是坏味道）。

### 1.6 ikuyo（S5/挑战性能/ikuyo/Copysign）—— 浮点比较派（快路径例外），bf16 手写转换

**kernel（478 行）**
- CopySign（key3，L15-196，末维广播）：L113-160 x2 末维为 1 时：取 x2 标量算 `x2Sign = (x2 >= 0.0f)`（L127-135，bf16 用 `ToFloat`），逐元素 `y = x2Sign ? (x1>=0? x1 : -x1) : (x1>=0? -x1 : x1)`（L137-153）——**浮点比较 + 手动取负**；L173-187 x2 多维时逐元素比较。
- CopySign_SP（key1，L199-315，无广播）：L288-306 **ShiftLeft(1)/ShiftRight(1) 清 x1 符号**（不用 Abs/And！）+ ShiftRight/Left(31/15) 提 x2 符号 + `Or(u16, ..., calcLength*2)`（float）/ `calcLength`（half）。L264：`for offset = blockIdx*tileLength; offset<totalLength; offset += blockNum*tileLength` 跨步循环。
- CopySign_CS3（key2，L318-459，3 维广播）：L401-411 x2 行预取+提符号常驻；L413-457 沿 `offset1` 步进逐行 Abs+Or，`idx1==bcLength` 时换行重新搬 x2 并重提符号（L440-456）。
- 入口 L462-477：key1/2/3。

**host（139 行）**
- L68-74：`totalLength==totalLength2 → key1`（≤8192 单核，否则 40 核）；L75-77：不等 → key2；L78-82：key3 `SetBlockDim(totalLength/dim[末维])`——**按末维行数切核**。

### 1.7 meaningful（S5/挑战性能/meaningful/Copysign）—— And+Add 整数加法拼接派，有实测成绩注释

**kernel（380 行）**
- CopysignScalar（key1，L6-53）：L31-37（float）：`d = (*p2)&0x80000000; (*p1)&=0x7fffffff; (*p1)+=d;`——**清符号位后用加法代替 Or**（符号位已清零，加法无进位冲突=Or）；L41-45（half）：同法 int16。纯标量 `GetValue/SetValue`。
- CopysignVector（key2，L56-169）：L76-89 预 `Duplicate(X1=0x80000000, X2=0x7fffffff)` 掩码常驻 TBuf；L129-137（float）：`And(x1_16bit, x1_16bit, X2, length*2)`（x1 & 0x7fffffff）→ `And(x2_16bit, x2_16bit, X1, length*2)`（x2 & 0x80000000）→ **`Add(y32, x1_32, x2_32, length)` 整数加法拼接**；L141-145（half）：And+Add 在 int16 域。L65-67：`SetL2CacheHint(CACHE_MODE_DISABLE)`。L95-103：尾块 `t<32/sizeof(T) → 32B`、`t<8 → 8` 最小粒度保护。L160：`LEN=3064(float)/6128(half)` 怪数——UB 调优残留。
- CopysignBroad（key3，L171-348）：L220-228 从 blockIdx 算起始多维坐标 idx1/idx2；L240-265 沿末维整段搬，`idx[2]++` 步进+进位维护 idx1/idx2；Compute 同 And+Add（L304-321）。
- **文件尾 L374-380 实测成绩注释**：`Case1: Wrong answer / Case2: Pass, Result: 8.1036 / Case3: Run failed! / Case4: Pass, Result: 13.6588 / Case5: Pass, Result: 333.731`。

**host（159 行）**
- L45-62：`size1==size2`：`size<=10000 → key1`（标量）否则 key2（向量）；L64-70：末维相同且 ≤3000 → key3（广播快路径）；L72-79：其他 → key4。
- L83-96：**把 n1/n2 压成"零 stride"形式**（L88-92 相同前缀 stride 置 0，L93-94 左移一位丢掉第一维）。

### 1.8 双点博物馆真好玩（S5/挑战性能/双点博物馆真好玩/copysign）—— 浮点比较/除法派，-0 翻车现场

**kernel（copysign.cpp 463 行）**
- CopySign（key0，L7-141，无广播向量版）：L61-71（float）：`Abs(input)` → `ShiftRight(other32, 31)`+`ShiftLeft(other32, 31)` 提符号 → `Or(out32, other32, input32, curElem*2)`；L72-101（half）同法。**位运算派**。L102-110 注释着被废弃的 `Abs→Div→Mul` 除法法。
- KernelCopySignFloat（key1，L143-290）：L196-260：x2 预搬+提符号（L200-211），`for i<mid` 内层：`Abs(inputLocal)` → `Or(out, other, input, piter*2)`（L231-244）；L268-278 外层 `for i<coreDataNum for j<pre` 双层循环，**每个 j 重新 copyOther**（L270-272）——x2 搬运重复 pre 次，浪费。
- KernelCopySignNoPre（key2，L293-423）：L329-411 逐行循环，`i/mid != midIndx` 时才重新搬 x2（L350-368）；L341/L359：`PipeBarrier<PIPE_V>()` 手动插 Vector 屏障；L378-400：Abs + `PipeBarrier` + Or。
- 入口 L426-462：key0/1/2 × float/half 模板。

**copysignSame.cpp（162 行）**：KernelCopySignSame（L10-121）——同 shape 版，**入口整体被注释掉（L125-162），死代码**。L63-91：`Abs` 后逐元素 `if (now < 0) 输出 -absValue else absValue`——**浮点比较法，x2=-0.0 时 `<0` 为 false → 输出正号，翻车**。
**copysignfloat.h（116 行）**：KernelCopySignFloat 另一版，L54-64 逐元素 `if (value < 0 || value == -0)`——**`value==-0` 特判是踩过 -0 坑后的补丁**，但 `value==-0` 对 +0 也为 false、对 NaN 也为 false（NaN 取正号，符号语义错）。
**copybig.h（132 行）**：L67-70：**除法法**——`Abs(x2)/x2` 得 ±1 → `outputLocal = inputLocal * signLocal`（运算符重载 Mul）。**x2=±0 时 0/0=NaN，输出 NaN，彻底翻车**。
**copybf16.h（111 行）**：bf16 专版：`Cast(castLocal, inputLocal, CAST_NONE)` 转 fp32 → 逐元素 `if (now < 0)` 取负（L63-76）→ `Cast(outputLocal, castLocal, CAST_TRUNC)` 转回（L80）。-0 同样翻车。

**host（171 行）**
- L37-56：`inputLength==otherLength → key0`，nAcores/nBcores 分核；L57-106：广播 → 找第一个不同维算 `pre/mid/last`，`lenin==lenother → key2` 否则 key1；L101-105：`batch` 分核。

### 1.9 孵蛋（S5/挑战性能/孵蛋/Copysign_unzip）—— And+Or 派 + CompareScalar/Select 旧版 + workspace 奇偶黑魔法

**kernel（484 行）**
- 注释掉的旧版（L15-129）：`CompareScalar(work, b, 0, CMPMODE::GE)` + `Abs` + `Muls(c, a, -1)` + `Select(c, work, b, c, VSEL_TENSOR_TENSOR_MODE)`（L88-91）——浮点比较+Select 法的完整旧实现。
- KernelCopysign（L131-308）：L195-216 `Prepare()`：**常量掩码用 TQue<VECIN> 存放**，Duplicate 后 EnQue，Compute 时 DeQue 用完再 EnQue 回去（L251-252）——把常量当流式 tensor 复用（通常用 TBuf，此处用队列，据称可命中某些流水路径）。ComputeMode1（L232-255）：`And(a, a, work1, len*type); And(b, b, work2, len*type); Or(c, a, b, len*type)`。ComputeMode2（标量场景，L256-279）：`scalar<0 → Or(c, a, work2/0x8000, len)` 只置符号位，`否则 And(c, a, work1, len)` 只清符号位——**连 Abs 都省了**。
- L307：`chunksize = sizeof(T)==2 ? 9728 : 4864` 怪数（UB 调优）。
- 入口 L310-484：L320-327 按 `cacheline = data_type==1 ? 64 : 128` 分核；L336-348：**`workGm(0)%2 && len>threshold` 读 workspace 首元素奇偶决定是否阈值分段 Process**（L346-347 两次 Process 200K 分段），L356 `workGm(0)+=1` 跨调用持久计数器——黑魔法，疑为压某测点的 hack；L362-483 广播分支：段循环 + `coords[10]` 坐标展开（L422-442）算 other 偏移。

**host（116 行）**
- L15-19：申请 workspace（usrSize=256 + sysWorkspace）。
- L53-59：`other_size==1 → mode0`；`==input_size → mode1`；否则 mode2（广播）。
- L26-33：`tileBlockNum=(ubSize/BLOCK_SIZE)/3`，`tileDataNum` 反推。

### 1.10 宇宙不怎么闪烁（S5/挑战性能/宇宙不怎么闪烁/Copysign）—— CompareScalar+Select 派，board_cast 位编码，2D 搬出

**kernel（613 行）**
- KernelCopysign（L6-132，无广播）：L95-99：**`CompareScalar(cmp, other, T(0), CMPMODE::GE)` → `Abs` → `Muls(other, input, -1)` → `Select(out, cmp, input, other, VSEL_TENSOR_TENSOR_MODE)`** 四板斧。
- KernelCopysign<bfloat16_t> 特化（L134-266）：L224-233 bf16 **ReinterpretCast 成 fp16 后比较**（`Cast` 都省了，bf16 位模式高 16 位与 fp16 兼容比较）——省一次 Cast，聪明。
- KernelCopysignBoardCastVector（L268-427，3 维广播）：L298-300：**board_cast 用 uint8 位编码**：`otherStride_i = (board_cast>>i)&1 ^ 1`（1=正常 stride，0=广播维 stride 0）；L346-361 CopyIn 逐行：`dim1/dim2/dim3` 分解（L349-351）→ `otherID = dim1*otherStride1*otherDim2*otherDim3 + ...`（L353-355）→ 逐行 `DataCopyPad`（对齐 padding `alignVectorLength`）；L393-401 CopyOut：**一次 `DataCopyPad` blockCount=currentVector 的 2D 搬出**，`srcStride=(alignSize-(contentSize+31)/32*32)/32` 跳 UB 内 padding——把逐行搬出合并成一次。
- bf16 特化广播版（L429-591）同构。
- 入口 L593-613：`tiling_data.board_cast ? 广播版 : 无广播版`。

**host（166 行）**
- L29-45：`board_cast` 低 3 位记 input 广播维、高 3 位记 other 广播维（`input_dim<out_dim → board_cast |= 1<<i`）。
- L61-64：`ub_per_length` 每元素占 UB 系数表（float `(4*3+1)`，bf16 `(2*3+4*2+1)`——bf16 额外算 fp16 比较 buffer）。
- L66-93 广播分支：`block_per_vector`、`tile_vector = ub_size/ub_per_vector`；L94-110 无广播分支。

### 1.11 彳亍口巴（S5/基础性能/彳亍口巴/Copysign）—— 基础性能赛道，Adds 恒等复制扩展

**kernel（218 行）**
- KernelCopysign（key1，L5-89，无广播）：L27-29：`InitBuffer(inQueueInput, 1, 65792)` / `InitBuffer(inQueueOther, 1, 65280)`——**硬编码字节数吃满 UB**。L56-68（float）：`Abs` → `ShiftRight(u32, 31)`+`ShiftLeft(u32, 31)` → `Or(u16, ..., len*2)`；L64-67（half）同法 15。L23-26：`tileDataLenght=32768/sizeof`，尾块归并（`tailDataLenght==0 → tileDataLenght; loopCount--`）。
- KernelCopysignBC_1（key3，L90-200，单维广播）：L98-99 `group=GetBlockIdx()/repeat; within=GetBlockIdx()%repeat` 二级坐标。L124-147：x2 搬入提符号后，**`Adds(int32[off], int32, 0)` 恒等复制扩展 1→2→4→8→16 倍**（L132-135 四条指令把 interval 个符号扩成 16*interval）——对数加倍复制 trick。L146-157：`Compute(0)` 起跑后主循环 `CopyIn(i)+Compute(i, otherLocal)+CopyOut(i)`，x2 常驻复用。
- 入口 L201-217：key1/key3。

**host（116 行）**
- L15-50 广播分支：找第一个不同维 = `cycles`，前面连乘 = `repeat`，`interval = inputNum/cycles/repeat`；L32-38：`block=40/repeat`（每 group 的核数），bigNum/bigLength 切 cycles，`SetBlockDim(40)`。
- L51-70 非广播分支：`BLOCK_DIM=(inputLength+31)/32` 上限 40；L57-58：`inputLength<20480 → ALIGN_NUM=32/bytes`（小数据放宽对齐）；bigNum/bigLength/smallLength 分核。

### 1.12 榴莲真好吃（S5/挑战性能/榴莲真好吃/Copysign）—— Gather 法广播 + CompareScalar/Select 主算子，唯一大规模向量化索引

**kernel 主文件（135 行）**
- KernelCopysign（key1，L8-94，无广播）：L52-57：`Abs(out, input)` → `Muls(input, out, -1)` → `CompareScalar(selMask, other, +0.0, GE)` → `Select(out, selMask, out, input, VSEL_TENSOR_TENSOR_MODE)`——L54 注释"乘以-1应该没影响"。L27：`spaceSize = min(size*sizeof(T), (180/3)*1024)`——180KB/3 上限。
- 入口 L96-135：key1/2/3（2=大广播 Gather 版、3=小广播 spec 版）。

**copysign_broadcast.h（294 行，key2 大广播）**
- L62-106 `mapIndex`：**纯向量指令算线性索引**——`CreateVecIndex` 生成输出线性下标（L116），`Cast` 转 float → 逐维 `Div`（除以输出维长）→ `Cast(CAST_FLOOR)` 取整 → `Mul`（乘回维长）→ `Sub`（得该维坐标）→ `inputShape[dim]!=1` 时 `Muls(coord, stride)+Add(inputIdx, coord)`（L100-104）——把标量 for 循环的坐标分解全部向量化。
- L129-130：`GMbeginIndex=inputIdx(0); GMSize=inputIdx(iterSize-1)-GMbeginIndex+1`——**整段索引的 min/max 就是 GM 搬运范围**。
- L136-138：`SetFlag/WaitFlag<HardEvent::V_MTE2>` 手工同步（索引算完才能 DataCopy）。
- L142-160：整段 `DataCopy(inputOriginLocal, inputGm[GMbeginIndex], GMSize+15)` 到 UB → `Adds(inputIdx, -GMbeginIndex)` 相对化 → `ShiftLeft(idx, 2/1)` 转字节 → **`Gather(inputLocal, inputOriginLocal, idx_uint32, 0, iterSize)`** 按 Gather 重排。other 侧同构（L167-207）。
- L220-231：Abs/Muls/CompareScalar/Select 主算子（同 key1）。

**copysign_broadcast_aligned.h（330 行，对齐增强版，实际未被入口引用的死代码）**
- L106-237 `CopyInBroadcast`：`ReduceMax/ReduceMin(inputIdx_fp32)` 求索引范围（L115-118）→ 按 tile 分段 `DataCopyPad`（L133-153）→ `CompareScalar` 生成段内外 mask（L166-168）→ `Mins/Maxs/Adds` 夹取相对索引（L185-201）→ `Gather`（L226）→ 两次 `Select` 合并段内外（L234-235）。

**copysign_broadcast_sca.h（150 行，标量广播版）**
- L9-12：`replace_msb` 模板——`(dst & ~mask) | (src & mask)` 标量位运算。L105-113：向量化 mapIndex 算索引后，逐元素 `GetValue(inputIdx)/GetValue(otherIdx)/replace_msb/SetValue`。

**copysign_broadcast_spec.h（212 行，key3 小广播）**
- L34-40：`max_size_for_broadcast`；L51：**广播张量 ≤24K 元素时整个 src 一次 `DataCopyPad(srcLocal, srcGm, srcSize)` 进 UB**（L123）→ mapIndex → Gather（L134）——广播端不再分段。
- L141-158：`inputSize!=totalSize → Gather 广播路径，else → 普通 DataCopy`——**按端分别选路**（input 连续走 DataCopy，other 广播走 Gather）。

**host（137 行）**
- L45-64：非广播 key1；广播时 `inputSize>24*1024 → key2`（分段 Gather）否则 key3（整段 Gather）。
- L66-86：`blockSize=512B` 分核（blockNum=ceil(size*4/512)），`smallSize/formerNum` 大小核。

### 1.13 银银是小猫（S5/挑战性能/银银是小猫/Copysign）—— And+Or 派 + Adds 恒等复制（与彳亍口巴独立收敛）

**kernel（266 行）**
- KernelCopysign（key1，L8-114，无广播）：L77-89（float）：**`Duplicate(outLocal<u32>, 0x80000000)` 把输出缓冲当掩码寄存器** → `And(otherU16, otherU16, outU16, num*2)`（x2 提符号）→ `Abs(input)` → `Or(outU16, inputU16, otherU16, num*2)`——掩码写进 outLocal 再被结果覆盖，**省一个独立掩码 buffer**。L84-89（half）同法 0x8000。L42-43：`InitBuffer(inQueueInput,1,65536+256)` / `(inQueueValues,1,65536-256)` 硬编码吃 UB。
- KernelCopysignBroadcast（key2，L115-237）：L128-130：`inputGm 按 GetBlockIdx()*formerLength*formerNum`，**`otherGm 按 (GetBlockIdx()/8)*formerLength`——40 核分 5 组，每组 8 核共享同一份 other 段**；L146-157：**`Adds(int32[off], int32, 0)` 恒等复制把 other 扩 16 倍**（1→2→4→8→16），与彳亍口巴同 trick；L160-164：`for i<tileNum; i+=16` 每 16 个 chunk 一次 CopyIn（`DataCopy(inputLocal, inputGm[i*len], len*16)` L192）+ Compute（And/Abs/Or 在 `processDataNum*16` 长度上 L200-212）+ CopyOut。
- 入口 L239-266：key1/key2。

**host（193 行）**
- L45-64：非广播 key1；广播按 `inputSize/otherSize > 24*1024 → key2 else key3`（key3 未实装，入口缺 key3 分支——**tiling 给 key3 会落空**）。
- L76-86：`blockSize=512B`、`aivNum=min(40, blockNum)`、`smallSize/incSize/formerNum` 大小核。

---

### 同源/同手法对照表

| 手法 | 使用者 | 同源判定 |
|---|---|---|
| ShiftRight(b,n-1)+ShiftLeft(b,n-1) 提符号 + Abs(x1) + Or(u16, 2n) | -1us spec0/3、Neptune8 BroadcastOne/Op、双点 CopySign、彳亍口巴、ikuyo_SP、银银(无) | 同手法非同源（7 家独立收敛，3 份完全同形：Neptune8 与双点 CopySign 的 Compute 几乎逐行同构） |
| And(0x7fff/0x7fffffff) + And(0x8000/0x80000000) + Or | NoOne、Tangefly、孵蛋、银银 | 同手法非同源；NoOne L118-119 注释"Or 不支持32位"与 -1us、Tangefly 同知 |
| And+Add（整数加法拼符号） | meaningful（唯一） | 独立 |
| ShiftLeft(1)+ShiftRight(1) 清 x1 符号（代替 Abs） | RequiescatInPace、ikuyo_SP | 独立收敛（2 家） |
| CompareScalar+GE → Abs → Muls(-1) → Select | 宇宙不怎么闪烁、榴莲、孵蛋(注释旧版)、双点(逐元素比较版)、双点 copybig(Div/Mul 除法变体)、ikuyo(key3) | 同手法非同源；除法法仅 copybig 一家 |
| Adds(int, 0) 恒等复制扩 16 倍 | 彳亍口巴 BC_1、银银 Broadcast | **独立收敛成对**（代码形似但变量命名/结构不同，判定各自发明） |
| x2 标量 Duplicate 常驻 UB | NoOne Single、彳亍口巴 BC_1、双点 KernelCopySignFloat、孵蛋 ComputeMode2 | 同手法非同源 |
| 浮点比较 x2>=0 逐元素分支 | ikuyo key3、双点 Same/copybf16/copysignfloat | 同手法非同源 |
| host：相邻同广播状态维折叠 | -1us（zip）、Tangefly（group） | 独立收敛（2 家） |
| host：大核小核（former+1）分核 | Neptune8、NoOne、榴莲、银银、双点、Tangefly、宇宙 | 教程模板同源（起手式相同） |
| Gather 向量化索引广播 | 榴莲（唯一） | 独立 |

---

## 二、好在哪里（可学）

1. **位运算拼符号是 copysign 的本命手法**：`(x1 & valMask) | (x2 & signMask)` 一次 And+Or（或 ShiftRight/Left 往返 + Abs + Or）搞定，无浮点依赖、无分支，NaN/-0 全自动正确。代表：-1us spec0.h:105-125、Neptune8 copysign.cpp:237-249、双点 copysign.cpp:61-71。**任何要"取符号/拼位"的算子都该先想到位域**。
2. **Or/And 只有 16 位版本**：float 必须转 uint16 域算 2 倍个数（-1us spec0.h:122-124 `calNum<<=1`；Neptune8 copysign.cpp:249；NoOne copysign.cpp:118-119 注释直说"And 和 Or 不支持32位运算，需要转换为16位"）。这条是硬知识，写成注释教后人。
3. **meaningful 的 And+Add**（copysign.cpp:129-137）：x1 清符号位后符号位=0，`(x1|31位) + (x2|符号位)` 整数加法结果=Or，且 Add 支持 32 位——**绕开 Or 限制的又一条路**。505 行标量版 `(*p1)+=d`（copysign.cpp:34-36）同一思想。
4. **RequiescatInPace 的 ShiftLeft(1)/ShiftRight(1) 清符号**（copysign.cpp:92-93）：位模式上等价 Abs 且不占浮点管线，把 Abs 指令省了。
5. **Adds(x[off], x, 0) 恒等复制**（彳亍口巴 copysign.cpp:132-135、银银 copysign.cpp:146-157）：4 条向量指令把广播段扩 16 倍（1→2→4→8→16），替代 16 次 DataCopy 或 16 倍循环——广播维小、重复次数固定时的最优解。
6. **-1us host 的相邻广播维折叠**（copysign.cpp:44-68）与 **Tangefly 的 group 折叠**（copysign.cpp:330-337）：多维广播压缩成 ≤3 段，每段内部连续可整块搬。
7. **榴莲的向量化 mapIndex + Gather**（copysign_broadcast.h:62-160）：坐标分解全部用 Div/Cast/Mul/Sub 向量指令，`CreateVecIndex` 造线性下标，`首元素/末元素之差=搬运范围`（L129-130），一次 DataCopy + Gather 重排——任意广播也能全程向量化，是族内天花板级设计。
8. **宇宙不怎么闪烁的 2D 搬出**（copysign.cpp:393-401）：`DataCopyExtParams{blockCount=currentVector, srcStride=padding}` 一次把整个 tile 搬回 GM，逐行 DataCopyPad 合并成一条指令。
9. **Tangefly 的 And repeat-stride**（copysign.cpp:110-111 `And(..., 128, repeatTimes, {1,1,1,8,8,0})`）：一条指令跑整 tile，配合 512B 对齐（host L57-59 注释"为了512字节对齐搬运效果最佳"）。
10. **Neptune8 host 的减核逻辑**（copysign.cpp:89-90 `while(totalBlocks<=5*nCores) nCores/=2`）：小数据主动降核，避免 40 核每人分不到一个 32B 块。
11. **银银拿 outLocal 当掩码寄存器**（copysign.cpp:78-81）：Duplicate 掩码到 out 缓冲 → And → Or 覆盖，少一个 InitBuffer。
12. **双点 copysignfloat.h:59 的 `value < 0 || value == -0` 特判**：踩过 -0 坑的证据——负零是 copysign 第二大坑（仅次于 NaN）。

## 三、不容易想到的（注意）

1. **Or/And 不支持 32 位**（NoOne copysign.cpp:118-119 明注）：所有 32 位位运算必须拆 uint16 × 2。13 份里 9 份踩到这个点并各自解决。
2. **copysign 对 NaN 的正确语义** = 保留 x1 的 payload、只换符号位。位运算法天然正确；**比较法/除法法全错**（见四节）。
3. **ShiftLeft(1)+ShiftRight(1) == 清符号位**（RequiescatInPace copysign.cpp:92-93）：整数移位往返代 Abs，浮点管线零占用。
4. **Adds 恒等复制**（彳亍口巴 copysign.cpp:132-135）：`Adds` 加 0 是纯拷贝，配合 `[off]` 定位写即可实现向量内复制扩展——比 DataCopy 自拷贝省 MTE 队列。
5. **bf16 可以 ReinterpretCast 成 fp16 直接比较**（宇宙不怎么闪烁 copysign.cpp:224-233）：bf16 与 fp16 位模式在符号/指数结构上兼容，`CompareScalar` 走 fp16 省一次 Cast。
6. **广播端 GetValue+Duplicate 代替搬运**（Tangefly copysign.cpp:270-278）：一个标量读 + 一条 Duplicate，替代按广播展开的多次读。
7. **`首尾索引差 = GM 搬运长度`**（榴莲 copysign_broadcast.h:129-130）：算完索引向量后只需 GetValue 首尾两个元素定 DataCopy 范围，不用再扫描。
8. **workspace 当跨调用持久计数器**（孵蛋 copysign.cpp:336-356 `workGm(0)%2 ... workGm(0)+=1`）：能压特定测点但依赖调用顺序，属于比赛黑魔法，工程上禁用。
9. **常量掩码放 TQue 而非 TBuf**（孵蛋 copysign.cpp:297-302，Prepare EnQue / Compute DeQue 后回 EnQue L251-252）：让掩码走队列流水。
10. **x1 广播时可以反向复用**（NoOne copysign.cpp:99-103 mode10：DataCopy 搬 x2、GetValue 读 x1）——广播的哪一侧连续决定搬哪侧。
11. **-1us 的 WRITEBACK=1024 攒批写回**（mult_sca.h:101-124）：标量逐元素 SetValue 也不必一次一个 DataCopyPad，攒 1024 个再搬。
12. **tail 核数据补齐到 tileDataNum**（彳亍口巴 copysign.cpp:26 `tailDataLenght==0 → tileDataLenght; loopCount--`）：让尾块也满 tile 搬，代码无 if 分支差异。

## 四、容易想错的（要避免）

### 4.1 代码自己写坏的（13 份实测/逻辑翻车清单）

1. **除法法在 x2=±0 时输出 NaN**（双点 copybig.h:67-70）：`Abs(x2)/x2` 对 0 是 0/0=NaN，`input*NaN=NaN`。copysign(5, -0.0) 必须得 -5，这版给 NaN。**反面教材第一名**。
2. **浮点比较法在 x2=-0.0 时给错符号**（双点 copysignSame.cpp:74-89、copybf16.h:71-76）：`x2 < 0` 对 -0.0 为 false → 输出正号，应为负。copysignfloat.h:59 补了 `|| value==-0`，但 Same.cpp 没补——**同一作者两份代码一补一漏，说明坑是真踩过**。
3. **浮点比较法对 x2=NaN 行为未定义**（ikuyo copysign.cpp:127-135、双点全套、宇宙/榴莲/孵蛋的 CompareScalar 版）：`NaN >= 0` 为 false → 一律输出负号；标准语义要求符号位取自 x2 的位模式（NaN 符号位可为 0 或 1）。比赛测点若含 NaN×NaN 组合即翻车——meaningful 的实测注释 `Case1: Wrong answer`（copysign.cpp:375）大概率就是这类。CompareScalar+Select 版因 GE 对 NaN 为 false 同样给负号。
4. **入口缺 tiling key 分支**（银银 copysign.cpp:239-266：host 会下发 key3 但 kernel 无 key3 分支 → 静默不执行；双点 Same.cpp 入口整段注释 L125-162）：tiling 与 kernel 分支表必须对账。
5. **打印宏忘关**（Tangefly host L10 `ENABLE_PRINT=1` 提交版仍开着；双点 copysignfloat.h:27 裸 printf；孵蛋 host L68 std::cout）：host 每次编译打印浪费的墙钟时间直接进成绩。
6. **死代码与魔改残留**（RequiescatInPace 类名 KernelGcd/GcdLikely16、meaningful LEN=3064/6128 怪数、孵蛋 chunksize=9728/4864、榴莲 broadcast_aligned.h 整文件未被入口引用）：可读性归零，改错概率大增。
7. **kernel 内 per-element 其他 GM 读取**（Neptune8 CopysignOpBroadcast L102 `otherGm.GetValue(otherOffset)` 在循环里逐元素读 GM）：标量读 GM 极慢，广播侧应整段搬 UB 或 Gather。

### 4.2 读者容易踩的坑（知识性）

1. **copysign(x, +0)=+|x|、copysign(x, -0)=-|x|**：零有符号，比较法必错，位运算法天然对。
2. **copysign(NaN, y) 返回带 y 符号的 NaN**：payload 必须原样保留——所以任何"算绝对值再乘 ±1"或"比较分支"的实现都动过 payload/符号判断，不可用。
3. **Or/And 仅 16 位**：32 位浮点位运算必须 ReinterpretCast<uint16> 且个数 ×2（NoOne copysign.cpp:119、-1us spec0.h:122-124）。
4. **DataCopy 尾块不足 32B**：必须 DataCopyPad（全族 13 份一致用 DataCopyPad 或对齐保证，直接 DataCopy 会越界）。
5. **Or 的 repeat-stride 形式 mask 参数**：`{1,1,1,8,8,0}` 中 8 是 16 位元素的 stride，抄错就花屏。
6. **UB 硬编码字节数**（彳亍口巴 65792/65280、银银 65536±256、孵蛋 9728/4864）：换芯片/换 CANN 版 UB 大小变化即崩，应像 Neptune8 host L24 那样 GetCoreMemSize 动态取。
7. **比较法 Select 的 mask 类型是 uint8**（榴莲 copysign_broadcast.h:230 注释"需要256B对齐"）：CompareScalar 输出按位图展开时对齐有要求，非对齐调不出来。
8. **广播维 stride=0 而不是 1**：-1us mult_sca.h:59-65、meaningful host L88-92、宇宙 board_cast 位编码都把广播维 stride 置 0，忘记置 0 的索引公式在广播维溢出。

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比表

| # | 队名 | 核心手法 | NaN/-0 正确性 | 广播策略 | 亮点 | 翻车点 |
|---|---|---|---|---|---|---|
| 1 | -1us | ShiftRight/Left+Abs+Or；标量 valMask/signMask | ✔ 全对 | zip 折叠维+5 key 分流 | WRITEBACK 攒批；维折叠 | 无重大 |
| 2 | Neptune8 | 同上手向量版；标量版位运算 | ✔ | 3 key；单维广播向量 | 减核逻辑；dimSuffix 后缀积 | 广播版逐元素读 GM（慢） |
| 3 | NoOne | And+Or（u16 拆分） | ✔ | mode 0/1/10/11 | x2 标量常驻 TBuf；注释教学 | 无重大 |
| 4 | RequiescatInPace | ShiftLeft/Right 清符号+Or | ✔ | 4 维步进维护 idx | gcd 魔改零成本移植 | 死代码多；小数据单核降速 |
| 5 | Tangefly | And repeat-stride+Or | ✔ | group 折叠+MINI/NORM 两档 | 模板编译期 BC 开关；512B 对齐 | ENABLE_PRINT 忘关 |
| 6 | ikuyo | 快路径 Shift+Or；慢路径浮点比较 | 快✔/慢✘（NaN→负号） | 4 维定长 | bf16 ToFloat/ToBfloat16 手写 | 比较法 NaN 语义 |
| 7 | meaningful | And+Add 整数加法拼接 | ✔（位域法） | 零 stride 压缩 | 有实测成绩注释（WA/Run failed 直书） | Case1 WA、Case3 Run failed |
| 8 | 双点博物馆 | 位运算主版+比较/除法旧版混存 | 主版✔；Same/copybig ✘✘ | pre/mid/last 分解 | copysignfloat 的 -0 补丁 | 除法法 ±0→NaN；Same 未补 -0 |
| 9 | 孵蛋 | And+Or（掩码走 TQue）；旧版 Compare+Select | ✔ | 段循环+coords 展开 | workspace 奇偶 hack；常量入队 | 黑魔法不可移植；std::cout |
| 10 | 宇宙不怎么闪烁 | CompareScalar+Select（GE） | ✘（NaN→负号；GE 对 -0 false→正号 ✔？GE(-0,0) 为 true → 正号，**-0 也错**） | board_cast 位编码+逐行搬 | bf16→fp16 直接比较；2D 搬出 | 比较法 NaN/-0 双翻车 |
| 11 | 彳亍口巴 | Shift+Or；广播 Adds 恒等复制 | ✔ | repeat/cycles/interval 单维 | Adds×4 扩 16 倍；UB 硬编码吃满 | UB 硬编码不可移植 |
| 12 | 榴莲真好吃 | Compare+Select 主算子 + Gather 广播 | ✘（比较法） | 向量化 mapIndex+Gather | 全向量化索引；24K 阈值分档 | 比较法 NaN；死文件 aligned.h |
| 13 | 银银是小猫 | And+Or（掩码复用 outLocal） | ✔ | Adds 扩 16 倍+8核共享 other | 掩码省 buffer | host 发 key3 kernel 无分支 |

**最快手法共识**：无广播场景 9/13 家收敛到"提符号（Shift 或 And）+Abs（或移位清符号）+Or"三步位运算；广播场景收敛到"广播端整段预取+提符号+主循环只搬连续端"。NaN 正确的 7 家全部是位域派，全错的 6 家全部是浮点比较/除法派——**NaN 正确性与手法选择强相关**。

### 5.2 与我方可迁移清单

1. 【必迁】**位域三步法模板**：`ShiftRight(b,n-1)+ShiftLeft(b,n-1)`（或 And 常量）+ `Abs/移位清符号(a)` + `Or(u16, 2*len for fp32)`。适用于所有 sign/polarity 类算子（signbit、trunc 取整类无）与任何"复用另一个数的符号"场景。
2. 【必迁】**Or/And 只支持 16 位**知识卡 + `calNum<<=1` 惯用法。
3. 【必迁】**广播端预取提符号 + 常驻复用**（NoOne Single L198-212、彳亍口巴 L124-157）：广播维小的时候把广播端算好留在 UB。
4. 【必迁】**Adds(x[off], x, 0) 恒等复制 16 倍**：固定重复因子的广播展开，4 条指令替代 16 次搬运。
5. 【建议迁】**相邻同广播状态维折叠**（-1us L44-68）：任何多维广播算子的 host 预处理。
6. 【建议迁】**榴莲式向量化 mapIndex + Gather**：任意广播 + 索引乱序类算子（take/gather/scatter 族）通用框架。
7. 【建议迁】**Neptune8 减核逻辑**：`totalBlocks<=5*nCores → nCores/=2`，小数据防核饥饿。
8. 【建议迁】**宇宙 2D 搬出**（blockCount + srcStride 一次搬回多行）。
9. 【警惕】浮点比较法/除法法实现 copysign 在 NaN/-0 测点必翻——我方实现一律位域派；若评审只看非 NaN 用例，比较法才可接受。
10. 【警惕】提交前 grep 打印宏/裸 printf/std::cout（Tangefly/双点/孵蛋三翻车）；tiling key 下发表与 kernel 分支表对账（银银 key3 落空）。
