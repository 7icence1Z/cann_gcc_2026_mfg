# SYNCALL_FACTS —— 10× 全局并行空间网格（借用 `out` 做 scratch，workspace=0）的三问硬结论

> 口径：`[REAL-official]` = 官方文档逐字（本页自己 `web_fetch` 抓的正文，URL 见 §5）；
> `[REAL PLATFORM]` = 判题机真机读数（带 sid）；`[READ]` = 读码/读台账；`[DERIVED]` = 我按读数换算的算术；
> `[UNVERIFIED]` = 本仓无证据，别当已知量。
> 本文所有内部行号都是 raw-LF 口径。

---

## 0. TL;DR（先看这张表）

| # | 问题 | 硬结论 | 证据等级 |
|---|---|---|---|
| 1 | `SyncAll()` / `SyncAll<true>()` 在 `workspace=0` 下能不能用？ | **能。硬件核间同步不带任何 GM 参数，判题机上 8/8 Pass 真跑过。** | `[REAL-official]` + `[REAL PLATFORM]` |
| 2 | 需要一个 `[40, numCells]` 的跨核直方图 scratch，怎么办？ | **`out` 里没有"尾部"可借**（零余量）⇒ 只能**覆写式暂存**在 `out` 内部，且**至少要 2 道硬屏障**；**原子加不是必需品且不支持 `int64`**。 | `[READ]` + `[DERIVED]` |
| 3 | 要不要显式设 `MIX_AIV_1_0` / `AIV_ONLY`？ | **都不要动。** 显式设 `AIV_ONLY` 会**丢掉**硬同步的官方依据；显式设 `MIX_AIV_1_0` 会**第一次真的**撞上「纯 vec 强制 MIX ⇒ workspace 不能为 0」那条约束（后果官方未写）。**唯一有 8/8 Pass 真机读数的是"不设"（自动识别）那条。** | `[REAL-official]` + `[REAL PLATFORM]` |
| 4 | 屏障单价 σ？ | **仍无干净读数。** 只有打包上限：`1 道屏障 + 22.79 MB 全平面写 ≤ +10.0 µs`（c4）/ `≤ +5.3 µs`（c5）。**发炮前必须先跑最小探针量 σ。** | `[DERIVED]`，窗口未配平 |
| 5 | 哪些用例能进屏障？ | **只有 c3–c6（`blockDim=40`）。c1/c2/c7/c8（`blockDim=20`）不许进** —— 抬到 40 块 = `+7.267 µs`（`t0(40)−t0(20)`），c2 总时间才 `7.4 µs`，数学上不可能。 | `[REAL PLATFORM]` |

**给设计的一句话**：`workspace=0` 不是这条路的障碍（官方 + 真机都证了），**真正的约束是「`out` 零余量」与「屏障单价未知且只能付在 ms 四格上」**。

---

## 1. Q1 —— `SyncAll` 在 `workspace=0` 下可用吗？**可用，已真机证实。**

### 1.1 `[REAL-official]` 两个重载是两个东西，硬同步根本不收 workspace

出处：`https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0204.html`（本次 `web_fetch` HTTP 200，逐字）

- **软同步**原型（要 GM/UB workspace）：
  `template <bool isAIVOnly = true> __aicore__ inline void SyncAll(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, const int32_t usedCores = 0)`
- **硬同步**原型（**无形参**）：
  `template <bool isAIVOnly = true, const SyncAllConfig& config = DEFAULT_SYNC_ALL_CONFIG> __aicore__ inline void SyncAll()`
- 参数说明表 2 三行逐字：
  - `gmWorkspace`：**「硬同步接口不支持该参数。」**
  - `ubWorkspace`：**「硬同步接口不支持该参数。」**
  - `usedCores`：**「仅在软同步接口中支持，硬同步接口不支持该参数。」**
- 调用示例结论句逐字：**「若以下用例改成使用硬同步，则不需要传入 syncGm，并且不需要使用 workQueue。」**
- 产品支持表：`Atlas A2 训练系列产品 / Atlas A2 推理系列产品` 一行，**软同步 `√`、硬同步 `√`** ⇒ 910B 硬件有全核同步指令。
- `isAIVOnly`：默认 `true` = 「纯Vector算子的全核同步，仅执行Vector核的全核同步」。
- 硬同步实现方式逐字：「硬同步接口内部使用 `CrossCoreSetFlag` 和 `CrossCoreWaitFlag` 实现（flagId 范围为 `[11-14]`），请勿与 `CrossCoreSetFlag`/`CrossCoreWaitFlag` 混用。」

⇒ **API 层面：硬同步不吃 workspace，`workspace_bytes = 0` 与之无冲突。**
（旧文「`SyncAll()` 需要 workspace ≥ 16 MB」错在把 MIX/硬同步的**发射路径门槛**当成了 API 要求；软同步真价只有 `核数×32B` GM + `32B` UB。见 `build/v1900_paradigm/BLUEPRINT.md` L139。）

### 1.2 `[REAL-official]` 硬同步的四个前置（官方原文，逐条）

同页约束说明：
1. **Kernel 类型**：「使用硬同步接口时，需根据场景设置Kernel类型：在纯Vector/Cube场景下，需设置Kernel类型为 `KERNEL_TYPE_MIX_AIV_1_0` 或 `KERNEL_TYPE_MIX_AIC_1_0`。」
2. **不许与 `CrossCoreSetFlag` 混用**（flagId `[11-14]` 被内部占用）。
3. **`numBlocks` ≤ 实际物理核数**，否则「框架在Kernel执行时会插入异常同步操作，导致Kernel卡死」。
4. **调度模式**：需满足 batchmode / 单流 / 无并发算子（多流、同流 ≥2 个并发算子、核数超订、≥2 个用同步的算子 ⇒ 死锁）。Kernel 直调用 `__schedmode__(mode)`，算子工程用 `TilingContext::SetScheduleMode`。

### 1.3 `[REAL PLATFORM]` 本仓真机先例：`v794-cellsfill2` —— ws=0 + 硬同步，8/8 Pass

这是**本次最关键的发现**（此前怪"本仓没有 `SyncAll` 真机先例"是**搜法错了**：`ops/radius/` 里 `^\s*SyncAll` 有 4 处真调用，被 250 行同款注释淹没了）。

| 项 | 值 | 出处 |
|---|---|---|
| 调用点 | `SyncAll();`（无参 ⇒ 硬同步，`isAIVOnly` 取默认 `true`） | `ops/radius/v794-cellsfill2/op_kernel/radius.cpp` **L2534** |
| 位置 | `Process` 顶层、`cellFill` 门内（`if (cellFill) { … SyncAll(); }`），早于 fast/slow 分路 | 同文件 L2490–L2536 |
| workspace | `currentWorkspace[0] = 0;` | `op_host/radius.cpp` **L155–156** |
| Kernel 类型 | **没设**（`tiling_key_radius.h` 里只有 `ASCENDC_TPL_ARGS_SEL`，无 `KERNEL_TYPE_SEL`；`Process` 里的 `KERNEL_TASK_TYPE_DEFAULT(...)` 是死门） | 全文件 grep |
| `SetScheduleMode` | **没调**（host 只有 `SetBlockDim`/`GetWorkspaceSizes`） | `op_host/radius.cpp` L152–156 |
| 判题结果 | sid `6b057cc385ad43bbe0af3eff` **status=Pass，8/8 全 Pass、prec 全 1** | `python -B tools\cannjudge.py query --sid 6b057cc385ad43bbe0af3eff` |
| 逐格 µs | `9.163 / 7.440 / 70.828 / **646.746** / **318.029** / 419.781 / 9.547 / 8.103` | 同上 |

**门是逐核同值的**（全部取自 tiling 常量，L2491–L2497）：
`bx==1 && by==1 && m∈[512,65536] && (k&7)==0 && n∈[1024,1<<24] && r>0 && r² 有限 && (o0&63)==0 && 建表费不等式 > 0`。
代数核对（用判题形状）：c4 `n=20480,m=22272` ⇒ 不等式 `+714 > 0` **进**；c5 `n≈61440,m≈5100` ⇒ `+3755 > 0` **进**；
c3（`m≈1500`）⇒ `−1013` **不进**；c6（`n=8192,m=43264`）⇒ `−531` **不进**。
⇒ **它只在 c4/c5 上真跑，而 c4/c5 的 `blockDim` 恰好是 40 = 判题机物理 AIV 数（满核）**，与 eigh 的「blockDim 必须 = `GetCoreNumAiv()`」先例**自洽**。

**由此直接否证的两条旧说法**：
- 🔴 「本仓没有 `SyncAll` + `workspace=0` 的先例」（`build/v1900_paradigm/BLUEPRINT.md` L140「硬同步在本仓不可用（双重禁止）」）—— **错，v794 就是**。`BLUEPRINT.md` L140 的推理链（硬同步要 MIX ⇒ MIX 要 ws>0）在 §1.4 被拆开。
- 🔴 eigh 四条前置里的「系统 workspace ≥ 16 MB」—— **对硬同步不成立**，v794 ws=0 就过了。（那 16 MB 属于 MIX/库 API 的发射门槛，`GetLibApiWorkSpaceSize()` 那一路；`refs/others/code/op_host/linalg_pinv.cpp` L42–L46 的 pinv 正是那条路，所以它 ws≠0。）
- 「`SetScheduleMode(1)` 必需」—— 在判题机上**未调也通过**（v794）。

### 1.4 那条「MIX ⇒ workspace 不能为 0」到底卡不卡我们？**卡不到"不设"这条路。**

`[REAL-official]` 出处：`…/atlasascendc_api_07_0218.html`（设置Kernel类型，本次 `web_fetch` HTTP 200，逐字）
- 约束原文：**「纯 cube 或者纯 vec 算子强制设定 kernel type 为 MIX 类型时，`workspace` 的大小不能设置为 0，需要设置一个大于0的值（比如16、32等）。」**
- **全页没写违反后果**（同区块只有"只为部分 tiling key 设置 kernel type ⇒ 编译报错"那条写了后果）。
- 同页另有：「使用 **Tiling模板编程**时，需要通过 `ASCENDC_TPL_KERNEL_TYPE_SEL` 设置Kernel类型即可，无需再通过该接口进行设置，**本接口不生效**。」
- 表 2 里**只有** `KERNEL_TYPE_MIX_AIV_1_0` / `KERNEL_TYPE_MIX_AIC_1_0` 两行带「（**带有硬同步**）」字样；`KERNEL_TYPE_AIV_ONLY` 行只说「仅启动 AI Core 上的 Vector 核」，**不带硬同步**。

把三句拼起来（这是 `BLUEPRINT.md` L140 与 `build/cb01/cliff/PREMISES.md` §B1 矛盾的裁决）：
1. 我们现在**没有"强制设定"**（`KERNEL_TASK_TYPE_*` 在 Tiling 模板编程下不生效，AGENTS §4(a)）⇒ 那条禁止式约束**前提不成立**，从未被触发；这解释了「我们一直写 `MIX_AIV_1_0` 字样 + ws=0 却从不报错」。
2. 于是硬同步靠的是**自动识别路径**。官方同页（`…/core_count_kernel_type.html`，AGENTS §4(f)）逐字：「算子工程会通过算子使用的指令自动识别算子类型 … **默认按照 AIC:AIV 为 1:2 的配比下发任务**。此外，**自动识别功能可能失效**」⇒ 我们极可能是「1:2 混合下发 + Cube 核空转」，而这是**官方点名的一种浪费**。
3. **v794 证明**：在这条"没设类型"的自动路径下，硬同步在判题机上能跑、能过、8/8 Pass。

⇒ **操作结论（Q3 的答案）**：
- **不要设 `AIV_ONLY`**：官方表 2 里 `AIV_ONLY` 不带硬同步 ⇒ 设了等于自己掐掉 §1.2 前置 1，且 `v970-tplkt`/`v983-kt` 已证 `AIV_ONLY` 的收益 ≈ 0（c1 −0.01 / c7 +0.07 / c8 +0.09 µs，全在噪声内）。
- **也不要设 `MIX_AIV_1_0`**：那会**第一次真的**"纯 vec 强制 MIX"，把上面第 1 条的豁免用掉，撞上一条**后果未知**的约束。它唯一的动机是省 Cube 头开销，而 `v983-kt` 已经说那笔钱 ≈ 0。
- ⇒ **保持现状（什么都不设）**。这是唯一有 8/8 Pass 真机读数支撑的配置。

### 1.5 Q1 还剩什么未知

| 未知 | 现状 | 怎么补 |
|---|---|---|
| **屏障单价 σ（µs/道）** | **无干净读数**。v794 把「1 道屏障 + 22.79 MB 全平面预填」与「删掉的逐槽尾写」打包，只能给上限 | 发炮前跑最小探针：`SyncAll(); return;` 形态（`ops/radius/v878-entryfloor-bigblock/op_kernel/radius.cpp` **L139** 就是这个形态，但**从未发炮**，`build/shotlog.tsv` 无 `v878` 行） |
| **`blockDim=20` 的格上硬同步能不能用** | **无判题机读数**；上届 eigh 记录「20 块的『便宜屏障』已被 SID `6ae61001` 证否」⇒ **当不可用**处理 | 若设计必须覆盖 c1/c2/c7/c8，需专发探针 |
| **自动识别的 1:2 是否稳定** | 官方说「可能失效，因为其依赖于编译优化的结果」；v794 一次通过 | 每个含 `SyncAll` 的候选包都要 8/8 复验 |

### 1.6 硬同步 vs 软同步 一页对照

| | 硬同步 `SyncAll()` / `SyncAll<true>()` | 软同步 `SyncAll(gmWs, ubWs, usedCores)` |
|---|---|---|
| GM workspace | **0**（官方「不支持该参数」） | `核数×32B`（40 核 = **1280 B**） |
| UB workspace | **0** | `32B`（每核） |
| 实现 | 硬件全核同步指令（内部走 `CrossCoreSetFlag` flagId `[11-14]`） | `IBSet`/`IBWait` 轮询 GM 标志位 |
| 官方评价 | 推荐 | 「仅适用于纯 Vector 场景，且**性能较低**」 |
| Kernel 类型要求 | 需 `MIX_AIV_1_0`/`MIX_AIC_1_0`（自动识别可满足） | 无 |
| 本仓真机证据 | **有**（v794，8/8 Pass，ws=0） | 无（`ops/` 零使用） |

⇒ 若真要在 `workspace=0` 下同步，**唯一正路就是硬同步**；软同步虽然只要 1280 B，但那 1280 B **也必须是 0**，且要自己从 `out` 借 1280 B（同样撞 §2 的零余量问题），性能还更差。**软同步这条路不值得走。**

---

## 2. Q2 —— 40 核直方图：要原子加吗？**不需要，且 `int64` 原子加不存在。**

### 2.1 `[REAL-official]` `SetAtomicAdd` 的 dtype 表把 `int64` 挡在门外

出处：`…/atlasascendc_api_07_0210.html`（本次 `web_fetch` HTTP 200，逐字）
- 原型：`template <typename T> __aicore__ inline void SetAtomicAdd()`；作用 = 对后续「`VECOUT/L0C/L1` → GM」的 `DataCopy` **开启原子累加**。
- 产品表：`Atlas A2 训练/推理系列产品` **`√`**。
- **dtype（A2 行逐字）**：「支持的数据类型为：`int8_t/int16_t/half/bfloat16_t/int32_t/float`；支持的数据通路为 `VECOUT/L0C/L1->GM`。」
  ⇒ **`int64_t` 不在表里。我们的 `out` 是 `int64`（题面 L269）⇒ 原子加不能直接落在 `out` 上。**
- 约束逐字：「累加操作完成后，建议通过 `DisableDmaAtomic` 关闭原子累加」；「**该指令执行前不会对GM的数据做清零操作**，开发者根据实际的算子逻辑判断是否需要清零，如果需要自行进行清零操作。」
  ⇒ **要先清零 ⇒ 清零本身就要一道屏障**（不是免费的）。
- 官方示例里 `SetAtomicAdd<T>()` 与 `AscendC::SyncAll()` **同页出现**（`CopyOut` 用原子加、`CopyIn` 末尾 `SyncAll`）⇒ 官方也认为"原子 + 屏障"是一对。

### 2.2 `[READ]` 本仓/他队真实用法（都是"能跑"的证据，不是"更快"的证据）

- **他队 radius 实现**：`build/refhunt/_driving/kernels__op_kernel__radius.cpp` **L176–179** —— `SetAtomicAdd<int32_t>(); DataCopyPad(...); SetAtomicNone();` 做**跨核前缀和**（`build/refhunt/REF_STRUCT_1128.md` L29 描述）。⇒ `int32_t` 原子加是真实可用的。
- 同一个文件用**单元素散射**（`DataCopyPad` 1 个有效 + 15 个零）把"逐个 id 加到 GM"变成 32 B 粒度 DMA —— 说明**散射的代价单位是一次 `DataCopy`（≥32 B）**，不是一次标量存。
- `[READ]` 「度数也走 `DataCopyPad` 原子加」的用法在 he 队算子里也出现（`build/v1920_refs_distill/` 摘录），即**直方图计数正是原子加的标准用例**。
- `[READ]` 原子写之后跨核**可见性**的标准件是 `DataCacheCleanAndInvalid<…, ENTIRE_DATA_CACHE>`；`build/check_v210/CHECK.md` L58 记录「173 个包里只有 `v210` 用」⇒ 本仓**从未在真机验证过它**（`v210` 那一发还是 `WA prec=0.93604`，sid `6afeb75485ad43bbe0f82aa8`）。
  ⚠️ 这条对**非原子**方案同样要紧：用 `*__gm__` 裸指针标量写（如 `args_.o0[s] = -1`）再让别的核读回，**跨核可见性没有官方保证**；编译框架只在**算子尾部**自动插 DCCI（`build/doc-perf/CANN_PERF.md` L270–L276）。⇒ **scratch 的写与读都走 `DataCopy`/`DataCopyPad`（MTE2/MTE3）比走裸指针安全。**
- `[UNVERIFIED]` 标量 API `AscendC::AtomicAdd(__gm__ T*, T)`「设备端无实现、链接 undefined symbol；68 个官方算子零使用」（转引自 `build/v1920_refs_distill/raw_docs/逐行对照_大佬代码__sync_48.md` L9）。本仓未复核，**别用**。

### 2.3 算术核对：容量够，但**`out` 没有"尾部"**

| 量 | 数值 | 依据 |
|---|---|---|
| 私有直方图 `[40, numCells]`，`numCells=1024`，`int32` | `40×1024×4 = 163 840 B = 160 KiB` | `[DERIVED]` |
| 同上，`numCells=4096`（三维 16³ 网格） | `655 360 B = 640 KiB` | `[DERIVED]` |
| c4 `out` 实测尺寸 | `16·M·K = 16×22272×64 = 22 790 656 B ≈ 22.79 MB` | `[READ]` `REF_STRUCT_1128.md` L55（`c4 m=22 272`）+ 题面 L269 `out=(2,E)`,`E=M·K` |
| c5 `out` 实测尺寸 | `16×5100×64 = 5 222 400 B ≈ 5.22 MB` | 与 `build/cb01/cliff/NOTES.md` 的 `5 222 400` **逐字节吻合** |
| 占用比 | `160 KiB` 占 c4 **0.72%**、c5 **3.14%** | `[DERIVED]` |

⇒ **"`out` 在 c4/c5 上有 5–20 MB"是输出总量，不是空闲余量**（这句必须纠正）。`out` 的分配恰为 `16·M·K` B，**零 Slack**：
- 题面 L269：`out | (2, E) | int64`，`E = M × max_num_neighbors`；
- kernel `args_.o1 = args_.o0 + args_.m * args_.k;`（`ops/radius/v794-cellsfill2/op_kernel/radius.cpp` **L2436**）⇒ 合法地址上限就是 `o0[2E−1]`；
- host `InferShape` 只 `return GRAPH_SUCCESS`（`op_host/radius.cpp` L162），不设 shape ⇒ 框架不会多给。

⇒ **直方图 scratch 只能"覆写式暂存"在 `out` 的某个 160 KiB 区间内**，不能 append。这带来两条硬纪律：
1. **必须两段式**：① 各核写 hist（落在 `out` 内的保留区间）→ **屏障 B1** → ② 各核读回全部 hist 并算前缀和 → **屏障 B2** → ③ 才许写真实输出（把该区间覆写掉）。
2. **必须可证"该区间最终被完整覆写"**：它覆盖的那些槽位属于哪些查询、这些查询在 ③ 里是否 100% 被写（含 `(-1,-1)` 填充），要写成一等式，不能靠"应该会写"。

### 2.4 原子方案 vs 私有直方图方案：代价对比（`[DERIVED]`）

两者**都要 2 道屏障**（原子方案也要：清零 → B1 → 原子加 → B2 → 读回；不多不少，就是少一道累加的读），差别只在流量：

| | 屏障数 | scratch 写流量 | scratch 读流量 | 额外前置 | dtype 风险 |
|---|---|---|---|---|---|
| **私有直方图**（不需原子） | 2 | 160 KB（40 核各写自己 4 KB） | `40 核 × 160 KB = 6.4 MB`（每核都要读全部 40 行做前缀和） | 无 | 无 |
| **`SetAtomicAdd<int32_t>`** | 2 | 160 KB（40 核各原子加 4 KB） | `40 核 × 4 KB = 160 KB` | **必须先清零**（`out` 内，要先写一遍） | 只能 `int32`（`int64` 不在表里） |

按 §2.5 的换算（`22.79 MB ↔ ≲10 µs`）⇒ 非原子方案多读的 `6.25 MB` 折 **≈2.7 µs**。
⇒ **结论：为了省 2.7 µs 去引入"原子 + 清零 + 可见性 + dtype 约束"不划算；私有直方图方案（无需原子）在算术、容量、语义上都成立，是首选。**
（`build/revive-algo/REPORT.md` L183–L185 早就写过同一条：「`SetAtomicAdd` 只能加（够做直方图，不够落位）」；落位仍然要靠定槽位直写，不需要原子。）

### 2.5 屏障/流量单价：只有打包上限，**σ 仍未知**

`[REAL PLATFORM]` 唯一可用的 A/B（跨窗口，未配平）：

| | v735（无同步/无预填） | v794（1 道硬同步 + 22.79 MB 全平面预填） | Δ |
|---|---|---|---|
| c4 µs | 636.7 | **646.746** | **+10.0（+1.6%）** |
| c5 µs | 312.7 | **318.029** | **+5.3（+1.7%）** |
| 判题 | 8/8 Pass | 8/8 Pass | — |

v735 读数来自 `ops/radius/v799-hitrow/NOTES.md` L5–6（`[判]` 口径），v794 来自本次直接 `query`。

**怎么读这个 +10.0 µs（关键）**：v794 换掉的是「逐槽尾写标量 GM 存」，而 `v799-hitrow` L12–L15 已用判题读数证明
**判题 c4/c5 的行被命中填满（`count == k` 直接 `continue`）⇒ 尾槽根本没存** ⇒ **删掉的那部分代价 ≈ 0**。
⇒ `+10.0 µs` 几乎全是「**1 道硬屏障 + 写 22.79 MB**」。
⇒ `[DERIVED]` 两个上界：**一道硬屏障 ≲ 10 µs（c4）/ ≲ 5.3 µs（c5）**；**22.79 MB 全平面写的有效聚合带宽 ≈ 2.3 TB/s**（10 µs 级）。

⚠️ **这仍不是 σ**：窗口未配平（v735 是 11-24 的 `636.3/312.7` 那一发），且两项混在一起。**别把「≈10 µs/道」当已知量写进预算。**
⚠️ 另一个用途更硬：**v794 说明"在 `out` 上铺满一整平面（22.79 MB）只要 ≈10 µs"** ⇒ 借用 `out` 做 scratch 的**带宽不是问题**（160 KiB 只是它的 0.7%），**问题全在屏障与语义纪律**。

---

## 3. Q3 —— `out` 的写安全与 Kernel 类型

### 3.1 `out` 写安全（真机规则 + 现有代码已满足的门）

- **32 B 写粒度**：`Duplicate`/向量写按 **32 B** 落盘，**不按 `calCount` 截断**；行跨步必须是 32 B 倍数且基址对齐，否则 `ACL error 507035`（AGENTS §4 第 1 条）。直方图区 `160 KiB` 是 32 B 的整数倍 ✓。
- **基址对齐门**：现有代码已有 `(o0 & 63) == 0` 门（v794 L2495）。note：这是**门**不是保证 —— 只有对齐时才进；不对齐时该路径必须退回。若新设计依赖 `out` 内某偏移的对齐，**同一道门要复用**。
- **`int64` 视图 vs `int32` 视图**：`out` 在 kernel 里是 `__gm__ int64_t *`（`args_.o0`，L2386），可直接 reinterpret 成 `int32_t`/`uint32_t` 做直方图；`v794` 已在 UB 侧用 `ReinterpretCast<int32_t>()`（L2500）走过同类操作。
- **可见性**：scratch 的**写与读都走 `DataCopy`/`DataCopyPad`**（MTE 通路），**不要用 `*__gm__` 裸指针标量写 scratch 再跨核读**（§2.2 最后一条：框架只在算子尾部自动插 DCCI）。
- **不许越界**：合法上限 `o0[2E−1]`、`o1 = o0 + E`；写 `2E` 之外 = OOB，`ACL` 直接崩。
- **不许写坏输入**：`workspace=0` ⇒ 唯一的可写 GM 面就是 `out`。

### 3.2 Kernel 类型：**什么都不设**（结论见 §1.4，这里只补一张决策表）

| 选择 | 官方依据 | 8/8 真机读数 | 结论 |
|---|---|---|---|
| **不设**（现状：自动识别，默认 AIC:AIV 1:2） | 07_0218：类型设置走 `ASCENDC_TPL_KERNEL_TYPE_SEL` 才生效，"本接口不生效"；自动识别「可能失效」 | **有**（v794） | ✅ **保持** |
| `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` | 表 2 `AIV_ONLY` 行**不带**硬同步 | 有（`v983-kt`/`v970-tplkt`），收益 ≈0 | ⛔ 用 `SyncAll` 时**禁止**（会掐掉硬同步的官方依据） |
| `ASCENDC_TPL_KERNEL_TYPE_SEL(MIX_AIV_1_0)` | 表 2 带「（带有硬同步）」✓，**但**触发「纯 vec 强制 MIX ⇒ ws 不能为 0」 | **无** | ⚠️ 唯一动机（省 Cube 头开销）已由 `v983-kt` 判≈0 ⇒ **不做** |
| `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` | **死门**（Tiling 模板编程下不生效，AGENTS §4(a)） | 无关 | ⛔ |

---

## 4. 对 10× 设计的直接影响（可执行清单）

1. **`workspace=0` 不是障碍。** 硬同步官方无 workspace 参数，判题机 8/8 Pass 已证（v794）。**别再为"要 workspace"设计任何降级路径。**
2. **c1/c2/c7/c8 不许进屏障。** 它们 `blockDim=20`；抬到 40 块 = `+7.267 µs`（`t0(40)−t0(20)`，判题机三点标定），c2 总时间才 `7.4 µs`，c8 `8.1 µs` ⇒ **数学上不可能**。且上届 eigh 记录 20 块屏障在判题机被证否（SID `6ae61001`）⇒ **10× 网格只能落在 c3–c6 上；µs 四格必须保持无屏障**（这正是它们的"零跨核通信"现状，别动）。
3. **scratch 必须覆写式**：`out` 零余量（`16·M·K` B，`o1 = o0 + M·K`）。任何"放 `out` 尾部"的说法**作废**。
4. **2 道屏障 + 全覆写证明**是这套方案的**最低语义成本**；写成等式（覆盖哪些槽 → 由哪些查询写 → 那一步是否 100% 写满）。`r=0`、`k` 非 8 倍数、`o0` 未 64 B 对齐等 fail-closed 门必须**抬到第一道屏障之前**，保证**要么全进、要么全不进**（v794 L2491–L2497 就是范本）。
5. **屏障只放在"逐核同值门"内是安全的**——v794 是这方面唯一的正面真机证据（AGENTS §4 第 3 条「只放最外层作用域」的真实内容是**逐核同值/同次数**，不是"字面上不能进 `if`"；**但任何依赖 `bid`/局部状态的判断都不许跨过它**）。
6. **σ 必须先量。** 发最小探针（`SyncAll(); return;` 形态，`ops/radius/v878-entryfloor-bigblock/op_kernel/radius.cpp` L139 已写好但**从未发炮**），或在 v794 形态上做 `SPIN ∈ {1, 4, 16}` 的纯计时 A/B，**8/8 Pass 构造性成立**（输出不变）。
   预算口径（`[DERIVED]`，先当量级用）：c4 目标 `≈58 µs`（10×，从 585），2 道屏障按 `≲10 µs/道` 上限算 = **34% 预算**；按 `≈2 µs/道` 算 = 7%。⇒ **σ 的两个量级给出完全不同的可行性判断，必须先测。**
7. **不要引入原子加**（§2.4）；真要引入也必须是 `int32` + 先清零 + `DataCacheCleanAndInvalid`。
8. **Kernel 类型不动**（§3.2）。任何"顺手设个 `AIV_ONLY` 省 Cube 头开销"的想法，在含 `SyncAll` 的包里**直接违禁**。

---

## 5. 出处清单

**官方（本次自抓，逐字）**
- `SyncAll`：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0204.html>
- 设置Kernel类型：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html>
- `SetAtomicAdd`：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0210.html>
- 核间同步（父主题，列出 `IBSet`/`IBWait`/`SyncAll`/`CrossCoreSetFlag`/`CrossCoreWaitFlag`/`InitDetermineComputeWorkspace`/`NotifyNextBlock`/`WaitPreBlock`）：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0268.html>
- 自动识别/混合启动/同地址访问冲突：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>（AGENTS §4(e)(f) 已逐字核对）

**本仓（判题机读数）**
- `v794-cellsfill2` 判题：sid `6b057cc385ad43bbe0af3eff`，8/8 Pass，`c4 646.746 / c5 318.029`
- `v735` 基准读数：`ops/radius/v799-hitrow/NOTES.md` L5–6（`636.7 / 312.7`）
- `v794` 源码：`ops/radius/v794-cellsfill2/op_kernel/radius.cpp` L2436 / L2490–L2536 / L2500；`op_host/radius.cpp` L152–156
- 判题行被命中填满（尾槽不存）：`ops/radius/v799-hitrow/NOTES.md` L12–L15
- `out` 零余量：`data/statements.md` L269；`build/cb01/cliff/NOTES.md` L43–L109；`build/cb01/cliff/PREMISES.md` §A
- 那条矛盾的原文：`build/v1900_paradigm/BLUEPRINT.md` L139–L140（**L140「硬同步在本仓不可用」本文判为错**）、`build/cb01/cliff/PREMISES.md` L93–L124（§B1 判为对）
- 他队 radius 的 `SetAtomicAdd<int32_t>` 前缀和：`build/refhunt/_driving/kernels__op_kernel__radius.cpp` L176–179；`build/refhunt/REF_STRUCT_1128.md` L29
- `int64` 无原子加：`build/research/bign/BIGN.md` L237；`docs/speedup-playbook.md` L56
- `DataCacheCleanAndInvalid` 从未真机验证：`build/check_v210/CHECK.md` L58；框架只在尾部自动插 DCCI：`build/doc-perf/CANN_PERF.md` L270–L276
- 上届 eigh 的四条前置与「20 块屏障被证否」：`refs/eigh-project/AGENTS-旧项目交接全文.md` L488–L495；`refs/eigh-project/研读笔记-前三名eigh代码.md` L232 / L345
- 本仓 `SyncAll` 的全部真调用（4 处）：`ops/radius/v794-cellsfill2` L2534、`v795-cellsfill-nc40` L2534、`v796-cellsfill-nc80` L2534、`v878-entryfloor-bigblock` L139（后三者**从未发炮**，`build/shotlog.tsv` 无对应行）
- 真实提交过的算子里的 `SyncAll` 先例（但 ws≠0）：`refs/others/code/op_kernel/pinv_*.h`、`refs/others/code/op_host/linalg_pinv.cpp` L42–L46

**本文判死的旧说法**
1. 「`SyncAll()` 需要 workspace ≥ 16 MB」—— 错（那是 MIX/库 API 的发射门槛）。软同步只要 `核数×32B`，硬同步 **0**。
2. 「硬同步在本仓不可用（双重禁止）」（`BLUEPRINT.md` L140）—— 错（v794）。
3. 「本仓没有 `SyncAll` + `workspace=0` 的先例」—— 错（v794，8/8 Pass）。
4. 「`out` 在 c4/c5 上有 5–20 MB 可以当 scratch 尾部」—— 量对、结论错：5.22 MB / 22.79 MB 是**输出总量**，`out` **零余量**，只能覆写式借用。
5. 「`SyncAll` 一定不能放进 `if`」—— 措辞不准：真实约束是**逐核同值/同次数**；v794 是"逐核同值门内硬同步 8/8 Pass"的正面真机反例。
