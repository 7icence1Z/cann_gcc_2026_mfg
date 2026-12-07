# 31 · whu_hyosungsink pinv —— 引擎支持层逐行（pinv_dsl_common.h 全文 + pipeline/window/rect/refinement）

> 基目录：`官方参考/elec-ops-inspection/2026_elec_operator_competition/preliminary/submissioins/whu_hyosungsink/code/pinv/op_kernel/`
> 本轮读取（全文）：`pinv_dsl_common.h` 2741 行、`pinv_pipeline.h` 408 行、`pinv_window_pipeline.h` 321 行、`pinv_rect.h` 404 行、`pinv_refinement.h` 326 行，合计 4200 行。
> 行号均指原文件行号。凡由代码形态反推、未经运行验证的结论一律标注【结构性推断】。
> 本文的独特任务：用这 5 个文件的实现**证实或证伪** 12/25/27 号文档的【结构性推断】（见四节各条）。

---

## 〇、引擎支持层在调度家族中的位置（先建立坐标系）

12 号读过 common.h 的 L1-34（pv_* 原语层开头），25 号读过 dsl_window 四变体，27 号读过 compact/half_pipeline/peer 等七调度。但七调度的**实现本体**其实都指向本轮这几个文件：

| 调度（27 号读过） | 实际实现体（本轮全文） |
|---|---|
| half_pipeline 的 pv_pipeline_rows / pv_pipeline_peer（half_pipeline.h L756-759 重绑宏） | **PvDslPipelineRows（common.h L358-601）/ PvDslPipelinePeer（L603-941）**，宏本体在 L943-947 |
| 各模块宏 pv_module_accurate / rectangular / resident_* | **PvDslAccurate（L953-1135）/ PvDslRectangular（L1137-1865）/ PvDslResidentAccurate（L1867-2047）/ PvDslResidentRectangular（L2049-2678）**，宏在 L2680-2686 |
| compact 兜底之后的"矩形精确档" | **RectPinv（pinv_rect.h L8-404）**，与 PvDslRectangular 算法同构 |
| window 三档 gate 中的"精化"分支 | **RefineResident（pinv_refinement.h L36-326）** |
| window/pipeline 两档的手写驱动 | **PivotProducer/PipelineRows/PeerWindowProducer（pinv_pipeline.h）/ WindowPivotProducer/WindowPipelineRows（pinv_window_pipeline.h）** |

即：27 号读的是"生成器形状档位"（DSL 文件里的编排器），本轮读的是**编排器背后真正干活的引擎**。所有对 27 号推断的证实/证伪汇总在第四节第 13 条。

---

## 一、实现方式

### 1.1 pinv_dsl_common.h（2741 行）——七个连续 namespace 段落

文件由 `#pragma once` 分成 9 段（L1/L57/L106/L328/L943/L951/L2688/L2711/L2717/L2729/L2733/L2738 各起一段），是生成器把多个"原语包"拼接进一个头文件的产物。

#### A. pv_* 原语层（L1-55）——一条指令一个包装，签名全部统一

12 号已证 L10-34。本轮补全到 L55：
- **基础算术**（L10-20）：pv_fill=Duplicate、pv_abs=Abs、pv_scale=Muls、pv_mul/pv_add/pv_div、pv_copy=DataCopy、pv_sqrt=Sqrt、pv_reduce_max=ReduceMax、pv_reduce_sum=ReduceSum。每个都带 3 个 tensor 形参（占位用，见四.2）。
- **行搬运**（L17/L21-22）：pv_copy_ub_rows 用 `DataCopyParams{rows, width/8, sourceGap/8, destinationGap/8}` 做不规则行块 UB 内平移；pv_load_rows/pv_store_rows 用 DataCopyPad，pad 参数 `(8-cols%8)%8`（L21）保证对齐到 64B 段。
- **掩码归约族**（L24-29）：pv_max_available/pv_max_available64/pv_max_two32 都走 `WholeReduceMax(d,a,mask,1,1,1,8)`，mask 是 uint64[2] 位图；pv_mask_init（L27）`bits = n==64 ? ~0 : (1<<n)-1` 生成初始活跃掩码；pv_mask_clear（L28）按位清一个 lane。
- **标量 ABI**（L35-38）：pv_reduce_registers/pv_reduce_scalars 调 `GetReduceRepeatMaxMinSpr<float>`，把"最大值 + 重复序号"两个寄存器值走私回标量；L38 用 `union{float value;uint32_t word}` 把 float 槽解成整数位置——注释 L36-37 明说这是"pinned backend 的 custom instruction hook 是语句不是表达式"的对策。
- **重复类原语**（L39-44）：pv_brcb_rows=Brcb（n/8 组，pitch/8 步长）；pv_gj_update=MulAddDst（Gauss-Jordan 消元一步，BinaryRepeatParams{1,1,0,pitch/8,0,pitch/8}）；pv_square_rows/pv_square_padded_rows=Mul 自身平方；pv_pack15=GatherMask（mask 模式 uint8_t(7)，取每 8 元素组的第 7 个？——【结构性推断：固定索引 gather】）；pv_mad_strided（L44）是全文件最核心的消元原语：`MulAddDst(d,a,b,mask,repeats,{db,ab,bb,dr,ar,br})` 全参数透传，六参调用方自己拼。
- **宏**（L46-48）：pv_mask_begin/reduce/remove 把 PvLaneMask 结构（L32-34）隐藏成"语句式 API"——DSL 端写的 `pv_mask_begin(d,a,b,n)` 其实声明了一个栈变量 `pvLaneMask`，后续 reduce/remove 都引用它。**用宏把带状态的 C++ 对象伪装成无状态原语**，这是生成器能保持"每条语句一条原语"假象的关键。
- **bl_* 整型伪装**（L51-55）：bl_index_brcb=Brcb int32 通道、bl_index_matrix=Add 整型（列偏移展开）、bl_gather=Gather。

#### B. PvWide 双浮点标量族（L57-104）

- L60-62：`struct PvWide{float h,l}` + `union PvWideWord{PvWide pair; uint64_t word}`——**一个 uint64 寄存器运两个 fp32，不用 fp64**（注释 L60 原话）。
- **pv_dd_plus（L66-73）**：Knuth TwoSum，全程 `volatile float` 强制每步落内存——防止编译器把补偿项优化掉（三.1）。
- **pv_dd_times（L75-87）**：Dekker split 常数 **4097=2^12+1**（L77），拆 h/l 得 ah/al/bh/bl，6 项积（ah*bh、ah*bl、al*bh、al*bl、a.h*b.l、a.l*b.h）全部累进误差项 e（L80-85），最后 pv_dd_plus 合成。
- **pv_dd_divide（L88-92）**：单步 Newton：`q = ah/bh`，余项 r = a - b*q（双浮点减乘），q' = q + r_h/b_h。一次迭代到双浮点精度。
- **L94-104**：注释说"标量算术结果用显式 fp32-pair 缓冲，因为 pinned backend 的 custom instruction hook 是语句不是表达式"——pv_pair_pack/plus/minus/times/divide（L99-103）全部经 PvReadPair/PvWritePair（L97-98）落 tensor 槽。**这就是 rect.h 里那批 w_a/w_d/w_h/w_tau 等 8-float 微张量的 ABI**。

#### C. PvArithmetic 类（L106-326）——向量版双浮点引擎（本轮最大收获之一）

- **Init（L126-130）**：`bh=p[6*width]; bl=p[7*width]; calc[0..7]=p[(8+i)*width]; certH/certL/certT=p[16/17/18*width]; red=p[20*width]`——**整个类的 scratch 全部从调用方传入的 pool 里切出来**，pool 第 0..5*width 是调用方自己的 6 个工作行，6..20*width 是算术类私有的 14 行。DSL 端只写 `pv_arith_init(d,a,b,width)`（L315）一行。
- **VS()/SV()（L116-117）**：V↔S 管道硬同步，全类每次标量↔向量切换都成对调用。
- **PairAdd（L131-140）**：向量化 TwoSum（sum/bv/av/e/v 五槽），处理 a+b+c+d 四输入（双浮点加双浮点）：前 8 步算 a+c 的 TwoSum，e 再串 b、d，最后 h=sum+e、l=e-(h-sum)。11 条向量指令完成一次双浮点四数加。
- **Scale（L141-155）**：向量化 Dekker 乘（对 factor.h 做 split，6 项积），输出 h/l 双浮点行。
- **Dot（L156-182）**：本轮最精妙的函数。
  - L158-169：Dekker 4 输入乘积展开（a*c、a*d、b*c、b*d 的 6 项全进 e）；
  - L171-179：**pairwise（二叉树）TwoSum 归约**——每层 half=size/2，用 Add/Sub 把 p（高位和）与 e（误差流）成对下传，注释 L170 原话"Pairwise TwoSum keeps the FP32 reduction error in the low component"；
  - L180-181：归约到 8 lane 后 VS() 同步，标量侧 8 次 Wide 累加收尾。
  - **误差控制点**：树形归约每层的舍入都进低分量，最终 (h,l) 是**有界舍入的双浮点和**，这正是后面 Rectangular 认证 gamma 界（L1697-1705）能写出常数的前提。
- **Cert 三分量族（L183-268）**：注释 L183-184 原话"Three-component arithmetic is confined to posterior residual measurements"——三分量 (h,l,t) 只用于**事后残差测量**，不用在主消元（主消元用双浮点已够）。
  - CertTwoSum（L185-191）、CertAdd（L192-199，五次 CertTwoSum 链）、CertProduct（L200-211，Dekker 4 项）、CertProductScalar（L212-225）、CertScalarSum/CertScalarAdd（L226-239，标量三分量）、CertScale（L240-246）、CertDot（L247-268：2×2 全积 + 树形 CertAdd + 标量三分量收尾）。
- **Eliminate（L270-291）/ Normalize（L292-300）**：行消元的双浮点版本——Eliminate 算 q=x−f·u 的补偿并回写 (x,y)，Normalize 用 1/divisor.h 初商 + Eliminate 修正 + 二次缩放（L293-299）。这两个是 PvDslAccurate/ResidentAccurate 主元消元循环（L1078/L1085、L1990/L1997）直接调用的本体。
- **Pv*At 辅助（L304-313）**：PvDotStore/PvCertDotStore/PvScaleAt/PvAddAt/PvNormalizeAt/PvEliminateAt——把"pool 第 i 行"翻成 LocalTensor 偏移再调类方法。宏 L316-326（pv_pair_dot/pv_pair_cert_dot/pv_pair_root/pv_root/pv_pair_scale/pv_pair_add/pv_cert_scale/pv_cert_add/pv_pair_normalize/pv_pair_eliminate）隐藏 pvArithmetic 全局对象。

#### D. 同步与跨核原语（L328-354）

- pv_all_barrier=PipeBarrier<PIPE_ALL>（L332）、pv_sync_all=SyncAll（L333）；
- **PvSetSyncBase（L334）**：`if(address)SetSyncBaseAddr(address)`——跨核 flag 的 GM 基址注册；
- pv_cross_set0/1/2（L335-337）：`CrossCoreSetFlag<0/1/2,PIPE_MTE3>(flag)` 三种模式；
- pv_cross_wait/pv_cross_wait2（L338-339）；
- pv_gather_offsets（L340）=Gather、pv_iota（L341）=CreateVecIndex、pv_scale_indices（L342）=Muls 整型通道、pv_store_u32（L343）；
- **pv_whole_max（L346）**：WholeReduceMax 带 mask+repeats（多 repeat 一次归约）；**pv_even_max（L347）**：mask=`0x5555 & ((1<<count*2)-1)`——**只取偶数 lane**（每 64 元素段在 uint64 位图里占 2 bit，取低位即每段第一个 max 结果槽），把"多段 max 再归约"叠成一层；
- pv_sync_init 宏（L350）= `PvSetSyncBase(fftsAddr)`——fftsAddr 是 kernel 入口隐式参数，DSL 端永远这样初始化。

#### E. PvDslPipelineRows（L358-601）——多核行流水调度的实现本体（27 号 half_pipeline 绑定的目标）

- **UB 面板池**（L368/L377）：`InitBuffer(ascend_ub,196352)`，`pool=GetWithOffset<float>(49088,0)`——整个核就一个 TBuf，手工扁平分区（L390-403 偏移链：packets→output→factors→meta→norms→vector→product→accumulator→scratch→red→row_indices→packet_indices→mapping）。
- **形状与分区**（L386-403）：k=8 对齐、wide=64 对齐、owned=(n-1-core)/cores 反向分摊（core 大者少拿）、packet_stride=k+16、packets→output→factors→meta→…→mapping 扁平偏移链。**注意 Rows 版不算 power**——power 从 meta 记录 [32] 读入（L451）；while 翻倍/减半取 2 的幂在 Peer 版本地协商（L747-756）。
- **载入**（L410）：`pv_load_rows(pool[0], A[job*n*n + core*n], owned, n, (cores-1)*n, stride-k)`——**每核只搬自己的行带**，sourceGap 跳过其他核的行。
- **row_indices/packet_indices 预填**（L416-428）：标量循环写 uint32 偏移（owned 行的 stride 偏移、16 个 packet 的 packet_stride 偏移），后续 Gather 直接用。
- **panel 主循环**（L437-557），每 panel 16 列：
  - L440-442：all_barrier + cross_set0/wait0（flag 0：panel 开始栅栏）；
  - L443-451：从 GM metadata 拉 64 float 记录（`pool[meta]`），`pool.GetValue(meta+34)<=0.5` 判 valid 失效、`meta+32` 取 power——**记录布局 = [0..15] 主元行号 / [16..31] 主元倒数 / [32] power / [33] total / [34] valid**（生产者在 PivotProducer 端写：pinv_pipeline.h L102-103，完全对上）；
  - L452-458：`packet_begin = window>0 ? first*packet_stride : 0`——**window==0 时所有 panel 写同一 GM 区**（证实 27 号四.4）；
  - L459-483（packet 写出）：first==0 时先按 1/power 归一整池（分 16320 块 L461-468）；然后每列：主元行号 selected 写 norms 槽 `-(first+column+1)`（L473，行号复用为数据），若该主元归属本核（`selected%cores==core`，L474）就把本核行带 [A|I] 对应行（单位阵位在 k+first+column 置 1，L475）经 pv_store_rows 写进 GM packet 区（L478）；
  - L484-485：flag 1（packet 区就绪栅栏）；
  - L486-502（packet 读回 + 包内消元）：整块拉回 packets（L487），每列 Gather 出对角向量 product（L491），主元行乘 reciprocal（L493），剩余行用 pv_brcb_rows 展开因子后 **pv_mad_strided 一次消 255 行**（L497-500，mask≤64、repeats=rows-column-1）；
  - L503-538（行带消元）：每列把消完的 packet 列拷回本核行带（L505-507），Gather 出行带第 pivotColumn 列（L508），本核持有的主元行清零自身系数（L509-515），取负 Brcb 展开（L516-517），**live_begin/live_limit 窗口**（L519-533）：`consumed = (pivot_column%8==7) || (pivot_column+1==n)`，consumed 时从下个 8 列组开始、否则从当前组开始——**对 [I] 区"尚未出现"的列按 8 列组粒度延迟消元**，与 window 流水的包可见性对齐；然后 pv_mad_strided 消本核 owned 行（L534-537，repeats=owned，行距 stride/8）；
  - L540-556（窗口推进）：`(first+rows)==window_end && window_end<n` 时，flag 3（等所有核 packet 区对下一窗口就绪）→ 本核行带 [I] 区下一窗口列写出 GM（L547-548，直接 store_rows 跨行带）→ flag 2 → flag 4，window_end+=window。
- **收尾**（L558-598）：mapping[j]=(int)(-norms[j])*4-4（L563-566，**把负行号折成 Gather 字节偏移**）；每 owned 行 Gather 出排序后的解行（L571-578）、平方和累加（L574-576）、ReduceSum 得 inverse_total（L579-582）；再 1/power 缩放并按 `norms[core+i*cores]` 反查目标行写 X（L583-590）；valid+inverse 写 GM `metadata+2048+core*8`（L593-597，**每核 8 float 状态槽**）。
- 签名（L358）：`(A_handle, X_handle, W_handle, blocks, n, stride, all_batch, job, core, cores, window, fftsAddr)`——与宏 pv_pipeline_rows 的 `__VA_ARGS__,fftsAddr` 顺序完全一致。

#### F. PvDslPipelinePeer（L603-941）——双核 peer 窗口调度的实现本体

- **角色与宽度**（L648-679）：`role=core-cores`（0/1 两角色）；`half=(n+31)/32*16`（**32 对齐后折半，保证 16 列组不跨核**）；role0 持 [0,half)，role1 持 [half,n)；`pitch=own_width(+16)`——**role1 的行首留 16 float 给对方发来的 header**（L657-659）；`prefix=16`（role1）。
- **量级协商**（L690-761）：各核算 local_scale/local_total/local_power（分 4096 块 Abs+ReduceMax、16320 块归一、平方和），写 GM header 槽 +3072 处 `role*8`（L722-727），cross flag 4 汇合后互相读对侧 16 float（L730-741），`magnitude=max(scale0,scale1)`、`total=(sum0*ratio0²+sum1*ratio1²)*1.00001`（L735-759，**总平方和按缩放比折算，外补 1e-5 松弛**）。
- **panel 循环 + Exchange 协议**（L772-929）：
  - `header_issued/pending_ready` 两状态位（L770-771）；
  - L774-780：上一 panel 有 header 未清，先等 flag 7（pending_ready 时）与 flag 9；
  - L781-804：owner（panel 在哪半边）把 16 列当前消元态写 GM header（L788，`size 行 × 16 列、行距 pitch-16`），set flag 7；非 owner 也 set 7 再 wait 7，然后 DataCopyPad 拉回自己行首 16 列（L798，`destinationGap=pitch-16`）；双方 set flag 9（消费完成）。**flag 7/9 与手写 PeerWindowProducer::Exchange（pinv_pipeline.h L256-272）机制逐一对应**；
  - L805-808：pv_iota + pv_scale_indices 生成主元行偏移向量（`pitch*4` 字节步长）；
  - L810-867（包内主元消元，与手写 PivotProducer 同构）：Gather 出主元列（L812）、Abs、full 64/repeat + tail 两级 WholeReduceMax（L816-821）、**pv_even_max 0x5555 summary 归约**（L829）、pv_reduce_scalars 解码 best/chunk（L832）、`selected=(chunk/2)*64+pivot+(*(uint32_t*)&v_)`（L834，**位置从 float 槽走私**）、best≤1e-6 判败（L835-838）、行交换 permutation（L840-844）、records 表写主元号与倒数（L845-846，`panel*64+records`）、行消元 pv_mad_strided 按 255 行×64 列双循环（L857-861，**16320=255×64 常数在 DSL 版同样出现**）；
  - L869-907（压缩推进）：`drop=owner?block:0`、`next_owner` 判断、`next_pitch=max(16,new_prefix+new_width)`，用 pv_copy_ub_rows 把剩余行块平移到新 pitch（L889-893）、permutation 尾部平移（L894-902）；
  - L909-915：`if(panel) 等 flag 0/1`——**延后等待，让上一 panel 的记录写出与下一 panel 计算重叠**；records[32/33/34] 写 power/total/valid（L913-915）；
  - L916-923：role1 负责把 64 float 记录写 GM（L919，`S_MTE3` 保护），双方 set flag 0/1。
- **收尾**（L924-938）：等 flag 0/1 收尾、valid 写 `metadata+2048+core*8`（L933-937），**inverse 恒写 0.0（L934）**——peer 调度的 inverse_total 统计由外层 TryPeerFullPinv 汇总（见四.10）。

#### G. 绑定宏（L943-947）——27 号引用过的 pv_pipeline_rows 宏的完整上下文

```
L943: struct PvPipelineBuffers { GlobalTensor<float> inputTensor,outputTensor,workspaceTensor; };
L945: #define pv_pipeline_bind(d,a,b) PvPipelineBuffers pvPipelineBuffers{d,a,b}
L946: #define pv_pipeline_rows(d,a,b,...) PvDslPipelineRows((GM_ADDR)pvPipelineBuffers.inputTensor.GetPhyAddr(),(...outputTensor...),(...workspaceTensor...),__VA_ARGS__,fftsAddr)
L947: #define pv_pipeline_peer(d,a,b,...) PvDslPipelinePeer((...同上...),__VA_ARGS__,fftsAddr)
```

**机制解释（任务硬性要求）**：
1. DSL 端先把三张 GM 张量用 `pv_pipeline_bind(d,a,b)` 绑进一个栈上全局对象 pvPipelineBuffers（d=输入 A、a=输出 X、b=workspace W——**形参名 d,a,b 是 DSL 张量槽位名，不承担数据流**）；
2. 调 `pv_pipeline_rows(d,a,b, blocks, n, stride, all_batch, job, core, cores, window)` 时，**d,a,b 三个实参在展开体中被完全丢弃**（L946 只引用 pvPipelineBuffers 的三个成员），取而代之的是 bind 时存下的三张张量的物理地址；
3. `__VA_ARGS__` 原样透传 8 个标量参数，**fftsAddr 由宏尾部追加**（不是 DSL 端传的）；
4. 绑定时刻 = **宏展开时刻**：half_pipeline.h L756-759 先 `#undef pv_pipeline_rows/pv_pipeline_peer` 再 `#define` 指向别的实现，所以同名调用在不同 include 顺序下绑不同函数体——这正是 27 号三.1"宏重绑定实现同形不同核"推断的机制基础，本次在 common.h 侧证实。
5. `GetPhyAddr()` 而非 SetGlobalBuffer：DSL 生成的调用点没有 GlobalTensor 对象上下文，宏负责从张量句柄提取裸 GM_ADDR。

#### H. 四个单核模块（L953-2678）——双浮点 Gauss-Jordan 与 one-sided Jacobi 的 DSL 版

**PvDslAccurate（L953-1135）**——方阵 n≤m 精确档：
- L984-995：pad=8 对齐、width=pad*2、pitch=width+8（**+8 是对齐余量**）；UB 布局 matrix/low（双缓冲高/低分量，各 n*pitch）、bx/by/bu/bv（交换与 Normalize scratch）、red/prod/tmp；
- L996：`pv_arith_init`——整个 PvArithmetic 类在 pool 上初始化；
- L1001-1021：逐行载入（matrix 行内 [A|单位阵]，L1018 对角置 1.0）+ 求 magnitude；
- L1022-1043：**2 的幂防护**（L1026-1033 while 翻倍/减半，条件带 `power<1.701412e+38` FLT_MAX 上界）+ 求 total；
- L1044-1092：**主元消元主循环**——标量线性扫列找主元（L1050-1057，对照 compact 的位运算选元：这里 n 小，标量扫足够）、三段拷贝行交换（L1061-1071，经 bx/by 中转）、`pv_pair_normalize`（L1078，含 bu/bv scratch）+ 对其余行 `pv_pair_eliminate`（L1085）；
- L1093-1112：**验收**——inverse_total=‖A⁻¹‖_F²（L1094-1102）、`cutoff=max(sqrt(total)*rtol, atol/power)`（L1106-1109）、`8.100000e-01f <= (inverse_total*cutoff)*cutoff` 判败（**L1110：0.81=0.9²，证实 27 号"compact 档 0.81"阈值在模块层同样存在**）；
- L1113-1132：通过则逐行写 X（bx=high+low 双分量相加、1/power 缩放），每行五组硬事件保护（V_MTE3/S_MTE3/MTE3_V/MTE3_MTE2，L1118-1126——**写读之间全链路 flush，单核单块最保守的同步风格**）；
- L1131-1132：valid 写 accepted UB 槽 + S[job*32]。

**PvDslRectangular（L1137-1865）**——单核 one-sided Jacobi（fp32-pair，两档尝试）：
- L1208-1217：**head/basis 不对称翻倍**——head 用 `||`（翻到 ≥max(m,n)），basis 用 `&&`（翻到 ≥min(m,n)）；width=head+basis；UB 布局 20*width 个工作行 + sigma_low/retained 记录区（L1219-1220）+ **30 个 8-float 微张量**（w_a/w_d/w_h/w_tau/w_z/w_root/w_absolute/w_c/w_sn/w_ni/w_vv/w_v/w_cc/w_nj/w_uu/w_u/w_vij/w_rhs/w_factor/w_ov/w_ou/w_r1/w_r2…L1161-1204）——**全部是 PvWide 双浮点标量的 tensor 物化**（对照 B 节 ABI 注释）；
- L1225-1253：逐列载入（n≤m 时 DataCopyPad 按列步长 n-1 抽列，L1232；m<n 时整行），求 peak；
- L1254-1268：peak==0 直接零输出 valid；
- **两档 attempt 循环（L1278-1860）**：attempt0 = fp32 快档（orth=1e-6、sweeps≤40，L1329-1341），attempt1 = 双浮点精确档（orth=2e-13、sweeps≤120）；
- L1280-1325：初始化 [B|V] 双分量行（pool[0]=B 的高分量、pool[width]=B 的低分量、head+i 槽放单位阵位 L1304），写 GM W 双缓冲（L1311/L1320，`job*min(m,n)*width*2` 的两半）；
- L1335-1506（Jacobi sweep）：读 p、q 行双分量（4 次 pv_load_rows L1347-1372），三个 pv_pair_dot 求 a/d/h（L1374-1376）、`pv_root(a*d)` 得 norm_product（L1377），正交判据 `(orth*norm_product) < |h|`（L1379）；不满足则算 tau/z/c/sn（L1380-1412，**w_tau 大于 1e8 时走 z=0.5/tau 稳定分支 L1384-1387**）；attempt>0 用 pv_pair_scale/pv_pair_add 双浮点旋转（L1413-1437），attempt==0 用纯 fp32 Muls/Add（L1438-1468）；每次旋转后 p、q 行**立即写 GM 再立即读回**（L1421-1500）——单核版把 GM 当寄存器用，每对旋转 4 写 4 读（【结构性推断：UB 面板池宽度不够同时驻留全部行，生成器选择"GM 物化+逐对重读"】）；
- L1507-1546（奇异值）：逐 i 读回双分量行，pv_pair_cert_dot（**三分量认证点积**）求 σ（L1526-1530，高分量写 width*20 区、低分量写 sigma_low 区），cutoff=max(atol/power, rtol*maximum)（L1534），retained 表置位（L1535-1546）；
- L1549-1680（认证度量）：逐 (i,j) 对算 V 的 Gram 矩阵偏差（w_vv、w_ov，L1588-1601）、U 的 Gram 偏差（w_cc/w_uu/w_ou，L1602-1619）、被丢弃方向的上界 discarded_gram（L1620-1626）、残差 r1/r2（L1658-1679）；
- **L1686-1757（认证判据 Certify 的 DSL 版）**：
  - L1697-1701：**γ 常数硬编码**——`dot_gamma0=1.136868e-13+1.694066e-21*(head_depth+4)` 等；**1.136868e-13=2⁻⁴³、2.842171e-14=2⁻⁴⁵、1.694066e-21=2⁻⁶⁹**【实测换算】；手写版 pinv_rect.h L294-295 注释说"error factors use the 2^-48 unit"并用常量组合（见 1.4 节）——同一误差模型两种物化；
  - L1702-1705：γ→γ/(1-γ)*1.001 放大；
  - L1712：eta_v/eta_u（Gram 缺陷）< 0.25 双门；
  - L1723-1755：basis_denominator>0 → norm 重估 → discarded/delta 累积 → **分离 retained/discarded 的奇异值区间 [lower,upper] 与 [smallest, discarded_upper]** → Lipschitz=1/(s*(s-d)) → error 上界（L1751）；certified 三出口（rank==0 / rank==cols / 一般）。
- L1759-1843（输出与预算）：X 行 = Σ retained σ_i·(v_i 行元素)/σ_i²（L1795-1812，w_factor=position 元素/σ²），双分量各 1/power 缩放后相加（L1814-1817），**逐元素 bound<=budget 预算检查**（L1820-1827：bound=error+5.960465e-08*|v|，budget=(1e-4+1e-4|v|)*0.999——**5.960465e-08=2⁻²⁴，fp32 单步乘的单位舍入**）；
- L1844-1860：两档都失败 → **写 0/0=NaN**（pv_fill 0 后 pv_div 自除，L1845-1848），注释级别的意图由 pinv_rect.h L395 印证："An uncertified result is visible to the normal finite-output check"。

**PvDslResidentAccurate（L1867-2047）**：与 PvDslAccurate 逐段同构（差异：UB 缩到 82208、结果经 module_status 引用返回而非 GM S 张量，L2044）。**Resident 版存在的意义【结构性推断】：作为"常驻"子模块被外层调度内联调用，省一次 kernel 启动**。

**PvDslResidentRectangular（L2049-2678）**：与 PvDslRectangular 逐段同构，**关键差异**：UB 只有 79680 字节（L2059），pool 只切 3296 float（L2066），其余给 **resident_work=16384 float**（L2069，@13216 字节偏移）——[B|V] 全部行驻留 UB（L2218-2220 写入），sweep 内全部 pv_copy UB↔UB（L2242-2258），**消掉了 non-resident 版每对旋转的 8 次 GM 往返**。这就是同一算法"UB 够/不够"两种物化的对照样本。

#### I. 模块绑定宏（L2680-2686）与杂项（L2688-2741）

- pv_module_bind（L2682）同 pv_pipeline_bind；pv_module_accurate/rectangular（L2683-2684）多绑一个 S 张量（第 4 参数 `d.GetPhyAddr()`——**宏的第 1 形参 d 这次是状态输出张量**，与 pipeline 宏的槽位语义不同，见四.1）；pv_module_resident_*（L2685-2686）绑 `status` 引用。
- copy_ub_to_ub 模板（L2690-2706）：同型 DataCopy、float↔half/int16/int8/int32 走 Cast（float 目标用 CAST_NONE，其余 CAST_RINT，L2701-2703）。
- **lv_*/ns_/sr_/pf_/li_* 原语**（L2711-2741）：lv_abs_nomask/lv_scale_nomask/lv_mad_nomask（L2712-2714）——**Masked=false 的 no-mask 版本**（省 mask 寄存器写）；ns_sum（L2718）——`SetMaskCount()+SetVectorMask+vcadd`（**直接调内建 vcadd，绕过 C++ API**，用完 SetMaskNorm+ResetMask 恢复）；sr_max（L2720）——WholeReduceMax 带 `ORDER_ONLY_VALUE`（**只要值不要索引，省索引编码**）；pf_shift/pf_indices（L2734-2735）——整型通道偏移生成；li_abs_packed/li_scale_rows（L2739-2740）——packed 行 Abs/缩放。

### 1.2 pinv_pipeline.h（408 行）——手写行流水层（PivotProducer / PipelineRows / PeerWindowProducer）

#### PivotProducer（L6-113）
- Init（L16-24）：显式成员张量（对照 DSL 的扁平 pool），UB 总量 `n*k+4096+10*k+2*wide+64+(n+15)/16*64` float（L18）——**手写类给每块独立命名，DSL 版给偏移链**，同一分配策略的两种表达。
- Run（L25-112）：
  - L27-47：整矩阵载入（一次 DataCopyPad 全 n×k）→ 量级防护（**valid=scale>=0.1f 且 < kScaleLimit，L38**；2 的幂用 while 翻倍/减半，L39——**手写版没有用 27 号 compact 档的位运算取幂**，两者并存）→ 归一（16320 分块 L40）→ total。
  - L51-99（panel 循环）：主元选择 machinery（L53-84）：CreateVecIndex+Muls 生成行偏移（L53）；Gather 主元列（L57）；**full 64/repeat + tail 两级 WholeReduceMax**（L60-61）；**0x5555 偶数 lane summary**（L62-63）；GetReduceRepeatMaxMinSpr 解码 repeat 序号（L64-66，`chunk=(*reinterpret_cast<uint32_t*>(&bits))/2`）；best≤1e-6 判败（L67）；行交换 perm（L69-71）；records 写主元号/倒数（L72-73）；消元 scratch=Muls(-(1/divisor))（L76-77）、Brcb 展开（L78）、**MulAddDst 按 64 列步进消行**（L79-82，`{1,1,0,pitch/8,0,1}` 与 pv_gj_update 同参）；行块压缩 DataCopy（L86-92）、permutation 尾部平移（L93-97）。
  - **L100 注释（人写原话）："两个标记分别保护主元元数据和主元数据包；延后等待以重叠下一面板。"** L101：`if(first){CrossCoreWaitFlag(0);CrossCoreWaitFlag(1);}`——先算后等，panel 记录写出（L102-106）与下一 panel 主元搜索重叠。DSL 版对应 L909-912（PvDslPipelinePeer）。
  - L107-108：flag 0/1 收尾等待。

#### PipelineRows（L114-216）
与 PvDslPipelineRows 逐机制对应（Init L125-145 分区完全同名：a/packets/out/factors/meta/norms/v/prod/acc/tmp/red/rowIndices/packetIndices/mapping），差异仅在：
- L137：work 指针按 batch 偏移 `batch*n*stride`；
- L143-144：rowIndices/packetIndices 标量预填（与 DSL L416-428 同）；
- Run（L146-215）：panel 循环、meta.GetValue(34)>0.5 判 valid（L154）、norms 写负行号（L162）、packet 写出/读回/消元（L160-197，**liveBegin/liveLimit 同款 L192-193**）、收尾 mapping/残差/写 X（L201-213）。**手写版与 DSL 版行号级对照成立**——27 号"half_pipeline 与 peer_tiles 完全同构"的更深一层：**DSL 版就是手写版的生成式重排**。

#### TryPipelinePinv（L217-239）——流水档总入口
- L218：`groupSize=all/data.batch; workers=groupSize-1`——**每组最后 1 个核做 PivotProducer**（L221），其余 PipelineRows（L222）；
- L223-224：各核把 valid/inverse 写 8-float 状态槽（`kGroupStatus+core*8`）后 **SyncAll**；
- L226-237（逐 batch 验收）：读 groupSize*8 状态（L228）、inverse_total 求和（L230）、power/total 读 records[32/33]（L232）、sqrt 求 ‖A‖（L233-234）、`cutoff=max(sqrt(total)*rtol, atol/power)`（L235）、**`inverseTotal>0 && inverseTotal*cutoff²<kGapGateSquared && total*inverseTotal<kDirectConditionLimit`**（L236）——**27 号推断的"81 与 3.6e9 流水档专属阈值"在此处实现为命名常量 kGapGateSquared/kDirectConditionLimit**（数值在 pinv_cube_residual.h，本轮未读；但 gate 结构与 compact 0.81 的差异已证实：流水档门限松弛 + 条件数硬顶双门）。

#### PeerWindowProducer（L244-382）——手写双核 peer（TryPeerFullPinv 用）
- Drain/Exchange（L253-272）：与 PvDslPipelinePeer 的 header_issued/pending_ready 协议（common.h L774-780/L781-804）**逐一对应**——flag 7=header 数据、flag 9=消费完成、pendingReady 记"我写完但没确认"；
- Init（L275-289）：`window=data.local; frontHalf=(window+31)/32*16; trailHalf=(trailing+31)/32*16`（L277）——**窗口内/外各自 32 对齐折半**；capacity=max(n*pitch, trailing*(16+laterWidth))（L280）；header 指 workspace+MetadataOffset+3072（L288，与 DSL 版 +3072 一致）；
- Run（L290-381）：载入半窗（L293-295）、量级协商写 header[role*8]（L310-317，flag 4/5）、窗口切换 first==window 时 flag 3/2/4 + 从 stage 按 perm 装载尾窗（L325-336）、Exchange（L339）、包内主元消元（L341-363，**255 行上限双循环 L357-361**）、压缩（L364-373）、延后等 flag 0/1 + role1 写记录（L375-378）。

#### TryPeerFullPinv（L383-405）
- L384：`workers=groupSize-2`——**最后 2 个核做 PeerWindowProducer（role=core-workers ∈{0,1}，L387）**；证实 27 号"最后 2 个 bid 槽做 Selector"。
- L387：`producerData.local=data.cols`——**把 window 改成 n（全量窗）复用 Window 族代码跑全程**，即"peer 全量档"= 窗口档退化窗口=n；
- L390-403：验收与 TryPipelinePinv L224-237 逐行相同（含同一对 gate 常量）。

### 1.3 pinv_window_pipeline.h（321 行）——窗口流水层（WindowPivotProducer / WindowPipelineRows / TryWindowPipelinePinv）

#### WindowPivotProducer（L6-148）
- Init（L16-28）：capacity=max(n*window, trailing*trailingPitch)（L20）——**两阶段共用一块池（窗口阶段 n*window，尾窗阶段 trailing 行×trailingPitch 列）**；
- Run（L29-147）：
  - L34-54：**全量量级探测流式做**（4096 块搬一段算一段，Abs+ReduceMax / Muls+Mul+ReduceSum——对照 PipelineRows 是先整载后探测：** producer 手上有大池 UB，rows 侧没有**）；
  - L55-62：窗口列载入（DataCopyPad 步长 n-window 抽列）；
  - L67-81：**first==window 切换点**——flag 3/2 + 从 stage 按 perm 逐行装尾窗（L72-79，`stage[original*k+window]`）+ flag 4；**stage 是 PivotProducer 在 packet 区的遗留**（对照 PvDslPipelineRows L547-548 的窗口写出）；
  - L82-134：包内主元消元（与 PivotProducer L53-99 同构，255 行上限 L111-114）、压缩（L119-133，`first+block!=window` 才压缩——**切窗那轮不压**）；
  - L135 注释（**与 pinv_pipeline.h L100 逐字相同的人写注释**）+L136 延后等待。

#### WindowPipelineRows（L149-266）
与 PipelineRows 同构，差异：
- L237-248：`first+rows==window` 时 **flag 3 → 把本核行带尾窗列写 stage（L241-244，`work[(core+row*cores)*k+window]`）→ flag 2 → flag 4**——与 WindowPivotProducer L67-81 的切换点配对；**这就是 25 号 dsl_window 四变体与 27 号 half_pipeline 里"窗口推进三 flag"的手写原型**（DSL 版 PvDslPipelineRows L540-556）。

#### TryWindowPipelinePinv（L267-320）——三态门总入口
- L268：workers=groupSize-1（1 个 WindowPivotProducer）；
- L278-317（逐 batch）：
  - L283-284：sound=各核 valid；
  - L291-293：`sound && inverseTotal>0 && inverseTotal*cutoff²<kGapGateSquared` → **accepted 置位（返回值低位）**；
  - L294-296：否则 `sound && total*inverseTotal<kRefineConditionLimit && owned*k<=8*(k+k) && data.inverseTile*data.stride>=owned*8 && 2*all*k<=data.cols*data.stride` → **prepared 置位（返回值高 4 位）**——**五条件精化门（UB 面积、行距、GM 体积）**；
  - L297-308：prepared 时**当场把已写出的 X 行 ×power 还原**（DataCopyPad 读回→Muls→写回，逐 physical 核行带分摊）——为精化层提供"未除 power 的原始解"；
  - L310-315：physical==0 把 total/inverseTotal/power 写 metadata[kPrepared]。
- **L319：`return accepted|(prepared<<4)`——kernel 返回值即 tiling 决策位图**（【结构性推断：外层 host/下一 kernel 按此分派 RefineResident】）。

### 1.4 pinv_rect.h（404 行）——手写矩形精确档（RectPinv 类）

- **文件头注释（L6-7）原话**："Direct one-sided Jacobi for B=A (tall) or B=A^T (wide). Each GM row holds a column of B followed by the corresponding column of V."——**GM 行布局 = B 的列 ‖ V 的列，high/low 双 GM 缓冲**。
- **L19：`#include "pinv_wide.h"` 在类体内**——把 PvWide/Plus/Minus/Times/Divide 等注入为成员（四.8）。
- Init（L358-370）：head=RectAxis(rows)、basis=RectAxis(cols)、width=RectWidth、RectLocalFloats（全部来自 pinv_cube_residual.h）；UB 17+8 张量手工切分（L362-367）；**high/low 两个 GlobalTensor 都指 workspace**（L369），Process 里每 batch 重绑偏移（L374-375：`batch*2*cols*width` 与 `+cols*width` 两半）。
- Original（L43-58）：从输入矩阵抽第 column 列（m≥n 时 DataCopyPad 步长 n-1 抽列 + **标量循环转置** L47-51；m<n 时整行）；×1/power 归一（L57）。
- Solve<PRECISE>（L199-240）：模板参数编译期选择——PRECISE 走 Scale/PairAdd 双浮点旋转（L223-227），否则 fp32 Muls/Add（L228-234）；**sweep 上限 constexpr 三元（L205-206）：kRectRobustSweeps/kJacobiSweeps、kRectWideOrthogonality/kFp32Orthogonality**——与 DSL 版 attempt 双档（common.h L1329-1342）同一设计的模板物化；每对旋转后 Row(p) 重读（L235）。
- **Certify（L242-329）**：与 PvDslRectangular L1686-1757 **数学同构但常数体系不同**——手写版用常量族组合（L296-300）：
  ```
  dotGamma = kRectPairRoundOps*kWideRoundoff + kRectOpFactor*(headDepth+kRectDotOverhead)*kTripleRoundoff
  ```
  注释（L294-295）原话："TwoSum reduction depth, normalization, and sequential matrix accumulation have different operation counts. Their error factors use the 2^-48 unit."——**DSL 版的硬编码 2⁻⁴³/2⁻⁴⁵/2⁻⁶⁹ 就是这些 (ops×2⁻⁴⁸) 组合在具体 (head,basis,m,n) 下数值代入后的结果**【结构性推断：生成器把符号界数值化了】。
- Emit（L330-356）：X 行组装（retained 过滤 L335、factor=行元素/σ² L336-338）、双分量合成（L342-343）、**逐元素 bound/budget 预算**（L344-349，用 kOutputAtol/kOutputRtol 常量族，与 DSL 版 L1820-1827 的硬编码 1e-4/0.999 同式）。
- **Process（L371-403）**——三步阶梯：
  - L377-390：peak 探测 + 2 的幂（peak==0 直接零输出 L381-388）；
  - L391：`Solve<false>(); if(Certify(error)&&Emit(error))continue;`；
  - L393-394：`Solve<true>(); if(Certify&&Emit)continue;`；
  - L395-401：**全败写 NaN**——注释原话："An uncertified result is visible to the normal finite-output check."（**证实 DSL 版 L1844-1860 的意图**）。

### 1.5 pinv_refinement.h（326 行）——迭代精化层（RefineResident）

- **签名（L36-42）**：`RefineResident(b, offset, power, total, inverseTotal, meta, certify, cutoff, inResult?)`——后两个参数在 CUBE+WINDOW 组合下多一个 inResult（**解已在 result 里，可跳过重写**，L57-68 条件编译块）。
- **scratch 保存/恢复**（L46-51、L324）：savedCalc[8]/savedU/V/H/L/savedTile——**精化层借用主消元层的 scratch，进出全恢复**；`InstallRefinePacking((cols+cores-1)/cores)`（L50）**会改写 t.inverseTile**（repacked），savedTile 恢复（四.9）。
- **载入原矩阵**（L69-72）：`Load(cache[row*r8], input[offset+(core+row*cores)*t.n], t.n)`——cache 里是 1/power 归一后的 A。
- **tileHigh/tileLow 初始化为单位阵**（L73-75）：`tileHigh[row*r8+core+row*cores]=1.0`——**残差用 I−A·X 布局，X 以行带方式分核**。
- **span 批量化（L76-83，人写注释两段原话）**：
  ```
  L76-77: "The inverse rows are read once per column; batching the reads turns t.cols single-row transfers (each with its own pipeline flush) into t.cols/span of them."
  L84-87: "The factor column is gathered and expanded on the vector pipe. Reading those factors with the scalar unit cost one UB access per owned row per column plus the pipeline flush that made the access legal, which profiling showed to be a third of this kernel's time."
  ```
  ——**profiling 实测：标量通道读因子列占全 kernel 1/3 时间**，这是 cachedFactors 优化的依据（三.8）。
- **cachedFactors（L96-150）**：条件 `batchedSplit && t.inverseTile>=owned && sourceSpan*prepRows<=r8 && sourceSpan*prepRows*8<=t.inverseTile*r8`（L96-97）；满足时 prepIndices 预填（L100-107）、每列块一次 Gather+**Dekker split 三路 Brcb**（fullFactors/highFactors/lowFactors，L142-149）——把 per-column 的 Gather+Brcb 折成 per-span 一次。
- **batchedSplit（L92、L151-167）**：`r8%64==0 && t.inverseTile>1` 时整块 Dekker split（L153-156 四条向量指令），否则逐行 split（L163-166）。
- **主消元循环**（L131-183）：span 块读 X（DataCopyPad L135-139）、cachedFactors 走 RefineBroadcastEliminateFixed（L173，`(k&7)==7 || k+1==t.cols` 的 consumed 语义**与行流水 live_begin 同源**）、否则逐 tile Gather+RefineBroadcastEliminate（L175-180）。
- **残差与范数**（L188-201）：tileHigh+=tileLow 后写 residual GM（L191-193）；重读 result 得当前 X（L194）；平方和写 normWork 两区（L197-201：`normWork[core*r8]`=残差平方和、`normWork[(cores+core)*r8]`=X 平方和）+ SyncAll。
- **Cube 残差分支（L108-127）**：`t.cols==r8 && r8%32==0 && owned<=8 && total/inverseTotal<1e20` 时 `PinvCubeBuildResidual`（L119-120）造残差并算 `cubeQuantizationBound=deltaA*inverseNorm+deltaX*inputNorm+deltaA*deltaX`（L121-123）——**cube 路径的量化误差并入认证界**。
- **跨核范数归约**（L203-232）：cubeResidual 且面积够时**树形归约**（L206-221，每核一片 normWidth，`rows=(rows+1)/2` 折半 Add），否则逐 peer 串行加（L225-230）；`rf=Root(Σ残差平方)*kNormSlack`（L235）。
- **修正项与认证常数（L237-244）**：`gd=(r8%64==0?128:64)*t.cols*unit*unit`、`gamma=2*t.cols*unit/(1-2*t.cols*unit)`、`er=gd*af*yf+4*unit*rf(+cubeQuantizationBound)`、`denominator=1-rf-er`（≤0 直接失败 L245）——**修正步的误差界**。
- **修正解**（L253-283）：X 修正 = X − 残差·A 的低阶补偿（PinvCubeCorrect L258 或 MulAddDst 循环 L262-283）。
- **逐行认证（L295-309）**：`ct=cn+gamma*yn*rf+yn*er`、`x=gather*(gamma*yn+ct/denominator)+output*(yn+ct/denominator)+…`、减 `outputRtol*|tileHigh|+outputAtol*power` 后 ReduceMax≤0（L304）——**与 DSL 版 L1820-1827 同式**；cubeResidual 且 r8%64==0 && owned≤8 时走 **CertifyCubeRefinement 向量化版**（L12-33：整池 bound/threshold 两条 MulAddDst 广播 L22-25、ReduceMax 一次判 L30）。
- **汇总写回**（L310-325）：correctedTotal/valid 写 meta[core*8]、SyncAll 后跨核汇总（L311-315）；`correctedTotal*scaledCutoff²<kGapGateSquared` 终检（L317）；**通过则把 tileHigh×1/power 写 result**（L320-323）；RestoreScratch + SyncAll（L324-325）。

---

## 二、好在哪里

1. **三级精度阶梯有认证背书，不是盲升级**（PvDslRectangular L1278 attempt 双档 / pinv_rect.h Process L391-394 / RectPinv Solve<PRECISE> 模板 L199-240）：fp32 快档失败不是简单重跑，而是先用认证度量（Gram 缺陷 eta<0.25、retained/discarded 奇异值区间分离、Lipschitz error 上界）**证明**该档解是否可信；可信就不付双浮点的代价。
2. **认证先于输出，输出有逐元素预算**（PvDslRectangular L1820-1827 / pinv_rect.h L344-349 / pinv_refinement.h L295-309）：error 上界 + `bound=error+2⁻²⁴|v|` vs `budget=(1e-4+1e-4|v|)·0.999` 的逐元素检查——把"我算的数每个都进了误差预算"变成机器可验证的断言。
3. **失败的输出是 NaN 不是垃圾**（PvDslRectangular L1845-1848 / pinv_rect.h L395-401）：0/0 触发框架级有限性检查兜底，注释直说设计意图——**认证链断了也不让坏数据流出去**。
4. **主元搜索全向量化到 3 条归约**（pinv_pipeline.h L59-63 / pinv_window_pipeline.h L89-93 / common.h L816-834）：full 64/repeat WholeReduceMax → tail WholeReduceMax → 0x5555 偶数 lane summary → GetReduceRepeatMaxMinSpr 走私位置。位置解法尤其巧：**repeat 序号藏在 float 返回值里，union 解码**（L64-66、common.h L38、L832-834）。
5. **行号复用为数据**（PvDslPipelineRows L473/L563-566 / pinv_pipeline.h L162/L201）：排序信息以负数写进 norms 向量，收尾 `*4-4` 折成 Gather 字节偏移——不占额外 UB。
6. **panel 记录表 64 float 是生产者/消费者的唯一契约**（pinv_pipeline.h L102-106 ↔ common.h L443-451）：[0..15] 主元号/[16..31] 倒数/[32] power/[33] total/[34] valid，五个调度共享同一布局——契约一处定义处处复用。
7. **延后等待重叠下一面板**（pinv_pipeline.h L100-101 / pinv_window_pipeline.h L135-136 / common.h L909-912）：`if(first){Wait(0);Wait(1);}` 放在计算之后——两个手写文件里**逐字相同的人写注释**证明这是刻意设计而非巧合。
8. **GM 往返按 profiling 数据消除**（pinv_refinement.h L76-87 注释给出实测：标量读因子占 1/3 时间）：span 批读（t.cols 次单行 → t.cols/span 次）+ cachedFactors（per-column Gather+Brcb → per-span 三路 Brcb）——**优化决策写明依据**，不是拍脑袋。
9. **三态门把"要不要精化"下放到 device**（pinv_window_pipeline.h L278-319）：accepted/prepared 位图从 kernel 返回值出来，prepared 分支当场还原 ×power 并写 kPrepared 元数据——精化层不必重算任何量。
10. **常驻变体用 UB 换 GM 往返**（PvDslResidentRectangular L2069 resident_work 16384 float vs L2218-2220 全 UB 旋转）：同算法两种物化，UB 够就把 [B|V] 全驻留，sweep 内零 GM。

---

## 三、不容易想到的

1. **uint64 寄存器当两个 fp32 用**（common.h L60-63）：无 fp64 硬件上双浮点的寄存器表达；`volatile float` 全程强制落内存防编译器吃掉补偿项（L68-71）。
2. **4097=2^12+1 的 Dekker split 用在 fp32 上**（L77/L144/L159，手写版 pinv_rect.h L72 的 kSplitFactor）：float 侧 split 常数与 double 侧不同（double 用 134217729=2^27+1），照抄教科书 double 版会在 fp32 上炸精度。
3. **位置信息从 float 槽走私**（common.h L38 / L832-834 / pinv_pipeline.h L64-66）：GetReduceRepeatMaxMinSpr 的 bits 是 float，`*(uint32_t*)&bits` reinterpret 成整数——绕开"V 管道归约结果的位置没法直接回标量"的问题。
4. **0x5555 偶数 lane 掩码**（common.h L347 / pinv_pipeline.h L62 / pinv_window_pipeline.h L92）：WholeReduceMax 每 64 元素段在 uint64 mask 占 2 bit，多段结果的"再归约"取 `0x5555&((1<<count*2)-1)` 只读每段第一槽——两级归约的位图语法。
5. **pairwise TwoSum 树**（common.h L171-179）：Dot 的归约不是朴素累加，每层把乘积误差 e 与 p 成对下传——这是后面 γ 常数能写成 `ops×2⁻⁴⁸` 的结构前提（pinv_rect.h L294-295 注释明说）。
6. **DSL 版 γ 常数是手写符号界的数值代入**：PvDslRectangular L1697-1701 硬编码 1.136868e-13（=2⁻⁴³）、2.842171e-14（=2⁻⁴⁵）、1.694066e-21（=2⁻⁶⁹）【实测换算】，而手写版 pinv_rect.h L296-300 是 `kRectOpFactor*(depth+kRectDotOverhead)*kTripleRoundoff` 符号组合——**生成器在编译期把符号界算成数**，手写版保留符号以便改参。
7. **peer 版 pitch 前缀设计**（common.h L656-659/L672-675）：role1 行首留 16 float 收 header，role0 不留——两核同布局异偏移，Exchange 时 DataCopyPad 的 sourceGap/destinationGap 正好互补（L788 写 `pitch-16` / L798 读 `pitch-16`）。
8. **set/wait 对称配对防 flag 重用竞争**（common.h L789-795 / pinv_pipeline.h L261-265）：非 owner 也 set 7 再 wait 7——把"数据就绪"信号变成双方都过的一次性闸门，下一轮复用 flag 7 不会撞上未消费的旧信号。
9. **kernel 返回值当 tiling 位图**（pinv_window_pipeline.h L319 `return accepted|(prepared<<4)`）：把 host 端分派决策做成 device 端返回值，host 不用再读 workspace 判断。
10. **Resident 版用引用传状态**（common.h L1867/L2049 `int32_t &module_status` / L2044、L2675）：状态经 C++ 引用回外层，不用 GM S 张量——**为被内联进别的 kernel 的调用形态准备**（对照 non-resident 版 L1132 写 S[job*32]）。
11. **no-mask 原语与 SetMaskCount 直调**（common.h L2712-2714/L2718-2720）：lv_* 系列省 mask 写；ns_sum 直接内建 vcadd + SetVectorMask——**同文件里三代 API 并存**（高层 API→no-mask 模板→内建指令），按热点逐级下沉。
12. **精化层借用主层 scratch 全恢复**（pinv_refinement.h L46-51/L188-190/L324）：savedCalc/savedU/V/H/L/savedTile 六组保存——精化是"寄生"在主消元 kernel 里的第二阶段，scratch 复用是省 UB 的唯一途径。

---

## 四、容易想错的

1. **pv_pipeline_bind 与 pv_module_bind 的第 1 参 d 语义不同**：pv_pipeline_bind 的 d=输入 A（L945 绑 inputTensor）；pv_module_accurate 的第 1 形参 d 却是**状态输出张量 S**（L2683 `(GM_ADDR)d.GetPhyAddr()` 在第 4 位），pv_module_bind 绑的 d 是 inputTensor（L2682）。同名形参两种含义，照一个理解另一个会绑反。
2. **pv_pipeline_rows(d,a,b,...) 的 d,a,b 实参被完全丢弃**（L946）：只用 pvPipelineBuffers 成员。以为"传 tensor 就进去了"会找不到数据流——数据流在 bind 时刻已固化。
3. **fftsAddr 是宏追加的**（L946-947）：数 PvDslPipelineRows 实参（L358 共 12 个）时末位不是 DSL 端给的。
4. **window==0 与 window>0 是两个语义**（common.h L434-436 window_end=n、L452-458 packet_begin 恒 0、L540-556 跳过窗口交换）：window==0 不是"窗口大小 0"，是**全量直写 packet 区 + 永不切窗**——证实 27 号四.4（HalfRows L129-135 同款 condval 在 DSL 版 L452-458 同样存在）。
5. **PvDslAccurate 的 pitch=width+8**（L986）：+8 是对齐余量不是宽度的组成；照 width 算行距会少 8。
6. **head/basis 的翻倍条件不对称**（common.h L1210-1217）：head 用 `||`（≥max(m,n)），basis 用 `&&`（≥min(m,n)）——照"都翻到同一上限"理解会算错 width。
7. **流水档 gate 常量不在此文件**（pinv_pipeline.h L236/L402 与 pinv_window_pipeline.h L292-294 的 kGapGateSquared/kDirectConditionLimit/kRefineConditionLimit）：数值在 pinv_cube_residual.h。照 compact 档 0.81 套用会错 100 倍（81=9²，27 号已推断，本轮证实 gate 结构：流水档=inverseTotal·cutoff²<81 **且** total·inverseTotal<3.6e9 双门，窗口档再加 kRefineConditionLimit 第三档进精化 L294）。
8. **pinv_rect.h L19 `#include "pinv_wide.h"` 在类体内**：Wide/Plus/Times/RootPair 等是**成员**，照普通头文件理解会"找不到定义"。
9. **RefineResident 会改写 t.inverseTile**（pinv_refinement.h L50-51 InstallRefinePacking）：t 看似只读 tiling，实际精化期间被重打包，退出时 RestoreScratch 恢复（L324）——照"常量"用会读到中间态。
10. **PvDslPipelinePeer 收尾 inverse 恒写 0**（common.h L934）：peer 调度的 inverse_total 由 TryPeerFullPinv 从各核状态槽汇总（pinv_pipeline.h L396）——照 PvDslPipelineRows 的写 inverse 语义（L594）读 peer 的槽会读到恒 0。
11. **手写量级防护有两套取幂**：PipelineRows/PivotProducer 用 while 翻倍/减半（pinv_pipeline.h L39/L303/L318-319），compact 档用位运算 `(bits+0x7FFFFF)&0x7F800000`（27 号 L43 引）——两套并存，照一套理解另一处会找不到"该有的位运算"。
12. **WindowPivotProducer 的量级探测是流式的**（pinv_window_pipeline.h L34-54 搬一段算一段）而 PipelineRows 是整载后探测（pinv_pipeline.h L33-46）——不是风格差异：producer 手上有大池 UB 可整载，rows 侧池被行带占满只能流式【结构性推断：池容量约束决定写法】。
13. **27 号七条【结构性推断】的证实/证伪汇总**（本文档的独特任务）：
    | 27 号推断 | 本轮结论 |
    |---|---|
    | half_pipeline.h L756-759 重绑 pv_pipeline_rows/pv_pipeline_peer → common.h L946-947 的 PvDslPipelineRows/PvDslPipelinePeer | **证实**：L946-947 逐字符存在，PvDslPipelineRows 本体 L358-601、Peer 本体 L603-941；宏展开机制（bind→GetPhyAddr→__VA_ARGS__→追加 fftsAddr）见 1.1.G |
    | 流水档阈值 81 与 3.6e9 专属，compact 档 0.81 | **证实**：0.81 在 common.h L1110（PvDslAccurate）原样出现；81/3.6e9 在手写层实现为 kGapGateSquared/kDirectConditionLimit（pinv_pipeline.h L236/L402），窗口档再加 kRefineConditionLimit（L294） |
    | "最后 2 个 bid 槽做 Selector" | **证实**：TryPeerFullPinv workers=groupSize-2、core>=workers→PeerWindowProducer role=core-workers（pinv_pipeline.h L384-387）；DSL 版 role=core-cores（common.h L648） |
    | records 布局 +32 power/+33 total/+34 valid | **证实**：手写写端 pinv_pipeline.h L103；DSL 读端 common.h L448-451、DSL 写端 L913-915 |
    | HalfRows 行号复用为数据（L150/L253-257） | **证实**：DSL 版同机制 common.h L473（写负行号）/L563-566（折字节偏移） |
    | window==0 全量直写 | **证实**：common.h L452-458 condval |
    | "两个标记延后等待重叠下一面板"（27 号引为 HalfRows 行为） | **证实且升级**：手写层 L100-101 有**逐字人写注释**，DSL 层 L909-912 同结构——该设计是引擎层的刻意决策，不是调度层局部技巧 |

---

## 五、与我方对照

以 06 号（我方 snnu_致远队 v154）为基准：

1. **精度阶梯**：我方 SwiGLU 是逐元素算子无此需求，但**认证式验收的思想可整体移植**——我方 v154 的 T7/T8 家族验收靠容差比较与真机回归；对方的"Gram 缺陷 + 奇异值区间分离 + Lipschitz 上界 → 逐元素预算"是**可证明正确性**的验收（pinv_rect.h L242-329）。凡我方做数值敏感路径（如将来的 GEMM 累加链），此模式值得整段照搬。
2. **NaN 兜底出口**：对方认证失败写 0/0（pinv_rect.h L396），把"坏结果"显式交给框架有限性检查；我方失败路径多为回退旧实现——**显式投毒 + 框架兜底**是更防呆的双保险。
3. **主元搜索向量化三件套**：`full 64/repeat + tail 两级 WholeReduceMax`、`0x5555 偶数 lane summary`、`GetReduceRepeatMaxMinSpr 位置走私`（pinv_pipeline.h L59-66）——27 号已建议移植前两件，本轮补充第三件（float 槽 union 解码位置）在 reduction 需要"值+位置"时同样通用。
4. **延后等待模板**：`if(first){Wait;}` 后置 + 人写注释（pinv_pipeline.h L100-101）——我方跨核协调靠 SetFlag/Atomic（06 号），缺这种"计算与上一轮同步重叠"的流水化 sync；可作 AIV 分工的标准 pattern。
5. **span 批量化以 profiling 为据**（pinv_refinement.h L76-87）：对方先实测（标量读因子占 1/3 时间）再改结构（cachedFactors 三路 Brcb）——我方 v143 的盲雷达反推属于"先定形状"，**优化决策附实测数据**这一环是我方注释文化里缺的。
6. **GM 往返两种物化**（ResidentRectangular L2069 vs Rectangular L1311-1500）：我方 v154 对 UB 池的用法是固定分区（t8Band_/workBlk_），对方演示了"同一算法按 UB 容量两套内存布局"——对将来做 d 更大的 SwiGLU 变体有直接参考价值。
7. **kernel 返回值当 tiling 位图**（pinv_window_pipeline.h L319）：我方 tiling 决策全在 host 端 tiling 函数；对方把"可接受/可精化"判断下放 device、host 只消费位图——两阶段 kernel（消元→精化）的衔接成本显著降低。
8. **可读性代价（同 27 号五.5 的延续）**：本轮 5 个文件里，手写三件（pinv_pipeline/window_pipeline/rect/refinement）注释密度尚可（L100/L135/L76-87/L294-295/L395 共 5 处人写注释全在关键决策点）；DSL 四段（common.h L358-2678）**零注释**、全部 condval + 扁平偏移 + 30 个 w_* 微张量——**"手写层留决策注释、生成层零注释"的分工**本身值得学：注释放在人改得动的地方。
