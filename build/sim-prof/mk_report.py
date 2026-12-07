# -*- coding: utf-8 -*-
# 生成 build/sim-prof/REPORT.md（纯 LF，无控制字符）
from pathlib import Path

T = r"""# 本机（Windows 无 NPU 无 CANN）能不能装官方 CANN 仿真器 + msopprof 来做本地性能采集

> 题目原文：**能不能在我们这台没有任何 NPU、也没装 CANN 的 Windows 开发机上，用「官方 CANN 仿真器 + msopprof」做本地性能采集，从而不再靠"发一炮才拿到一次读数"来 A/B。**
> 本机实测：Windows 11 家庭版 26200 / 16 逻辑核 / 31.6 GB 内存 / C 盘剩 25.7 GB、D 盘剩 79.6 GB / **无 WSL** / 无 docker / `ASCEND_HOME_PATH` 空 / `C:\Program Files\Huawei` 空。
> 调研日期：**2026-11-25**。本文件里的每条结论后面都跟「依据」或「反证条件」；没有证据的地方一律写 `[UNVERIFIED]` 并给反证条件。
> 环境：本 agent **没有**执行任何发炮、没有 ssh 任何远端、没有装任何软件（只有一次 `Invoke-WebRequest -Method Head` 探测包体积，失败）。

---

## 0. 一页判决

| # | 问题 | 答案 | 置信 | 依据 |
|---|---|---|---|---|
| 0-1 | 这条说法的**原始出处**在哪 | `wuooo339/JustKernel` 的 `docs/judge-only.md`，标题「独立仿真与精选官测」 | 高（逐字抓到） | §1，jsDelivr 裸文件 HTTP 200 |
| 0-2 | 官方仿真器能采到**逐指令 cycle / 执行次数 / PIPE / UB Bank 冲突 / 流水图**吗 | **能**，Atlas A2 全列支持（`耗时cycle`/`执行次数`/`UB Bank冲突`/`vec计算单元利用率`/`Process Bytes` 全绿） | 高（官方表逐字） | §2.2 表 2-3，`msopprof_simulator_user_guide.md` L553-566 |
| 0-3 | 它能区分「一 op 一次等待」和「一 op 展开 N 条物理指令」吗 | **能，而且这是它最强的能力**：`core*_instr_exe.csv` 每条物理指令一行（`instr/addr/pipe/call_count/cycles`）⇒ 数行数就是展开倍数 | 高（字段表逐字） | §2.3 |
| 0-4 | 本机能装出来吗 | **技术上能**（WSL2），但**没有 Windows 原生 CANN**；装一次 = 管理员 + 重启 + 10~15 GB 级 + 一天调试 | 中（"无 Windows 版"是推断，见 §3.1 `[UNVERIFIED]`） | §3 |
| 0-5 | 装出来之后还要什么才能跑 | 还差**三样**：① 能编 910B3 的 `bisheng/ccec`（= 整个 CANN toolkit）② 一个**功能正常**的 `test_aclnn_radius` 驱动 ③ `-g` 编出的算子和 910B3 仿真库目录 | 高（官方逐字 + 我自己 env1 日志） | §3.3 |
| 0-6 | 它买到的数字能不能进我们的 µs 台账 | **不能。一次都不行。** 模型 cycle ≠ 910B3 真机 µs | 高（冠军仓自己写明 + 跨机实测） | §4.1 |
| 0-7 | 对我们的 H1/H2/H3 有没有裁决力 | **H2/H3 有（结构判定，一次性）**；**H1 只有半票**（无 stall 列，要从 `trace.json` 自己算）；**A/B 裁决永远没有** | 高 | §2.5、§4.2 |
| 0-8 | 值不值得干 | **判决 B**：只在「以后要长期、离线、零成本地反复做结构分析」这个前提下值得；**为当前这一个问题（判 H1/H2/H3）不值得**——同样的结论 ¥0.6 + 10 分钟就能在已有真机上拿到，且是真机数据 | 高 | §5 |

**一句话**：**这条路是通的，但它卖的不是"第二次读数"，是"第一次看见内部"。** 它能把 355.8 µs 里"到底谁在等"这件事**问出答案（一次性）**，但**永远不会**给出能和判题机对齐的 µs，所以「不再靠发炮 A/B」这个目标**达不到**——A/B 的裁决权永远在真机。

---

## 1. 原始出处：谁说的、出处原文、比转述强还是弱

### 1.1 出处坐标

| 项 | 值 |
|---|---|
| 仓 | `wuooo339/JustKernel`（描述逐字：`An observable multi-agent lab for Ascend kernel engineering: Deep Agents, A2A, independent simulation and curated judging.`） |
| 文件 | `docs/judge-only.md`，首行标题 `# 独立仿真与精选官测` |
| 抓取 URL | `https://cdn.jsdelivr.net/gh/wuooo339/JustKernel@main/docs/judge-only.md`（HTTP 200，2026-11-25） |
| 同文件 GitHub 路径 | `https://github.com/wuooo339/JustKernel/blob/main/docs/judge-only.md` |
| 仓状态 | 31 commits、**star 0 / fork 0**、MIT |
| 本仓是否已有该仓快照 | **没有**（`refs/GitHub_wuooo339_JustKernel/` `Test-Path` ⇒ False；`refs/_总汇_扫荡成果_20261113.md` 第 7 行只记了"冠军仓：多 agent kernel 实验室"，**正文里没有 msopprof / 仿真 / 性能采集任何一个字**） |

⇒ **依据**：转述里的「性能采集始终只有 1 个」「msopprof 详细性能采集」「独立仿真与精选官测」三句，在本仓任何文件里都搜不到；它们全部来自这个**远端 GitHub 文件**，此前从未被本仓收录过。
⇒ **反证条件**：若 `docs/judge-only.md` 在 main 分支被改写，或该仓转为私有，则本节引用作废（应把裸文件存档到 `build/sim-prof/` 再引用）。

### 1.2 相关段落逐字（6 条，全部来自同一文件）

1. 「默认路径是 ConfusionMulGrad / judge-only：**无需 SSH 或物理 NPU，但真实独立仿真仍需 Linux/CANN Worker**。面板预演不需要这些环境。」
2. 「**已验收环境为 Ubuntu 22.04 / WSL2、CANN 9.0.0 和 Ascend910B4 仿真库。不安装或分发 NPU 驱动。**」
3. 「**性能采集始终只有 1 槽**：官方工具不支持在同一个 Device 同时拉起多个采集任务，不能将实验槽数当作性能仿真并行数。」
4. 「默认实验分两段：全部选定输入运行 PVModel 功能仿真并校验两个输出；全部通过后，按输入包固定选择每种归约轴类别中**元素数最少的一个代表点**，运行 CAModel / `msopprof` 详细性能采集。代表点由控制器决定，团队不能通过只挑简单点来通过完整送测门槛。」
5. 「**CPU 仿真指标不换算成 NPU 耗时或官方分数。**」
6. 「**Windows 盘符的默认 WSL 挂载权限可能被官方 profiler 拒绝。**为仿真选择有正常 Linux 私有权限的目录；必要时只对专用目录配置启用 metadata、正确 UID/GID 和私有 umask 的 DrvFS 挂载。不要关闭 profiler 检查或修改全部磁盘权限。」

另外两条（同为该文件）：
7. 「`simulate_kernel` 已从能力检查改为实际队列工具，**底层执行 `msopprof simulator --soc-version=Ascend910B4`**；没有新鲜的 Worker 心跳或工具版本不匹配时明确返回 unavailable。」
8. 「编译和详细性能采集的单阶段上限仍为 **600 秒**。」「功能仿真默认每点最多 **1800 秒**、整次实验最多 **3600 秒**」

### 1.3 转述 vs 原文：哪句强了、哪句弱了

| 转述 | 原文 | 判定 |
|---|---|---|
| 「性能采集始终只有 1 个」 | 「性能采集始终只有 **1 槽**」+ **给了理由**（同 Device 不能并行采集） | 转述**弱化**：丢了单位（槽）和依据；数字方向对 |
| 「msopprof 详细性能采集」 | 「按输入包固定选择…**元素数最少的一个代表点**，运行 CAModel / `msopprof` 详细性能采集」 | 转述**强化**：原文是**每类只挑一个最小代表点**（不是全量、不是每格），听起来像每次都能全量采集 |
| 「独立仿真与精选官测」 | 就是该文件的一级标题；也等于仓库 About 的英文直译 | **准确** |
| （转述没说的） | 「真实独立仿真仍需 **Linux/CANN Worker**」「**Ubuntu 22.04 / WSL2**」「CANN **9.0.0**」「**Ascend910B4**」「**CPU 仿真指标不换算成 NPU 耗时或官方分数**」「Windows 盘符权限可能被 profiler 拒绝」 | 转述**漏掉了全部三条决定性约束** |

⇒ **依据**：上表逐句对照，原文 100% 可核。
⇒ **结论强度**：这份材料只是**「有人这么干过并跑通」的存在性证据**，不是"这么做有用"的效力证据——它自己的第 5 条把效力主动砍掉了（模型指标不换算成 NPU 耗时/分数），第 4 条说明详细采集每月只挑一个代表点。而且它是 910B**4**，不是我们判题机的 910B**3**。

---

## 2. 官方能力边界：msopprof simulator 到底采什么、它自己说不支持什么

### 2.1 产物目录（官方逐字，`msopprof_simulator_performance_data.md`）

```
OPPROF_{timestamp}_XXX
├── dump/                      // 原始仿真 dump
└── simulator/
    ├── core0.veccore0/
    │   ├── core0.veccore0_code_exe.csv    // 代码行耗时
    │   ├── core0.veccore0_instr_exe.csv   // 逐指令信息
    │   └── trace.json                     // 该核指令流水图
    ├── core0.cubecore0/ ...
    ├── visualize_data.bin                 // 流水图 + 热点图（MindStudio Insight）
    └── trace.json                         // 全核汇总流水图
```

### 2.2 三个 CSV 的字段（官方表逐字）

| 文件 | 字段 | 字段解释（官方原文） |
|---|---|---|
| `core*_code_exe.csv` | `code` | 代码行，格式为 `代码文件路径:行号` |
| | `call_count` | 对应代码行所涉及指令的**调用次数** |
| | `cycles` | 该代码行所涉及的指令在 AI Vector/Cube Core 上执行的 **cycle 总数** |
| | `running_time(us)` | 代码行的**有效执行时间**，单位 μs |
| `core*_instr_exe.csv` | `instr` | 代码指令名称 |
| | `addr` | 代码指令对应的 **PC 地址** |
| | `pipe` | PIPE 类型，包括 **MTE1/MTE2/MTE3** 和计算单元 **VEC/CUBE** |
| | `call_count` | 该指令的**调用次数** |
| | `cycles` | 该指令执行的 **cycle 总数** |
| | `running_time(us)` | 指令的**有效执行时间** |
| | `detail` | 指令执行的详细参数，如数据搬运的**源/目的地址、长度、步幅** |

### 2.3 热点图能力表（官方「表 1 msopprof simulator 热点图的功能介绍」，L553-566 逐字）

| 列名 | Atlas A2 | Atlas A3 | 推理系列 | 950PR/950DT | 说明（官方） |
|---|---|---|---|---|---|
| 源码 | 支持 | 支持 | 支持 | 支持 | - |
| 指令PC地址 | 支持 | 支持 | 支持 | 支持 | - |
| PIPE | 支持 | 支持 | 支持 | 支持 | - |
| **耗时cycle** | **支持** | 支持 | 支持 | 支持 | 查看算子源码与指令的耗时情况 |
| **执行次数** | **支持** | 支持 | 支持 | 支持 | 查看算子源码与指令的执行次数 |
| GPR Count | 支持 | 支持 | 支持 | 不支持 | 查看寄存器使用情况 |
| **UB Bank冲突** | **支持** | 支持 | 支持 | 不支持 | - |
| **vec计算单元利用率** | **支持** | 支持 | 支持 | 不支持 | - |
| Process Bytes | 支持 | 支持 | **不支持** | 不支持 | 与 GM 有关的数据搬运量 |

⇒ **依据**：我们判题机是 910B3（Atlas A2 系列）⇒ **上表 A2 列全绿，没有一项"不支持"**。这是整条路最强的抓手。
⇒ **反证条件**：若 `--soc-version=Ascend910B3` 的仿真库目录在我们装到的 CANN 版本里不存在，则整表作废（§6 U3）。

### 2.4 指令流水图能看什么（官方逐字）

| 能力 | 官方原文 |
|---|---|
| 通道 | `VECTOR / SCALAR / Cube / MTE1( L1→{L0A/L0B,UBUF}) / MTE2({DDR/GM,L2}→{L1,L0A/B,UBUF}) / MTE3(UBUF→{DDR/GM,L2,L1}) / FIXP / FLOWCTRL / CACHEMISS / USEMASK / ALL / PUSHQ / RVECLP / RVECSU / RVECLD / RVECEX / RVECST` |
| 时序 | 「展示各PIPE中各指令的运行时长以及**不同PIPE间的指令依赖关系**」「支持将流水指令信息与代码关联」「支持在选中详情展示与GM有关指令的**数据搬运量**」 |
| **同步等待** | 「在MindStudio Insight中，用户可选中仿真流水图中的目标PIPE通路，以查看**同步指令的等待信息**。**Atlas A2/A3 展示为 SET_FLAG/WAIT_FLAG 指令**」 |
| scalar 头开销 | 「通过设置 `--aic-metrics=overhead` 来控制 scalar 头开销功能是否使能。scalar 头开销的时间可以划分为 **cache 和 ccu** 两部分开销。cache_time 表示指令从 icache 发出到进入 IQ 的时间，ccu_time 表示指令从进入 IQ 到 pop 出去的时间。」 |
| 可视化缺口 | `trace.json` 可拖进 `chrome://tracing`（W/S/A/D 缩放平移）；`visualize_data.bin` **只能**用 MindStudio Insight（需单独装） |

### 2.5 三个假设 × 仿真器能给什么（本报告的核心判定矩阵）

我们要判的三件事（c4 那 355.8 µs / ≈388 个 block 级 op ≈ 1281 cycle/op，而同结构段只有 ≈359 cycle/op，3.5×）：
**H1** 真延迟（同步 GM 读 / MTE2 等待 / 流水排空）；**H2** op 数被数错（500 条源码 op 实际展开成 3~4 条物理指令）；**H3** 每个 op 被 `PipeBarrier<PIPE_V>` 排空（32×64 lane 微指令 × 40 cycle）。

| 假设 | 仿真器能给的直接证据 | 能不能判 | 判定强度 | 缺什么 |
|---|---|---|---|---|
| **H2 op 展开倍数** | `instr_exe.csv` **每条物理指令一行**（`instr/addr/pipe/call_count/cycles`）；`code_exe.csv` 给每**源码行**的 `call_count`/`cycles` | **能，最强** | **一次性定案** | CSV 里 `instr_exe.csv` **没有 `code` 列**，只有 `addr`；逐指令→源码行号的 join 只能靠 Insight 热点图界面或自己拿 `-g` 的 dwarf 反解 |
| **H3 PipeBarrier 排空** | ① `PipeBarrier<PIPE_V>` 在 A2 上落成 **SET_FLAG/WAIT_FLAG**（官方流水图原文）；② 这些指令在 `instr_exe.csv` 里是**独立的行**，有 `instr`/`cycles`/`call_count`；③ 热点图给每行 `耗时cycle` | **能** | **一次性定案**（数 flag 对数 = barrier 数） | 需要热点图或反汇编来把 flag 对归到"每个 op 一次" |
| **H1 真延迟** | ① `pipe=MTE2` 的逐指令 `cycles`；② `trace.json` 有每条指令的起止时刻 ⇒ **各 pipe 的空转 gap 可以自己算**；③ Process Bytes 给搬运量；④ `--aic-metrics=overhead` 给 scalar 头开销 | **半票** | **只给"看得见的空转"，不给"为什么空"** | **官方没有任何 "stall cycles"/"MTE2 等待 cycle" 列**；GM/L2 延迟是**模型参数**，不是 HBM 实测 ⇒ "真延迟" vs "模型假设"分不开 |

⇒ **依据**：§2.2 + §2.3 + §2.4 全为官方逐字。
⇒ **关键结论（这是本题最值钱的一条）**：**H2 和 H3 都是"编译产物属性"，与 shape 无关。** ⇒ 判定它们**不需要跑 c4 那个 355.8 µs 的大 shape**，只需要**一个能跑通的最小 shape**（例如 c6 档 `n<8192`，或干脆 `m=20,n=256`）。这让"单次采集 <5 min"的官方上限完全不成约束。
⇒ **反证条件**：若我们最小 shape 的 kernel 走了**不同的 tiling key 分支**（`RadiusScanQuery` vs `RadiusGridScan`），那 `instr_exe.csv` 数出来的是**另一条臂**的展开倍数，不能外推到 c4 的臂。**必须先确认最小 shape 与 c4 落在同一个 tiling key 上**（这是本报告给的头号执行风险）。

### 2.6 官方自己写的限制（逐字，全部在 `msopprof_simulator_user_guide.md`）

| # | 限制原文 | 对我们的后果 |
|---|---|---|
| L53 | 「性能数据采集时间建议在 **5min 以内**，同时推荐用户设置的内存大小在 **20GB 以上**（例如容器配置：`docker run --memory=20g`）」 | 本机 31.6 GB **够**；但大 shape 会撞 5 min |
| L54 | 「请确保性能数据保存在**不含软链接的当前用户目录**下，否则可能引起安全问题」 | 输出目录别放 `/mnt/d`（软链/DrvFS 语义） |
| L58 | 「msOpProf 工具的使用依赖 CANN 包中的 `msopprof` 可执行文件…该文件为 **CANN 包自带，无需单独安装**」 | ⇒ **msopprof 单独装没用，必须装 CANN** |
| L61 | 「使用 msopprof simulator 之前，**用户需保证 app 功能正常**」 | ⇒ 我们**必须先有一个能跑通的 `test_aclnn_radius`**（§3.3 的成本项） |
| L62 | 「**不支持在同一个 Device 侧同时拉起多个性能采集任务**」 | 一次只能跑一个变体；不能并行扫 |
| L63 | 「资料中的 msopprof simulator 的仿真结果**仅供参考**，算子真实的运行情况以用户的实际仿真数据为准」 | 官方自己降级了它的权威性 |
| L67 | Atlas A2/A3 默认加载 `${INSTALL_DIR}/tools/simulator/<soc-version>/lib`；未指定 `--soc-version` 时可用 `LD_LIBRARY_PATH` 指定 | 我们要的目录是 `tools/simulator/Ascend910B3/lib` |
| L531 | 「算子程序编译时需要包含 **`-g`**，否则 msOpProf 不会展示热点图，也不调用 llvm-symbolizer 组件实现代码-PC 映射」 | ⇒ 编译必须带 `-g`，否则热点图整块消失 |
| L532 | 「**MC2 算子和 LCCL 算子均不支持**生成算子代码热点图」 | 我们是普通 Vector 算子，不受影响 |
| L547 | 「通用寄存器的最大数量为 **32**，当寄存器的使用数量达到 32 时，**仿真过程需等到使用中的寄存器释放后才能运行**」 | ⇒ 仿真器里有一个**寄存器压力模型**；H1 里"等寄存器"和"等 GM"都会表现为空转，**必须靠 pipe 列区分** |
| L548 | 「不支持使用 `TRACE_START`/`TRACE_STOP` 接口查看部分算子的寄存器使用情况」 | 若用 TRACE 圈定范围，GPR 列会缺 |
| L549 | 「查看与 GM 有关的数据搬运量（Process Bytes）时，**不涉及 GM 单元的情况都显示为 NA**」 | 纯 UB 段的搬运量拿不到 |

内存通路吞吐率波形图（另一节）：只覆盖 **6 条通路** `GM_TO_L1 / GM_TO_TOTAL / GM_TO_UB / L1_TO_GM / TOTAL_TO_GM / UB_TO_GM`，**仅适用于 A2/A3**，**默认关闭**，`--core-id` 对它无效。⇒ 想看 GM 带宽要用它，但它不覆盖 L1↔L0。

### 2.7 上板模式（msopprof，非 simulator）—— 和仿真器的能力差

| 能力 | 仿真器 | 上板 `msopprof` | 备注 |
|---|---|---|---|
| 逐指令 cycle | ✅（模型） | ✅（**真机**，需 `--aic-metrics=InstrTimeline`/`TimelineDetail`） | ⚠️ 官方限制「每个 pipe 指令**最多 1024 个 PC**」 |
| PipeBarrier 等待 | ✅ 流水图 SET_FLAG/WAIT_FLAG | ✅ `--aic-metrics=ResourceConflictRatio`（A2/A3 显示 SET_FLAG/WAIT_FLAG） | |
| UB Bank 冲突 | ✅ 热点图列 | ✅ `MemoryUB` | |
| Roofline | ❌ | ✅ `--aic-metrics=Roofline` | |
| `-O0` | 未说不支持 | **官方明写不支持** | 「当前 msOpProf 不支持 `-O0` 编译选项」 |
| 需要 NPU | ❌ | ✅ | 这是唯一硬差别 |

---

## 3. 我们这台机器能不能装出来

### 3.1 先钉死一件事：CANN 没有 Windows 原生版

| 证据 | 内容 | 等级 |
|---|---|---|
| ① 冠军仓的选择 | 一个**专门为这件事搭环境**的团队，写「已验收环境为 **Ubuntu 22.04 / WSL2**」——没有走 Windows 原生 | 强（人证） |
| ② CANN 的产物形态 | 所有 CANN 安装物都是 `*.run` + `set_env.sh` + `*.so` + `<arch>-linux` 目录（我们 env1 日志里实际是 `aarch64-linux`/`arm64-linux`），`LD_LIBRARY_PATH` 是唯一选库手段 ⇒ Linux 用户态 ABI | 强（物证） |
| ③ 下载站 | `https://www.hiascend.com/cann/download` 抓下来是 **SPA 空壳**（正文只有页脚），OS 支持清单**没抓到静态页** | 无 |
| ④ 我们 OBS 直链探测 | `Ascend-cann-toolkit_{8,9}.0.0_linux-{x86_64,aarch64}.run` 全部 **404** ⇒ 没有登录 cookie 拿不到真实包名/体积 | 无 |

⇒ **结论**：本机想跑，**只有一条路 = WSL2（或 docker）里装 Linux 版 CANN**。
⇒ `[UNVERIFIED-推断]`「CANN 无 Windows 原生版」这一条**没有官方静态页逐字背书**，是从①②推的。
⇒ **反证条件**：若能在 `hiascend.com/cann/download` 的 OS 下拉框里看到 Windows，则本节作废；**代价 5 分钟，值得在动手前先看一眼**。

### 3.2 存在性证据：我们自己早就摸到过这套东西（不是文献推断）

`build/env1/result_x/logs/env_dump.log`（**2026-11-18 23:12 实测**，一台**完全没有 NPU** 的 aarch64 CPU 机，`npu-smi: command not found`）：

| 探测命令 | 实测返回 |
|---|---|
| `command -v ... msopprof` | `/home/developer/Ascend/cann-9.0.0/bin/msopprof` ✅ |
| `msopprof --version` | `[ERROR] unexpected argument --version` / `[INFO] Use msprof op --help or msprof op simulator --help for more details` ⇒ **无 NPU 也能启动** |
| `ls $ASCEND_HOME_PATH/tools` | 含 `msopprof`、`msopgen`、`msobjdump`、`msdebug`、`mssanitizer`、`tikicpulib` … |
| `ls $ASCEND_HOME_PATH/tools/simulator` | 有 SoC 目录：`AS31XM1 / ascend035 / Ascend310 / Ascend310B1..B4 / Ascend310P1..P3 …`（`head` 截断，未看到 910B3） |
| `ls tools/simulator/*/lib/*.so` | `libesl_top_wrapper.so`、`libffts_model.so`、`libmodel_top_pv.so` … ✅ |
| `$ASCEND_HOME_PATH` | `/home/developer/Ascend/cann-9.0.0` |

另有一条二手但明确：`docs/real-machine/CANNLab-AUTOMATION.md` §7.2 记「`$ASCEND_HOME_PATH/tools/simulator/` 下有 **100+ SoC 目录（含 `Ascend910B3`、`dav_2201`）**，每个含 `conf/` + `lib/*.so`」，**但同一节自己标「流程没跑通」**。

⇒ **依据**：「无 NPU + CANN + `tools/simulator` + `msopprof`」这个组合，是**我们自己的机器实测到过的**。所以"没有 NPU 所以不行"这个直觉是**错的**——仿真器就不需要 NPU。
⇒ **反证条件**：`Ascend910B3` 这一档仿真库是否真的在包内，**两处证据都不完整**（env1 的 `head -20` 截断；CANNLab 那条没跑通）。**这是 §6 U3，必须在装上后 30 秒内验掉**。

### 3.3 装出来 ≠ 能跑：还差三样（这是最容易被低估的成本）

| 缺件 | 为什么必须 | 我们已有几分之几 | 剩余工作量 |
|---|---|---|---|
| ① **能编 910B3 的 `bisheng`/`ccec`** | 仿真器要的是**910B 的 `.o` 或可执行文件**（`./app` 或 `--config *.o`），所以必须先编过 | 0 —— 本机无 CANN | 含在 CANN toolkit 里，装完即得 |
| ② **一个功能正常的 `test_aclnn_radius`（host 驱动）** | 官方要求「使用 msopprof simulator 之前，用户需保证 app 功能正常」；仿真器跑的是**你的 app**，不是算子 | 60%：`2_roxy/qianyucloud/{setup.py,step2_install.sh}` 能生成 `driver2`（链 `libcust_opapi`）；`refs/ascendc-example-celu/.../test_aclnn_celu.cpp` 是模板；aclnn 真签名已 dump 在 `build/env1/result_x/outputs/v218-wrapscan.aclnn_radius.h` | **半天**：把 `driver2` 改成仿真可跑的形态 + 写 `test_aclnn_radius.cpp` |
| ③ **`-g` + `Ascend910B3` 仿真库目录** | 无 `-g` ⇒ 热点图整块消失（官方 L531）；无 B3 目录 ⇒ 只能跑别的 SoC | 0 | 编译开关一行 + 装完 `ls` 一次 |

⇒ **重要**：官方 L58 说「msopprof 为 CANN 包自带，无需单独安装」⇒ **不存在"轻量装一个 msopprof"这条路**。想省体积就得吃下整个 toolkit。

### 3.4 体积、下载源、许可

| 项 | 值 | 等级 |
|---|---|---|
| 下载源 | `https://www.hiascend.com/cann/download`（需登录昇腾社区账号，安装形态 = 在线脚本或离线 `.run`） | 高（install guide 逐字给的这个 URL） |
| 需要装什么 | 「安装昇腾NPU驱动和CANN软件（**包含 Toolkit 和 ops 包**）」（`msopprof_install_guide.md` 逐字） | 高 |
| 驱动要不要 | **仿真器不要**（冠军仓：「不安装或分发 NPU 驱动」；env1 那台 `npu-smi: command not found` 也装成了 CANN） | 高 |
| 体积 | **没拿到**。OBS 直链 404、下载页是 SPA ⇒ 无实测数字 | **无证据** |
| 体积上界（推断） | 千域云那台 **`/` 50 GB overlay** 装着完整 CANN 9.0.0 + gcc + cmake + python；env1 那台同规格 ⇒ **CANN 部分 ≲ 30 GB，量级 10 GB 左右** | 推断，`[UNVERIFIED]` |
| 许可 | CANN 社区版免费，但**需登录 + 接受许可**；冠军仓明写「安装 CANN 前应自行阅读并接受其许可；**不要把 CANN 安装器和二进制加入 Git**」 | 高 |

### 3.5 本机装的话，具体的坑（按代价排序）

| # | 坑 | 依据 | 处置 |
|---|---|---|---|
| 1 | **WSL 没装**，装 WSL2 要**管理员 + 重启** | 本机 `wsl --status` ⇒ 提示 `wsl.exe --install` | 必须用户亲自操作（需管理员/重启） |
| 2 | **C 盘只剩 25.7 GB** | 本机实测 | `wsl --install -d Ubuntu-22.04 --location D:\wsl`，发行版落 D 盘（79.6 GB） |
| 3 | **放在 `/mnt/d` 会被 profiler 拒绝** | 冠军仓原文：「Windows 盘符的默认 WSL 挂载权限可能被官方 profiler 拒绝」 | CANN 装到 WSL 的 **ext4 根**（`~/Ascend`），**不要**放 `/mnt/d`；输出目录同理 |
| 4 | `msopprof --version` 不存在 | env1 实测 + CANNLab 坑 8 | 入口是 `msprof op simulator --help`；别照抄网上的 `--version` |
| 5 | 仿真器要 `< 5 min`、`≥20 GB` 内存 | 官方 L53 | 本机 31.6 GB 够；用**最小 shape** 规避时间 |
| 6 | 同一 Device 不能并行采集 | 官方 L62 | 串行脚本；不能开两个 |
| 7 | 没有 `-g` 就没热点图 | 官方 L531 | 编译加 `-g`；但上板模式不支持 `-O0`，仿真侧未说不支持 |
| 8 | `blockDim` 不能超过物理核数 | 官方（`--core-id` 那条的邻近约束） | 我们 host `blockDim=20` ≤ A2 的 40 AIV，OK |

### 3.6 最小端到端回路（装好之后实际要敲的东西）

```bash
# 0) 在 WSL2 Ubuntu 22.04 里（目录在 ext4，不在 /mnt/d）
source ~/Ascend/ascend-toolkit/set_env.sh
export ASCEND_HOME_PATH=$(ls -d ~/Ascend/cann-9.0.0)

# 1) 验仿真器在不在（30 秒，决定整条路是否成立）★★★ 最重要的一步
ls $ASCEND_HOME_PATH/tools/simulator/ | grep -i 910b3
ls $ASCEND_HOME_PATH/tools/simulator/Ascend910B3/lib/*.so | head

# 2) 编我们的算子包（ASC cmake 工程，包内已带 find_package(ASC)+npu_op_package）
cmake -S ~/rb/src/v218-wrapscan -B ~/rb/build -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-g"
cmake --build ~/rb/build --target binary package -j

# 3) 装 run 包 + 编一个 test_aclnn_radius（形态照 refs/ascendc-example-celu/.../test_aclnn_celu.cpp）
#    并用【最小 shape】跑通（m=20, n=256, k=8, D=2, fp32），不要用 c4 的 355.8us 大 shape
./test_aclnn_radius 20 256 8 2 0.126     # 只要 rc=0、输出对

# 4) 采集（单核、最小 shape）
msopprof simulator --soc-version=Ascend910B3 --output=~/rb/out ./test_aclnn_radius 20 256 8 2 0.126

# 5) 数指令（这一步就是 H2/H3 的答案）
O=$(ls -d ~/rb/out/OPPROF_*/simulator | tail -1)
wc -l $O/core0.veccore0/core0.veccore0_instr_exe.csv           # 物理指令行数
awk -F, 'NR>1{print $3}' $O/core0.veccore0/core0.veccore0_instr_exe.csv | sort | uniq -c   # 按 PIPE 计数
grep -c -i 'wait_flag\|set_flag' $O/core0.veccore0/core0.veccore0_instr_exe.csv            # barrier 对数
head $O/core0.veccore0/core0.veccore0_code_exe.csv             # 每源码行 call_count/cycles
```

⇒ **依据**：命令骨架来自官方文档（`msopprof simulator --soc-version=… --output=… ./app`、`${INSTALL_DIR}/tools/simulator/<soc>/lib`、产物目录结构）+ 我们包的 `CMakeLists.txt` 已有 `npu_op_package`。
⇒ **反证条件**：第 1 步 `ls` 若没有 `Ascend910B3`，**整条路当场结束**（只能退到 `Ascend910B4/B2` 的库，芯片不同则 `instr` 条数可能不同——**但我们只需要"展开倍数"这个比值，跨 B3/B4 的 ISA 条数大概率一致**，这算半个退路）。另外第 3 步是**真正的时间黑洞**：`test_aclnn_*` 在仿真 ACL 下跑通，官方没给样例，**没有 3~6 小时的把握**。

---

## 4. 它能买到什么、买不到什么

### 4.1 买不到（先说不买到的，这决定判决）

| # | 买不到什么 | 依据（逐字/实测） | 后果 |
|---|---|---|---|
| B1 | **绝对 µs，不能和判题机对齐** | 冠军仓：「**CPU 仿真指标不换算成 NPU 耗时或官方分数**」；官方 L63：「仿真结果**仅供参考**」 | 我们的 µs 台账**一格都进不去** |
| B2 | **跨机可比性**（即使是真机之间） | 我们自己的实测：千域云 910B2 与 HiDevLab 同芯片同 fixture 差 **1.3~1.4×**（629 µs vs 900~1200 µs）；QIANYU.md 明写「跨机器的绝对时间不许直接比，只许比同机器内的 A/B」 | 仿真器是 910B**4** 模型，我们是 910B**3** ⇒ 绝对数**永远**不可比 |
| B3 | **运行时崩溃**（32 B 写粒度 / `507035`） | `build/env1/REPORT.md`：「仿真不建模」；CANNLab §7.2：「仿真不建模运行时崩溃 ⇒ 32 B / 507035 仍只有真卡能验」 | 仿真"绿"**不是**真机安全 |
| B4 | **真实 GM/L2 延迟** | 仿真器里内存是**模型**（`libmodel_top_pv.so` / `libesl_top_wrapper.so` 这类 ESL 模型）；官方没有任何 "stall/等待 cycle" 列 | **H1 的"是不是真延迟"判不死** |
| B5 | **并行扫描** | 官方 L62「不支持同一个 Device 同时拉起多个采集任务」；冠军仓「性能采集始终只有 1 槽」 | 20 个变体要串行排队 |
| B6 | **per-op 的 µs 分解（想要的那种）** | `code_exe.csv` 的 `running_time(us)` 是"该行指令的**有效执行时间**"，是**模型时间**，不是"从 GM 读一次要多久" | c4 那 355.8 µs **拆不出**能和判题机读数相加的分项 |

### 4.2 买得到（按对我们问题的价值排序）

| # | 买得到什么 | 交付物 | 对哪个假设致命 |
|---|---|---|---|
| A1 | **每个源码行 → 几条物理指令** | `instr_exe.csv`（行数）+ `code_exe.csv`（`call_count`）+ 热点图（PC↔行号） | **H2（最强，一次性定案）** |
| A2 | **几个 barrier、每个 barrier 多少 cycle** | `instr_exe.csv` 里 `SET_FLAG/WAIT_FLAG` 行 + `cycles`；流水图同步连线 | **H3（一次性定案）** |
| A3 | **每个 PIPE 的空转比例** | `trace.json`（我们自己写 30 行解析器算各 pipe 的 busy/idle） | **H1 的定性版**（"到底有没有大量空转"） |
| A4 | **每行代码的 cycle 排名** | `code_exe.csv` 的 `cycles` 排序 | 找热点（我们已靠"关掉一段看 Δµs"手工做过） |
| A5 | **UB Bank 冲突 / vec 利用率 / 寄存器压力** | 热点图三列（A2 全支持） | 我们**从来没有过**这三个数 |
| A6 | **scalar 头开销（cache_time + ccu_time）** | `--aic-metrics=overhead` | 我们 c1/c7/c8 那 1.6~1.8× 的"发射贵"可量化 |

### 4.3 边际价值 vs「一发炮拿到 8 格总时间」

| 维度 | 发炮（判题机） | 本机仿真器 | 千域云 910B2 上板 `msopprof` |
|---|---|---|---|
| 数字性质 | **真机 µs** | 模型 cycle | **真机 cycle** |
| 粒度 | 8 格总时间 | 逐指令 / 逐源码行 | 逐指令（`TimelineDetail`，A2 支持）+ PipeUtilization |
| 一次耗时 | 60 s 冷却 + 排队 | 秒~分钟（最小 shape） | 开机 ~3 min + 采集 |
| 一次成本 | ¥0（额度 50/天） | ¥0（一次性装机 ~1 天） | **¥3.58/h** |
| 能不能进台账 | **能** | **不能** | 不能（跨机不可比），但**同机 A/B 可比** |
| 能判 H2 | 不能（只能靠"删 op 后 µs 降不降"间接推） | **能** | **能** |
| 能判 H3 | 不能 | **能** | **能** |
| 能判 H1 | 只能靠改代码后 µs 变不变 | 半票 | **能**（`ResourceConflictRatio` + 真 MTE2 时序） |
| 要不要 NPU | 要（平台的） | 不要 | 要（租的） |
| 装环境成本 | 0 | **1 天** | **0（已装好）** |

⇒ **依据**：第 3 列来自 `2_roxy/qianyucloud/QIANYU.md`（CANN 9.0.0 已装、`driver2` 已能跑、¥3.58/h、数据不持久）+ `docs/real-machine/CANNLab-AUTOMATION.md`（`msopprof` 在 CPU 环境里也在）。
⇒ **结论**：**"同样的结论，千域云 10 分钟 ¥0.6 能拿到；本机要 1 天 + 10 GB。"** 本机仿真器的**唯一独占优势**是：离线、不烧钱、跑多少遍都不额外付费、不依赖云端在线。

---

## 5. 判决 + 最小第一步

### 5.1 判决

**判决 = B（只在更弱的形态下值得），并且"弱"得比问的人预期的更弱。**

| 选项 | 内容 | 判决 | 理由（逐条对账） |
|---|---|---|---|
| **A** 值得干 | 装 CANN 仿真器，替代发炮做 A/B | **不成立** | "替代 A/B"这一半是**假**的：B1/B2/B6 ⇒ 它给的数**永远**进不了 µs 台账，A/B 裁决权只在真机。**依据**：冠军仓自己都不这么用（它把仿真当"门槛"、把官测当"裁决"） |
| **B** 只在更弱形态下值得 | 只用它做**一次性的结构判定**（H2/H3）+ 热点排序 + Bank 冲突/vec 利用率 | **成立，但不是现在** | 它能**一次性定案 H2/H3**（A1/A2），这两个问题我们**现在只能靠删代码发炮间接猜**；但同样的事在千域云 ¥0.6 / 10 分钟可做，**不需要在这台机器上装任何东西** |
| **C** 不值得 | 完全不值得 | **部分成立** | 若问题只是"判 H1/H2/H3 一次"，C 就是正确答案：**为了一个一次性问题装一天环境是负收益** |
| **D** 第三条路（我们之前没摆上桌的） | ①**千域云上板 `msopprof`**（真数据，已装好，¥3.58/h）②**纯反汇编数指令**（`msobjdump`，H2 的最便宜解法，¥0.2）③CANNLab 免费官方云（额度已被回收，CDP 通道脆弱） | **① ② 应为第一步** | 见 5.2 |

**为什么 D① 严格优于本机仿真器**：上板 `msopprof --aic-metrics=TimelineDetail` 在 **Atlas A2 支持逐指令流水图**（§2.7），拿的是**真 cycle**，而且**不需要写 `test_aclnn_radius`**——我们已经有一个跑通的 `driver2`。同样一份工作，本机版本要额外付：WSL2 + 10 GB + 驱动改造 + 官方不给样例的 `test_aclnn` 调试。

**为什么 D② 是最便宜的一击**：H2 问的是"500 条源码 op 是不是展开成 3~4 条物理指令"，这是**编译产物属性**。`instr_exe.csv` 的 `instr/addr` 就是从 `.o` 里解出来的 ⇒ 直接在千域云上编出 `.o`，用 `msobjdump`（env1 日志确认它在 `tools/` 下）反汇编数 `VADD/VMUL/VSEL...` 条数即可。**10 分钟、不到 ¥1、零安装、不需要仿真器、不需要 msopprof。**

### 5.2 最小第一步（3 条命令，先做 D②，因为最便宜）

```bash
# 在千域云 910B2 上（参数化的 np.py 通道见 2_roxy/qianyucloud/QIANYU.md §1）
source /usr/local/Ascend/ascend-toolkit/set_env.sh

# ① 找 .o（ASC 工程编出来一定有，npu_op_kernel_library 的产物）
find /root/rb/inst/<包名>/proj/build_out -name '*.o' | head

# ② 反汇编，数物理指令（这一步直接回答 H2）
msobjdump -d <那个.o> | grep -cE '^\s+[0-9a-f]+:'          # 物理指令总条数
msobjdump -d <那个.o> | awk '{print $2}' | sort | uniq -c | sort -rn | head -20   # 按助记符直方图

# ③ 对照：我们源码里那段"build candidates"分支数出来的 op 数（≈388）
#    物理指令数 / 388 = 展开倍数。≈1 ⇒ H2 死；3~4 ⇒ H2 成立、直接换算法族。
```

⇒ **依据**：`msobjdump` 存在于 CANN `tools/`（env1 `env_dump.log` 第 4 节实测列出 `msobjdump` 与 `msobjdump-0.1.0-py3-none-any.whl`）；`.o` 是 ASC cmake 的产物（官方 install guide：「算子编译时会自动生成 `*.o` 文件」）。
⇒ **反证条件**：① 若 `msobjdump` 不支持 `-d` 或不解 dav-c220 ISA，则改用 `msopprof simulator --config xxx.o`（官方支持 `--config *.o`），照样产出 `instr_exe.csv`——**多花 1 小时，结论一样**；② 若我们包里那个分支被编译器大量内联/展开，助记符直方图会"平"，此时改用 `code_exe.csv` 的**逐行 `call_count`** 做同一次判定。

### 5.3 什么情况下本机装机才真正值得（把 A 的边界写死）

只有同时满足下面**三条**，本机装 CANN 才是正收益：

1. 我们要在**多个变体上反复**做结构分析（≥10 次），且每次都要用不同 shape；
2. 千域云的 ¥3.58/h 累计会超过"1 天装机 + 10 GB 磁盘"的机会成本（≈ 8 小时机时 = ¥29）；
3. 我们**已经**有一个能跑的 `test_aclnn_radius`（否则第 3 项成本无法避免）。

⇒ **现在一条都不满足**（H2/H3 是一次性问题、`test_aclnn_radius` 还没写）。
⇒ **反证条件**：若 D②/D① 跑完发现"展开倍数随 shape/tiling key 变化"（即 H2 不是常量），那第 1 条立刻满足，**本机装机就该重新上桌**。

---

## 6. 未核实清单（每条都带反证条件）

| # | `[UNVERIFIED]` 条目 | 为什么没核 | 一条命令/动作就能核 |
|---|---|---|---|
| U1 | CANN **没有** Windows 原生版 | 下载页是 SPA 空壳；OBS 直链 404（需登录） | 打开 `hiascend.com/cann/download`，OS 下拉框里找 Windows |
| U2 | CANN toolkit + ops 的**体积** | 同上 | 下载页上的文件大小 / 装完 `du -sh ~/Ascend` |
| U3 | `tools/simulator/Ascend910B3/` **是否真的存在** | env1 的 `ls` 被 `head -20` 截断（只看到 310 系）；CANNLab 那条标"没跑通" | `ls $ASCEND_HOME_PATH/tools/simulator \| grep -i 910b3` |
| U4 | `msobjdump` 支不支持 `-d` / 认不认 dav-c220 | 只确认二进制存在 | 千域云上 `msobjdump --help` |
| U5 | 我们的包编出来**有没有** `.o` 落在 `build_out` | 没在千域云上摸过路径 | `find /root/rb/inst -name '*.o'` |
| U6 | 仿真器跑我们的 kernel **时间**（最小 shape 秒级？分钟级？） | 无 NPU/无 CANN 本机跑不了 | 装上之后 `time msopprof simulator …` |
| U7 | 仿真模式下 ASC 工程能不能用 `--simulator`/等价开关编 | 官方只在 catlass 模板库那条写了 `--simulator`，我们 ASC 工程未提 | 装完查 `npu_op_kernel_library` 的 cmake 变量 / 查 `ccec` 的 `--help` |
| U8 | `instr_exe.csv` 的 `instr` 里 flag 指令的**确切拼写**（`SET_FLAG`/`WAIT_FLAG`/`PIPE_BARRIER`?） | 只知流水图里这么显示，不知 CSV 里怎么写 | 采一次，`grep -i flag` 看真名 |

---

## 7. 一句话给上面

**能装、装了有用、但不是用来 A/B 的。** 它卖的是"第一次看见 355.8 µs 里面到底谁在等"（H2/H3 能一次性定案、H1 只有半票），**不是**"第二次读数"。而同样这三件事，**千域云 ¥0.6 / 10 分钟**就能做（先反汇编数指令，再上板 `msopprof --aic-metrics=TimelineDetail` 拿真 cycle），**不需要在这台 Windows 上装 10 GB 和一天**。本机装机的正收益条件写在 §5.3，现在一条都不满足。

---

## 附：本报告引用的文件与 URL

| 引用 | 位置 |
|---|---|
| 冠军/第三方仓原始文件 | `https://cdn.jsdelivr.net/gh/wuooo339/JustKernel@main/docs/judge-only.md`（2026-11-25 抓取，HTTP 200） |
| 仿真器用户指南（本地） | `refs/ascendc-ub/msopprof_simulator_user_guide.md`（594 行，L43/53/54/58/61-63/67/462/470/472-519/521-566） |
| 仿真器性能数据字段（远端） | `https://raw.gitcode.com/Ascend/msopprof/raw/master/docs/zh/user_guide/msopprof_simulator_performance_data.md`（HTTP 200） |
| insprof 安装指南（远端） | `https://raw.gitcode.com/Ascend/msopprof/raw/master/docs/zh/install_guide/msopprof_install_guide.md`（HTTP 200） |
| 上板模式指南（本地） | `refs/ascendc-ub/msopprof_user_guide.md`（841 行） |
| 我们自己的无 NPU 实测日志 | `build/env1/result_x/logs/env_dump.log`（2026-11-18 23:12，aarch64，`npu-smi` 不存在） |
| 已有真机 | `2_roxy/qianyucloud/QIANYU.md`（910B2 / 48 AIV / CANN 9.0.0 / ¥3.58/h / 数据不持久） |
| 已有 CPU 仿真环境结论 | `build/env1/REPORT.md`、`docs/real-machine/CANNLab-AUTOMATION.md` §7.1/§7.2 |
| 真机硬规则（32 B / 507035） | `AGENTS.md` §4 |
"""

p = Path(r"D:\cann_gcc_2026_mfg\build\sim-prof\REPORT.md")
p.parent.mkdir(parents=True, exist_ok=True)
with open(p, "w", encoding="utf-8", newline="\n") as f:
    f.write(T)

b = p.read_bytes()
s = b.decode("utf-8")
crlf = b.count(b"\r\n")
cr = b.count(b"\r")
ctrl = [c for c in s if ord(c) < 0x20 and c != "\n"]
print("bytes=", len(b))
print("lines=", s.count("\n"))
print("CRLF=", crlf, " CR=", cr, " ctrl(<0x20 except LF)=", len(ctrl))
if ctrl:
    print("BAD:", [hex(ord(c)) for c in ctrl[:10]])
