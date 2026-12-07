# 59 · gcd 族 10 份 + gatherv3 族 10 份逐行对照注释

> 范围：2024冠军赛 gcd 10 队（约 4,169 行）+ S5 基础性能 gatherv3 8 队 + gatherv3_zip 2 份（合计约 5,794 行）。所有行号为归一 CRLF 后的本地行号。md5 聚类（tr -d '\r' 后）：**gcd 10 份文件级全独立，无同源副本；gatherv3 中旺仔小Mantle 三份完全同源（见同源对照表），其余 8 份独立**。实测数字只搜到 LPC9033/README.md 与旺仔版内嵌 bug 注释两处，均已抄录。

---

## 一、实现方式（每份一小节，带行号）

### 1.1 gcd 族（10 份独立）

#### G1 · 0xCCCCCCCC（kernel 129 行 + host 120 行 + tiling.h 15 行）
- gcd.cpp:4 `constexpr uint64_t pre[65]` 约数位掩码表——**50 号 lcm 族 HustAga 同款表原样出现在 gcd 族**（pre[n] 第 d-1 位=1 ⟺ d|n）。
- `BruteForce` 类 :6-63：5 维硬编码广播循环（:26-30 四重 for + :33-37 逐维 `idx1 = idx1*n1[j] + indices[j]%n1[j]`），标量欧几里得 :46-51（`while(b){A=b;B=a%b;…}`），abs 前置 :40-45。host gcd.cpp:51-65：任一维不同或 size≤cores*alignment → status=0 且 `SetBlockDim(1)` 单核跑 BruteForce。
- `GCDKernalFast` 类 :64-117：**Stein 二进制 + 查表短路混合**：
  - :94 `shift = ScalarGetSFFValue<1>(a|b)`——`ScalarGetSFFValue` 即 ctz（从 LSB 找第一个 1），a|b 的 ctz = 公共 2 幂因子；
  - :95 `a >>= ctz(a)`；:97 循环内 `b >>= ctz(b)`；
  - :98-101 `if(a<=64 && b<=64){ a = 64 - ScalarCountLeadingZero(pre[a] & pre[b]); break; }`——小数值 O(1) 查表 gcd（一次 AND + 一次 CLZ），跳出减法循环；
  - :102-105 否则 `if(a>b) a^=b^=a^=b; b-=a` 异或三连交换 + Stein 减法；
  - :107 `yGm.SetValue(i, a << shift)` 还原公共 2 幂。
- 0 值语义显式分支 :87-92（a==0→写 b；b==0→写 a）。
- :110-111 `DataCacheCleanAndInvalid` 两行被注释——调试残留。
- host gcd.cpp:24 `alignment = 64/sizeofdatatype`（dtype 感知对齐）；:60-62 length 向上取整到 alignment；:63-69 status==0 单核否则多核。

#### G2 · EZ9999（kernel 533 行）
- :5-202 自由函数 `kernel<T>` **整段死代码**——入口 :517-531 只实例化 `Kernel<T>` 类。
- `BroadcastingSemantics<DERIVED,DIM>` CRTP 基类 :205-315：
  - `broadcastWithIndex` :209-217（逐维 indices 数组）与 `broadcastWithOffset` :219-236（pytorch 式 stride，:229-234 逐维算三组 stride）两条路，:439-440 注释掉了 Index 版只用 Offset 版；
  - `SPLIT_DIM` 模板参数编译期选切分维：:247-255（Index 版）/:276-284（Offset 版）`if constexpr (SPLIT_DIM==CUR_DIM)` 时按 `GetBlockIdx()*former_len` 切循环区间，尾核 `loop_end=loop_start+tail_len`；:440 实例化 `broadcastWithOffset<0>`（第 0 维切分）；
  - :302-313 **union 三连**：a/b/result 各一个 union {indices[DIM]; stride[DIM]}——同一块内存按模式当索引数组或步长数组用，省 3×5 int。
- `Kernel<T>` :318-513：:360-428 两个 switch 把 X1_N…X1_N5 平铺成右对齐 5 维 shape；:430-432 y_shape 逐维取 max；broadcastingOp(offset 版) :484-503 为核心：欧几里得 :490-496 `while((T)(x%y)!=0){z=x%y;x=y;y=z;}`（**每轮计算两次取模**）；无 abs，写出时 :498 `outLocal(0)= z<0 ? -z : z`。
- **gcd(0,0) 除零 UB**：:491 `z=y`（=0）后 :492 `x%y` 即 x%0——该份代码对双零输入直接未定义（其余队用 `while(b!=0)` 结构天然规避）。
- 写出手法孤例：:348-349 32B `TBuf` 单元素 outLocal，:477-480 `TQueSync<PIPE_S,PIPE_MTE3>` Set/Wait 手工流水线同步后 `DataCopyPad(yGm[y_offset], outLocal, {1,sizeof(T),0,0})`——不走队列的标量→MTE3 同步模板。
- 入口 :520-531 按 tiling_data.DTYPE 16/32/64 实例化 int16/int32/int64。

#### G3 · HUST_VectorDB1（kernel 208 行）
- 三个模板类对应 tiling key 1/2：`BruteForce_1` 连续同形 :5-58；`BruteForce_2` 简单广播 `%broadcastNum` :60-115 **被弃用**（:200-204 注释掉，改走 _3）；`BruteForce_3` 通用广播 :117-187。
- 广播分解 :140-146：`idx[j] = (i % (sz*x1Arr[x1dimCnt-j-1]))/sz` 反序逐维拆坐标；:150-156 x2 侧跳过 `x2Arr[...]==1` 的维度累加 offset。
- gcd :44-53/:101-110/:172-181 三份相同的欧几里得（abs 由调用方 :31-34 做，gcd 内 `while(b!=0)` 天然满足 gcd(0,n)=n）。
- **写出路径极重**：每元素 `Qout.AllocTensor` → SetValue → EnQue → DeQue → `DataCopyPad{1,sizeof(T)}` → Free（:35-41，三处复制）——每元素一次完整队列往返，是全族最重的写出开销。
- :192 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 显式声明纯 AIV。

#### G4 · LPC9033（kernel 326 行 + README）
- 全族唯一**向量化主路径**实现（README:7-11 自述"向量化减法，每次处理 4096 个元素"）：
  - 向量 abs 位技巧：:128-133（int16 版）/:180-185（int32 版）`Not(n_a,a); Adds(n_a,n_a,1); Max(a,a,n_a)`——~a+1=−a，再与原值取 Max 得 |a|，零标量分支；
  - REP=50 固定轮减法循环 :135-142/:187-194：`Min(n_a,a,b); Max(n_b,a,b); Sub(n_b,n_b,n_a); CompareScalar(mask, b_h, 0, EQ); Select(a_h,mask,a_h,n_a_h); Select(b_h,mask,b_h,n_b_h)`——b==0 的 lane 用 Select 冻结不更新；
  - **float 位型穿透比较**：int32 张量 ReinterpretCast<float> 后 :191 `CompareScalar(mask,b_h,(float)0.0f,EQ)`；:201-205 `int32_t tmp=1; float* tmp_h=(float*)&tmp;` ——int 1 的位型 0x00000001 是 float 最小 denormal，denormal 相等 ⟺ 位型逐位相等，借此做**整数按位相等比较**；
  - 收尾 :151-153/:203-205：mask=(b!=1)，b==1 的 lane 置 a=1 b=0（gcd=1 特判），其余 lane 冻结 a、b 清零；
  - **补漏**：:157-167/:209-219 `CompareScalar(b==0)` 得逐 lane 完成位图（uint8 每 8 lane 一字节），`bit==0 continue`，未完成的 lane 逐个标量 `gcd_2`（:22-30 欧几里得）兜底。README:24："使用标量 GCD 计算辗转相减法在 50 次计算后仍未得到结果的数据，这里需要通过统计分析确定最佳的次数"——**REP=50 是实测调出来的**。
  - README:32-34 自述后续方向："可以用 Stein's Algorithm 替代……但条件判断会变多，向量实现更为复杂"。
- 分派 :301-307：sizeX1==sizeX2 走 `ProcessFast`（:241-249 网格跨步 `i += TILE_SIZE*GetBlockNum()` 多核），否则 `ProcessSlow`（:251-299 单核 :254 `if(GetBlockIdx()!=0) return;` 五维广播 :270-298，M[i]=1 维跳变址 :283-287）。
- :64-66 `SetGlobalBuffer(..., sizeX1*sizeof(T))` 把字节数当元素数传（多分配，良性越界授权）。
- gcd_1 :7-20 带 abs+0 特判兜底；gcd_2 :22-30 纯循环。

#### G5 · NPU-IIL-繁星（kernel 438 行）
- `KernelGcdScalarOutTensor`（key 0）:6-204：**手写 15 次展开的欧几里得** :70-132——`while(b!=0)` 内连抄 15 组 `{tmp=a;a=b;b=tmp%b;if(b==0)break;}`，靠展开降低循环开销（本可 rep 迭代或直接 while）。
- **abs 后置**：循环里不做 abs（:70 `tmp` 直接参与负数取模——C++ 余数符号随被除数，幅值单调递减仍收敛），循环结束 :134-140 按 dtype 用 `(x^mask)-mask` 分支自由 abs（:57-68 三个 abs_int16/32/64 位技巧）。
- **免 CopyIn 直读 GM**：Compute :150-158 直接 `x1Gm.GetValue(offset+i)`（x1/x2 不进 UB），只有输出走 `TQueBind<TPosition::VECIN, TPosition::VECOUT, BUFFER_NUM>` :197——入队即出队复用同一队列。
- 8 路展开 SetValue :150-159/:161-170/:172-181（int32/int16/int64 三份复制）。
- `KernelGcdBroadCast` :205-401：mode 位标志分三态 CopyIn :284-307——mode==3 双广播全标量收集（:290-293）；mode&0x01 x1 连续 DataCopy + x2 标量收集；mode&0x10 反过来（:299-303 x2 走 x1Gm 的 DataCopy、x1 从 x2Gm 收集——变量名互换，读起来易错）。getIndexX1/X2 :262-283 定长 5 维 `index%outShape[i]` 分解。
- 入口 :405-438 `if constexpr (TILING_KEY_IS(...))` 四分支（0/11/10/1→mode 0x0011/0x0010/0x0001）。

#### G6 · Nobi小兔（kernel 146 行）
- 标量欧几里得 :76-86，abs 内联 :78-79，`while(b>0)` 天然处理 gcd(0,n)=n。
- 广播 `getIndex` :88-102：x1 线性号从低位向高位 `idx%arrA[i]` 拆维，`arrB[i]!=1` 才累加 `idx%arrA[i])*base, base*=arrB[i]`，`idx==0` 提前 break。
- :64 `x2Gm.GetValue(...)` **x2 不搬 UB 直读 GM**；x1 走 DataCopyPad 进 UB（:106-110）。
- 大小核 :33-39（idx<bigCoreNum 用大块）；:40 `perLoopTaskNum = 80*1024/2/sizeof(DTYPE)` ——**UB 80KB 的一半**做单轮上限（两块 32B 对齐 buffer :50-51 各半）。

#### G7 · ikuyo（kernel 295 行）
- `GcdBrute`（key 0 广播暴力）:9-121：**无核间分片**（Init :30-50 不用 GetBlockIdx，每核全量重复算）；odometer 多维坐标递增 :98-107；广播 `indices[i]%dim1[i]` 逐维取模折算 x1/x2 索引 :63-76；GM 直读直写 :79-84。
- `Gcd`（key 1）:123-280：**每核处理最后一维**：`calcLength = dim[dimNum-1]`、`offset1 = blockIdx*calcLength` :164-165，高位坐标由 blockIdx 拆出 :167-172，x2 侧 offset2 折算 :180-186。DataCopyPad 搬 x1/x2 行进 UB 后标量循环 :242-249。
- **潜在广播缺陷**：active 版 :243-244 直接 `x2Local(i)` 循环到 calcLength，若 `dim2[dimNum-1]==1` 则 x2 只搬了 1 个元素（:191 `SetGlobalBuffer(..., dim2[dimNum-1])`），越界读 UB 垃圾——而 :208 注释掉的旧版有 `int x2 = dim2[dimNum-1]==1 ? x2Gm(0) : x2Gm(i)` 特判，重构时把特判删了；:223-229 还留下未使用的 copyParams2（1 元素版）。属"改注释版删出 bug"的活标本（是否实际翻车取决于 host 是否只在末维同形时发 key 1）。
- 标量欧几里得 :112-120/:271-279（abs 调用方做 :81-82/:245-246）。

#### G8 · nanan（kernel 312 行 + host 306 行）
- `KernelGcd`（key 1）:6-119：大小核分片（host :151-158 smallBlockLength 按 elementsPerBlock=32B 对齐切）；标量欧几里得 :79-90。
- **`this->times` 从未初始化**：:20-22 三处 `smallBlockLength * this->times`（SetGlobalBuffer 尺寸），times 声明于 :118 但 kernel 与 host（全 306 行无 set_times）都没赋值——用 UB 垃圾值当 GM 边界，侥幸不受影响（SetGlobalBuffer 的 size 只用于越界校验，且标量 GetValue 不校验），属未爆雷的地雷。
- `KernelGcd_Broadcast`（key 2）:121-286：假定最后一维整行进 UB（:158 注释"假定最后一维的数据可以完全搬入ub"）；host :205-216 广播时 `SetTilingKey(2)` + **`SetBlockDim(1)` 单核**；`InitializeDnArrays`/`CalculateStart` :236-255 用 reduce1/reduce2 掩码（host :60-85 生成：输入维≠输出维记 1）折算每个 j 的 start1/start2。
- :155-156 `lastDimLengthAlign = (lastDim + 32/sizeof -1)/... *...` 32B 对齐过搬，CopyOut :180 也写对齐长度（**多写对齐尾巴**——输出相邻行若非本行管辖会覆盖？实际按行顺序写，覆盖的是自己的下一个 j 行起点，随后被正确值重写，侥幸）。
- host :161 `maxTileCalcBlock = ub_size/(CALC_ALIGN_NUM*ubfactor)/BUFFER_NUM`，ubfactor=3（in1+in2+out）。

#### G9 · 汪汪立大功（kernel 186 行 + host 164 行）
- `KernelGcdSimple` :8-177：strides 三组 :57-64（shapes 最高 10 维 :175）；广播 x2Offset :75-78 `index = x1Offset/strides[2][k]%shapes[2][k]; x2Offset += (index%shapes[1][k])*strides[1][k]`。
- **x1 不做 CopyIn**：:79 `x1Gm(x1Offset)` GM 直读；:109-120 的 `CopyIn` 函数写了从未被调用（x1Que 声明 :169 也从未 AllocTensor）——死代码。
- gcd 显式 0 特判 :142-148（x1==0→x1=x2 提前返回；x2==0→原样返回），abs helper :156-163。
- **尾块无守卫**：:90-106 主 tile 循环外固定再跑一遍 tailTileLen 的 AllocTensor/CopyOut——若 tailTileLen==0（整除时 host :78 `smallCoreTailTileLen = smallCoreLen % smallCoreTileLen` 可为 0），0 长度 DataCopyPad（dataSize=0）依赖硬件容忍，属未守边界的侥幸。
- host :35-58 处理 dimNum1≠dimNum2 左对齐补 1 广播（注意是**左侧高位补 1**，与 numpy 右对齐规则相反方向实现——它按 dimNum 差在高位补，等价于右对齐）；:66-68 `totalLen<coreNum → coreNum=totalLen`；:81-87 remainLen 均分大小核（大核 = 小核+1）。

#### G10 · 重生之我在昇腾摸鱼（kernel 239 行）
- `KernelGcd_int32`（key 1）:8-110：**全族独一份的向量减法 gcd**：
  - :66-69 int32→float Cast 后向量 Abs；
  - :71-73 `Max` + `WholeReduceMax(...,64,125,...)` + `ReduceMax` 求全局最大值，:74 `loop = max/2` 定减法轮数上界（每轮做两组 {Max,Min,Sub} :81-86，两轮至少把 max 降一半）；
  - :76-77 `Cast(..., CAST_RINT)` 回 int32；
  - :79-87 `while(loop--) { Max(y,x1,x2); Min(x1,x1,x2); Sub(x2,y,x1); ×2 }` —— (a,b)→(min,max−min) 向量化辗转相减；
  - :88 收尾 `Max(y,x1,x2)` 即结果。
  - **float 精度隐患**：int32→float 丢 24 位以下尾数——Abs/循环上界在大数值（>2^24）时算错，loop 偏小则收敛不足出 WA；减法本体在 int32 域做不受影响，但 abs 值本身已被 float 往返污染。
- 大小核 :15-25：formerNum 个核各 tailLength+128，其余核 offset=`tailLength*idx+128*formerNum`——**+128 的魔法数**无注释。
- `KernelGcd`（key 2）标量欧几里得 :131-142（abs 在 gcd 内 :133-134）；`KernelGcd_broadcast`（key 3）:150-219 GM 直读直写，`get_broadcasted_index` :189-207 用 `shape[8]` 中转（x1/x2/y_shape 成员却只开 [5]，y_dim>5 即溢出——按赛题 5 维上限侥幸）。
- 入口 :220-239：注意 :229 `if (TILING_KEY_IS(2))` 与 :234 `else if (TILING_KEY_IS(3))`——**key 2 用 if、key 3 用 else if**，key 1 也是独立 if：三者互斥所以无实际 bug，但风格埋雷。

### 1.2 gatherv3 族（8 独立 + 1 同源组）

#### V1 · 彳亍口巴（kernel 226 行 + host 105 行）
- host :12 `axis = context->GetInputTensor(2)->GetData<int32_t>()[0]`——host 侧直接解引用 axis tensor 数据；:17-30 折算 batchs（batch_dims 维积）/repeat（batch_dims..axis 维积）/cycles（indices 后段积）/interval（axis 后积）/batch_lenght/repeat_lenght；**:50 `SetBlockDim(1)` 单核**。
- **host :32-43 三档 tiling key 分诊**：interval==1→key 3（纯标量）；`(interval*inputBytes)%32==0`→key 1（整行对齐批量）；否则 key 2（逐行 pad）。
- `KernelGatherV3_32`（key 1）:5-87：**一次搬多行**——CopyIn :59-66 循环 `DataCopy(bindLocal[interval*i], xGm[pian2 + idx*interval], interval)` 把 tileDataLenght 行聚成连续 UB 大块，CopyOut :67-71 一条 DataCopy 整块写出；:18 `tileDataLenght = 126976/sizeof(DTYPE)`（UB 124KB 预算）；**缺陷：:29 `InitBuffer(..., interval*processDataLenght)` 用的 `processDataLenght` 成员在 Init 里从未赋值**（:86 声明，:41 才在 Process 里赋值）——分配尺寸取栈上垃圾值，侥幸未爆。
- `KernelGatherV3`（key 2）:88-151：逐 index 单行——:101 `interval_32 = (interval*sizeof+31)/32*32/sizeof` 32B 对齐**过读**，CopyIn :128-132 按 interval_32 DataCopy，CopyOut :133-138 用 DataCopyExtParams 按**精确 interval** DataCopyPad 写出（读多写少的标准配对）。
- `KernelGatherV3_1`（key 3）:152-202：纯标量 `outGm.SetValue(num, xGm.GetValue(pian))` 逐元素 :182-188。
- 三个类全程**无负索引/越界处理**（赛题 attr `negative_index_support` host :97 声明 false 后无人理睬）；`TQueBind<VECIN,VECOUT>` :76/:143 入队即出。

#### V2 · 天雷滚滚（kernel 129 行 + host 102 行）
- 最通用骨架：Init :17-48 kernel 侧算五元组 `batch_size/outer_dims/axis_dim/indices_inner_count/inner_dims`（:35-38 `compute_dims_product`），**axis 从 GM tensor 读** :23（axis 是运行时输入而非 attr）。
- Process :49-55 → compute :57-98：三重循环 batch×outer×idx，每对 :71 `slice_idx = indicesGm.GetValue(...)`；inner_dims 按 1024 分块（:39-40 BLOCKLENGTH=1024/BLOCKNUM 向上取整），满块 DataCopy / 残块 DataCopyPad 双路 :78-94。
- `TQueBind<TPosition::VECIN, TPosition::VECOUT,1>` :105。
- **无负索引处理、无越界检查**（slice_idx 直接乘 inner_dims :75）；host :39 `SetBlockDim(1)` 单核；host 只传 shapes 不做 axis 归一。

#### V3 · 经常帮助跷家人（kernel 98 行 + host 196 行）
- host 预归一：:37-38 batch_dims<0 / axis<0 加秩；:39 `axis==0 → batch_dims=0`（防负数组合退化）；:46-107 折算 looptimes1（batch_dims 维积）/looptimes2（batch_dims..axis 维积）/looptimes3（indices 元素数/looptimes1）与 steplength1/2/3（batch 整块/axis 行/axis 内切片步长）；:89-96 按 UB 容量算 tileDataNum/tileNum/tailDataNum；**:132 `SetBlockDim(1)`**。
- kernel :48-67：三层循环 `i<looptimes1 / j<looptimes2 / k<looptimes3`，:54 `index = indicesGm(i*looptimes3 + k)`，**:55 `if(index<0) index += axis_size` 负索引归一（全族少数支持负索引者）**；:59 inputOffset = i*S1 + j*S2 + index*S3；内层 tile 循环 DataCopyPad 进出（:33-47）。
- `TQueBind<TPosition::VECIN, TPosition::VECOUT, 2>` :71 单队列双缓冲。

#### V4 · 昇腾算子开发（kernel 161 行，全英文注释）
- Init :43-84：axis 读 GM :57 后 **:60 clamp `axisVal = (axisVal<xDim)?axisVal:0`**（非法轴回退 0——不报错，静默换语义）；五元组同 V2 :67-71；blockSize=1024。
- Process :86-138：**:99-101 越界索引跳过** `if ((uint64_t)gatherIdx >= axisDim) continue;`——cast 到 uint64 使负数变大数一并过滤；**但被跳过的输出块不写**，输出留未初始化空洞（与"clamp 到 0"或"写默认值"是三种不同语义）。
- **手工流水线控制孤例**：不用队列，`TBuf localBuf` :83 + :114-122 满块 `DataCopy → SetFlag/WaitFlag<HardEvent::MTE2_MTE3>(1) → PipeBarrier<PIPE_MTE2>() → DataCopy → SetFlag/WaitFlag<MTE3_MTE2>(1)`；残块 :123-134 同构用 flag 0——MTE2→MTE3→MTE2 逐级手工栅栏。
- host：tiling 传 batchdim/xdim/indicesdim/x_ndarray/indices_ndarray（同 V2 风格）。

#### V5 · 太二酸菜鱼（kernel 212 行 + kernel_inc.h 56 行）
- 宏抽象层（kernel_inc.h）：`ALLOC/ENQUE/DEQUE/FREE/SET_GLOBAL/CAST/INIT_QUEUE_2` 把队列样板包成一行宏——可读性双刃剑。
- 两个 tiling key 两种 tiling 结构体：:201-212 `TILING_KEY_IS(0)` 用 `GET_TILING_DATA_WITH_STRUCT(GatherTilingDataWithDataCopy,...)`，key 1 用 `GatherTilingDataScalarCopy`——**双结构体分key**，host 侧按"最后一维是否能整 DMA"选路。
- `MyGatherV3<...,0,...>`（DataCopy 版）:126-190：batch×inner×idx 三层，每对 `helper.exec()`（:35-47 DataCopyHelper 按 tileLength+reminder 分块整行搬运）；:180 `PipeBarrier<PIPE_MTE3>()` 每次拷后屏障。
- `MyGatherV3<...,1,...>`（ScalarCopy 版）:53-123：:59-63 `CopyScalar` 直接 `*(dst+i)=*(src+i)` __gm__ 指针解引用循环。
- axis 参数进 kernel 但未用（host 折算进 ti 维度字段）；无负索引/越界处理。

#### V6 · Tangefly（kernel 156 行）
- dtype 四实例化（key 0/1/2/3→int8/half/int32/float，indices 固定 int32）:116-155。
- `KernelGatherV3<T1,T2>` :7-113：batchNum × xGroupNum × indicesBatchLen 三层；:52-53 `ind = indicesGm.GetValue(...); xOffset = xBatchOffset + xGroupOffset + ind*xAxisLen`。
- **尾块裁剪方案** :56-75：tileNum 个满块 + resTileNum 个 lastTileLength 块，`ii==resTileNum-1` 时 CopyOut 长度 = `lastTileLength - invalidLenPerResTile`（**多搬少写**裁掉对齐尾巴）；`ii>resTileNum-1` 走 0 长度空转占位（保持队列同步节奏）。
- :72 `CopyOut(xOffset, tileOffset, 0)`——**实参笔误**（应为 yOffset；长度 0 无害，但复制粘贴痕迹）。
- :4 BUFFER_NUM=4 深队列（:42 InitBuffer 用 constexpr，构造参数 bufferNum :18 存了没用）；:5 BytesPerRepeat=256 仅用于 :36 dataNumPerRepeat（也无人用）。
- 无负索引/越界处理；axis 参数未读。

#### V7 · U（kernel 419 行，4 类仅 1 类激活）
- :381-419 入口：两组历史类（KernelGatherV3 简单版 / KernelGatherV3_all 标量版 / KernelGatherV3_all_v1 全通用标量版）**全部注释保留**（:384-406），只激活 `KernelGatherV3_v1`（key 1/2 两分支调同一类 :408-419）——演进史现场。
- `KernelGatherV3_v1` :156-265：
  - :180-184 负 axis / 负 batch_dims 归一（`axis += x_rank`）；
  - :187-190 slice_size = axis 之后维积（`x_ndarray[i+1]`——host 把 rank 塞在 x_ndarray[0]、真实维度从 [1] 起，:193-205 计算 y_outer_shape/x_strides/indices_strides/y_outer_strides 四组表，数组开 [20] 支持到 19 秩）；
  - :208-224 逐 slice：y_outer 坐标拆解 :210-212，batch 段共享坐标 :215，indices 段坐标映射 :216-217，**:219 `if(index_val<0) index_val += x_ndarray[axis+1]` 负索引支持**；
  - **:227 对齐决策分派**：`(slice_size*sizeof(T))%32==0 && tileDataNum>0` → 分块 DataCopy 双缓冲 :233-243；否则 → 逐元素 `yGm.SetValue/xGm.GetValue` :246-248——**按对齐选 DMA/标量路径**，与彳亍口巴 host 侧分诊同思路但落在 kernel 内。
- 无上界越界检查（index_val≥dim 未处理）；host :132 SetBlockDim(1)（推断，同族惯例）。

#### V8 · 旺仔小Mantle（kernel 838 行；zip 同源见对照表）
- **巨型手写分派**：dataType（0=float/1=half?/2=int8/3=int32）× dimension（1/2/3/5）× axis（0/1/2）逐 case 展开成独立代码块，:`SIZE=1984` 固定 UB 块（:17）；per-dtype InitBuffer 七八个队列（:24-37 float/half/int32/int8 各备）。
- **310b 流同步 workaround**（本族最宝贵实测注释）：`temp.GetValue(0); // bug有可能是这个cann版本的，可能是流同步的问题` ——同一注释出现在 **:115, :144, :224, :253, :289, :318, :397, :426, :465, :494, :549, :559, :599, :610, :721, :732, :773, :785** 共 18 处：写 GM 前**先标量读一下中间结果**强制标量流水同步，规避 310b 上 MTE3 写出早于标量计算完成的竞态。
- **:680 前后 dataType==0 && dimension==5 分支 `return;`**——5 维 float 场景**直接放弃**（输出一个字节都不写），静默空实现。
- axis==2 && dataType==3 路径：`remain_cp` 尾段按对齐块多搬少写（与 Tangefly 尾块方案同思路）。
- 无负索引/无越界检查；batchDims 参数仅活在注释里。
- **同源对照表**（md5 归一后三份全同）：

| 路径 | op_host/gather_v3.cpp | op_host/gather_v3_tiling.h | op_kernel/gather_v3.cpp | 结论 |
|---|---|---|---|---|
| S5/基础性能/旺仔小Mantle/case_310b/GatherV3/op/GatherV3 | 3924f71f…（133 行） | 85195602…（15 行） | bd47d3c6…（838 行） | 本体 |
| …/op/GatherV3_zip | 3924f71f… | 85195602… | bd47d3c6… | 同源副本 |
| …/op/GatherV3_unzip/GatherV3_zip | 3924f71f… | 85195602… | bd47d3c6… | 同源副本 |

gatherv3_zip 组 1,974 行实为同一份代码的三次落盘，独立代码量按 1 份计。

---

## 二、好在哪里（可学）

1. **pre[65] 约数位掩码表进驻 gcd 族**（0xCCCCCCCC gcd.cpp:4,98-101）：50 号 lcm 文档的结论在 gcd 族得到验证——该表本就是为 gcd 发明的，0xCCCCCCCC 把它嵌进 Stein 减法循环当短路分支（a≤64&&b≤64 一次 AND+CLZ 收工），比 lcm 族"独立使用"更进一步。520B 常量表换掉最内层几十次减法迭代。
2. **Stein 的 ctz 用硬件标量指令白嫖**（0xCCCCCCCC :94-95,97）：`ScalarGetSFFValue<1>`（find-first-1 from LSB = ctz）与 `ScalarCountLeadingZero`（clz）都是 NPU 标量单元现成指令——二进制 gcd 的移位归约在 NPU 上不必手写移位循环，两条标量指令完成。公共 2 幂因子先整体提出来（`ctz(a|b)`），末尾一次 `a<<shift` 还原。
3. **REP 固定轮 + 位图补漏的向量化减法 gcd**（LPC9033 :135-142,157-167）：向量 gcd 最难的"循环收敛不齐"用三招化解——① `CompareScalar(b==0)+Select` 让已收敛 lane 冻结；② 固定 50 轮不做早退（README:24 明说 50 是统计分析定的）；③ 收尾按 uint8 位图（每 8 lane 一字节）只对未完成 lane 逐个标量补算。随机数据下 50 轮覆盖绝大多数 lane，标量尾巴极短。
4. **向量 abs 的位技巧**（LPC9033 :128-133,180-185）：`Not(a); Adds(a,1); Max(a原,a负)` 三条向量指令出 |a|，对标量分支免、对 int16/int32 通吃。NPU-IIL 的 `(x^mask)-mask`（:57-68，mask=x>>31）是另一款标量位 abs。
5. **denormal 位型比较做整数判等**（LPC9033 :191,201-205）：int32 位型重解释为 float 后，0 的位型=float +0、1 的位型=float 最小 denormal——denormal 相等 ⟺ 位型逐位相等，白嫖 float CompareScalar 做整数 0/1 判等。这是 NPU 上"整型比较借道浮点"的标准偏方。
6. **对齐感知的 DMA/标量路径分派**（U :227-249 kernel 内；彳亍口巴 host :32-43 三档 key）：`slice_size*sizeof(T)%32` 决定走 DataCopy 还是逐元素 SetValue——不齐时硬 DataCopy 要么错要么慢，两 family 不约而同把对齐检查变成路径开关。
7. **读多写少配对**（彳亍口巴 :101,128-138）：CopyIn 按 32B 对齐的 interval_32 过读，CopyOut 按精确 interval DataCopyPad——GB 侧对齐约束吃在"读"上，正确性保在"写"上。
8. **多行聚合单条写出**（彳亍口巴 KernelGatherV3_32 :59-71）：把 tileDataLenght 行按 interval 间隔聚进一块大 UB，再一次 DataCopy 连续写出——把 N 次"散写"合成 1 次"整写"，gather 类算子提升 MTE3 效率的关键招。
9. **host 侧负轴归一 + `axis==0→batch_dims=0`**（经常帮助跷家人 host :37-39）：把语义修正放在 host 一次做完，kernel 保持纯快路径；`axis==0` 强制清 batch_dims 防的是负数组合退化成非法索引。
10. **TQueBind 入队即出**（NPU-IIL :197、彳亍口巴 :76/:143、天雷滚滚 :105、经常帮助跷家人 :71、U :254、太二 :10）：gather 是纯搬运算子，VECIN→VECOUT 绑定队列省一半队列管理代码，五家独立收敛。
11. **CRTP + 编译期广播框架**（EZ9999 :205-315）：BroadcastingSemantics 把"按索引广播"与"按步长广播"做成两个入口、SPLIT_DIM 编译期定切分维、union indices/stride 一块内存两用——广播类算子可复用的骨架设计。
12. **union indices/stride 复用**（EZ9999 :302-313）：索引数组和步长数组从不同时用，union 省下 3×DIM 个寄存器/栈位——小技巧但零成本。

---

## 三、不容易想到的（需要注意）

1. **gcd 的 NPU 取模现实**：全族 10 份只有 LPC9033 主路径完全避开取模（向量减法），其余 9 份标量路径都直接 `a%b`——NPU 标量单元有整数除法/取模，**单元素代价可接受**，真正的坑在"每元素循环轮数不定"，而不是取模指令缺失。想向量化的动机是摊平循环轮数不齐，不是取模本身。
2. **Stein 在 NPU 上反而是"复杂"方向**（LPC9033 README:32-34 原话）：向量 Stein 需要 per-lane ctz（向量版没有 ScalarGetSFFValue 对应物），条件跳变多——标量 Stein + 标量 ctz/clz 指令可行（0xCCCCCCCC），纯向量 Stein 全族无人做成。
3. **`a|b` 的 ctz = 公共 2 幂**（0xCCCCCCCC :94）：一次 ScalarGetSFFValue 同时拿到 a、b 公共的 2^k，省两次单独 ctz 和一次 min——数论恒等式直接变指令数优化。
4. **减法 gcd 轮数上界**（重生 :74 `loop=max/2`）：(a,b)→(min,max−min) 两轮至少把最大值压半，max/2 轮（每轮 2 组）足够收敛——但要先 WholeReduceMax 求全局 max（:71-73 三级归约）；**max 是 float 域算的，int32 大数会算小**（见 4.1）。
5. **负数欧几里得不 abs 也收敛**（NPU-IIL :70-132）：C++ 余数符号随被除数，`|r|<|b|` 保证幅值单调递减，最后对结果一次 abs 即可——abs 后置省循环内两次分支；但要求理解 `%` 的符号语义，抄错到无符号类型会翻车。
6. **310b MTE3 竞态靠" dummy GetValue "压**（旺仔 18 处）：标量算完立即 DataCopy 写 GM 在 310b 上有同步窗口，队内人肉解法是写前随便读一个标量值强迫流水对齐——注释原文"bug有可能是这个cann版本的"。遇 310b 标量→MTE3 数据错乱，先加 dummy 读。
7. **axis 是 tensor 不是 attr**：gatherv3 的 axis 从 GM tensor 读（天雷滚滚 kernel :23、U :180、旺仔 :19），host 侧也可 `GetInputTensor(2)->GetData<int32_t>()[0]`（彳亍口巴 host :12、经常帮助跷家人 host :33）——两条路都通，但 kernel 读则每次执行都解引用 GM，host 读则编译期定死。
8. **`negative_index_support` attr 形同虚设**：五份 host 都声明了该 attr（如彳亍口巴 host :97）且默认 false，但真正实现负索引的只有经常帮助跷家人（kernel :55）和 U（:219）——attr 声明不等于能力落地，验收用例要覆盖负索引。
9. **越界语义三派**（都"合理"但互不兼容）：昇腾算子开发 `continue` 跳过（:99-101，输出留洞）；彳亍口巴/天雷滚滚/太二/Tangefly/旺仔 不管（OOB 读）；U 只防负数不防上界。对齐评测语义前别假设任何一派。
10. **尾块"多搬少写"通式**（Tangefly :66-69、旺仔 remain_cp、彳亍口巴 :101 对齐过读）：MTE 对齐约束下标准做法是 CopyIn 搬对齐长度、CopyOut 用 DataCopyExtParams 精确长度——比 DataCopyPad 进出双向都精确更简单。
11. **TQueSync<PIPE_S,PIPE_MTE3> 手工栅栏**（EZ9999 :97-103,109-115,477-480）与 **SetFlag/WaitFlag<HardEvent::MTE2_MTE3>+PipeBarrier**（昇腾算子开发 :117-122）：不走队列时标量→MTE3、MTE2→MTE3 的同步要自己竖栅栏——两份代码给出两种可抄的栅栏模板。
12. **gatherv3 全族单核**：核验过 host 的四份（彳亍口巴 :50、天雷滚滚 :39、经常帮助跷家人 :132、旺仔）全部 `SetBlockDim(1)`——gather 的随机访存让多核切分收益存疑，全族都选择不切。想多核必须自己按 batch 段切。

---

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（真 bug / 地雷）

1. **重生之我在昇腾摸鱼 :66-77 float 往返污染 int32**：int32→float（丢 24 位以下尾数）→Abs→Cast CAST_RINT 回 int32——大数值（>2^24，如 2^30+1 被舍入成 2^30）abs 结果直接错，且 :74 循环上界 `max/2` 在 float 域算，max 被舍小则减法轮数不足——大数用例 WA 的双重来源。
2. **EZ9999 :469-470 gcd(0,0) 除零 UB**：`z=y; while((T)(x%y)!=0)`——y=0 时 x%0 未定义（其余 9 份用 `while(b!=0)` 结构天然规避）。评测含双零输入即崩/即错。
3. **彳亍口巴 :29 InitBuffer 吃未初始化成员**：`InitBuffer(..., interval*processDataLenght)` 时 `processDataLenght`（:86 声明）还没被赋值（:41 才赋）——UB 分配尺寸取决于栈垃圾，换编译器/换核数都可能爆。
4. **nanan :20-22 `this->times` 全程未初始化**：三处 `smallBlockLength*times` 当 GM 尺寸，kernel/host 均无赋值（host 306 行无 set_times）——侥幸是 SetGlobalBuffer 尺寸只做校验才未爆雷。
5. **旺仔 :680 5D float 分支 `return;`**：dataType==0 && dimension==5 的用例输出一个字节不写——静默空实现，比崩溃更危险的"假通过"。
6. **ikuyo :243-244 末维广播特判被删**：注释版 :208 有 `dim2[last]==1 ? x2Gm(0) : x2Gm(i)`，active 版直接 `x2Local(i)` 循环到 calcLength，而 x2 buffer 只有 `dim2[last]` 个元素（:191）——dim2 末维=1 时读 UB 垃圾。
7. **Tangefly :72 CopyOut 实参笔误**：空转占位分支把 xOffset 当输出基址传（应为 yOffset），长度 0 无害但暴露复制粘贴——同类占位分支抄改时极易把无害变有害。
8. **汪汪 :90-106 尾块无零守卫**：tailTileLen==0 时照样 AllocTensor/CopyOut（0 长度 DataCopyPad）——依赖硬件对 0 长度 DMA 的容忍，标准写法应 `if(tailTileLen) 包住`。
9. **LPC9033 :64-66 SetGlobalBuffer 字节当元素**：`SetGlobalBuffer(..., sizeX1*sizeof(T))`——尺寸字段翻倍授权，标量访问不触发校验所以未爆，属"错误用法但没炸"的悬案。
10. **nanan :180 CopyOut 写对齐尾巴**：广播路径 `CopyOut(j*lastDimLength, lastDimLengthAlign)` 写对齐长度，超出有效 lastDimLength 的尾巴写进下一行管辖区间再被覆盖——行序掩盖了越界写，乱序核或多核下就是数据污染。
11. **彳亍口巴 KernelGatherV3_32 :41-44 尾轮读越界 indices**：`CopyIn(pian_indices + loopCount*tileDataLenght, pian2)` 尾轮以 tailDataLenght 为长度，但 :18 tileDataLenght 按整 126976 算，若 cycles 非 tile 整数倍，尾轮索引本身越界读 GM——同源三份一起错。

### 4.2 读者容易踩的坑（读码/仿写误区）

1. **把 `ScalarGetSFFValue` 当"移位次数"直觉用**：它是 find-first-set（ctz），不是 log2——`ScalarGetSFFValue<1>(a|b)` 的 `<1>` 是从 LSB 起搜的模式参数，抄错方向变 clz。
2. **以为 pre[65] 表是"lcm 专用"**：50 号读者易以为 gcd 用不上——它本来就是 gcd 表；0xCCCCCCCC :98-101 演示了嵌进 Stein 循环的正确姿势（先减到 ≤64 再查表）。
3. **以为减法 gcd 向量化"轮数取 max 就够"**：实际最坏（斐波那契相邻对）减法轮数 ~O(max)，向量版要么像 LPC9033 固定 50 轮+补漏、要么像重生按 max/2 押注——**两种都赌数据分布**，极端大数/黄金比例对会翻。
4. **以为 NPU 上该优先 Stein**：直觉"二进制 gcd 最快"在 NPU 不成立——向量 Stein 缺 per-lane ctz，全族 10 份只有 1 份做向量主路径且用的是减法（LPC9033），README 自认 Stein 向量化更复杂。
5. **以为 DataCopy 长度可以随手传**：非 32B 倍数长度必须 DataCopyPad 或"对齐过读+精确写"（4.1-10、三-10）；彳亍口巴 interval_32（:101）与 nanan lastDimLengthAlign（:156）是两份可抄样本，但 nanan 连写都写了对齐长度就是反例。
6. **以为 TQueBind 能当双队列用**：它是 VECIN→VECOUT 绑定（入即出），CopyIn/CopyOut 必须严格配对——彳亍口巴 :59-71 的多行聚合里 CopyIn 循环后一次 CopyOut 能工作靠的是总元素数守恒，改结构易死锁。
7. **以为 axis 负数/越界有统一处理**：三派语义（三-9）互不兼容，跨队抄代码等于换语义。
8. **以为 gatherv3 能白嫖多核**：全族单核（三-12），照抄 host 的 SetBlockDim(1) 后想加多核，得连 kernel 的 offset 体系一起改。
9. **以为 gcd(0,n) 需要特判**：`while(b!=0)` 型欧几里得天然给出 gcd(0,n)=n、gcd(0,0)=0（0xCCCCCCCC :87-92 的显式分支是给 Stein 路径的，因为 Stein 的 ctz(0) 无定义）——**只有 Stein/查表路径才必须显式处理 0**，欧几里得路径加特判是冗余（但 G1 的 Fast 类两套都要）。
10. **以为 EZ9999 :5-202 的 kernel() 是主实现**：死代码，真正跑的是 :318 起的类——目录里两套实现并存，grep 函数名先确认入口 :517-531。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 gcd 族横向对比

| # | 队伍 | 行数(k/h) | 主算法 | 取模方案 | 0 值语义 | 广播 | 多核 | 特色 | 翻车点 |
|---|---|---|---|---|---|---|---|---|---|
| G1 | 0xCCCCCCCC | 129/120 | Stein+pre[65]查表混合 | 减法+ctz/clz（查表短路） | 显式 :87-92 | 5维硬编码单核 :26-57 | Fast 多核/Brute 单核 :63-69 | **pre 表进 gcd**、`ctz(a\|b)` 一步提公因 | DataCache 注释残留 |
| G2 | EZ9999 | 533 | 标量欧几里得 | a%b×2/轮 | **双零 UB** :470 | CRTP offset 广播 | SPLIT_DIM 编译期切维 | union indices/stride、TQueSync 手工栅栏 | 死代码 kernel() :5-202 |
| G3 | HUST_VectorDB1 | 208 | 标量欧几里得 ×3 | a%b | while 天然 | idx 分解（_2 弃用） | 大小核 | — | 每元素全队列往返 :35-41 |
| G4 | LPC9033 | 326 | **向量减法 REP=50+位图补漏** | 完全无取模 | Select 冻结+标量兜底 :157-167 | sizeX1!=sizeX2 单核慢路 | Fast 网格跨步 :243-248 | 向量 abs 位技巧、denormal 位型判等 | SetGlobalBuffer 字节当元素 :64 |
| G5 | NPU-IIL-繁星 | 438 | 标量欧几里得 15 倍展开 | a%b | abs 后置 :134-140 | mode 位标志三态 CopyIn :284-307 | 大小核 | TQueBind、直读 GM 免 CopyIn | 15 份展开代码膨胀 |
| G6 | Nobi小兔 | 146 | 标量欧几里得 | a%b | while 天然 | getIndex 跳 1 维 :88-102 | 大小核 | x2 直读 GM、UB 半量 :40 | — |
| G7 | ikuyo | 295 | 标量欧几里得 ×2 | a%b | while 天然 | 每核一行+暴力两路 | 每核末维 :164-165 | odometer 坐标机 :98-107 | **末维广播特判被删** :243 |
| G8 | nanan | 312/306 | 标量欧几里得 | a%b | while 天然 | reduce 掩码折算 :236-255 | 非广播多核；广播单核 | UB 公式 ubfactor=3 | **times 未初始化** :20 |
| G9 | 汪汪立大功 | 186/164 | 标量欧几里得 | a%b | 显式 :142-148 | strides 三组 10 维 :57-64 | 大小核 remainLen | strides 通用 10 维 | **尾块零长无守卫** :90；CopyIn 死代码 |
| G10 | 重生之我在昇腾摸鱼 | 239 | **向量减法 max/2 轮** | 减法（无取模） | float 往返污染 | get_broadcasted_index :189-207 | formerNum 均分 | 三级归约求轮数上界 | **float 精度** :66-77 |

**独立收敛点**：① 标量欧几里得 9/10（唯一向量化主路径用减法不用取模）；② `while(b!=0)` 天然 0 值语义 6/10；③ 大小核均分 5/10；④ 广播"线性号逐维取模折算"5/10；⑤ TQueBind/直读 GM 省队列 4/10。

**各家翻车一览**：float 往返（G10）、双零除零（G2）、未初始化成员 ×2（G8 :20/G1 族外 V1 :29）、特判被删（G7）、死分支 return（V8）、死代码整段（G2 :5-202）、笔误实参（V6 :72）、字节当元素（G4 :64）。

### 5.2 gatherv3 族横向对比

| # | 队伍 | 行数 | 参数化方式 | 负索引 | 越界 | 多核 | 特色 | 翻车点 |
|---|---|---|---|---|---|---|---|---|
| V1 | 彳亍口巴 | 226/105 | host 折算 batchs/repeat/cycles/interval 四元组 | 无 | 无检查 | 单核 | host 三档 key 分诊；多行聚合单条写 | InitBuffer 吃未初始化成员 :29 |
| V2 | 天雷滚滚 | 129/102 | kernel 算五元组（axis GM 读） | 无 | 无检查 | 单核 | 最通用骨架、满块/残块双路 | — |
| V3 | 经常帮助跷家人 | 98/196 | host 折 looptimes×steplength 3×3 | **有** :55 | 无检查 | 单核 | 最精简；host 负轴归一+axis==0 防退化 | — |
| V4 | 昇腾算子开发 | 161 | kernel 算五元组 | cast 滤负 | **continue 跳过留洞** :99 | 单核 | TBuf+手工 MTE2/MTE3 栅栏 | 非法轴静默 clamp 0 :60 |
| V5 | 太二酸菜鱼 | 212 | host 折 ti 结构体（双结构体双 key） | 无 | 无检查 | 单核 | 宏抽象层；ScalarCopy 指针直写 | 宏降低可读性 |
| V6 | Tangefly | 156 | host 折 batchNum/xGroupNum/…12 参数 | 无 | 无检查 | 单核 | dtype 4 key；尾块多搬少写 :66-69 | :72 实参笔误 |
| V7 | U | 419 | kernel 算 stride 表（rank 塞 [0]） | **有** :219 | 无上界检查 | 单核 | **对齐决策分派** :227；历史 3 类留档 | — |
| V8 | 旺仔小Mantle（zip×3 同源） | 838 | 手写 case 分派 | 无 | 无检查 | 单核 | **310b dummy-GetValue 流同步 workaround ×18** | 5D float `return` :680 |

**独立收敛点**：① `SetBlockDim(1)` 全族单核；② TQueBind 6/8；③ "host 折维度 → kernel 纯搬运"8/8（仅折算位置不同）；④ 满块 DataCopy/残块 DataCopyPad 双路 5/8；⑤ 负索引实现率 2/8（attr 声明率 8/8）。

### 5.3 与 lcm 族（50 号）姊妹对照

- pre[65] 表：50 号 3 用 1 拷而不用（彳亍口巴 lcm :228）；gcd 族 **1 用**（0xCCCCCCCC，且用法更精——嵌 Stein 循环当短路）。
- 减法 vs 取模：lcm 族靠 `lcm=gcd 后 a/g*b`，gcd 族必须直面 gcd 本体——两族共同结论：**标量欧几里得是保底，向量化只能走减法**（取模无向量指令）。
- 50 号 HustAga 的 int32 向量 36 轮（50 号文档）与本族 LPC9033 REP=50、重生 max/2 同属"固定轮减法"流派——三处独立收敛，轮数经验值 36~50。

### 5.4 与我方可迁移清单

1. **pre[65] 常量表**（抄 0xCCCCCCCC gcd.cpp:4）：520B 一行定义；任何 gcd/lcm 相关算子的小数值短路分支直接嵌入，配 `64-clz(pre[a]&pre[b])`。
2. **标量 Stein 骨架**（0xCCCCCCCC :94-107）：`shift=ctz(a|b) → a>>=ctz(a) → do{b>>=ctz(b); 查表或减}while(b)` → `a<<shift`，配显式 0 分支。
3. **向量减法 gcd + 位图补漏**（LPC9033 :128-167 为范本）：Not+Adds+Max 向量 abs → 固定 REP 轮 Min/Max/Sub/Select → uint8 位图找未完成 lane 标量补。REP 按数据分布调（原作者 50）。
4. **对齐路径分派**（U :227 一行判定）：`slice_size*sizeof(T)%32` 三元开关，DMA 路与标量路共处一函数。
5. **对齐过读+精确写配对**（彳亍口巴 :101,128-138）：CopyIn 用 interval_32、CopyOut 用 DataCopyExtParams 精确长度。
6. **多行聚合单条写出**（彳亍口巴 :59-71）：gather/reshape 类"N 散段→1 连续"写出的固定招。
7. **310b dummy-GetValue 同步法**（旺仔 18 处）：310b 标量→MTE3 竞态的土法但实测有效，注释保留原话备查。
8. **尾块多搬少写**（Tangefly :56-75）：tileNum 满块 + resTileNum 尾块 + invalidLenPerResTile 裁剪的参数化模板。
9. **CRTP 广播框架**（EZ9999 :205-315）：广播类算子骨架复用，SPLIT_DIM 编译期选切分维。
10. **负索引/负轴归一清单**：host 侧归一负 axis/batch_dims（经常帮助跷家人 host :37-39）+ kernel 侧 `index+=dim`（经常 :55 / U :219）+ 越界语义先对齐评测再选派（三-9）。
