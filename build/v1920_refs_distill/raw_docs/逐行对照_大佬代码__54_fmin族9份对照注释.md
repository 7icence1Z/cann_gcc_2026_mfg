# 54 · fmin 算子族 9 份对照注释

> 来源：S6 仓库 fmin 7 份 + fmin_zip 2 份（摆烂队 1 份现版 + 1 份 `.ipynb_checkpoints` 旧版）。
> md5 全查：8 个目录的 op_kernel/op_host 全部 md5 不同，**无整目录同源副本**；摆烂队 checkpoint（1004 行）与其现版（768 行）md5 不同，属同目录历史版本，单列对照。
> 语义基准：`torch.fmin` = IEEE minNum——`fmin(NaN, x) = x`（NaN 只在不作为结果传播的意义下被忽略）；与 `torch.minimum`（NaN 传播）相反。这是本族最核心的语义分水岭。

---

## 一、实现方式（每份一小节）

### 1.1 S6/挑战性能/124/Fmin —— 唯一完整 NaN 语义 + int64 位拆 + 双阶段广播（最完整）

文件：op_kernel/fmin.cpp(1371) + op_host/fmin.cpp(192) + fmin_tiling.h(17)。

**工具层** L5-24：`is_one_of` 变参类型判定（L5-12）+ `ceil_div`/`ceil_round`（L15-24）。

**入口分发** L27 起：模板约束 `is_one_of_v<T, float, half>`（L27）走主路径；host L129 `SetTilingKey(dtype + stype * 100)`——低 2 位编码 dtype，百位编码广播模式（stype∈{0,1,2}，host L74-93：broadcast_count>1→stype1 走 workspace 物化；==1 且低维 32B 对齐→stype2 走核内快路，L89 还专门为 int64 换算成 int32 检查对齐）。

**float/half 主路径 L29-108（NaN 语义正解，全族唯一在位级实现处）**：
- L31-34：`DATA_BLOCK_SIZE = 512/sizeof(T)`，按块均分给核：`compute_start = compute_blocks * block_index / block_dim * DATA_BLOCK_SIZE`（乘除交错防溢出）。
- L45-47：`MAX_TILE_SIZE = (30<<10)/sizeof(T)`（30KB 单缓冲上限），双缓冲 que 2。
- L90：`Compare(out_uint8_0, input, other, CMPMODE::LT, compare_size)` —— mask0 = input<other。
- L91：`Compare(out_uint8_1, other, other, CMPMODE::EQ, compare_size)` —— mask1 = "other 非NaN"（NaN≠NaN 自比必假）。
- L93-94（对应 fmin_broadcast 段 L684-686）：`Not(out_uint16_1, ...)` 取反得"other 是 NaN"，`Or(out_uint16_0, out_uint16_0, out_uint16_1, ...)` 合并。
- L95：`Select(input, out_uint8_0, input, other, VSEL_TENSOR_TENSOR_MODE, _)` —— mask 为真取 input，即 `fmin(x,y) = (x<y || isnan(y)) ? x : y`，IEEE minNum 完整实现；`fmin(NaN,x)` 走 else 分支取 x，正确。
- L96：`Min(out, input, input, _)` —— **把 Select 结果用 Min(同值) 当纯拷贝搬进 out 缓冲**（借向量单元搬运）。

**int8/uint8 路径 L100-103**：Cast 升 half → `Min` → Cast 回（整数无 NaN 问题，直接 Min 安全）。

**int16/int32 路径 L106-109**：直接 `Min(out, input, other, _)`。

**int64 路径 L320-363（无原生 Min 的位拆法）**：
- L338-344：`GatherMask(..., 1/2, ...)` 按 32 位步距把 int64 拆成高 32 位/低 32 位两组（temp_0_0=input.lo, temp_0_1=input.hi, temp_1_x=other 同理，repeatTimes=ceil_div(_*8,256)）。
- L345-346：lo/hi 各自独立 `Min`（得 min_lo、min_hi）。
- L348-353：`Compare(EQ)` 判 min_hi 是否等于 input.hi（348）、min_lo 是否等于 other.lo（349/353 两个方向，按 hi 大小关系切换 351-353 分支）。
- L355-356：`Select` 在 lo/hi 对上按 mask 选出真正属于赢家的 lo（**关键：不是独立拼 lo/hi 的 min**，而是按 hi 定胜负、lo 整体取赢家一侧）。
- L357-361：`CreateVecIndex` 生成 [0..n) → 经 0x5555555555555555 型掩码/加法展成 [0,0,1,1,...] 字节索引 ×4 → `Gather` 把选出的 lo/hi 32 位对按 int64 布局收拢回 out。
- L363：`Select(out, input_uint64, ..., SELMODE::VSEL_CMPMASK_SPR)` 用标量寄存器掩码模式收尾。

**bfloat16 路径 L404-458**：Cast 升 float 后走同款 Compare+Not+Or+Select（L444-449），再 Cast_RINT 回 bf16——**bf16 也有 NaN，所以不能裸 Min**。

**workspace 物化广播 do_broadcast L465-546**：`TQueBind<VECIN,VECOUT,1>` 绑定进/出队列；按 parity 交替写 workspace 两个槽位乒乓；L541-542 `CrossCoreSetFlag<0, PIPE_MTE3>(0)` + `CrossCoreWaitFlag(0)` 顺序保证物化完成后才被 compute 段读。

**核内广播 fmin_broadcast L571-1371（stype=2 快路）**：三层循环 high/low/mid（L641-643 骨架）；行广播用**对数倍增行复制**：`CopyRepeatParams{1,1,8,8}`，`for (current_size = low_tile_size; current_size < ...; current_size *= 2) Copy(input[current_size], input, 256/sizeof(T), ...)`（L668-676）——log₂ 次拷贝把 1 行复制成整 tile，远快于逐行拷。`other` 侧用 `DataCopyParams(mid_tile_size, low_tile_size*4/32, (low_size-low_tile)*4/32, 0)` 带跨距二维拷贝（L655-659）。Compute 段 L680-700 与主路径同款 NaN-aware Compare+Select。
- L760-784：**GetStoreAtomicConfig/SetStoreAtomicConfig 特殊用法**——读取全局 store atomic 配置按 `atomic_type` 分支：atomic 分支配**倒序遍历**（mid_loop_start 从尾部倒退）+ `ATOMIC_NONE`；正序分支 `SetStoreAtomicConfig<ATOMIC_F32/S32, ATOMIC_SUM>`（L150/226/304/417/624）。DataCopy 写出阶段带原子累加属性，配合倒序/正序两个方向规避写出重叠冲突。这是族内唯一出现、也未见官方文档的组合拳。

**host L37-136**：`get_canon_dims` 反转向量去 1 尾维（L5-13）；高维折叠成一维（L43-53）；broadcast_count 统计（L63-68）；低维对齐检查决定 stype（L89-92）；workspace 尺寸 = LibApiWorkSpaceSize + 2×single_size（L130-134）。

### 1.2 S6/基础性能/NSSS/02-Fmin/Fmin —— 教科书式 Compare+Select 广播全类型（但语义有坑）

文件：op_kernel/fmin.cpp(679) + op_host/fmin.cpp(614) + fmin_tiling.h(59)。

**KernelFminForFloat（float/half）L9-124**：
- L95：`Compare(temp1, x1Local, x2Local, CMPMODE::LE, cmpLength)`。
- L96：`Select(yLocal, temp1, x1Local, x2Local, VSEL_TENSOR_TENSOR_MODE, length)`。
- **语义坑**：用 `LE` + "取 x1"，当 x1=NaN 时 LE 为假 → 取 x2；当 x2=NaN 时 LE 为假 → **取 x2=NaN，错误**（fmin(x,NaN) 应为 x）。与 124 的"判 other 是 NaN 时取 input"方向恰好相反，只对了 NaN 在 x1 一侧的情形。
- L93/L215：`cmpLength` 对齐到 `BytesPerRepeat/sizeof(T)`（256B repeat），Compare 用对齐长度、Select 用真实长度——掩码尾部垃圾位被 Select 长度挡住。

**KernelFminForBFloat（bf16）L126-254**：L217-218 Cast 升 float，L224 Compare(LE) 在 float 域做，L225 Select 直接用 half/bf16 ReinterpretCast 视图（L220-222）取原值——比较在 float 域、选择在 bf16 域，省一次回写 Cast。NaN 缺陷同上。

**KernelFminBCForFloat 广播版 L256-429**：
- L327-337：逐 group 用 yStrides 反解 x1/x2 组索引（L329-334 除余链）。
- L372-384：广播侧不搬运，`GetValue(x1GroupOffset)` 取标量 + `Duplicate(x1Local, t, length)` 展开进 VECIN 队列（比 124 的行复制/物化都简单，但每 group 重复展开）。
- L397-398：同款 LE+Select。
- L348-363：resTile 尾块精确裁剪逻辑（lastTileLength-invalidLenPerResTile）。

**host L56-118 computeTilingArgs**：头/尾核二分 + 512B repeat 对齐 tile 切分（L73-75 注释"保证256字节对齐，为了512字节对齐搬运效果最佳"）。L120-162 broadcastShape/getStrides 纯 host 计算 stride（广播维 stride 置 0，L153）。L234-334 按 9 种 dtype 设 TilingKey 1-9（无广播）/10-18（广播，L418-474）。int64/bool 等 5 个 key 的 kernel 分支**是空的**（kernel L631-643/661-673）。

### 1.3 S6/挑战性能/ikuyo/Fmin —— 维度合并 + 三模式分流 + float 仿射省 Cast

文件：op_kernel/fmin.cpp(660) + op_host/fmin.cpp(183) + fmin_tiling.h(11)。

**host 维度合并 L77-90**：相邻维按 broadcast 状态（0 相等/1 x1 广播/2 x2 广播）相同者合并成一维（now1/now2/nowBC 累乘），把任意 shape 压成 ≤4 维、每维一个 broadcast 状态——后续 kernel 循环层数最少。

**host 分流 L103-125**：
- TilingKey 1：无广播一维（L103）；blockdim 按数据量 2048/核 动态给（L105-108），小 shape 不占满 40 核。
- TilingKey 2：3 维且第 2 维广播、两边元素数互补（`totalLength1*dim2[1]==totalLength2*dim1[1]`，L110）且 dimBC[2]≤5120。
- TilingKey 3：2 维首维广播（L113-115），限 6 种 dtype。
- TilingKey 0 兜底：末维>10000 时回退用原始未合并 shape（L119-122）。

**Fmin 主类 L17-269**：grid-stride 式多维索引推进（L82-117 carry 进位链，L106 `offsetBC += blockNum*tileLength`）；末维广播时另一侧 `DataCopyPad` 只拷 1 个元素（copyParamsScalar，L129-135/141-149）。分 dtype 计算：
- bf16 L152-181：Cast 升 float，广播侧 `GetValue(0)`→`ToFloat`→`Mins(yCalc, xCalc, xScalar, calcLength)`（L166-169）——**标量广播用 Mins 一条指令**；无广播用 `Min(yCalc, xCalc, xCalc2)`；回写 `CAST_RINT`。
- int64 L182-210：**Cast int64→int32 (CAST_RINT) 后做 Min/Mins，再 CAST_NONE 回 int64**（L189/198/203/208）——数值超出 int32 范围即错，属侥幸实现（同款问题见 1.8 摆烂队，这里是显式 Cast，溢出即截断）。
- int8/uint8 L211-242：uint8→half→int16 的两级 Cast 体操（L218-220），Min 在 int16 域做，回程两次 Cast_RINT（L239-240）。
- float/half/int16/int32 L243-262：直接 `Min`/`Mins`（L256/258），无 NaN 处理。

**Fmin_NoBroadcast L272-449**：平铺直扫版，tileLength=3072（L312），同款 dtype 分支（L356-442）。注意 L356-427 各分支中 x2 的 AllocTensor/DataCopy 混在 constexpr 分支内（L364-366 缩进错位但功能正常）。

**Fmin_FirstBroadcast L452-633**：首维广播（[1,N]×[M,N] 类）：标量张量按列切 `scalarOffset`，一次载入 cast 后常驻 calcQueue（L576-589），内层 for 每行 `Min(xFloat[vecIdx], xFloat[vecIdx], xFloat[scalarIdx])`（L602）复用同一份标量——**广播标量只加载/转换一次，跨行复用**。mode 0/1 分流 dimBC[1]≤5120（L503-519）。

### 1.4 S6/挑战性能/nanan/fmin —— 空壳（反面典型）

文件：op_kernel/fmin.cpp(204) + op_host/fmin.cpp(338) + fmin_tiling.h(40)。

- kernel Compute L113-165：**全部实现被注释**（L119-160 注释里留着 int64 标量三重循环、bool/int8 half 通路、float/half/int32 Min 五套方案），活代码只剩 DeQue/EnQue。
- 入口 L188-205：`TILING_KEY_IS(1)/(2)` 两个分支体内只有 `;`（L200/203），类构造和 Process 调用全注释（L193-199）。
- host 338 行却是完整 tiling：广播合法性检查（L53-65）、维合并（L80-103）、`SetTilingKey(1)`+`SetBlockDim(coreNum)`（L93-94）/key 2（L160-161）——**host 白算 tiling，kernel 空转**。提交记分必为 0 且不崩，属"能编译过≠有实现"的极端案例。

### 1.5 S6/挑战性能/xt5/Fmin —— 索引映射 Gather 广播 + 统一 int64 位拆（六文件模板复用）

文件：op_kernel/fmin.cpp(414) + fmin_sca.h(250)/fmin_broadcast.h(251)/fmin_broadcast_3.h(329)/fmin_broadcast_cols.h(264)/fmin_broadcast_small.h(250) + op_host/fmin.cpp(206) + fmin_tiling.h(18)。六个文件共享同一套 Compute 骨架。

**主 kernel（TilingKey 1/2 直通广播）**：
- L14-24 头/尾核切分；L28-48 按 dtype 分配 UB：int8/uint8/bf16 27KB×BufferNum，int64 40KB，其余 63KB（`min(size*sizeof(T), 63*1024/BufferNum)`，L43）。
- **mapIndex L93-128（向量索引映射广播核心）**：CreateVecIndex 生成线性输出索引（L139），逐维"除基取余"解出输出坐标（L106-126 Div/Cast_FLOOR/Mul/Sub 链），广播维（inputShape[dim]==1）跳过累加（L121-125），最终 Cast_RINT 得输入偏移。全程无标量循环。
- CopyInBroadcast L131-167：V_MTE2/MTE2_V 事件对（L148-156）手动同步后 `DataCopyPad` 整块 srcLocal 到临时区，按 dtype ShiftLeft(idx,2/1/0/3)（L158-166）把元素索引换算字节索引，`Gather(inputLocal, srcLocal, inputIdxTensor, 0, iterSize)`（L167）——**广播展开=Gather 重排，零冗余搬运**。
- Compute L199-225：float/half/int32/int16/bool 直通 `Compute_iter`；int8/uint8 升 half（L206-209）；bf16 升 float CAST_RINT 回（L215-218）；int64 走位拆。
- Compute_iter L234-244：**bool 用 `And(out, in, other, iterSize/2)` 实现 min**（min(0/1,0/1)=AND，L240，注意按 uint32 视图迭代次数减半）；其余 `Min`（L242）——float/half 裸 Min，**无 NaN 处理**。
- Compute_int64_iter L246-314：与 124 同思路的 hi/lo 拆解（L263-267 GatherMask 1/2 分离），L269-271 `Compare(EQ)`+Min 判 hi，L272-285 `Not/And/Or` 合成"谁更小"掩码，L277-288 `Adds ±0x80000000` 技巧（hi 不等时 lo 加偏置参与比较，等价符号门控），L291-294 双 Select 选 lo/hi，L296-313 Broadcast{N,1→N,2}+Adds(0xAAAAAAAA 掩码)+ShiftLeft+Gather 重组 int64——**比 124 的版本多了"hi 不等则低位无效"的显式门控**，语义更稳。
- 入口 L357-414：7 个 TilingKey；key 4/5/6/7 按广播维位置在**kernel 内**互换 input/other 实参（L376-378/386-388/396-398/406-408），host 不用生成两套 tiling。

**5 个 broadcast 头文件**：fmin_sca.h（标量广播）/fmin_broadcast.h（-2 维）/fmin_broadcast_3.h（-3 维）/fmin_broadcast_cols.h（列广播，L82 `dup_byte` 字节复制标量展开/L87 Duplicate）/fmin_broadcast_small.h（小 tile），Compute/int64 段指令序列完全一致（grep 核对各行号），仅 CopyIn 展开策略不同——**模板骨架复制粘贴复制的工程组织**。

### 1.6 S6/挑战性能/拿了橘子跑/Fmin —— 4 个 tileKey 广播类 + 标量逐元素广播（慢路）

文件：op_kernel/fmin.cpp(1693) + op_host/fmin.cpp(400) + fmin_tiling.h(28)。

- MyBroadCast L11-30：**双 for 标量逐元素赋值广播**（`dstLocal(i*dstShape[1]+j)=srcLocal(j)`）——通用但慢，UB 内逐点写。
- KernelFmin<T,0>（无广播）L35-190：L114 float/half/int32 等 `Min(zLocal, xLocal, yLocal, len)` 直通；bf16 L120-123 升 float；half/int32 用 tmpTensor 中转的版本（L139-151，一段注释版 L139-142 + 活版 L148-151）。
- KernelFmin<T,1> L191-384（末维广播）：标量侧 `broadcastTmpTensor` 由 GetValue+Duplicate 展开，L301/307-310 Min/Cast——注释残骸 L326-329。
- KernelFmin<T,2> L385-686（-2 维广播，双广播展开 L588-597 注释残骸 L613-616）。
- KernelFmin<T,3> L687-1693 尾部（-3 维及兜底，同款注释残骸 L544-547 等）。
- host L50-120 mergeShape：相邻维同 broadcast 状态合并（L80-107 curState 机），zShape 取 max（L110-112）。
- host L180-274 广播 tiling 四分：dimnum==1→key1；末维>2048→key5（tile 切末维 4096）；末维广播→key2/key3；-2 维广播→key4（tile 预算 `2048/(2*ROUND_UP(末维*4,32)/4)`，L258，把行复制空间算进 tile 预算）。
- host L155-161：**dataWidth 只认 bf16/fp16/fp32 三种，其余 dtype 一律按 4B**——host 对 int8 等 dtype 的对齐计算是错的（kernel 层也没兜）。
- host L13-14：`ENABLE_LOG` 写文件日志到 `/home/ma-user/work/log.txt`（L14），实跑环境若无该路径会 IO 失败（幸好默认 0）。

### 1.7 S6/挑战性能/镇魂曲/fmin —— kernel 内通用 stride 广播引擎（float/half/bf16 专用）

文件：op_kernel/fmin.cpp(510) + op_host/fmin.cpp(139) + fmin_tiling.h(15)。

- 只支持 float(0)/half(1)/bf16(2)（入口 L459-501 dt 字段三分）。
- **launch_broadcast L28-213（kernel 内广播引擎）**：tiling 直接传三个 shape 数组，kernel 里 parse_shape/calc_stride（L6-22）现算 stride；L82-84 广播维 stride 置 0（`bcast_x_stride[i]=(aligned_x_shape[i]==1 && z_shape[i]>1)?0:x_stride[i]`）；L87-96 判 elementwise 快路；L111-143 找 d_mismatch 定 1_vs_N 特例块（L130-138 use_special_1N_block）；L145-211 按 flat_idx 网格切 chunk（chunksize=4096，L4）分核，循环体里除余链还原多维坐标（L200-207）。
- KernelFmin L218-452：`Process_SingleTask` 按 asize==bsize/==1/else 三分（L308-324）；标量侧 `GetValue` 取标量（L264/277/314-320）。
- Compute L355-381：float/half **裸 `Min(yLocal, x1Local, x2Local, align_cur)`**（L364）；其余（实为 bf16）升 float Min 再按 `is_floating_point_v` 选回程 RoundMode（L370-375）——**无 NaN 处理**。
- 拷入对齐 L335：`cur=((cur+15)/16)*16` 以 16 元素对齐 DataCopy（无 pad 越界风险靠 out 队列缓冲兜）。
- host 139 行极简：只传 xlength/vlength/dt/三个 shape 数组（tiling_data 形状信息全放 kernel 解析）。

### 1.8 S6/基础性能/摆烂队/Fmin_unzip/Fmin_zip（fmin_zip 现版 768 行）—— 5 类专设 kernel + int64 位拆假实现

文件：op_kernel/fmin.cpp(768) + op_host/fmin.cpp(208) + fmin_tiling.h(16)；另有 `.ipynb_checkpoints/fmin-checkpoint.cpp`(1004) 历史版。

**KernelFmin（无广播，key 1）L6-141**：tileDataLenght 按 dtype 定长（bool/uint8/int8→19456、bf16→9728、其余 32768/sizeof，L25-36）；计算分支 L82-116：
- bool L82-90：Cast int8→half→`Min`→Cast 回（0/1 域 Min 等价 AND，语义可）。
- uint8/int8 L91-99：升 half Min。
- **int64 L100-103：`Min(outLocal.ReinterpretCast<int32_t>(), inputLocal.ReinterpretCast<int32_t>(), otherLocal.ReinterpretCast<int32_t>(), processDataLenght*2)` —— 把 int64 当 2n 个 int32 一次 Min！** 高 32 位 min 与低 32 位 min 可能来自不同操作数，拼出的结果不属于任何输入（见第四节 K295），**这是真 bug**。
- bf16 L104-112：升 float CAST_RINT 回。
- float/half/int16/int32 L113-116：裸 Min。

**KernelFminB1（x1 广播 [interval]×[cycles,interval]，key 10）L143-274**：x1 按 group 常驻（L184-194 双层循环，CopyIn_in 每组只拷一次 L197-201），同款 dtype 分支 L212-246（int64 同 bug L230-233）。输出按 uint8 视图 DataCopyPad 写（L252-258，按字节精度写避免对齐问题）。

**KernelFminB1_1（bf16 广播专设，key 12）L275-439**：`tileDataLenght=10496`（L306，被注释的 9728/9824/10752/13824 显示多轮调参痕迹）；x1 大 tile cast 进 tmp1 常驻（L342-364），other 循环 cast+Min+cast 回（L389-404）——**bf16 广播把 Cast 只做一次、循环复用 float 中间量**。L321-341 大段注释掉的旧循环。

**KernelFminB2 / B2_1（x2 广播，key 11 按 repeat==1 分流 L744-760）L440-724**：B2_1 标量 other 常驻 inQueueOther 不 Free（L695-697 EnQue 复用），int64 同 bug（L532/677-679）。

**host L30-130**：无广播 key1（BLOCK_DIM 按字节算 `（inputLength+31)/32` 上限 40，L133-135）；广播按首个不同维定 cycles/interval/repeat（L37-56），interval≤8192 分 key 10/11（BLOCK_DIM=cycles 或 repeat，上限 40，L61-109），否则 key 12（L111-127）。**host 只认 dim 数相同的广播**（dim 数不同时 for 循环直接越界读 GetDim 返回值未校验，L37-39 隐患）。L20-28 注释"使第一个样例错"的调参残骸。

### 1.9 摆烂队 checkpoint 旧版（fmin_zip 第 2 份，1004 行）

diff 核对：旧版有**独立的 KernelFmin_half 类**（hardcode half 类型，无模板，Min 直通）；现版改成 DTYPE_INPUT 模板统一 5 分支。旧版 898 行 diff，主要差异=删除 KernelFmin_half + 新增 bf16 专设 B1_1 + tiling key 调整。即同队"先每 dtype 一个类 → 后合并模板 + 专设广播类"的演化痕迹。

### 同源对照表

| # | 路径 | kernel/host 行数 | 独立性 | 备注 |
|---|---|---|---|---|
| 1 | S6/挑战性能/124/Fmin | 1371/192 | 独立 | 全族唯一完整 NaN 语义 |
| 2 | S6/基础性能/NSSS/02-Fmin/Fmin | 679/614 | 独立 | LE 方向半对，NaN 在 x2 侧错 |
| 3 | S6/挑战性能/ikuyo/Fmin | 660/183 | 独立 | 维度合并+FirstBroadcast |
| 4 | S6/挑战性能/nanan/fmin | 204/338 | 独立 | **空壳，Compute 全注释** |
| 5 | S6/挑战性能/xt5/Fmin | 414+5 头/206 | 独立 | 索引映射 Gather 广播 |
| 6 | S6/挑战性能/拿了橘子跑/Fmin | 1693/400 | 独立 | 4 类广播+标量逐元素慢路 |
| 7 | S6/挑战性能/镇魂曲/fmin | 510/139 | 独立 | kernel 内 stride 广播引擎 |
| 8 | S6/基础性能/摆烂队/Fmin_zip（现版） | 768/208 | 独立 | int64 位拆假实现（bug） |
| 9 | 同上/.ipynb_checkpoints/fmin-checkpoint.cpp | 1004/- | 同源历史版 | KernelFmin_half 专类旧版 |

失效路径：无（清单 8 路径全部存在；fmin_zip 清单 n=1，第 2 份按 checkpoint 计）。

---

## 二、好在哪里（可学）

1. **124 的 NaN 补丁三件套**（L90-95）：`Compare(LT)` ∥ `Compare(other,other,EQ)` + `Not` + `Or` → `Select`。只多 3 条向量指令就把 IEEE minNum 语义做对，且复用同一个 out 缓冲拆 uint8 视图当两块掩码（L84-86 ReinterpretCast 体操），不加任何新 buffer。
2. **124 int64 的 Select-取整侧而非拼 min**（L348-363）：先 hi 定胜负、lo 整体取赢家一侧、Gather 重组——避免了"hi min 和 lo min 来自不同操作数"的假值问题；xt5 L246-314 的 Adds(±0x80000000) 门控版是同一思想的另一写法。
3. **124 行广播的对数倍增复制**（L668-676）：`CopyRepeatParams{1,1,8,8}` + `current_size *= 2` 循环，log₂(行宽) 次拷贝铺满 tile，比逐行 DataCopy 少一个数量级的指令数。
4. **124 GetStoreAtomicConfig/SetStoreAtomicConfig + 倒序遍历组合**（L52-58/137-150/760-784）：写出带 ATOMIC_SUM 属性 + atomic 分支倒序走位——利用 atomic 写免冲突的特性让两个方向都能安全写重叠区。少见 API 用法，值得抄进工具箱。
5. **ikuyo host 维度合并**（L77-90）：相邻同 broadcast 状态维合并，把任意 shape 压到 ≤4 维——广播类算子的通用预处理，循环层级和 tiling 字段都省。
6. **ikuyo FirstBroadcast 标量常驻复用**（L576-623）：标量张量一次载入 cast，内层所有行直接 `Min(dst, srcRow, scalarResident)`——广播标量的最优访问模式。
7. **xt5 mapIndex 向量化索引映射 + Gather 广播**（fmin.cpp L93-167）：广播展开不搬运、不物化，Div/Cast_FLOOR/Mul/Sub 逐维解坐标后直接 Gather——输入广播张量"按需取数"，UB 压力最小。
8. **xt5 六文件模板复用组织**：5 个 broadcast 头共享同一 Compute/int64 骨架，只换 CopyIn 展开（cols 用 dup_byte/L87 Duplicate，small 用小 tile）——扩展新广播模式时只写 CopyIn。
9. **xt5/124/摆烂队 B1_1 的"Cast 一次循环复用"**：广播侧或常驻侧升精度只做一次（摆烂队 L342-364 tmp1 常驻；xt5 sca 标量先 cast 后循环 L580-589），循环内只剩 Min——比每 tile 重复 cast 的 NSSS 广播版（L576-577 每 group 都 Cast）省一半 Cast。
10. **镇魂曲 kernel 内 stride 广播引擎**（L28-211）：tiling 只传 shape 数组，kernel 现算 stride + 1_vs_N 特例块 + chunk 网格分核——host 端零广播逻辑，通用性最强。
11. **NSSS 掩码长度分离**（L93-96/L215-225）：Compare 用 repeat 对齐长度、Select 用真实长度——掩码尾部垃圾位天然被挡，省一次掩码清零。
12. **摆烂队 B1_1 调参注释留痕**（L306 `tileDataLenght=10496;//10752;//9728;//9824;///13824`）：实测调参历史直接留在行尾，后人不用重调（对照"实测数字抄原文"要求：10496 为最终值，9728/9824/10752/13824 为被淘汰的历史值）。

---

## 三、不容易想到的（注意）

1. **Min 指令 ≠ fmin**：910b 的 Min/Mins 对 NaN 的行为与 IEEE minNum 不一致——124 专门加 Compare+Select 补丁、bf16 也走该补丁（L444-449），说明作者实测过裸 Min 在 NaN 用例翻车。凡"min 类二元算子"都要先问：测试集有没有 NaN？
2. **NaN 判定借用 Compare(x,x,EQ)**（124 L91）：不用 unary IsNaN，直接自比 EQ——NaN 必假、正常数必真，一条指令得到 isnan 掩码的反相，再 Not 一下就是 isnan。
3. **int64 拆位后必须"整体取一侧"**：hi/lo 各自独立 Min 再拼接会产生两输入都不含的假值；正确做法是 hi EQ 比较定门控（124 L348-356、xt5 L269-285），lo 用 Select 整体选。
4. **Compare 的掩码是 uint8 每元素 1 字节**，但 Or/Not 按 uint16 视图操作（124 L684-686 `logical_size = compare_size/16`）——位运算指令粒度按 16bit 数，长度换算要除以 16 而不是元素数。
5. **bool 的 min 等价 AND**（xt5 L240）：bool 域无 NaN 无符号问题，`And` 一条指令替代整条 min 流水，且 uint32 视图长度减半。
6. **广播标量不用搬数据**：GetValue 取标量后 Mins（ikuyo L255-256）或 Duplicate（NSSS L374）即可；而 124 的行复制/摆烂队的循环拷贝是给"非末维广播"用的——广播维位置决定策略，不是越花哨越好。
7. **TilingKey 里的 dtype 编码方式各家不同**：124 用 `dtype + stype*100`（host L129）复合编码；NSSS 用 1-18 平铺；摆烂队 1/10/11/12 稀疏编码——对照别人的 key 表时别想当然。
8. **host 的 GetOriginShape vs GetStorageShape**：ikuyo 用 OriginShape（L20），NSSS 也用（L29），124/镇魂曲用 StorageShape——有 view/expand 场景下两者不同，跨队抄 host 时要留意。
9. **摆烂队 out 按 uint8 视图 DataCopyPad 写**（L252-258）：广播写出行首不对齐时按字节精度写 GM，绕开 32B 对齐约束——代价是丢向量化，但换正确性。
10. **checkpoint 也能当资料**：摆烂队旧版保留了 KernelFmin_half 专类实现（diff 可见），演化史对理解"为什么最终长这样"很有用，.ipynb_checkpoints 别当垃圾删。
11. **host 只算 float/half/bf16 宽度会坑 int8**（拿了橘子跑 L155-161 dataWidth 硬编码三分支）：非浮点 dtype 走默认 4B，对齐预算全错——广播 tile 预算公式里 sizeof(T) 必须查表。
12. **`Min(out, x, x)` 当拷贝用**（124 L96）：向量单元里最小化同值 = 纯搬运，可以在没有现成"LocalTensor→LocalTensor 拷贝指令"的场景顶上。

---

## 四、容易想错的（避免）

### 4.1 代码自己写坏的

1. **【重】摆烂队 int64 假 min（fmin.cpp L100-103/230-233/532/677-679）**：`Min(int32视图, ..., n*2)` 把 int64 当 2n 个独立 int32 取 min。反例：x=0x0000000200000001（hi=2,lo=1）、y=0x0000000100000002（hi=1,lo=2）：真 min=y；该实现 hi min=1(y)、lo min=1(x) → 输出 0x0000000100000001，**两输入都不含此值**。数值 >2³² 且低位交叉时必错。对照 124 L348-363/xt5 L246-314 的门控做法即知差距。
2. **【重】nanan 全家空壳**（kernel L119-160 全注释、L200/203 入口只有 `;`）：host 338 行 tiling 白算。教训：编译通过 ≠ 有实现，提交前必须真机跑最小用例。
3. **NSSS 的 LE 方向半错**（L95-96）：`Compare(LE,x1,x2)+Select(x1,x2)` 在 x2=NaN 时取 x2（NaN），应为 x1。x1=NaN 时对、x2=NaN 时错——只在"NaN 恰在 x1 侧"的用例侥幸通过。124 的方向（判 other 是 NaN 时取 input）才是对的。
4. **拿了橘子跑 dataWidth 硬编码**（host L155-161）：int8/int16/int64 全按 4B 算对齐预算。
5. **摆烂队 host 广播循环不校验 dim 数**（L37-39）：input_shape 与 other_shape 维数不同时 `input_shape.GetDim(i)` 在 i 超界时行为未定义。
6. **拿了橘子跑注释残骸 ×4 处**（kernel L139-142/326-329/544-547/613-616）：改版后旧实现留尸，读者极易拿错版本当参考。
7. **摆烂队 B1_1 注释循环 21 行**（L321-341）+ 魔数注释堆（L301-306）：过程产物未清理。
8. **ikuyo int64 截断实现**（kernel L189/208）：Cast int64→int32 做比较再回写，|v|>2³¹ 即丢精度——host 声明支持 int64（L159-171 DT_INT64），实际是大数错误实现。
9. **摆烂队 int8/uint8 走 half Min**（L91-99）：int8 范围 [-128,127] 在 half 精确，语义可；但 int8 负数 cast 到 half 无损依赖实现细节，写 int16 直通更稳（ikuyo L218 两级 Cast 同理多余）。

### 4.2 读者易踩的坑（NaN 语义缺失清单）

| 实现 | float/half | bf16 | int64 | NaN 语义结论 |
|---|---|---|---|---|
| 124 | Compare+isnan(other) 补丁（L90-95） | 同款补丁（L444-449） | 位拆门控（L320-363） | **正确** |
| NSSS | Compare(LE)+Select（L95-96），x2=NaN 时错 | 同错（L224-225） | 空 key | **半错** |
| ikuyo | 裸 Min/Mins（L256/258） | 裸 Min（L174） | int32 截断 | **缺** |
| nanan | 无实现 | 无实现 | 无实现 | N/A |
| xt5 | 裸 Min（主 L242、5 头同款） | 升 float 裸 Min | 位拆门控（sca L172-216） | **缺** |
| 拿了橘子跑 | 裸 Min（L114 等 8 处） | 升 float 裸 Min（L122 等） | 不支持 | **缺** |
| 镇魂曲 | 裸 Min（L364/391/415） | 升 float 裸 Min（L372） | 不支持 | **缺** |
| 摆烂队现版 | 裸 Min（L115） | 升 float 裸 Min（L110） | **位拆假实现（L102）** | **缺+bug** |
| 摆烂队旧版 | 裸 Min（KernelFmin_half） | 无 bf16 | 无 int64 | 缺 |

- 读者第一直觉"min 不就是个 Min 指令吗"——错：fmin 的契约是 minNum（NaN 透明），Min 指令若实现的是 minimum（NaN 传播）则所有含 NaN 用例 WA；即使 Min 恰好是 minNum 行为，依赖未定义行为也不可移植。
- 第二直觉"整数没有 NaN，直接 Min"——对一半：int8-int32 确实安全，但 int64 没有原生 Min，位拆方案里"hi/lo 独立 min 再拼"是隐形雷。
- 第三直觉"bf16 可以像 half 一样直接 Min"——错：bf16 在部分 910b 版本无原生向量 Min，需升 float；升 float 后 NaN 问题又回来了，仍要补丁（124 就是这么做的）。
- 掩码位运算长度：Compare 出的 mask 按 uint8 用、位运算按 uint16 数长度（除 16），直接拿元素数传 Or/Not 会越界或漏算。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比

| 维度 | 124 | NSSS | ikuyo | nanan | xt5 | 拿了橘子跑 | 镇魂曲 | 摆烂队现版 |
|---|---|---|---|---|---|---|---|---|
| NaN 语义 | ✔ 正解 | ✘ 半错 | ✘ 缺 | - | ✘ 缺 | ✘ 缺 | ✘ 缺 | ✘ 缺 |
| bf16 路径 | 升 float+补丁 | 升 float 半错 | 升 float | - | 升 float | 升 float | 升 float | 升 float |
| int64 | 位拆门控 ✔ | 空 | int32 截断 | 注释死码 | 位拆门控 ✔ | ✘ 不支持 | ✘ | 位拆假值 ✘ |
| 广播策略 | workspace 物化+核内行复制双路 | 标量 Duplicate/组循环 | 维合并+FirstBroadcast 复用 | 无 | 索引映射 Gather | 标量逐元素（慢） | kernel 内 stride 引擎 | 5 类专设 kernel |
| tiling 复杂度 | 中（4 维 canon+stype） | 高（头尾核+13 字段） | 低（维合并后三模式） | 高但白算 | 中（host 定 key） | 中（mergeShape 四分） | 极低（kernel 现算） | 低（三层 if） |
| UB 预算 | 30KB/缓冲 | 512B repeat 对齐 | 3072/5120 定长 tile | - | 27/40/63KB 分 dtype | 2048/4096 tile | 4096 chunk | 19456/9728/32768/10496 |
| 支撑 dtype | 8 种 | 9 声明/4 实现 | 9 声明/全实现（int64 缺陷） | 8 声明/0 实现 | 9 种全 | 3 种真支持 | 3 种 | 9 声明/int64 bug |
| 明显 bug | 无 | LE 半错 | int64 截断 | 空壳 | 无大项 | dataWidth | 无大项 | int64 假值 |

### 5.2 与我方可迁移清单

1. **NaN 补丁三件套（124 L90-95）**→ 迁移到所有"语义型 min/max/clip"算子：Compare(LT/LT) ∥ Compare(other,other,EQ) + Not + Or + Select，固定 3 条额外向量指令换语义正确。我方 minimum（要 NaN 传播）则反着来：mask = (x<y) | isnan(x)，直接可写。
2. **int64 位拆门控模板（xt5 fmin.cpp L246-314 为最优版）**→ 我方所有涉及 int64 比较的算子（argmax/argmin 距离、topk 比较）统一用 GatherMask 拆位 + hi 门控 + Broadcast 索引 Gather 重组；严禁摆烂队式"直接双倍长度 int32 Min"。
3. **isnan(x)=!Compare(x,x,EQ) 技巧** → 替代任何 IsNaN 需求，无额外 buffer。
4. **行广播对数倍增 Copy（124 L668-676）** → 我方广播类算子（expand/fmin/broadcast 层）核内快路，替换逐行 DataCopy。
5. **host 维度合并（ikuyo L77-90）** → 任意 shape 广播压 ≤4 维的标准预处理，配合"相邻同状态合并"减少 tiling 字段。
6. **标量广播常驻复用（ikuyo FirstBroadcast L576-623 / xt5 sca L580-589 / 摆烂队 B1_1 L342-364）** → 广播标量只 cast 一次，循环内裸 Min——比 NSSS 每 group 重 cast 快一截。
7. **kernel 内 stride 广播引擎（镇魂曲 L28-211）** → 通用兜底路径：host 只传 shape，kernel 现算 stride + 1_vs_N 特例 + chunk 网格——新算子广播部分可直接抄。
8. **GetStoreAtomicConfig/SetStoreAtomicConfig + 倒序遍历（124 L760-784）** → 写出重叠区冲突场景的备选手段，先记入工具箱，用前真机验证。
9. **反面对照自查**：提交前跑"最小用例三连"——含 NaN、含 ±0、int64 大数交叉低位——三个用例能把本族 8 份实现里 6 份的 bug 全部触发。
