## 附录A 抓取可靠性反证实验（**回应 `AGENTS.md` §4 第 4 条对本文档的 `[UNVERIFIED-无出处]` 降级**）

`AGENTS.md` 2026-11-25 版把《头尾开销优化》的两句话降级为 `[UNVERIFIED-无出处]`，理由逐字是：
> 「`doc-api` 反复抓不到可点开的原文（该路径返回 HTTP 200 但正文 0 字，**故意编造的路径也是 200 + 0 字** ⇒ SPA 空壳，状态码不可用）」

**本报告做了对照实验，结论与该判断相反：**

| # | 请求 URL | HTTP | 返回正文 |
|---|---|---|---|
| 1 | `.../overhead_optimization/core_count_kernel_type.html` | **200** | **有正文**，标题渲染为 `# 设置合适的核数和算子核函数（Kernel）类型`，含四条头开销来源编号列表、图1、加粗结论段、两条 `-` 列表项、页脚 `版本 master 提交 764fc683e9b2…构建于 2026/11/25 11:53:04` |
| 2 | `.../operator_practice/this_page_does_not_exist_zzz.html`（**故意编造**） | （工具层报 200） | **正文是 `404 Not Found` / `Code: NoSuchKey` / `Key: guide/operator_practice/this_page_does_not_exist_zzz.html`** |

**观察**：① 真实页面的正文**非空**，且带只有真实页才有的页脚（commit + 构建时刻）与面包屑（"3.8.3. 头尾开销优化"）；
② 编造路径**不是"200 + 0 字"**，而是返回**S3 风格的 `404 Not Found / NoSuchKey` 正文**。
⇒ 两者可判别，**"状态码不可用"这个前提不成立**（至少对本轮抓取不成立）。

**因此本报告 §3.8.3.1 摘录的两句话，其出处是抓到的真实正文，不是记忆**：
「**同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。」（第 1 节第 3 条）
「**对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**」（第 2 节加粗段，原文在 markdown 里写作 `\*\*…\*\*` 转义星号）

> **给 lead 的可复核命令**（不需要 CANN、不需要额度）：
> 直接 `web_fetch` 上面表中第 1 行 URL，看返回正文里有没有 `同地址访问冲突` 与 `微秒级别` 两个词串。
> **若有**，`AGENTS.md` §4 里那两条 `[UNVERIFIED-无出处]` 应改回官方结论；
> **若无**，请以本附录为反例，检查是不是抓取侧的并发/cookie 问题（本报告 35 次抓取 35 次成功）。

---

## 附录B 缺页声明（**官方文档里不存在的东西，逐条写明"文档未涉及"**）

按任务要求，以下 9 项在**已抓取的 35 页范围内**找不到任何对应文字，一律判定 **"文档未涉及"**。
**本报告不补写、不推断、不用记忆填。**

| # | 要找的东西 | 判定 | 已查页码 |
|---|---|---|---|
| 1 | **"反模式 / anti-pattern 清单"独立页** | **无此页**。`optimization_summary.html` 表1 的 28 条全部是"建议"，反例（`【反例】/【正例】`）**散布在各建议页内** | 索引 #1 |
| 2 | "标量-向量混合**打断/串行化**矢量流水"的**直接表述** | **无**。最接近的三条见 §3.8.6.4.2 末尾 ★ 段 | 索引 #24/31/32 |
| 3 | "scalar 依赖导致 **N cycle** 惩罚"的**量化数字** | **无任何数字** | 索引 #24/31/32 |
| 4 | "把标量判断**挪出内循环**"的写法 | **无** | 索引 #19/20/24 |
| 5 | "用 **tensor 形式**把 count 传给标量侧 / 传进 `blockLen`" | **无**。`DataCopyPad` 的 `blockLen` 是 `uint32_t` 标量参数（表2/表4） | 索引 #29/30 |
| 6 | "**边压实边剔除**"（`Compare`+`GatherMask` 同时做 `ignore_same_index`） | **无** | 索引 #28/29 |
| 7 | "**标量与矢量双缓冲** / 交错执行" | **无** | 索引 #10/11/12 |
| 8 | "`workspace` 的 `aclrtMalloc` **计入算子耗时**" | **无**。官方只说"纯 vec 强制 MIX 时 workspace 不能为 0"。本仓 `+920~1020 µs` 那条是**本仓实测**（`AGENTS.md` §3），**不是官方文档** | 索引 #33 + `remove_workspace_redundancy.html` |
| 9 | "**每核 1 条查询**"这类"数据量 < 核数"的切分范式 | **无**。官方 4 种切分场景（主块均分/尾块均分/尾核切分/尾核尾块切分）**全部假设数据量 ≫ 核数** | 索引 #27 |

---

## 可直接执行的官方建议清单

> 格式：**一句祈使句 + 出处 URL + 本仓现状**。
> "本仓现状"一栏**只引用本仓既有记载**（`AGENTS.md` 与 `ops/radius/` 里已存在的事实），**不含任何新算出来的数字**。
> `✅ 合规` = 官方要求我们已经在做；`❌ 违反` = 官方明写不该做而我们在做；`❓ 未核` = 官方有要求、我们没有可引用的核对结果。

### 一、头开销与核数（µs 级四格的总时间）

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 1 | **对整体耗时在微秒级别的算子，减少启动核数、增加单核计算量，并"通过实践尝试"确定核数。** | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html | ✅ 合规。已做 `blockDim` 四扫（16/20/24/48），20 最优、48 ⇒ 21.50 µs（`AGENTS.md` §0.5 第 2 条） |
| 2 | **手动设置算子的 Kernel 类型，不要依赖自动识别**（自动识别会按 AIC:AIV = 1:2 下发，且"可能失效"）。 | 同上 | ❌ 违反（正在改）。`AGENTS.md` §4 第 4 条 (a)：Tiling 模板编程下 `KERNEL_TASK_TYPE_DEFAULT` **不生效**，唯一通道是 `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`（`v970-tplkt` 已建待发） |
| 3 | **不要让多个核在入口访问同一地址**（"多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延"）。 | 同上（第 1 节第 3 条）；规避写法见 https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/avoid_same_address_access.html | ❌ 违反。本仓每个核在 kernel 入口 DMA 同一份点云、读同一份 TilingData（`AGENTS.md` §0.1 的 prep 段）。官方给出的规避手法是**按 `(mBlockIdx + blockIdx) % numBlocks` 轮转访问顺序**（见 §3.8.4.6 摘录） |
| 4 | **把 TilingData 结构做小**——官方称这份 GM→栈拷贝"耗时为 us 级别，在小 shape 的场景下，进行此类优化收益会更加明显"。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html | ❓ 未核。本仓 TilingData 的字节数从未单独量过；官方点名"核数不必走 TilingData，Kernel 侧用 `GetBlockNum` 取" |
| 5 | **核数不要通过 TilingData 传**，改用 `GetBlockNum()`。 | 同上（【反例】第 1 条） | ❓ 未核。见 `host L112-114`（`blockDim = min(AIV核数, m)`），是否另有字段随 TilingData 下发未核 |
| 6 | **把 TPipe 建在算子类外部**（放类内会让编译器放弃对该类 Scalar 变量的常量折叠/传播，"减少算子Scalar指令耗时"；官方自报 281 µs → 236 µs、scalar 占比 21% → 17%）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html | ❓ 未核。本仓是否用 TPipe 类成员未核 |
| 7 | **删掉 Kernel 内对 `workspace` 的冗余判空 / `SetSysWorkspace` / `GetUserWorkspace`**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html | ✅ 合规（本仓 `workspace[0]=0`，不取 user workspace） |

### 二、搬运与写回

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 8 | **一次搬运尽量大的数据块**（官方举例 16 KB）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/transfer_larger_data_blocks.html | ❓ 未核（按原文 16 KB 对照）。本仓 `NB` 默认 2048 lane，ms 档 4096 lane（`AGENTS.md` §0.4/§0.7），**未与 16 KB 逐字对照过元素字节数** |
| 9 | **用 `DataCopy` 时把 `blockCount`/`blockLen`/`srcStride`/`dstStride` 的单位搞对**（Basic API 的 stride 以 32 B 为单位）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/efficient_transfer_api.html | ✅ 合规（`AGENTS.md` §0.5 第 5 条已记"`DataCopyPad` 长度够但基址非 32 B 对齐"踩过并修） |
| 10 | **非 32 B 对齐一律改用 `DataCopyPad`**，别再靠"多搬一点再遮掉"。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/unaligned_scenario.html | ✅ 合规（本仓已用 `DataCopyPad`） |
| 11 | **写回时利用"GM 侧基址只要 1 B 对齐、`blockLen` 只要 `sizeof(T)` 整数倍"这条自由度**，把整段命中结果一次性 `DataCopyPad` 出去。 | https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/data_move/DataCopyPad_UBToGM.html | ❌ 违反。本仓现在是**逐槽标量 GM 存**（`AGENTS.md` §0.0：≈128 次标量 GM 存/查询，占 cells 臂成本 56%）。**注意**：UB 侧源基址仍须 32 B 对齐，所以"每命中 16 B 拼接"不能直接表达（见 §DataCopyPad 末尾） |
| 12 | **GM 地址尽量 512 B 对齐**（官方自报：32 B 对齐只能拿到 512 B 对齐约 70% 的带宽）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/memory_access/gm_address_512b_alignment.html | ❓ 未核（输入 GM 地址由框架分配，本仓未打印过基址） |
| 13 | **中间结果留在 UB，不要绕一圈 GM 再回来**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/ub_fusion_vector_compute.html | ✅ 合规（本仓无"中间结果绕 GM"的往返） |

### 三、矢量指令与掩码

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 14 | **不要大量使用 `SetValue` 给 LocalTensor 赋值**（官方原文："会使性能下降"）。 | https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/SetValue.html | ❌ 违反。每核入口 **224 次标量 `SetValue`** 造表，`AGENTS.md` §0.1 记为"1.1 µs 的每核造表是硬地板" |
| 15 | **大批量赋值改用 `Duplicate` / `Pad` / `Broadcast`；生成递增数列用 `Arange`。** | 同上 | ❌ 部分违反。`Duplicate` 已用（`v626` 向量化预填）；**`Arange` 从未试过**——本仓四次向量化造表用的是 `Muls`/`Cast`/`ArithProgression`/`CreateVecIndex`（`AGENTS.md` §0.5 第 1 条），**没有一次是官方点名的 `Arange`** |
| 16 | **复用掩码，避免每次调用都重设掩码**（`isSetMask=true` 会强制 `SetMaskCount`→`SetVectorMask`→`ResetMask`→`SetMaskNorm`；官方称"在计算规模较小时……掩码配置的固定开销占总耗时比例较高"，并按"4 个接口各 1 cycle、180 次 Add"量化）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html | ❓ 未核。官方同页的量化是按 **180 次调用**这种"小规模、高频"场景举的——与本仓"每查询一次 `CompareScalar`+`GatherMask`"的形态同类，但我们 `isSetMask` 的**实参从未核对过** |
| 17 | **非整 repeat 的场景用 Counter 模式**（`SetMaskCount()` + `SetVectorMask<..., MaskMode::COUNTER>`），不要写死 Normal 模式。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html | ❓ 未核 |
| 18 | **归约用低延迟指令**（二分累加 + `ReduceRepeat`，长度 ≤256 B），`ReduceRepeat` 延迟约为 `Add` 的 2–5 倍。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html | ⬜ 不适用（本仓无跨 lane 归约链；`GatherMask` 的 `rsvdCnt` 是硬件顺带产出，不是 `ReduceRepeat`） |
| 19 | **保证执行队列里始终有"数目充足且无依赖"的并发指令**（"这些等待会堆积在执行队列中，导致后续指令无法及时发射"）。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/dual_issue_optimization.html | ❌ 形似违反。本仓是**逐查询串行**：算术 → 掩码 → 压实 → 标量回读 → 写回，每条查询是一条长依赖链（`AGENTS.md` §0.2 "查询维仍逐查询串行"）。⚠️ 但该页手法对应 `Reg::*`/`__simd_vf__`，**本仓无此接口**（见 §3.8.6.4.2 适用性注） |
| 20 | **别让同一 VF 里的寄存器超限**（数据寄存器 ≤32、掩码 ≤8、地址 ≤8、搬入/搬出缓存各 ≤4；超限时"编译器会进行数据的换入换出并加入同步指令，严重拖慢"）。 | 同上 | ❓ 未核（Basic API 级接口看不到寄存器分配，需 `msopprof`/编译报告） |

### 四、切分与多核

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 21 | **切分以 DataBlock（32 B）为最小单位，长度与起始地址都要对齐**。 | https://asc.gitcode.com/guide/operator_practice/simd_operator_impl/vector_programming_basic_api/multi_core_tiling/overview.html | ✅ 合规 |
| 22 | **充分利用 UB，减少 GM 搬运次数**（官方三原则之二）。 | 同上 | ✅ 合规（`NB` 已按形状放宽到 4096，`AGENTS.md` §0.7 第 1 条） |
| 23 | **把计算均衡分配到各核**（官方三原则之三）。 | 同上 | ❓ 未核。本仓 c1 每核 ≈3.75 条查询、c2/c8 每核 1 条（`AGENTS.md` §0.3），"均衡"与否未按官方口径量过 |
| 24 | **用 `GetBlockIdx()` + Tiling 参数算 GM 偏移，按主块循环 + 尾块单独收尾**。 | 同上 | ✅ 合规 |

### 五、测量（**本仓完全缺失的一环**）

| # | 祈使句 | 出处 | 本仓现状 |
|---|---|---|---|
| 25 | **用 `msopprof --output=<dir> <可执行文件>` 采集上板性能**，看 `PipeUtilization.csv` 的"计算单元和搬运单元耗时占比"。 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/collect_performance_data.html | ❌ 违反（从未做过）。本机无 NPU/CANN（`AGENTS.md` §7 `build\_devlab.py ping` 恒失败）；**但千域云 910B2 可 SSH**，按 `AGENTS.md` §0.0 是可用测量台 |
| 26 | **用 `trace.json` + `chrome://tracing` 看逐指令时间线**（"指令执行时间""指令/流水间同步连线"）。 | 同上 | ❌ 违反（从未做过）。这是官方唯一能看"单条同步指令代价"的路径 |
| 27 | **用"满核空核函数"量头开销基线**（官方方法：op_summary 里的 `TaskDuration`）。官方给出参考量级：**以 Atlas A2 系列产品为例，满核头开销约为 20~21 微秒**。 | https://asc.gitcode.com/guide/operator_practice/performance_analysis/analyze_performance_data.html | ✅ 等价做过。`v579-bd1probe`（B=1，3.547 µs）与 `v578-nullprobe2`（B=48，9.250 µs）就是本仓的空核函数探针（`AGENTS.md` §0.1 第 2 条）。⚠️ **口径不同**：我们是判题机整算子计时，不是 op_summary 的 `TaskDuration` |
| 28 | **用 `aic_mac_ratio` / `aic_mte2_ratio` 判断算子是 cube bound 还是 mte2 bound**；SIMD 算子看 `aiv_vec_time`。 | 同上（方法一） | ❌ 违反（从未做过） |

### 六、按官方"信息学"角度的三条额外提醒（都来自原文，不是我的推论）

1. **官方的所有性能对比数字，都配了"型号 + 场景"限定**（例如 DCI 页首"说明"框限定 950PR&950DT；
   `PaddingMode::Compact` 限定 950PR&950DT；掩码复用页"说明"框列 Atlas A3 + Atlas A2）。
   ⇒ 引用任何官方收益数字前，**先看那一页的说明框**。出处：各页页首"说明"框（见 §3.8.3 各页）。
2. **官方对"减代码"给过反向证据**：`avoid_tpipe_init_in_object.html` 的改造是**不改算法、只改对象放置**，
   官方自报 281 µs → 236 µs。⇒ 与 `AGENTS.md` §0.7 第 5 条"加代码就是税"方向一致（**但那是我方实测，不是同一件事**）。
3. **官方把"循环展开"明确标为"不保证产生收益"**，并要求"根据实际计算过程使用"。
   ⇒ 本仓若要照做，**必须真机验**，不能按文档推断收益。出处：`dual_issue_optimization.html`"说明"框。

---

## 全文完

- 抓取页数：**35 页**（34 页逐字摘录 + 1 页仅目录），**全部 HTTP 200，无死页**。
- 官方原文块：本报告所有 `>` 引用块均为**逐字抄录**（含原文的错别字与不通顺处，如 `ub_fusion` 页"计算输出从UB搬运到GM"与前文不一致处**保留原样**）。
- 本文**未做任何算术推算**；出现的每个数字都能在引用的原文里找到，或是本仓既有判题读数的转抄。
- 本文**未改动仓库任何既有文件**；新增文件全部在 `build/doc-perf/` 下。
