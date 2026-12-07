# 58 · trunc 族与 logcumsumexp 族逐行对照注释

> trunc 8 份（2024 冠军赛基础性能）+ logcumsumexp 5 份（S6 挑战性能）。CRLF 归一（`tr -d '\r'`）后 md5 聚类：13 份 kernel 实现互不相同，**无同源副本**（LPC6033 自身 `.ipynb_checkpoints` 与本体 md5 一致已归并；trunc 7 份带完整 op_host，TITR/逻格无 build 目录）。实际逐行读取约 4,700 行 kernel + 约 1,400 行 op_host，合计约 6,100 行核心源码（单次 Read ≤900 行）。
>
> 语义锚点：trunc 是**朝零取整**（`trunc(-2.7) = -2`），不是 floor——负数是全族第一雷区；logcumsumexp 是 log 域前缀和 `y[i] = log(sum_{j<=i} exp(x[j]))`，核心矛盾是 exp 溢出与长链累加误差。

---

## 一、实现方式（每份一小节，带行号）

### 1.1 NPU124/Trunc（op_kernel/trunc.cpp 185 行 + op_host 133 行）

- 单核模板 `KernelTrunc<TYPE_X>`，tileNum 向上取整（L15）；尾块单独长度处理（L71-82）。
- **整数域走 Init 内标量直拷**：`uint8/int32/int8` 三个分支在 Init 里 `for i<totalLength: Gm_y.SetValue(i, Gm_x.GetValue(i))`（L44-64）；host 对三种整数 dtype 置 `ts=1`（op_host L45/L52/L59），kernel 入口 `if(tiling_data.ts!=1) op.Process()`（L181-184）——整数分支根本不进流水线。
- half 三步链（L111-113）：`Cast(b1=int32, x, CAST_TRUNC)` → `Cast(b2=float, b1, CAST_NONE)` → `Cast(y=half, b2, CAST_NONE)`。
- float 两步（L118-119）：`Cast(b1, x, CAST_TRUNC)` → `Cast(y, b1, CAST_NONE)`。
- bf16（else 分支）三步全 TRUNC（L136-138）：int32 TRUNC → float TRUNC → bf16 TRUNC。
- host 按 dtype 分 UB 预算档位：`NUM`（32B 块数）bf16=10 / f32=7 / f16=9 / int8+uint8=20 / int32=10（op_host L26-67），`tile_size = ub_size/32/NUM*ALIGN_NUM`（L79）。
- L23-43 注释掉的逐元素标量实现（其中 L34-43 的 float 分支把结果错写成 `half`，是注释废案里的笔误）。

### 1.2 TITR/JS_Template1/Trunc（101 行）

- JS 标准模板骨架：`blockLength = core_size + core_remain` 再 32B 对齐（L12-15），单核处理整块。
- 类型中转 buffer 按 dtype 条件分配：half 备 int16、bf16 备 int32+fp32、f32 备 int32、int8 走 fp16（L21-31）。
- half（L57-58）：`Cast(x_int16, xLocal, CAST_TRUNC)` → `Cast(yLocal, x_int16, CAST_TRUNC)`——**int16 中转**。
- bf16（L62-64）与 float（L67-68）：int32 TRUNC 中转，回程 float/bf16 也用 CAST_TRUNC。
- int32 直算 `Adds(yLocal, xLocal, 0)`（L70）。
- else 分支（int8/uint8，L72-75）：`CAST_NONE` 升 half → `Adds(+0)` → `CAST_ROUND` 降回——int8 经 fp16 绕一圈做恒等变换。
- L5-6 `Map<int8_t>{half}` 类型映射结构体定义后从未使用（死代码）。

### 1.3 Tangefly/Trunc（op_kernel 108 行 + host）

- `kernel_inc.h` 宏封装（ALLOC/ENQUE/DEQUE/GET/FREE/SET_GLOBAL/INIT_QUEUE_N）。
- **模板特化双类**：`MyTrunc<DATA,1>` 计算型（L7-61）与 `MyTrunc<DATA,2>` 整数直通型（L63-96，`TQueBind<VECIN,VECOUT>`，exec 里只有 CopyGM2UB/CopyUB2GM，零 Vector 指令）。
- 入口按 `TILING_KEY_IS(1)/(2)` 分派（L100-108），host dtype 判定设 Key 1=浮点 / 2=整数（host L17/L28），L102/L106 再用 `if constexpr` 过滤 dtype 兜底。
- float 直转（L23）：`Cast(out, in, RoundMode::CAST_TRUNC)` **float→float 一步到位**。
- bf16/f16（L26-28）：升 f32（CAST_NONE）→ f32 内 `CAST_TRUNC` → `CAST_RINT` 降回。
- 整数域直通即 trunc 恒等，语义正确（整数的朝零取整是自身）。

### 1.4 XJTU-MIV/Trunc（132 行）

- **类名 `KernelGelu`**（L5）——从 Gelu 工程复制后未改名（入口函数倒是 `trunc`，L121）。
- Process 手工双发射：`for i+=2` 展开两份 CopyIn/Compute/CopyOut（L43-50），`loopCount%2` 补奇数块（L51-55），尾块 `final_length`（L56-58）。
- int8/uint8（L71-74）：升 half（CAST_NONE）→ `Cast(yLocal, fp16_tmp, CAST_TRUNC)` 降回。
- half（L78-80）：int32 TRUNC → float NONE → half NONE。
- float 直转（L84）：`Cast(yLocal, xLocal, CAST_TRUNC)` f32→f32 一步。
- int32 `Adds(+0)`（L88）；bf16 三步 TRUNC 链（L92-94）。
- TPipe 由外部传入（L11 `TPipe* pipeIn`），与多数自持 TPipe 的写法不同。

### 1.5 grip_lab/Trunc（135 行）

- **真多核**：`blockLength = core_size + (最后核加 core_remain)`（L13），`startPointer = core_size*GetBlockIdx()`（L17）。
- CopyOut 尾块 32B 对齐上取整 `(length+31)/32*32`（L54）——UB buffer 本身按 tileLength 分配，多写的是对齐冗余，不越界。
- 整数域 Local↔Local `DataCopy` 两跳直通（int8 L66-70 / uint8 L71-75 / int32 L76-80）。
- **float 用 int64 中转**（L82-84）：`Cast(int64x, x, CAST_TRUNC)` → `Cast(y, int64x, CAST_RINT)`——64 位中转杜绝 |x|>2^31 溢出。
- **half 用 SetDeqScale 技巧**（L86-91）：`Cast(int32x, x, CAST_TRUNC)` → `SetDeqScale(1.0)` → `Cast(y, int32x, CAST_RINT)`——借反量化 scale 做 int32→half 转换，全族孤本。
- bf16（L94-99）：int32 TRUNC → float RINT → bf16 RINT；注意 L95-96 `int32x` 与 `floatx` 从**同一块 b_tmp1** 用不同类型视图取出（int32/float 别名复用同一 buffer，省一块 TBuf）。

### 1.6 昇腾算子开发/op_kernel（trunc.cpp 54 + trunc_.cpp 178 + trunc_f32.cpp 87）

- 主入口直接 `#include "trunc_.cpp"` / `#include "trunc_f32.cpp"`（trunc.cpp L17-18）——把 cpp 当头文件 include，非常规组织。
- 浮点类型专用类 `KernelTruncF32`（trunc.cpp L35-43 分派），非 float 走通用 `KernelTrunc`。
- `is_former` 计算后从未使用（trunc.cpp L27，死代码）；自带调试宏体系（`DEBUG_ENABLE_KUNLUN`、`P()` 打印宏、`Sync()` 宏）与 `DataCopySafe` 安全搬运封装（copy_kl.h/debug_kl.h）。
- **整数域 GM→UB→GM 直通**：int8/uint8/int32 只做 `Sync(MTE2,MTE3)` + `DataCopySafe(output_yGM[...], input_x, ...)`（trunc_.cpp L80-93），零 Vector 计算。
- float（trunc_.cpp L102-107）：`y_int32 = output_y.ReinterpretCast<int32_t>()` 把**输出缓冲当临时** → Cast TRUNC → Cast NONE 回 y → `Muls(y, y, 1.0f)`（乘 1 补一条向量指令）。
- half（L120-124）：int16 中转 TRUNC → int16→half NONE → `Muls(y, y, (half)1)`。
- bf16（L140-144）：int32 TRUNC → float NONE → bf16 TRUNC。
- f32 专线（trunc_f32.cpp L59-72）：`x_i32 = input_x.ReinterpretCast<int32_t>()` **输入缓冲原地 reinterpret**，Cast 原地转换，全程只开一块 inQueue buffer（L26，无 outQueue）。

### 1.7 载流子/Trunc（164 行）

- 非模板类直接用 `DTYPE_X` 在成员函数里 `if constexpr` 分派。
- int32/int16 直通：`TQueBind XbindQ`（L146），CopyIn Alloc+DataCopy+EnQue（L66-75）。**但 CopyOut 里是 `AllocTensor` + DataCopy 出去 + 再 `EnQue`（L125-134），不是 DeQue**——CopyIn EnQue 的 tensor 从未释放，CopyOut 写出的是新分配的 buffer；深度 2 的队列连续两次 EnQue 无 DeQue，写法违背队列契约（能跑是踩在 TQueBind 隐式转运行为的边缘上）。
- uint8（L84-91）：升 half CAST_NONE → `CAST_TRUNC` 降回。
- **float 原地转换**（L96-97）：`Cast(yLocal.ReinterpretCast<int32_t>(), xLocal, CAST_TRUNC)` → `Cast(yLocal, yLocal.ReinterpretCast<int32_t>(), CAST_TRUNC)`——输出 tensor 自身 reinterpret 当临时，省一块 buffer。
- half（L104-107）：tmp float 升 NONE → tmp 原地 reinterpret int32 TRUNC → 回 half TRUNC。
- bf16（L114-118）：四步 NONE/TRUNC/TRUNC/TRUNC（升 f32 → f32 原地转 int32 → 回 f32 → 降 bf16）。
- Compute 缺 int32/int16 分支（直通），int16 分支只在 CopyIn/CopyOut 出现。

### 1.8 逻格创新/Trunc（322 行 + host 126 行）

- **四个独立类 + TILING_KEY 分派**：200=直通 `KernelTruncDC`（L6-66）、100=bf16 `KernelTruncBF`（L69-145）、300=half `KernelTruncHALF`（L148-222）、400=float `KernelTruncFLOAT`（L226-298）；host dtype 判定（host L35-47）。
- 直通类 Process 只有 CopyIn+CopyOut，CopyOut 里是规规矩矩的 `DeQue`（L49）——与载流子形成正反对照。
- bf16（L123-127）：float NONE 升 → **int64 TRUNC** → float RINT → bf16 RINT——64 位中转防溢出。
- half（L202-204）：int32 TRUNC → float RINT → half RINT。
- float（L280-281）：**int64 TRUNC** → float RINT。
- Compute 签名只带 length 不带 progress（L118/L196/L274），CopyIn/CopyOut 却带 progress——复制改写留下的不对称。
- host L74 `std::cout << "tiling_key:"` 调试打印残留。

### 1.9 LPC6033/op_kernel/logcumsumexp.cpp（397 行 + host 88 行）

- 两类分派：KEY 0 = dim 是最后一维（连续），KEY 1 = dim 非最后一维（host L29-31 判定；`batch_size`=dim 前积、`length`=dim 长、`batch_size_vec`=dim 后积，host L15-26）。
- **手写 exp 近似 `exp_approx`**（L28-66）：`x < -87.3f` 直接返 0（下溢边界 log(FLT_MIN)≈-87.3）；范围缩减 `k=(int32)(x*INV_LN2-0.5f)`（负数减 0.5 等效 round，注释 L40）；5 阶霍纳泰勒逼近 exp(r)（L52-56）；重构用指数位直写 `scale.i = (k<<23) + 0x3F800000`（L63）。
- **手写 log1p 近似 `log1p_approx`**（L74-99）：atanh 恒等式 `log1p(f) = 2*atanh(f/(2+f))`，4 阶霍纳（L92-95），`f<1e-5f` 直接返 f（L76-78）。
- **连续路径（KEY 0）是标量串行 log 域累积**：`IterateAndCalculateLSE`（L137-166）逐元素 `GetValue`，`running_lse = max + log1p_approx(exp_approx(min-max))`；`min == -1e30f`（初始哨兵）直接 `running_lse = max_val`（L151-153）；哨兵初值 `-1e30f`（L170）。
- L109-115 `VectorizedPrefixSum` 定义后从未调用（注释自嘲"当前使用简单的串行累加实现"，死代码）。
- 非连续路径（KEY 1，L255-378）是真向量化：`prefix_lse_vec` 状态向量 `Duplicate(-1e30f)` 初始化（L305），每步五连 `Max/Min → Sub → Exp → Adds(1.0) → Log → Add`（L325-333），`DataCopy(prefix_lse_vec, result_vec)` 滚动状态（L337）；每步对整条向量 CopyIn/CopyOut（L314/347）。
- float 路径零中间拷贝：输入输出 LocalTensor 直接当计算缓冲（L185-190 注释明说"零中间拷贝"）；非 float 才走 `calc_buf.GetWithOffset` 分区（L195-196，`base=64` 字节偏移对齐，L182）。
- 全程 `DataCopyPad` 支持任意长度（L220-222）；`BUFFER_NUM=1`（串行依赖，无流水空间）；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（L385）。
- host L34 `printf("%d %d %d\n", ...)` 调试残留。

### 1.10 iamzz/Logcumsumexp（622 行）

- 通用 ndarray：`loopCount`=dim 前积（批数）、`cycles`=dim 长、`interval`=dim 后积（行宽）；批维均分多核带余数（L41-49）；`intervalPad` 32B 对齐行宽（L62）。
- **三路径**（Process L250-303）：
  1. `interval ≤ tileDataMaxNum`：一次 DMA 搬 `length` 个 dim 步（`copyParams{length, interval*sizeof(T)}`，L423），Compute 里沿 `k<length-1` 逐步 online 更新（L505-529）——DMA 批量化减少往返。
  2. `interval > tileDataMaxNum`：按 `jBlock` 分块逐 dim 步循环（L279-303），`ComputeBlock` 块内向量累积。
  3. 一维输入 `useTorch`：`ComputeTorch`（L118-170）逐 dim 步 k 循环。
- **向量化 Log1p（无分支分段）**（L97-116）：`s = Sign(|x|-1e-5)*0.5+0.5`，`y = s*log(1+x) - (s-1)*(x-x*x*0.5)`——小值泰勒与大值 log(1+x) 用 Sign 选择器一条流水合成，无 if。
- **USE_MAX_OFF 概率域 online**（L382-406 核心）：`newMax = Max(x, runningMax)` → `decay = Exp(runningMax-newMax)` → `temp1 *= decay`（旧累计按新 max 缩放）→ `x -= newMax` → `Exp` → `acc = temp1 + exp(x-newMax)` → 输出 `y = Log(acc) + newMax`。per-column running max 向量状态（L370/406 DataCopy 滚动）。
- **largeCycles 分桶防精度损失**（`cycles > LARGE_CYCLES=500000` 触发，L75-79）：每 `BASE_CYCLES_STEP=100` 步把 temp1 归并进 base（`Add(base,base,temp1)` + `Duplicate(temp1,0)`，L477-481），输出前 `Add(y, y, base)`（L534-536）——长链累加拆桶。
- half/bf16 用 `K=float` 条件类型缓冲（`std::conditional_t`，L66）+ `CAST_RINT` 回写。
- 反面痕迹：L227-243 `isTrue` 死代码区（外层 `if constexpr(std::is_same_v<T, half>&&false)` 恒假，内部还包着 `for m<200000000` 双层死循环的实验框架）；L27 `this->size = size;` 成员自赋值（size 未传参、后续也未使用）；`ProcessGlobal()` 死函数（L87-95）；L288 作者自注 TODO "intervalPad is not uint64_t, so it may be wrong"。

### 1.11 ikuyo/Logcumsumexp（935 行 + host 115 行）

- 三类：KEY 0 通用（beforeLength×midLength×afterLength 三维分解，host L27-36）、KEY 1 末维 fp16/bf16（host L52-54）、KEY 2 末维 fp32（host L55-57）；KEY 1/2 时 `SetBlockDim(beforeLength)` 一批一核。
- **KEY 0 跨轴 strided 搬运**：`DataCopyPad` with `copyParams{calcLength, 1*sizeof(T), (afterLength-1)*sizeof(T)}`（L97-103）——一次搬"每元素间隔 afterLength"的 dim 序列，元素落 UB 按 32B 间隔排列，标量读 `idx = i*num32`（L134）。
- KEY 0 标量 log 域累积（L133-160）：`cum = maxx + log1p(exp(minn - maxx))`；bf16 输出经 32B tmpQueue 单元素 Cast ROUND（L149-156），注释里留有 `cum+0.0075f` 补正实验（L148）。
- **KEY 2（fp32 末维，生效版）分块向量化前缀和**（L728-747）：`ReduceMax` 块内 max → `Adds(calcLocal1, xLocal, negMaxx)` → `Exp` → **官方 `CumSum<float, CumSumConfig{true,false,false}>` + `CumSumInfo{1, calcLengthAlign}`**（L745-747）→ 加跨块项 `expCumSubMaxx = calcExp(cum - maxx)`（L754-756，`cum` 是跨块状态标量）→ `Log` → `Adds(yLocal, calcLocal2, maxx)`；`cum = yLocal.GetValue(calcLength-1)` 尾元素回传（L763）。
- **KEY 1（fp16/bf16 末维）的向量化版被整段注释**（L434-486，含 ReduceMax/CumSum/Log 完整链），生效版退回标量逐元素（L407-432）——作者在向量化版踩坑后回退，回退原因未写明。
- 自写 `exp`（L263-285）：±88 饱和、`n=round(x/ln2)`、5 阶霍纳、`(uint32_t)(n+127)<<23` 位操作 2^n。自写 `log1p`（L201-261）：`|x|<1e-4` 用 `while(fabsf(term)>1e-7f)` 级数收敛，否则走 `calcLog(1+x)`。
- **借硬件向量单元算标量**（L178-200）：`calcExp/calcLog` 把单个元素 SetValue 进 32B buffer → `Exp/Log(...,1)` → GetValue——device 上没有标量超越函数时的曲线救法。
- `fast_exp` 留有作者翻车自注："现在这个方法有问题，不知道为什么"（L287/L616）——四阶/五阶拟合尝试全部注释废弃。
- `MIN_FLOAT = -1e38F`（L13，注释掉的 -FLT_MAX）。
- 反面：`EnQue` 后立即 `DeQue`（L108-109/L163-164/L398-399/L771-772）——BUFFER_NUM=1 且零流水，队列只当代码骨架；全文件近半是注释废案。

### 1.12 拿了橘子跑/Logcumsumexp（op_kernel 666 行 + mymath.h 232 行 + host 220 行）

- host `mergeShape`（L14-61）：`newShape0`=dim 前积（批数）、`ADimLength`=dim 长、`PDimLength`=dim 后积；**dim==0 特殊返回 dimaxis=0** 且强制单核（L56-60 + L116-121 `block_num=1`）；tile 切分 `cut_1_dim(PDimLength, 2048, ...)`（L115），`max_tile_len=2048`。
- KEY 判定：`PDimLength==1`（dim 是最后一维）→ KEY 1，否则 KEY 0（host L136-138）。
- **KEY 0（dim 非末维）向量化 online**（Compute L116-179）：每步搬 `tileLength`（PDimLength 的 2048 分段）连续元素，`Max(v_max, xLocal, v_acc)` / `Min` → `Sub` → `Exp` → `Adds(+1)` → `Ln` → `Add(v_acc, v_exp, v_max)`（L131-144）；half/bf16 先 Cast 升 f32（L155）。`Compute1st` 初始化 `v_acc = x`（L79-114）。
- **KEY 1（dim 连续）标量累积**（Compute L325-375）：`v_acc(0)` 单标量状态逐元素 `xLocal(i)` 更新，`Exp(v_exp, v_exp, 1)` 借向量单元算 1 元 exp，`mylog1pf` 用移植库标量算。
- **fdlibm/freebsd 移植库 mymath.h**：`mylog1pf`（L59-151，位操作分级 + ln2_hi/lo 分离 + 7 阶多项式 Lp1-Lp7，`log1p(-1)=+inf / x<-1=NaN` 特判 L87-88）与 `myexpf`（L158-232，o/u_threshold 饱和 ±88.7/±103.9、ln2HI[2]/ln2LO[2] 高低位、P1/P2 二阶、`twopk` 位操作、`k<-125` 拆 `twom100`）。
- 平台限制记录："cannot cal host api(log1p) from device"（L138/L163 注释）——device 侧不能调 host 数学库 API，所以 log1p 要么 Adds+Ln 近似要么移植库。
- **#if 0 整段 KEY 1 旧版**（L429-652）：两遍扫描（先 `ComputeMax` 求全链全局 max_val，再 `ComputeLn`），块内 `CumSum` 向量化（L550-552）+ float 版标量累加（L516-520）——被弃用的"全局 max + 向量化前缀和"方案（代价是数据读两遍）。
- `myexpf` 移植了却没被启用（Compute 内 `#if 0` 掉 `myexpf` 分支，L339/L361）。
- host `ENABLE_LOG 0/1` 开关 + `std::cout` 打印链（L97-113 等）调试残留。

### 1.13 镇魂曲/logcumsumexp（336 行 + host 89 行）

- 单 kernel 通用 ndarray：`loopCount`=dim 前积、`cycles`=dim 长（L34）、`interval`=dim 后积（L35-37）；interval 按 `tileDataMaxNum` 分 `circulate`/`lastHoleData`（L49-51）。
- **双策略分核**（Process L83-161）：`loopCount >= total_k_tasks`（批多）按 z 均分（L94-126），否则按 k（interval 块数）均分（L133-159）——"哪维大并行哪维"，避免某维=1 时核空转。均分公式 `tasksPerBlock*blockId + (blockId<remainderTasks ? blockId : remainderTasks)` 前余后均（L101/L140）。
- **概率域累积 + Kahan 补偿**（核心 L163-213）：
  - `isFirst`（i==0）：`Duplicate(presum, 1.0)`、`Duplicate(tempc, 0.0)`、`premax = x`、`y = x`（L173-177）。
  - 后续每步：`temp = premax` → `premax = Max(premax, x)`（跨步 running max 向量）→ `temp = temp - premax`（≤0）→ `Exp` → `presum *= Exp(oldmax-newmax)`（旧累计按新 max 缩放）→ `temp = Exp(x - premax)` → **Kahan 补偿四连**：`y = temp - tempc`、`x = presum + y`、`tempc = (x - presum) - y`、`presum = x`（L202-206）→ 输出 `y = Ln(presum) + premax`（L210-211）。
  - presum 存概率域（不是 log 域），Kahan 补偿项 tempc 承接被舍掉的低位——全族唯一带补偿的前缀和。
- **fp32→half 溢出注入**（L250-262）：结果与 `65504`（half max）比较 `LE` 时 Select 注入 `+inf`、与 `-65504` 比较 `GE` 注入 `-inf`、自比较 `EQ` 注入 `NaN`（`Compare(bits, temp_y_f, temp_y_f, EQ)` 利用 NaN≠NaN 判 NaN）——三段显式 inf/NaN 注入。bf16 同理（L277-286，`ToBfloat16` 构造）。
- **tmpBuffer5 未分配**：L235 `auto bits = tmpBuffer5.Get<uint8_t>()`，但 Init 里只有 tmpBuffer1-4 与两个 QueueTemp 的 InitBuffer（L69-79）——`tmpBuffer5` 声明于 L308 却从未 `InitBuffer`，Get 返回野指针写 Select 掩码（未定义行为，能跑是踩内存布局运气）。
- CopyIn 尾块 32B 对齐上取整多读（L218 `copySize=(copySize*sizeof(T)+31)/32*32/sizeof(T)`，DataCopy 非 Pad）+ CopyOut 用 DataCopyPad 精确写（L298-300）——出入不对称。
- host UB 预算魔法数：`tileDataMaxNum = ubSize/32/4/9*32`（host L36）——除数 9 对应 kernel 9 块 InitBuffer，注释没写明对应关系。

---

## 二、好在哪里（可学）

1. **float→float 直接 `CAST_TRUNC` 一步取整**（Tangefly trunc.cpp L23 / XJTU L84）：硬件若支持 f32→f32 的 TRUNC 模式，比"经 int32 中转"少一次 Cast 和一块 buffer；其余 6 家都默认要过整数，说明这一步值得先试直转再退。
2. **int64 中转防溢出**（grip_lab L82-84 / 逻格创新 L125/L280）：f32→int32 TRUNC 在 |x|>2^31 时溢出（int32 溢出结果未定义/饱和），用 int64 中转一劳永逸；代价是 buffer 翻倍，按数据范围选。
3. **`SetDeqScale(1.0)` 做 int32→half**（grip_lab L89-90）：Dequant scale 恰好是"乘 1 的定点到浮点转换"，被挪用为 int→half 的 Cast 通道——全族孤本，遇到 int32→fp16 直转受限时可救急。
4. **整数域直通三写法**：Tangefly `TQueBind` 模板特化整类（trunc.cpp L63-96）、逻格 DC 类 DeQue 规范直通（L49）、昇腾算子开发 `Sync(MTE2,MTE3)+DataCopySafe`（trunc_.cpp L80-93）——整数 trunc 就是纯搬运，一道 Vector 指令都不该发。
5. **输出/输入缓冲原地 reinterpret 当临时**（载流子 L96-97、昇腾 trunc_f32.cpp L59-67、trunc_.cpp L98/116/137）：`yLocal.ReinterpretCast<int32_t>()` 把结果缓冲直接当中转，省一块 TBuf；f32 专线甚至只开一块 inQueue。
6. **手写 exp/log1p 的完整范式**（LPC6033 L28-99）：范围缩减（k=round(x/ln2)）+ 霍纳泰勒 + 指数位直写 2^k（`(k<<23)+0x3F800000`）+ 下溢边界早退（x<-87.3 返 0）；log1p 用 atanh 恒等式 `f/(2+f)` 提精度。给"device 侧没有超越函数库"的场景提供全套模板。
7. **向量化无分支分段函数**（iamzz Log1p L97-116）：`Sign(|x|-1e-5)*0.5+0.5` 当 0/1 选择器，`s*log(1+x)-(s-1)*(x-x²/2)` 一条表达式合成两个分支——向量机写分段函数的标准姿势，不用 Compare+Select 三连。
8. **官方 `CumSum` API 求前缀和**（ikuyo L745-747 / 拿了橘子跑 #if 0 L550-552）：`CumSum<float, CumSumConfig{true,false,false}>` + `CumSumInfo{1, alignLen}` 一步出向量化前缀和，比手写标量累加高一个量级；ikuyo KEY 2 用它构建了全族最快的 fp32 路径。
9. **跨块状态用 log 域传递**（ikuyo L754-756）：块间传 `exp(cum_prev - block_max)` 一个标量，块内 `CumSum + Adds` 并行——把"串行依赖"压缩成每块一次标量乘加。
10. **Kahan 补偿进向量化前缀和**（镇魂曲 L202-206）：`y=temp-tempc; x=presum+y; tempc=(x-presum)-y; presum=x` 四条向量指令消长链舍入漂移——概率域存储 presum 时长链精度问题（iamzz 被迫加 500000 步分桶，L75-79）被釜底抽薪。
11. **双策略分核**（镇魂曲 L91-159）：批维多就并行批维，interval 块多就并行 interval 块——对任意 shape 自适应，比 iamzz 固定并行批维（L41-49）和 ikuyo 固定一批一核（host L54/57）鲁棒。
12. **fdlibm 成熟库移植**（拿了橘子跑 mymath.h）：freebsd libm 的 mylog1pf/myexpf 位操作分级实现直接搬进 device 代码，精度和边界处理（±inf/NaN/underflow）都是库级保证——比自己推泰勒系数稳。
13. **一次 DMA 搬多个 dim 步**（iamzz L423 `copyParams{length, interval*sizeof(T)}`）：把"每步一次 CopyIn"合并成"length 步一次 CopyIn"，减少 MTE 往返；配合逐 k 循环计算，DMA 与计算时间片错开。
14. **溢出显式注入 inf/NaN**（镇魂曲 L250-262）：fp32 结果超 half 范围时不靠 Cast 静默饱和，而是三段 Compare+Select 显式写入 ±inf/NaN——与 IEEE 语义对齐，比"悄悄变 65504"正确。
15. **UB 别名复用**（grip_lab L95-96 同一 b_tmp1 取 int32/float 双视图）：省一块 tile 大小的 TBuf；风险在原地覆盖顺序，读它时要注意 Cast 的 in-place 语义。

---

## 三、不容易想到的（需要注意）

1. **trunc 的负数语义全靠 `CAST_TRUNC` 而不是自己写 floor**：trunc 是朝零取整，`-2.7 → -2`；如果有人用 `Floor` 或手写 `(int)` 之外的组合去实现，负数全错。本族 8 家全部正确使用了 `RoundMode::CAST_TRUNC`，但"以为 trunc=floor"是读代码时最容易自我误导的点（NPU124 L23-43 注释废案里甚至有人用 `int(x)` 标量实现，靠 C 的 int 转换恰好也是朝零才没翻车）。
2. **整数域是恒等映射，最优解是零计算**：uint8/int8/int16/int32 的 trunc 就是 copy。八家里有直接 DataCopy 直通（Tangefly/逻格/载流子/昇腾），也有绕 fp16 三次 Cast 的（TITR L72-75、XJTU L73-74、载流子 L84-91 的 uint8）——绕路不是错但纯属浪费，读的时候别被"升 fp16 再降回"误导成必须这么做。
3. **`ts!=1 才 Process` 的分支跳转结构**（NPU124 L181-184）：整数分支把工作塞进 Init、用 tiling flag 让 Process 直接返回——把"无计算"表达成"跳过流水线"，而不是空 Compute。结构非常规但省了整数分支的整套队列开销（代价是标量循环，见反面）。
4. **device 上没有标量超越函数**（拿了橘子跑 L138 注释 "cannot cal host api(log1p) from device"）：标量 `log1p/exp` 只有三条路——SetValue 1 元素借向量单元算（ikuyo calcExp L178-189）、纯标量软件近似（LPC6033 exp_approx）、移植 fdlibm（拿了橘子跑 mylog1pf）。写在线性依赖的 lce 时这是绕不开的坑。
5. **fp16 经 int16 中转有 32767 上限**（TITR L57-58）：half 最大 65504 > int16 最大 32767，输入 40000.0 这类值 trunc 结果会溢出回绕；int32 中转（NPU124/逻格 half）才是安全的，int64（grip_lab）连 2^31 都免疫。中转位宽要按 dtype 的动态范围选，不是随便拿个 int 就行。
6. **跨块 lce 状态只需一个标量**：`exp(cum_prev - new_block_max)`（ikuyo L754）或 `runningMax 向量`（iamzz L370）——不需要把历史数据带回重算。数学依据：`log(sum(e^cum_prev, Σe^(x-max))) = log(e^(cum_prev-max) + Σe^(x-max)) + max`。
7. **`CumSumConfig{true,false,false}` 的首参含义**（ikuyo L745）：首参 true = 输出含 exclusive 与 inclusive 两种排布（对应 src0/src1 两个输出 tensor），第三个 false 关 mte 同步——参数组合不试就猜不出来，ikuyo/拿了橘子跑两处的用法是最省事的抄写样板。
8. **Kahan 补偿与 max-shift 可以叠加**（镇魂曲）：先 max-shift 把数压进 [1,2] 再概率域 Kahan，比 iamzz 纯 max-shift（L382-406）多扛 5 个数量级的链长——两者不互斥，防溢出靠 shift、防漂移靠 Kahan。
9. **长链分桶是 Kahan 的替代品**（iamzz L373-377）：每 100 步把累积量归并进 base、temp1 清零重记——不需要改累加公式，只是"定期结转"；链长已知时比 Kahan 更好推 tiling。
10. **Sign 选择器替代 if 分支**（iamzz L100-106）：向量指令没有控制流，分段函数要么 Compare+Select 三连，要么 `s=Sign(...)*0.5+0.5` 乘进表达式——后者指令数更少且无掩码 buffer。
11. **`GetWithOffset` 手工分区 vs 多块 TBuf**（LPC6033 L195-196）：一块大 calc_buf 用字节偏移切多个逻辑张量，配合 `base=64` 对齐偏移（L182）——比 InitBuffer N 块灵活，但块大小/偏移全靠手算，出错无保护（对照镇魂曲 tmpBuffer5 事故）。
12. **dim==0 与 dim 为负的处理**：dim<0 要加维度数（iamzz L30-31 / 镇魂曲 L20-22）；dim==0 时 dim 前积=1、批维没了，拿了橘子跑强制单核（host L116-121）因为 batch 维均分公式会退化——负 dim 和 dim==0 是两个独立的边界。
13. **溢出注入的三段式**（镇魂曲 L250-262）：`+inf` 用 `<=65504` 的补集、`-inf` 用 `>=-65504` 的补集、NaN 用 `x==x` 的补集（NaN≠NaN）——三段都要，漏一段就有漏网值；这比"加一个大数再 Cast"的土办法语义干净。
14. **log 域哨兵用 -1e30 而不是 -inf**：ikuyo（-1e38）/LPC6033（-1e30）/拿了橘子跑（MIN_FLOAT）都用"很大的负数"而非 -FLT_MAX 或 -inf——因为初始 `-inf` 会让 `min-max = nan`（-inf - -inf），而 -1e30 减任何有限数仍是有限负数，exp 后干净归零。哨兵值要与判定阈值（如 `min==-1e30f` 特判，LPC6033 L151）配套。

---

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（反面实录）

| # | 位置 | 问题 |
|---|---|---|
| 1 | XJTU-MIV trunc.cpp L5 | 类名 `KernelGelu` 复制残留——模板复制后连类名都不改，grep 类名排查问题时会被带偏 |
| 2 | 载流子 trunc.cpp L125-134 | int32/int16 直通的 CopyOut 用 `AllocTensor`+再 `EnQue` 而不是 `DeQue`——CopyIn 侧 tensor 永不释放、写出的是新分配未初始化 buffer；对照逻格 DC 类 L49 的规范 DeQue 写法，属违背队列契约的侥幸代码 |
| 3 | NPU124 trunc.cpp L44-64 | 整数域在 Init 里逐元素 `GetValue/SetValue` 标量拷贝整个 tensor——单核标量循环比 DataCopy 直通慢一个量级以上；且 host `SetBlockDim(N)`（op_host L90）而 kernel 无任何 GetBlockIdx 切分，N>1 时全核重复算全量 |
| 4 | TITR trunc.cpp L57-58 | half 经 **int16** 中转 TRUNC——half 范围 ±65504 超 int16 ±32767，大值溢出回绕；同族 NPU124 用 int32、grip_lab 用 int64，位宽抄错即埋雷 |
| 5 | 镇魂曲 L235 | `tmpBuffer5.Get<uint8_t>()` 但 `tmpBuffer5` 从未 `InitBuffer`（L69-79 只初始化 1-4）——野指针写 Select 掩码，未定义行为；大 tile 或多 dtype 下随时崩 |
| 6 | iamzz L27 / L227-243 | `this->size = size;` 成员自赋值（参数表根本没有 size）；L227 `for m<200000000` 双层死循环被 `&&false` 恒假条件包着——死代码与自赋值同文件共存，说明实验代码入库前没清理 |
| 7 | ikuyo L287/L616 | `fast_exp` 留"现在这个方法有问题，不知道为什么"的翻车自注且函数体为空——空函数若被误调用直接返回垃圾值；作者自己也没定位到根因，读者更无从借鉴 |
| 8 | ikuyo L434-486 | KEY 1（fp16/bf16 末维）向量化版整段注释、生效版退回标量逐元素——性能损失巨大且**回退原因未记录**，后人接手只能猜（对比 KEY 2 fp32 生效向量化版，差异只在精度处理，可推断是 fp16 CumSum 精度不足） |
| 9 | 拿了橘子跑 L429-652 | `#if 0` 掉的 KEY 1 旧版是"全局 max + CumSum 向量化"方案——两遍扫描 IO 翻倍被弃用，但 `myexpf` 移植（mymath.h L158-232）也一并闲置；200 行库函数白搬 |
| 10 | 昇腾算子开发 trunc.cpp L17-18 / L27 | 把 `.cpp` 当头文件 include；`is_former` 算完不用——组织混乱，且 kernel 内无 GetBlockIdx，多核分工全靠 host 传参自洽，改 host 分核策略时 kernel 不会自适应 |
| 11 | 镇魂曲 L218 vs L298 | CopyIn 32B 上取整多读（DataCopy 非 Pad）、CopyOut DataCopyPad 精确写——入出不对称，多读部分进了计算缓冲的尾部；若 isFirst/对齐处理没兜住尾块，脏数据进前缀和 |
| 12 | grip_lab L95-96 | int32x 与 floatx 取**同一块** buffer 的不同类型视图，`Cast(int32x→floatx)` 原地覆盖——in-place Cast 跨类型视图是否保证逐元素安全未验证，换 CANN 版本可能翻车 |
| 13 | 逻格 host L74 / 拿了橘子跑 host L24/L97-113 / LPC6033 host L34 | `std::cout`/`printf` 调试打印残留进 host/kernel——竞赛环境每次 tiling 都打印，拖慢且刷屏 |

### 4.2 读者容易踩的坑（读代码/移植时）

1. **别把 trunc 当 floor**：`CAST_TRUNC`（朝零）≠`CAST_FLOOR`（朝 -inf）。负小数用例是 trunc 的必测项，任何想"自己用 Floor/Muls 拼"的念头都先输一半。
2. **`min == -1e30f` 哨兵特判（LPC6033 L151）不是防御性冗余**：它是"链头首个元素"的快路——没有它，`exp(-1e30 - x)` 下溢为 0、`log1p(0)=0` 结果也对，但每步白算 exp/log；删掉它功能不变、性能变差。哨兵值与特判阈值必须配套，改一个漏一个就出 NaN。
3. **int→float 的回程 Cast 用 RINT/TRUNC/NONE 结果都一样**（整数到浮点没有舍入问题，只要值可表示）——但 float→int 的去程**必须** TRUNC，抄代码时两段 Cast 的 RoundMode 别看成同一个。多家回程混用 RINT/NONE/TRUNC（NPU124 L112-113 NONE、grip_lab L84 RINT、TITR L58 TRUNC）就是证据。
4. **`EnQue` 后立即 `DeQue` 不是流水线**（ikuyo L108-109 等）：BUFFER_NUM=1 + 同步取用等于串行，队列结构只是骨架；别把这种写法当"双缓冲样板"抄。
5. **CumSum 的输出张量有两个**（src0=含首项排布/src1=另一排布）：ikuyo L747 用 `calcLocal1` 收结果、`calcLocal3` 收第二输出——抄的时候两个都要给 buffer，只给一个必崩。
6. **`Duplicate(presum, 1.0)` 初始 1.0 是概率域不是 log 域**（镇魂曲 L174）：presum 存的是 Σexp(·) 本身，输出时才 `Ln(presum)+premax`（L210-211）；与 LPC6033/ikuyo 的"全程 log 域"不同，混着看公式会以为 presum 是 lse。
7. **fp16 末维走标量不是偷懒是取舍**（ikuyo KEY 1）：fp16/bf16 的 CumSum 精度不足以过用例，作者回退标量；移植时先跑精度用例再决定走哪条，别默认"向量化总是对的"。
8. **DataCopyPad 的 stride 搬运元素落位按 32B 对齐排布**（ikuyo KEY 0 `idx=i*num32`，L134）：`copyParams{count, 1*sizeof(T), (after-1)*sizeof(T)}` 搬进来的元素不是连续排的，每元素占 32B 槽位——读 UB 时必须 `idx=i*(32/sizeof(T))`，按连续读会读成隔行乱序。
9. **批维均分公式**（镇魂曲 L101 / iamzz L43-48）：`start = per*id + min(id, rem)`、`len = per + (id<rem)`——余数给前 rem 个核；两份代码公式形式不同但等价，抄混会漏块或重叠。
10. **`UseCyclesBase/largeCycles` 的阈值与 tiling 相关**（iamzz L75-79）：500000 步分桶的前提是 temp1/base 各占一块 tile buffer；如果 interval 更大导致 tile 变小，阈值要跟着改，不能照抄数字。
11. **`SetDeqScale` 是全局状态**（grip_lab L90）：它影响后续 int→half Cast 的行为，设置一次后如果同核还有别的 int→half 转换路径会被殃及——用完记得它的作用域不是这条语句。
12. **lce 的 dim 属性是"带符号 + 任意维"**：dim=-1 要归一化（iamzz L30-31），dim==0 没有批维可并行（拿了橘子跑强制单核 host L116-121），dim 为中间维时行宽是 dim 后积——三种情形的并行策略完全不同，不能一套 tiling 打天下。
13. **对照 reading 时注意 half max=65504 这个数**：镇魂曲用它做溢出注入阈值（L250），TITR 的 int16 中转问题本质也是它——同一常数既是正确性工具也是错误来源。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 trunc 族实现路线对比

| 队伍 | f32 取整 | half 中转 | bf16 中转 | 整数域 | 多核 | 特色/反面 |
|---|---|---|---|---|---|---|
| NPU124 | int32 中转 (L118) | int32 (L111) | int32 链 (L136) | Init 标量循环 (L44) | 假多核 | ts 跳 Process 结构；标量拷贝反面 |
| TITR | int32 (L67) | **int16 (L57)** | int32 (L62) | 绕 fp16 (L72) | 单核模板 | int16 上限隐患；Map 死代码 |
| Tangefly | **f32 直转 (L23)** | 升 f32+TRUNC (L26) | 升 f32+TRUNC | TQueBind 直通 (L63) | 单核 | 模板特化直通类最干净 |
| XJTU-MIV | f32 直转 (L84) | int32 (L78) | int32 (L92) | 绕 fp16 (L73) | 单核 | 类名 KernelGelu 反面 |
| grip_lab | **int64 (L82)** | int32+SetDeqScale (L86) | int32+别名复用 (L94) | Local DataCopy (L66) | **真多核 (L17)** | 尾块 32B 对齐写 (L54) |
| 昇腾算子开发 | 原地 reinterpret (f32) | int16 (L120) | int32 (L140) | DataCopySafe 直通 (L80) | host 参数制 | Muls×1 补写；include cpp 反面 |
| 载流子 | 原地 reinterpret (L96) | f32 原地 (L104) | 四步原地 (L114) | XbindQ 直通(违约写法 L125) | 单核 | CopyOut AllocTensor 违约 |
| 逻格创新 | **int64 (L280)** | int32 (L202) | int64 (L125) | DC 类规范直通 (L49) | 单核 | 四类+Key 分派最规范；cout 残留 |

- 独立收敛点 1：**half/bf16 必须过整数中转**（8 家一致），只有 f32 有"直转 vs 中转"两派（2 家直转 / 6 家中转）。
- 独立收敛点 2：**int32 是默认中转位宽**（6 家），int64 只有 grip_lab/逻格（防溢出自觉），int16 只有 TITR/昇腾（省 buffer 但埋雷）——中转位宽 = 动态范围意识的直接体检表。
- 独立收敛点 3：整数域 4 家直通、2 家绕 fp16、1 家标量、1 家 DataCopy 直通——"直通"共识明确，绕路与标量都是反面。

### 5.2 logcumsumexp 族数值路线对比

| 队伍 | 数值路线 | 块间状态 | 非连续 dim | 分核策略 | 超越函数 | 特色/反面 |
|---|---|---|---|---|---|---|
| LPC6033 | 连续=标量 log 域 online (L137) / 非连续=向量化五连 (L325) | running_lse 标量 -1e30 | 每步整向量搬 (L314) | batch 步进分核 (L131) | 手写 exp/log1p 泰勒+位操作 | VectorizedPrefixSum 死代码 |
| iamzz | 概率域 online+runningMax 向量 (L382) | presum 向量 + runningMax 向量 | 一次 DMA 多步 (L423) | 批维均分 (L41) | 向量化 Sign Log1p (L97) | largeCycles 500000/100 分桶 (L75)；死代码自赋值 |
| ikuyo | KEY2=块内 ReduceMax+CumSum+Log (L728) | exp(cum-max) 标量 (L754) | DataCopyPad stride (L97) | 一批一核 (host L54) | 自写 exp/log1p+借向量算标量 (L178) | KEY1 退回标量未记原因；fast_exp 翻车自注 |
| 拿了橘子跑 | KEY0=行向量 online 五连 (L131) / KEY1=标量 (L332) | v_acc 向量/标量 | 行宽 2048 切块 (host L115) | 批均分+dim0 单核 (host L116) | fdlibm 移植 mylog1pf 生效/myexpf 闲置 | #if 0 旧版两遍扫描；平台限制注释 |
| 镇魂曲 | 概率域+runningMax+**Kahan** (L202) | presum+premax+tempc 三向量 | interval 行宽切块 (L49) | **双策略选大维** (L91) | 官方 Exp/Ln+溢出注入 (L250) | tmpBuffer5 未分配雷 (L235) |

- 独立收敛点 1：**max-shift 是全族共识**（5/5），分歧在"shift 存 log 域还是概率域"——log 域（LPC6033/ikuyo/拿了橘子跑）每步 exp+log+log1p，概率域（iamzz/镇魂曲）每步一次 Exp 修正，后者指令更少。
- 独立收敛点 2：**fp32 有向量化快路、fp16/bf16 常退标量**（ikuyo KEY1 注释版/生效版、拿了橘子跑 KEY1 标量、iamzz half 走同路径）——半精度的前缀和精度是全族共同难点，镇魂曲用 Kahan（概率域）与 iamzz 用分桶（长链）是仅有的两个正面解。
- 独立收敛点 3：非连续 dim 的两条硬件路——**DataCopyPad strided**（ikuyo 一次搬一条 dim 链）vs **整行进 UB 沿 dim 步进**（iamzz/拿了橘子跑/镇魂曲）——后者是主流（4/5），因为行内可全向量并行。
- 各家翻车汇总：ikuyo 空函数+未记原因的回退；iamzz 自赋值+类型隐患自注；镇魂曲未分配 buffer；拿了橘子跑 200 行闲置移植；LPC6033 标量路径+死代码——五个队的"实验残骸/未清理"高度相似，说明挑战性能题的开发模式就是反复试错，入库前缺一轮清理是通病。

### 5.3 与我方可迁移清单

1. **trunc 一分钟模板**（Tangefly 骨架）：float `Cast(f32→f32, CAST_TRUNC)` 直转（L23）→ 不行退 int32 中转 → 整数域 `TQueBind` 直通（L63-96）→ bf16/f16 升 f32 内 TRUNC 再 RINT 降回（L26-28）。数据范围大时中转换 int64（grip_lab L82）。
2. **`SetDeqScale(1.0)` int→half 技巧**（grip_lab L89-90）：遇到 int32→fp16 Cast 受限的平台版本直接抄。
3. **官方 CumSum 前缀和样板**（ikuyo L744-747）：`CumSumConfig{true,false,false}` + `CumSumInfo{1, alignLen}` 三行搞定向量化前缀和——不只 lce，所有"沿轴累加"类算子（cumsum/cumprod/前缀最大）通用。
4. **跨块状态标量化**（ikuyo L754-756）：分块前缀和的块间依赖压成 `exp(cum_prev - block_max)` 一个标量乘加——任何"块内并行+块间串行"的分治结构可复用。
5. **Kahan 四连**（镇魂曲 L202-206）：`y=t-c; x=s+y; c=(x-s)-y; s=x` 四条向量指令，概率域长链累加标配；做 cumsum/cumprod 长序列时直接套。
6. **双策略分核**（镇魂曲 L91-159）：`if (批数 >= 块数) 并行批 else 并行块`——任意 shape 自适应分核的通用决策器，比固定绑定批维鲁棒。
7. **向量化 Sign 分段函数**（iamzz L97-116）：`s=Sign(|x|-τ)*0.5+0.5` 合成分段表达式——所有"小值泰勒/大值精确式"的分段超越函数都适用。
8. **手写 exp/log1p 全套**（LPC6033 L28-99）：范围缩减+霍纳+指数位直写+下溢早退，device 无库时的标准件；需要库级精度就换 fdlibm 移植（拿了橘子跑 mymath.h）。
9. **溢出注入三段式**（镇魂曲 L250-262）：fp32→half/bf16 结果显式 ±inf/NaN 注入——所有"fp32 中间计算+半精度输出"的算子（softplus/logsigmoid 类）都可复用。
10. **反面清单（抄写禁忌）**：整数域不写标量循环（NPU124 L44）；中转位宽不低于输出 dtype 动态范围（TITR int16 反例）；CopyOut 必须 DeQue（载流子反例）；新类先改类名（XJTU 反例）；入库前清死代码/调试打印（iamzz/逻格/拿了橘子跑反例）；自定义 buffer 必须配对 InitBuffer（镇魂曲 tmpBuffer5 反例）。
