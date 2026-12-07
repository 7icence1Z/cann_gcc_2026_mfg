# 55 · glugradjvp 族 9 份公开实现逐行对照注释

> 来源：S5 基础/挑战性能赛 glugradjvp 算子族 9 路径（约 9,031 行）。CRLF 归一（`tr -d '\r'`）后 md5 聚类：**9 份实现全部互异，无跨仓库同源副本**；仅 孵蛋、双点博物馆 各有 1 份 `.ipynb_checkpoints` 与本体逐字节一致（自拷贝，不另计）。Tangefly 主版与 backup 是同一作者的**两个迭代版本**（非拷贝，backup 为废弃桩代码）。下文行号均按各队本地文件。

**算子语义**：GluGradJvp = glu_grad 的 JVP。输入 5 张量 `(x_grad, y_grad, x, v_y, v_x)` + attr `dim`，输出 `jvp_out`（与 x 同形）。x=[a,b] 沿 dim 对半分，b=x 后半，glu=a·sigmoid(b)。x 为 [.., 2·chunk] 交错布局。

**题面公式基准**（以榴莲真好吃标量路径为最清晰表述，op_kernel/glu_grad_jvp_sca.h L47-49）：

```
sig        = sigmoid(b)
glu        = a·sig
db_neg_sig = v_b − v_b·sig                      // v_b·(1−sig)
dgrad_x_a  = v_y·sig + grad_x_a·db_neg_sig      // grad_x_a = x_grad 前半
dgrad_x_b  = dgrad_x_a·(a − glu)
           + grad_x_a·(v_a − v_a·sig − glu·db_neg_sig)
```

7/9 实现遵循此式（孵蛋/NoOne/榴莲/双点/Tangefly/彳亍口巴fp16/银银fp16）。**注意 y_grad 输入在数学上不被需要**（其贡献已折叠进 x_grad 前半）：7 份实现绑定 y_grad GM 后从不读取。公式各项因子归属详见"四、容易想错"。

---

## 一、实现方式（每份一小节）

### 1.1 HustAga（S5/挑战性能/HustAga/GluGradJvp，host 131+14 行 / kernel 501 行）

- host（op_host/glu_grad_jvp.cpp）：stride=dim 之后各维连乘再 /2（L26-37）；batch_sz=总元素/stride/2（L38）；大小核均衡切分 bigCoreNum/bigCoreProcessNum/smallCoreProcessNum（L39-42）；tileDataNum=UB块数/10(fp32) 或 /30(fp16)（L43-48，即按 10~30 个 buffer 预算 UB）；TilingKey 1=stride≤tileDataNum（整 interval 进 UB），2=否则（L54-57）。dim<0 取负索引处理（L27-31）。
- kernel 两套类：`GluGradJvpKernel_1`（多 batch 合一 tile：batch=tileDataNum/align_stride，L56；DataCopyExtParams blockCount=loop_processNum、srcStride=stride·sizeof(T) 交错搬运 a/b 两半，L91-100）与 `GluGradJvpKernel_2`（逐行扫描 stride 分块，L293-323）。align_stride 向上对齐 32B 元素数（L16-17）。
- fp32 走 `Compute()`（L136-170）：**Sigmoid 就地重算**（L148，对 x 后半），不缓存；buf1=1−sig（L149-150）；随后 8 条 Mul/Sub/MulAddDst 完成 JVP（L151-161）。**fp32 路径不读 x_grad**（x0Gm 仅在 cast 路径 CopyIn_with_cast 使用，L121），且把 y_grad 槽位张量当公式中的 a 使用（L154 `Mul(out2, out1, x1)`，x1Gm 绑定的是 y_grad，kernel L26）。
- fp16/bf16 走 `Compute_with_cast()`（L171-225）：7 路 `Cast(CAST_NONE)` 升 float（L193-199）算完后 `Cast(CAST_ROUND)` 回写（L214-215）；fp16 专属 10 个 TBuf（L40-52 if constexpr）。
- CopyOut 交错写回 a/b（L230-232）。

### 1.2 NoOne（S5/挑战性能/NoOne/GluGradJvp，host 533+49 / kernel 68+123+87+177+235 行）

- 全族唯一 CANN 官方模板级工程（文件头 Huawei/CANN License，glu_tiling_kernel.h L1-9；host L1-8 亦是）。host 端 `GluSingleTilingCalculator`（L90-138）：按 rowLen×colLen 二维切 base shape，**512B L2 cache line 对齐**选 alignPackLen（L368-370），`CalcOptBaseShape` 循环下调 baseColLen 找"核利用率×tile 数×base 大小"最优（L314-344）；`MustBeSingleBaseRowLen` 处理 DataCopy stride 超 65535 的退化（L285-294）；**double buffer 开关启发式**：DB 下每核 tile 数==2 时试关 DB，若单次搬完且核数不减则关闭（L390-397）。`GLU_FLAG{GLU_JVP_SINGLE, GLU_GRAD_JVP_SINGLE}`（L71-74）一套 calculator 同时服务 glujvp/glugradjvp 两个算子。
- kernel：`GluGradJvpSingle` 模板壳（single.h L7-177）+ dtype 策略类 `GluGradJvpVector<float>`（float.h L7-88）/`GluGradJvpBF16<half|bf16, float, out, BN>`（bf16.h L7-123，升 float 中间 8 个 TBuf，L77-82）。32B 对齐/非对齐双路径宏 `GLUJVP_SINGLE_PROCESS(_NON32BALIGNED)`（glu_tiling_kernel.h L212-233），tileIdx 静态跨核步进 `tileIdx += blockNum`（L215）。4 zone（baseRow-baseCol / baseRow-tailCol / tailRow-baseCol / tailRow-tailCol）分别预算 copy 参数（L136-164）。
- 公式（float.h L55-76，bf16.h L91-112 同构）：**先算 r=1/sig**——`Muls(-1)→Exp→Adds(1)` 得 1+exp(−b)=1/sig（L55-57），之后 4 次 `Div(x, r)` 直接得 x·sig（L59/62/66/70），不再调 Sigmoid。db_neg_sig=L59-60，out_a=L62-64，glu=L66，out_b=L67-76。y_grad GM 绑定但全程未读（single.h L35）。

### 1.3 Tangefly 主版（S5/挑战性能/Tangefly/02-GluGradJvp/GluGradJvp，host 404+70 / kernel 1122 行）

- host：`computeTilingArgs` 按 UB 预算 tile 形参（L31-52，dataNum=每 tile 占用 buffer 数：fp32=10、fp16/bf16=20/30）；MINI BATCH 判定 `chunkLengthAligned*2 ≤ bufferLength` 时启用 Expand 结构：单 buffer、一个 tile 堆叠 tileNum 行（L176-197），否则 NORM BATCH 双 buffer（L257-275）；6 个 TilingKey=3 dtype×2 结构（kernel 入口 L1091-1122）。整段 printf 调试基建（ENABLE_PRINT 宏 L9-17）。小瑕疵：host L89 `vxTotalLength` 误用 GetInputTensor(3)（应为 4）。
- kernel 5 个类：Float/Float16/FloatExpand/Float16Expand，Compute 全部同构、**逐行中文步骤注释**（L186-216 / L433-463 / L721-751 / L1005-1035）。**3 参 Sigmoid**：`Sigmoid(x2, x2, outLocal1.ReinterpretCast<uint8_t>(), len)`（L187-188）——把输出队列内存临时当 Sigmoid workspace，省一块 TBuf。
- 公式严格按题面：db_neg_sig=L192-194，out_a=L196-200（grad_x_a·db_neg_sig + v_y·sig），out_b=L201-216。fp16 回写 `CAST_ROUND`、bf16 回写 `CAST_RINT`（L753-758，dtype 分化舍入）。grad_x_b/y_grad 搬进 UB 但不参与计算（L155-156/175-176）。

### 1.4 Tangefly backup（.../backup/GluGradJvp，host 301 / kernel 235 行）——废弃桩

- fp32 类 Compute 只剩 `Adds(out, x, ZERO)` 原样透传（kernel L188-189）；主循环被禁 `for(j=0; j<0;)`（L113）；TKey 1/2 分支空体（L229-235）。
- **尾核偏移真错**：L66-71 用 `(this->coreId - 1)` 而非 `(coreId - headCoreNum)`，且 L73-78 尾核长度误用 headCoreGroupNum——主版已改对（主版 L66-71/322-327）。完整保留 tiling 计算与调试打印，是"脚手架→成品"演化现场。

### 1.5 双点博物馆真好玩（S5/挑战性能/双点博物馆真好玩/glugradjvp，host 174+19 / kernel 27+744 行）

- `NoBcastFastFloat`/`NoBcastFastHalf`（nobcastFast.h L6-320/323-743）。**手写 sigmoid**：Muls(-1)→Exp→Adds(1)→Div(ones,b)（L149-152 / fp16 L508-511），比 Sigmoid API 多一次 Div，但复用 ones 常量张量（L56-58 Duplicate 一次）。
- 公式按题面，MulAddDst 收尾（L162-163/166-174；fp16 L525-542）。fp16/bf16 升 float 全套 cast 缓冲（L490-496），回写 fp16 用 `CAST_ROUND`（L549-550）。
- **padTimes 多行合并**是本份最大亮点：当 2·核内块数 < tileBlockNum 时 host 算出 padtimes（host L72-75），kernel copyInPad 用 `DataCopyExtParams{padTimes, len, srcStride=iterStep/2}` 一次搬 padTimes 行（L106-113），computePad 单次算多行（L133-176），copyOutPad 用 dstStride 交错写回（L201-204）——小 shape 时把行叠满 UB。
- op_def 第一个输入名写成 `grad_x`（host L132，他队均为 `x_grad`），靠位置对齐仍能跑。无 TilingKey，靠 `if constexpr(DTYPE_X)` 分 dtype（kernel L9-27）。

### 1.6 孵蛋（S5/挑战性能/孵蛋/GluGradJvp_unzip，host 147+12 / kernel 674 行，附 custom_opp_*.run 320KB）

- 单文件最大信息量。**dim 推断技巧**：host 不读 attr，逐维比较 y_grad 与 x 的 shape，首个不一致维即 dim（host L28-37，`dim_attr=i`）——利用 y_grad 形状在 dim 上减半的先验。
- kernel 组织：**单一 inQueue 分 6 段**（a/b/da/db/dgrad_glu/grad_x_a 各占 chunksize，L24；CopyIn 6 条 DataCopy L238-243），出队一次算完，队列操作次数最少。chunksize=1792(2B)/2560(fp32)（L384）。
- 三级路径：`Process`（单行整段进 UB，L58-166）、`ProcessSlice`（行内切块，L33-56）、`ProcessSlice1/2`（多行 Lines 合并，copyParams.blockLen/stride 按块搬，L168-232）。dim==0 时按 cacheline=64(fp32)/128(2B) 切片均分到核（L416-435）。
- **workspace 计数器反向遍历**：`workGm(0)%2 && len>threshold` 时把本核的 chunk 逆序处理（L438/444-450/511），blockIdx==0 每轮 `workGm(0)+=1`（L483/672）——相邻两次调用交替正/反访存顺序，抗 L2/SetCache 抖动，全族孤本。
- 公式带"步骤1-10"注释（L132-157 fp32 / L281-313 半精度），与官方基线话术一致；半精度 8 段 float work 区一次 Cast 2·size 后分段取（L91-94/274-279）。y_grad 绑定未读（L17）。workspace 256B 预留（host L16-20）。

### 1.7 彳亍口巴（S5/基础性能/彳亍口巴/GluGradJvp，host 117+10 / kernel 421 行）

- 三类三分支：`KernelGluGradJvp_float1`（TKey1，interval<1728：整 interval 进 UB，blockCount=tileDataLenght 行叠搬，copyParams1 srcStride=interval·4，L170-180）、`KernelGluGradJvp_float`（TKey2，逐行按 3488 列扫，L54-107）、`KernelGluGradJvp_half`（TKey3，fp16/bf16）。tileDataLenght=3488(fp32)/4448(fp16) 硬编码（L28/277）。
- **fp32 公式偏离题面**（L85-95）：完全不用 x/y_grad 之外的张量——`out_a=(v_y+v_b·(1−xg_a))·xg_a`、`out_b=out_a·xg_b+(v_a(1−xg_a)−v_b·xg_b)·xg_a`，即把 x_grad 两半当成 sig/glu 系数直接乘，**与其自身 fp16 路径（题面公式）不一致**（详见四）。
- fp16 类（L252-397）反而最绕：读 x 两半手写 sigmoid（L342-347 Exp 版），**借用 vyLocal 缓冲区装 x_grad 前半**（L312），全程 `ReinterpretCast<float>` 在 fp16 缓冲上做 float 运算（L351-366），输出 `CAST_RINT`（L367-368）。
- host BLOCK_DIM 上限 40（L27-28）；TKey 按 `interval<1728` 分（L39-46）。

### 1.8 榴莲真好吃（S5/挑战性能/榴莲真好吃/GluGradJvp，host 138+15 / kernel 24+209+190+183+103 行）

- host 把 shape 折成 HI·J·KS 三元（L24-33：dim 前积=HI、dim=J、dim 后积=KS），按 `blockSize=J·KS/2·dtypeSize` 均分 40 核（aivNum=40 硬编码 910B，L37）；fp32 按 `hi_block_size≤2048` 分 TKey2/3，半精度 TKey1（L60-71）。
- 4 个 kernel：`KernelGluGradJvp16`（半精度，临时 inputTmpBuf 队列逐张量 cast 后入 float 大缓冲，16.h L66-119）、`KernelGluGradJvpFp32`（双缓冲，fp32.h L50-142）、`KernelGluGradJvpFp32Small`（hi_block 小时 blockCount 行叠搬单缓冲，fp32_small.h L51-144，v_y 拷贝参数与别不同还留了"毒瘤是这个！"注释 L69）、`KernelGluGradJvpSca`（**标量兜底类，host 从不选它，死代码**，sca.h 全文；bf16 分支用 ToFloat+SetValue 逐元素）。
- 公式表述全族最清晰（sca.h L47-49、fp32.h L86-122 步骤注释 1-5），收尾用 **FusedMulAdd**（fp32.h L122，全族少数派）；输出 a/b 交错 DataCopyPad（L138-139）。
- UB 预算按 160KB 显式写死：`min(hi_block_size·4, (160/8)·1024/BufferNum)`（fp32.h L36）、fp16 用 (160/10)（16.h L37）。

### 1.9 银银是小猫（S5/挑战性能/银银是小猫/GluGradJvp，host 148+13 / kernel 470 行）

- 两类：`KernelGluGradJvp`（TKey1：fp32 且 dataNum<6144，整 interval 进 UB，BUFFER_NUM=1；x_grad/y_grad GM 绑定**被注释掉**，kernel L23-24，fp32 公式完全不依赖它们）与 `KernelGluGradJvp1`（TKey2 其余：fp32 大 shape 走同款公式 L295-323；fp16/bf16 走 8 个 float TBuf cast 路径 L324-375）。
- **fp32 与 fp16 公式不同族**：fp32 = 手写 sigmoid（Muls/Exp/Adds/Div，L88-92）后 `out_a=(db(1−sig)+v_y)·sig`（L94-98）——漏 grad_x_a 因子；fp16 = 题面公式 `out_a=xgrad·db(1−sig)+v_y·sig`（L352-354）、out_b 用 `db·xgrad`（L370）。
- InitBuffer 全部 `+32` 字节兜底（L39-45）；fp16 输出 `CAST_RINT`（L356/374）。host：BLOCK_DIM≤40（L36-45）、TKey 判定 `inputBytes==4 && dataNum<6144`（L47-54）。

---

## 同源对照表

| # | 队伍 | md5(归一) | 与他队关系 | 独立性结论 |
|---|---|---|---|---|
| 1 | HustAga | 928d6336… | 无匹配 | 独立 |
| 2 | NoOne | e7f7832e… | 无匹配（CANN 官方 glu 模板衍生） | 独立 |
| 3 | Tangefly 主版 | 6f5582e5… | 与 backup 同作者两代（diff 1005 行） | 独立 |
| 4 | Tangefly backup | f1f30711… | 主版前身（fp32 桩） | 独立（废弃） |
| 5 | 双点博物馆真好玩 | fb18e2a0… | 无匹配 | 独立 |
| 6 | 孵蛋 | 9328d440… | 无匹配（.ipynb_checkpoints 与本体 0 diff） | 独立 |
| 7 | 彳亍口巴 | a8e7d07e… | 无匹配 | 独立 |
| 8 | 榴莲真好吃 | ff3e4d23… | 无匹配 | 独立 |
| 9 | 银银是小猫 | c590e8c7… | 无匹配（k56 报告其尾部注释留有彳亍口巴框架痕迹，代码层面独立） | 独立 |

各项目内 `.ipynb_checkpoints` 与本体 md5 一致（孵蛋 kernel 0 diff；双点 host 0 diff），已归并不重复计。

---

## 二、好在哪里（可学）

1. **MulAddDst 收尾两个加法**（孵蛋 kernel L106/121/142/157；榴莲 fp32.h L102/124；双点 L163/174；Tangefly 用 Add 等价实现 L200/216）：JVP 两输出各有一个"乘累加"尾项，用 MulAddDst 免一条独立 Add/Mul 指令，全族 4 家采用。
2. **FusedMulAdd 压 out_b 尾项**（榴莲 fp32.h L122 / fp32_small.h L124 / 16.h L138）：`dgrad_x_b = grad_x_a·X + Y` 一步完成，比 Mul+Add 少一条。
3. **1/sig 一次算、Div 四次复用**（NoOne float.h L55-76）：算出 r=1+exp(−b)=1/sig 后，所有"·sig"都写成 Div(x,r)，省掉独立 Sigmoid 调用与中间 sig 张量——简洁优先的取舍（Div 比 Mul 贵，见五）。
4. **3 参 Sigmoid 复用输出队列当 workspace**（Tangefly kernel L187-188/722-723/1006-1007）：`ReinterpretCast<uint8_t>` 把 outLocal1 临时给 Sigmoid 当 tmp，省一块 TBuf 与 UB 预算。
5. **单队列 6 段布局**（孵蛋 L24/L238-243）：a/b/da/db/dgrad_glu/grad_x_a 共用一个 inQueue，EnQue/DeQue 各一次，队列同步开销减半（对比 Tangefly 8 个 inQue）。
6. **padTimes 行叠满 UB**（双点 nobcastFast.h L106-113/133-176/201-204；同思路榴莲 fp32_small.h L59-70、彳亍口巴 float1 L170-180、孵蛋 ProcessSlice1/2 L192-232、Tangefly Expand L379-418）：小 interval 时用 DataCopyExtParams blockCount>1 + srcStride 把多行堆进一个 tile，一次 Compute 摊薄指令发射与队列出栈。五家独立收敛到同一手法。
7. **workspace 计数器交替正反遍历**（孵蛋 L438-450/483/511/672）：用 workspace 首整数奇偶轮换 chunk 处理顺序，抗连续调用下的 L2 命中率抖动，零额外成本。
8. **dim 由 shape 差分推断**（孵蛋 host L28-37）：不信任 attr，直接比较 y_grad 与 x 的 shape 找首个不一致维——对 attr 传错有自愈性。
9. **官方模板级 tiling 工程**（NoOne host L90-404 + glu_tiling_kernel.h）：baseRow/baseCol 双维优选、512B L2 对齐、DataCopy 65535/4095 上限退化、double-buffer 关闭启发式（每核 tile==2 时省一半队列）、非 32B 对齐专用 DataCopyPad 路径——直接从 CANN glu 官方模板迁移，覆盖边角最全。
10. **dtype 分化舍入**（Tangefly L753-758）：fp16 回写 CAST_ROUND、bf16 回写 CAST_RINT；榴莲 16.h L133/147、双点 L549-550 同款意识。vs 无差别 CAST_RINT/CAST_ROUND 的其余各家。
11. **UB 预算显式按 buffer 数除**（榴莲 fp32.h L36 `(160/8)·1024/BufferNum`、HustAga host L43-48 `/10 or /30`、双点 host L30-38 `ubDataNumber 11/35`、Tangefly dataNum 10/20/30）：数清楚"这个 tile 里活着几个 buffer"再定 tile 长，是 UB 不爆的基本功；榴莲把 160KB 写成显式常数可读性最好。
12. **死分支也留档**（榴莲 sca.h 标量兜底全类；银银 kernel L210-240/446-471 注释旧版）：调试期逐元素版本留档，便于精度仲裁时 diff——但要注意死代码必须确保 host 不会选中（榴莲 host 只发 TKey1/2/3，安全）。

## 三、不容易想到的（需要注意）

1. **y_grad 在本算子里数学上多余**：JVP 对线性映射求导，y_grad 的因子已折叠在 x_grad 前半（grad_x_a=y_grad·sig(b)）。7/9 实现绑定 y_grad GM 后从不读取（NoOne single.h L35、孵蛋 L17、Tangefly L156 只搬不算、双点 L33、银银 fp32 L23-24 注释掉）。读题时容易把 5 输入当成 5 个都要用的张量。
2. **sig 可以不显式存在**：NoOne 全程只有 1/sig（float.h L57），双点/银银/彳亍口巴 fp16 用手写 Exp 版 sigmoid，孵蛋/榴莲/Tangefly 用 Sigmoid API——同一公式四种 sig 获取路径，UB 与指令配比完全不同。
3. **题面公式与"自推微积分 JVP"不等价**：若按 glu_grad 解析微分自推，会推出带 y_grad·sig(1−sig) 的形式；而题面把 y_grad 因子折叠进 grad_x_a（x_grad 前半）。HustAga fp32 / 银银 fp32 / 彳亍口巴 fp32 三条路径正是自推时丢因子/换因子的产物（见四）。**拿到 JVP 类算子先抄题面公式，不要自推。**
4. **x_grad 后半（grad_x_b）全族无人使用**：所有实现的 copyIn 只搬 x_grad 前半（榴莲 fp32.h L68、孵蛋 L64、双点 L84、Tangefly 搬了 L155 但不算 L175）。看到"对称输入"就想成对使用是惯性错误。
5. **workspace 当跨调用计数器**（孵蛋 L438/483）：workspace 语义是"本轮临时空间"，用它存跨调用状态（奇偶计数）虽然能跑（框架不清零大块 workspace），但依赖框架行为，属高阶取巧。
6. **Sigmoid 的三参形态**（Tangefly L188）：高版本 CANN 提供 `Sigmoid(dst, src, uint8 tmp, len)`，tmp 可用任意≥len 字节的缓冲顶替——多数人只知道两参版。
7. **非 32B 对齐列要单独预算**（NoOne glu_tiling_kernel.h L103-105/142-163）：colLen 非 32B 对齐时每行搬进 UB 会尾部补 32B，tileLength 必须按 AlignUp(colLen) 预算，否则 UB 越界或脏读；DataCopy 的 blockLen/stride 单位在对齐/非对齐时一个是 32B 块一个是字节（L123 注释）。
8. **DataCopy stride 上限 65535/4095**（NoOne host L41-43、MustBeSingleBaseRowLen L285-294）：colLen·2−baseColLen 超限时 baseRowLen 必须退化为 1——大 interval 场景逐行搬是硬约束不是选择。
9. **手写 sigmoid 的 bf16 陷阱**（双点 fp16 类同时服务 half 与 bf16，kernel L15-27）：bf16 直接 Exp 精度劣于升 float 后算（双点在 cast 域算，L490-496，正确）；但 sca 型兜底若在 bf16 域内算会踩精度坑（榴莲 sca.h L33-44 用 ToFloat 升 float 再算，是对的）。
10. **fp32 与 fp16 的 tiling 阈值不能共用**：彳亍口巴 `interval<1728`（fp32，host L39）、银银 `dataNum<6144`（host L47）、榴莲 `hi_block_size≤2048`（host L62）、孵蛋 chunksize 1792/2560（L384）——同一"整块进 UB"判据各家阈值差 3 倍，因为 fp32 UB 里活的 buffer 数不同（10 vs 20+），照抄必翻车。

## 四、容易想错的（要避免）

### 4.1 这份代码自己写坏的（反面，勿抄）

| 反面 | 位置 | 错法 | 正解 |
|---|---|---|---|
| fp32 公式漏 grad_x_a 因子 | 银银 kernel L94-114（TKey1 与 TKey2 的 float 分支同款） | `out_a=(db(1−sig)+v_y)·sig`，把题面的 `grad_x_a·db(1−sig)` 写成 `sig(1−sig)·db`——**自推时丢了 y_grad 因子**；其自身 fp16 路径 L352-354 反而是对的 | 抄题面公式（榴莲 sca.h L47-49） |
| fp32 公式同款偏离 | 彳亍口巴 kernel L85-95（TKey1/2 两个 fp32 类同款） | `(v_y+v_b(1−xg_a))·xg_a` 把 x_grad 前半直接当 sigmoid 系数乘，out_b 还把 x_grad 后半当 glu 用（L88-89），一个张量两处含义 | 题面公式 |
| fp32 公式同款偏离 + 错槽位 | HustAga kernel L148-161 | fp32 不读 x_grad，且把 **y_grad 槽位**当公式中的 a（L154 用 x1Gm=y_grad 做 out_a·(a−glu) 项）；其 cast 路径 L203-204 用了 x_grad 但 a 仍取自 y_grad 槽位 | a 应读 x 前半；grad_x_a 读 x_grad 前半 |
| 尾核偏移差一 | Tangefly backup kernel L66-71 `(coreId-1)`、L73-78 尾核长度用 headCoreGroupNum | 尾核数据重叠/漏算；主版 L66-71 已修为 `(coreId-headCoreNum)` | 大小核偏移公式固定为 `head · headLen + (id-head)·tailLen` |
| 主循环禁用 + 桩实现 | Tangefly backup kernel L113 `j<0`、L188-189 Adds(x,0) 透传、L229-235 TKey1/2 空体 | 半成品当备份留着，编译期发现不了语义缺失 | 废弃版本应删除或标注 NOT-FUNCTIONAL |
| host tensor 索引笔误 | Tangefly 主版 host L89 `vxTotalLength=GetInputTensor(3)`（应为 4） | 该值未参与 tiling 决策，暂无害，但复制粘贴隐患 | 逐行核对 tensor index |
| op_def 输入名不一致 | 双点 host L132 `Input("grad_x")`（全族其余为 x_grad） | 位置绑定侥幸能跑，改名/重排场景即崩 | 以题面签名为准 |
| process 循环内改成员 | 双点 nobcastFast.h L283-286 `padTimes = coreBatch - batch`（改的是成员变量） | 第二个 batch 循环（半精度路径 L691-694 同款）padTimes 被永久改小，后续迭代行为漂移 | 用局部变量承接余量 |
| 死类占位 | 榴莲 sca.h（host 无 TKey 通路）；双点 fp16 类当 bf16 用（kernel L21-27 无独立 bf16 校准） | 死代码被后人当活代码抄；bf16 与 fp16 共用 CAST_ROUND 回写（L549）未按 dtype 分舍入 | 死代码删除或注释封口；bf16 用 CAST_RINT（Tangefly L757） |

### 4.2 读者容易踩的坑（题面/移植层面）

1. **sig'(b)=sig·(1−sig) 的惯性**：题面公式里那项**不是** sig'·v_b，而是 `grad_x_a·(1−sig)·v_b`——y_grad 因子已折叠在 grad_x_a 里。把 sig(1−sig) 直接写进 kernel 就是银银 fp32/彳亍口巴 fp32/HustAga fp32 的翻车路径。
2. **别自推 JVP 修题面**：按 glu_grad 解析微分得到的式子与题面公式在 v_a/v_b 项的因子分配上不同（grad_x_a=y_grad·sig(b) 时自推需除回 sig，题面不需要）。7 份通过实现全部按题面抄写。
3. **fp32 阈值/UB 预算逐家不同**（见三-10），迁移 tiling 参数必须连同"该 dtype 下活着的 buffer 清单"一起搬。
4. **x_grad/y_grad 语义靠题面不靠命名**：x_grad 形状同 x（2·chunk），y_grad 形状同 glu 输出（chunk）——用 shape 就能区分，别按名字猜（HustAga 把 y_grad 当 a 用就是命名误导的产物）。
5. **交错布局**：x=[a行,b行] 每行 2·chunk 交错（非 [a块,b块] 大块），所有 copyParams 的 srcStride/dstStride 都按 iterStep/2 设计（双点 L106、彳亍口巴 L91、HustAga L91）；当成大块布局搬直接全错。
6. **半精度回写舍入方向**：half 用 CAST_ROUND、bf16 用 CAST_RINT（Tangefly L753-758）；全用 RINT 会在 fp16 边界差 1ulp。
7. **DataCopyPad 尾块**：interval 非 32B 倍数时尾块按对齐长度算进 UB、按真实长度写回（孵蛋 L49-55 CopyOutPad 分流、彳亍口巴 tailDataLenght_32 L32）；忘记对齐长度进 UB 会让非对齐行的 Compute 读到脏数据。
8. **多行叠搬时 dstStride=0 但写回要 dstStride 补行距**（双点 copyOutPad L201-204、孵蛋 CopyOutLines L211-223）：进 UB 密排、出 UB 交错，两个 stride 方向相反，写反一行全歪。

## 五、横向对比表 + 与我方可迁移清单

| 维度 | 孵蛋 | NoOne | Tangefly | 榴莲真好吃 | 双点博物馆 | HustAga | 彳亍口巴 | 银银是小猫 |
|---|---|---|---|---|---|---|---|---|
| 公式族 | 题面✓ | 题面✓ | 题面✓ | 题面✓ | 题面✓ | fp32偏离 | fp32偏离/fp16✓ | fp32偏离/fp16✓ |
| sig 获取 | Sigmoid API | 1/sig+Div×4 | 3参Sigmoid | Sigmoid API | 手写Exp+Div | Sigmoid API | 手写Exp(fp16) | 手写Exp+Div |
| 收尾指令 | MulAddDst×2 | Add/Sub | Add | FusedMulAdd+MulAddDst | MulAddDst×2 | MulAddDst×2 | Sub/Add | Sub/Mul/Add |
| 多行叠搬 | Lines路径✓ | baseRow✓ | Expand✓ | Small✓ | padTimes✓ | Kernel_1✓ | float1✓ | ✗ |
| 双缓冲 | ✓(2) | ✓(2,可关) | ✓(1/2) | fp32✓ fp16✗ | ✗(1) | ✗(1) | ✓(2) | ✗(1) |
| fp16→fp32 cast | 一次整体Cast | 逐张量Cast | 逐张量Cast | 逐张量Cast | 逐张量Cast | 逐张量Cast | 借缓冲Reinterpret | 逐张量Cast |
| tiling 工程度 | 高(3级路径) | 最高(官方模板) | 高(6 TKey) | 中(3D HI/J/KS) | 中(padTimes) | 低(2 TKey) | 低 | 低 |
| 非对齐colLen | Pad分支 | 专路径✓ | ✓ | ✓ | Pad分支 | PadPad | PadPad | PadPad |
| 舍入分化 | ✗ | ✗ | ✓ | ✓(部分) | ✗ | ✗ | ✗ | ✗ |
| 特殊技巧 | workspace奇偶反序 | DB关闭启发式 | Sigmoid借UB | 显式160KB预算 | 行叠满 | — | 缓冲借用 | +32兜底 |

**跨实现独立收敛点**（无拷贝证据却同构）：①题面公式 7 家一致（含 MulAddDst 收尾形态）；②多行叠搬 5 家独立实现；③手写 Exp-sigmoid 4 家（NoOne 变体为 1/sig）；④"整 interval 进 UB vs 行内切块"两分法全族共有。

### 与我方可迁移清单

1. 题面公式模板 + 逐项因子核对表（榴莲 sca.h L47-49 为准）——移植任何 JVP 类算子先建此表。
2. 孵蛋的 6 段单队列 + workspace 奇偶反序访存（L24/438-450）——零成本抗 L2 抖动。
3. Tangefly 的 3 参 Sigmoid 借 UB 技巧（L187-188）与 dtype 分化舍入表（L753-758）。
4. NoOne 的官方 tiling 计算器骨架（baseRow/baseCol 优选 + 65535 退化 + DB 启发式）——glu 系算子直接复用。
5. 双点的 padTimes 行叠满方案（nobcastFast.h L106-204）——小 interval 场景的通用提速件。
6. 榴莲的 FusedMulAdd 收尾（fp32.h L122）与显式 160KB UB 预算写法（L36）。
7. 孵蛋的 dim-shape 差分推断（host L28-37）——attr 容错。
8. 反面清单：fp32 自推丢因子（银银 L94-114 型）、尾核偏移差一（backup L66 型）、循环内改成员（双点 L283 型）——列入评审 checklist。
