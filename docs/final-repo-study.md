# 决赛开源仓研读：gcw_OTnEiQgj 的提速技巧

**重要更正**：这个决赛仓的决赛题是 **FusedDisconnectorKeypointSoftArgmax**（隔离开关关键点热图 + Soft-Argmax），**不是 Radius**。
所以「对半砍」不是施展在 Radius 上的原招，只能按"机制可迁移性"借用。每条标 **【原文】**（读到的代码/引文）或 **【推断】**（我的判断）。
抓取时间 2026-11-16 18:2x，commit `b64f2e27`（master）。匿名 `web_fetch` 目录页可用但连点两次即限流（"当前访问频次受限，请登录后继续访问"）；
`/api/v3/repos/.../contents/...` 返回 404 不可用；最终用 `git init`+`sparse-checkout`+`fetch --depth 1` 落在 `%TEMP%\elec_final_repo`（**未写入工作区**）。
下文 `K/` 均指 [`.../final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/`](https://atomgit.com/cann/elec-ops-inspection/tree/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel)。

## 一、仓库结构

【原文】[`final/`](https://atomgit.com/cann/elec-ops-inspection/tree/master/2026_elec_operator_competition/final) 下只有两个子目录：`problems/`（整篇就一行"决赛problem算子目录"）和 **`submissioins/`**（平台把 submissions 拼错了，路径必须照抄）。仓里另有 `preliminary/`（预赛，34 个队目录）。

| 路径 | 队名 | 内容 | 规模 |
|---|---|---|---|
| `final/submissioins/gcw_OTnEiQgj/` | 提交团队 gcw_OTnEiQgj | 910B 上"热图预测 + Soft-Argmax 融合" | op_kernel 10 个 .h ≈ **156 KB** |
| `final/submissioins/xdInternet/` | 队名"尼古"，CANNJudge 用户 xdInternet | 同题独立实现（自称 v13；PR #132 写"CPU Mock 137/137 组通过"） | op_kernel 8 个 .h ≈ 107 KB |

【原文】`problems/README.md` 全文 = `决赛problem算子目录`；`submissioins/README.md` 全文 = `决赛submission算子目录`；gcw 的 [`README.md`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/README.md) 全文只有一句算子描述。**三份都无分数、无排名、无 µs、无题解、无性能笔记；kernel 代码零注释（只有 Apache 头）。**
⟹ **分数拿不到**（要补得去榜单侧）；下面全部结论都是 **反推自源码**，不是作者的自述。
【原文】同作者在 `preliminary/submissioins/gcw_OTnEiQgj/code/` 下另有 `lstsq` 与 `treelinemindistance`（几何最小距离类，跟 Radius 亲缘更近，见 §四末）。

## 二、gcw_OTnEiQgj 的做法（逐条，带出处）

**① 16 档编译期 shape 特化。** `tiling_key_*.h` 声明 `SHAPE_MODE` 取 0…15；入口按 `<12 / <15 / else` 三分派（[`fused_..._soft_argmax.cpp:31`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/fused_disconnector_keypoint_soft_argmax.cpp)）【原文】：
```cpp
if constexpr (SHAPE_MODE < 12ULL)      elec::impl::EntryModeFixed<SHAPE_MODE>(...);
else if constexpr (SHAPE_MODE < 15ULL) elec::impl::EntryModeVar<(uint32_t)(SHAPE_MODE-12)>(...);
else                                   elec::impl::EntryModeFull(...);
```
[`kpt_p1.h:31-52`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p1.h) 把三个真实网格写成 `GridTrait<0..2>`（48×64 / 64×64 / 72×96），其余落默认网格。**为什么快**：H/W/UB 偏移/`reps`/循环上界全变 `constexpr`，运行期没有除法与动态循环。

**② host 侧 4×3 LUT 选路，不是逐 shape 硬编码**（[`op_host/...cpp:75-98`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_host/fused_disconnector_keypoint_soft_argmax.cpp)）【原文】：
```cpp
static constexpr PlanItem kPlanLut[4][3] = {
  {{0U,3U,12U},{1U,3U,12U},{2U,4U,16U}},  {{3U,3U,24U},{4U,3U,24U},{5U,3U,24U}},
  {{6U,2U,24U},{7U,2U,24U},{8U,2U,24U}},  {{15U,0U,1U},{10U,2U,32U},{11U,2U,32U}} };
```
行 = batch 1…4，列 = grid tag，值 = (mode, parts, cores)。**"少量设计覆盖多用例"的正面样板**（符合我们"别只认 8 个 shape"的纪律），且他**留了 mode 15 通用档**。

**③ FIXED 路径彻底不碰 tiling 结构体。** [`kpt_p8.h:114-173`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p8.h) 的 `EntryModeFixed` 里**没有** `REGISTER_TILING_DEFAULT`/`GET_TILING_DATA_WITH_STRUCT`；要 stride 就直接解 GM 指针（[`kpt_p3.h:232-234`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p3.h)）【原文】：
```cpp
const __gm__ FusedDisconnectorKeypointSoftArgmaxTilingData * const tdGm = (const __gm__ ...*)tiling;
const float stride = tdGm->stride;
```
对照：`kpt_p8.h:181-182`（VAR 档）与 `kpt_p9.h:438-439`（FULL 档）都用了 `GET_TILING_DATA_WITH_STRUCT`。**这正是我们线索里"~3 µs 一次"那条，作者自己在热路径上绕开了。**

**④ 纯 AIV，不要 AIC；`blockDim = B×4×S`。** `kpt_p8.h:116-118`【原文】`if ASCEND_IS_AIC { return; }`；`kpt_p1.h:83`【原文】`N_CORES = B * DIM_C1 * S`（`DIM_C1=4` 通道数，S = 沿 H 切几刀）。实际核数 **12 / 16 / 24 / 32**，按用例选，**不贪 40**。

**⑤ 沿 H 切 S 段 + GM 上链式 slot 归并。** 每核只算 `R=H/S` 行，把局部 `(max, Σexp, Σexp·u, Σexp·v)` 写进 GM 一个 slot，下游核读回用 `JoinStatPair` 合并（[`kpt_p5.h:102-121`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p5.h)，含 max 重缩放 `EvalPolyExp`）。更狠的是**把四个 float 压成一个 u64** 再写（`kpt_p5.h:22-44` `PackVec64`，各截 19/21 bit）：
```cpp
const uint64_t pkt = (uint64_t)bits0 | ((uint64_t)bits1 << 22U) | ((uint64_t)bits2 << 43U);
```
**为什么快**：归并状态 8 B 一次对齐写，不要 12–24 B，也不要原子。

**⑥ 底层向量 intrinsic，`reps` 一次到底。** 全篇不用 `AscendC::Add`，而是裸 `vmuls/vaxpy/vadds/vexp/vcmax/vcgmax/vcadd/vgather`。范式是 [`kpt_p0.h:184-196`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p0.h) 的 `VecAddSpan`【原文】：
```cpp
const uint32_t full = count >> 6U;                  // reps = 元素数/64
if (full > 0U) OpVadd(pD, p0, p1, (uint8_t)full);   // 整段一条指令
if (tail > 0U) { ApplyVecMask(tail); OpVadd(pD+off, ...); set_vector_mask(~0ULL, ~0ULL); }
```
**全仓最值钱的一条**：一行数据 = 一条指令，不是 64 次标量；尾巴用 `set_vector_mask` 收，不另开分支。

**⑦ 3×3 卷积 = 9 条原地累加，无独立累加缓冲。** `kpt_p7.h:38-71`【原文】`ApplyTap9` 把 9 个 tap 全累加进 `s0/s1/s2`，其中 `s0` 就是输入平面自己（[`kpt_p7.h`](https://atomgit.com/cann/elec-ops-inspection/blob/master/2026_elec_operator_competition/final/submissioins/gcw_OTnEiQgj/code/fuseddisconnectorkeypointsoftargmax/op_kernel/kpt_p7.h) 的 `RunGrpStep` 里 `ApplyTap9(yp, f, f1, f2, kw)`）：
```cpp
ApplyTap1<FIRST_P>(yp.pY0, s0, kw.w0, yp.reps0);   // 首 tap: vmuls 覆盖写
ApplyTap1<FIRST_P>(yp.pY1, s0, kw.w1, yp.reps0);   // 后续:  vaxpy  dst += src*w
```
**为什么快**：输出平面复用输入平面 ⇒ 少一份 M float 的写+读，等于这段 UB 流量**对半**。

**⑧ 折半归约 + 倍增建表。** `kpt_p4.h:164-175`【原文】：
```cpp
uint32_t r1 = R - (R >> 1U);                               // 上半段 = ceil(R/2)
OpVadd(sb.pWork1, sb.pWork0, sb.pWork0 + (r1 << 6U), h1);  // 下半加到上半 → 折半
OpVadds(sb.pWork1 + (h1<<6U), sb.pWork0 + (h1<<6U), 0.0f, ...);
```
再对 `r1` 重复一次。反方向（倍增）见同作者 `tree_pairs.h:init_offsets`：`for (filled=8; filled<max_n; filled*=2) Adds(offsets[filled], offsets, filled*24, filled);`
**这是字面意义的"对半"**，但它作用在**已经很短的尾部**（R 行级，R ≤ 36），不是全题瓶颈。

**⑨ 零权重短路。** `kpt_p7.h:475-482`【原文】先只比两个 uint32，命中才做全量校验：
```cpp
if (__builtin_expect(((const __ubuf__ uint64_t*)pW)[0] & 0x7FFFFFFF7FFFFFFFULL) == 0ULL, 0)) {
    if (TestParamBuf(weight, bias, CfgT::SlotY(6U))) { ...; return true; } }   // 全 0 → 快路
```
`TestParamBuf`（`kpt_p3.h:193`，内部 `:214` 调 `FoldBits1152`）把 1152 个权重**剥符号位后全 OR 折叠**，归零即判"权重全 0"⇒卷积输出恒等 bias ⇒ 热图均匀 ⇒ Soft-Argmax 恒为图像中心；`EmitConstBlk0`（`kpt_p3.h:229-246`）按 batch 直接写常量，**且只有 block 0 写，其余核 return**。该用例从"读全图算卷积"坍缩成"写几个常量"——不是对半，是数量级，**但只对这类输入成立**。

**⑩ 一堆 µs 级零碎（都值得抄）**【原文】：① `kpt_p8.h:141`/`kpt_p9.h:437` 入口一句 `AscendC::InitSocState();` 取代手写几十组 `SetFlag/WaitFlag` 初态，需要时再用 `SetMaskNorm()+set_vector_mask(~0ULL,~0ULL)`；② `op_host:136` `td->f0 = (tauVal>0.0f)?(1.0f/tauVal):1.0f;` 倒数在 host 算；③ `op_host:33-38` `static const uint32_t coreLim = [&]{...GetCoreNumAiv()...}();` 平台查询只做一次；④ `kpt_p3.h:116` `const uint32_t rotOff = (blockIdx & 7U) << 7U;` 每块把权重读入位置旋转 128 B 错开 UB bank；⑤ `op_host:144-149` `SetBlockDim(cores)` + `ws[0]=0`；⑥ `kpt_p3.h:29-35` `EncodeTag` 把编译期常量打包成 u64 传给 `noinline` 函数，避免模板实例爆炸。

**⑪ 对照组：xdInternet 的差异**【原文】。① `op_kernel/*.cpp:86` `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);`（整 TU 级声明）；② `op_host:307/337` 用了 `SetScheduleMode(0)` / **`SetScheduleMode(1)`（batch 调度）**，gcw 没用；③ `op_host:71` `sysWs = platform.GetLibApiWorkSpaceSize();` —— 他调了高层库 API 所以必须给 sys workspace，**而 gcw 全用裸 intrinsic 才做到 `ws[0]=0`**（对我们的 workspace=0 硬规则有直接指导意义）；④ `op_kernel/*.cpp:88` 一进门就 `GET_TILING_DATA_WITH_STRUCT`，**没有** gcw 那种规避。

## 三、「时间对半砍」到底是哪一招

**先说实话**：仓里**没有任何文字**把这个说法落到某一条上——无 README 说明、kernel 零注释、`--depth 1` 只有一条批量导入 commit `b64f2e27`（1331 files / 256053 insertions），拿不到"某次提交把时间减半"的证据链。所以下表是按"能对 µs 级用例产生 ~2× 的机制"排序的候选。

| 候选 | 机制 | 强度 | 依据 |
|---|---|---|---|
| **A. 干掉 tiling 结构体拷贝 + 整套固定开销** | 不调 `GET_TILING_DATA_WITH_STRUCT` 改 `tdGm->field` 直读；`InitSocState()` 一句归零；`1/tau` 预算 | **大概率** | §二③⑩ 三处并存且**只出现在快路径上**——作者是有意识把热路径固定开销清零。对 6–9 µs 用例，一次 ~3 µs（我们的实测口径，非他文档）的结构体拷贝就是"对半" |
| **B. 一行 = 一条 `reps` 指令 + 9 tap 原地累加** | `VecAddSpan` 用 `reps=count>>6` 一次发完；卷积累加复用输入平面 | **大概率** | §二⑥⑦。把标量链换向量、UB 流量对半——"时间对半"最直白的物理解释 |
| C. 折半归约（字面"对半"） | `r1=R-(R>>1)` 下半加上半，log 层收尾 | **确认代码存在，但属局部** | §二⑧。作用域只有 R 行，我不认为它单独能砍一半 |
| D. 零权重短路 | 权重全 0 → 直接发射常量 | **确认代码存在，但只在退化输入生效** | §二⑨。若测试集真有"全 0 权重"那格是 10× 级而非 2×；**这正是纪律⑥"一个 WA/RE 不是速度数据点"要警惕的东西** |
| E. 沿 H 切 S 段提升并行 | cores=B×4×S，串行链除以 S | **猜测** | LUT 里 parts 确实 2/3/4，但同用例 cores 也从 12 涨到 24/32，"分段收益"与"加核收益"无法分离，需真机 A/B |

**我的判断**：只能押一条的话押 **A+B 组合**——两者都是"每次启动都要付的钱"，在 10 µs 量级上叠加正好是"对半"。D 属于榜单上的"快得可疑"，不应作为主要学习对象。

## 四、按「对我们 Radius 的收益/风险」排序的可迁移清单

前提：现状 = 纯标量、AIV_ONLY、`blockDim=8`、按 query 切块、每 query 线性扫 `x[ptr_x[b], N)`；TP1 45–56 µs vs tbest 9.16 µs（差 5×）。

| 序 | 改动点 | 预估收益 | 验证成本 | 风险 / 契约 |
|---|---|---|---|---|
| **#1** | `blockDim` 8→40，索引改 `(q_block, x_seg)` 二维切；每 (i,seg) 各写自己那段 | **~5×**（45/5≈9，唯一能单独解释"差 5 倍"的改动） | 低（host 一行 + 索引解码） | **高**：first-K 是"按扫描序取前 K"，分段后必须按**段序**归并，不能按命中先后 |
| **#2** | ① 不调 `GET_TILING_DATA_WITH_STRUCT`，改 `((const __gm__ TilingData*)tiling)->field` 直读；② `1.0f/(r*r)` host 预算；③ 核数查询 `static const` 缓存；④ 入口 `InitSocState()`；⑤ 保持 `ws[0]=0` | 1–5 µs/次；对 9 µs 目标是 **10–50%** | **低**（纯等价变换，但必须真机验） | **低**。性价比最高 |
| **#3** | 向量化距离：`vsub/vmul/vaxpy` 累 3 个分量 → `vcmax`/比较得 ≤r² 掩码 → `vgather` 把命中的 j 收成**有序**列表；`reps` 覆盖整段 | 指令数 ÷64（M 次标量 → M/64 条） | 中–高（要自己写"掩码→有序索引"，须保序） | 中：未命中填充、`vgather` 偏移表构建 |
| **#4** | first-K 保序用"分段各取前 K + 按段序归并"替代串行扫描；未命中填 `(-1,-1)` | O(M) 串行链 → O(M/S)+O(S·K)，与 #1 协同 | 中 | 中：K 大或全命中时归并反超；`r=0` 必须整段 `(-1,-1)` |
| **#5** | host 开 `SetScheduleMode(1)` + `SetBlockDim(activeCores)` | µs 级发射开销；45 µs 起点收益小，**修到 9 µs 后才变可观比例** | 低 | 低（出处 §二⑪②） |
| **#6** | 编译期 shape 特化：Nq/N/K 抽成模板参数，UB 偏移与 `reps` 全 `constexpr`，host 用 LUT 选档 | 去掉所有动态循环与除法（§二①② 的真正威力） | **高** | 高：①源码体积悬崖（他 156 KB，限 ~390 KB）②违反"别只认 8 个 shape"，**必须留通用档**（他留了 mode 15）③编译时间 |
| **#7** | 退化短路：`r≤0`/`x` 段空/`ptr` 相邻相等 → 直接发射 `(-1,-1)` 常量。先做极廉价判定再全量校验 | 只在退化用例；契约要求 `r=0` 整段 `(-1,-1)`，**合法** | 低 | 低，但**别当速度数据点**（纪律⑥） |
| **#8** | 每核 UB 偏移错开 128/512 B（`base + (blockIdx&7)*128`） | 小且难测（纪律③：不预测 Δ<2%） | 低 | 无 |

**关于"算法族"（排序 / 网格哈希 / 分块共享）**：决赛两份代码里**都没有**——都是"沿一维切条 + 向量化 + 归并"，零排序、零空间哈希。
但同仓 `preliminary/` 里 `xjtu_qingmengyaxinghe/code/treelinemindistance/op_kernel/` 出现 `tree_hilbert_keys.h`，配合同目录 `tree_line_prune.h` / `tree_line_prune_screen.h` / `tree_line_prune_verify.h`（剪枝-筛选-复核三段），很像 O(N·M)→O(N log N) 的路子。
【标注】**我只看到文件名，没读内容**，属**猜测**，不能当已核实的结论；要抄这条算法族得单独派一次单文件任务。

## 五、拿不到的部分（如实）

1. **分数/排名/逐用例 µs**：仓内完全没有（三份 README 都一句话）。要补得去榜单侧。
2. **作者自述的题解/性能笔记**：不存在。kernel 零注释，无设计文档。
3. **细粒度 git 历史**：`--depth 1` 只有一条导入 commit，没有可对账的"哪次提交减半"证据链。
4. **匿名浏览限流**：`tree/` 页连点两次即"当前访问频次受限，请登录后继续访问"；`/api/v3/...` 404。**未登录 AtomGit，也未试 fork/PR 侧**。
5. **决赛只有 2 支队**：README 写"各支决赛队伍的提交"，实际该 commit 上只有 `gcw_OTnEiQgj` 与 `xdInternet`（PR 列表 13 个，只合入 2 个决赛提交）。
6. **`treelinemindistance` 未读**：只看过文件名列表与 `tree_pairs.h` 前 70 行。另该文件 UB 偏移出现 164096 这种超 192 KB 的值，**我没搞清它的 LocalTensor 偏移单位**，不敢引用。
7. **`kpt_p9.h` 的 `EntryModeFull` 通用档只扫读未逐行核**（标量参考实现，价值低）。

## 最值钱的一条

**"一行 = 一条指令" + "热路径固定开销清零"，他两件都做了，我们一件都没做。**
落到 Radius：`blockDim` 8→40；再把 `GET_TILING_DATA_WITH_STRUCT` 换成 `tdGm->field` 直读、`1/r²` 预算到 host、入口一句 `InitSocState()`。
前者解释"差 5 倍"，后者解释"剩下的 µs"；两条都是低风险纯等价变换，应今晚就上真机 A/B。
保序风险只在 #1/#4（分段后必须按段序归并，不能按命中先后），**不在 #2**。
