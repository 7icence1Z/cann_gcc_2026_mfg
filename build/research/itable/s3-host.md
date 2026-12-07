# 造表能不能挪出那个有毒位置？—— 四条 ABI 路线的判决书

> 对象：`ops/radius/v599-bdms20`（榜上最好一发，8/8 Pass）。问题只有一句：
> **`ix[e] = e*(DD*4)`、`ntab = min(n, 2048)` 这张 2048 项常量表，能不能在"造表位置"（`op_kernel/radius.cpp:1119-1128`）
> 之外备好，从而免掉每核 `ceil(ntab/2)` 次标量 `SetValue`？**
>
> 纪律：本文只写**源码证据**与**【INFERENCE】推断**（附反证条件）。作者无 NPU、无判题额度，
> **全文 0 处"实测/已验证"**；引用的现成真机读数一律注明来源文件。
> 行号口径：`data/statements.md` 用 raw-LF 行号（`AGENTS.md`「📍 题面行号口径」）；其余文件按 `read/grep` 行号。

---

## 0. 判决速览

| # | 路线 | 判决 | 决定性命中 | 每核预期省 | 判死/待验的代价 |
|---|---|---|---|---|---|
| 1 | **TilingData 携带** | **今天非法（容量 56 B）**；扩结构体后"可装载、能否零成本可用未证"，本仓已下令不发 | `handoff/ours/inbox/PRETABLE_VERDICT.md:27` `cap=56`；`:42-48` 抬注册容量**实测无效**；`:113,116-119` 自判"等额搬回、关闭" | 4.2–8.6 µs @ntab=2048（**仅当**拷贝真的免费） | 全 8 格付 8.2 KB/launch；宏落地地址未证；失败 = 越界读 → RE/WA |
| 2 | **加第 5 个输入张量** | **非法（外部固定定义）** | `refs/cannjudge-platform/功能参考-08-算子题目创建.md:295`（后台按 JSON 生成数据）＋`tools/cannjudge.py:140-143,171`（只交 4 个文件） | — | 编译期 arity 不匹配（`ops/radius/v549-ubdeep/NOTES.md:190-195` 同型错误） |
| 3 | **GM workspace** | **非法（平台上不可用）** | `build/research/qbox/DMA_BLOCKED.md:35`「`workspace` 形参不是一个可用的 GM 暂存区」 | — | 且 `op_host/radius.cpp:5`：非零 ws ⇒ `aclrtMalloc` 计费 **+920~1020 µs** |
| 4 | **跨核（一个核造、别的核 DMA）** | **非法，且算术上白干** | `refs/eigh-project/AGENTS-旧项目交接全文.md:494-495`（四条硬前置，缺一永久挂死；20 块屏障已证否） | **0**（见 §4.2：串行造表墙钟不变） | 起屏障要先有 16 MB 系统 ws；`docs/research/us_engineering.md:117` DataCache 不跨核一致 |

**⇒ 四条 ABI 路线都不成立/不划算。唯一还有正面证据的活口在核内**（换位置，不换载体），见 §6。

---

## 1. 先把账算清：今天这张表值多少 µs（这决定了所有路线的门槛）

- 造表点：`op_kernel/radius.cpp:1109` `ntab = min(n, NB)`；`:1119-1128` 每轮写 **两项一次 64 位**（`ix64.SetValue(e>>1, hi<<32|lo)`），
  `:1127` 奇数尾单写；`:1130` `PipeBarrier<PIPE_ALL>()`。⇒ **每核写 `ceil(ntab/2)` 次**。
- 单价：源码自己引的口径 `op_kernel/radius.cpp:1139`「按 4.9 ns/次（ENTRY_DECOMP §2）」；
  旧台账反解的另一档是 8.44 ns/次（`AGENTS.md` 第 161 炮段）。取 4.1–8.4 ns/次：
  | ntab | 写法 | 现值 |
  |---|---|---|
  | 2048 | 1024 次 | **4.2 – 8.6 µs** |
  | 1025 | 513 次 | 2.1 – 4.3 µs |
  | 512 | 256 次 | 1.1 – 2.2 µs |
- 交叉校验（真机，`AGENTS.md` 引 `build/devlab/notes/ENTRY_DECOMP.md`）：「造表后即 return」增量
  `+2.1/+10.1/+10.3/+16.7/+19.1 µs @ n=320/900/1025/2048/4097` 是在**上一代 2×ntab 次写**的形态上量的
  ⇒ 折算 4.1 ns/次，与上表一致。⇒ **今天（v427 一表 + v429 64 位并写之后）这张表只剩 4–8 µs/核，不是 16.7 µs。**
- **门槛推论**：任何"每 launch 固定加一笔、或让全 8 格一起变慢"的载体，只要单价接近 4 µs 就不划算——
  `c1/c2/c7/c8` 现在读到 `9.885/6.804/10.258/7.278 µs`（`2_roxy/TASK_H1.md:14` 口径的 v599 行），
  而判题机 µs 级单发噪声 **±2~3 µs**（`AGENTS.md` 第 167 炮）⇒ 小于 3 µs 的赢面读不出来。
- 适用范围（这条决定了收益归谁）：`grep` 全文件的 `SetValue` 建表**只有两处**——
  `RadiusGridScan`（函数起 `:984`）里的 `:1119-1128`，和 `RadiusBucketScan`（函数起 `:1449`）里的 `:1593-1598`；
  `RadiusScanQuery`（`:216`）、`RadiusVecGateScan`（`:533`）、`RadiusVecGateScanHalf`（`:720`）里**没有**建表。
  ⇒ 只有被路由进 GridScan / BucketScan 的格子付这笔钱。已知两格：**c8 走 `RadiusVecGateScanHalf`**
  （`AGENTS.md` 第 167 炮的构造性结论）⇒ **c8 今天根本不建表，省不到一分钱**；c1 的落点本仓**没有**构造性证据
  ⇒ 【INFERENCE】按 `xtstep` 路由推断它在 GridScan。反证条件：一次"造表后 return"档的 devlab 读数（c1 形状）。
  ⇒ 因此这笔钱的可回收面**比直觉小**：不能承诺"四格一起快 4–8 µs"。

---

## 2. 路线 1：TilingData 携带 —— 今天容量不够；扩结构体是唯一路，但"能用"未证

### 2.1 事实（都有读数）
- 结构体 **48 B**：12 个 `uint32_t/float` 字段，`op_kernel/radius_tiling.h:9-28`（末字段 `qblk` 在 L27）。
  `:8` 定死纪律「结构体布局就是对 kernel 的 ABI：加字段一律追加在末尾」。
- 判题路径上 tiling 那块 GM **只有 56 B**：`handoff/ours/inbox/PRETABLE_VERDICT.md:20-40`
  （探针 `v435cap` 读出 `cap=56 dsize=48 prefixeq=1`；`56 = sizeof+8`，来源是安装目录里
  `ascend910b/radius/Radius_*.json` 的 `/opParaSize = 56`，`PRETABLE_VERDICT.md:33-37`）。
- **"抬高注册容量"已被真机证否**：`PRETABLE_VERDICT.md:42-48`（`impl.Tiling(func, 8256)` 编、装 `rc=0`，重读仍 `cap=56`）；
  `handoff/ours/QUEUE.md:72` 同一条：「不是 `op_impl_registry.h` 那个 `max_tiling_data_size = 2048` 默认值」。
- ⇒ 结论：**8 KB `int32[2048]` 今天塞不进 `TilingData`**；读 `tiling+64` 就是越界读（`PRETABLE_VERDICT.md:57-62`）。

### 2.2 kernel 怎么把 tiling 拿进来、原始字节能不能当张量
- 入口：`op_kernel/radius.cpp:2237-2238` 形参里确有 `GM_ADDR tiling`；
  `:2246` `REGISTER_TILING_DEFAULT(RadiusTilingData)`；`:2247` `GET_TILING_DATA_WITH_STRUCT(..., tiling_data, tiling)`；
  `:2250` `op.SetTiling(tiling_data)`。
- **它是"按值结构体"，不是张量**：`GET_TILING_DATA_WITH_STRUCT` 把 `sizeof(T)` 字节从 GM 拷成一个**普通结构体对象**，
  之后内核只持有 `tiling_data` 这个对象，**不持有可 `DataCopy/Gather` 的 UB 基址**。
  `GET_TILING_DATA_WITH_STRUCT` 的宏展开源码本仓**从未抓到**（`docs/real-machine/HIASCEND-CPU-DEBUG.md:596` O4 仍标未解）
  ⇒ 「它落在 UB 的哪个地址、能否 `ReinterpretCast` 成 `LocalTensor`」是 **【INFERENCE】未证**。
  反证条件：在 devlab 里 `printf` 出 `&tiling_data` 与 UB 窗口比对（工程化算子工程禁 `printf`，只能落 OUTBIN）。
- 官方对这一拷贝的定性：「拷贝耗时为 us 级别」（`docs/speedup-playbook.md:49` 引官方页，标题就叫
  《限制 TilingData 结构大小》）；本仓口径把这次拷贝算在核内计时窗内（`docs/research/judge_economics_econ2.md:25`）。

### 2.3 扩结构体的代价与失败的形状（写给"发炮前"看）
- 若末尾追加 `uint32_t table[2048]`：`sizeof` 48 → **8240 B**；按 `56 = 48+8` 的同一 codegen 规律，
  `opParaSize` 应跟到 ~8248 B —— **【INFERENCE】**，只有 1 个数据点（48→56），不是定律。
- 付钱方：① 每次 launch tiling 传输 56 B → ~8.2 KB（**全 8 格都付**，`PRETABLE_VERDICT.md:64-66` 警告的正是这个）；
  ② `GET_TILING_DATA_WITH_STRUCT` 每核多搬 8 KB 到 UB。
- **这笔拷贝到底多少钱，本仓有两种互相矛盾的估计，谁都没量过**：
  - 乐观（纯带宽口径）：8 KB ≈ 40 ns，可忽略；
  - 保守（**本仓自己的判决**）：`PRETABLE_VERDICT.md:113` 原文——「`GET_TILING_DATA_WITH_STRUCT` 会**把整个结构体拷进 UB 栈**
    （8 KB/核），这是 v435 原本要避免的那笔钱，**等额搬回来**」。
  - 官方定性站在保守那一侧：《限制 TilingData 结构大小》明写这类拷贝「**耗时为 us 级别**」
    （`docs/speedup-playbook.md:49`）。若它真是逐字/逐块标量拷贝，8 KB 就是 µs 级 ⇒ **收益全被吃回去**。
  ⇒ **这就是路线 1 的净收益无法先验判断的原因**：分子（省掉 1024 次 `SetValue`，4–8 µs）和分母（8 KB 拷贝）
    用的是**同一把尺子**，而分母的单价今天没人量过。本仓已据此下过禁令：`PRETABLE_VERDICT.md:116-119`
    「**建议：这条线就此关闭**……在拿到那个读数之前，任何"表走 tiling"的包**一律不许发**」。
- **失败形状（判死链）**：若 `opParaSize` 不跟 `sizeof`（例如被 codegen 钉死在 56），
  `GET_TILING_DATA_WITH_STRUCT` 会从 56 B 的缓冲里拷 8240 B ⇒ **越界读** ⇒ 全 8 格 RE/WA。
  这与 `v435` 当初被 `capacity >= packet` 挡住的情形正相反（那次被挡住所以没炸，`PRETABLE_VERDICT.md:61-62`）。
- **判决**：**"合法但未证"，且本仓已有明确禁令：不发。**（`PRETABLE_VERDICT.md:116-119`）
  唯一正确的下一步是 **0 判题额度**的容量读回：把 `v435cap` 那具探针（读数见 `PRETABLE_VERDICT.md:20-25,97`；
  host 侧只打印 `GetRawTilingData()->GetCapacity()`，**不进提交物**）指向"已扩容结构体"的包，
  读 `cap/dsize/prefixeq` 三个数。`cap ≥ 8240` ⇒ 载体重开（仍要过 §2.3 那道拷贝价的账）；
  `cap == 56` ⇒ 这条路**永久关闭**，别再谈 tiling。
  两个已知的施工坑（`PRETABLE_VERDICT.md:99-102`）：host codegen 用 `-std=c++11`（`constexpr` 构造函数不能有函数体）、
  `msopgen gen` 对已存在的 `-out proj` 返回 `rc=108`（先删目录）。

---

## 3. 路线 2：加第 5 个输入张量 —— 非法

判定链（全部可查，最后一环标【INFERENCE】）：

1. **我们只交 4 个文件，题面数据不在我们手里**：`tools/cannjudge.py:140-143` 只收
   `tiling_h / tiling_key_h / host_cpp / kernel_cpp`，`:171` payload 就是这 4 个键；
   `ops/radius/template/_template.json` 里 `CMakeLists.txt`、两个子 `CMakeLists.txt`、`README.md` 全是 `"editable": false`。
   ⇒ 提交物里**没有任何东西能定义"判题机喂几个张量"**。
2. **数据是后台按题目 JSON 生成的**：「后台根据 JSON 中 `npu_cases` 的 `range` 或 `value` 生成 numpy 数组，
   写入 `.bin` 文件，再以 numpy ndarray 作为参数传入 `impl` 函数」
   （`refs/cannjudge-platform/功能参考-08-算子题目创建.md:295`）；每个 case 的 `input` 数组逐项给
   `shape/datatype/range|value`（同文件 `:154-176`），输入张量清单由 `input_desc` 定义（`:114-115`）。
3. **参考实现的签名被这份 JSON 钉死**：`:307`「参数名和顺序必须与 JSON 的 `input_desc + attr_desc` 一致」；
   `:190`「输入和输出的 dtype 组合必须与算子原型定义一致」——**一致性的方向是"我们的原型去符合 JSON"**。
4. **aclnn 的形参表也由 JSON 决定**：`:272` `param_desc`「按 aclnn 函数的参数顺序排列」；
   `:248` 若定义了 `op_api`，case 也按它写，「系统校验时优先使用 `op_api`」。
5. **平台侧另有一份内置实现**：`data/prob_6af1ca066bd0f9be379a6c84.json:17` `"use_baseline": false`，
   而 `:46` 写明 `use_baseline=false` ⇒「后台会运行内置的 aclnn 实现作为基线」。
6. **【INFERENCE】**判题机调用点的实参个数是我们改不动的（它不在提交物里）。反证条件：若某天有人把
   OpDef 加成 5 输入而判题仍 8/8 Pass，则本条作废。
   —— 但这个机制在**编译期**已经被本仓自己演示过一次：包内 aclnn 从 9 参变 10 参时，
   旧驱动直接编不过，报 `note: initializing argument 9 of 'aclnnStatus aclnnRadiusGetWorkspaceSize(...)'`
   （`ops/radius/v549-ubdeep/NOTES.md:186-195`）。真签名就 9 参（`docs/real-machine/CANNLab-AUTOMATION.md:302-307`）。
- **判决：非法。** 就算带宽/地址全对，第 5 个张量**没有人喂**：正向失败 = `Compile Error`（调用点 arity 不符）；
  侥幸编过则实参错位 ⇒ `Runtime Error` 或全 8 格 `Wrong Answer`。**这条路连一次判题额度都不值得花。**

---

## 4. 路线 3 / 4：workspace 与跨核

### 4.1 workspace：机制在本仓**存在**，但在平台上**不可用**
- 机制（本仓就有）：`op_host/radius.cpp:156-157` `size_t* currentWorkspace = context->GetWorkspaceSizes(1); currentWorkspace[0] = 0;`
  —— 接口在，值被故意写成 0；kernel 侧形参也在（`op_kernel/radius.cpp:2238`），但被 `:2245 (void)workspace;` 丢掉。
- 别人怎么用（`refs/` 里真有）：`refs/others/code/op_host/linalg_pinv.cpp:43-44`
  `ws[0] = platform.GetLibApiWorkSpaceSize() + …*sizeof(float)`；kernel 侧
  `refs/others/code/op_kernel/linalg_pinv.cpp:215/236` `GetUserWorkspace(workspace)`。
  ⇒ **"refs/ 里有"不等于"我们能用"**：那是另一份提交物、另一个 op 的 aclnn 流程。
- 我们的真机读数（同判题工具链、910B3、`build rc=0`）：
  `build/research/qbox/DMA_BLOCKED.md:21-25` / `handoff/ours/REPLY_1121.md:746-750` ——
  `GetUserWorkspace(workspace)+16 KB`、裸 `workspace+16 KB`、`SetSysWorkspaceForce` 后取 user、偏移 0，
  **四发全 RE**（`0x800000` / `fixp_error0 0x3000027`），而同一核读 `x`、读 `out` 都 PASS；
  `v457_dump` 把 `(int64)workspace` 读回 `0x12BFFFFCC000`，**`wsSize` 从 1 MiB 改到 2 MiB 指针一个 bit 没变**
  （`REPLY_1121.md:754`）⇒ 它根本不是我们申请的那块 buffer。
- 综合句：`DMA_BLOCKED.md:35`「**本 op 的 aclnn 流程里，`workspace` 形参不是一个可用的 GM 暂存区。**」
- 另有一条经济学封条：`op_host/radius.cpp:5`「线上把 `aclrtMalloc` 计入算子耗时，**实测 +920~1020 µs** ⇒ 小用例直接归零」。
  ⇒ 哪怕它可用，`ws[0] > 0` 本身就是自杀（这是本仓 `workspace = 0` 硬规则的来源）。
- **判决：非法。** 残留一格：【INFERENCE】上述 5 个探针**全在 AIC 半侧**（`DMA_BLOCKED.md:21-25` 的"MIX AIC 半侧"），
  AIV 半侧从未被同形探测过。反证条件/最便宜的复活测试：devlab 里 AIV 半侧 `GetUserWorkspace(workspace)` 写 4 B 再读回，
  `rc=0` 且值对 ⇒ 本条降级为"可用但计费"，但仍过不了 `+920~1020 µs` 那道门。

### 4.2 跨核（一个核造表进 GM、其余核 DMA）：非法，而且**算术上白干**
- 本仓**没有任何**跨核同步：`2_roxy/REPORT_H1.md:17-18`（`SyncAll`/`CrossCore*`/原子/静态 GM 状态全 0）；
  全文 `grep` 结果：`SyncAll` / `CrossCoreSetFlag` / `CrossCoreWaitFlag` / `DataCacheCleanAndInvalid` **各 0 处**
  （唯一命中是 `op_kernel/radius.cpp:78` 的注释本身）；16 处 `PipeBarrier<PIPE_ALL>`
  （`:568/754/1130/1181/1271/1536/1539/1541/1610/1641/1663/1704/1707/1712/1756/1823`）
  **全是块内**屏障。`:78` 自己也写着「workspace = 0，无 SyncAll，无跨核通信」。
- 原语**在 refs 里存在**：`refs/others/code/op_kernel/linalg_pinv.cpp:229` `AscendC::SyncAll<false>();`
  （配合 `:223` `DataCacheCleanAndInvalid<...,DcciDst::CACHELINE_OUT>` 读 GM 标志）。
- **但官方原型分两种**（`docs/real-machine/HIASCEND-CPU-DEBUG.md:517-518`）：
  软同步 `SyncAll(gmWorkspace, ubWorkspace, usedCores)` **要 GM workspace**；硬同步 `SyncAll<isAIVOnly,config>()` **无参**。
  约束（同文件 `:520-524` 原文要点）：`gmWorkspace ≥ 核数×32 B` 且**初值必须为 0**、`ubWorkspace ≥ 核数×32 B`、
  **逻辑 numBlocks ≤ 实际核数**（否则框架多轮调度插异常同步 ⇒ **卡死**）、
  「分离模式**建议用硬同步**…用硬同步要配 Kernel 类型 `KERNEL_TYPE_MIX_AIV_1_0`」。
  我们的 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)`（`op_kernel/radius.cpp:2244`）恰好是这个取值。
- **同一平台的上一届真机结论更狠**：`refs/eigh-project/AGENTS-旧项目交接全文.md:494-495`
  「`AscendC::SyncAll()` 四条硬前置：`SetBlockDim == GetCoreNumAiv() == 40` · `SetScheduleMode(1)` ·
  **系统 workspace ≥ 16 MB** · `KERNEL_TASK_TYPE(key, MIX_AIV_1_0)`。缺一即**永久挂死**（不是变慢）。
  **20 块的「便宜屏障」已被 SID `6ae61001` 证否。**」
  ⇒ 我们现在恰恰是 20 块（`2_roxy/TASK_H1.md:21` 的 v599 行），且 `ws=0`。**两条都不满足。**
- **还有一条独立的算术否决（这条最要命，即使屏障能用也一样）**：
  一核造表花的是**同一段串行墙钟**。20 核各自造 1024 次写 = 4–8 µs（并行）。
  改成"1 核造 + 19 核屏障等 + 各自 DMA 8 KB"：墙钟 ≈ 4–8 µs（那一核）+ 屏障 + 0.5 µs DMA ⇒ **只会更慢**。
  **只有当"造表本身被向量化"时跨核才有意义**（那时 1 核 0.2 µs 造完、全员 DMA）。
  也就是说：**跨核不是省钱的机制，它只是"把向量化后的产物共享出去"的机制** —— 而向量化今天正卡在
  "那个位置有毒"（`AGENTS.md` 第 158 后第 1 条：三发 `Muls`/`Cast`/`ArithProgression` **case 1 即 RE**）。
- 另一条否决来自一致性：`docs/research/us_engineering.md:117`（引 `scalar_read_write.html`）
  「多核访问同一 GM 地址会出现数据不一致，需要 `DataCacheCleanAndInvalid`」；
  `:145` 同义。⇒ 拿到手还要一处 DCCI，pinv 就是这么写的（`:223`）。
- **判决：非法（硬前置不满足 + 20 块已证否），且即使满足也不省钱。**

---

## 5. 那条"看似最便宜"的替代载体：`out` 当暂存 —— 不在本次四问内，只记一句
`out` 是**唯一已验证可读写的 GM**（`DMA_BLOCKED.md:40-41`），但它同时是结果区，
两阶段要用就得"造表 → 屏障 → 消费 → 屏障 → 写结果"，屏障问题原样存在。⇒ 不改变 §4.2 的结论。

---

## 6. 结论：四条 ABI 路线全否；唯一该做的是**在核内换位置**（零 ABI 风险）

### 6.1 为什么"换位置"而不是"换载体"
历史四发（`AGENTS.md`「造表这条线现在有 4 个读数、0 个成功」：`v365-vtab` int32 `Muls`、第 159 炮 `Cast`、
`v367`(`ArithProgression`)、撤掉的 `v370-ixs`）都是**同一个位置**上的失败；
而**唯一有正控的造表类原语是 `CreateVecIndex`**——它在向量门控臂里真机 8/8 Pass
（`v326-vecgate` / `v344-seggm-grid`，见 `AGENTS.md` 同段）。⇒ 口径必须是「**API 可用、位置有罪**」。
位置的具体嫌疑：`ix` 落在 `oIXB` 槽（`:1010` 分配、`:1045` 构造，**只按 64 B 对齐**）——
旧台账把它记作 `oIX`（v427 之前的槽名，`:1008-1009` 现在只剩空槽占位），**两者同一块 UB 尾部区域**，
原语落在那里即崩。⇒ 这条嫌疑**可以用"换到一块新申请的 32 B 对齐缓冲"来单变量检验**，不需要任何 ABI 改动。

⇒ **最便宜、单变量、零额度的下一发**：在同一函数里**新开一块 32 B 对齐的 UB 缓冲**（`TPipe`/`AllocTensor`
分配天然 32 B 对齐），把 `CreateVecIndex` 打在那儿，**不改任何 ABI、不改 host、不动 tiling 结构体**。
- 唯一变量 = 位置；原语选 `CreateVecIndex`（有正控）而不是 `Muls`/`ArithProgression`（无正控）。
- 预期收益（若成）：`ceil(ntab/2)` 次写 → 1 条向量指令 ⇒ **4.2–8.6 µs @ntab=2048、2.1–4.3 µs @1025**，
  **只落在进 GridScan/BucketScan 的格子上**（§1 末条：c8 不在其中，别把它算进赢面）。
  量级参照：`c1 9.885 vs tbest 5.130`、`c7 10.258 vs 5.197`（`2_roxy/TASK_H1.md:14-15`）——
  c1 若真在 GridScan 里，这 4–8 µs 正好是那 4.8 µs 差额的来源【INFERENCE，须 devlab 档位读数落定】。
- 反证条件（写死）：devlab `rc=0` + OUTBIN 与基线逐字节相同 → 才谈发炮；`rc=507035` 或
  `vec error info 0x3a00000046`（与 `ops/radius/v549-ubdeep/NOTES.md:176` 同型）⇒ 位置仍是有罪的，**永久关闭核内造表**。
- 若 `CreateVecIndex` 的表要直接喂 `GatherMask`：v427 已经证明"同一张表两用"可行
  （`op_kernel/radius.cpp:1131-1137`：拿字节偏移表给 GatherMask、取出后除以编译期常量 `DD*4` 还原），
  反过来"恒等表给 GatherMask、乘 `DD*4` 给 Gather"要多一条 `Muls`（**无正控**）⇒ 分两发、单变量。

### 6.2 若非要走 ABI 路线，唯一可承受的是路线 1 的"扩结构体"，且必须先做容量读回
机械改动清单（**不建议现在写，先读回 `cap`**）：
1. `op_kernel/radius_tiling.h`：`:28` 之后追加 `uint32_t table[2048];`，并加 `static_assert(sizeof(RadiusTilingData) == 8240)`。
2. `op_host/radius.cpp`：`:56` 之后用一张 `static const uint32_t TAB2/TAB3[2048]` `memcpy` 进 `tiling->table`（host 侧 ~1 µs）。
3. `op_kernel/radius.cpp:1119-1128`：删掉标量循环，改为从 `tiling_data.table` 取（**这一环是本路线的全部风险**：
   若宏落地地址不可 `ReinterpretCast` 成 `LocalTensor`，就只能一条一条 `SetValue` 抄进 `oIX`，**收益归零**）。
4. 门禁：`python -B build\_suite_vec.py <包>` + devlab `OUTBIN` 逐字节 + `cap/dsize` 读回三件套。
- **预期**：乐观 4–8 µs/核（**只有建表的那几格**），悲观 0 或负——因为 8.2 KB 的 tiling 传输与拷贝
  **全 8 格都要付**，而收益只落在 GridScan/BucketScan 的格子上。**这正是本仓下令不发它的原因**（§2.3）。
  判死条件：`cap < 8240`，或 OUTBIN 与基线不同，或 c1/c7/c8 任一 > +2 µs。

---

## 7. 台账与未验证项（照抄交接纪律）

| 项 | 状态 |
|---|---|
| 本文涉及的所有 µs | **全部来自他人既有读数**（文件已标）；本文作者 0 发、0 台 |
| `opParaSize` 是否跟 `sizeof(RadiusTilingData)` 走 | **【INFERENCE】**（仅 `48→56` 一个数据点）；反证=容量读回 `cap==56` |
| `GET_TILING_DATA_WITH_STRUCT` 落地是否可寻址成 `LocalTensor` | **【INFERENCE】**；宏展开源码本仓从未抓到（`HIASCEND-CPU-DEBUG.md:596` O4） |
| workspace 在 **AIV** 半侧是否可用 | **【INFERENCE】**：5 个探针全在 AIC 半侧（`DMA_BLOCKED.md:21-25`） |
| 硬同步 `SyncAll<isAIVOnly>()` 在 20 块 + `ws=0` 下 | **上一届同平台真机证否**（`AGENTS-旧项目交接全文.md:495`），本仓从未试过 |
| "位置有毒" vs "API 有毒" | 四发同位置失败但**三个不同 API 全无正控** ⇒ 二者仍混淆；`CreateVecIndex` 是唯一有正控的 |
| 改动 | 本文只新增 `build/research/itable/s3-host.md`，未碰 `ops/ data/ tools/ docs/ refs/`，未做任何 git 写操作 |
