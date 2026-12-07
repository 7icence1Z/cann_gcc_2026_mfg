# 56 · glujvp 族 10 份公开实现逐行对照注释

> 范围：S5 `glujvp` 9 份 + S5 `glujvp_zip` 1 份（念念不忘），op_host + op_kernel 全量逐行，单次 Read ≤900 行。
> 算子题面：输入 `glu_out`（= x1·σ(x2)，GLU 前向输出）、`input`（x1,x2 按 dim 对半拼接）、`v`（v1,v2 同布局），输出 `jvp_out = σ(x2)·v1 + x1·σ(x2)·(1−σ(x2))·v2`，attr `dim`（可为负）。dt 支持 fp32/fp16/bf16， ascend910b。
> 记号：g=glu_out，x1/x2 为 input 两半，v1/v2 为 v 两半，s=σ(x2)。
> 同源判定：CRLF 归一（tr -d '\r'）后 md5 聚类；diff 加 --strip-trailing-cr。

---

## 一、实现方式（每份一小节，带行号）

### 1.1 彳亍口巴（S5/基础性能）— 462 行，3 类 kernel

- tiling 数据 4 字段 bigNum/bigLength/smallLength/interval（op_host/glu_jvp_tiling.h L4-7）；host 按 dim 前后积拆 repeat×interval（op_host/glu_jvp.cpp L15-24），BLOCK_DIM=repeat 封顶 40（L26-27），fp32 且 interval>2448 → key1，否则 key2，非 fp32 → key3（L36-50）。
- **KernelGluJvp_float（key1，大 interval）**：不用 glu_out（Init 收了参数但从未 SetGlobalBuffer），重算 sigmoid 5-op：`Muls(-1)→Exp→Adds(1)→Duplicate(1)→Div`（op_kernel/glu_jvp.cpp L56-60）；双线性项用 `FusedMulAdd(input1, v2, v1)` 一条指令合成 `x1·v2·(1−s)+v1`（L61-64），再 `Mul(out, s, ·)` 收尾（L65）。CopyIn 用 `DataCopyExtParams{4, interval·4}` 一次连拷 4 段（x1(i),x2(i),x1(i+1),x2(i+1)），Process 循环 `i+=2` 双份流水（L33、L41-46、L66-80）。
- **KernelGluJvp_float1（key2，小 interval）**：真正复用 glu_out，4-op 最短公式：`Sub(out, x1, glu)`=x1(1−s) → `Div(glu, glu, x1)`=s → `FusedMulAdd(out, ·, v1)` → `Mul(out, ·, glu)`（L172-175）。CopyIn 精彩：`copyParams1{rows, interval·4, srcStride=interval·4}` 只拷 x1 跳过 x2，v1/v2 各自独立流（L150-160），**一条数据流一个用途，零冗余读**。
- **KernelGluJvp_half（key3）**：fp16 提升算（Cast 到 2 个 fp32 TBuf，L280-294），且用 `ReinterpretCast<float>` 把 fp16 输入 buffer 原地当 fp32 中间量用（L287-288），省独立 TBuf。
- 反面：float 类完全没有 gluGm 成员（对比 L112 gluGm 只在 float1/half 有），大 interval 走"重算 sigmoid"而非"复用"——省 25% 读带宽却多 4 条计算指令，是带宽/算力权衡点（见二.3）。

### 1.2 银银是小猫（S5/挑战性能）— 480 行，2 类 kernel

- tiling formerNum/formerLength/tailLength/dataNum 四字段（tiling.h L6-9）；host BLOCK_DIM=40 上限（op_host L36-45），`inputBytes==4 → key1 else key2`（L47-54），**fp16/bf16 共走一路**。
- KernelGluJvp（key1）：重算 sigmoid 5-op（op_kernel L76-80），JVP 公式顺序 `Mul(out, s, v2) → Sub(out, v2, ·)`=v2(1−s) → `Mul ×x1` → `Add v1` → `Mul ×s`（L82-87）；glu_out 两处 SetGlobalBuffer 被注释（L22/L28），gluGm 是死成员。
- KernelGluJvp1（key2）：tileLength 固定 6144（L140），TQue 深度 2 双缓冲（L146-150）；fp16 分支 3 个 fp32 TBuf 提升（L156-158），公式同上（L220-243），回写 `CAST_RINT`（L243）。
- **证据链**：文件尾 L305-330 注释掉的正是彳亍口巴同款三层类框架（KernelGluJvp_float/float1/half + bigNum/bigLength 签名）——银银以彳亍口巴模板起步改写，md5 仍互异，算独立实现但有血缘。

### 1.3 HustAga（S5/挑战性能）— 462 行，模板化 2 类

- host：stride 从 **input**（GetInputShape(1)）按 dim 累乘再 `/2`（op_host L27-38）；useCoreNum=min(batch_sz, GetCoreNum()) 不写死 40（L40）；UB 预算 `tileBlockNum = ubSize/32`，fp32 ÷6、fp16 ÷14 块（L44-48）；`stride≤tileDataNum → key1 else key2`（L55-58）。
- GluJvpKernel<T>（key1，stride 小）：CopyIn 一次多行 `copyParams{rows, stride·4, srcStride=stride·4}`，x1/x2/v1/v2 四流各一半（op_kernel L77-83）；batch=tileDataNum/align_stride（L44）。
- **Compute 用内置 Sigmoid API**：`Sigmoid(b, b, calCount)` 一条指令替代 5-op 手写（L97，spec 版 L127/251/280）；随后借 glu 恒等式省乘法：`Mul(a, a, b)`=x1·s=glu → `Mul(da, da, b)`=s·v1 → `Mul(db, a, db)`=glu·v2 → `Muls/Adds` 得 1−s → `Mul(db,·,·)` → `Add`（L98-104），**共 8 op，比手写 sigmoid 路径少 4 条**。
- fp16/bf16 走 Compute_with_cast，4 个 fp32 TBuf（L34-40、L111-141）。
- kernel 入口声明 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（L313）。

### 1.4 榴莲真好吃（S5/挑战性能）— 727 行，4 类 + 多文件拆分

- tiling HI/J/KS 三维分解（dim 前=HI，dim=J，dim 后=KS，op_host L50-55）；**aivNum=min(40, ceil(totalBytes/1024))**——按数据总量限核，每核至少 1KB（L68-72）；fp32 且 blockSize(=J·KS/2 字节)∈[4KB,20KB] → key4 Gather 特化，否则 key1；bf16→key2；fp16→key3 标量（L86-100）。
- **KernelGluJvpFp32（key1）——全族最省 op**：四流 DataCopyPad 只拷 glu_out/x1/v1/v2 不读 x2（glu_jvp_fp32.h L65-68）；公式 5-op：`Div(jvp, glu, x1)`=s → `Mul(x1, glu, jvp)`=glu·s → `Sub(x1, glu, ·)`=glu(1−s) → `Mul(jvp, s, v1)` → **`MulAddDst(jvp, x1, v2)`**=s·v1+glu(1−s)·v2（L78-82）。`MulAddDst`（乘加写入目的端）全族仅此一份。
- **KernelGluJvpFp32Spec（key4）**：一次 DataCopy 把 (x1,x2) 整对 2·iterSize 拷入（L62-66），用 Init 时预生成的字节索引 `CreateVecIndex(基址 hi_block_size) + ShiftLeft(×4)`（L54-55，×4 是左移 2 位=字节偏移）`Gather` 抽出 x2（L75-78）；`SetFlag/WaitFlag<HardEvent::V_MTE2>` 手工同步保证索引先于 Gather 就绪（L56-58）。
- KernelGluJvpBf16（key2）：内置 `Sigmoid` API + 7-op 手写 JVP（glu_jvp_bf16.h L97-103），拿输出 buffer `jvp_outBuf` 兼做临时量；**不读 glu_out**。
- KernelGluJvpSca（key3）：fp16 全走标量 `GetValue/SetValue` 循环（glu_jvp_sca.h L36-76），Sigmoid 固定按长度 32 调（L53/70，满足 API 对齐下限），bf16 走 ToFloat/Cast 往返——**fp16 性能直接放弃换正确性**。

### 1.5 孵蛋（S5/挑战性能，GluJvp_unzip）— 649 行，单模板 + 双路径考古

- tiling 极简：data_type/dim/input_shape[8] 三字段（tiling.h L6-8），shape 原样下发 kernel 侧自算 stride（op_kernel L306-314）；host workspace=256B（op_host L11-16），AIV 满核（L17-18）。
- 单一模板 KernelGluJvp<T>，chunksize 4608(fp32)/3072(fp16)（L287）；4 段合并进一个 inQueue，用 offset 切 x1/x2/v1/v2（L127-137、L207-210）；fp16 一次 `Cast(workLocal, combinedLocal, 4·chunksize)` 整体提升（L220）。
- **ComputeWithoutGluOut**（最终启用）：Sigmoid API + 7-op 变体 `Mul(v1,s) → Mul(x1,s)=glu → Adds(x2,s−1) → Mul×v2 → Mul×glu → Sub`（L240-252），利用 s−1=−(1−s) 把"减法"换了个符号方向。
- **ComputeWithGluOut 整段写好但被注释禁用**（L145-199）：Div 恢复 s 的 6-op 版本，连 `use_glu_out` 开关都留了（L15/301）；对比可见作者实测后弃用了 glu_out 复用路径（见三.4）。
- dim=0 特判：cacheline 64(fp32)/128(fp16) 切块均分（L322-338）；**奇偶翻转**：fp32 用 `workGm(0)%2`（workspace 计数器，每次 blockIdx==0 自增 L363）决定正向/反向处理（L352-362），fp16/bf16 用 `GetSystemCycle()%2`（L369/385），仅当 len>threshold（fp32 204800 / fp16 409600，L303）才启用。
- 全程 DumpTensor 调试注释成排（L57-71 等 14 处）。

### 1.6 Tangefly Backup（S5/挑战性能，01-GluJvp/Backup）— 707 行，中途快照（有 bug）

- KernelGluJvpForFloat：4 参 `Sigmoid(B,B,uint8Tmp,len)`（op_kernel L142-145）+ glu_out 复用 7-op：`Mul(VA,s) → Duplicate(1) → Sub(B,1,s)=1−s → Mul×vB → Mul×glu → Add`（L146-151）。
- **half/bf16 的 Compute 主体被注释**（L346-354），现存代码 Cast→Sigmoid→Cast 直接把 sigmoid(x2) 当 jvp_out 输出（L356-360）——半精度用例全错的未完成状态。
- **尾核偏移真 bug**：`gluOutGlobalBufferIndex = … + (this->coreId - 1) * tailCoreGroupNum * …`（L55-58），应为 `coreId - headCoreNum`；headCoreNum>1 时尾核读错段。主版已修（见 1.7 L55）。
- host：无 MINI/NORM 分支（全走 NORM 版 computeTilingArgs），fp16/bf16 dataNum=10（op_host L151/158；主版优化到 9）。

### 1.7 Tangefly 主版（S5/挑战性能，01-GluJvp/GluJvp）— 1306 行，5 类 kernel

- 两套 tiling struct + `GET_TILING_DATA_WITH_STRUCT`（op_kernel L844/861/872/883）；key0/1/2 常规，key3/4/5 Expand 版。
- **fp32 6-op（比 Backup 少 1 条）**：`Sigmoid(B,B,tmp)` → `Mul(VA,VA,s)` → `Mul(B,s·vB)` → `Sub(B, vB, s·vB)`=vB(1−s) → `Mul×glu` → `Add`（L143-160）——用 `Sub(vB, s·vB)` 替代 Backup 的 `Duplicate(1)+Sub(1,s)`，省掉 Duplicate。glu_out 四流真复用（CopyIn L124-127）。
- **half/bf16 不用 glu_out**：CopyIn 改拷 A=x1（L510-513），Compute 重建 `Mul(tempLocal1, A, s)`=glu（L553-575）；完整公式 `s·v1 + glu·(vB−s·vB)`；回写 half 用 `CAST_ROUND`、bf16 用 `CAST_RINT` 分开处理（L577-581）。
- Expand 版（chunkLengthAligned·2≤bufferLength 时启用，host L160-179）：CopyInV2 把 tileNum 行堆叠进同一 buffer 再一次 Compute（L296-319），CopyOutV2 按 chunkLength 拆行写回（L357-369），bufferNum=1。小坑：Process 的 `tempGroupIndex` 未初始化就 `+=`（L289，未使用、无害但是 UB）。
- host：MINI/NORM 双分支；dataNum fp32=5 / fp16=9（fp16：5 队列×2B+4 TBuf×4B=26B/元素）；**ENABLE_PRINT 调试宏 + 数十行 MY_PRINTF 原样保留在提交版**（op_host L7-15、L207-295）。
- Backup→主版三处演化：①半精度 JVP 从"只输出 sigmoid"修复为完整公式；②尾核偏移 `(coreId-1)`→`(coreId-headCoreNum)`；③fp32 公式 7-op→6-op。

### 1.8 双点博物馆真好玩（S5/挑战性能）— 1107 行 + 弃用草稿

- op_kernel/glu_jvp.cpp 仅 29 行入口：fp32→NoBcastFastFloat，half/bf16→NoBcastFastHalf（L10-29）；nobcast.h（155 行）是弃用草稿（copyIn/copyOut 主体被注释，L51-64/130-131），nobcastFast.h 才是真实现。
- **NoBcastFastFloat（fp32）**：Div 恢复 s 6-op：`Div(glu, glu, x1)`=s → `Adds(sig_deriv, s, −1)`=s−1 → `Mul(term2, x1, s−1)` → `Mul×v2` → `Sub(out, v1, term2)`=v1−x1(s−1)v2 → `Mul(out, s)`（nobcastFast.h L133-140）。**不读 x2**（CopyIn 只 glu/x1/v1/v2 四流，L65-68），读带宽省 25%。
- **padTimes 多批合并**：单 batch 数据不足 2 块时（host 判定 `2·everyCoreInputBlockNum<tileBlockNum`，op_host L70-72），padTimes=tileBlockNum/everyCoreInputBlockNum，copyInPad 用 `DataCopyExtParams{padTimes, iterStep/2·4, srcStride=iterStep/2·4}` 一次搬 padTimes 个 batch（L80-90），computePad/copyOutPad 对应批处理（L92-119、L154-160）。
- NoBcastFastHalf：fp32 提升算；**Div 恢复路径被注释**（L357、L433 `// Div(smallGlu, smallGlu, smallInLeftLocal, …)`），实际走手写 4-op sigmoid `Muls(−1)→Exp→Add(ones)→Div(ones,·)`（L358-361）。
- NoBcastFastBf 标量类（L537-753，GetValue/SetValue 逐元素转换）是**死代码**——入口 bf16 分支绑定的是 NoBcastFastHalf。
- 疑点：fp32 copyOutPad 基址 `jvpOutGm[batch·iterStep]`（L158）未除 2，且 dstStride=iterStep/2·4；对比 half 版 copyOutPad 是 `batch·iterStep/2`（L474）——padTimes 分支的 fp32 写出偏移疑似漏 /2（padTimes>1 且 batch>0 时错位），作者可能依赖小 batch 用例未暴露。
- host：ubDataNumber fp32=8 / fp16=23 块（L30-37）；coreNum=40 按 nIter 封顶（L87-90）。

### 1.9 NoOne（S5/挑战性能）— 1232 行，企业级框架

- 四文件分层：glu_jvp.cpp（入口 64 行，模板实例化）→ glu_jvp_single.h（GluJvpSingle 框架 134 行）→ glu_jvp_impl.h / glu_jvp_bf16.h（Compute 实现）→ glu_tiling_kernel.h（tile 分区 235 行）。
- fp32 **GluJvpVector::Compute 九连 op，两除法共享分母**（glu_jvp_impl.h L57-73）：`Muls(c, x2, −1) → Exp → Adds(c, +1)` 得 c=1+e^(−x2)（**只需这一步，无需再除一次得 s**）→ `Div(a, x1, c)`=x1·s=glu → `Div(b, a, c)`=x1·s² → `Sub(b, a, b)`=x1·s(1−s) → `Div(av, v1, c)`=s·v1 → `Mul(bv, v2, b)` → `Add`。**s 与导数 s(1−s) 联合产出，除法分母 c 全程复用**。
- **glu_out 输入被完全无视**：kernel 入口 `op.Init(input_gm, v_gm, output_gm, tiling)`（glu_jvp.cpp L33）三参数，aGm=bGm 绑 input/v（single.h L47-49）。
- bf16 版：TBuf 复用 + **Cast 后立刻 FreeTensor** 缩短队列占用（bf16.h L72-76）+ 四处 `PipeBarrier<PIPE_V>()` 手工屏障防 TBuf WAW（L74/96/98/107/109）；`Div(c, ones, c)` 一次除得 s（L84）。
- 模板 bufferNum 1/2；host **isDoubleBuffer 自动开关**：bufferNum=2 时若 tileNumPerCore 恰为 2，试算 bufferNum=1 是否核数不减且单次搬完，是则关闭双缓冲（op_host L397-415）。
- host 企业级：GluSingleTilingCalculator 枚举 base shape 优选（SaveOptBaseShape 五级优先条件 L261-265）、L2 cacheLine 512B 对齐切割（L285-288）、DataCopy 硬约束 4095/65535 判决 MustBeSingleBaseRowLen（L302-311）、`IMPL_OP_OPTILING(...).Tiling(...).TilingParse(...)`（L486）。
- **真 bug**：SaveOptBaseShape 最后一级条件 `(baseSize = optTiling.optBaseSize)`（L265）把 `==` 写成 `=`——恒真，使该级比较失效（影响小但确实写坏）。
- 彩蛋：`GLU_FLAG{GLUJVP_SINGLE, GLUJVP_GRAD_SINGLE}`（L82-85）——同一套 calculator 模板同时服务正/反向两个算子，与 glugradjvp 族共框架的直接证据。

### 1.10 念念不忘（S5/挑战性能，GluJvp_zip）— 1163 行，三路分诊

- host 按 dim 位置三分（op_host）：`dim==0` → key1 GluJvp_1（一维对半连续切）；`dim==最后维` → key2 GluJvp_2（按行多行 DataCopyPad）；中间 dim → key3 GluJvp_3（行内 tile 切分）（L231-310、L307-310、L314-368）。
- **教科书公式带注释**（op_kernel L126-134）：`s=σ(x2); term1=v1·s; ds=s(1−s); term2=x1·ds·v2; jvp=term1+term2`；fp32 用 3 参 `Sigmoid(y, x2, sharedTmpBuffer)`（L139/354/556），host `GetSigmoidMaxMinTmpSize` 查询临时空间并留实测数字注释：`sharedTmpBuffer=19616,tileDataNum=4904,maxValue=19616,minValue=256`（fp32）、`=6528 …`（fp16）（op_host L260-262）；但最终强制 `SIGMOD_SIZE=16000` 固定预留（L14、L246 注释"强制给sigmod留出16000字节用于计算，测试其性能"）。
- glu_out 输入全程无视（CopyIn 只拷 x1/x2/v1/v2，L103-106）。
- GluJvp_2 行拷细节：行宽先 32B 对齐 `x2_start_Algin32`，srcStride=`2·x2_start − x2_start_Algin32` 跳到下一行行首（L243、L313）；CopyOut 依赖 **DataCopyPad 搬出时自动丢弃填充数据**（L411 注释）。
- host 分核按 32B block 数限核 `coreNum=min(core, inputLengthAlgin32/32)`（L268）；ubDataNumber fp16×3（fp16 提升算 5 输入×3 倍空间，L242-243）。

### 1.11 同源对照表

| # | 队伍 | 核心文件 md5（kernel 主文件） | 行数 | 与他人关系 |
|---|---|---|---|---|
| 1 | 彳亍口巴 | 843fbae5…（kernel 346L） | 462 | 模板被银银参考（银银尾部注释留痕） |
| 2 | 银银是小猫 | 86b9a639…（kernel 329L） | 480 | 以彳亍口巴框架起步改写，独立成稿 |
| 3 | HustAga | 6be36722…（kernel 326L） | 462 | 独立 |
| 4 | 榴莲真好吃 | ab0b8c03…（kernel 45L+4 头文件） | 727 | 独立 |
| 5 | 孵蛋 | 942c1f1a…（kernel 528L） | 649 | 独立 |
| 6 | Tangefly Backup | 3570e08d…（kernel 410L） | 707 | 主版前代，3 处待修（半精度缺公式/尾核偏移/多 1 op） |
| 7 | Tangefly 主版 | 30dc9f24…（kernel 893L） | 1306 | 独立（Backup 同队迭代） |
| 8 | 双点博物馆 | 73b4ec0a…（nobcastFast.h 752L） | 1107 | 独立（nobcast.h 为弃用草稿） |
| 9 | NoOne | ea54437f…（kernel 64L+4 头文件） | 1232 | 独立；GLU_FLAG 与 glugradjvp 共框架 |
| 10 | 念念不忘 zip | a2bea627…（kernel 679L） | 1163 | 独立 |

- 10 份实现 md5 互异，**无整文件同源副本**；各队 CMakeLists 除彳亍口巴外全部一致（58d991f6，官方模板）不算实现同源。
- .ipynb_checkpoints 副本 4 处（双点×2、孵蛋×2、念念不忘×2）md5 与正本一致，只记一行。
- 失效路径：无，10 份路径全部有效。

---

## 二、好在哪里（可学）

1. **glu 恒等式换乘法**（HustAga op_kernel L98-100；彳亍口巴 float1 L172-175；榴莲 fp32 L78-82）：`s·x1` 不要现算，直接用 glu_out——每次出现 s·x1 的地方都省一条 Mul，JVP 公式里恰好处处是 s·x1 的组合。三条实现各自独立收敛到 `s·v1 + glu·(1−s)·v2` 形态。
2. **`MulAddDst` 收尾**（榴莲 glu_jvp_fp32.h L82）：`Mul+Add` 两条合成一条"乘加写入目的端"，配合前 4 条把 fp32 路径压到 5 op，全族最低。
3. **两除法共享分母**（NoOne glu_jvp_impl.h L63-67）：一次算出 c=1+e^(−x2)，`Div(a,x1,c)` 得 s·x1、`Div(b,a,c)` 得 s²、`Sub` 得 s(1−s)——sigmoid 值与导数联合产出，9 op 全手写却不用 Sigmoid API，适合 API 不可用或想精确控制中间量的场合。
4. **Div 恢复 s 省一次 Exp**（彳亍口巴 float1 L173、榴莲 fp32 L78、双点 L133）：s = glu/x1，比 `Muls+Exp+Adds+Div` 手写少 3 条算术指令；代价是除法精度 + 多读一路 glu_out（+25% 读带宽）。fp32 下三家一致选择复用，说明 fp32 精度足够。
5. **半精度反着来：Sigmoid API 直算**（HustAga L97、榴莲 bf16 L97、孵蛋 L222、Tangefly half L538、念念不忘 L139）：fp16/bf16 下 glu/x1 两次舍入叠加会掉精度，全部五家在半精度路径放弃复用、改用 Sigmoid API 或 fp32 提升手写——"精度路径分流"是本族最一致的设计决策。
6. **省读 x2**（榴莲 fp32 四流 L65-68、双点 fp32 L65-68、彳亍口巴 float1 srcStride 跳半行 L150-160）：既然 s 从 glu_out 恢复，x2 根本不用从 GM 读——输入读带宽从 5 流降到 4 流再降到 3 流（glu/x1/v1/v2 中 glu 与 v 各一份）。x2 只在重算 sigmoid 派才需要。
7. **DataCopyExtParams 跳行复用**（彳亍口巴 float1 L151 srcStride=interval·4；HustAga L77-83 srcStride=stride·4；念念不忘 GluJvp_2 L313 srcStride=2·x2_start−x2_start_Algin32）：用 blockCount+srcStride 一次搬"隔行"数据，把多行循环压成单条 DMA。
8. **Gather 拆交织对**（榴莲 fp32_spec.h L54-78）：整对 (x1,x2) 连续拷入后用 `CreateVecIndex + ShiftLeft(×2 位=×4 字节)` 预生成字节索引 Gather 抽 x2，配 SetFlag/WaitFlag V_MTE2 手工同步——适合"对拷便宜、散读贵"的场景。
9. **双份流水**（彳亍口巴 float Process `i+=2` L33 + 4 段连拷 L41）：单次 CopyIn 处理两个 repeat 单元，降低 DMA 发起次数；与 padTimes 多批合并（双点 L80-90）和 Expand 多行堆叠（Tangefly CopyInV2 L296-319）是同一思想的三种实现梯度。
10. **UB 预算显式化**：各家都按"每元素字节 × 队列数"反推 tileDataNum——HustAga fp32÷6/fp16÷14（L44-48）、Tangefly dataNum=5/9（L138-149）、双点 8/23（L30-37）、NoOne 按 bufferNum×TQUE_NUM+TBUF_NUM 公式（L209-240）。可学的是"预算表写成常量，注释里留推倒过程"。
11. **fp16/bf16 回写舍入分流**（Tangefly L577-581）：half 用 CAST_ROUND、bf16 用 CAST_RINT——两种半精度最近偶舍入行为不同，分开选模式是细节正确性。
12. **Sigmoid API 临时空间显式管理**（念念不忘）：`GetSigmoidMaxMinTmpSize` 查询→预留→传 3 参 API，实测数字写进注释（op_host L255-262）——比"猜一个 16000"（L246）更可复现，两种做法并存在同一文件里正好对比。

---

## 三、不容易想到的（需要注意）

1. **s(1−s) 与 s 的联合产出**（NoOne L63-67）：导数 s(1−s) 不必单独算 `Mul(s,1−s)`——`s − s²` 即可，而 s² 顺手从"glu 再除一次 c"得到。把"两次除法共享分母"当成一个组合拳来记。
2. **`Adds(x, −1)` 的负号变体**（孵蛋 L246-252）：公式写成 `v1·s − x1·s·(s−1)·v2`，用 s−1 代替 1−s，Sub 方向反转——数学等价，但省了一次 Muls 取负（对比彳亍口巴 L62-63 的 `Muls(−1)+Adds(1)`）。JVP 公式的代数变形空间比看起来大：4 种独立收敛形态（见五表）。
3. **大 interval 反而不复用 glu_out**（彳亍口巴 float 类无 gluGm）：小 interval 用复用、大 interval 用重算——因为大 interval 下 CopyIn 已按 4 段连排，加第 5 流要重排布局；而重算的 5 条指令在计算管线里可被 DMA 延迟掩盖。"复用一定更快"不成立，要看数据流布局冲突。
4. **glu_out 复用路径写好又禁用**（孵蛋 L145-199 整段注释 + L301 `use_glu_out` 开关）：作者实现过完整复用版并留了运行时开关，最终提交固定走重算版——大概率实测过精度或性能不合格。读到注释代码先 diff 两版性能差异再决定抄哪版。
5. **fp16 的 Sigmoid 有 32 长度下限**（榴莲 sca.h L53/70：`Sigmoid(outLocal, inLocal, 32)` 只取第 0 个有效）：高阶 API 对处理长度有对齐要求，标量场景要按 32 补齐调用——不看 API 文档根本想不到。
6. **DataCopyExtParams 的 stride 单位随对齐状态切换**（NoOne tiling_kernel.h L39-41 注释、L123 `blockUnit = is32BAligned ? 32 : 1`）：32B 对齐时 blockLen/srcStride 单位是 32B 块，非对齐时是字节——同一条指令两种语义，NoOne 为此把 copy 参数按 4 个尾部分区分别计算。
7. **尾核偏移公式的隐性耦合**（Tangefly Backup L55 `(coreId−1)` vs 主版 L55 `(coreId−headCoreNum)`）：big/small 两段式分核时，小核段起始 = 大核总量 + (coreId−大核数)×小核长度。`coreId−1` 只在大核数=1 时碰巧对——big/small 公式要成对验证，单核用例测不出。
8. **DataCopyPad 搬出自动丢填充**（念念不忘 L411 注释）：GM→UB 拷入会补齐 32B，但 UB→GM 拷出时框架自动丢弃填充——知道这条就敢放心用对齐长度算 compute、按真实长度写 copyParams。
9. **workspace 当跨核计数器**（孵蛋 L352-363）：`workGm(0)` 每次 blockIdx==0 自增 1，`%2` 得到本次调用的奇偶——跨 kernel 调用的状态能免费存 workspace；fp16 路径没有 workspace 写就用 `GetSystemCycle()%2` 替代（L369）。
10. **奇偶翻转的真实用途存疑但手法可记**（孵蛋 L352/L423 + threshold 204800/409600）：大输入时正/反向交替处理。结合 hypot 族 ikuyo/124/RIP 的同类手法（workGm 翻转遍历对抗 L2 行为），这是 S5 期流行的一种"对抗测时环境"套路——正确性不受影响（纯顺序置换），用于规避缓存热身偏差。
11. **bf16 的逐元素标量转换是最后底牌**（双点 NoBcastFastBf L628-656、榴莲 sca.h L45-61）：`GetValue→ToFloat→SetValue` 循环慢 2-3 个数量级，但能救任何 API 不配合的死角（榴莲干脆 fp16 整体走标量）。"标量兜底类"作为保命分支值得留，但入口必须判对类型（双点就把 bf16 绑到了向量类上，标量类成死代码）。
12. **NoOne 的 base shape 枚举优选**（op_host L255-362）：不拍脑袋定 tile 形状，而是在"核数优先→tile 数优先→base 尺寸优先"的多级字典序下枚举 baseColLen 递减取最优——把 tiling 当小型搜索问题做，是本族 tiling 复杂度上限。

---

## 四、容易想错的（要避免）

### 4A 这份代码自己写坏的（反面实锤）

| # | 位置 | 问题 |
|---|---|---|
| 1 | Tangefly Backup op_kernel L346-360 | half/bf16 的 JVP 主体整段被注释，现存代码把 sigmoid(x2) 直接当 jvp_out 输出——半精度用例全错；Backup 目录=未完成快照，抄代码勿抄 Backup |
| 2 | Tangefly Backup op_kernel L55-58 | 尾核偏移 `(coreId − 1)` 应为 `(coreId − headCoreNum)`；headCoreNum>1 时尾核地址错位。主版 L55 已修——big/small 公式改动必须两处联动 |
| 3 | NoOne op_host L265 | `(baseSize = optTiling.optBaseSize)` 把 `==` 写成 `=`，最后一级字典序比较恒真——编译器只对常量告警，这里两个变量都非常量，静默通过 |
| 4 | 双点 nobcastFast.h L158 | fp32 copyOutPad 基址 `jvpOutGm[batch·iterStep]` 未除 2（half 版 L474 是 `batch·iterStep/2`）；padTimes>1 且 batch>0 时写出错位。另 computePad L102 processDataNum 公式 `padTimes·(iterStep/2·4+31)·32/32/4` 括号可疑（+31 后本应 /32·32 对齐却写成 ×32/32） |
| 5 | 银银是小猫 op_kernel L22/L28、gluGm | gluGm 声明了成员、SetGlobalBuffer 被注释——死成员误导读者以为在用 glu_out；实际全靠重算。声明与实现不符是维护陷阱 |
| 6 | 双点 op_kernel 入口 L23-28 | bf16 分支绑定 NoBcastFastHalf，专写的 NoBcastFastBf 标量类（nobcastFast.h L537-753，217 行）成死代码——入口绑定错类，精心写的兜底白写 |
| 7 | 孵蛋 op_kernel L289 | Expand 版 `tempGroupIndex` 未初始化就 `+=`（局部变量 UB，幸而未被使用）；Process 里 `yGroupOffset` 依赖声明处初始化，跨分支使用前无保证 |
| 8 | Tangefly 主版 op_host L7-15、L185-295 | ENABLE_PRINT=1 时 tiling 侧数十条 printf 原样进提交版——打印在 host 每次编译图都执行，测时环境可能因此波动；调试宏要记得关闭再交 |
| 9 | 彳亍口巴 op_kernel L92 | `inQueueInput2/inQueueV2/inQueueInput2` 声明了 4 个 VECIN 队列只用 2 个——声明残留；同类问题：Tangefly 主版 L601/828 buffer5 声明未 Init |
| 10 | 念念不忘 op_host L246 vs L255-262 | 一边用 GetSigmoidMaxMinTmpSize 算出精确 sharedTmpBuffer（19616/6528），一边强制 SIGMOD_SIZE=16000 覆盖（fp32 真实需求 19616>16000！）——16000 预留小于 fp32 maxValue，好在 kernel 里 fp32 Sigmoid 传的是固定 TBuf 且能跑，说明 maxValue 是上界估计；但"查询了又不用"是自相矛盾的写法 |

### 4B 读者容易踩的坑（读这族代码时的认知陷阱）

1. **"用了 glu_out = 精度差"**——反了。fp32 派 4 家全复用 glu_out（省 Exp，精度损失仅一次除法舍入）；真正避开复用的是 fp16/bf16 派（5 家）。结论要按 dtype 分流，不能一概而论。
2. **"JVP 公式只有一种写法"**——本族至少 4 种独立收敛形态：①`s(v1+x1(1−s)v2)`（彳亍口巴/银银/HustAga 原始形）②`v1·s − x1·s·(s−1)·v2`（孵蛋负号形）③`s·v1 + glu(1−s)v2`（复用形）④`Div 共享分母联合产出`（NoOne）。对不上某一篇的公式别急着判错，先代数展开。
3. **"dim 只可能是最后维"**——念念不忘专门为 dim==0 / 中间维 / 最后维写了三套 kernel+tiling（op_host L231-368）；其余多数队只按"dim 前后积"统一处理，但 dim==0 时"行"与"半行"的地址关系完全不同（孵蛋 L322-338 特判 cacheline）。评测含多维 dim 时，单一布局假设必翻车。
4. **"J 一定是偶数"**——GLU 要求 dim 维大小为偶，但 host 侧 `shape[dim]/2` 向下取整后奇数 shape 会静默错位（NoOne SetTotalShape L198-201 显式检查 shapeAfter%2 并报错，是族内唯一防御）；拿到别人的 tiling 先确认有没有这条检查。
5. **"Sigmoid(x) 等价手写 1/(1+exp(−x))"**——指令条数差 4 条（HustAga 实测少 4 op），且 API 版有临时空间要求（fp32 maxValue 19616B，念念不忘 L260）。能用 API 就别手写，除非要 NoOne 式联合产出。
6. **"double buffer 一定更快"**——NoOne host L408-415：tileNumPerCore==2 时双缓冲让每核只跑 2 轮，DMA 隐藏收益归零，关掉反而省 UB 空间换更大 tile。双缓冲收益随轮数递减，轮数 ≤2 时要算账。
7. **"fp16/bf16 一起处理"**——银银把 fp16/bf16 合并一路（host L47-54 只分 2 类），回写统一 CAST_RINT；Tangefly 分开（half CAST_ROUND / bf16 CAST_RINT，L577-581）。bf16 的 RINT 与 half 的 ROUND 在 .5 边界行为不同，测试集若卡边界值，合并派会差 1ulp。
8. **"DataCopyPad 的 padParams 第四个参数随便填"**——padValue 默认 0；但本族所有实现都写 `{false,0,0,0}`（isPad=false 根本不填充），真正的对齐靠 buffer 开大 +32B（彳亍口巴 L27-30 interval_32 对齐、银银 L34-38 `tileLength·sizeof+32`）。pad 与对齐是两套机制，混着写容易 double-compensate。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比表

| 队伍 | dtype 分路 | s 的获取 | glu_out | 公式形态 | 特色手法 | 主要反面 |
|---|---|---|---|---|---|---|
| 彳亍口巴 | fp32 大/小 + half 三类 | 重算（大）/Div 恢复（小）/提升算（half） | 小 interval 用 | ①FusedMulAdd | 双份流水 i+=2；ReinterpretCast 省 TBuf | 大 interval 弃复用 |
| 银银是小猫 | fp32/half 两类 | 重算 5-op | ✗ | ① | tile 6144 双缓冲；3 TBuf 提升 | gluGm 死成员；抄彳亍口巴框架留痕 |
| HustAga | 模板 T 一套 | Sigmoid API | 部分（重建 glu） | ③ | 内置 Sigmoid 省 4 op；glu 换乘法 | UB 预算÷14 粗放 |
| 榴莲真好吃 | fp32/bf16/fp16标量/fp32Spec 四类 | Div 恢复（fp32）/API（bf16）/标量（fp16） | fp32 ✓ | ③+MulAddDst | 5-op 最低；Gather 拆对；按字节限核 | fp16 全标量放弃性能 |
| 孵蛋 | 模板 T 一套 | Sigmoid API | ✗（复用版写好禁用） | ②负号形 | workspace 奇偶翻转；dim=0 cacheline 特判 | 复用路径弃用未记录原因 |
| Tangefly Backup | fp32/half/bf16 | API（4 参） | fp32 ✓ | ③ | — | **半精度只输出 sigmoid；尾核偏移 bug** |
| Tangefly 主版 | fp32/half/bf16 + Expand×2 | API | fp32 ✓ half ✗ | ③ 6-op | Expand 多行堆叠；ROUND/RINT 分流 | printf 全保留；tempGroupIndex UB |
| 双点博物馆 | fp32/half（bf16 借道 half） | Div 恢复（fp32）/手写（half） | fp32 ✓ | ③ | padTimes 多批合并；省读 x2 | copyOutPad 基址疑漏 /2；Bf 死类 |
| NoOne | 模板+bf16 专类 | 手写共享分母 9-op | ✗ | ④联合产出 | 企业级 tiling 优选；双缓冲自动开关；GLU_FLAG 共框架 | host `=` 代 `==` 真 bug |
| 念念不忘 zip | 三路 dim 分诊×3 类 | Sigmoid API（3 参带 tmp） | ✗ | ①教科书 | GetSigmoidMaxMinTmpSize 实测注释；DataCopyPad 丢填充 | 查了 tmpSize 又强制 16000 |

### 5.2 与 glugradjvp 族（55 号）的关系

- **同题不同方向**：glujvp 是 GLU **前向**输出的 JVP（输入 glu_out+x+v），glugradjvp 是 GLU **反向梯度**算子的 JVP。数学核心完全同源：两者都要 s=σ(x2) 与导数 s(1−s)，只是目标公式一个向上传 `s·v1+x1·s(1−s)·v2`、一个作用于梯度链。
- **代码血缘直接可见**：NoOne 的 `GLU_FLAG{GLUJVP_SINGLE, GLUJVP_GRAD_SINGLE}` 一套 GluSingleTilingCalculator 服务两个算子（op_host L82-85/L106），tiling 字段（XXGLU_TQUE_NUM/GLUJVP_BW_*）前反向成对定义（L56-63）——反向版就是本框架换 Compute。
- **队伍高度重叠**：彳亍口巴/银银是小猫/HustAga/Tangefly/榴莲/孵蛋/双点/NoOne 八支队伍同时出现在两族名单里，框架与分核策略大概率复用（55 号文档可反向核对）。
- **分工启示**：前向 JVP 的自由度在"s 从哪来"（3 派竞争）；反向版的自由度预计在"梯度组合项的合并顺序"。两队最省 op 手法（榴莲 5-op、NoOne 联合产出）在反向版里同样适用，可迁移。

### 5.3 我方可迁移清单（按性价比排序）

1. **fp32 路径：Div 恢复 s + glu 恒等式 + 5~6 op 公式**（榴莲 fp32.h L78-82 / Tangefly L143-160）——读 4 流不读 x2，s·v1+glu(1−s)v2 形态，必要处用 MulAddDst。省 1 条 Exp + 1~2 条 Mul + 25% 读带宽。
2. **fp16/bf16 路径：Sigmoid API + 提升算，不复用 glu_out**（Tangefly half Compute L521-588 是最完整参照）——half CAST_ROUND / bf16 CAST_RINT 分开回写。
3. **NoOne 的 s(1−s) 联合产出**（impl.h L57-73）——当不能用 Sigmoid API（API 临时空间紧张、或要同时要 s 与 s(1−s)）时的最优手写：c 只算一次，两次 Div 复用分母。
4. **CopyIn 跳行布局**：blockCount+srcStride 一次搬 x1 跳 x2（彳亍口巴 L150-160/HustAga L77-83），以及念念不忘的行对齐 srcStride 公式 `2·x2_start−x2_start_Algin32`（L313）——任何"对半拼接"型算子（GLU/SwiGLU 系）都直接适用。
5. **dim 三路分诊骨架**（念念不忘 host L231-368 + 三个 kernel 类）：dim==0/末维/中间维各一套专用路径，是处理任意 dim 属性算子的完备模板。
6. **big/small 分核公式自查项**：尾核偏移必须是 `coreId−headCoreNum`（Tangefly Backup 反例 #2），写完用 headCoreNum=2 的用例验一次。
7. **双缓冲自动开关**（NoOne host L408-415）：tileNumPerCore≤2 时关双缓冲换更大 tile——一行判断，普适。
8. **tiling 常量预算表**（HustAga ÷6/÷14、Tangefly dataNum 5/9）：抄任何一个前先按自己队列数重推，别直接搬（各家队列/TBuf 组合不同）。
9. **反面自查清单**（4A 表 10 条）：特别是"NoOne `=` 代 `==`"、"死成员/死类"、"Backup 目录陷阱"、"调试 printf 忘关"——四条都是编译器不报、肉眼易漏的提交事故。

---

*读取口径：10 份实现 op_host+op_kernel 全部源文件（含 tiling.h 与分支头文件），CRLF 归一后约 8,295 行，单次 Read ≤900；CMakeLists（各队一致官方模板）只记 md5 不逐行。checkpoint 副本 md5 归并。*
