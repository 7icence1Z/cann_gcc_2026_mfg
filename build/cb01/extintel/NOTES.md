# extintel NOTES — 外部情报研究员（滚动笔记）

开始时间：2026-11-26T07:35+08:00
领地：外部世界（昇腾/Ascend C 上点云半径搜索类算子怎么做快；官方文档里我们还没用上的一切）

---

## 0. 待办 / 我的探针清单

- [ ] 读 AGENTS.md §0.2 §0.5 §4 §9（已由注入的全文覆盖大半，仍需确认细节）
- [ ] 读 FACTS.md §55–§60
- [ ] `dir refs` / `dir refs\others` 清点仓里已有什么
- [ ] **P0**：`wuooo339/JustKernel` 的 `judge-only.md` —— CANN 仿真器 + msopprof 本机性能采集可行性
- [ ] P1：Ascend C 向量原语全集（Gather/GatherMask/Scatter/Brcb/Sort/MrgSort/Transpose/...），特别是"每批一次 V→S"
- [ ] P2：GitHub/Gitee 上 Ascend C + 点云/KNN/radius search/距离矩阵/top-k
- [ ] P3：官方"算子性能优化实践 / SIMD 算子优化"整系列目录走完
- [ ] P4：910B / Atlas A2 微架构公开数据（向量核数、VLEN、UB/L2 带宽、指令吞吐）
- [ ] P5：竞赛公开题解/博客/提交记录分析

---

## 1. 时间线日志

### 2026-11-26 08:0x — ★★★★★ **`msopprof --config=<.o> + json` 这条路，把「必须写 aclnn 驱动」这个成本项整个删掉了**
一手：`refs/ascendc-ub/msopprof_user_guide.md` L83（`--config` 参数）+ 我 `web_fetch` 到的官方
<https://raw.githubusercontent.com/Ascend/msopprof/master/docs/zh/user_guide/extended_functions.md>（HTTP 200）的「json配置文件说明」。
- **`--config` 直接吃算子编译产物 `*.o`**，不需要 app、不需要 aclnn 驱动、不需要真机也能跑仿真：
  `"mode": "ca"` = 性能仿真；`"mode": "onboard"` = 上板。
- `magic` 三选一：`RT_DEV_BINARY_MAGIC_ELF_AICUBE`(Cube) / **`RT_DEV_BINARY_MAGIC_ELF_AIVEC`(Vector ← 我们)** / `RT_DEV_BINARY_MAGIC_ELF`(Mix，仅 A2/A3)
- 完美贴合我们的形态：`param_desc` 支持 `input/output/workspace/tiling`，**`workspace` 可以填 0**（`user_workspace_size`），`tiling` 给 `tiling_data_size` + `tiling_data_path` 指向我们自己 dump 的 tiling.bin。
- **⇒ 成本从「写 test_aclnn_radius + 造 fixture + 跑通 aclnn」降到「拿到一个 .o + 3 个 bin + 一个 json」**。而我们的包在千域云上本来就通过 `msopgen gen → build.sh` 编出 `.o`（官方 L83 第二项：「算子编译时会自动生成 *.o 文件」）。

### 2026-11-26 08:0x — ★★★★★ **最要紧的一条：真机（千域云 910B2）上 `msopprof` 上板模式就能给我们从来没有过的 4 个数**
一手：`refs/ascendc-ub/msopprof_user_guide.md` L241-266（产物 csv 清单）、L87（`--aic-metrics` 可选项）、L271。
- 上板模式下单卡单算子产物：`ArithmeticUtilization.csv` / **`L2Cache.csv`** / `Memory.csv` / `MemoryL0.csv` / **`MemoryUB.csv`** /
  **`PipeUtilization.csv`** / **`ResourceConflictRatio.csv`** / `OpBasicInfo.csv`（含 **block dim 与耗时**）/ `visualize_data.bin` / `trace.json`。
- 官方逐字：「`ResourceConflictRatio.csv`｜**UB上的bank group、bank conflict和资源冲突在所有指令中的占比**」、L271「msOpProf的热点函数功能**仅支持Atlas A2系列产品**」⇒ 我们是 A2，全中。
- **这 4 个数我们是零**：UB bank 冲突占比、L2 命中率、PipeUtilization（MTE2/VEC/SCALAR 各占多少）、MemoryUB 的 mte/vector/scalar 读带宽。
  它们正好是 `FACTS §59/§60` 那笔 **505~633 无模型残差** 的三个候选身份（D2 宽 lane 价 / 循环控制 / `nh` 握手）的**直接判别量**。
- `--aic-metrics=KernelScale` + kernel 侧 `MetricsProfStart/Stop` 还能**按代码段**圈定采集范围（官方 L87，A2/A3 支持）⇒ 可以把「建候选 / 精确复核 / 写回」三桶**逐个圈起来量**，不用再靠关掉一段看 Δµs。

### 2026-11-26 08:0x — 千域云这台台子现在**没有**在用 profiler（所以这是纯增量）
`2_roxy/qianyucloud/QIANYU.md` §7 逐字：「**能**：任何"两个变体谁快、快多少"的 A/B…**不能**：判题机的绝对时间…」
——全文 `msopprof` / `msprof` / `profiler` **一个字都没有**。⇒ 我们从 2026-11-24 起一直只在这台真机上量**端到端 µs**，
从没量过**段内分解**。这条线是空的。

### 2026-11-26 07:35 — 建目录，落盘第一个文件
- 创建 `build/cb01/extintel/NOTES.md`。
- 下一步：读 FACTS.md §55–§60、清点 refs/。

### 2026-11-26 07:5x — 读 FACTS §56–§60（c4 残差 505~633、计价律 max(73, 0.036·al)、Two ms 格共用无模型桶、§57.1 的 2028 是计价交点非容量）

### 2026-11-26 07:5x — **P0 线索去重：这条已经被本仓一个叫 `sim-prof` 的 agent 做透了**
- **`build/sim-prof/REPORT.md`（39 145 B / 406 行，2026-11-25）就是本题的答案**。它的判决：**B（有条件能，但买不到"第二次读数"）**。
- 原始出处逐字（我 2026-11-26 重新抓到，`raw.githubusercontent.com` HTTP 200，13 425 B，已落盘 `src_judge-only.md`）：
  > 「默认路径是 ConfusionMulGrad / judge-only：**无需 SSH 或物理 NPU，但真实独立仿真仍需 Linux/CANN Worker**。面板预演不需要这些环境。」
  > 「已验收环境为 **Ubuntu 22.04 / WSL2、CANN 9.0.0 和 Ascend910B4 仿真库**。不安装或分发 NPU 驱动。」
  > 「**性能采集始终只有 1 槽**：官方工具不支持在同一个 Device 同时拉起多个采集任务」
  > 「全部选定输入运行 **PVModel 功能仿真**并校验两个输出；全部通过后，按输入包固定选择每种归约轴类别中**元素数最少的一个代表点**，运行 **CAModel / `msopprof` 详细性能采集**」
  > 「**CPU 仿真指标不换算成 NPU 耗时或官方分数。**」
- **⇒ 用户的转述"用官方 CANN 仿真器 + msopprof 在本地做性能采集，不用真机也能 profiler"——属实，但漏掉 3 条决定性前提**：① Linux/Ubuntu 22.04 或 WSL2（**无 Windows 原生 CANN**）；② 要能编出 910B 的 `.o`/app（= 整个 CANN toolkit，非轻量）；③ **仿真的 cycle 是模型 cycle，不能进 µs 台账**（冠军仓自己第 5 句砍掉了效力）。
- 官方能力（`refs/ascendc-ub/msopprof_simulator_user_guide.md` 52 017 B，**仓里早就有**）：逐物理指令一行 `core*_instr_exe.csv`（`instr/addr/pipe/call_count/cycles/detail`）、逐源码行 `core*_code_exe.csv`、`trace.json` 流水图、同步等待显示为由 **SET_FLAG/WAIT_FLAG**。A2 列「耗时cycle / 执行次数 / UB Bank冲突 / vec计算单元利用率 / Process Bytes」**全支持**。
- **⚠️ 但 `sim-prof` 漏了一件最关键的事（我这一轮的增量）**：它假设跑仿真必须先有 `test_aclnn_radius`（ACLNN 驱动），估"3~6 小时"。**官方 msopprof 有「Kernel 直调场景」**（`msopprof_user_guide.md` 的 `#采集kernel直调方式ascend-c算子的性能数据`）——见下面 §新增。若成立，成本从"写 aclnn 驱动"降到"把我们已有的 kernel .cpp 用 ICPU_RUN_KF / kernel launch 跑起来"，**我们本地 hostsim 已经做过这件事**。

### 2026-11-26 07:5x — **★ 我们自己的机器上曾经就有这台仿真环境（一手日志，不是文献）**
`build/env1/result_x/logs/env_dump.log`（2026-11-18T15:12Z，`py3.11-a5-arm-20261106`，aarch64，**`npu-smi: command not found`**，16 核 / 30 GB）：
- `/home/developer/Ascend/cann-9.0.0/bin/msopprof` ✅（`--version` 不存在，提示 `Use msprof op --help or msprof op simulator --help`）
- `/home/developer/Ascend/cann-9.0.0/bin/{ccec,bisheng,msopgen}` ✅ ⇒ **能编 910B**（同日 `build.summary`：两包 `cmake_rc=0 build_rc=0`，并生成 `autogen/aclnn_radius.h`）
- `${ASCEND_HOME_PATH}/tools/simulator/` 存在（`head -10` 截断，只见 310 系列）；`libesl_top_wrapper.so` / `libmodel_top_pv.so` 在
- `tools/tikicpulib/lib/include/tikicpulib.h` ✅
- **`mk_env1` 那一轮唯一的失败是"NO custom_opp run package"**，不是编译失败 —— 但 `aclnn_radius.h` 生成成功。
- 另一处二手：`docs/real-machine/CANNLab-AUTOMATION.md` L342「`$ASCEND_HOME_PATH/tools/simulator/` 下有 **100+ SoC 目录（含 `Ascend910B3`、`dav_2201`）**，每个含 `conf/` + `lib/*.so`」+ L24「910B3 功能仿真（`msprof` simulator）⚠️ 目录/库已确认、**流程没跑通**」。
- **⇒ 判决从"要装 WSL2+10 GB CANN"降级为"曾经有一台现成的、无 NPU 的 aarch64 CANN 9.0.0 机器，且 910B3 仿真库目录存在"**。剩下的是"这台机器还在不在 / 还能不能申请"——这只有用户知道。见 `REPORT.md` §0。

### 2026-11-26 07:5x — 本仓已有材料的边界（避免重复劳动）
| 已有 | 覆盖了什么 | 我该往哪挖 |
|---|---|---|
| `build/sim-prof/REPORT.md` | 仿真器能力/成本/判决 | 增量：kernel 直调路径、910B3 库确认、我们的 env_dump 一手证据 |
| `build/doc-perf/CANN_PERF.md` 35 页 | `simd_operator_optimization` 34 页 | **未抓的 9 组**（见 p00_index 文末）+ `avoid_ub_bank_conflict` 4 页 + `soa_layout_efficiency` |
| `build/doc-api/CANN_API.md` | GatherMask/Gather/SyncAll/DataCopyPad/DataCopy/Arange | **原语全集清单**（Sort/MrgSort/Scatter/Brcb/Transpose/ReduceSum/mask 操作/Cast…） |
| `refs/ascendc-ub/msopprof_*` | 官方 profiler 手册（52 K + 71 K） | 读「Kernel直调」章节 |
| `refs/ascendc-ub/ub_README.md` / `bank_layout.png` | UB 布局 | 官方 `avoid_ub_bank_conflict` 正文（逐字） |

---

## 2. 第二轮（2026-11-26 07:4x–08:0x）—— 原语全集扫描 + lead 插单「解交错」

### 2026-11-26 07:4x — ★★★★★ **API 全集索引到手：396 条页面**（后面所有"有没有这个原语"的判断都靠它）
`https://asc.gitcode.com/api/README.html` 抓下来 147 701 B（溢出到 spill 文件），grep 出全部 `SIMD-API/...html` ⇒
落盘 `_api_vecpages.txt`（50 502 B / 396 条）。**以后不许再凭记忆说"官方没有 X 原语"，先 grep 这个文件。**
顺带确认一个负结果：**没有 `StridedRead`、没有独立的 `TransData` 页**（`data_layout_conversion` 只有 `Transpose` 与 `TransDataTo5HD` 两页）。

### 2026-11-26 07:4x — ★★★★★ **SIMT 在 A2 上不存在 —— 外部最强技术被硬件否掉**
`https://asc.gitcode.com/api/SIMT-API/atomic_operations/asc_atomic_cas.html` 产品支持表：
「Ascend 950PR&950DT：支持 / **Atlas A2：不支持**」。
⇒ 4 份社区同族提交的**头号手段（一查询一线程、零 V→S 握手）在我们 910B 级 A2 上结构性不可用**。
这条同时解释了"为什么别人那么快"：**他们在 950PR 上跑**，不是他们有个我们没用的原语。

### 2026-11-26 07:4x — ★★★★☆ 4 份社区 radius 设计文档已取回并挖完（`_rival_design/`）
4 份共 76 646 B。共同点：目标硬件 **Ascend 950PR**、验收 **0.6× A100**、任务「2026 年 8 月社区任务 radius」、仓 `cann/ops-gnn`。
技术清单 + 实测表已进 `SNIPPETS.md` §12。**⚠️ 数据集里只有 `docs/design.md`，没有 kernel 源码**（`xt_pull_rival_all.py` 逐文件确认）。
**不能抄的两条**：① SIMT（A2 不支持）；② "凑够 K 就 break"（违反扫描序 first-K 契约）。

### 2026-11-26 07:4x — ★★★★★ **lead 插单：解交错（`DEINTERLEAVE.md`）—— 关键发现在于"旧记录是错的"**
`DataCopyExtParams.blockLen` **单位是字节、下限 1**（910beta3 `07_0265` 逐字），
⇒ 我们记过的「blockLen 只能 ≥32 B」**是旧 `DataCopyParams` 的规则，张冠李戴了**。
但路径仍然死：A2 **不支持 `PaddingMode::Compact`** ⇒ Normal 模式**逐块补 32 B** ⇒ `blockLen=4` ⇒ 每平面 64 KB 稀疏。
**这条靠官方两个示例自己的算术验证过（160 vs 192 字节），不是猜的。**
推论（本单最有用的一条数）：`Gather` 每次迭代 8 DataBlock = **64 fp32** ⇒ 2048 元素 = 32 迭代 ⇒ `64×73 = 4672` ≈ 实测 4874
⇒ **1.19 cycle/元素 是"指令宽度"的结构价，换表形态/等差表达式永远动不了它。**

### 2026-11-26 07:4x — ★★★★☆ 解交错这一族的"三个替代"全部被封死（都带 URL）
`DeInterleave`(ISASI) **A2 不支持**；`PairReduceElem` **A2 不支持**（⇒"在交错域直接算 d²"没原语）；
`TransDataTo5HD`/增强 `Transpose` A2 支持 fp32 **但地址必须 32 B 对齐 + 语义是矩阵转置**（推导见 `DEINTERLEAVE.md` §1.6/§1.7）。
⇒ 统一成一句原则：**A2 是"32 字节粒度机器"，唯一能以 4 B 粒度寻址的原语就是 `Gather` 本族。**

### 2026-11-26 07:4x — ★★★★☆ `Gatherb` 的真实能力比想象窄
A2 只吃 `uint16_t`/`uint32_t`，且 `offset` 是 **DataBlock 偏移、必须 32 B 对齐** ⇒ 它只能"按 32 B 块重排"，不能抽 4 B 元素。

### 2026-11-26 07:4x — 记一条待办：`Nd2NzParams.srcDValue` 的单位
它是**唯一还没核的逃生口**（`DataCopyPad` 的 LM→LM 形态用它）。`srcDValue` 若按元素计、`dValue` 可 1，则理论上能做元素级步长读取。
但产出是 NZ 分形、且 LM→LM 要经 GM+TSCM 往返 ⇒ 成本上大概率不划算。**留给下一轮，别当已知。**

---

## 3. 交付物索引（本目录）

| 文件 | 内容 |
|---|---|
| `NOTES.md` | 本文件，滚动时间线 |
| `REPORT.md` | 终稿：§0 头条判决（能不能本地采集）+ §1 三条最有价值 + §2 六专题 + §3 十条负结果 |
| `SNIPPETS.md` | 14 组逐字材料（带 URL + 版本 + 适用性 + 反证条件） |
| `DEINTERLEAVE.md` | lead 插单专项：解交错还有没有更快的官方手段（判决 + 置信度 + 三条动作） |
| `_api_vecpages.txt` | API 全集页面索引（396 条），查"官方有没有 X"用这个 |
| `_rival_design/*.md` | 4 份社区同族算子的设计文档原文 |
| `_justkernel_tree.txt` / `src_judge-only.md` | 冠军仓的树与 judge-only 原文（二手，可信度中高） |
| `xt_pull_rival_all.py` / `xt_pull_rival_design.py` | 只读提取脚本（扫 `refs/算子库_JSONL数据集`） |
