# 结论（eigh 前三名 ⇒ Radius）

**一句话**：上一届前三名里**只有一件半可以搬到 Radius** —— B 号「**按对齐宽度分桶 + 一个 default 通用实例**」的编译期特化形态，和「**核数由 host 解出来而不是布尔选出来**」这条习惯；其余五类（UB 预算反解、Cube、退化 shape、小 shape 固定成本、精确 shape 表）要么会踩我们已证的真界（`Gather` 24564 B），要么根本没有对应物（无矩阵乘），要么违反 AGENTS §5-7（per-shape 硬编码）。而所谓「2 个设计覆盖 12 个用例」在源码里**对不上**：真实是 C 号 3 档 × 每档 2 个精确预置 + 1 条通用兜底 = 7 个 key。

> 详见 [`EIGH_TOP3_HARVEST.md`](EIGH_TOP3_HARVEST.md)（每条带 `文件:行号` + 逐字片段）。

## 第一步（能不能跑）：**跑不了**

本机无 NPU/CANN（`ASCEND_HOME` 空、无 `ccec`/`bisheng`）；仓库里唯一两个模拟器（`tools/radius_hostsim.py`、`build/_suite_vec.py:36`）都**硬编码 Radius 的路径 + Radius 的参考实现**；eigh 是另一道算子（不同入参、1516 B 的 tiling ABI、不同的 `ASCENDC_TPL_*` 参数表），套不进 Radius 的 stub。旧项目 `D:\cann2026\cann-eigh\` 需 CMake+CANN，且当年是在远端真机上验的。**没有为"跑一下"去改 Radius 门禁**（那只会造出一条无意义的读数）。故本报告**零时间读数**，一切时间推断标 `[UNVERIFIED]`。

## 排序表（只准搬一件 ⇒ 搬 #1）

| # | 手法 | 打哪格 | 预期 | 反证条件 |
|---|---|---|---|---|
| **1** | B 号**对齐宽度分桶**：`tiling_key` 加 1 个 2 bit 桶轴，`switch` 出 3 个 `NB` 实例 + 1 个通用实例（`E/jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp:2032-2046` 的 `switch(data.stride)` + `:35-38` 的 `if constexpr(FixedStride!=0)return FixedStride;`） | **c6**（`NB=512` 档，最慢 6.07×，`n<8192` 块数多） | `[UNVERIFIED]` **0~2%** | 若 c6 在 NB 常量桶下逐格 µs 变化 <0.3 µs，此路作废 |
| 2 | 核数由 host 解出来（B 号 `MinimumTeam`/`ChooseTeams`，`op_host/linalg_eigh.cpp:43-78`），替掉我们 `radius.cpp:148-152` 的 `wide_axis ? block_dim : 20` | µs 四格（每 1% 值 0.056~0.069 分） | `[UNVERIFIED]` c1 −1~2 µs ⇒ 均分 +0.3~0.6 | 只许对 µs 格动；`v1702-bd20all` 已证 ms 格 40→20 会变慢且 c6 RE |
| 3 | UB 预算反解（A 号 `max_rows_per_lane=(ub-(1024+29·stride·4))/(2·stride·4)`、B 号倍增搜、C 号 4096/48640 两档） | — | **不可搬** | 我们的绑定约束是 `Gather` 字节偏移表 24564 B（`radius.cpp:895`），不是 188 KB（`:989`）；照抄会复现 `ACL 507035` |
| 4 | host 预算 per-core 计划表（C 号 `cores[32]`/`bounds[9]`/`leaf_bounds[33]`，`static_assert(sizeof==1516)`） | 全格 | **可搬，收益≈0** | 省的是每核一次的算术，c4 一次 585 µs ⇒ 分母上无感 |
| 5 | 精确 shape 常数表（C 号 `EighCase<KEY>`，`N/B/P/Solver` 全立即数） | — | **不许搬** | AGENTS §5-7；且 C 号是第三名 |

## 三条要立刻纠正的旧说法

1. B 号的 Cube 门是 `n>25 && stride>=64 && stride%64==0`（`op_host/linalg_eigh.cpp:82`），**不是** `n>256` ⇒ 旧文「12 个用例全不触发 Cube」未经源码证实。
2. C 号**不是**"只认 6 个形状、其它 GRAPH_FAILED"：未命中走 `ApplyGeneralPlan`（`op_host/linalg_eigh.cpp:120-130/143`），只有 `!geom.valid` 才失败。
3. A 号的 `SOLVE_MODE==5` 分支（`op_kernel/linalg_eigh.cpp:1605` 起 `Stage96`）**不可达**（host 只发 0-4，`:196`）—— 是死代码，不是设计。

## 如果 #1 落在噪声内

那本报告的正式回答就是「**没有值得搬的**」：#2 属于我们自己的 `t0(B)` 标定，不算上届手法；#3/#5 是错的；#4 收益在分母上。
