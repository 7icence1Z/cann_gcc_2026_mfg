# 51 · bitwiseleftshift 族 14 份对照注释（k51c 重做版）

- 族规模：14 路径 / 总 13,950 行（含 build_out 生成副本）；本次核心源码实际逐行读取 **12,454 行**（op_host + op_host tiling.h + op_kernel 全部，单次 Read ≤900 行）。
- 聚类方法：`tr -d '\r'` 归一 CRLF 后 md5sum。**结论：14 份跨作者全部互异，无跨仓库同源 kernel**。仓库内同源归并 3 处：孵蛋 `.ipynb_checkpoints` 2 份与本体 md5 全同（0 diff）；榴莲 `bitwise_left_shift-Copy1.cpp` 与主 kernel 同源微调（138 vs 144 行，差异约 25 行：UB 预算 190/3 vs 63KB、`+32` 对齐补丁、变量改名，属作者自己草稿）；Tangefly Backup 的 host 与 BitwiseLeftShift2 host md5 相同（作者多代实验目录）。失效路径 0。
- 速记：本族核心难题 = **"左移"没有专用向量指令的普遍认知** → 全族分成 6 大流派：①浮点指数位技巧（2^s 由 Exp 或位运算拼出，再 Mul）②Gather+幂表 ③Power 指令 ④二分分解移位（ShiftLeft 标量+Select）⑤逐移位值枚举 Select ⑥标量回退。int64 是全族最大分水岭（见五节）。

---

## 一、实现方式（每份一小节，带行号）

### 1.1 彳亍口巴（S5/基础性能，383 行：host 111 + tiling.h 23 + kernel 249）

- **host L7-8**：`BLOCK_SIZE=256, BUFFER_NUM=1`；**L31** 按 dtype 选 UB 分份数：int8 12 份、其余 6 份（`ubPartLength = ubLength/ubPartNum/BUFFER_NUM`）。
- **L36-49** 经典大核/小核两档划分：`tailBlockNum` 个核多扛 1 个 256B 块，分别算 `bigCoreLoopNum/bigCoreTailDataNum` 与 small 三元组，`SetTilingKey(1)`（**恒为 1**）。
- **kernel L31-38**：`if constexpr int8` 走 half 路径——**L77-81**：`Cast→half`；`Muls(×0.69314718055)`；`Exp` → 2^s（half）；`MulCast(tmp1,tmp2→outLocal)` 直接乘+降转 int8。**MulCast 一条指令完成"乘完写回低精度"**，全族仅此一份。
- **L83-91（int16/int32/int64 共用的 else 分支）**：指数位拼装法——`Adds(other,127)` → `ShiftLeft(×23)` → `(s+127)<<23` reinterpret 成 float 即 IEEE 2^s → **L90 `Cast(CAST_RINT)` 转回 int32** → `Mul(input, 2^s)`。整条链在 one 个 buffer 上原地串行（L85-89 三次 ReinterpretCast 同地址接力）。
- **kernel L41-42**：非 int8 时 buffer 尺寸**硬编码** 65280/65792 字节（≈UB/3），放弃按 dtype 计算。
- **L116-228 `KernelBitwiseLeftShiftBC_1`（TILING_KEY 3 的 int64 广播路径）**：L171-178 把 other 的 2^s 用 float Exp 算出后，用 **5 次 `Adds(dst[off], src, 0)` 自拷贝扩容 32 倍**；L201-203 int64 也拆成 float 乘（精度陷阱）；但 **host 从未设 key 3 → 整个 BC 类是死代码**（tiling.h L13-22 的 BC 结构体同样孤儿）。
- **广播**：不处理。other 按同偏移读取（L29），隐含假设同形。
- 同源对照表：本份无同源副本。

### 1.2 HustAga（441 行：host 123 + tiling.h 15 + kernel 302）

- **host L6-8** 三个 TilingKey：`TILING_0=1`（一般广播→BruteForce 标量）、`TILING_1=2`（同形→BitwiseKernel 向量）、`TILING_2=3`（中间维广播 `[n0,m,n2]` 且两端相等→BruteForceSpec）。**L37-38** 中间维广播时把 batch_sz 折成 `n1[0]`（一行一批）。
- **BruteForce（kernel L35-70）**：纯标量广播——L47-58 把线性 k 逐维 `%` 还原坐标再 `idx[u] % n2[u]` 合成 x2 下标（**mod 广播恒等式**）；L61-62 `x << l; if(l>=sizeof(T)*8) res=0`——**唯一直接在标量里写明越界移位清零语义**的早期版本。
- **BitwiseKernel int32 向量路径（L190-236）**：**幂表+Gather 法**——L218-225 造 32 项表 `{1,2,4,...,2^30, **第 31 项 = 0**}`（移位 ≥31 → 0，自定义语义）；L255-256 `Muls(x2, sizeof(T))` 后 `Gather(y, buf1, x2_as_uint32)` 取 2^s；L257 `Mul` 收尾。
- **BruteForceSpec（L107-152）**：中间维广播 int64——同样 Gather 幂表，但 **L140 `Cast(buf1, x1)` 把 int64 输入截成 int32** 再乘（高位全丢，正确性只保 x<2^31）；且 `if constexpr` 只实现了 int64，其它 dtype 落进该分支**什么都不算**（静默空转）。
- **host L28-35**：`n1[3]={1,1,1}` 固定 3 维，`for(i<dim1) n1[i]=...` **dim1>3 时越界写栈**。
- 同源对照表：无同源副本。

### 1.3 124（596 行：host 115 + tiling.h 12 + kernel 469）

- **host L5-13 `get_canon_dims`**：倒序展开+剥 1 维的"规范维"预处理；L35-38 把广播维折叠进一维 `high_dim`，统一压成 3 维。**L51 `SetTilingKey(dtype + broadcast?100:0)`** —— 用 dtype 枚举值直接当 key，广播在百位加 100，简洁。
- **L48-49**：`SetBlockDim(GetCoreNumAiv())` 全核上 + kernel 内按 `compute_start/end` 均分（L24-25 `compute_blocks*idx/block_dim*DATA_BLOCK_SIZE` 的**分数切分法**，避免余数集中）。
- **int8 路径（kernel L15-101）**：U=short；L70-71 造 8 项 half 幂表；L77-80 int8↔half↔int16 两次 Cast 提位；**L84 Gather**；L85 Mul；**L86-87 `ShiftLeft(8)`+`ShiftRight(8)` 截低 8 位**（模拟 int8 截断语义）；L88-89 再降回。表只有 8 项，**s≥8 时 Gather 下标越过表 → 未定义**（UB 区初值决定结果，属"赌内存"）。
- **int32 路径（L103-172）**：32 项表 `1<<j` 全造到 31（**不学 HustAga 清零第 31 项**，让 `1<<31` 自然回绕成 INT_MIN，L153；乘法回绕 → 恰好等于 `x<<31` 的模 2^32 语义）→ **表尾不清零 + 乘法回绕**是对的做法。s≥32 依旧越表。
- **int16 路径（L174-247）**：与 int8 同构，U=short、表 16 项，L231-233 经 float 转 Gather 下标。
- **int64 路径 `bitwise_left_shift_long`（L249-339）——全族孤本**：U=int，把 int64 拆两个 32 位字。L280-282 用 `CreateVecIndex>>1<<3` 造 `[0,0,8,8,16,16...]` 字节下标复制 shift 低字；L311-321 对 32 位字做 **5 轮二分左移**（ShiftLeft k + Gather 备份 + ShiftRight(32-k) 取进位 + **L316 `Or(..., {0xcccc.., 0xcccc..}, ...)` 带 mask 参数的 Or** 把进位并入邻字）+ L317-320 用符号位 Compare+Select 处理 s 的对应位；L322-323 `Duplicate(0)`+`Gather(mask 0xaaaa)` 交织合并回 int64。全族唯一**位精确 int64 移位**（无浮点截断）。
- **广播 `broadcast<T>`（L341-429）**：把 other 沿广播维逐级物化（materialize）到 out/workspace **乒乓缓冲**——L356 按轮次奇偶换目标、L412-421 交换 `out_global_tensor`/`workspace_global_tensor`、**L422-423 `CrossCoreSetFlag/WaitFlag` 每轮全核同步**；L361 `TQueBind<VECIN,VECOUT>` 进出队列绑定零拷贝；L388-407 `DataCopyPad` 把一行复制 mid_size 份。广播完成后再跑同形 kernel，输入换成 workspace（L443-466 分发处）。
- **L445 `KERNEL_TASK_TYPE(102, KERNEL_TYPE_MIX_AIV_1_0)`**：在 kernel 内按 key 动态改任务类型。
- 同源对照表：无同源副本。

### 1.4 meaningful（627 行：host 159 + tiling.h 15 + kernel 438）

- **host L19-32**：`MAX_DIM_NUMBER=3`，右对齐补 1；L27-32 算 output 形状 `max(n1,n2)`。**L45-79 四个 key**：1=同形且 ≤10000（标量）、2=同形大（向量）、3=最后一维相等 ≤3000 的前维广播（Broad）、**4=一般广播——但 kernel 只实现 key 1/2/3（kernel L412-431），key 4 无对应分支 → 一般广播直接不出数**（作者 kernel 末尾注释：Case1 Wrong answer / Case3 Run failed / Case2 8.1036 / Case4 13.6588 / Case5 333.731，实测成绩直书源码）。
- **L83-94**：累乘步长后" stride 相同 → 置 0 "标记广播维（`n1[i-1]==n1[i] → n1[i]=0`），广播维步长归零的经典技巧。
- **LeftShiftVector::Compute（kernel L91-178）按 dtype 四条路**：
  - int8（L104-124）：`Mins(X2, 8)` **先钳移位到 8** → +127<<23 → Cast TRUNC 回 int32 得 2^s → Mul → **`ShiftLeft(24)`+`ShiftRight(24)` 截低 8 位**（算术右移带符号扩展）→ int32→float→half→int8 三段降转。钳位使 s≥8 全部归到 s=8（结果低 8 位为 0），**语义干净**。
  - int16（L126-141）：**最诡异的负号法**——`Mins 16` → `And 15`（s mod 16）→ `Adds 15` → `ShiftLeft 10`（=half 指数位 `(s+15)<<10`）→ Reinterpret 成 half **`Muls(×-1)`** → Cast TRUNC 回 int16 得 `-2^s`；x1 同样 `Muls(-1)` → `Mul` 负负得正。低层 API 全部手写 repeatStride `{1,1,8,8}` 形参（L131-140）。加负号的目的存疑（疑似规避某种饱和路径），是全族最费解片段。
  - int32（L142-155）：**指数位加法（exponent-add）版**——L150 `ShiftLeft(x2, 23)`，L151 `Cast<float>(X1float 别名 x1Local)`，**L153 `Add(x1Local, x1Local, x2Local)` 直接把 s<<23 加到 float(x1) 的位模式上**（= 乘 2^s），L154 Cast TRUNC 出 int32。124/Requiescat 同款但这里省掉了单独造 2^s 的 Cast。
  - int64（L156-172）：`Cast(X2, x2)` 截成 int32、`Mins 32`、`And 31`（s mod 32）→ 浮点拼 2^s → **L168 `Cast(X1, x1Local)` 把 int64 输入截成 int32** → 乘回 → `Cast` 回 int64。**高 32 位丢失**。
- **LeftShiftBroad（L199-407）**：前维广播行级流水——L238-246 Init 时把本核起始线性号拆坐标算出 idx1/idx2；**L251-267 Process 里 O(1) 递推行指针**（`idx1 += n1[1]`，越界回绕 `-= n1[1]*shape[1]` 后进位 `idx[0]++`），避免每行重算坐标；Compute 与 Vector 同款。
- **LeftShiftScalar（L6-38）**：`a << b` 直写（L31），b≥位宽交给编译器（UB）。
- 同源对照表：无同源副本。

### 1.5 RequiescatInPace（705 行：host 130 + tiling.h 15 + kernel 560）

- 全族**跨算子代码移植样本**：类名 `KernelGcd`、函数名 `GcdLikely8/16/32`、注释"原GCD代码（完全不动）"（kernel L284）——从自家 GCD/LCM 算子直接搬来改。
- **host L62-64**：`status` 路由——2=同形（KernelGcd 向量）、1=广播非 int64（标量广播）、**5=广播 int64**（专用广播类）；status==0（BruteForce 单核）的赋值被注释（L65）→ **BruteForce 死代码**。
- **host L71**：`length += ((64-alignment)&(alignment-1))` —— 64-alignment 恒为 alignment 整数倍，**与运算结果恒为 0，这一行永远不圆整任何东西**（真正的圆整 while 被注释在 L70）。形似圆整实为 no-op。
- **host L42**：`n2[i+(dim1-dim2)]` 当 dim2>dim1 时下标为负 → **越界写**。
- **GcdLikely16（kernel L285-308，int16）**：**二进制倍增移位**——`Mins(b, 16)` 钳位 → 对 i=0..4：`ShiftLeft(tmp2, a, 1<<i)`（标量移位）→ `And(1,b)` 测位 → `CompareScalar` → `Select(a, bit?tmp2:a)` → `b>>=1`。5 轮 Select 拼出任意 ≤16 移位，**结果语义 = 模 2^16 回绕**（与 PyTorch 一致）。
- **GcdLikely32（L310-323，int32）**：指数位加法——`ShiftLeft(b,23)` → reinterpret a 为 float → `Add(a,a,b)` → `Cast RINT`。与 meaningful/124 同思路。
- **GcdLikely8（L265-283，int8）**：half 域 `(s+15)<<10` 拼 2^s → Mul → 降转；**没有 Mins 钳位**，s≥~17 时 half 指数溢出 → 结果未定义。
- **LcmKernalFastBroadCast64（L374-514，广播 int64）**：Init 强制 `n2[1]=1`（L394-397，只支持中间维广播）；L487 `if constexpr int64 才 Compute`——但 host 只在 int64 时路由到这，安全；Compute 用指数位加法 + **Cast TRUNC 把 int64 输入截成 float**（L456-461，x>2^24 即错）。L482-501 广播索引 O(1) 递推（`if(i2==0)continue; i2=0; idx2+=sz; ...` 的复用逻辑）。
- **LeftShiftKernalFastBroadCast（L58-147，标量广播）**：L97-135 **广播下标 O(1) 递推**——j2/j1/j0 各维回绕时 `idx2 -= s1/s0`，比每次重算便宜。
- **未设 InferDataType**（host L120 只有 SetInferShape）——输出 dtype 依赖框架默认推断。
- 同源对照表：无同源副本（但与自家 gcd/lcm 仓库强血缘）。

### 1.6 孵蛋（779 行：host 141 + tiling.h 15 + kernel 623；ipynb_checkpoints 与本体同 md5 归并）

- **host L73-92**：tiling 里**每次调用都跑两段 `std::cout` 探针循环**（`GetPowerMaxMinTmpSize`/`GetExpMaxMinTmpSize` 对 4 组 shape 打印）——调试残留进生产，host 侧无谓开销。
- **host L58-64**：mode 三态：0=标量 other、1=同形、2=广播。
- **kernel mode0 整段被注释（L43-61）**，但 Process 保留了 offsetB 的一个小聪明：**L414 `op.Process(start, start*mode, start, len)` —— mode=0 时 `start*0=0`，所有核的 other 都从 0 号偏移读**，标量广播免费实现。
- **ComputeInt8Mode1（L134-171）——逐移位值枚举法，全族孤本**：`Duplicate(result,0)` 起底 → **for shift_val in 0..7**：`CompareScalar(shift==val)` → `Muls(×2^val half)` → `Select`。24 条向量指令换**完全定义的语义**（s≥8 谁都没选上 → 0）。L144-145 `workLocal1[chunksize]` 单缓冲上下两半放 data/shift 的布局复用。
- **ComputeVectorMode1_mul（L193-212，int32）**：Exp 法——`Cast→float; Muls(log2e); Exp; Cast TRUNC; Mul`。s=31 时 2^31 转 int32 的 TRUNC 饱和行为未验证（疑点）。
- **ComputeScalarMode1（L235-253，int64）**：标量循环 + **`if(shift<0||shift>=64) 0` 显式越界清零**——孵蛋把越界语义写死在标量路径。
- **int16 整条路被注释（L415-418、L520-553）——int16 输入没有任何 kernel 实现，静默无输出**。
- **workspace 奇偶计数器反序访存（L422-430）**：`workGm(0)%2 && len>threshold` 成立时**先算尾部 threshold 段再算前段**（L425-426），每次调用 block 0 给计数器 +1（L430）→ 相邻两次调用处理方向相反。与 glu 族（55 号文档）同款签名技巧，规避 L2/结尾核延迟。
- **广播（L436-622）**：通用多维——L450-472 分析最后一维：other 尾维=1 → 标量模式；尾维相等 → 向量模式并把连续匹配维累进 `continuous_input_len`；L496-516 每段拆坐标算 other_offset（广播维坐标置 0）。int8/int32/int64 三 dtype 各复制一份（int16 那份全注释）。
- 同源对照表：`.ipynb_checkpoints`×2 md5 与本体全同，归并。

### 1.7 宇宙不怎么闪烁（785 行：host 163 + tiling.h 17 + kernel 605）

- **host L28-44**：广播用 **6 bit 位图** `board_cast`（每维每输入 1 bit），传给 kernel 解码 stride（kernel L474-479 `((board_cast>>i)&1)^1`）。**host L66-86 与 L87-103 两个 if 分支代码逐字相同**（复制粘贴冗余）。
- **host L60-64 `ub_per_length`**：按 dtype 精算"每元素要几份 UB 单元"（int8 3、int16 7、int32 13、int64 24）再除出 tile 长度；**L7-8 `PRESERVE_UB 8KB`** 给临时指令预留。
- **通用模板 Compute（kernel L102-105）**：`U val=inputLocal(i), shift=otherLocal(i); outLocal(i)=val<<shift` ——**向量搬入后标量逐元素移位**（U=unsigned 借无符号类型抹掉符号扩展）。
- **int16 特化（L139-290）——二分分解移位+shift 负法**：`LEFT_SHIFT(b)` 宏（L236-243）：`CompareScalar(otherF ≥ b)` → `ShiftLeft(out, input, b)` → `Select(input)` → **`Adds(outF, otherF, -b)` 剩余移位量随 Select 一起更新** → `Select(otherF)`。依次 b=8,4,2，最后 ≥1 单独处理（L251-253）。**余数 shift 用 float 存**，input 用 half 视图做 Select 的位搬运。**s≥16 时 8+4+2+1=15 封顶 → 得 x<<15 而非 0**（PyTorch 语义为 0），越界语义缺口。int32 特化（L292-444）同款 16/8/4/2/1。
- **KernelBitwiseLeftShiftBoardCast（L446-585）**：3 维通用广播——CopyIn 里 input `DataCopy` 连续段，other **逐元素算 otherID**（L522-530 `dim1*otherStride1*otherDim2*otherDim3+...`）标量读；Compute 标量。通用但慢。
- 同源对照表：无同源副本。

### 1.8 银银是小猫（601 行：host 227 + tiling.h 22 + kernel 352）

- **host L28-138**：教科书式 former/tail 双档 + UB 分块七元组 tiling（formerNum/formerLength/…/tailLastTileLength），L10 `BLOCK_SIZE=512`。L49-66 按 dtype 除 UB：int8/7、int16/14、int32/6（注释里留有 20/12/56 的调参残骸）。
- **host L144-167（广播 key 2）**：假设广播只发生在"第二维"——前缀相等维乘进 BLOCK_DIM，`BLOCK_DIM*=8`、`formerNum/=8` ——**8 个核共享一行 other**（kernel L169 `otherGm.SetGlobalBuffer(... + GetBlockIdx()/8 * formerLength)`）。
- **Compute 同形路径（kernel L95-129）三条**：int8 half Exp 法（L100-105）；int32 **原地 reinterpret float** 的 Exp 法（L109-116，`inputLocal.ReinterpretCast<float>()` 直接当 tmp，省一份缓冲）；else（**int16/int64 共用 float32 RINT 路径** L120-128）——**int64 也走 float32**，x>2^24 即失真，全族常见缺陷的又一个样本。
- **KernelBitwiseLeftShiftBroadcast（L155-324）——other 行复制 16 份批量乘**：L249-253 other 只 `DataCopy` 一次；L207-237 用 **`Adds(tmpOther[off], tmpOther, 0)` 自拷贝倍增**把 2^s 行扩成 N 份；L241-245 主循环 `i+=16`，一次 `DataCopy(pd*16)` 搬 16 行 input，Compute 里一条 `Mul(pd*16)` 对着复制好的 2^s 完成 16 行。
- **倍增份量 dtype 不齐（疑点）**：int8（L213-215）与 int16（L223-225）都只倍增到 **8pd**，而 Mul 按 16pd 处理（L272/L284）——**后 8 行乘到的是未初始化 UB**；只有 int32（L233-236）倍到 16pd 齐活。若测试覆盖 int8/int16 广播且行数>8，结果错。
- **host L147-158**：`broadcastnum` 循环退出时若无差异维，`GetDim(broadcastnum)` 越下标读（边界）。
- 同源对照表：无同源副本。

### 1.9 榴莲真好吃（1348 行：host 149 + tiling.h 18 + kernel 144 + 6 个分支头 838 + Copy1 138）

- **host L11-29**：dim 右对齐补 1 到 8 维（`uint16_t mmInputDims[8]`）；L33-39 判广播。**L58-84 key 路由**：1=非广播、2=一般广播（小规模兜底）、**3=int64 且 2 维且 ≥32K 的广播**（走 64_spec 专用）、**4=32_big——host 从未设 key 4，`bitwise_left_shift_32_big.h` 是死文件**；`bitwise_left_shift_64.h`（132 行）连 include 都没有，纯孤儿。
- **KernelBitwiseLeftShift_32（kernel L11-105）**：Gather+幂表——L69-81 四路展开造 33 项表（**第 32 项 `powerLocal.SetValue(n,0)` = 0**）；L53-57 `Mins(other, 32)` 钳位 → `<<2` 变字节下标 → Gather → Mul。**钳位+表尾清零 → s≥32 结果恒 0**，语义干净。L31 `spaceSize=min(size*4, 63KB)` 显式 UB 预算，`outBuf` 多给 32B（Gather 对齐余量）。
- **_8.h（int8，L40-97）**：16 位域全套——int8→half→int16 两次提位（L60-64），16 项 int16 幂表（第 8 项 0），Gather+Mul 后 **L81-84 `And 0xFF` + `ShiftLeft 8`+`ShiftRight 8` 截低 8 位**，再逐级降转。与 124 的 int8 同款但多一层 And 保证。
- **_16.h（L38-101）**：int16/int32 双 dtype 共用模板（`if constexpr` 分 ShiftLeft 步长 1/2），16/32 项幂表 + 表尾 0，钳位语义同上。int32 分支实际未被调用（主 kernel int32 走 _32 类）。
- **_sca.h（L43-133，广播标量兜底）——向量化坐标分解**：`mapIndex`（L43-78）用 **float 域 Div/Floor/ Mul/Sub 按维循环**把输出线性号批量映射成 input/other 下标（vector 算坐标，无标量除法循环）；L88-99 逐元素 `GetValue/SetValue`，**L93-95 `b>=n_bits → 0` 显式越界清零**。**隐患：Process L105 `iterSize = n_elements_per_iter` 未做尾部截断，size 非整除时最后一段越界读写 GM**（_16.h L97 有 `min` 截断，sca.h 漏了）。
- **_64_spec.h（L8-280，int64 广播向量路径——全族最完整 int64）**：
  - `ShiftLeft_int64_1_bit`（L8-27）：hi/lo 两个 32 位字一次 1 位移位——`ShiftLeft(tmp_hi,hi,1)` + `ShiftRight(tmp_lo,lo,31)` + **`Or(hi_16, tmp_hi_16, tmp_lo_16)` 用 int16 视图拼接** + `ShiftLeft(lo,1)`。
  - Process_iter（L152-246）：GatherMask 拆 hi/lo（L189-190，srcIdx 2/1 = 偶/奇 int32）→ **L203-213 for i=1..64：每轮 1 位左移 + `CompareScalar(shift==i)` + 两个 Select**（64 轮全向量化，无标量）→ s≥64 被 `Mins 64` 钳到 64，第 64 轮恰好移空 → 0。
  - L219-235 **无 scatter 就造 index 再 Gather**：`CreateVecIndex` → `Broadcast<float,2,1>` 复制成对下标 → **`Adds(..., iterSize, mask={0xAAAA..,0}, repeatStride {1,1,8,8})` 奇数下标 +iterSize** → `ShiftLeft(×2)` 变字节 → `Gather(outLocal_32, inputLocal_32, ...)` 交织合并回 int64。
  - CopyInBroadcast（L120-151）：广播源整体载入 UB 后 **Gather 低字/高字两次**（L146/L150），中间手写 `SetFlag/WaitFlag<V_MTE2/MTE2_V>` 事件对（L134-142）保护 tmp 复用。L68 留有自问注释"是因为T写成了int32_t？"。
- **_32_big.h（key 4 死代码）**：同 Gather 法但按全量分块（L77-80 `blockBeginIndex = blockIdx*n_per_iter; += n_per_iter*GetBlockNum()`），L29 注释**"看L2了，有可能不会报异常"**——作者明知道尾部越界赌 L2 不崩。
- **Copy1（138 行）**：主 kernel 同源草稿（UB 预算/对齐 +32 差异），未编译。
- 同源对照表：主 kernel vs Copy1 = 同源微调 25 行（归并为一）；_64.h 未被 include 为孤儿；_32_big.h 被 include 但 key 永不命中（死分支）。

### 1.10 Neptune8（890 行：host 176 + tiling.h 33 + kernel 681）

- **host L47-80 key 四态**：0=同形标量（int8/int64）、1=多维广播标量、2=同形向量化（仅 int16/int32）、3=单维广播（other 每行广播 group 复用）。**L84 `maxBlockPerIter=(ub-PRESERVED)/BUFFER_NUM/TENSOR_NUM/BLOCK_SIZE`** 按路径算 UB 容量（TENSOR_NUM 广播时 2、向量化 7）。
- **L88-89 `while(totalBlocks<=5*nCores && nCores>1) nCores/=2`——核数自适应减半**：块数太少时砍核数，防每核摊不上一个块。全族唯一。
- **BitwiseLeftShiftVeci16Op（kernel L373-501）**：half 域二分分解——`Cast(other→half)` → while shiftBits=16,8,4,2：`Adds(subTmp, halfOther, -shiftBits)` + `CompareScalar(GE)` + `ShiftLeft(shiftTmp, input, shiftBits)` + 两个 Select（L464-471），最后 ≥1 单独一步（L473-477）。**input 保持 int16、用 half 视图参与 Select**（位搬运）。**L417 `curCmpElem` 对齐到 256B**：Compare 要求 256 字节对齐，显式圆整（L381 注释明说）。s≥16 时假定硬件 ShiftLeft(标量≥位宽)=0 才对（依赖硬件行为，未写明）。
- **BitwiseLeftShiftVeci32Op（L508-647）——半成品重灾区**：L516-517 CMP_ELEM_ALIGN 先设 64 又立即覆盖 128（死赋值）；**L588-589 floatOther 的两行 Cast 全被注释 → L618 `CompareScalar(cmpRes, floatOther, ...)` 用的是从未写入的 floatBuf → 最后一步（≥1 位）的掩码是 UB 垃圾**；"处理 ≥32 移位"的整块被注释（L602-606）→ **s≥32 语义错误**；L611 `And(otherintTmp, otherintTmp, subTmp)` 用位清零代替减法——对 s<32 恰好等价（阈值 t 时 s∈[t,2t) 必有 log2(t) 位），但代码未注释此恒等式，读者极易误读。
- **BitwiseLeftShiftOpBroadcastOne（L127-262，单维广播）**：other 行载入一次后按广播组循环；**L165-180 每 4 个 batch 一次 `DataCopyPad`（nPerCopy=4，blockLen=batchDataSize*4）聚合搬运**；Compute **手工 8 路展开**（L202-241 o1..o8/i1..i8/r1..r8 共 24 个局部变量）标量算。
- **BitwiseLeftShiftOpBroadcast（L12-120，多维广播）**：L43-46 预算 dimSuffix；L88-99 每元素从 `elemOffset` 逐维 `%`/`/` 求 other 偏移（O(1) 递增 elemOffset + O(dim) 求坐标）。
- 同源对照表：无同源副本。

### 1.11 ikuyo（1108 行：host 152 + tiling.h 20 + kernel 936）

- **kernel L1-2 注释即技巧**：`#define K_MAX_SHAPE_DIM 0`"通过缩减 Tensor ShapeInfo 维度，优化栈空间"。
- **host L70-92 key 四态**，注释直接标注题面 case：1=同形 int8/16/32（>4096 用 40 核否则 1 核）、3=**3 维中间维广播 int64（case3）**、4=末维广播（**注释"没有case"**——为未测 case 写的路径）、5=通用（每核一行）。
- **BitWiseLeftShift_SP（key1，L189-367）三条 dtype 路**：
  - int32（L310-324）：指数位加法——`ShiftLeft(x2,23)` + `Cast TRUNC(x1→float 原地)` + **`Add(x1Local, x1Local, x2Local)` 位模式相加** + `Cast TRUNC` 出。注意 L311-313 有被注释的"拼 2^s 再 Mul"版本——作者从乘法版改成指数加法版。
  - int16（L325-339）：half 位拼装——`ShiftLeft(x2,10)` + `Adds(x2, 0b0011110000000000)`（=15<<10 half 指数基座）+ `Cast TRUNC` + `Mul`。**直接用二进制字面量写位基座**，可读性好。
  - int8（L340-361）：half 域指数加法——x2 提到 half/int16 后 `ShiftLeft 10`，x1 也提到 half 位模式 int16，**`Add(x1Local16, x1Local16, x2Local16)` 位相加**（= half(x1)*2^s），再降转。s 大时 half 溢出失真。
- **BitWiseLeftShift_CS3（key3，int64 中维广播，L526-672）**：每行 x2 载入一次 → 指数位拼 2^s（L627-629 `ShiftLeft 23` + `Adds 0b00111111100000000000000000000000`=127<<23）→ 行循环 `Mul`。**L638 `Cast(x1Local32, x1Local)` 把 int64 输入截成 int32** —— 同 meaningful/Requiescat/HustAga 的高位丢失缺陷。**L651-670 双重 FreeTensor**：idx1 回绕时 L656 free 了 x2Local32，循环结束后 L670 再 free 一次——若最后恰好跨行，double-free。
- **BitWiseLeftShift_SP_BC（key4 末维广播，L676-914）**：每行标量取 s，**`ShiftLeft(yLocal[align], x1Local[align], x2标量, bcLength)` 行级向量移位**（L828/L893）——ShiftLeft 指令的直接用法之一；bcLengthAlign 32B 行对齐（L735）。L803-850 与 L851-912 两段近乎复制的尾部处理（复制粘贴）。
- **BitWiseLeftShift（key5，L15-186）**：每核一行；x2 是 1 时**标量 ShiftLeft**（L132-143：int16/32 走向量 `ShiftLeft(y, x1, (T)x2, calcLength)`，int8/64 标量循环 `x1<<x2`）；多维时 L90 `idx % dim2[i]` 广播。
- 同源对照表：无同源副本。

### 1.12 Tangefly Backup（旧版，1433 行：host 361 + tiling.h 37 + kernel 1035；= BitwiseLeftShift2 同源）

- **host L7-15**：`ENABLE_PRINT` 宏开关的调试打印框架（主版忘关，见 1.13）。**L17-18 SET_TILING_ARG_FROM_ARGS 宏**批量灌 tiling 字段。
- **L40-102 `computeTilingArgs`**：结构化 13 字段 TilingArg（head/tail core × tile 三元组 + lastValidCoreId + resInvalidLength + resTileNum）——本族最完整的对齐切分数学（32B×BUFFER_NUM 对齐 → 核间对齐 → 核内 tile 对齐三级）。
- **同形 kernel 三流派并存**：
  - int32（`KernelBitwiseLeftShift`，kernel L95-107）：**Power 指令法**——`Power(x2Local, TWO, x2Local, uint8Tensor, length)` 直接算 2^s，`Mul` 收尾。全族唯二用 Power（主版同款）。s≥32 的 2^s 溢出行为未处理。
  - int16（`ForINT16`，L401-423）——**双表 Gather+And 掩码法，全族孤本**：L410-411 `Mins(x2,16)`+`Muls(×2)` 造字节下标；L415 `Gather(y, SHIFT_MASK[17])` 取掩码（表 L447：`{-1, 32767, ..., 1, 0}` = 2^(16-s)-1）→ **L416 `And(x1, mask)` 先截低位**；L417 `Gather(y, MUL_FACTOR[17])`（L448：`{1,2,...,-32768,0}`）→ L418 `Mul`。数学恒等式：`(x mod 2^s)·2^s mod 2^16 ≡ x<<s mod 2^16`——**And 的作用是让大 s 的乘法输入落在安全区间**。s=16 → 表第 16 项全 0 → 0。语义完全定义。
  - int8（`ForINT8`，L562-618）：同款 9 项双表（L641-642）+ **L601-613 手工补符号回绕**：结果 half→float `CompareScalar ≥128` → `Adds(-256)` → `Select` ——**用 Select 模拟 int8 截断的有符号回绕**（128..255 → -128..-1）。
  - int64（`ForINT64`，L651-890）：GatherMask 拆 hi/lo（L787-789）→ 双表 Gather（33 项 int32 表，L883-884）逐字移位 → **L820-838 标量循环处理跨字进位**（tShift≥32 → `lo<<(s-32)` 当新 hi；否则 `lo>>(32-s)` 无符号逻辑右移）→ **L842-851 标量交织写回**（每元素两次 SetValue）。
- **广播（key 4-7）——整段未接线**：host L305 `SetBlockDim(1)`；kernel L1007-1035 四个分支 `op.Init(...)` 后 **`op.Process()` 全部被注释**（L1013/1020/1027/1034）→ 广播输入什么都不做。Backup 是一次放弃的实验（新版主目录才是交付版）。
- 同源对照表：host 与 BitwiseLeftShift2 host md5 全同；kernel 与主版对应类同源微调（Power/双表框架一致，主版加了 BC 类并修了 int64 交织）。

### 1.13 Tangefly 主版（2774 行：host 550 + tiling.h 69 + kernel 2155）——族内最大体量

- **host L7 `ENABLE_PRINT 1`——调试打印在生产版开着**，每次 tiling 打印十几行（相对 Backup 把开关改成 1 后忘了改回）。**L198-204 `expand_shape` off-by-one**：`for(i = shape.size(); i >= 0; --i)` 首轮 `new_shape[n]` 越界写 vector。
- **host L104-134 新增 `computeSingleTilingArgs`**（单核内切分五元组，带 invalidLenPerResTile 精确算尾 tile 废位）。
- **host L320-351 广播"组"（group）划分**：剥尾部双方都为 1 的维 → 判最后维谁要广播（X1BC/X2BC）→ 从尾向前找"广播模式相同"的连续维折成一组（L344-351 的 `a_tt^a_t` 判同模式）——**组内连续、组间广播**，组数=并行度，每组正好一条连续 memcpy。全族最系统的广播 tiling。
- **host L403-413**：int64 广播且双方都不广播末维 → key 7；否则 **key 8——kernel L2153-2155 是空分支 `{}`**，int64 一般广播静默无输出。
- **同形路径**：int8/int16/int32/int64 分别走 ForINT8/ForINT16/ForINT32/ForINT64——Backup 三流派全部保留：int32 **单表 Gather**（L1778-1792：只 Gather MUL_FACTOR[33]，`Mins 32` 钳位 + 表尾 0，比 Backup 的 Power 版更安全）；int16 双表 And 掩码法（L347-364）；int8 双表 + 128 回绕 Select（L681-737）；int64 双字双表 + **主版把标量进位循环换成向量化**：hi/lo 处理不变（L1142-1195），**L1499 `Gather(int32YTensor, int32TmpLocal1, GatherIndices, ...)` 一次交织写回**——L1328-1334 Init 时预造 `[tileLength+i, i]` 下标表（奇=高位偏移 tileLength，偶=低位），Muls ×4 变字节。**Backup 的逐元素 SetValue 交织（2×length 次）变成 1 次 Gather（2×length 个下标）**。
- **广播路径（key 4-6，L404-593/L771-1009/L1824-1997）**：组循环（L470-511）里对每组按 tile 切分；**CopyIn 广播侧用 `GetValue(1 个)+Duplicate(length 个)`**（L518-520/L887-894 等）——广播输入只读 1 个元素后 Duplicate 进 UB；X1BC/X2BC 任一为 1 走 Duplicate，否则 DataCopy。尾 tile 用 `invalidLenPerResTile` 精确截断 CopyOut 长度（L499-503）。
- **key 7 int64 广播有两个类**：`ForINT64BC`（L1248-1539，向量化版，预造 GatherIndices）与 **`ForINT64BCV2`（L1542-1704，最终选用版却退回标量循环** L1663-1674 `GetValue/SetValue` + `if(shift>=64) 0`）——L2149-2150 注释切换痕迹可见：向量版被弃用。V2 保留了 `K_MAX...` 无关的多余 InitBuffer（buffer1/2/3/5/9/10 共 6 份 tileLength×4B，L1304-1313，但 Compute 全没用到——只 InitBuffer 不使用的浪费）。
- 同源对照表：与 Backup 同作者两代——host 13 字段框架同源（Backup 361 行 → 主 550 行新增 BC 部分）；kernel 1035 → 2155 行（新增 BC×5 类 + int32 改单表 + int64 交织 Gather 化）。

---

## 同源对照总表

| 组 | 文件 | 关系 | 处置 |
|---|---|---|---|
| 1 | 孵蛋 kernel/host ×2 checkpoint | md5 全同（CRLF 归一后） | 归并，读本体 |
| 2 | 榴莲 main kernel vs Copy1 | 同源微调 ~25 行（UB 预算、+32 补丁、改名） | 归并，读 main |
| 3 | Tangefly Backup host vs BitwiseLeftShift2 host | md5 全同 | 归并 |
| 4 | Tangefly Backup vs 主版 | 同作者两代，同源演进（13 字段 tiling 框架/三类 Compute 同源；主版 +BC 5 类 + int64 Gather 化） | 分别记录，重点差异单列 |
| 5 | 榴莲 _64.h | 未被 include，孤儿 | 记死文件 |
| 6 | 榴莲 _32_big.h | key 4 永不命中，死分支 | 记死分支 |
| 7 | 124 build_out/autogen 下副本、Tangefly build_out 副本 | 构建产物同 md5 | 不计 |

跨作者 14 份实现 md5 全部互异。

---

## 二、好在哪里（可学）

1. **Gather+幂表是本族最优通用解**（HustAga kernel L218-257 / 榴莲 _32 L53-57、_16 L53-72）：`Mins(钳位) → ShiftLeft(×元素字节) → Gather(取 2^s) → Mul`，4 条向量指令完成任意逐元素移位；表尾清 0 + 钳位使 **s≥位宽结果恒 0**，语义完全定义。榴莲更进一步不清表尾 31 号位、让 `1<<31` 回绕 INT_MIN（kernel L153），保住模 2^32 回绕语义。
2. **浮点指数位三式**（族内三大变体）：①拼 2^s 再乘（彳亍口巴 L88-91：`(s+127)<<23`→reinterpret float→Cast RINT→Mul）；②Exp 法（NoOne L138-140、银银 L101-104：`Exp(s·log2e)`）；③**指数位加法**（meaningful L150-154、124 L317-320、Requiescat L317-321、ikuyo L311-319：把 `s<<23` 直接加到 float(x) 的位模式上）——③少一次造 2^s 的 Cast，指令数最省。
3. **双表 Gather+And 掩码法**（Tangefly L415-418）：SHIFT_MASK 表先 `And` 截低位再 `Mul`，一举解决"乘法溢出+越界移位"两件事，17 项小表常驻 UB（64B），每次 Compute 只 2 次 Gather+And+Mul。
4. **Power 指令一击**（Tangefly L101/L83）：`Power(x2, 2, x2)` 直接得 2^s，比 Exp 省 Muls，比拼位省 Cast——int32 同形路径全族最短（3 条指令）。代价是 s≥32 溢出行为不在掌控。
5. **广播输入"读 1 个 + Duplicate"**（Tangefly 主版 L518-527）：广播维不需搬运整行，`GetValue(1)` 后 `Duplicate(length)`，把广播成本压到一次标量读。
6. **other 行复制 16 份批量乘**（银银 L207-245）：`Adds(dst[off], src, 0)` 自拷贝倍增 2^s 行，16 行 input 一次 DataCopy+一条 Mul——把广播场景的 Exp/位拼装成本摊薄 16 倍。124 的广播物化（L388-407）同理，只是物化到 GM workspace。
7. **int64 双字方案的三个不同完成度**：124（L280-323，位精确二分+带 mask 的 Or 进位）；榴莲 _64_spec（L203-235，64 轮 Select 全向量化+Broadcast/Gather 交织合并）；Tangefly（双表+GatherMask+少量标量进位）。要抄 int64，优先抄 124 的交织下标法（L280-282 `>>1<<3`）与榴莲的 Gather 交织合并（L224-235）。
8. **尾 tile 废位精确回收**（Tangefly 主版 L499-503 `lastTileLength - invalidLenPerResTile`）：把对齐 padding 数出来，CopyOut 时截掉，避免把 padding 写进 GM。其余 13 家大多整 tile 写（依赖 GM 越界无害或恰好对齐）。
9. **核数自适应减半**（Neptune8 host L88-89 `while(totalBlocks<=5*nCores) nCores/=2`）：小数据别硬铺 40 核。
10. **分数切分法均分数据**（124 L24-25 `compute_blocks*idx/block_dim`）：比"前 K 核多 1 块"更均匀，且天然 32B 对齐。
11. **K_MAX_SHAPE_DIM 0 降栈**（ikuyo kernel L1-2 注释明说）：ShapeInfo 压栈优化，一行宏。
12. **debug 打印用宏开关**（Tangefly Backup host L7-15）：`ENABLE_PRINT 0` 空宏替换——好模式（主版忘关是反面，见四）。

## 三、不容易想到的（需要注意）

1. **IEEE 754 指数位就是现成的 2^s 发生器**：`(s+127)<<23` 重解释即 float 2^s（彳亍口巴 L88-91），half 用 `(s+15)<<10`（meaningful L135、ikuyo L327）。S 型浮点硬件白送的移位表，不用 Gather 不用表内存。
2. **`(x mod 2^s)·2^s ≡ x<<s (mod 2^w)`**：Tangefly 双表 And 的数学根据（kernel L416-418）——先把 x 截到低 s 位再乘，结果与直接左移回绕完全一致，且乘法输入永远安全。这个恒等式全族只有 Tangefly 用了。
3. **`1<<31` 的符号回绕恰好是对的**（124 L153）：`static_cast<int>(1<<31)` 得 INT_MIN，`x·INT_MIN mod 2^32 = x<<31`——"表尾不清零"比"清零"更忠实于 C 回绕语义，直觉相反。
4. **Compare 指令要求 256B 对齐**（Neptune8 L381、Tangefly host L56-59、124 L319 `ceil_round(..., 256/sizeof(U))`）：buffer 尺寸要按 256B 向上圆整，否则结果错乱——三家不约而同踩过并写进注释。
5. **标量 ShiftLeft 对 shift≥位宽的行为依赖硬件**（宇宙/Neptune8 二分法封顶在 8+4+2+1=15）：宇宙 int16 在 s≥16 时得 x<<15 而非 0——如果硬件是"移出即 0"，16/32 档反而自愈；不要靠猜，学 meaningful L112 `Mins(X2, 8)` 显式钳位。
6. **`Adds(dst[off], src, 0)` 是 UB 内 memcpy**（银银 L213-215、彳亍口巴 L174-178、榴莲 64_spec 广播源）：向量加 0 复制任意段，比 DataCopyLocal 快且不用排队——但**复制的份数要与消费侧一致**（银银 int8/int16 只复制 8 份却消费 16 份，见四-4）。
7. **指数位加法对 |x|<2^24 才精确**（meaningful L153/ikuyo L316）：float(x) 本身有 24 位尾数，x 一大 Cast 就丢位——"位模式相加"听着精确，其实被前置 Cast 限制了上限；int32 输入要小心 |x|≥2^24 的数据。
8. **Gather 下标是字节偏移**：所有幂表法都 `Muls(下标, sizeof(T))`（HustAga L255、榴莲 _32 L56、Tangefly L411）；忘乘就取错表项，且越界 Gather 不报错只取垃圾（124 int8 s≥8、int32 s≥32 全踩）。
9. **TQueBind 进出绑定**（124 L360）：广播搬运"进来即出去"场景省一次 Alloc/EnQue/DeQue 往返。
10. **手写事件对保护 UB 复用**（榴莲 64_spec L134-142 `SetFlag/WaitFlag<V_MTE2>`）：DataCopyPad 写入的 buffer 紧接着被 Gather 当源读时，MTE2 与 V 的依赖要手动 event 同步——TQue 自动同步被绕过时必须自己补。
11. **workspace 奇偶计数器反序访存**（孵蛋 L422-430）：跨调用把处理方向反转，缓解固定尾核/缓存边界效应；计数器放 workspace[0]，block 0 维护。
12. **mod 广播恒等式**：`idx % dim2[u]`（HustAga L57、ikuyo L90）配合右对齐补 1 维，任意 numpy 广播无需逐维 stride 表——3 维以内最省事的广播下标法。

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（反面实录）

1. **Tangefly Backup 广播四分支 `op.Process()` 全部注释**（kernel L1013/1020/1027/1034）：Init 完直接返回，输出区没人写——广播判例全靠"没被测到"活着。
2. **Tangefly 主版 key 8 空分支**（kernel L2153-2155 `{}`；host L411-413 路由）：int64 且末维需广播时静默无输出——与 Backup 同型问题在新版复活。
3. **meaningful host key 4 无 kernel**（host L72-78 设 key 4；kernel L409-431 只实现 1/2/3）：一般广播不出数；作者自己在源码尾注释承认 Case1 WA/Case3 Run failed（kernel L433-439），还把实测分 8.1036/13.6588/333.731 写在注释里。
4. **银银广播 8 份 vs 16 份**（kernel L213-215 只倍增到 8pd，L272/L284 却 Mul 16pd）：int8/int16 广播后 8 行乘到未初始化 UB；只有 int32 版本（L233-236）补齐 16pd——同仓库三 dtype 自相矛盾。
5. **NoOne mode 10 操作数互换**（kernel L115-119）：`DataCopy(x2Local, x1Gm...)` 把 x1 载进 x2 槽、`x1Local.SetValue(x2Gm...)` 反向——mode10 分支算的是 `x2<<x1`，镜像分支复制粘贴时槽位没换回来。
6. **Neptune8 int32 向量路径三连伤**：floatOther 从未写入却被 `CompareScalar` 消费（L588-589 注释掉 Cast、L618 使用）；"处理 ≥32 移位"整块注释（L602-606）→ s≥32 全错；L611 And 位清零代减法只在 s<32 时成立且无一字注释。
7. **int64 截 int32 五连**（meaningful L168、HustAga L140、Requiescat L456-458、ikuyo L638、银银隐式走 float）：`Cast(x1_int32, x1_int64)` 后再乘 2^s——x≥2^31 或 s≥33 时高位全丢。族内只有 124、榴莲 64_spec、Tangefly 双字法、孵蛋/NoOne 标量法是安全的。
8. **榴莲 _sca.h 尾段不截断**（L105 `iterSize = n_elements_per_iter` 恒定，对照 _16.h L97 有 `min`）：size 非整除时最后一段越界读写 GM（GM buffer 只垫了 255 元素）。
9. **ikuyo CS3 双重 FreeTensor**（L656 循环内 free + L670 循环外再 free）：最后一批恰好跨行时 double-free。
10. **RequiescatInPace host L71 圆整恒零**：`(64-alignment)&(alignment-1)` 数学上恒为 0，真正的圆整循环被注释在上一行——"看着像圆整"的假代码最迷惑。
11. **彳亍口巴 host L16/L30 重复计算 inputLength** 且 L31 分份数与 L41-42 硬编码 buffer 尺寸脱节：int8 走 12 份公式、非 int8 走写死的 65280/65792——改一处忘另一处的典型。
12. **Tangefly 主版 host L198-204 expand_shape off-by-one**（首轮 `new_shape[n]` 越界写 vector）+ **L7 ENABLE_PRINT=1 生产打印**；孵蛋 host L73-92 每次调用跑两段 GetXxxMaxMinTmpSize 探针循环——三家都把调试残留带进了交付。
13. **三维固定假设**：HustAga L28-30/RequiescatInPace L35-36/ikuyo host L20-22（`dim1[i] for i<dimNum1` 数组只有 3）——dim>3 直接写越界；Neptune8（MAX_DIM=5）与榴莲（8 维）是族内仅有的通用维数。
14. **RequiescatInPace host L42 `n2[i+(dim1-dim2)]`**：dim2>dim1 时负下标写——右对齐没判方向。

### 4.2 读者容易踩的坑（读这份代码时的误区）

1. **"左移"≠Shl 向量指令**：全族没人用向量 ShiftLeft 处理逐元素移位（ShiftLeft 的标量形式只能全体移同一位数）。逐元素移位的向量实现只能绕道乘法/查表/Select——先想"2^s 怎么来"，再想"乘回去"。
2. **指数位技巧的三处暗雷**：s≥128（float 指数溢出 → inf）、s≥16（half 溢出）、`Cast TRUNC` 对超出 int 范围的饱和方向未定义—— 彳亍口巴 int8（s≥10 half inf）、NoOne int8/int16（同）、银银 int64（x>2^24 即错）都栽在这里。
3. **And 截位不是丢精度**（Tangefly）：初读以为 `And(x1, mask)` 破坏数据，实际是模乘恒等式的必要步骤——看懂它需要先承认"乘法会回绕"。
4. **Gather 越界不炸**：124 int8 表只有 8 项，s≥8 时 Gather 读表外 UB 内存——结果"看起来偶尔对"（UB 区恰好是 0 或旧表值），换平台/换迭代就翻。凡是"表尾没清零/没钳位"的 Gather 幂表都属此类（124 int8/int16/int32 s≥位宽、彳亍口巴 BC 类、银银广播）。
5. **Power/Exp 的 2^s 在 s≥位宽时不是 0**：Tangefly int32 Power 版、彳亍口巴 BC 类对 s≥位宽没有任何处理——只有 Gather 表法（表尾 0）和钳位法（Mins）天然安全。
6. **mode/key 路由表要对着 host 逐个核**：本族 5 家出现"host 设了 key、kernel 没实现"或反象（meaningful key4、彳亍口巴 key3、榴莲 key4、Tangefly key8、孵蛋 int16）——读 tiling key 分发时先把 host 全部 SetTilingKey 列出来再对 kernel。
7. **广播分支经常是最后一刻才补的**：Backup 注释 Process、主版空分支、NoOne 交换错——同形路径的成熟度不能外推到广播路径。
8. **尾 tile 写 GM 的 padding**：多数实现整 tile CopyOut，padding 字节跟着写进 GM（XingChi 式 `invalidLenPerResTile` 截断只有 Tangefly 做了）——评审时关注 GM 越界写是否被"恰好对齐"掩盖。
9. **`long` 不一定是 8 字节**（124 L251 `using T = long`）aarch64 上才成立；可移植写法应显式 int64_t。
10. **std::cout/printf 进 host tiling 会拖每次调度**（孵蛋/Neptune8/meaningful/宇宙 host 均有残留）——量测 host 侧开销时先查这些。

---

## 五、横向对比表（14 行）

| # | 作者 | 行数 | 核心手法（主路径） | 广播支持 | int64 方案 | s≥位宽语义 | 关键风险 |
|---|------|------|--------------------|----------|------------|-----------|----------|
| 1 | 彳亍口巴 | 383 | half Exp+MulCast（int8）/指数位拼 2^s+Mul（其余） | 无 | float 截断（且 BC 类死代码） | 未处理（s≥8 half inf / 越表） | key3 死分支；buffer 硬编码 |
| 2 | HustAga | 441 | Gather+幂表（int32）/标量（其余） | mod 恒等式标量 | int64 截 int32 Gather | 表尾 0→清零语义 | spec 分支非 int64 空转；>3 维越界 |
| 3 | 124 | 596 | Gather 幂表（8/16/32）+ int64 双字位精确 | workspace 物化+乒乓+CrossCore 同步 | **双字二分+mask Or（位精确孤本）** | 表法越表（未定义） | get_canon_dims >3 维越界 |
| 4 | meaningful | 627 | 指数位加法（int32）/half 位拼装（8/16）/标量 | 前维广播行递推；一般广播无 kernel | 截 int32 | Mins 钳位→0（int8 干净） | key4 无实现（自认 WA）；负号法费解 |
| 5 | RequiescatInPace | 705 | 二分倍增 Select（int16）/指数位加法（int32）/标量 | O(1) 递推标量 | 广播 int64 走 float 截断 | Mins 钳位（int16 干净） | host 圆整恒零；n2 负下标；int8 无钳位 |
| 6 | 孵蛋 | 779 | **逐移位值枚举+Select（int8 孤本）**/Exp 法（int32）/标量（int64） | 通用多维坐标映射 | 标量显式清零 | 显式 0（标量路）| **int16 无实现**；host 探针打印 |
| 7 | 宇宙不怎么闪烁 | 785 | 二分分解宏（16/32）/标量（8/64） | 6bit 位图+逐元素 otherID | float32 RINT（失真） | 封顶 15/31（非 0，疑错） | host 广播两分支重复 |
| 8 | 银银是小猫 | 601 | Exp 法（含原地 reinterpret） | other 行 ×8 核共享+复制 16 份 | float32 RINT（失真） | 未处理 | int8/16 广播复制 8 份消费 16 份 |
| 9 | 榴莲真好吃 | 1348 | **Gather 幂表（8/16/32）+64 轮全向量化双字（int64）** | 向量化坐标分解标量兜底+Gather 广播源 | **64 轮 Select+Gather 交织（位精确）** | Mins 钳位+表尾 0→恒 0 | _sca 尾段越界；2 个死文件/分支 |
| 10 | Neptune8 | 890 | half 域二分（int16）/标量 | 单维广播 4-batch 聚合+8 路展开 | 标量 | 依赖硬件 ShiftLeft 饱和 | int32 向量路径半成品（垃圾掩码） |
| 11 | ikuyo | 1108 | 指数位加法/half 位拼装/行级 ShiftLeft | 组/行级广播+标量 ShiftLeft | 截 int32（CS3） | 显式 0（key5 标量路） | CS3 双 free；>3 维越界 |
| 12 | Tangefly Backup | 1433 | Power 指令（int32）/双表 And 掩码（8/16）/双表双字（int64） | **无（Process 全注释）** | 双表+标量进位交织 | 表尾 0→恒 0（16/64）；Power 溢出（32） | 广播废弃 |
| 13 | Tangefly 主版 | 2774 | 双表 And 掩码（8/16）/单表 Gather（32）/双表双字+Gather 交织（64） | 组级广播+Duplicate+尾废位回收 | 双字（同形）+标量（BCV2） | 表尾 0→恒 0 | key8 空；expand_shape 越界；打印没关 |
| 14 | NoOne | 569 | half Exp（8/16）/float Exp（32/64）/ShiftLeft 标量（key20） | 5 维坐标标量回退（mode10 疑似互换） | float32 RINT（失真） | 未处理 | mode10 操作数互换 |

**收敛点**：①"左移=乘 2^s"是 14 家共同的第一直觉；②表尾清 0+Mins 钳位（榴莲/HustAga/Tangefly）是越界语义的干净解；③广播行递推（O(1) 更新下标） meaningful/RequiescatInPace/Neptune8 三家独立收敛；④int8 全走 half 域是 9/14 家的选择。
**分水岭**：int64 是唯一的"高下立判"——5 家截 32 位（错），2 家 float32（错），只有 124/榴莲/ tangefly双字/ 孵蛋&NoOne 标量对。

## 与我方可迁移清单

1. **Gather 幂表标准件**（抄榴莲 _32 L53-57 + _16.h 全文件）：33 项表 + Mins 钳位 + 表尾 0，int32/int16 双 dtype 一份模板，~40 行拿下逐元素移位主路径。
2. **双表 And 掩码恒等式**（Tangefly L415-418 + L447-448 表数据）：需要"乘法输入安全区"的场景（int16 乘法饱和敏感的平台）直接搬。
3. **int64 双字工具集**：124 的 `>>1<<3` 复制下标（L280-282）+ 榴莲 `ShiftLeft_int64_1_bit`（64_spec L8-27）+ 榴莲 Gather 交织合并（L224-235）三件套，可拼出全向量化位精确 int64 移位。
4. **指数位加法**（ikuyo L311-319 写法最清晰）：已知 |x|<2^24 的 int32 数据路径，3 条指令完成移位。
5. **广播"读 1 个 + Duplicate"**（Tangefly L518-527）与 **other 行 ×16 复制**（银银 L213-236，注意份量配平）。
6. **组级广播 tiling**（Tangefly host L320-367）：同广播模式连续维折组 + 组间并行的划分法，可直接复用到任意逐元素广播算子。
7. **尾 tile 废位回收**（Tangefly `invalidLenPerResTile` L499-503）与 **分数切分法**（124 L24-25）。
8. **核数自适应减半**（Neptune8 L88-89）与 **K_MAX_SHAPE_DIM 0**（ikuyo L1）。
9. **mulCast 一条龙**（彳亍口巴 L81）：int8 输出场景省一次独立 Cast。
10. **int8 逐移位枚举**（孵蛋 L148-160）：对语义正确性要求最高、性能要求一般的 int8 小数据场景，24 条指令换"绝对无 UB"。
