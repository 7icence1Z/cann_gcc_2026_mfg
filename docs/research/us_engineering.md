# 04 点云计算：Radius —— 把用例 1 从 42.5 µs 压到 ≤15 µs 的工程手段清单

> 口径：全部对比都用**同一夜实测**读数，不比分数、不抄 `docs/00` 的旧快照（AGENTS §2.3）。
> 标注约定：**【原文】**= 官方文档/真实源码里的字面事实（给 URL 或 `file:line`）；**【推断】**= 我基于原文的算术/推理，未实测；
> **【待核实】**= 需要一次真机或本地 gate 才能定论，**不许当结论用**。
> 本文只写一个文件；未改动 `ops/`、`tools/`、`build/`，未跑 git，未跑 `tools/cannjudge.py`。

---

## 0. 起点读数：31.6 µs 是扫描，10.9 µs 是固定开销

| 读数 | 来源 | 含义 |
|---|---|---|
| **10.893 µs** | `ops/radius/LEDGER.md` v04 探针（不扫任何 x，整段刷 `-1`） | **固定开销上界**：launch + 块调度 + tiling + 刷输出 + 每查询固定成本 |
| **42.510 µs** | `LEDGER.md` v89（用例 1 最好 Pass） | 现状 |
| 差值 **≈ 31.6 µs** | 42.510 − 10.893 | **扫描占 74%**；40 核 × 2 查询 × 8000 点 ⇒ 3.56 cycle/pair @1.8 GHz |

**由这两个读数直接得到的三条判断（后面所有手段都挂在这三条上）：**

1. **固定开销一共只有 10.893 µs**，砍到 0 也补不平 42.5→15 那 27.6 µs 的差额 ⇒ 只做"固定开销"这条路**数学上不成立**。
2. 只做"扫描向量化"能到 ≈10.9 + 3.5 ≈ **14.4 µs**，刚好压在 15 附近 —— **这是唯一能把 c1 从 4.64× 拉到 1.57× 的路线**。
3. tbest = 9.16 µs ⇒ 想摸 100 分，固定开销必须 ≤ 5.2 µs。**10.893 里到底有什么，现在没人拆开过**（§4 给了一组探针）。

> ⚠️ 与另一份材料的分歧要摆明：`docs/research/vector_api.md` §4 写"本改造不解决 c1/c7 那个洞，那是固定开销"。
> 那条判断没有 v04 探针作依据；本文以 **v04 = 10.893 / v89 = 42.510** 这组实测为准。
> **所以第一个动作不是写代码，是复测 v04**（跑一次 v04，若读数 ≫ 20 µs，本文 §3 的账要重算）。

---

## 1. 七类手段 → 收益 / 风险（详表见文末 §7）

| 类 | 手段 | 预计 µs（c1） | 风险 | 一句话判断 |
|---|---|---|---|---|
| 1 | 直读 tiling（去 `GET_TILING_DATA_WITH_STRUCT` 整结构拷贝） | **0（±0.05）** | 低 | 我们结构体只有 44 B，拷贝量≈一条 64 B cache line，**不值得为它改代码** |
| 1 | `tiling_key` 编译期特化（d/fp16/k/m 变常量） | 0（−0.1~0.5，测不出） | 中 | 收益在"让主循环能展开"，不在自身 |
| 1 | 核数/blockDim 扫（40 vs 8/16/20/25） | **0 ~ −3** | 低 | 官方原文说头开销随核数涨；但向量化后 40 核反而是对的 ⇒ 必须先向量化再扫 |
| 2 | `SyncAll` / `SetFlag-WaitFlag` / `PipeBarrier` | **今天 0**（v97 里一条都没有） | — | 向量化后会**新增** 0.1~0.3 µs 的排队开销，不是省 |
| 3 | 输出初始化（`-1` 填充 / 原子） | −0.1 ~ −0.3 | 低 | 已经摊平；`Duplicate` 整段刷有 32 B 越界风险，收益不值 |
| 4 | **GM 标量读 → UB 向量算** | **−27 ~ −28**（31.6 → 3~4） | **中高** | 唯一能改量级的手段；纯"搬进 UB 再标量读"几乎不省 |
| 5 | 分块：查询分块 → 点分块（跨核归约） | −2（今天）→ −0.2（向量化后） | 高 | 被 `workspace=0` 与 first-K 合并语义双重封死，**不做** |
| 6 | AIV-only vs MIX | 0 | 高 | 保持 `KERNEL_TYPE_AIV_ONLY`；MIX 只是多启一半闲核 |
| 7 | 抄上游开源（torch_cluster / pytorch3d / CANN BallQuery） | 0（算法族一样） | — | 它们**也是**"一查询一线程暴力扫"，差距在 SIMT vs SIMD，不在算法 |

---

## 2. 逐类展开

### 2.1 固定开销：三处可动，只有一处值得动

**(a) `GET_TILING_DATA_WITH_STRUCT` 到底花多少 —— 台账里的"3 µs"不可信。**

- **【原文】**官网页 `.../simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html`：
  "`GET_TILING_DATA` 宏…将 Tiling 信息**从 GM 拷贝到 AI 处理器的栈空间**上，期间会有拷贝开销…**拷贝耗时为 us 级别**，在小 shape 的场景下…收益更加明显"，
  并给出两条降本手段：TilingData 按 8 B 补齐、**尽量少字段/小 dtype**，以及用 `SetSimdNumBlocks` 免去 numBlocks 入参。
- **【原文·源码】**宏的真实语义被参考算子的 UT stub 钉死：`refs/ascendc-example-celu/submissions/sohnkee/tests/ut/op_kernel/celu_tiling.h:30-41`
  `InitTilingData()` 的实现就是 `memcpy(constData, tiling, sizeof(TilingData))` —— **整结构进栈**，没有别的魔法。
- **【推断】**我们的结构体 `RadiusTilingData` 只有 10 个 4 B 字段 = **40 B，补齐 44 B**（`v97-ignsame/op_kernel/radius_tiling.h`），
  一次 `memcpy` 是 11 次 4 B load + 11 次 store；更要紧的是 **GM 标量读走 DataCache，cache line 64 B**
  （**【原文】**`.../technical_appendix/concepts_and_terms/memory_access/scalar_read_write.html`：
  "执行完 `GetValue(0)` 后前 8 个元素进入 DataCache…一个 Cache Line 长度 64 字节"），
  ⇒ 整个 TilingData **一条 cache line 就装完**，拷贝代价 ≈ 十几条标量指令 ≈ **0.05 µs 量级**，不是"µs 级"。
  官网那句"us 级别"对应的是几十~几百 B 的大 TilingData（十几个 shape/stride 的矩阵算子）。
- **结论**：`LEDGER.md`/`docs/final-repo-study.md` 里"tiling 拷贝 ~3 µs"是**推断被写成实测**，不要拿它当决策依据。
  想拿真值就按 §4 探针 ④ 做 A/B。**在拿到读数前，不做这项改造**（它还会顺带失去 `REGISTER_TILING_DEFAULT` 的类型检查）。

**(b) 编译期常量 + `tiling_key` 特化：值不值？**

- 现状 `v97-ignsame/op_kernel/radius.cpp:314-326`：入口里 `GET_TILING_DATA_WITH_STRUCT` 后靠
  `td_.isFp16` / `td_.d` **运行期二选一**调用 `RadiusRunRange<3,true>` / `<3,false>`；扫描内层还有 `ignSame`、`seg` 等分支。
- 改成模板特化（`tiling_key` + `ASCENDC_TPL_SEL_PARAM`，照 `docs/final-repo-study.md` 里冠军 eigh 的 16 个 `SHAPE_MODE` 形态）能拿到：
  `D`、`FP16`、`K` 变编译期常量 ⇒ 槽地址 `i*K` 变移位、`RadiusFillRange` 可全展开、内层 `ignSame` 分支消失。
- **【推断】**这些分支每次 kernel 只判一次（`ignSame` 那层在命中分支里，c1 只走 291 次）⇒ 自身收益 **<0.5 µs，按 AGENTS §5.3 不许预测**。
  真正的价值是"给 §3 的向量骨架当脚手架"（块宽、槽布局都能 constexpr 化）。**跟随 §3 一起做，不单独立项。**

**(c) 核数：官方说"µs 级算子应该减核"，但我们算下来 40 核是对的 —— 这是本清单最容易踩错的一条。**

- **【原文】**`.../overhead_optimization/core_count_kernel_type.html`：
  头开销四大来源（核启动、**核取址 TLB MISS**、**同地址访问冲突**、变量资源初始化）；
  "**头开销会随着使用的核数增加而增加**"；"**对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升**"。
- **【推断】**但把 §3 的向量骨架按核数摊一下：单核 1.6 万点 × 0.5 向量指令/点 ≈ 6.4 k 向量指令 ≈ 3.6 µs；
  若把核数从 40 降到 20，单核 3.2 万点 ⇒ **扫描时间翻倍到 7 µs**，省下的头开销绝不可能有 3.5 µs。
  ⇒ **向量化之后 blockDim 应该咬住 40**；应减核的是"扫描已完成、只剩刷输出"的形态，不是我们。
- 现状：host `v97-ignsame/op_host/radius.cpp` 已经是 `SetBlockDim(min(GetCoreNumAiv(), m))` = **40**（不是旧文档写的 8）。
  M=75、40 核 ⇒ 2 波（平均 1.875）⇒ 尾波损失 (2/1.875−1) = **6.7%**，今天 ≈ 2 µs，向量化后 ≈ 0.2 µs。
  想消掉这 6.7% 只有"点分块 + 跨核合并"路（§2.5），不值得。

**(d) host 侧**：`TilingFunc` 里 `GetCoreNumAiv()`、shape 解析、`GetWorkspaceSizes(1)[0]=0` 都是 host 时间。
判题口径是"算子执行时延"，**是否含 host tiling 未核实**（`ops/radius/CONTRACT.md` 没写）。
**【推断】**若含，冠军 eigh 的做法（`static const uint32_t coreLim` 缓存核数、host 算倒数）可省几 µs；若不含，省 0。
⇒ 先做 §4 探针 ② 把"计时边界"钉住，再决定要不要动 host。**不许先动 host 再看分数。**

### 2.2 同步：今天是零，改造后是"新增成本"

- **【原文】**`v97-ignsame/op_kernel/radius.cpp` 全文 **0 处** `SyncAll` / `SetFlag` / `WaitFlag` / `PipeBarrier`（grep 可复现）：
  纯标量路径全在 PIPE_S 上顺序执行，没有跨流水依赖 ⇒ **这一项今天没有任何可省的 µs**。
- **【原文】**同步语义与代价形态：
  - `SyncAll`（`.../sync_control/inter_core_sync/SyncAll.html`）有**三种原型**：硬同步 `SyncAll<isAIVOnly>()`（硬件全核栅栏）、
    软同步 `SyncAll<isAIVOnly>(gmWorkspace, ubWorkspace, usedCores)`（"每个 AIV 向 GM 写信号 1，然后轮询所有 AIV 的信号"——**要占 GM workspace**）。
    ⇒ 我们 `workspace_bytes=0` 时**只能用硬同步**；软同步直接把 workspace 从 0 顶掉（`AGENTS.md` §3：aclrtMalloc 计入耗时 +920~1020 µs，等于自杀）。
  - 流水事件：`SetFlag<HardEvent::MTE2_V>` / `S_V` / `S_MTE3` 等（`scalar_read_write.html` 示例：`GetValue` 后接 `Duplicate` 必须 `S_V`；
    `SetValue` 后接 `DataCopy` 必须 `S_MTE3`）。**【推断】**单次 ≈ 十几 ns 量级；一 tile 一对 ≈ 0.02 µs。
  - `PipeBarrier<PIPE_V>()`：标量/向量相邻 UB 读写必须插（`AGENTS.md` §4.2 真机实测不插直接崩）；
    `DataCopy` 目的地址重叠时必须插（**【原文】**`DataCopy_GMAndUB_continuous` 约束段：UB 重叠用 `PipeBarrier<PIPE_MTE2>`，GM 重叠用 `PipeBarrier<PIPE_MTE3>`）。
- **结论**：§3 的向量骨架里，每块 **1 对 MTE2→V 事件 + 1~2 条 `PipeBarrier<PIPE_V>`**，合计 **+0.1~0.3 µs**。
  这是**必须付的钱**，不是可优化项。**任何"用 SyncAll 做跨核两阶段"的方案都先被 workspace=0 否掉**（见 §2.5）。

### 2.3 输出初始化：已经摊平，动它只有风险

- 契约：每个查询固定 K 槽，未命中槽必须 `(-1,-1)`（`ops/radius/CONTRACT.md` C2/C3）。
  现状 `RadiusFillRange` 把本核负责的整段 `[i·K, (i+1)·K)` 先刷 `-1`，再扫描回填（这也是 v89 = 42.510 的形态）。
- **【推断】**代价：E=4800 元素 × 2 个 int64 = 76.8 KB，摊到 40 核 = 1.9 KB/核 ≈ 240 次 8 B 标量 store ≈ 240~480 cycle ≈ **0.1~0.3 µs**。
  实测佐证：v04 探针（只刷不扫）= 10.893 µs，其中刷输出已含在里面，**没有异常膨胀**。
- 三种"看似更优"的做法及其判决：
  1. `Duplicate`/`InitGlobalMemory` 向量刷：**UB→GM 落盘按 32 B 粒度，不按 count 截断**（`AGENTS.md` §4.1 真机炸过四次）。
     我们的槽段 `i·K·8 B`（K=32 ⇒ 256 B）是 32 B 倍数 ✓，但**最后一核的尾巴**与"分段 K 不固定"的退化形状会溢出到别人的槽 ⇒ 必须每段单独对齐，收益 ≤0.2 µs，**不值**。
  2. 整块一次性零填充（`-1` 也可）+ 后填：多核写同一地址区间是**写后写竞争**，且 `DataCache` 不跨核一致
     （**【原文】**`scalar_read_write.html`：多核访问同一 GM 地址会出现数据不一致，需要 `DataCacheCleanAndInvalid`）⇒ **禁止**。
  3. 原子累加槽位：题面本身说槽位是确定性的（`data/statements.md:308` 附近"无需原子"语义），`SetAtomicAdd<int64_t>` 也不被支持（`docs/speedup-playbook.md` E9）
     ⇒ **不需要**。
- **结论**：维持"本核只刷自己那段的标量 -1"。向量化改造时**顺手把它留在原处**，不要动。

### 2.4 GM 标量读 → UB：为什么"搬进 UB"本身几乎不省，必须配向量

- **【原文】**标量读 GM 的真实路径（`scalar_read_write.html`）：
  Scalar 单元读写 GM **经过 DataCache（每核独立，cache line 64 B）**；
  "执行完 `GetValue(0)` 后前 8 个元素进入 DataCache，`GetValue(1)~GetValue(7)` 不再访问 GM"。
- **【推断】**我们用 `reinterpret_cast<__gm__ float*>` 直读 x（`v97-ignsame/op_kernel/radius.cpp` 的 `RadiusDist2`/`RadiusRunRange`），
  每点 3 个 4 B 标量读，而 64 B 一条 line 覆盖 **5.33 个点**，所以**连续扫描时命中的几乎都是 DataCache/同 line**，不是 GM 冷访问。
  ⇒ 实测 3.56 cycle/pair 反映的是**标量发射率**，不是访存延迟。
  ⇒ **"先把整块 x `DataCopy` 进 UB，再继续用 `GetValue` 标量读" ⇒ 收益 ≈ 0（甚至负数：多付 DMA + 同步）**。
  这条正好解释 `docs/speedup-playbook.md` 里那个"GM 标量读 ≈0.48 µs/次 vs 11.5 ns/次"的矛盾——两个都不是我们这个工况的口径，**别用它们算账**。
- **那什么才省？** 把"每点 3 次标量读+6 次浮点运算"换成"每 64 车道 1 条向量指令"。§3 给了可行形态：
  实测/论证的落点是 **31.6 µs → 3~4 µs**（【推断】，依据：16 k 点/核 × ≈0.25~0.5 向量指令/点 ÷ 1.8 GHz，见 §3 成本表）。
- **L2/带宽侧的必要事实**：c1 的 x 全局读量 = 75 × 96 KB = **7.2 MB**（每查询重读一遍，`DataCopy` 分块搬也一样）。
  【推断】40 核并行、L2 命中，7.2 MB 不是瓶颈；**32 B 槽补位不会增加 GM 读量**（补位在片上生成，源码只读 12 B/点）。
  这是 §3 方案敢用 32 B/点 UB 布局的前提。

### 2.5 分块策略：保持"一核一段查询"，点分块被双重封死

- 现状：一核领 `ceil(M/cores)` 个查询（通常是 2），对每个查询**按 j 升序**扫完整个 `[ptr_x[b], ptr_x[b]+N)`。
- "点分块 + 跨核归约"（每核负责 x 的一段，各查询的命中汇总）为什么不做：
  1. **合并必须落到 GM**（K 核各持一段命中，要按 j 归并成 first-K）⇒ 需要 workspace；
     `workspace_bytes` 必须为 0（`AGENTS.md` §3，+920~1020 µs 惩罚）⇒ **物理上没有地方放中间结果**。
  2. 退而用 `out` 自身当暂存：每核在"自己查询的 K 槽"里写自己段的命中，会**越界/覆盖**（一段的命中数可以 > K，first-K 语义是按全局扫描序截断，不是按段）。
  3. 两阶段要跨核同步 + **`DataCache` 不跨核一致**（§2.3 原文）；软 `SyncAll` 还要 GM workspace。
- 收益上界（【推断】）：M=75、40 核 ⇒ 尾波损失 6.7% ⇒ 今天约 **−2 µs**、向量化后 **−0.2 µs**。
  **为一个 0.2 µs 的收益去付 workspace=0 的代价，是 AGENTS §3 明令禁止的交换。**
- 结论：**保持查询分块。** 唯一可做的微调是把 `blockDim` 选成 25/38 之类让 75 除得更好——【推断】实测无收益（`LEDGER.md` 已试过），不再重复。

### 2.6 AIV-only vs MIX：保持 AIV-only，别让它"看起来更省"

- **【原文】**`.../execution_mode/set_Kernel_type.html`：
  - `KERNEL_TASK_TYPE_DEFAULT(value)` 设整 TU 默认（对全部 tiling key 生效）；`KERNEL_TASK_TYPE(key, value)` 只对某个 key 生效。
  - `KERNEL_TYPE_AIV_ONLY`："算子执行时**仅启动 AI Core 上的 Vector 核**：比如 host 设 numBlocks 为 10，则启动 10 个 Vector 核"。
  - 混合类型 `KERNEL_TYPE_MIX_AIC_1_2`："同时启动 Cube 核和 Vector 核…numBlocks=10 ⇒ 10 个 Cube + 20 个 Vector"。
  - **【原文】**`core_count_kernel_type.html`："以纯 Vector 算子为例，如果以混合启动的方式执行，调度器会同时启动 Vector 核和 Cube 核。
    然而此时 **Cube 核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销**。"⇒ 纯亏。
  - 我们现在的 `v97-ignsame/op_kernel/radius.cpp:318` 已经是 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` ✓（不是 `KERNEL_TASK_TYPE(字面量)`，避免了 `AGENTS.md` §4.4 的"被静默忽略"）。
- **【原文·重要】**同一页的告警（read 时被截断，只取到这句，**标 【待核实·高优先】**）：
  "使用 Tiling 模板编程时，需要通过 `ASCENDC_TPL_KERNEL_TYPE_SEL` 设置核函数类型，**本接口不生效**"。
  **这条对我们有直接杀伤，而且已经确认我们就在这个模式里**：`v97-ignsame/op_host/radius.cpp:44` 用 `ASCENDC_TPL_SEL_PARAM(context, DT_X)`，
  `v97-ignsame/op_kernel/tiling_key_radius.h:6-12` 是 `ASCENDC_TPL_ARGS_DECL` / `ASCENDC_TPL_SEL` —— 标准 Tiling 模板编程。
  若那条告警成立，我们那句 `KERNEL_TASK_TYPE_DEFAULT(AIV_ONLY)` **可能一直在被忽略**（框架按默认 AIC:AIV 下发，白启一半核）。
  ⇒ **落第一件事：在 `op_kernel/radius.cpp` 里临时 `#error` 一次或加一个能被 hostsim 打印的分支，确认这句话生效没有**；
  真要写就写 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)`。这条不花钱，但可能直接解释"头开销为什么 10.9 µs"。

### 2.7 上游开源：算法族和我们一样，差距在 SIMT→SIMD，抄"形态"不抄"算法"

- **【原文·源码】**`torch_cluster` 的 `radius`（`csrc/cuda/radius_cuda.cu`，master @ `9a18d54`，我用 GitHub contents API 取到原文解码）：
  ```cpp
  #define THREADS 256
  const int64_t n_y = blockIdx.x * blockDim.x + threadIdx.x;   // 一线程 = 一个查询点
  if (n_y >= m) return;
  int64_t count = 0;
  for (int64_t n_x = ptr_x[example_idx]; n_x < ptr_x[example_idx+1]; n_x++) {   // 升序扫整段
    scalar_t dist = 0;
    for (int64_t d = 0; d < dim; d++) dist += (x[n_x*dim+d]-y[n_y*dim+d])*(x[n_x*dim+d]-y[n_y*dim+d]);
    if (dist < r && !(ignore_same_index && n_y == n_x)) { row[...]=n_y; col[...]=n_x; count++; }
    if (count >= max_num_neighbors) break;                     // first-K 收满即停
  }
  // host: row/col = full(-1) ⇒ 扫完 mask = (row != -1) 压缩掉空槽
  ```
  四条可直接对上的事实：**① 纯暴力、无网格/哈希**；**② 一查询一线程，升序扫，收满即停** —— 与我们的契约 C1 完全一致；
  **③ `-1` 预填 + 事后压缩空槽** —— 我们是"固定 K 槽 + `-1`"，等价；**④ 它的判据是 `dist < r`（严格小于）**。
- **④ 已核对完（2026-11-16）**：题面写的是 **`d2 <= r*r`**（**【原文】**`data/statements.md:254`：
  "若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)"；同文件 `:271` 再说 `r = 0` 时无命中）。
  ⇒ **我们照 `≤` 写是对的，上游的 `<` 恰恰不能抄**。这条不是待核实项，是已钉死的契约（也在 `ops/radius/CONTRACT.md` 里）。
- **【推断】**CUDA 侧 256 线程/块 = 256 个查询并行；它是 **SIMT 一线程一点**，我们是 **SIMD 64 车道一指令**。
  所以"世界最快 9.16 µs"不是在算法上赢我们，而是（a）每个 pair 的指令数更少，（b）固定开销更小。
  ⇒ **能抄的只有三条**：(i) 每查询独立、无跨核合并（同我们）；(ii) 升序 + 收满即停（同我们，别丢）；
  (iii) `-1` 预填 + 空槽压缩的思路可以反过来用——**我们的"命中列表"在片上也可以先用满槽再压缩**，但收益已在 §2.3 判为不值。
  **不能抄的**：pytorch3d `ball_query` 的 `-1` 距离哨兵 + `topk` 形态（它输出 k 近邻而非 first-K，语义不同，抄了必错）。
- CANN 官方 `BallQuery` 样例（`docs/speedup-playbook.md` 里记的 per-query 并行 + `PER_CORE_MIN=64` + 950 的 SIMT VF 形态）
  属于**同代产品的同族实现**，可参照"每核最少 64 个查询才值得启核"这条经验；但它是给 950 的 SIMT VF 写的，**A2 上不能照搬**。

---

## 3. 主攻形态：V-1024「32 B 槽 + 块归约金字塔」（把扫描 31.6 µs 压到 3~4 µs）

### 3.1 机制（一句话）
用 **`DataCopyPad` 的补位能力**把 `[N,3]` 的 12 B/点**在片上摊成 32 B/点**（补的位填 0），
这样一个点正好 = 一个 **DataBlock(32 B)**；于是"求该点 d²"就是"对该 DataBlock 做一次 Σ"，
可用 **`BlockReduceSum`** 一条指令出 8 个点的 d²（**不需要解交错、不需要 `Gather`、不需要 12 B 步长**），
再用两级 min 归约把"这 64 点/这 1024 点里有没有候选"压缩成 1 个标量，**只对含候选的 64 点做标量精算**。

### 3.2 为什么这条路在我们这里成立（每条都有出处）

| 事实 | 出处 | 作用 |
|---|---|---|
| `DataCopyPad(GM→UB)` A2 支持；`blockLen` 单位 **字节**、必须是 `sizeof(T)` 整数倍；`srcStride` 单位 **字节**、`dstStride` 单位 **32 B**（A2：`uint32`） | **【原文】**`.../data_move/DataCopyPad_GMToUB.html` 表4 | 12 B/点的块可以直接搬 |
| 每个 blockLen 非 32 B 对齐的块，**都会被补到 32 B**；`isPad=true` 时 left/right padding **与 dummy 都用 `paddingValue`** | **【原文】**同上（功能说明 + 表5 + "参数解释"段） | 这就是我们的"32 B 槽"来源 |
| A2 上 `blockCount ∈ [0, 4095]` | **【原文】**同上 表4 | 一块最多 4095 点 ⇒ 取 1024 |
| 频谱里存在"按 DataBlock 归约"的接口：master 叫 `ReduceDataBlock`（`SUM/MAX/MIN`，A2 支持 float），**9.0.0 里叫 `BlockReduceSum/BlockReduceMax/BlockReduceMin`** | **【原文】**`.../reduction_compute/ReduceDataBlock.html`（A2 √）+ `docs/research/vector_api.md` §2.5（9.0.0 目录） | 一条指令出 8 个点 d² |
| "按 repeat 归约"（1 值/repeat，可只取最值 `ORDER_ONLY_VALUE`）：master `ReduceRepeat`，9.0.0 `WholeReduceMin/Max/Sum` | **【原文】**`.../reduction_compute/ReduceRepeat.html`（A2 √ float √） | 第二/三级 min |
| 归约是**二叉树求和**（≠ 我们现在的 `dx²+dy²+dz²` 顺序） | **【原文】**`ReduceDataBlock.html` 关键特性说明 | ⇒ 只能当**松阈值筛选**，不能当终判 |
| `DataCopy` 若 `count*sizeof(T)` 非 32 B 倍数会**静默向下取整** | **【原文】**`DataCopy_GMAndUB_continuous.html` 约束 + `docs/research/vector_api.md` §3 | 块宽必须让字节数是 32 的倍数 |
| 向量写落盘 32 B 粒度、相邻 UB 读写要 `PipeBarrier<PIPE_V>` | **【原文】**`AGENTS.md` §4.1/§4.2（真机炸过） | 布局与同步纪律 |

### 3.3 落地形态（伪代码；名字给 9.0.0 与 master 两套）

```cpp
// 每查询、每 tile（P=1024 点）：
// ① 12 B/点 → 32 B/点 槽，槽内 [0…0, x, y, z, 0…0]
DataCopyExtParams cp{ (uint16_t)P, D*sizeof(float), 0, 0, 0 };       // blockLen=12B, srcStride=0, dstStride=0
DataCopyPadExtParams<float> pp{ true, (uint8_t)(4 - D), 0, 0.0f };   // leftPadding=1(D=3)/2(D=2), rightPadding=0
DataCopyPad(slot, xGm[j0 * D], cp, pp);        // ⇒ UB：每点一个 32 B DataBlock，其余 lane 全 0
SetFlag<HardEvent::MTE2_V>(EVENT_ID0); WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);

// ② 减去查询向量（P8 是 8 lane 的周期图案，每查询建一次：64 次 SetValue ≈ 0.04 µs）
//    P8 = [0, y0, y1, y2, 0, 0, 0, 0]（D=3），槽内其它 lane 保持 0
Sub(dl, slot, pat);                 // 8 lane/点：只有 4-D+1 … 4-D+D 三个 lane 非零
Mul(dl, dl, dl);                    // sq
BlockReduceSum(d2, dl, 64, /*repeat=*/P/8, 1, 1, 8);   // ★每个 DataBlock 出 1 个 d² ⇒ P 个值
// ③ min 金字塔：每 8 点一个 min，再每 64 点一个 min
BlockReduceMin(g8,  d2,  64, P/64, 1, 1, 8);
WholeReduceMin(g64, g8,  64, P/512, 1, 1, 8, ReduceOrder::ORDER_ONLY_VALUE);
// ④ 逐 64 点组判：只对 min <= r2loose 的组做标量精算（c1 全查询合计 291 个命中 ⇒ 极少）
```

- **正确性策略（关键）**：向量层用**松阈值** `r2loose = r2 * (1 + 1e-3)` 只做**筛除**（二叉树舍入差异被 1e-3 完全覆盖），
  命中候选再走**现有标量 `RadiusDist2` 精算 + 原判据**，写槽顺序仍是 j 升序 ⇒ **契约 C1/C2 逐字不变**。
- **为什么不会漏**：漏点只能来自"真命中被判成不候选"，而真命中 ⇒ `d²_true ≤ r²` ⇒ 向量 d² 与之只差几个 ulp ≪ 1e-3 相对 ⇒ 必然 ≤ `r2loose` ✓。
- **regression 位置**：`r=0`（整段 `-1`，直接跳过筛选）、`ignore_same_index`（只在标量精算层判，逻辑不变）、空 batch、D=2、fp16
  （fp16 走 `Cast` 到 f32 再算，或 `blockLen=6B + leftPadding=2`，语义同 D=3）。
- **UB 预算**：slot 32 KB（P=1024）+ 双缓冲 32 KB + d² 4 KB + g8 128 B + 图案 256 B ≈ **69 KB**，远低于 176 KB ✓。

### 3.4 成本账（【推断】，口径写清：64 车道/指令、1 指令/cycle、1.8 GHz）

| 步骤 | 每 tile（1024 点）指令数 | 每核（2 查询 = 16 tile） | 时间 |
|---|---|---|---|
| `Sub`+`Mul` | 2 × 128 = 256 | 4096 | 2.3 µs |
| `BlockReduceSum` | 128 | 2048 | 1.1 µs |
| min 金字塔（2 级） | 18 | ~290 | 0.2 µs |
| **合计（向量）** | 402 | 6430 | **≈3.6 µs** |
| `DataCopyPad`（MTE2） | 16 tile × 12 KB = 192 KB/核 | — | ≈3 µs（**与向量重叠**） |
| 标量精算候选 | 291 命中/全 kernel | — | ≈0.1 µs |

⇒ **扫描 31.6 → 3~4 µs**；总 = 10.893 + 3.5 ≈ **14.4 µs**（c1 从 4.64× 修到 **1.57×**）。
【推断】按 `score=100/(1+ln(t/tbest)/ln1.5)`：c1 由 **20.9 分 → 47.4 分**，8 格等权 ⇒ **总分 +3.3**。
摸 100 分需要固定开销 ≤5.2 µs，那是 §4 探针之后的事，**不要现在承诺**。

### 3.5 唯一的未知数（决定这条路是 3 µs 还是 30 µs）

**12 B/块 × 1024 块的 DMA 描述符吞吐**。这是 `docs/speedup-playbook.md` 里那条警告（`docs/01` §10.4：细粒度跨步 DMA 实测 −11 µs → **+65 µs**）的同一族风险：
我们每个 block 只有 12 B，1024 个 block/指令；若硬件是"1 descriptor/cycle"，单 tile 就是 1024 cycle ≈ 0.6 µs，16 tile/核 ≈ 9 µs ⇒ **方案崩**。
若 ≥4 descriptor/cycle 或有 sector 合并 ⇒ ≈2~3 µs ⇒ **方案成立**。
**必须先跑 §4 探针 ③，不许直接写正式 kernel。**

---

## 4. 探针序列（每个 ≤40 分钟；读法写死，避免"看分数"决策）

| # | 探针 | 怎么造（在 v04/v103 骨架上改） | 读法 |
|---|---|---|---|
| ① | **复测 v04**（不扫、只刷 + 读 y） | 直接重跑 `v103-fixedcost`（= v102 把扫描区间改 0），看 `time_us` | ≈10.9 ⇒ 本文账成立；≫20 ⇒ §0 的第 2 条判断作废，先重算 |
| ② | **计时边界**：空 kernel（tiling 后立即 return） | 新增一个"读完 tiling 就 return"的探针 | 与 ① 的差值 = 刷输出 + 每查询固定成本；剩下的才是 launch/tiling 底座 |
| ③ | **分块 DMA 吞吐**（**最贵的一格**） | v04 骨架 + 只做 `DataCopyPad`（12 B×1024 槽）+ 一句 `WholeReduceMin` 把结果取成标量（不做 Sub/Mul） | 比 ① 多 ≤2 µs ⇒ §3 成立；多 ≥8 µs ⇒ 换"每 tile 少 block、blockLen 加长"或退回标量预筛 |
| ④ | **tiling 直读 A/B** | 把 `GET_TILING_DATA_WITH_STRUCT` 换成 `((const __gm__ RadiusTilingData*)tiling)->field` | Δ <0.2 µs（大概率）⇒ 以后不再提这件事；Δ ≥1 µs ⇒ 官网"µs 级"对我们成立，值得推广 |
| ⑤ | **核数扫**（只在 §3 落地后做） | blockDim ∈ {40, 20, 16, 8} | 若 40 不是最优 ⇒ 说明头开销主导，回头再攻 §2.1 |

> 全部探针都必须与**同夜重交的基线**逐格比（`AGENTS.md` §5.5），且 WA/RE 的读数不算速度点（§5.6）。

---

## 5. 红线与坑（每条都能让我们白干一夜）

1. **32 B 写粒度**：`Duplicate`/向量写按 32 B 落盘、不按 count 截断（`AGENTS.md` §4.1）。§3 的槽本身就是 32 B ⇒ 天然安全；但**写 GM 的槽仍是 8 B 标量 store**，不要换成向量写。
2. **`DataCopy` 静默取整**：`count*sizeof(T)` 非 32 B 倍数会**丢尾巴**（原文，§3.2 表）。P 必须让 `P*12` 是 32 的倍数 ⇒ P 取 8 的倍数 ✓。
3. **`DataCopyPad` 的补位值**：`isPad=true` + `leftPadding/rightPadding` 非 0 时，左右填充与 dummy **都用 `paddingValue`**（原文）。`leftPadding=0` 且 `rightPadding=0` 时 **dummy 会填"该块第一个元素"**（原文）⇒ 那样槽里会出现 x 的副本，**必须靠 `leftPadding ≥ 1` 把 dummy 挤成 0**。这条要在 hostsim 里用一组固定值先验一次。
4. **归约是二叉树求和**（原文）⇒ **不能**直接当终判；必须松阈值筛选 + 标量精算（§3.3）。
5. **`dstStride` 粒度是 32 B**（原文），**任何"要 12 B/4 B 步长"的念头都不成立**；`docs/research/vector_api.md` §0 第 8 条同结论。
6. **`GetValue/SetValue` 是 PIPE_S**（`__inout_pipe__(S)`，`docs/research/vector_api.md` §1.1）⇒ 紧邻向量指令必须插同步。
7. **`SyncAll` 只用硬同步**（软同步要 GM workspace，`workspace_bytes=0` 下不可用）；且只放最外层（`AGENTS.md` §4.3）。
8. **`DataCache` 不跨核**：任何"另一核写、我这核读"的两阶段都要 `DataCacheCleanAndInvalid`（原文）⇒ 这是 §2.5 不做跨核归约的第三个理由。
9. **编译体量**：新增向量代码会推高源码字节数，`390 KB` 是硬悬崖（`AGENTS.md` §3）。§3 的骨架只增约 3~4 KB，安全。
10. **判据 `<` vs `≤` 已核完**（§2.7 ④）：题面 `<=`，我们照 `≤` 写是对的（这条不用再花时间）。

---

## 6. 未核实清单（**这些不许当结论用**）

1. **12 B/块的 `DataCopyPad` 吞吐**（§3.5）——整条主攻路线的生死线，探针③。
2. **`DataCopyPad` 在 A2 上"dummy 用 paddingValue"是否真如其文**（`leftPadding≥1` 时）——需 hostsim 固化一组值验证（§5.3）。
3. **9.0.0 里归约接口的确切名字与签名**：本文按 9.0.0 目录（`docs/research/vector_api.md` §2.5：`ReduceMax/ReduceSum/WholeReduceSum` 存在）
   推断为 `BlockReduceSum/BlockReduceMin/WholeReduceMin`，master 文档则叫 `ReduceDataBlock/ReduceRepeat`——**同一个指令的两套名字**。
   落地前用 `grep -rn "BlockReduceSum" $ASCEND_HOME/*/include/basic_api/`（或线上编译报错）确认一次。**本机没有 CANN 安装**，只能到这一步。
4. **`KERNEL_TASK_TYPE_DEFAULT` 在 Tiling 模板编程下是否被忽略**（§2.6，原文被截断）。
5. **10.893 的构成**（launch / tiling / 刷 / 每查询固定）——探针②。
6. **计时是否含 host tiling**（§2.1d）——探针②。
7. **`GetCoreNumAiv()` 在线上返回 40 还是别的**——`LEDGER.md` 里 40 是常态，但没有 host 侧打印证据。

---

## 7. 汇总表（做法 / 机制 / 预计收益 / 风险 / 落地形态）

| 做法 | 机制一句话 | 预计 µs 收益（c1, 基线 42.510） | 风险等级 | 落地代码形态 |
|---|---|---|---|---|
| **V-1024 向量筛（主攻）** | `DataCopyPad` 把 12 B/点补成 32 B/点槽 ⇒ 一点=一个 DataBlock ⇒ `BlockReduceSum` 一条出 8 点 d²，min 金字塔筛出含候选的 64 点组，只对候选做标量精算 | **−27 ~ −28**（31.6 → 3~4） | **中高**（DMA 描述符吞吐未知，须探针③） | `op_kernel/radius.cpp`：新增 `RadiusVecScreen(...)`，在 `RadiusRunRange` 的扫描循环外层按 1024 点分块；用 `LocalTensor<float>(TPosition::VECCALC, off, elems)` 静态张量 + 手工 `SetFlag/WaitFlag<MTE2_V>` + `PipeBarrier<PIPE_V>` |
| **混合判据（必须与上一行同做）** | 向量层只用松阈值 `r2*(1+1e-3)` 筛除，候选再走现有 `RadiusDist2` 精算，保证与 golden 逐位一致 | 0（是正确性护栏） | 低 | `RadiusRunRange` 里：`if (groupMin <= r2loose) { 标量扫这 64 点，原逻辑 }` |
| **标量预筛（备选，零 API 风险）** | 单坐标必要条件：`if (fabs(x0-y0) > r) continue;`（fp32 下可证不漏） | **−8 ~ −13**（31.6 → 约 19~24）【推断】 | **低** | `RadiusDist2` 调用点前加一行；`RadiusRunRange` 里把 `y0` 提到循环外 |
| **核数/blockDim 扫** | 头开销随核数增加（原文）⇒ 找 header 与单核计算量的平衡点 | 0 ~ −3 | 低 | host `TilingFunc`：`SetBlockDim(...)` 参数化 + 环境开关（**只在 §3 落地后扫**） |
| **tiling 直读** | 绕过宏的整结构栈拷贝，直接读 GM 字段 | 0（±0.05）【推断】 | 低 | `const __gm__ RadiusTilingData* td = (const __gm__ RadiusTilingData*)tiling;`（探针④先验，验完大概率不做） |
| **`tiling_key` 编译期特化** | 把 `D/FP16/K` 变成模板常量，主循环可展开、内层分支消失 | <0.5（AGENTS §5.3 不许预测） | 中 | `tiling_key_radius.h` + `ASCENDC_TPL_SEL_PARAM/DECLARE`，跟 §3 一起做 |
| **检查 `KERNEL_TASK_TYPE_DEFAULT` 是否生效** | Tiling 模板编程下此接口可能不生效（原文，待核实）⇒ 需 `ASCENDC_TPL_KERNEL_TYPE_SEL` | 0 ~ −2（若真被忽略，白启一半核） | **低但高优先** | 在 `radius.cpp:314` 附近改 `ASCENDC_TPL_KERNEL_TYPE_SEL(KERNEL_TYPE_AIV_ONLY)` 或实测确认 |
| **输出初始化改造** | `Duplicate`/`InitGlobalMemory` 整段刷 | −0.1 ~ −0.3 | 中（32 B 越界） | **不做**；保留 `RadiusFillRange` 标量刷 |
| **跨核点分块 + 归约合并** | 一核一段 x，跨核合并 first-K | −2（今天）/−0.2（向量化后） | **高**（要 GM workspace、跨核一致、first-K 语义） | **不做**；`workspace_bytes` 必须保持 0 |
| **MIX / 混合启动** | 同时启 Cube+Vector 核 | 0（纯亏） | **高** | **不做**；保持 `KERNEL_TYPE_AIV_ONLY` |
| **`SyncAll`/软同步两阶段** | GM 信号 + 轮询 | 负收益 | **极高**（要 workspace，+920~1020 µs） | **不做** |
| **抄 torch_cluster 的算法** | 它也是"一查询一线程暴力升序扫 + 收满即停" | 0（算法同族） | — | 只抄"升序/收满即停"两条语义，已在契约里 |
| **核判据 `d² ≤ r²`** | 题面 `data/statements.md:254` 字面是 `d2 <= r*r`；上游 torch_cluster 是 `dist < r` | 0（正确性） | —（已核完） | 保持现状 `≤`；**不许照抄上游的 `<`** |

> 上表 13 行里，**只有第 1 行能改量级**（−27 µs），第 3 行是零风险备胎（−8~13 µs），第 7 行是**可能已经在白烧一半核**（0~−2 µs）；
> 其余 10 行都是"算过、判过、收益 ≤0.5 µs 或为负"。**不要在这 10 行上花时间**——这是本文能给出的最省钱的结论。
> 未核实项（12 B/块 DMA 吞吐、dummy 补位语义、9.0.0 归约接口名、`KERNEL_TASK_TYPE` 是否生效、10.893 的构成）
> 已在 §6 逐条列出，**在探针跑完之前不许把它们当结论用**。
