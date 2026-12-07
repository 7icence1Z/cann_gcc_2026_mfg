# Radius 算子情报挖掘报告

> 目标：找出别人在「04 点云计算：Radius」上真正做到过快 3~5 倍的实现或信息。
> 当前：c4 `415.5 µs` vs `tbest 78.9 µs`（5.3×）；c6 `180.8 / 30.9`（5.85×）；c5 `193.2 / 58.8`（3.3×）；c3 `64.6 / 30.6`（2.1×）。
> 已知前提（本次**再次独立确认**）：厂商 `mx_driving` 与本次找到的第三方实现，都是「逐查询串行」同族。
> 全部结论分级：`[官方文档]` / `[公开代码]` / `[他人自述]` / `[推断]` / `[未证]`。

---

## 0. 一句话结论

**没有任何公开的「另一族」Radius 实现可抄。** 全网（GitCode / GitHub / Gitee / 昇腾社区）能读到的三个 Radius 内核——厂商 `mx_driving`、第三方 `MfgOps-Cup`、以及我仓自己——**结构完全同族**（265 行 / 265 行，逐查询取 y + 点铺 lane + `CompareScalar` + `GatherMask` + 落盘）。
同时，赛题官方文字把算力压力**明确写成 `O(M·N)` 稠密距离计算**，而不是空间剪枝。
⇒ **3~5 倍的来源几乎不可能是「换算法族做剪枝」，而是「把每个 (查询, 点) 的单价压下去 + 去掉每查询一次 V→S」**（Q1 详述）。

---

## Q1（最高价值）批量半径检索在 NPU 上快一个量级的做法

### 1.1 官方题面自己给的算法定位 —— 稠密 O(M·N)，不是剪枝

`[官方文档]` 赛题正文（免登录 API，逐字）：

> 「**算力压力主要在 O(M·N) 距离计算**（D=3 时每对 9 次乘加），N, M ≤ 1e6 需**分块复用 x/y 的片上驻留与向量化距离计算**；first-K 截断**允许早退**；定槽位输出（每查询专属槽位区间）**可按查询直接并行写，无需原子写或两段式**；batch 边界要避免跨 batch 配对。」

出处：<https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84>（HTTP 200，字段 `desc`）

⇒ 三条可直接落地的官方指向：① 主成本是稠密对距离，题面**没有**暗示空间索引；② 分块复用 x/y 的片上驻留；③ 输出按查询独占槽位，**不需要**原子写/两段式。

### 1.2 同一 API 暴露的三个此前未知的判题事实

`[官方文档]` 同一 URL，字段逐字：

| 字段 | 值 | 含义 |
|---|---|---|
| `iterations` | `5` | **每个测点评测 5 轮**（不是 1 轮） |
| `use_baseline` | `false` | 没有官方 baseline 时间，分数纯相对 `tbest` |
| `ranking_submission_mode` | `"best"` | **按历史最好成绩排名，不是 latest** |
| `ranking_testcase_count` | `8` | 计分测点 8 个 |
| `total_testcase_count` | `15` | 总测点 15 个（8 计分 + 7 其它） |
| `testcases[].baseline` | 全 `null` | 每点无 baseline |
| `judge_baseline_verified` | `true` | — |

⇒ `ranking_submission_mode = "best"` 是一条**战术事实**：发炮读数差**不会**覆盖个人最好成绩。本仓 AGENTS.md 里"跑步机/每发都覆盖"的担心，至少在**个人成绩**这一侧不成立（只影响他人的 `tbest`）。

### 1.3 稠密扫描的算术账：tbest 并不需要「少算点」

`[推断]`（算术由我算，输入是已知的 n/m/tbest）：

- c4 对数 = `24025 × 7585 = 1.8223e8` 对。
- 我们 `415.5 µs` ⇒ `4.39e11 对/秒`。
- `tbest 78.9 µs` ⇒ `2.31e12 对/秒` = **我们的 5.26×**（与 5.3× 的总差距吻合 ⇒ 差距**全部**在这一项单价上，没有额外的"少算"成分）。
- 若按 40 个 AIV、≈1.8 GHz 折算：我们要 `≈6.1 对/cycle/核`，冠军要 `≈32 对/cycle/核`。
- D=2 每对约 5 次标量等价运算（2 减、2 乘、1 加）。`32 对/cycle/核` 在 64 lane 的向量单元上要求**每对 ≈2 条向量 op**，也就是**每 64 个查询/点共享一条指令、且每查询零标量尾**。

⇒ 结论：**tbest 落在"稠密全扫 + 流水线打满"的量级里，不需要任何剪枝就能解释。** 反过来说，若冠军真做了空间剪枝（跳过大量点对），他的有效对速率会远高于"稠密地板"，而 `5.26×` 这个倍数恰好只够填平单价差。
⇒ **行动含义：不要再为"找一种能跳过点对的算法"花额度；3~5 倍在"每查询零标量尾 + 掩码/计数不落到标量域"这一侧。** 这与本仓 `q-vs`（每查询一次 V→S）立项方向一致，但本次给出了**外部量化支点**：差距 100% 可归因于对单价，而非对数量。

`[未证]` 我无法证明冠军**一定**没剪枝；上述是"无需剪枝即可解释"的排除性论证，不是反证。要证伪：找一份冠军实现，或测出判题机上纯稠密扫的下界。

### 1.4 官方给出的两条"每对单价"杠杆（带数字）

**① 全局掩码复用** —— `[官方文档]` 逐字：

> 「理论分析：SetMaskCount、SetMask、ResetMask、SetMaskNorm 四个接口，**每个接口调用耗时 1 cycle**，连续调用 180 次 Adds 计算接口，共节省 **4×180 = 720 cycles**。」
> 「依次调用计算接口时若每次 `isSetMask=true`，将被迫重复执行一整套掩码初始化流程……这一系列操作在硬件层面需要耗费大量 cycle。」
> 适用型号：**Atlas A3 系列 / Atlas A2 系列**（910B 属 A2）。

出处：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html>

⇒ 我们是"每查询 × 每 slab × 8 条向量 op"都走内部掩码设置。c4：7585 查询 × ≈10 slab × 8 op ≈ **60.7 万次**掩码配置 × 4 cycle ≈ **243 万 cycle**，÷40 核 ≈ 6.1 万 cycle ≈ **34 µs @1.8GHz**。量级上够得着 c4 差距的一部分，且这是一条**官方点名、我们尚未用**的开关。

**② Counter 模式（去掉主块/尾块掩码重算）** —— `[官方文档]` 逐字：

> 「Counter 模式下，用户不需要计算迭代次数以及判断是否存在尾块……只需要设置 mask 为 {0, 总元素个数}，然后调用相应的 API……减少了指令数量和 **Scalar 计算量**，同时更加高效地利用了指令单次执行的并发能力，进而提升性能。」
> 反例：15000 个 half ⇒ Normal 模式要"主块 117 次迭代 + 尾块 24 个元素"，每次都要重设 mask。

出处：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html>

⇒ 我们的"每查询长度不同"正是 Normal 模式最吃亏的形态（每查询都要算 repeatTimes + 尾块）。

### 1.5 空间划分在 NPU 上的代价 —— 官方无成文材料

`[未证]` 在 `asc.gitcode.com` 全站 SIMD 优化目录（Tiling / 头尾开销 / 流水编排 / 内存访问 / 矢量计算 / 矩阵计算 共 6 大类 30+ 页）中，**没有任何一页**讨论"排序 + 前缀和 + 按桶重排"这类 scatter/gather 空间换时间结构，也没有 `Sort32`/`MrgSort` 的吞吐数据。
目录页（可自行复核，逐条子页链接都在）：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/simd_operator_optimization.html>
⇒ 这条方向**官方无背书、也无反证**，属于本仓自己探过的领域（本仓实测 cells 臂 vs grid 臂 = 2.05×/2.90×，见 AGENTS.md §0.0），**外部情报无法为它加码或减码**。

### 1.6 第三方实现的写回优化：一条 6.6× 的自述（需谨慎）

`[他人自述]` `MfgOps-Cup` 作者逐字：

> 「设备 7 同输入的 FP16 `msprof op` 单次对照中，实验目录 `validation/wide` 将**大 K 的标量 int64 写回换为向量 Gather 打包**，密集大 K 用例由 **146.85 降到 22.30 µs**，三个专项对照均通过。」

出处：<https://gitcode.com/chenpengjhony/MfgOps-Cup/blob/main/Radius/README.md>（第 91 行）

⚠️ 交叉警告：本仓判题机插桩测得"逐命中 2 次标量存"只值 **39.3 cycle/查询 = c4 的 2.9%**（FACTS.md §23④）。两者不矛盾但**不可直接移植**：他测的是**本地 msprof 单次 + 密集大 K**（本仓 §4(d-2) 已警告 `dense64` 类 fixture 名实不符、密度是判题口径第一变量），而判题是稀疏 10~20% 命中。⇒ 这条只证明"标量 int64 写回在**稠密**下可以是主成本"，**不证明**在我们四格上值 6.6×。

---

## Q2 gitcode.com 上本比赛的公开仓库

### 2.1 唯一找到的参赛者仓库（含完整 Radius 源码）

**<https://gitcode.com/chenpengjhony/MfgOps-Cup>** — 描述逐字：「昇腾AI行业创新大赛——**2026制造行业算子专场（预赛）**」，Apache-2.0，C++，10 提交，最后提交 `2026-12-01 16:54:55 +08:00`「更改编译脚本」。
（作者域名邮箱 `chenpengg@digitalchina.com` ⇒ 神州数码。）

`Radius/` 下**全部文件**（GitCode contents API 逐项枚举，HTTP 200）：

| 路径 | 字节 | 说明 |
|---|---|---|
| `Radius/README.md` | 6763 | **最有价值**：含 3 个 CannJudge 提交 sid + 逐点读数 + 优化自述 |
| `Radius/code/CMakeLists.txt` | — | |
| `Radius/code/README.md` | — | |
| `Radius/code/op_host/*.cpp` | — | host 侧 |
| `Radius/code/op_kernel/CMakeLists.txt` | — | |
| **`Radius/code/op_kernel/radius.cpp`** | **9810** | **265 行，完整内核** |
| `Radius/code/op_kernel/radius_tiling.h` | — | |
| `Radius/code/op_kernel/tiling_key_radius.h` | — | |
| `Radius/tests/ascendoptest_cases.py` | 4156 | 85 行，16 项 CPU 参考用例 |
| `BallQuery/`（同级目录） | — | 另一道相关题（球查询） |

### 2.2 该内核的结构（我逐行读过，266 行）

`[公开代码]` <https://gitcode.com/chenpengjhony/MfgOps-Cup/blob/main/Radius/code/op_kernel/radius.cpp>

- L8-9：`kTile = 512`、`kRepeat = 64`。
- L41-44：按 `groupsPerCore` / `extraGroups` 把查询行分给各核（**按查询切核**，与我们一致）。
- L54-64：`for (row = first; row < end; ++row)` —— **逐查询串行**主循环；`lo/hi` 用 `ptrX_` 标量 `GetValue` 取 batch 边界。
- L83-98：`InitSearch()` 建表：`CreateVecIndex` + `Muls` 造 AoS→SoA 的 gather 偏移（`D*sizeof(float)` 步长）。
- L95-97：`CreateVecIndex(ids_)` + `PipeBarrier<PIPE_V>` + `Muls(offsets_...)` ⇒ 与 `mx_driving` 的造表方式同型。
- L209-214：**逐命中标量 `SetValue` 写回**（作者自述后来在 `validation/wide` 换成向量打包）。
- L255：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` ⇒ 本仓 §4(a) 已判此接口在 Tiling 模板编程下**不生效**，他这行是死门。
- 整体：**逐查询取 y + 点铺 lane 向量扫 + 掩码 + 压实 + 整段落盘**，与 `mx_driving` 和我们**同族**，无新结构。

### 2.3 该仓库公开的判题读数（同族的天花板参考）

`[他人自述]` `Radius/README.md` L83-87 逐字：

| CannJudge 提交 | 结果 | 测试点 1 |
|---|---|---|
| `6b0d37d185ad43bbe01aff9b` | Wrong Answer，0/8 | 批内参考索引，`precision_ratio=0.9079167`，**21.56 µs** |
| `6b0d389e85ad43bbe01dd0d7` | Wrong Answer，0/8 | 全局参考索引，`precision_ratio=0.9360417`，**23.40 µs** |
| `6b0d399485ad43bbe0212ec1` | Time Limit Exceeded，0/8 | 本地 16/16，线上**第 44 轮**评测线程 CPU **7307.54 µs**，超 5000 µs 门槛 |

⇒ 三条可用的旁证：
1. **测试点 1 的量级是 21~23 µs**（WA 态）。`tbest(c1)=5.130` ⇒ 一个成熟的同族实现，在 c1 上仍离 tbest **4.2×**。这与"同族地板"判断一致。
2. **`批内索引`→`全局索引` 让 `precision_ratio` 从 0.9079 升到 0.9360** ⇒ 全局索引是对的（与本仓 v202 结论一致），但 0.936 ≠ 1.0 ⇒ 他还有别的语义错，不能当作可信基线抄。
3. **`iterations: 5` 的代价是实打实的**：他一次提交跑到"第 44 轮评测"、CPU 7307 µs ⇒ TLE。与我们 API 读到的 `iterations=5` 吻合。

### 2.4 没找到的（明确留空）

- GitCode **代码搜索**对 `max_num_neighbors` 返回 **0 条**（匿名不可用/未索引）：<https://gitcode.com/search?q=max_num_neighbors&type=code>
  试过：`max_num_neighbors`、`ignore_same_index`、`cannjudge`(17 repo)、`AscendC radius`(1 repo，无关)、`gcc_2026_mfg`(0)、`制造行业`(18 repo，仅命中上表 1 个)。
- 官方赛事组 `cann-competition` 共 **17 个仓库**，全部是报名/赛区 README 仓，**无任何一题的解答代码**：<https://gitcode.com/org/cann-competition/repos>
  唯一报名仓 <https://gitcode.com/cann-competition/2026CANNOperatorChallenge> 根目录只有 `README.md` + `assets/`（contents API 证实）。
- 未在 GitHub / Gitee 找到本赛题的任何 `op_kernel/radius.cpp`。

---

## Q3 参赛者复盘 / 博客 / 知乎 / CSDN / B站

**该方向无收获。**

试过的查询词（全部 0 条命中本题）：
`CANN 算子挑战赛 复盘 优化 知乎 Radius 点云`、`算子挑战赛 复盘 CSDN AscendC 半径搜索 优化`、`CANN 算子 比赛 第一名 复盘 5倍 优化 向量化`、`CANN 算子 比赛 radius`、`点云计算 算子 优化`、`AscendC 半径搜索`。

返回的全是泛化内容（百度百科"算子"、知乎"CANN 是什么"、《从 AI 到 算子》)或与本赛题无关的赛事页，**无一条提到 Radius / 制造行业算子专场 / 具体倍数**。

唯一的"复盘"类材料是**非公开博客**、只存在于 GitCode 仓库里的两份方法论文档（可读，非博客）：

1. `[他人自述]` **<https://gitcode.com/meipork/skill/blob/master/910B3算子极限优化_自主循环SOP.md>**（209 行）
   - 三段地板模型逐字：「一切耗时拆到」**「地板项（开核律 1.10μs+75ns×blk+冷栈）＋ 冷链项（冷往返次数×600ns）＋ 数据项（io 双向 ÷ 0.9-1.05TB/s 墙）」**。
   - 探针解码逐字：「`k=(t_probe − t_base)/X`（**X=99.02μs/UNIT** judge 口径），距整数 ≤0.03 判命中」。
   - 「两次提交冷却 **~135s**」「每日 **50** 次 0 点重置」。
   - ⚠️ 该文件**明文含一个 CANNJudge 账号口令**，本报告不复制、不外传；引用时请只引方法段落。
   - ⚠️ 这是 **910B3 + CANN 9.1** 的口径，与判题机（910B2/910B、CANN 9.0.0）**不可直接换算**；`75 ns/blk` 与我们判题机实测 `363 ns/blk` 差 4.8×，正说明不可移植。
2. **<https://gitcode.com/meipork/cann-learning-dataset>** —— 356 题元数据/首点/对照表（Q2 用途，见下）。

---

## Q4 AscendC 官方成文材料

### ① 查询维向量化 / 一条指令服务多条查询

**`[未证]` 官方没有这一页。** 我把 `SIMD算子性能优化` 六大类目（Tiling / 头尾开销 / 流水编排 / 内存访问 / 矢量计算 / 矩阵计算）的目录逐页看过，**没有任何一页**讨论"把 M 条查询铺进 lane 而不是把 N 个点铺进 lane"。
目录证据：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/simd_operator_optimization.html>
最接近的两页是 §1.4 的「全局掩码复用」与「Counter 模式」，它们优化的是**每条向量 op 的固定开销**，不改变"谁铺 lane"。

⇒ **该做法在官方文档中无出处，只能算工程推断。** 若要立项，必须自己在判题机上验。

### ② 排序 + 前缀和 + 按桶重排 在 NPU 上的代价

**`[未证]` 官方无任何成文材料。** 在同上目录的全部 30+ 子页中，`Sort32`、`MrgSort`、`GatherMask` 的**吞吐/cycle 数据一条都没有**；`排序`/`前缀和`/`桶`/`散射`/`gather-scatter` 亦无专页。
⇒ 本仓"试过一版但从未在判题机验证"的那个设计，**外部无法给出先验代价**，只能实机测。

### ③ `Gather` / `GatherMask` / `Sort32` / `MrgSort` 的真实吞吐

**`[未证]` 官方无公开吞吐数字。** API 参考页只有语义与约束，无 cycle 表（`asc.gitcode.com/api/README.html` 下逐接口页）。
唯一官方**给了 cycle 数**的是掩码四个接口（各 1 cycle，见 §1.4），以及下面这条头开销定性结论：

`[官方文档]` 逐字（**这是我们纯 Vector 算子白起 Cube 核的官方依据**）：

> 「以**纯Vector算子**为例，如果以**混合启动**的方式执行该算子，调度器会**同时启动Vector核和Cube核**。然而，此时**Cube核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销**。」
> 「通常，算子工程会通过算子使用的指令自动识别算子类型，但该功能**无法区分AIC和AIV的配比，默认按照AIC:AIV为1:2的配比下发任务**。此外，自动识别功能**可能失效**……所以**推荐用户手动设置**算子的核函数（Kernel）类型。」
> 「头开销会随着使用的核数增加而增加。」

出处：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>
（版本 master，commit `73cdc48afaeb`，构建于 2026/12/04 18:31:39；页面另给 `SetSimdNumBlocks` 作为设核数接口。）

### ④ 另两条可能与四格相关的官方页（本次未及逐字摘，仅登记）

- 「通过Unified Buffer融合实现连续vector计算」<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/ub_fusion_vector_compute.html>
- 「选择低延迟指令，优化归约操作性能」<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/low_latency_instruction.html>
- 「VF性能优化（含**指令双发**）」<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vf_optimization/dual_issue_optimization.html>
  ⚠️ **该页整族仅适用 Ascend 950PR/950DT**（原文：「Ascend 950PR&950DT系列产品对应的架构中，Vector Function（VF）是……」，且 C API 段注明「仅适用于Ascend 950PR&950DT系列产品」）⇒ **不能用于 910B**，不要据它做 910B 的双发假设。

---

## Q5 `tbest` 对应实现的线索 / 榜首 `nglsdde`

**无任何公开信息。**

- `https://gitcode.com/nglsdde` → 返回 JS 空壳页（HTTP 200 但无正文）。
- GitCode 全站搜索 `nglsdde`：**项目 0 / 模型 0 / 数据集 0 / Issue 0 / PR 0 / 组织 0**，仅"用户 1"（即该账号本身），且结果区为空。
  <https://gitcode.com/search?q=nglsdde&type=all>
- 无仓库、无 Issue、无 PR、无讨论 ⇒ 该账号在本平台**零公开产物**。

`[推断]` 结合 §1.3 的算术：`tbest` 的量级（`2.31e12 对/秒`）落在"稠密全扫打满流水线"而非"剪枝跳过大部分点对"的位置，所以冠军**很可能并没有一个惊世骇俗的算法**，而是把同族内核的每查询串行尾彻底去掉了。这与"该账号无任何公开技术输出"并不矛盾。

---

## 附：本次顺带确证的两条判题事实

1. `[官方文档]` **判题矩阵共 15 个测点，其中 8 个计分**（`total_testcase_count=15` / `ranking_testcase_count=8`），每点 `iterations=5` 轮。
   <https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84>
2. `[他人自述]` 另一份第三方数据集**明确说隐藏测点形状不可获得**，与本仓"c2/c8 的 `m` 未知"一致：
   > 「cannjudge 隐藏点 —— 服务端固定但不公开……**检索确认无任何公开合法镜像**：官方赛事仓只有 README shape 范围+2~3 示例；ops-math 是算子库冒烟用例（非赛题矩阵）；唯一完整开源集是独立的 cann-bench。」
   > 「cannjudge 首点输入元素数：中位数 **16**，96% ≤1024 元素 → 小功能样例。」（而本题 `radius` 的 `cannjudge_sample_points.csv` 该行 `input_shape` 为**空**、`has_golden=no`）
   出处：<https://gitcode.com/meipork/cann-learning-dataset/blob/master/points_analysis_report.md>
   ⇒ **c2/c8/c4/c5/c6 的精确 shape 无法从公开渠道取得，不要再派人去找。**

---

## 本次读过的原始文件（可复核）

| 文件 | 来源 URL | 字节 |
|---|---|---|
| Radius README（作者自述+读数） | <https://gitcode.com/chenpengjhony/MfgOps-Cup/blob/main/Radius/README.md> | 6763 |
| 第三方 `op_kernel/radius.cpp` | <https://gitcode.com/chenpengjhony/MfgOps-Cup/blob/main/Radius/code/op_kernel/radius.cpp> | 9810（266 行） |
| 第三方 `tests/ascendoptest_cases.py` | 同上 `Radius/tests/ascendoptest_cases.py` | 4156（85 行） |
| 题面 + 判题元数据 | <https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84> | — |
| 910B3 优化 SOP | <https://gitcode.com/meipork/skill/blob/master/910B3算子极限优化_自主循环SOP.md> | 17207 |
| 测点对照分析 | <https://gitcode.com/meipork/cann-learning-dataset/blob/master/points_analysis_report.md> | 2835 |
| 掩码复用（官方） | <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html> | — |
| Counter 模式（官方） | <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/vector_counter_mode.html> | — |
| 核数/Kernel 类型（官方） | <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html> | — |

所有 URL 均经 `web_fetch` 实抓，HTTP 200，正文如本报告所述；无 403/404。
