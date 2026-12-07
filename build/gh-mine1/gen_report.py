# -*- coding: utf-8 -*-
"""生成 build/gh-mine1/REPORT.md 与 INDEX.md（纯 LF，无控制字符）。"""
import io
import os

BASE = os.path.dirname(os.path.abspath(__file__))

R = r'''# radius（BallQuery）· GitHub 手法采矿报告

> 采矿人：`gh-mine1`；抓取日期 **2026-11-25**；目标：把四个仓里**真能搬进我们 kernel** 的东西捞出来，
> 一条一条给"引文 + 文件 + URL + 能搬/不能搬 + 为什么"。
> 硬约束：仓库只读、只写 `build/gh-mine1/`、无 git 写操作、未调用任何提交接口。

## 0. 一句话结论

| 仓 | 它是什么 | 对 `radius` 的直接价值 |
|---|---|---|
| `wuooo339/JustKernel` | 多 agent kernel 实验台 + **一份官方 15/15 Pass 的 ConfusionMulGrad 内核** | **只有一条**：短行批量 DMA 的写法与 3.85× 读数（对应我们"写回"段） |
| `justforyou16007/cannbot-skills` | 164 策略卡 + 143 playbook 的昇腾性能知识库 | **最有料**：P94（V→S 往返是主耗时）/P98（<128 走标量）/P96（批量小行一次 Sort）/P137（紧凑 tile + 顺序纪律） |
| `3yearsZhuang/dev-AscendC-3yearsZ` | 6 个 SKILL 的工程/评测方法论 | **四条硬事实**：32 B 变长追加、20–24 核、消融表"每块交接节奏"、探针边界 |
| `hongwei-2026/cann-ascendc-ops-collab` | 三人协作的人机协议 + PReluGradUpdate 全台账 | **两条方法论**：错数指纹定根因、交替复测排窗口 |

**四个仓里一个字都没有 radius / 点云 / BallQuery / kNN 相关代码**（证据见 §1.3）。所以下面全部是"手法"，
没有"现成实现"可抄——这也是本报告的结论：**没有一个仓能给我们一条新算法族，只能给纪律和零件**。

---

## 1. 仓库真实性核验

### 1.1 四个 URL 全部核实存在（GitHub API `repos` 直读）

| 关键名 | 真实 URL | 默认分支 | 最后 push | 库大小 | 全树 blob 数 | 我们落地 |
|---|---|---|---:|---:|---:|---:|
| JustKernel | https://github.com/wuooo339/JustKernel | `main` | 2026-10-22T09:46:30Z | 4 697 KB | 178 | 35 个文件 |
| 3yearsZ | https://github.com/3yearsZhuang/dev-AscendC-3yearsZ | `main` | 2026-11-05T14:08:24Z | 134 KB | 64 | 22 个文件 |
| cannbot | https://github.com/justforyou16007/cannbot-skills | `master` | 2026-11-04T06:14:13Z | 20 101 KB | 4 737 | 70 个文件 |
| collab | https://github.com/hongwei-2026/cann-ascendc-ops-collab | `main` | 2026-11-19T09:09:19Z | 25 857 KB | 2 779 | 38 个文件 |

> **题面里的文件数口径要改**：交接任务写"cannbot ~60 个文件""collab ~120 个文件"，实际是 **4 737 / 2 779** 个 blob。
> 仓库名四个都逐字命中，没有大小写/连字符需要修正。

**抓取方式**（脚本 `build/gh-mine1/fetch.py`，可复跑）：
1. 目录树：`GET https://api.github.com/repos/<o>/<r>/git/trees/<br>?recursive=1` → 落地 `_raw/_tree_<key>.tsv`
2. 正文：`https://raw.githubusercontent.com/<o>/<r>/<br>/<path>`，失败回退 `https://cdn.jsdelivr.net/gh/<o>/<r>@<br>/<path>`
3. 4 次重试、1.2 s × n 退避；已存在且非空的文件跳过。全程 HTTP 200，**无代理**。
4. **2 个 404 是我自己猜错的路径**（`JustKernel: src/aworker/lab/skills/kernel-engineering/SKILL.md`、
   `cannbot: plugins-community/ops-perf-evolution/skills/evolution-strategies/references/SKILL.md`），
   真实文件分别在 `.../lab/resources/skills/` 与上层目录、**已抓到**，**不是仓库缺内容**。`INDEX.md` 里这两行标了 `—`。

### 1.2 读取深度（诚实标注）

| 仓 | 落地 | 逐字读过 | 读了哪些 |
|---|---:|---:|---|
| JustKernel | 35 / 36 | **5** | `README.md`、`examples/confusionmulgrad/verified/source/op_kernel/confusion_mul_grad.h`（重点区间 L440–764）、`src/aworker/lab/iteration.py`（L1–30 / 99–158 / 251–325）、`resources/skills/kernel-engineering/SKILL.md`、`.../evidence-distillation/SKILL.md` |
| 3yearsZ | 22 / 22 | **3** | `references/optimization.md`（全文 135 行）、`references/evidence-learning.md`、`references/validation-layers.md` |
| cannbot | 70 / 71 | **21** | playbooks `P94/P96/P98/P100/P101/P118/P137`、`api-gathermask.md`、`single-core-pipeline/{scalar,vec,no-bound}.md`、`a3/.../scalar_to_vector.md`、`triton-latency-optimizer/.../avoid_scalar_lowering.md`、`a3/profiling_reference/csv_fields_reference.md`、`evolution-world-model/scripts/profiling_evidence.py`（L12–223）、`families/sort_guide.md`、cards `P32/P33/P96/P98`、`perf_12_broadcast_mask.md` |
| collab | 38 / 38 | **5** | `tasks/active/PReluGradUpdate_2329/decisions/DEC001-p102-rollback.md`、`.../explorations/EXP004-mask-always-src1.md`、`people/shared-lessons/PReluGradUpdate_2329/{mask-vs-polarity,select-use-count-overload}.md`、`skills/pitfalls.md` |
| **合计** | **165 / 167** | **34** | 两个 404 都是我猜错路径（见 §1.1 第 4 条） |

**未读完的都在 `INDEX.md` 里逐条列了一句话内容**，不是"没抓到"。逐字读过的共 **34 个文件**。

### 1.3 "没有 radius 内容"是可核查的

```
# 1) 全仓文件树（7 758 条 tree 条目）按文件名/路径匹配 ball|radius|knn|nearest|pointcloud|点云
_tree_JustKernel.tsv          0 / 178
_tree_3yearsZ.tsv             0 / 64
_tree_cannbot.tsv             0 / 4737
_tree_collab.tsv              0 / 2779

# 2) 已落地的 165 个文件正文再匹配 ball_query|ballquery|knn|point.?cloud|点云|radius_search
total hits: 0
```

⇒ 我们的"按空间重排/网格/桶"这一类，**四个仓一个都没做过**。§2 里凡是出现在"预筛/空间索引"名下的，
必须写明"这是我的移植推论 `[UNVERIFIED]`"，不许写成"他们做过"。

---

## 2. 手法清单（按任务要的四类）

### A 类：向量流水里"建候选 / 预筛 / 剪枝"，尤其索引类（grid / sort / bucket / 前缀和 / 压实）

#### A1 归约/乘法不要用 `GetValue` 驱动——`P94` 形态 ε 与 ζ ★最有价值

> "**形态 ε — GetValue 驱动的 matvec**：`for i: qi=qF.GetValue(i); Muls(prod, pit[i*D], qi, D); Add(out, out, prod, D)`，**D 次 V→S 往返是主耗时（实测 qrot kernel scalar 占比 45%）**"
> —— `plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P94_scalar_reduction_to_vector.md` L60
> https://github.com/justforyou16007/cannbot-skills/blob/master/plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P94_scalar_reduction_to_vector.md

> "**形态 ζ — Vector Reduce 后的二次标量聚合**：归约结果被 `GetValue` 收集到标量数组，再在外层标量循环二次累加"（同文件 L61）

> "⚠️ 归约轴对应：改造后为 `out[j] = sum_i q[i]*Pi[j][i]`（沿行归约），与原写法 `out += q[i]*Pi[i][:]`（按列累加）数学等价，但要求 Pi 布局与归约轴一致，必要时配合转置（P26/P59）。**归约结果直接落 UB，全程零 GetValue，不要画蛇添足再加标量读回。**"（同文件 L114）

**能不能搬**：能，而且**正打在我们的病灶上**。我们现在是"每查询 `GatherMask` → `rsvdCnt` 标量回读 → 逐命中标量取下标"，
这在 P94 的taxonomy里同时是形态 ε（GetValue 驱动）＋形态 ζ（Reduce 后二次标量聚合）。
搬的位置：**建候选→计数/取出**。把"每查询一次 V→S"降为"每 query-tile 一次"的关键不是把 GetValue 变快，而是**让计数和结果始终留在 UB 里被向量指令消费**。

#### A2 小规模别向量化：`<64`/`<128` 的两条阈值（同类证据三处互相印证）

> "| 小 count（<64）收益低 | 保留原 SetValue/GetValue；不改 |"
> —— playbooks `P100_gathermask_replacement.md` L165

> "归约维度元素数 ≥ 64（小于此值，标量循环开销可忽略）" —— `ops/ascendc-perf-optimize/.../a3/optimization_patterns/scalar_to_vector.md` L55

> "`constexpr int32_t VECTOR_MIN_SPATIAL = 128;  // 阈值（可基于 profiling 调优）`" + "⚠️ 阈值过低 → 小 case 走向量路径，EnQue/DeQue 开销导致退化（**GroupNorm spatial≈1512 的 case 曾从 2x 退化到 0.027x**）"
> —— cards `P98_hybrid_scalar_vector_dispatch.md` L31 / L102

**能不能搬**：能，但它是**判断工具**不是手法：判题密度 10–20%、每查询命中 20–64 ⇒ 我们的"压实"每一步处理的命中数
正好落在"向量化不划算"区。⇒ 想提速必须**把批量做大**（跨查询/跨块攒），而不是把单查询的压实写得更漂亮。

#### A3 硬件排序的正确用法：小行打包成**一次** `Sort32`

> "小行场景（TopK 3D/4D，rowLength ≤ 32）**多行打包为一次 Sort32(repeat=B) 共享一次 barrier**，加速 2-6x"
> —— cards `P96_hardware_sort_replacement.md` L16
> "**Sort-index hoist**：`CreateVecIndex` 每 kernel launch 只调一次，消除 tile × row 次冗余 Sort dispatch"（同文件 L68）

**能不能搬**：**不能直接搬**（见 §3-N1：排序会毁掉扫描序 first-K 契约），但它给了一条**结构参照**：
把 N 条独立的小活儿合并进一次向量调用、共享一次 barrier，是这批仓里反复出现的加速来源（`Sort32 repeat=B`、`P118` 全核行分摊、JustKernel 批量短行 DMA 都是同一形状）。我们 `QM=512` 外层只并了 x 的重读，**查询维仍逐条串行**——这条参照正对着它。

#### A4 `GatherMask` 内置 pattern 替代逐元素 `SetValue/GetValue`

> "P100 把从连续 tensor 中按固定间隔取元素重组数据（如 RoPE 奇偶分拆、解交织）的逐元素 `SetValue`/`GetValue` 循环，替换为 AscendC `GatherMask` API。**O(1) 条向量指令替代 O(n) 次标量操作，且零拷贝。**"
> —— playbooks `P100_gathermask_replacement.md` L3
> "形态 β — 保底标量解交织：…（**标量 loop 是已知性能杀手，实测比 GatherMask 慢 3-6x**）" —— `P101_gathermask_host_column_split.md` L51

收益量级（官方自评表）："| GatherMask 替代 SetValue/GetValue | **5-20x**（n 较大时）| 低（API 成熟，需 PipeBarrier）|"
—— `a3/optimization_patterns/scalar_to_vector.md` L440

**能不能搬**：**部分能，但要绕开 int32 算术**。我们的"解交错造表"是 224 次标量 `SetValue`（1.1 µs/核）。
P100/P101 的路线是 `D=2/3` 交错输入用 **pattern 1/2 或 3–6** 一次切开（`(N,2)`、`(N,3)`、`(N,4)` 就是 pattern 3/4/5/6 的适用域）。
⚠️ 但我们的 4/4 RE 证明的是"**int32 向量算术**不可用"，`GatherMask` 是**纯搬运**、不落 int32 算术
⇒ 这是唯一没被我们闭合线否掉的造表路径 `[需真机验]`。见 §3-N6。

#### A5 `GatherMask` 自定义 mask（任意位型）与 `int32` dst

> | **用户自定义模式** | `LocalTensor<uint16_t/uint32_t>` | 非均匀间隔、复杂 mask 逻辑 |
> —— `ops/ascendc-api-best-practices/references/api-gathermask.md` L32
> "`src1Pattern` 为 `LocalTensor<uint32_t>`，每个元素的二进制位 = 1 则选取、0 则跳过"（同文件 L108）
> "**tile 与循环**：- [ ] tile ≥ 2048（填到 UB 上限） - [ ] 解交织维度放外层循环 - [ ] 不同时对两侧做 `GatherMask`（小维度走标量）"（同文件 L203–205）

**能不能搬**：**机制可以参照，但不能当新路立项** —— 我们 §0.5 已把"tensor-count `GatherMask`"读死。
写在这里的唯一价值：如果将来重开这一族，**约束清单在这**（`rsvdCnt` 必须 `uint64_t` 且初值 0；Normal 模式每 repeat 只吃 256 B/16 个 dst；
`src0RepeatStride` 必须是 8，写 1 会让 repeat 重叠 224 B 导致精度全 fail；之后必须 `PipeBarrier<PIPE_ALL>()`）。

#### A6 紧凑 tile + "尾部零填充"的协作契约

> "P137 的核心：token 级稀疏（top-k）不因"不规则索引"回退 Vector，而是把每个 (head, qSeq) 的 topK K/V 经 AIV 标量 gather **搬成 workspace 里的紧凑 tile（有效行前置、尾部零填充）**，再喂 AIC mmad。"
> —— playbooks `P137_sparse_topk_compact_gather_to_cube.md` L5

> "**顺序纪律**：若 gather 仍是逐 lane 标量寻址且主导耗时，先做 gather 向量化（P129/索引排序/批量 MTE2），再做 M 维融合——**M-merge 在 gather 未向量化时已验证反升 11-15%**。"（同文件 L34）

**能不能搬**：**纪律能搬，"workspace 紧凑 tile"不能**（我们 `workspace_bytes` 必须 = 0，见 §3-N2）。
L34 那条顺序纪律是我们最该刻在心上的：**在"每候选一次标量寻址"没解决之前，任何"把更多活儿并进来"的融合都会更慢**
（他们实测 +11~15%）——这正好判我们"query-tile 融合 + 空间索引一起上"是必错顺序。

---

### B 类：把 V→S 从"每查询一次"降到"每批一次"

#### B1 病灶定量：`GetValue` 往返占 scalar 45%（唯一一个公开的同类数字）

见 A1 引文（`P94` L60）。这是我在四个仓里找到的**唯一**同类量化：`qrot` kernel 的 `D` 次 V→S 往返 = scalar 占比 **45%**。

#### B2 批量归约"直接落 UB"

`ReduceSum`/`WholeReduceSum` 的**结果留在 UB 当向量用**，只在整批结束时抽一次标量：
> "`AscendC::ReduceSum<float, true>(scalarLocal, xIn, reduceTmp, count_spatial);` `float sum = scalarLocal.GetValue(0);`"
> —— `P94` playbook L76–77
> 大批量归约的联合做法："`Add` 折半 → `WholeReduceSum` 一次完成"（形态 δ，同文件 L59）

**能不能搬**：能，位置在**建候选的计数收集**。我们现在的 100 条查询各自 `rsvdCnt` 回读一次；
按 P94 的形状，应改成"计数写进一个 `[QM]` 的 UB 向量 → 需要时一次 `Reduce*`/一次抽头"。

#### B3 把独立操作并进同一屏障阶段（`P103` 的实测改法）

> "将独立的 `Muls`/`Mul`/`Duplicate` 放到同一屏障阶段，减少两处显式 `PIPE_V` 屏障。具有读写依赖的屏障仍保留。"
> "源码调度检查确认 P100 的 **7 个向量操作 / 6 道 `PIPE_V` 屏障**变为 P103 的 **6 个操作 / 4 道屏障**"
> —— `tasks/active/PReluGradUpdate_2329/decisions/DEC001-p102-rollback.md` L38 / L44
> https://github.com/hongwei-2026/cann-ascendc-ops-collab/blob/main/tasks/active/PReluGradUpdate_2329/decisions/DEC001-p102-rollback.md

**能不能搬**：**已读死，别搬**。我们 `PipeBarrier<PIPE_ALL>`→flags 只值 0.08、依赖深度 0.00。
抄这个只会得到一个"源码看着更漂亮、读数不动"的包。

#### B4 标量-向量混合是最贵的写法，广播才是

> "对于学习率 lr 这种标量输入，专家实现使用 `Vec::Duplicate<U>` 将其广播为向量，而不是像 baseline 那样在标量层面处理。这样可以统一向量计算流程，避免标量-向量混合操作"
> —— `plugins-community/collaborative-agent-kernel-evolution/skills/cake-evo/references/meta_prompts/strategies/perf_12_broadcast_mask.md` L23
> "| BroadCast + 批量向量运算 | **gRows/2 倍**（逐行→批量）| 低（需额外 UB buffer）|" —— `scalar_to_vector.md` L439

**能不能搬**：能，这就是"把查询铺进向量宽度"的现成依据：一批查询的 y 坐标/掩码用 BroadCast 摊成 `[QM, NB]`，
**一次向量链就覆盖整块**，而不是"每条查询一次 `Muls` + 一次 `CompareScalar`"。

#### B5 少一层封装 = 少一批 scalar 指令

> "| **使用性能友好的API** | 使用 `set_flag`/`wait_flag` 代替 Queue，使用 `LocalTensor` 代替 TBuffer，去除 TPipe | 减少封装带来的 scalar |"
> "| **减少标量-向量转换** | 避免不必要的 Scalar ↔ Vector 数据搬移 | 减少搬移开销 |"
> —— `ops/ascendc-perf-optimize/references/single-core-pipeline/scalar.md` L23 / L22

**能不能搬**：能但优先级低（我们 `blockDim=20`、每核 3.75 条查询，队列封装摊不了多少）。**先不动**。

---

### C 类：命中列表直接 DMA（而不是逐命中标量存 GM），含尾部 `-1` 槽怎么处理

#### C1 ★唯一一条有官方读数的：短行批量 DMA

> "// Independent short rows are batched only by dtype, capacity and alignment."
> "// All padding is explicitly initialized; input1 is DMA-loaded once and reused."
> —— `examples/confusionmulgrad/verified/source/op_kernel/confusion_mul_grad.h` L516–517
> https://github.com/wuooo339/JustKernel/blob/main/examples/confusionmulgrad/verified/source/op_kernel/confusion_mul_grad.h

```cpp
    const int64_t pitch = laneLen_;
    const int64_t cap = tileLen_ / pitch;
    const int64_t packed = (cols_ + 15) / 16 * 16;
    for (int64_t first = rowBegin; first < rowEnd; first += cap) {
        int64_t count = rowEnd - first;
        if (count > cap) count = cap;
        const int64_t length = count * pitch;
        ...
        Duplicate(a, static_cast<T>(0), static_cast<int32_t>(length));   // 显式清零/预填
        ...
        DataCopyExtParams load{};
        load.blockCount = static_cast<uint16_t>(count);                  // ← 一次搬 count 条短行
        load.blockLen   = static_cast<uint32_t>(cols_ * sizeof(T));
        load.srcStride  = 0;
        load.dstStride  = static_cast<uint32_t>((pitch - packed) / 16);
        DataCopyPadExtParams<T> padding{};
        padding.isPad = true;
        padding.rightPadding = static_cast<uint8_t>(packed - cols_);
        padding.paddingValue = static_cast<T>(0);
        DataCopyPad(a, input0Gm_[first * cols_], load, padding);
```
（同文件 L521–544，逐字）

配套读数：
> "相对上一份 15/15 基线的 33.95 分，**通用 FP16 短行批量搬运优化提高了 2.74 分**，第 13 点官测耗时从 **1029.17 μs 降至 267.49 μs**（约快 3.85 倍，其他点仍有瓶颈）。"
> —— `README.md` L23

**能不能搬**：**形态能，参数不能**。它解决的是"很多条很短的连续行，逐行 DMA 太碎"。
我们的人数不同：命中是**散点**，所以 `srcStride=0` 的连续短行模式不成立；
但"C 条短行 → 1 次 `DataCopyPad`（`blockCount` + `dstStride` + `rightPadding`）"这个**参数化形状**是通用的，
我们的映射是 `blockCount = 命中条数`、`blockLen = 4/8 B`、`dstStride` 用输出行距 ⇒ 一次出 K 个槽。
尾部空槽的处理他们给了答案：**先 `Duplicate` 显式预填整段，再让 DMA 只覆盖有效段**（L517 的注释就是这么写的）。

#### C2 反面证据：逐元素 DMA 是病态写法（同一个仓自己踩过）

> "// 单列（N==1）时"每列求和"就等于"全和"：走平坦单遍扫描，
> // **避免 rows 次只搬 1 个元素的极小 DMA（实测在 CPU 仿真上直接把用例拖到超时）。**"
> —— `confusion_mul_grad.h` L751–752

**能不能搬**：这是**禁令**，不是手法。它把"逐命中一次 DMA"这条路彻底否掉——与我们 `v378`（per-query GM DMA of hits）一致。

#### C3 ★变长追加的 32 B 物理约束（这条最能省我们一次炸机）

> "UB 内的向量与搬运操作数按 32 B 对齐。对 `LocalTensor` 取 `t[i]` 这类小偏移（使字节偏移不是 32 的倍数）作为向量指令目标，
> **会在核启动阶段直接失败：可见点全部 `time=0`、`precision_ratio=0`、顶层 Runtime Error。**
> 需要在缓冲区里做**变长追加**时，让每次追加落点都在对齐边界（FP32 追加 8 的倍数），**非对齐尾段先写出再重置起点**，
> 而不是把数据留在缓冲区中间。"
> —— `skills/dev-ascendc-3yearsz/references/optimization.md` L7
> https://github.com/3yearsZhuang/dev-AscendC-3yearsZ/blob/main/skills/dev-ascendc-3yearsz/references/optimization.md

**能不能搬**：**必须搬，且它决定了我们"命中攒进 query-tile UB 再分段落盘"能不能做**。
每查询的命中数 `nh` 是数据相关的 ⇒ 追加落点天然不对齐 ⇒ 按这条，要么每段落点补齐到 8 的倍数（浪费但合法），
要么"非对齐尾段先写出再重置"。他们还给了失败指纹：**全 `time=0` + `precision_ratio=0`**，与数据相关错误可区分。

#### C4 逐行 scatter 的代价（另一仓的独立印证）

> "⚠️ 逐行写出每次只搬 1 行 MTE3 效率低"
> "⚠️ indices 需要先搬入 UB 解析，增加额外的 MTE2 搬运和标量计算开销"
> —— cards `P32_scatter_block_stride.md` L39–40

#### C5 为什么"两级归并 tiling + workspace 双缓存"这套我们不能用

> "`wsPerCoreBytes = (E_c * 8B * 2 + 31) / 32 * 32;` // 双缓存，32B 对齐" —— `families/sort_guide.md` L140
> "> 工程建议：`tileSize = 4096`（实测通常最优）。" —— 同文件 L61

**能不能搬**：**tileSize=4096 与我们 `v659/v663` 双发复现的 `NB 4096` 同向，可当交叉验证**；
但 `workspace` 双缓存**绝对不能用**（§3-N2）。

---

### D 类：量化性能纪律（怎么在不发炮/少发炮的前提下判断真实成本）

#### D1 官方认可的"探针"边界（四条）

> | 平台探针（保留搬运骨架、故意算错） | 指定结构在该题可见点上的耗时地板与成本归属 | 正确性、隐藏点参数、晋升依据；**探针不得作为结果** |
> —— `references/validation-layers.md` L13

> "把"保留完整搬运骨架、故意算错"的候选提交到平台，可以在不替换 `best` 选择的前提下读到每个可见点的耗时，用于区分搬运、算术与同步的成本。
> 它属于诊断而不是验证：**隐藏点不返回耗时，探针不能晋升、不能用来恢复精确 shape，也仍然消耗配额**；探针源码、SHA、用途与正式候选分开保存。"（同文件 L38）

**能不能搬**：能，**我们现在就是这么干的**（`v623/v624/v637/v626`）。这条给的是纪律化的边界：探针只回答"成本归属"，
不回答"隐藏点 shape"，且**它自己也要花额度**——所以每发一发探针必须先写下"它排除哪个假设、剩下哪个"。

#### D2 ★"成本不变性"判据：换单阶段不动耗时就别再换

Xiamen Pdist 的消融表（同文件 L117–126 附近，逐字照抄结论）：

> "结论：逐个替换单阶段几乎不动耗时，只有"完全不读输入"的写下界明显更低。成本落在所有变体共有的**每块交接节奏**
> （一次输入搬运 + 一次输出写回 + 队列/事件同步）。这类情况下继续替换单个阶段没有信息量，
> **应先量化"每块交接次数"，再减少块数或合并交接；判断依据是写下界与该实现的距离，而不是某个指令组的直觉开销。**"
> —— `references/optimization.md` L127

> "先量化再重构：纯写输出的下界、只读输入的下界、去掉某段算术的差值，比继续微调 Tile 更能决定要不要改数据复用结构。"（同文件 L17）

**能不能搬**：**这就是我们 H1/H2/H3 的判决书**。我们的 `v624/v637/v626` 已经把"造表/算术/写回"逐段替换过，
结果和他们的表长得一模一样（算术归零 ≈ 0、写回动一点、剩下的不动）⇒ 按这条纪律，下一步**不该再拆单阶段**，
而该去量化"**每次 2048 块访问的交接节奏**"（我们的 `1317 cycle/op` vs 359）。这条正好给 `NB 4096` 双发复现（−10~12%）提供了理论读法：
把交接次数减半，而不是把单次交接写快。

#### D3 同源码复测必须多轮，"挑最低一次"是假的

> "同源码复测：同一 `bpolicy` 源码三次分别为 4.45/5.03/7.36/11.32/17.70、4.00/4.79/7.14/10.96/17.12、4.36/4.91/7.28/10.71/16.52；**选最低分不是稳定收益，报告要保留全部读数。**" —— L38
> "同一源码的运行间波动不可忽略：**两个近乎逐字节相同的 pdist 候选在同一公开点分别测得 39.35 μs 与 25.32 μs**。" —— L133

**能不能搬**：能。我们已经有"c2 是窗口计（6.680→7.883，+18%）"这条自研结论，他们给了同量级的独立样本（39.35 vs 25.32，+55%）。
⇒ 报账时 **c2 与 c1 必须一起看**这条，不是我们多疑。

#### D4 msprof CSV：把"某条 op 到底花多少 cycle"变成可读字段

> "**最重要的文件**。各流水线单元的耗时和占比，用于判定瓶颈类型。"（`PipeUtilization.csv`）
> "| `aiv_vec_ratio` | Vector 指令 cycle 占比 | **>50% = VEC Bound** |"
> "| `ai*_scalar_ratio` | Scalar 指令 cycle 占比 | **>30% = SCALAR Bound** |"
> "| `ai*_mte2_ratio` | MTE2 cycle 占比 | **>50% = MTE2 Bound** |"
> "| `ai*_icache_miss_rate` | ICache 缺失率 | **>15% 需关注** |"
> —— `plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/profiling_reference/csv_fields_reference.md` L42 / L62–75

> 等待指标："`aiv_vec_wait_ratio` | Vector 单元**被阻塞**占比"、"`ai*_mte2_wait_ratio` | MTE2 被阻塞占比"
> —— 同文件 L241–244（`ResourceConflictRatio.csv`，同文件标注"**上板独有数据，仿真无法获取**"）

**能不能搬**：**这是我们 H1/H2/H3 判别器的字段级答案**：
- **H1（每个 op 都在等）** ⇒ `aiv_vec_wait_ratio` / `mte2_wait_ratio` 高，且 `mte2_short_pct` 高；
- **H2（源码 op 编成 3–4 条物理指令，已在 roofline）** ⇒ `aiv_vec_ratio` 高 + `aiv_total_cycles` 除以指令条数落在已知单价上；
- **H3（每条 op 被 `PIPE_V` 排空）** ⇒ vec 单元"被阻塞"占比高但 `mte2/e3` 都空闲，且 `cache line` 级 trace 出现等间隔空洞。
⚠️ 前提：我们**只有判题机**、没有本地 msprof，所以这套只能等"能不能在判题机上拿到 profiler"这条线打开。

#### D5 瓶颈分类阈值（把"我觉得"换成"百分比"）

> `if imbalance_ratio > 1.3: return "tiling_imbalance"`
> `if d_class_pct > 30:` … `if mte2_short_pct > 30: return "undersize_transfer"` …
> `if c_class_pct > 20:` `SCALARLDST → "scalar_loading"` / `SCALAR → "scalar_compute"`
> `if compute_pct > 70: return "compute_bound"`
> —— `evolution-world-model/scripts/profiling_evidence.py` L168–209

配的策略映射表也很直白：
> `"scalar_compute"`: `"标量计算阻塞 VEC：地址计算(P5/P67)或算术循环(P94 ReduceSum/P95 AddsMuls)；次级含硬件排序(P96)、零拷贝(P97)、混合调度(P98)、广播批处理(P99)、GatherMask替换(P100)"` —— 同文件 L84–90

**能不能搬**：能，当**预登记判据**用：我们的候选必须写明"它要压哪个 ratio 到多少"，否则等于没判据。

#### D6 ★错数指纹：用"错几个"反推"哪条通路坏了"

> | 核上等效行为 | dx/update 错数 |
> | 恒正支 `dx=g, upd=0` | **95 / 95** |
> | 恒负支 `dx=w*g, upd=x*g` | **97 / 97** |
> | Select 极性完全反转 | ≈ **192 / 192** |
> "**结论**：错数卡在 95 或 97 = **mask 未生效（Select 恒走一侧）**，不是「换一下 src0/src1 就好」。""
> —— `people/shared-lessons/PReluGradUpdate_2329/mask-vs-polarity.md` L5–12
> https://github.com/hongwei-2026/cann-ascendc-ops-collab/blob/main/people/shared-lessons/PReluGradUpdate_2329/mask-vs-polarity.md

> "当前云测 **95/95** ≡ 核上结果是 **`dx≡g` 且 `update≡0`**（恒正支）。" —— `explorations/EXP004-mask-always-src1.md` L35

配套的实测纪律：
> "新平台图 15:48:12：五点仍 Pass，耗时 8.89/8.75/8.99/6.11/6.01 μs；旧图 14:46:56 为 7.26/7.41/7.33/5.72/5.82 μs。五点分别慢 **22.45%/18.08%/22.65%/6.82%/3.26%**，**没有 ≥2% 收益**。"
> "对恢复后的 P100 与历史 P102 做**交替重复 A/B**，排除提交错源、首次运行和时段波动；记录原始计时数据。"
> —— `DEC001-p102-rollback.md` L15 / L28

**能不能搬**：**最该抄的一条方法论**。我们的 8 格精度是 `precision_ratio`，错的数量是**可推的**：
若"批量掩码 bit 序反了"，错数会精确等于"命中数的一半"这种整数值；若"尾槽没填 -1"，错数恒等于 `K-nh` 的总和。
⇒ 以后每次 WA 先算"理论上应该错几个"，再对 `precision_ratio`，能一发定位通路。

#### D7 迭代机的"计划—去重—回执"三件套（JustKernel 唯一真正可搬的工程件）

```python
class ExperimentPlan(BaseModel):
    evidence: str = Field(min_length=10, max_length=2000)
    hypothesis: str = Field(min_length=10, max_length=1200)
    change: str = Field(min_length=10, max_length=1200)
    validation: str = Field(min_length=10, max_length=1200)
    case_ids: list[str] = Field(min_length=1, max_length=100)
    kind: Literal["repair", "diagnostic"] = "repair"
```
> —— `src/aworker/lab/iteration.py` L19–25
> https://github.com/wuooo339/JustKernel/blob/main/src/aworker/lab/iteration.py

> `raise ValueError("修正计划尚无实际源码变化；先改码。确需复现问题时登记 diagnostic 实验。")`（L268–270）
> `raise ValueError("此计划已运行相同源码和用例；请读取实际回执，不重复排队。")`（L293）
> `"实验在后台运行；等待回执，不消耗模型调用轮询。"`（L310）

再配两条判定边界：
> "A local timing is not an official score."（`resources/skills/kernel-engineering/SKILL.md` L18）
> "Publish only measured passing code; retain failed and slower experiments."（同文件 L19）
> "A correctness pass alone does not prove speedup. … Never erase failures or slower cases."（`resources/skills/evidence-distillation/SKILL.md` L10–12）

**能不能搬**：能，而且**廉价**：给每发炮登记"证据/假设/改动/判据/用例集 + `source_sha`"，
并硬拒"同 `source_sha` + 同用例集"的重复排队。我们 `shots_verify.py` 已经有台账三要素，
缺的正是这一条"**同源码不许重发**"的硬门（我们目前靠人记）。

#### D8 编译器"标量降级"表：H2 的机制解释（也解释了为什么我们 int32 一片 RE）

> "标量降级是指：编译器把本该一次处理多个数据的向量操作，降级成逐个元素执行的标量循环。**性能通常暴跌 10~100 倍。**"
> "总结：只有 **i32 的等于/不等于** 和 **所有浮点比较** 能走向量加速；其余整数比较都会降级。"
> "i64 类型的累积操作无条件降级。非 i64 类型下，如果累积维度是张量的最后一个维度，就会降级。"
> —— `ops/triton-latency-optimizer/references/avoid_scalar_lowering.md` L5 / L36 / L64–65
> https://github.com/justforyou16007/cannbot-skills/blob/master/ops/triton-latency-optimizer/references/avoid_scalar_lowering.md

**能不能搬**：**能，但只当假设，不能当结论**。这张表是 **Triton 前端** 的降级表，不是 AscendC API 的。
但它与我们"int32 向量算术 4/4 RE"、"`int32` 下标比较必须换成 float 域"两个现象**方向完全一致**。
⇒ 它给了一个可证伪的读法：**我们 `1281 cycle/op` 的"建候选"里，凡是 int 域的比较/累加，都可能被降级成一串标量指令（H2 的具体形态）**。
反证条件：把同一段改成 float 域后，`aiv_vec_ratio` 应显著上升、`scalar_ratio` 显著下降。

#### D9 一条压场的话

> "性能知识附测量次数、对照和回退点。未采用的性能假设同样有价值；**"融合""双缓冲""减少 Scalar"都不是实测收益。**"
> —— `references/evidence-learning.md` L26

---

## 3. 点名否掉（这些"看着能抄"的东西，我们已有读数证明不能抄）

| # | 他们的做法（引文见 §2） | 为什么不能搬进 `radius` | 我们的读数/契约 |
|---|---|---|---|
| **N1** | 硬件 `Sort32`/`MrgSort` 排序后取前 K（`P96`，NMS 11.25×、TopK 4.08×） | 我们契约是**扫描序 first-K**，不是"距离最近的 K"。一旦排序，输出顺序就错，`precision_ratio` 会大面积掉 | 题面 L242–L312 |
| **N2** | 两级归并 tiling + **workspace 双缓存**（`sort_guide.md` L140–145） | 线上框架把 `workspace` 的 `aclrtMalloc` 计入算子耗时 | 实测 **+920~1020 µs 惩罚**，`workspace_bytes` 必须 = 0 |
| **N3** | 逐行/逐命中 DMA 写出（`P32` L39；`v378`） | 每次只搬 1 行/1 元素，MTE3 利用率极低 | `v378` 已闭；JustKernel 自己踩到"仿真直接超时"（§2-C2） |
| **N4** | "空槽预填"整族（`v649-outprefill` 30.31 / `v650-coldprefill` 30.62 < 32.61） | 预填本身不是 ms 瓶颈 | §0.7 第 3 条：写端要**并进 query-tile 当配套**，不许单独立项 |
| **N5** | `GatherMask` 的 **tensor-mask / tensor-count 模式**（`api-gathermask.md` L103–132） | 已读死 | §0.5 第 5 条"tensor-count `GatherMask`"。⚠️ 注意与内置 pattern 1–7（`api-gathermask.md` L28–44 的解交错路径）**不是同一条路**，那条从未测过 |
| **N6** | 向量化造表（`Arange` 8 种子 + 倍长 `Adds`；`CreateVecIndex`+`Muls`） | 内部就是 **int32 向量算术**：`v365` `Muls`、`v371` Cast、`v370` `ArithProgression`、`v640` `CreateVecIndex` ⇒ **4/4 RE** | 唯一没被否的是 `GatherMask` **内置 pattern**（纯搬运、不落 int32 算术）造表，见 §2-A4 `[需真机验]` |
| **N7** | 块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid（这三样四个仓里**根本没写**，是我们自己试过的） | 都已测死；四仓零命中，没有"别人做对了"的样本可借鉴 | 跳过率 `0.000`；`v511`、`v576` |
| **N8** | `Select(...,64,repeats,BinaryRepeatParams)` 八参重载 | `"在平台出现 **Compile Error** 嫌疑；未云测前不要用八参当默认。"` | collab `select-use-count-overload.md` L5 |
| **N9** | `CompareScalar` 依赖 | 建议 `Duplicate(zero)` → `Compare(mask,x,zero,GT,count)`；`CompareScalar` 慎用 | `compare-not-comparescalar.md`（EXP008/EXP009） |
| **N10** | `NB` 一刀切放大（512 / 4096 全开） | `NB=512` 一刀切已否（只在 c6 赢、c4/c5 输一倍）；**4096 必须带门** | `v381-nb512`；`v659/v663` 的 `perCore>1000` 门 |
| **N11** | 加代码换收益 | 我们所有 +0.5~2.5 KB 的包在 µs 四格稳定 **+5~12%** | §0.7 第 5 条：候选只许"纯常量"或"纯删除" |
| **N12** | "融合/双缓冲/减少 Scalar"当收益 | 两个仓自己都说不是实测收益（`evidence-learning.md` L26、`kernel-engineering/SKILL.md` L19）；`P103` 那种"7 op/6 barrier → 6 op/4 barrier"在我们这儿只值 0.08 µs | `PipeBarrier` 0.08 |

---

## 4. 最值得做的三件事（按"可能破 3.5×"排序）

### 4.1 ★ query-tile 内"复制—批量比较—批量计数"，把 V→S 从每查询一次降到每 tile 一次

- **打哪一段**：建候选的"算术 + `CompareScalar` + 计数收集"（不是写回）。
- **具体动作**（全部有出处）：
  1. 一个 query-tile（`QM=16`）的 y 坐标/`r²` 用 `Duplicate`/BroadCast 摊成 `[QM, NB]`（`perf_12` L23；`scalar_to_vector.md` L439 "gRows/2 倍"）；
  2. 距离与比较一次向量链覆盖 `QM×NB`，**不再逐查询 `Muls`+`CompareScalar`**；
  3. 每行命中数用批量 `Reduce*` 落进一个 `[QM]` 的 UB 向量（`P94` 形态 δ/ζ，L59/L76–77），**整个 tile 只抽一次头**；
  4. 全程遵守 `P94` L114："归约结果直接落 UB，全程零 `GetValue`，不要画蛇添足再加标量读回"。
- **为什么可能破 3.5×**：对手 21–56 ns/查询，我们 ≈1240 cycle/查询，差的是**结构性往返次数**。
  即使单次 V→S 仍是 1240 cycle，摊到 16 条查询上也变 ≈78 cycle/查询。这是唯一能解释"量级"而非"百分比"的机制。
- **失败会在读数里长什么样**（预登记）：
  1. c4 纹丝不动、c5 也纹丝不动 ⇒ 瓶颈是**每 2048 块的交接次数**（`§0.7` 里 `NB 4096` 双发 −10~12% 已正面证实"每次块访问 ≈1317 cycle"），不是 V→S ⇒ 立刻转向"减交接次数"而不是"改内层"；
  2. `UB` 越 188 KB ⇒ `return false` 退回标量链 ⇒ 会看到 **c7 暴涨 +885%** 那种指纹（`NB` 一律 4096 时出现过），而不是均匀变慢；
  3. 掩码 bit 序/广播轴错 ⇒ 精度 WA 且**错数个位数可预测**（命中数一半之类），不是随机扩散（`mask-vs-polarity` L5–12 的方法）。
- **额度判据**：c4 ≥ 20% 或 c5 ≥ 15% 才发；否则先补一发 diagnostic 探针定位"块交接"。

### 4.2 ★ 把压实粒度从"每查询 20–64 命中"抬到 ≥64/128（跨块攒，段内保序）

- **打哪一段**：建候选 → 压实（`v648-seggate` 的 32-lane 段门就是这条的一半，方向上是对的）。
- **依据**：三处独立阈值都指向"命中数太少时向量化白干"——
  `P100` L165（`count<64` 不改）、`P94` L55（`<64` 标量开销可忽略）、`P98` L31/L102（`128` 阈值，`spatial≈1512` 都曾从 2× 退化到 **0.027×**）。
  我们判题密度 **10–20%**、每查询 20–64 命中，**正好落在这个区间**。
- **为什么可能破 3.5×**：`GatherMask` 的固定价 ≈ 1.5 µs/核（≈447 lane × 1~2 cycle × 3.75 查询/核）是按**处理 lane 数**付的；
  压实次数减半，这笔钱就减半，且和 4.1 的收益**正交**（一个降往返次数，一个降调用次数）。
- **风险与顺序纪律**：`P137` L34 明确写过"先向量化 gather，再做 M 维融合；未向量化时 M-merge 已验证反升 **11-15%**"。
  ⇒ 4.2 必须在 4.1 **之后**或**同时**落地，不许单独上。
- **失败读数**：① 顺序错乱 ⇒ 命中集合对、次序不对（`precision_ratio` 会落在 0.9x 这种"半错"，不是全错）；
  ② ms 三格不动 ⇒ 说明瓶颈确实在块交接（与 4.1 的失败条件互为镜像，两发就能把 H1/H2 分开）。

### 4.3 整行 int64 一次落盘（JustKernel 形状），含 `-1` 尾段的显式预填

- **打哪一段**：写回。**必须作为 4.1 的配套阶段**，不单独立项（`§0.5` 第 4 条原话）。
- **依据**：JustKernel 用一次 `DataCopyPad(blockCount=count, dstStride, rightPadding)` 搬 `count` 条短行，
  换来第 13 点 **1029.17 → 267.49 µs（3.85×）**、总分 +2.74（`README.md` L23 + 内核 L521–544）。
  尾部处理他们的写法是：**先 `Duplicate` 预填整段，再让 DMA 只覆盖有效段**（L516–517 注释）。
- **为什么值得试**：我们千域云分解里写回占 **56%**、≈**128 次标量 GM 存/查询、≈24 cycle/次**；
  输出行首 `q*K*8 B`，`K≥64` ⇒ 每行 ≥512 B，**天然 32 B 对齐**（正是 `3yearsZ` L7 要求的落点）。
  若能把"128 次标量存"换成"1 次 `DataCopyPad` + 1 次向量预填"，这一段的上限就是 DMA 带宽而不是标量发射。
- **风险**：`v649/v650` 已经证明"**预填本身**不是 ms 瓶颈" ⇒ 收益必须来自"标量存 → DMA"这一步，不是预填；
  且 `§0.5` 第 5 条已读死"`DataCopyPad` 长度够但**基址**非 32 B 对齐" ⇒ 基址对齐必须先算，再动手。
  另一个未知：`int32` 下标 → `int64` 输出槽，`Cast` 是否支持 `int32→int64` **未验**（`LocalTensor<int64_t>::GetValue` 可用是 `v658` 证过的，那是另一件事）。
- **失败读数**：c4/c5 不动 ⇒ 判题机上标量 GM 存确实不是瓶颈（与 `§0.7` 第 3 条一致），这条应该**整族关闭**；
  或首格 RE ⇒ 基址/对齐（`time=0` + `precision_ratio=0` 的启动级指纹，`3yearsZ` L7）。

> **三件事的排序理由**：4.1 是唯一能解释"量级差距"的机制；4.2 与它正交且被三处阈值指向；4.3 只有在 4.1 把命中攒进 UB 之后才有意义。
> **反过来，四仓里没有任何东西能支持"换算法族"**（§1.3 零命中）⇒ 这三个都是在**现有族内**榨，
> 真正的"换族"（空间重排/网格）仍然只能靠我们自己，从这批仓里抄不到。

---

## 5. 附：本次没读完的文件

`INDEX.md` 里逐条列了落地文件的"一句话内容"，未精读的也写了（从标题/首段/`grep` 结果判断，已标明）。
另外三个仓里有明显价值但我没来得及逐字读的：
`cannbot` 的 `ops/ascendc-tiling-design/references/sort/alg-two-level-mrgsort.md`（28.9 KB，两级归并细节）、
`ops/ascendc-performance-best-practices/reference/sort/radix_sort.md`（15.4 KB）、
`.../evolution-strategies/references/cards/P45_topk_index_cache_iterator.md`（索引缓存迭代器，可能与"缓存候选"有关）；
`3yearsZ` 的 `references/cannjudge-workflow.md`、`references/local-precompile.md`；
`collab` 的 `tasks/active/PReluGradUpdate_2329/dev-log.md`（20.2 KB 全过程台账）、
`people/JadeYara/.../op_kernel/p_relu_grad_update_gather.h`（7.9 KB，里面对 `Gather` 的用法）。
'''


def main():
    path = os.path.join(BASE, "REPORT.md")
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(R)
    text = io.open(path, encoding="utf-8", newline="").read()
    cr = text.count("\r")
    bad = sorted({c for c in text if ord(c) < 0x20 and c != "\n"})
    print("bytes=%d lines=%d CR=%d bad_ctrl=%r" % (len(text.encode("utf-8")), text.count("\n"), cr, bad))
    assert cr == 0, "CR found"
    assert not bad, bad


main()
