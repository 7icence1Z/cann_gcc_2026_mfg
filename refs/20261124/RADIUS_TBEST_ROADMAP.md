# Radius / Ascend 910B：接近 tbest 的重构路线

**2026-11-24｜交付对象：Radius kernel 开发者 / coding agent**  
基线：`ops/radius/v735-qcells-ncby-n/`；事实依据：`FACTS.md`（下文 § 指其章节）。本文件提出的是待验证的实现设计，不是已实现或真机实测的加速结果。当前未取得基线四个源码文件，所有函数内部细节、UB 槽位与 API 调用必须以仓内源码和真机为准。

## 0. 核心决策

**我最推荐的架构不是重写空间哈希，而是统一的「有序候选流 + 分块向量距离 + 位掩码压缩 + first-K 早停」，分成低启动成本、小批通用及高吞吐三个执行臂。**

当前至少存在两个不同的性能问题：

- c4/c6：多批次派发使整个计算退回标量。这是结构性损失，先修；不能靠常数、屏障、GM 写回微调弥补。
- c3/c5：已经有向量臂，主要要查清实际扫描点数、候选筛选成本、AoS→SoA 转换和核内流水。m 很小，不能把针对大 m 的 cells 架构直接搬进来。
- c1/c2/c7/c8：目标只有约 5 µs，启动、定批、UB 初始化、输出对齐等固定成本更重要；独立轻量化，不让长路径的复杂度传染短路径。

先获得 c4/c6 的完整向量覆盖，再做高吞吐改造；**不从 v735 另起炉灶，不同时改多个模块，不把判题形状当作特判条件。** 所有派发依据只能是实际张量属性和安全的运行时条件。

## 1. 目标及优先级

单位均为 µs。下表阶段线是工程验收目标，不是性能预测。除 c1/c4/c6 的部分读数外，FACTS 未提供 v735 的完整八格时间；不得把目标线当成当前基线。

| Case | 已知工作负载（§3） | tbest | 第一阶段目标 | 第二阶段目标（1.2×） | 优先方案 |
|---|---|---:|---:|---:|---|
| 1 | f32 D2，m17–24，n≤4096，K32，单批 | 5.130 | 7.70 | 6.16 | 低启动成本短路径 |
| 2 | f32 D未知，m73–80，n≤4096，K<64，多批 | 4.527 | 6.79 | 5.43 | 定批复用、短路径 |
| 3 | f16 D2，m97–104，n16385–20480，K≥64，单批 | 32.367 | 48.55 | 38.84 | 点维向量 + 查询 tile 复用 |
| 4 | f32 D2，m25–32，n16385–20480，K≥64，多批 | 91.613 | 150（先消灭标量） | 109.94 | 有序两段向量扫描 |
| 5 | f16 D3，m25–32，n57345–61440，K≥64，单批 | 67.681 | 101.52 | 81.22 | D3 解交织、稳定筛选、早停 |
| 6 | f32 D2，m57–64，n4097–8192，K<64，多批 | 38.860 | 70（先消灭标量） | 46.63 | 小块多批向量扫描 |
| 7 | f16 D未知，m17–24，n≤4096，K32，单批 | 5.197 | 7.80 | 6.24 | f16 短路径 |
| 8 | f16 D未知，m73–80，n≤4096，K<64，y多批 | 4.660 | 6.99 | 5.59 | 定批复用、f16 短路径 |

计分口径使用 §2 的公式，固定同一个 tbest 快照：全格 1.5× 对应 50 分；全格 1.2× 对应约 68.98 分；全格 1.1× 对应约 80.97 分。c4=150、c6=70，其余六格=1.5× 时约 48.24 分。因此单独修 c4/c6 不足以追到榜首，但能打开其余优化的空间。§10 的分数收益估算与 §2 公式不一致，建议自动重算而不是照抄。

## 2. P0：将 golden 语义与计算实现彻底解耦（c4/c6）

### 2.1 不要解除现有 segGate 就提交

§7 给出的 `RadiusRunRange` 目前仅对 `(!seg || bx==1)` 开向量臂；c4/c6 落入 `RadiusScanQuery`。同 fixture 单批 23.7 µs、多批 740.7 µs 的 31× 反差是最强证据。原 `segGate` 还承担越界保护，降低它已导致 RE。

应该新增 **独立的 segment-aware vector arm**，先从 `RadiusScanQuery` 的控制逻辑提取候选区间生成与槽位写入约束，再复用已通过验证的向量计算主体。不要直接取消 GridScan 的单批假设。

先读 v735 的 `RadiusScanQuery` L2281–2353，逐行确认以下信息：

1. `py` 的 batch 映射，包括重复 ptr、空批和 `b>=bx` 钳位。
2. `px` 如何产生第一段、第二段，以及第二段何时执行、是否与第一段重叠。
3. 当前正确实现的访问次序、跨批补扫、全局 j 与自剔除条件。
4. 哪些中间/输出地址依赖 `seg`、`qblk`、`slots`、`K` 和基址对齐。

**只迁移实际已通过判题的行为，不自行猜测跨批区间。** 题面与 golden 的多批行为冲突，必须记录该兼容性差异。若原函数的第二段依赖第一段命中数或其他状态，应保留条件式的候选流，不提前生成错误的静态区间集合。

### 2.2 实现结构（伪代码，不是 Ascend C 可编译代码）

```cpp
RunQuery(i) {
    if (r <= 0 || K <= 0) return FillEmptySafely(i);
    auto state = InitScanStateExactlyAsBaseline(i, px, py);
    int found = 0;
    while (found < K && NextBaselineSegment(state, found, lo, hi)) {
        // 次序和动态分支必须与 RadiusScanQuery 一致
        for (int j = lo; j < hi && found < K; ) {
            int len = min(T, hi - j);
            auto mask = VectorDistanceMask(x, y[i], j, len, r2);
            ClearInvalidTail(mask, len);
            if (ignSame && j <= i && i < j + len)
                ClearBit(mask, i - j);
            found += AppendFirstHitsInOrder(mask, j, K - found, i, found);
            j += len;
        }
    }
    FillUnwrittenSlotsSafely(i, found, K);
}
```

- 距离运算完全复制 baseline 的 float32 运算顺序，f16 先 cast 到 f32，平方、加法分别舍入，禁 FMA。保留 `<=`，不以 epsilon、近似距离或最近邻替代。
- 向量段首尾可不对齐：使用仓内已验证的合法 DMA/pad 手法，或安全标量处理极短首尾。不得将越界读取包装成“尾部 mask”，mask 只能屏蔽已合法加载的数据。
- 每查询维护唯一 `found`，在所有段之间传递。任何一段满 K 立即结束整个查询，第二段不能重新清空/重写第一段。
- 输出仍沿用 v735 安全写入；第一版绝不同时改写回端和 UB 布局。向量写不能侵入相邻查询，即使逻辑槽数只有一项。
- 判题以实际源码语义为准；若某查询的候选流并非全局 j 递增，只须保持 baseline 原始访问顺序，不能自行排序全部结果。

### 2.3 两个最小分支

`P0-A`：仅替换每段内部距离判定，命中遍历与输出仍用原逻辑。以 v735 的 `RadiusVecGateScan` 或等价成熟计算块为起点，接收实际 `[lo,hi)` 和 carry-in `found`。初始 T 沿用既有 NB 分档（c4 档 2048、c6 档 512）。

`P0-B`：在 P0-A 通过之后，增加 mask-word 级遍历（见 §3）。不要在 P0-A 就引入 GatherMask、全新 SoA 或空间索引。

**首个硬门槛**：29/29 对拍 + 新增多批语义对拍；driver3 对 `j4s2` 正确且 740.7→<150 µs；正式 c4 <200 µs、c6 明显下降；其他六格不显著退化。如果不满足，优先检查是否仍走标量、是否在每个小块重复定批/初始化 UB，而非立即调 blockDim。

## 3. P1：让命中筛选从 O(扫描点数) 的标量访问变成 O(mask words + 命中数)

关键是避免「向量算完距离，再对每一个距离做标量 GetValue」这种半向量化。首先检查 v735 是否已经这样处理；如果已有位掩码扫描，直接复用，不重复造轮子。

### 3.1 双模稳定压缩

对于连续 T 个点（T 是 64 的倍数），比较生成 bit mask，且 mask 与原 j 一一对应。

**模式 A：稀疏命中/短剩余 K。** 读 32/64-bit mask word（以真实 Compare 的布局和已验证的读取方式为准）；word=0 直接跳过；非零时不断找最低置位并清除。每次输出对应的全局 j，直到 `remaining==0`。不要每一个点都 scalar GetValue。

```text
for word in ascending mask-word order:
    while word != 0 and remaining > 0:
        bit = lowest_set_bit_index(word)
        append(base + word_offset + bit)
        word &= word - 1
        remaining--
```

如果目标端没有可靠的 CTZ，测试 32-bit 查表/分层分支或已验证位操作；不要假定 C++ builtin 在 AI Core 一定能编译、一定是一条指令。掩码在向量→标量读前插正确事件/屏障。

**模式 B：连续/密集命中。** 先测完整 mask word 是否全 1；是则按连续 j 处理；不是则沿用模式 A。进一步可测试 `Compare -> GatherMask(int32 index stream) -> valid count`，使 vector 产生有序紧凑索引，再取前 `remaining` 个。index stream 仅在 UB 建一次，块基址可在输出时加；不得在每块用标量重新构造 T 项索引。

GatherMask 是候选，不是必然收益。官方 CANN 9.0 文档列出 Atlas A2 支持 int32/uint32 等类型，但具体 mask 宽度、对齐、返回计数、尾部和顺序必须用 910B2 microprobe 证实。这里只压缩索引，保持旧的 int64 输出写入；不是 §8 已失败的 per-query GM DMA / Cast+bulk Copy 方案。

### 3.2 微基准先行

固定 T=512/2048，对比已有筛选、mask-word、GatherMask 三类方式；测试全零、单命中、交替位、随机 1%/20%/80%、全一、跨 word 的自剔除和最后只剩 1/3/17 个槽。测完整 scan+append，不能只测单条向量指令。检查 Compare 的每个 bit 位置和 GatherMask 稳定顺序。

若 dense 优化只在 r=2.0 赢而另两密度输，不能直接晋升；优先按当前 word/块真实 mask 特征决定消费方式，而不是硬编码 r 阈值。

### 3.3 自适应块长（不是 NB 一刀切）

- 首段短块：试 256/512（或现有最小安全向量块），适合 K 小或很快满 K 的情况。
- 若首块稀疏且未满 K，切到 1024/2048 大块，摊薄发射、DMA、同步开销。
- 若连续高密度且仍差少量命中，维持短块；下一块长度始终依据实际 remaining、当前段剩余和已观察的密度。
- 只测试两档固定块长的切换，暂不做每次除法估算。小格固定开销敏感，默认不启用额外状态机。

这一变化针对 early-stop overscan 和 sparse 发射成本的矛盾，不等同于 §8 已证伪的全局 NB=512。先统计实际访问点数、向量块数、最后块超扫量，再决定是否实现。

## 4. P2：c3/c5 的吞吐问题——优先减少有效点成本，而不是建全局 grid

### 4.1 先拿真实成本模型

对合法合成 fixture，在核内分别测：输入加载/解交织、f16→f32、距离 SIMD、mask 消费及输出写入。记录每核 query 数、候选段实际长度、扫描点数、块数、命中数和早停位置。计时与正确性基准要分开，诊断版不能作为最终提交。平台禁 PRINTF，必要时只在独立真机 microbench 输出诊断数据。

特别注意：§3 的 1.4/4.9 ns/点不是一定按实际已扫描点数归一的，所以不能据此断言 c5 慢 3.5× 完全由 D3 解交织导致。§7 的 cells 入口 m≥512，而 c3/c5 的 m 只有 97–104、25–32；不能假设它们已经进入 `RadiusQueryCells`。

### 4.2 c3：点维 SIMD 不变，尝试同核多个查询复用 x tile

40 AIV 对约 100 个 query，每核平均处理 2–3 个。现有路径若对每个查询重复 load、deinterleave、cast 相同 x 块，可在**同一核**将查询组成 Q=2/3/4 的 tile（先 Q=2）。单个 x tile 加载、解交织并转换一次，然后逐查询在 SIMD 点维上计算，维护各自 found、mask、输出状态。

```text
for x_tile in ordered candidate stream:
    load + deinterleave + cast x once
    for active query in this core's query tile:
        distance -> mask -> append first remaining K
        mark query inactive if full
    if all inactive: stop
```

这是输入复用式 query tiling，并不要求把查询维强行映射成 SIMD lane；比完整二维广播矩阵更省 UB、实现更稳。只把候选流相同或可安全共享的查询合组。窗口不同的多批查询暂不启用，除非能对每行精确 mask 并保持独立顺序。

收益上界取决于加载/解交织占比：若该部分占总时间 60%，Q=2 理想加速约 1.43×（还未扣除控制和额外扫描）。如果各查询早停位置相差很大，tile 后半段只给仍 active 的查询计算，不为 inactive 查询继续做距离。

再测真正的「query × point」二维 SIMD tile：只在 Q 足够、广播/重排成本低、mask 可独立恢复为 query-major 时启用。它不是必须做的第二步。先证明输入复用版三密度端到端有收益。

### 4.3 c5：D3 的核心是解交织与过滤成本，不是复制 c3 的 Q=4

m25–32 < 40 AIV，query-per-core 已近一核一查询；同核强行合组会降低活跃核数。n 约 60k，整份 f16 D3 输入约 344–360 KiB，超出单核 UB。必须分块流式处理。

优先路线：

1. 对照已验证的 D3 f16 向量臂，测 `AoS load -> SoA -> cast`。尝试在当前块只转换一次每维，不在每个距离步骤重复转换；用已验证的向量 gather/transpose 模式，避免全点 scalar 解交织。D3 的非 2 幂 stride 必须真机验证。
2. 实现两级**精确**过滤实验：先用与 baseline 相同的 f32 算术算第一维平方 `sx`。在有限数、r2 有限、且原算术为非负平方顺序累加的前提下，`sx > r2` 必然不命中；对于其余点再计算完整 D3。可选先两维的原顺序部分和，不能靠近似坐标边界排除临界点。
3. 只在候选比例足够低、剩余两维的 gather/压缩确实能节省计算时启用第二级（测试 5%/20%/50%/100% 保留率）。如果全块的 y/z 仍必须完整 load/deinterleave/cast，该过滤很可能无益，立即停止，不硬推。
4. 对 dense 情形优先短首块和 mask 密集消费；对 sparse 情形优先大块及 load/compute 双缓冲。只有 profile 表明 MTE2 与 V 存在可重叠空隙，才尝试 ping-pong。沿用已验证 HardEvent，不能删除正确性屏障来造速度。

**禁止**把 c5 的 f16 D3 整体改成 f16 距离计算，或用 GEMM 展开 `||x||² + ||y||² - 2x·y`；两者均可能改变边界索引，尤其大坐标相近点会产生消去误差。

### 4.4 如果 c5 仍卡在单查询长链：候选分段并行是后手

理论上可按 j 连续范围拆成多核扫描，每段产生本段前 K，再按段序归并前 K。但是本题 workspace=0，且输出空间只容纳最终结果，通常无法保存所有段的 K 个候选；跨核无序原子抢槽会违反 first-K。**不要把它当作首选，也不要擅自拿 output 作共享 scratch 或增加 kernel 阶段。** 除非能提出完整的合法存储、同步、归并及恢复方案，并证明新增成本远小于获益，否则保持一查询一所有者。

## 5. P3：c1/c2/c7/c8 的超短路径

这四格的 tbest 极低，应从 v735 单独派生短路径，而不是等大格优化完后直接启用新长路径。

- 单批直接读取已确认的完整候选流，不做通用定批搜索；多批在同核连续 query 范围内缓存当前 `py/px` 映射，仅过边界时更新（包括空批和钳尾）。如果现有分工非连续，先验证改为连续分工是否影响负载均衡。
- n 小时只初始化实际使用的 UB 区域，尽量复用已有成熟 vector block；不要建立大网格、全 n 索引表或复杂多级状态机。
- 对 K=32 的正常对齐情况，试单个小块 + 早停；对 K<64 但不满足对齐的情况，保留原安全尾部写法，避免相邻 query 互相覆盖。D2/D3、f16/f32 都应有正确兜底。
- 对 n 极小的合法输入保留 scalar 或原先路径；用实测交叉点而非 case 编号决策。不要以 n≤4096 推断每格一定值得向量化。
- 固定开销诊断：同真实形状测合法 r≤0 空输出、仅定批+写空（独立诊断，不上传判题）及完整执行，比较启动/写入与实际扫描差额。若已接近固定开销，继续调算术不会有大收益。

门槛：四格中至少目标格经重复同机 A/B 有 >8–10% 改善，其他目标格无 >5% 稳定回退；微秒判题噪声大，单次 <3% 不采信。不再做 §8 的全局 blockDim 四扫、QM 调小、空槽预填整族实验。

## 6. P4：空间索引的真正备选——稳定顺序、低构建成本的 coarse filtering

空间重排不是死路，但对本题小 m、零 workspace、first-K 的组合不友好。不能将每核全量建表的成本按 M 个查询平均，除非实际能共享。

**推荐先只做 tile-local 稳定候选过滤**：在 P2 输入复用/低维精确过滤基础上，对一块点以向量方式生成候选 mask，保持 j 顺序。它不需要排序、跨核交换或全局索引；如果候选稀疏，可进入紧凑后续维度计算。

若上述不足，再探索按二维格子分桶 + 每桶内原 j 稳定有序 + 查询时 K-way merge 的结构：

- 只对候选流满足可合并有序区间的情况启用；跨段优先级独立处理。格子枚举只是候选，最终精确 f32 d2 仍要算。不能用 cell 次序替代 j 次序。
- 对二维 fp32：n=20480，原 x 160 KiB，int32 下标 80 KiB；仅这两项已 240 KiB，超过 188 KiB UB 上限，尚未计临时区。因此 §10 所称 64–96 KB 并不是完整点坐标+下标成本。c6 n=8192 时对应 64+32 KiB，才有较现实的完整 UB 容纳可能。
- 对 c5：全量 fp16 D3 坐标约 360 KiB，下标约 240 KiB，合计约 600 KiB；只能按 tile 建索引，或只保留精简索引并从 GM 取坐标。后一方案随机访存可能更慢。
- `count/hist -> prefix -> stable scatter` 若需要大量标量工作，先测构建成本。以整个核的 `T_build + T_lookup + T_merge + T_exact + T_write` 对比 P2，不能只报 skip ratio。
- 格子边界/负坐标/极大坐标/r 很小均需防误排除，必要时扩张保守候选格；非有限输入或无法安全量化时回退。

**止损**：三密度的完整端到端无稳定 ≥15% 改善，不再投资全局空间重排。§8 已失败的 AABB、单维 F2、标量 qgrid 不重复试。

## 7. UB、编译与正确性红线

| 项目 | 规定 |
|---|---|
| workspace | 恒 0；不增加任何 GM scratch 或未经验证的 output 复用 |
| UB | ≤192512 B，含所有对齐、队列、临时 mask、ping-pong；现有 cells 已用 182272 B，不可在其后盲加大缓冲 |
| 输出 | 两行 int64 全局索引；每 query 只写自己的 K 槽；32B 粒度、基址和步长均合法 |
| 事件 | 沿用 `PipeBarrier<PIPE_V>()`、已验证的 HardEvent 组合；向量写后标量读 mask 要同步 |
| 数值 | fp32 顺序计算，边界含等号，fp16 先转 f32，禁止 FMA/近似距离 |
| 调度 | 不降低 segGate；不改变已通过的 fallback；新臂不满足前置条件时，在任何输出写入前回退 |
| 文件 | 只改允许的四个源文件，radius 名字不变，LF，禁 PRINTF/getenv，源码远离约 390 KB 编译悬崖 |

建议为新臂建立显式 UB 账本。例如 T=2048 的 D2 f32：输入 AoS 16 KiB + SoA 16 KiB + 可复用距离临时 16 KiB + r2/临时等按实际分配 + mask 对齐区 + 输出 staging（若有）。这个示例只是数量级；D3、f16、双缓冲和 API scratch 必须单独核算，不能直接套用。尽量别移动旧臂 UB 槽位，以便隔离布局变化和性能差异。

新增测试至少覆盖：

- 多批非对齐边界，第一段无命中/部分命中/恰满 K，第二段触发与不触发，重复 ptr、空批、`by>bx`、自剔除 j==i 位于块首尾/段首尾；对拍 v735 的真实候选序。
- D2/D3、f32/f16；n=0、1、255、256、511、512、513、2047、2048、2049（合法范围内）；K=1、3、4、7、8、31、32、33、63、64、65、72、100、128、512 及更大合法 K（无法安全支持则回退）。
- r=0、边界 d2==r²、边界两侧一个可表示浮点间距、重合点、极大/极小坐标、负坐标，按输入合法性覆盖特殊值。检查 fp32 舍入而非仅比较距离误差。
- 0 命中、K-1、K、K+1、大量命中；最后一个合法输入点、最后一个输出槽；mask 尾 bit 与 DMA 对齐边界。每项逐字节对拍全部两行，不只检查 precision 大致值。

## 8. 实验组织：按依赖关系逐个放行

| 版本名（示意） | 仅新增的变化 | 主目标 | 晋升条件 |
|---|---|---|---|
| exp-seg-v0 | 抽取 golden 候选流，暂不加速 | 正确性 | 逐字节等价，其他路径不变 |
| exp-seg-v1 | 分段内调用已有向量距离块 | c4/c6 | driver3 PASS；j4s2 <150 µs 或至少数量级下降 |
| exp-mask-word | mask word + 稳定低位遍历 | c3–6 | 多密度 A/B，主格稳定改善 |
| exp-mask-gather | 可选 GatherMask index 压缩 | c3–6 | microprobe + 端到端收益；否则弃用 |
| exp-prefix-tile | 短首块/长续块 | c3–6 | 实际扫描点/块数下降且时间下降 |
| exp-qreuse2 | 同核 Q2 输入复用 | c3 | 三密度测试，约 ≥15% 改善优先 |
| exp-d3-pipe | D3 解交织/cast 复用；流水另建一版 | c5 | 三密度稳定改善 |
| exp-d3-filter | D3 精确前缀过滤 | c5 | 保留率敏感性与端到端改善 |
| exp-short | 独立短路径/定批缓存 | c1/2/7/8 | 重复 A/B 超出噪声 |
| exp-combined | 合并已验证独立胜出臂 | 全部 | 8/8 precision=1.0，逐格时间复核 |

先以真机 A/B 淘汰，再用正式判题验证；版本是独立试验分支，不要求后一个叠加前一个失败实验。只有当前有完整源码的 agent 才能落地。若有多个 agent：一个负责 P0 语义/向量迁移，一个负责 mask microprobe，一个负责 D3 profile，一个负责短路径；共用真机串行测（flock），最后由单一维护者合并。避免多 agent 同时修改同一 UB 布局与 dispatch。

### 8.1 真机与正式判题流程

1. 每一版执行 `python -B build/_suite_vec.py <pkg>`，再跑上述针对性测试。
2. 单批用 `cloud24_ab2.py`（driver2），多批用 `cloud24_ab3.py`（driver3）；每种形状使用与输入匹配的 golden，40 reps median，A/B/A 交错，记录 r=0.1/0.126/2.0 三组。额外用合成 dense/sparse 和满/不满 K 校验行为。driver27 数据全部弃用。
3. 以同机 A/B 的时间比例判断，千域云 48 AIV 与判题 40 AIV 不直接等同。所有全局核数敏感结论须正式确认。严格区分 `verify=FAIL` 的错误答案键和真正 mismatch，前者只可用于时间探索。
4. 正式 `python tools/cannjudge.py submit --problem radius --dir ops/radius/<pkg>`，随后 `query --sid <sid>`，再 `python -X utf8 -B build/_read_shot.py <sid>`；遵守 60 s 硬冷却和 50 发/天限制。
5. 每次保存 8 格 µs、precision、status、包哈希、父版本、唯一改动、真机 fixture/三密度中位数、tbest 快照和 UB 预算。仅 8/8 全精度的包可作为新基线。

### 8.2 正式判题预算建议（单日上限 50，不强行耗尽）

- 4 发：基线重复、必要的 c2/c8 批组合或未知 D/K 差分诊断（仅确实影响实现时）。不探测无关 hidden 数据，不根据 case 身份硬编码实现。
- 10 发：P0 分段向量臂及经过真机筛选的 NB 变体。
- 10 发：P1 mask 消费、短首块策略。
- 12 发：P2 c3/c5 输入复用、D3 吞吐、备选过滤。
- 8 发：P3 短路径及合并回归。
- 6 发：保留给最佳候选的重复确认或真正的突发修复。

每次只上传有明确假设、真机收益或重要正确性结论的版本。不把 50 发当随机超参数搜索。c4/c6 修完后，按预期单格得分增量 / 工程成本重新排列优先级。若大格收益已经兑现，小格的稳定 1–2 µs 可能比再削大格 10 µs 更值分。

## 9. 最终推荐的派发形态

```text
Process(dtype, D)
  ├ r<=0 / empty candidate stream -> existing safe empty output
  ├ small n & eligible -> lightweight short path
  ├ multi-batch & safe new segment arm -> ordered segment vector scan
  ├ single-batch & eligible query reuse -> point-SIMD + Q-tile
  ├ single-batch & D3 f16 & eligible -> D3 optimized point stream
  ├ existing validated GridScan / VecGateScan / Cells (original guards)
  └ existing scalar RadiusScanQuery fallback
```

实际优先顺序需以真实参数和路径覆盖验证为准。不要让新 small-n 分支无意截走更快旧臂；不要把 cells 入口 m≥512 改小来强行覆盖 c3/c5。

**给执行 agent 的第一条任务**：读取 v735 四个文件并在不改变原语义的前提下实现 `exp-seg-v1`。首先交付候选流等价证明、UB 对齐/容量账本、29+ 定向对拍结果以及 driver3 的 `j4s2` A/B；然后才决定下一发正式提交。没有这一层正确性，就没有理由先写全新空间索引。

## 10. 参考与证据边界

- `FACTS.md` §1–10：题面契约、golden 实测偏差、判题形状、平台限制、基线派发、已证伪实验。这是本设计主要依据。
- 华为昇腾 CANN 9.0 GatherMask 文档（外部 API 候选参考，不代表本仓已通过）：https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/API/ascendcopapi/atlasascendc_api_07_0071.html
- 华为昇腾 Compare 文档（A2 比较操作与掩码参考）：https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/API/ascendcopapi/atlasascendc_api_07_0067.html
- 所有新臂、速度目标、过滤策略和收益上界均为工程假设/计算结果，不是 tbest 实现的逆向结论。当前不能确认榜首使用的算法，也不能保证达到所列时间。以真机和判题逐格 µs 为最终依据。
