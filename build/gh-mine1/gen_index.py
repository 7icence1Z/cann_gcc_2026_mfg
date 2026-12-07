# -*- coding: utf-8 -*-
"""生成 build/gh-mine1/INDEX.md（仓→文件→一句话），纯 LF。"""
import io
import os

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "_raw")

REPOS = [
    ("JustKernel", "wuooo339/JustKernel", "main"),
    ("3yearsZ", "3yearsZhuang/dev-AscendC-3yearsZ", "main"),
    ("cannbot", "justforyou16007/cannbot-skills", "master"),
    ("collab", "hongwei-2026/cann-ascendc-ops-collab", "main"),
]

# 精读 = ★；未读 = 空
D = {
    # ---------------- JustKernel ----------------
    "README.md": ("★", "JustKernel 自述：多 agent kernel 实验台；唯一官方战果 ConfusionMulGrad 15/15 Pass、36.69 分；**FP16 短行批量搬运**把第 13 点从 1029.17→267.49 µs（3.85×）。**三仓里唯一带官测读数的性能证据**"),
    "AGENTS.md": ("", "[未读] 仓根 agent 规则（项目说明/A2A 服务端），与 kernel 无关"),
    "src/AGENTS.md": ("", "[未读] `src/` 目录规则"),
    "src/aworker/AGENTS.md": ("", "[未读] `src/aworker/` 规则"),
    "src/aworker/server/AGENTS.md": ("", "[未读] server 子包规则"),
    "src/aworker/swarm/AGENTS.md": ("", "[未读] swarm 子包规则（A2A 蜂群）"),
    "docs/architecture.md": ("", "[未读] 系统架构（lab/worker/server 分层）"),
    "docs/verification.md": ("", "[未读] 验证口径（与 `kernel-engineering` SKILL 的\"本地计时≠官测\"呼应）"),
    "docs/judge-only.md": ("", "[未读] 仅判题模式说明（他们自带模拟器，与我们无关）"),
    "docs/configuration.md": ("", "[未读] 配置项"),
    "src/aworker/lab/iteration.py": ("★", "**实验机**：`ExperimentPlan(evidence/hypothesis/change/validation/case_ids/kind)`、\"修正计划尚无实际源码变化；先改码\"、\"同源码同用例不重复排队\" ⇒ 我们缺的\"同 sha 不许重发\"硬门"),
    "src/aworker/lab/probes.py": ("", "[未读] 探针定义（按名推测：结构化探针实验；**未读不许引用**）"),
    "src/aworker/lab/selection.py": ("", "[未读] 候选选择/晋级逻辑"),
    "src/aworker/lab/store.py": ("", "[未读] 回执/台账持久化"),
    "src/aworker/lab/simulation.py": ("", "[未读] 仿真适配（他们本地跑仿真，我们无）"),
    "src/aworker/lab/judge_automation.py": ("", "[未读] 官测自动提交（**我们不碰提交面**）"),
    "src/aworker/lab/judge_browser.py": ("", "[未读] 官测浏览器自动化"),
    "src/aworker/lab/skills/kernel-engineering/SKILL.md": ("", "[未读] 与下一条同名（旧位置）"),
    "src/aworker/lab/resources/skills/kernel-engineering/SKILL.md": ("★", "\"Use inspect_policy before an experiment… A local timing is not an official score.\"、\"Publish only measured passing code; retain failed and slower experiments.\""),
    "src/aworker/lab/resources/skills/compliance-review/SKILL.md": ("", "[未读] 合规审查（提交面规则，我们用不着）"),
    "src/aworker/lab/resources/skills/evidence-distillation/SKILL.md": ("★", "\"A correctness pass alone does not prove speedup. A same-operator observation does not prove cross-operator transfer… Never erase failures or slower cases.\""),
    "src/aworker/lab/resources/evaluator/main.asc": ("", "[未读] 评测器汇编源码（`.asc`）"),
    "src/aworker/lab/resources/evaluator/evaluate.py": ("", "[未读] 评测器 Python 侧"),
    "src/aworker/lab/resources/simulator/runner.cpp": ("", "[未读] 模拟器 runner（C++，他们自建，我们无）"),
    "src/aworker/lab/resources/simulator/worker.py": ("", "[未读] 模拟器 worker"),
    "src/aworker/lab/resources/default_constraints.md": ("", "[未读] 默认禁区（shape/dtype 约束模板）"),
    "src/aworker/lab/resources/confusion_mul_grad/cases.json": ("", "[未读] 15 组暂拟输入"),
    "src/aworker/lab/resources/confusion_mul_grad/statement.md": ("", "[未读] CMG 题面"),
    "src/aworker/lab/resources/confusion_mul_grad/template-files.json": ("", "[未读] 官方模板 34 文件清单"),
    "examples/confusionmulgrad/verified/source/op_kernel/confusion_mul_grad.h": ("★", "**唯一真机验证过的内核（764 行）**。L516–546 `ProcessHalfRows`：`blockCount=count / srcStride=0 / dstStride / rightPadding` 一次搬 count 条短行；L751–752 自证\"rows 次只搬 1 元素的极小 DMA 把仿真拖到超时\"。我们\"写回端整行一次落盘\"的直接模板"),
    "examples/confusionmulgrad/verified/source/op_kernel/confusion_mul_grad_tiling_data.h": ("", "[未读] 该内核 tiling 结构体"),
    "examples/confusionmulgrad/verified/source/op_host/confusion_mul_grad_tiling.cpp": ("", "[未读] 该内核 host tiling"),
    "examples/confusionmulgrad/verified/source/op_host/confusion_mul_grad_infershape.cpp": ("", "[未读] infershape"),
    "tools/simulate_candidate.py": ("", "[未读] 候选仿真入口"),
    "tools/check_simulator_environment.py": ("", "[未读] 仿真环境自检"),
    "tools/package_source.py": ("", "[未读] 打包（**提交面，我们不碰**）"),
    # ---------------- 3yearsZ ----------------
    "README.md": ("", "[未读] 仓自述：6 个 SKILL（总纲 + implement/review/tune/plan/judge）"),
    "skills/dev-ascendc-3yearsz/SKILL.md": ("", "[未读] 总纲 SKILL（工作流入口）"),
    "skills/dev-ascendc-3yearsz/references/cannjudge-workflow.md": ("", "[未读] 判题平台工作流（submit/query/配额）、**可能含平台侧硬事实**"),
    "skills/dev-ascendc-3yearsz/references/contest-contract.md": ("", "[未读] 竞赛契约模板（**值得二次读**）"),
    "skills/dev-ascendc-3yearsz/references/delegation.md": ("", "[未读] 委派/并行分工"),
    "skills/dev-ascendc-3yearsz/references/evidence-learning.md": ("★", "8 字段证据记录（source/observation/hypothesis/scope/observed_at/validation/supersedes/decision）；L26 \"未采用的性能假设同样有价值；**\"融合\"\"双缓冲\"\"减少 Scalar\"都不是实测收益**\""),
    "skills/dev-ascendc-3yearsz/references/local-precompile.md": ("", "[未读] 本地预编译（Docker/CANN）"),
    "skills/dev-ascendc-3yearsz/references/optimization.md": ("★", "**本仓最有价值 135 行**：L7 变长追加的 32 B 约束（非对齐 ⇒ 全 `time=0`/`precision_ratio=0`/Runtime Error）、L15 20–24 核最优、L21 TopK 部分归并比较量、L38 同源码三次 4.45/5.03/7.36、L127 **\"成本落在所有变体共有的每块交接节奏\"**、L133 39.35 vs 25.32 µs"),
    "skills/dev-ascendc-3yearsz/references/provenance.md": ("", "[未读] 出处/指纹规范"),
    "skills/dev-ascendc-3yearsz/references/registry-project.md": ("", "[未读] 项目登记"),
    "skills/dev-ascendc-3yearsz/references/validation-layers.md": ("★", "五层验证；L13 平台探针行（\"保留搬运骨架、故意算错\"→ 只测耗时地板，**探针不得作为结果**）、L38 探针四条边界（隐藏点不给耗时、不能晋升、**仍消耗配额**）"),
    "skills/dev-ascendc-3yearsz/suite.json": ("", "[未读] 用例集定义"),
    "skills/dev-ascendc-3yearsz/scripts/verify_evidence.py": ("", "[未读] 证据自检脚本"),
    "skills/dev-ascendc-3yearsz/scripts/check_handoff.py": ("", "[未读] 交接自检脚本"),
    "skills/dev-ascendc-3yearsz/scripts/local_cann/precompile-project.sh": ("", "[未读] 本地预编译 shell"),
    "skills/dev-ascendc-3yearsz/scripts/local_cann/Dockerfile": ("", "[未读] 本地 CANN 镜像"),
    "skills/dev-ascendc-3yearsz/scripts/cannjudge.py": ("", "[未读] 他们版判题客户端（对照 `tools/cannjudge.py` 是否丢字段）"),
    "skills/dev-ascendc-implement-3yearsz/SKILL.md": ("", "[未读] 实现阶段 SKILL"),
    "skills/dev-ascendc-review-3yearsz/SKILL.md": ("", "[未读] 评审阶段 SKILL"),
    "skills/dev-ascendc-tune-3yearsz/SKILL.md": ("", "[未读] **调优阶段 SKILL（本仓最该补读的一个）**"),
    "skills/dev-ascendc-plan-3yearsz/SKILL.md": ("", "[未读] 规划阶段 SKILL"),
    "skills/dev-ascendc-judge-3yearsz/SKILL.md": ("", "[未读] 判题阶段 SKILL"),
    # ---------------- cannbot ----------------
    "ops/ascendc-api-best-practices/references/api-gathermask.md": ("★", "`GatherMask` 全解：7 种内置 pattern（1=偶数/2=奇数/3–6=每4取第k/7=全取）、**用户自定义 `uint16/uint32` 位掩码**、Normal 模式 256 B/repeat、`rsvdCnt` 必须 `uint64_t`=0、`src0RepeatStride=8`、之后 `PipeBarrier<PIPE_ALL>`、tile≥2048、\"不同时对两侧做\"。我们已闭线的完整约束清单"),
    "ops/ascendc-api-best-practices/references/api-mrgsort.md": ("", "[未读] `MrgSort` API 参考（23.9 KB，4 路归并参数/约束）"),
    "ops/ascendc-api-best-practices/references/api-reduce.md": ("", "[未读] `Reduce*` API 参考（**批量归约落 UB 的签名来源，值得补读**）"),
    "ops/ascendc-api-best-practices/references/api-reduce-pattern.md": ("", "[未读] 归约模式（repeat/掩码）"),
    "ops/ascendc-tiling-design/references/sort/alg-two-level-mrgsort.md": ("", "[未读] 两级归并完整算法（28.9 KB；因为 workspace 双缓存我们用不了，低优先）"),
    "ops/ascendc-tiling-design/references/sort/patterns.md": ("", "[未读] Sort tiling 模式（A/B/C 判定）"),
    "ops/ascendc-tiling-design/references/reduction/with-index.md": ("", "[未读] 带索引归约（argmax/argmin 类）"),
    "ops/ascendc-performance-best-practices/SKILL.md": ("", "[未读] 性能实践总纲"),
    "ops/ascendc-performance-best-practices/reference/sort/radix_sort.md": ("", "[未读] 基数排序（15.4 KB，硬件 Sort32 之外的路径）"),
    "ops/ascendc-performance-best-practices/reference/scalar/coding_principles.md": ("", "[未读] 标量编码原则（**减少标量指令的规范，值得补读**）"),
    "ops/ascendc-performance-best-practices/reference/scalar/guide.md": ("", "[未读] 标量优化指南"),
    "ops/ascendc-performance-best-practices/reference/scalar/conv_scalar.md": ("", "[未读] 标量化改造案例"),
    "ops/ascendc-performance-best-practices/reference/elementwise/vector_efficiency_design.md": ("", "[未读] 向量效率设计（含 `SetVectorMask` 尾块用法）"),
    "ops/ascendc-performance-best-practices/reference/elementwise/double_buffer_design.md": ("", "[未读] 双缓冲（我们多数已闭，低优先）"),
    "ops/ascendc-performance-best-practices/reference/common/datacopy_optimization_design.md": ("", "[未读] `DataCopy` 优化（`DataCopyExtParams` 块/步长语义，**写回端要用**）"),
    "ops/ascendc-performance-best-practices/reference/common/ub_resident_design.md": ("", "[未读] UB 常驻设计（与我们 188 KB 预算直接相关）"),
    "ops/ascendc-performance-best-practices/reference/common/tail_block_design.md": ("", "[未读] 尾块设计"),
    "ops/ascendc-performance-best-practices/reference/simt/optimization-guide.md": ("", "[未读] SIMT 优化（与本内核无关）"),
    "ops/ascendc-perf-optimize/SKILL.md": ("", "[未读] perf-optimize 总纲"),
    "ops/ascendc-perf-optimize/references/single-core-pipeline/index.md": ("", "[未读] 单核流水索引（vec/mte2/scalar 三条）"),
    "ops/ascendc-perf-optimize/references/single-core-pipeline/vec.md": ("★", "`aiv_vec_ratio` 分档（50–65 轻/65–80 中/>80 深，\"VEC 本身已接近理论极限\"）、Cast >20% 规则、DB 判据、UB 192 KB"),
    "ops/ascendc-perf-optimize/references/single-core-pipeline/scalar.md": ("★", "L22 \"减少标量-向量转换：避免不必要的 Scalar ↔ Vector 数据搬移\"、L23 \"`set_flag`/`wait_flag` 代替 Queue…减少封装带来的 scalar\""),
    "ops/ascendc-perf-optimize/references/single-core-pipeline/no-bound.md": ("★", "\"无瓶颈\"档的判据（全 ratio 都低 ⇒ 交接/同步主导），正是我们 `1317 cycle/op` 的形态"),
    "ops/ascendc-perf-optimize/references/single-core-pipeline/memory.md": ("", "[未读] 访存侧单核流水"),
    "ops/ascendc-perf-optimize/references/inter-core-pipeline/index.md": ("", "[未读] 跨核流水（我们 `blockDim=20`、SyncAll 只在最外层）"),
    "ops/ascendc-simt-best-practices/references/index-calculation.md": ("", "[未读] SIMT 索引计算"),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/optimization_patterns/scalar_to_vector.md": ("★", "440 行模式集：L5 \"geomean 2x-11x\"、L55 归约 ≥64 阈值、**L426 逐行标量+Muls ⇒ BroadCast 批量（模式 6）**、L439 \"gRows/2 倍\"、L440 \"GatherMask 5-20x\""),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/optimization_patterns/INDEX.md": ("", "[未读] 模式索引"),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/profiling_reference/csv_fields_reference.md": ("★", "msprof CSV 字段全表：L42 `PipeUtilization` 最重要；L62–75 ratio 阈值（vec>50%/scalar>30%/mte2>50%/icache>15%）；L241–244 `*_wait_ratio` = **被阻塞占比**（H1/H2/H3 的判别字段，但标注\"上板独有\"）"),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/profiling_reference/optimization_quickref.md": ("", "[未读] profiler → 策略速查"),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/profiling_reference/INDEX.md": ("", "[未读] profiling 文档索引"),
    "plugins-community/ops-perf-evolution/skills/evolution-knowledge/references/a3/hardware/ascend910b_arch.md": ("", "[未读] 910B 架构参数（带宽/roofline 数字来源，**值得补读**）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P100_gathermask_replacement.md": ("★", "L3 \"O(1) 条向量指令替代 O(n) 次标量操作，且零拷贝\"；**L165 \"小 count（<64）收益低 ⇒ 保留原 SetValue/GetValue；不改\"**"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P100_gathermask_replacement.md": ("★", "179 行强制流程：`rsvdCnt` 必须 `uint64_t`=0、之后 `PipeBarrier<PIPE_V>()`；排除规则\"count<64 收益递减\"、\"取元素间隔不固定\"（GatherMask 要求固定步长）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P101_gathermask_host_column_split.md": ("", "[未读] 与下一条同主题卡片"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P101_gathermask_host_column_split.md": ("★", "1 DMA + 4 `GatherMask` 替代 N 次 `.select().contiguous()`；L51 \"标量 loop 是已知性能杀手，**实测比 GatherMask 慢 3-6x**\"；坑：`src0RepeatStride=8` 不是 1"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P118_mask_precompute_parallel_aiv.md": ("", "[未读] 与下一条同主题卡片"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P118_mask_precompute_parallel_aiv.md": ("★", "独立 AIV 掩码生成核：**word 级 `0x01010101` 填充**（`allowed/4` 个 word + 边界 word `SetValue`）、`for (row = GetBlockIdx(); row < rows; row += numBlocks)` 行分摊、`DataCopyPad` 落盘 ⇒ 建掩码从按位改成按字"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P137_sparse_topk_compact_gather_to_cube.md": ("", "[未读] 与下一条同主题卡片"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P137_sparse_topk_compact_gather_to_cube.md": ("★", "L5 紧凑 tile（**有效行前置、尾部零填充**）；**L34 顺序纪律：\"先做 gather 向量化再做 M 维融合——M-merge 在 gather 未向量化时已验证反升 11-15%\"**"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P33_gather_offset_table.md": ("★", "`Gather(dst, src, offsetTable, 0, len)`：**偏移表只算一次常驻 UB**，后续提取一次指令；坑：表占 4 B/元素、源必须在 UB 连续"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P33_gather_offset_table.md": ("", "[未读] 同主题手册（3.8 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P32_scatter_block_stride.md": ("★", "散射写 stride 寻址；**L39 \"逐行写出每次只搬 1 行 MTE3 效率低\"**、L40 indices 解析额外开销"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P32_scatter_block_stride.md": ("", "[未读] 同主题手册（3.6 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P43_grad_pingpong_deferred_scatter.md": ("", "[未读] pingpong + 延迟散射（与 GatherMask 类语义相关，未读）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P43_grad_pingpong_deferred_scatter.md": ("", "[未读] 同主题手册"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P94_scalar_reduction_to_vector.md": ("", "[未读] 与下一条同主题卡片（摘要已由手册覆盖）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P94_scalar_reduction_to_vector.md": ("★", "**本批最重要**：L60 形态 ε `GetValue` 驱动 matvec（\"**D 次 V→S 往返是主耗时，实测 qrot kernel scalar 占比 45%**\"）、L61 形态 ζ、L45 \"归约维度<64 不改\"、**L114 \"归约结果直接落 UB，全程零 GetValue，不要画蛇添足再加标量读回\"**"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P95_scalar_elementwise_to_vector.md": ("★", "逐元素标量算术 → `Adds/Muls/Subs` 链；\"910B Vector 256-bit 同时 8×FP32/16×FP16…理论加速 8-16x\"；\"单次标量-向量转换 3-10x；融合链额外 20-50%\""),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P95_scalar_elementwise_to_vector.md": ("", "[未读] 同主题手册（10.2 KB），L105 \"看到 `Axpy` 不代表已向量化——标量 scale 的 V→S 往返仍是瓶颈\""),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P96_hardware_sort_replacement.md": ("★", "L16 **\"小行场景（rowLength ≤ 32）多行打包为一次 Sort32(repeat=B) 共享一次 barrier，加速 2-6x\"**、L65 `repeat = totalElements/64`、L68 \"Sort-index hoist：`CreateVecIndex` 每次 launch 只调一次\"、收益 n≥4096 时 100-2000x"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P96_hardware_sort_replacement.md": ("", "[未读] 同主题手册（8.1 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P98_hybrid_scalar_vector_dispatch.md": ("★", "L16 EnQue/DeQue+屏障在极小 workload 下\"负优化\"；**L31 `VECTOR_MIN_SPATIAL=128`**；L102 **\"GroupNorm spatial≈1512 的 case 曾从 2x 退化到 0.027x\"**"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P98_hybrid_scalar_vector_dispatch.md": ("", "[未读] 同主题手册（7.5 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P111_sort_two_level_merge_tiling.md": ("", "[未读] 两级归并 tiling 卡片（**依赖 workspace，我们不可用**）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P111_sort_two_level_merge_tiling.md": ("", "[未读] 同主题手册（5.1 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P45_topk_index_cache_iterator.md": ("", "[未读] TopK 索引缓存迭代器（**可能是\"缓存候选\"的先例，最该补读**）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/P45_topk_index_cache_iterator.md": ("", "[未读] 同主题手册（4.0 KB）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P6_multi_algo_selection.md": ("", "[未读] 多算法选择（按 shape 走不同内核 —— 我们已在做）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/P74_selective_l2_cache_disable.md": ("", "[未读] 选择性关 L2 cache"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/cards/A4_pipeline_barrier.md": ("", "[未读] 流水屏障反模式卡片（我们已闭，`PIPE_ALL`→flags 0.08）"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/playbooks/A4_pipeline_barrier.md": ("", "[未读] 同主题手册"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/families/sort_guide.md": ("★", "Sort/TopK 族选型：L61 \"tileSize=4096（实测通常最优）\"（与 `NB 4096` 双发复现同向）、**L139–145 workspace 双缓存（我们禁用：+920~1020 µs）**、L112 截断逻辑"),
    "plugins-community/ops-perf-evolution/skills/evolution-strategies/references/SKILL.md": ("", "**404 —— 我的路径猜错**（真实文件应在上层目录），不是仓库缺内容"),
    "plugins-community/ops-perf-evolution/skills/evolution-world-model/references/operations.md": ("", "[未读] 优化操作册（**值得补读**）"),
    "plugins-community/ops-perf-evolution/skills/evolution-world-model/scripts/profiling_evidence.py": ("★", "3 段流水（facts→LLM labels→strategy）；`classify_bottleneck` 阈值：`imbalance>1.3`⇒tiling、`d_class>30`⇒未重叠/短搬运、`c_class>20`⇒scalar_loading/compute、`compute>70`⇒compute_bound；`BOTTLENECK_STRATEGY_MAP` 给主/次/反策略"),
    "plugins-community/ops-perf-evolution/skills/ops-evaluation/SKILL.md": ("", "[未读] 评测口径（**值得补读**：他们会怎么判\"是否真快\"）"),
    "ops/triton-latency-optimizer/references/scalar_to_vector.md": ("", "[未读] Triton 侧标量→向量（与 a3 版同名不同源，未读）"),
    "ops/triton-latency-optimizer/references/avoid_scalar_lowering.md": ("★", "**编译器标量降级表**：L5 \"性能通常暴跌 10~100 倍\"；L36 \"只有 i32 的等于/不等于 和 所有浮点比较能走向量\"；L64–65 \"i64 累积无条件降级；非 i64 累积维在末维则降级\" ⇒ H2 的机制解释 `[Triton 前端, 仅当假设]`"),
    "plugins-community/collaborative-agent-kernel-evolution/skills/cake-evo/references/meta_prompts/strategies/perf_06_multi_algo_selection.md": ("", "[未读] 多算法选择 meta-prompt"),
    "plugins-community/collaborative-agent-kernel-evolution/skills/cake-evo/references/meta_prompts/strategies/perf_12_broadcast_mask.md": ("★", "L23 \"标量输入用 `Duplicate` 广播为向量，而不是在标量层面处理…避免标量-向量混合操作\" ⇒ 我们把查询铺进向量宽度的依据"),
    # ---------------- collab ----------------
    "README.md": ("", "[未读] 仓自述（人机混编协作 + EXP 台账公开）"),
    "AGENTS.md": ("", "[未读] 仓规则（启动检查/三人座位/硬禁止/落盘五步）"),
    "CONTRIBUTING.md": ("", "[未读] 贡献规范"),
    "tasks/README.md": ("", "[未读] 任务目录约定"),
    "skills/SKILL.md": ("", "[未读] 技能总纲（9 KB）"),
    "skills/README.md": ("", "[未读] 技能索引"),
    "skills/pitfalls.md": ("★", "跨算子踩坑表 A–F：SIMT `__simt_callee__`、多核 Atomic 顺序、UB 溢出、tilingKey 走错分支、hidevlab 头文件污染、`fixpipe_l0c2ub` 编得过但全 0、UT 里多地址空间重载塌缩…**工程面最密的一张表**"),
    "skills/acceptance-pack.md": ("", "[未读] 验收材料包规范"),
    "skills/official-requirements.md": ("", "[未读] 官方要求摘录"),
    "people/README.md": ("", "[未读] 三人座位说明"),
    "people/CLAIM.md": ("", "[未读] 认领表"),
    "people/shared-lessons/README.md": ("", "[未读] 经验库说明"),
    "people/shared-lessons/index.md": ("", "[未读] 经验索引"),
    "people/shared-lessons/general/codearts-and-logs.md": ("", "[未读] CodeArts 与日志规范"),
    "people/shared-lessons/general/three-seat-isolation.md": ("", "[未读] 三人隔离协议"),
    "people/shared-lessons/PReluGradUpdate_2329/compare-not-comparescalar.md": ("", "[未读] \"优先 `Compare`(+zero)，慎用 `CompareScalar`\"（证据 EXP008/EXP009）—— 与我们 LSB-first 掩码相关"),
    "people/shared-lessons/PReluGradUpdate_2329/compare-select-not-maskmul.md": ("", "[未读] Compare+Select 不要写成 mask 乘法"),
    "people/shared-lessons/PReluGradUpdate_2329/mask-vs-polarity.md": ("★", "**错数指纹法**：恒正支 95/95、恒负支 97/97、极性全反 ≈192/192 ⇒ \"错数卡在 95 或 97 = mask 未生效\"，不是换 src0/src1 能修的"),
    "people/shared-lessons/PReluGradUpdate_2329/select-no-alias-src1.md": ("", "[未读] `Select` 的 dst 不许与 src1 别名"),
    "people/shared-lessons/PReluGradUpdate_2329/select-use-count-overload.md": ("★", "L5 **\"`Select(..., 64, repeats, BinaryRepeatParams)`（八参）在平台出现 Compile Error 嫌疑；未云测前不要用八参当默认\"** ⇒ 一律用 `Select(..., mode, count)`"),
    "people/shared-lessons/PReluGradUpdate_2329/bf16-no-cast.md": ("", "[未读] bf16 不做隐式 cast"),
    "people/shared-lessons/PReluGradUpdate_2329/no-syncfunc-cann91.md": ("", "[未读] CANN 9.1 无 `SyncFunc`"),
    "people/shared-lessons/PReluGradUpdate_2329/case4-acl-507035.md": ("", "[未读] 用例 4 的 ACL 507035（**与我们 32 B 对齐炸机同族**）"),
    "tasks/active/PReluGradUpdate_2329/README.md": ("", "[未读] 该题目录说明"),
    "tasks/active/PReluGradUpdate_2329/STATUS.md": ("", "[未读] 阶段门（分析/实现/性能 各允许什么）"),
    "tasks/active/PReluGradUpdate_2329/TASK.md": ("", "[未读] 任务书"),
    "tasks/active/PReluGradUpdate_2329/dev-log.md": ("", "[未读] 20.2 KB 全过程台账（**他们怎么记 5 点耗时/排名/指纹，最值得补读**）"),
    "tasks/active/PReluGradUpdate_2329/analysis/SUMMARY.md": ("", "[未读] 分析定稿（含**废弃清单**）"),
    "tasks/active/PReluGradUpdate_2329/decisions/DEC001-p102-rollback.md": ("★", "**回滚闸范本**：L15 五点慢 22.45/18.08/22.65/6.82/3.26% ⇒ \"没有 ≥2% 收益\"；L21 \"尚无 profile，不能定论\"；L27–29 下一闸 = 固定 shape/指纹 + **交替重复 A/B 排窗口**"),
    "tasks/active/PReluGradUpdate_2329/decisions/DEC002-p104-platform-regression.md": ("", "[未读] 第二次平台回归决策"),
    "tasks/active/PReluGradUpdate_2329/explorations/EXP004-mask-always-src1.md": ("★", "**量化定根因的完整样例**：用 seed=42 复算 97/95/192 三种假设，与两次云测 95/95 对上 ⇒ 根因是 mask 失效而非极性；含\"bins/ 空\"的取证教训"),
    "tasks/active/PReluGradUpdate_2329/explorations/EXP008-compare-repeat-select.md": ("", "[未读] Compare/repeat/Select 组合实验"),
    "tasks/active/PReluGradUpdate_2329/explorations/EXP001-baseline-empty-kernel-WA.md": ("", "[未读] **空核也 WA** 的基线实验（与我们\"探针必须先过语义\"同理）"),
    "tasks/active/PReluGradUpdate_2329/explorations/EXP005-select-dst-src1-alias.md": ("", "[未读] Select dst/src1 别名实验"),
    "tasks/active/PReluGradUpdate_2329/deliverables/SUBMIT_LINKS_P105.md": ("", "[未读] 提交链接（**我们不碰提交面**）"),
    "people/JadeYara/PReluGradUpdate_2329/workdir/code/op_kernel/p_relu_grad_update_gather.h": ("", "[未读] 7.9 KB，**他们的 `Gather` 用法（最该补读的一个内核文件）**"),
    "people/JadeYara/PReluGradUpdate_2329/workdir/code/op_kernel/p_relu_grad_update.h": ("", "[未读] 主内核 14.8 KB"),
    "people/JadeYara/PReluGradUpdate_2329/workdir/code/op_host/p_relu_grad_update_tiling.cpp": ("", "[未读] host tiling 19.9 KB"),
}


def main():
    lines = []
    lines.append("# INDEX —— 仓 → 文件 → 一句话\n")
    lines.append("> 抓取日期 **2026-11-25**。`★` = 逐字读过（全文，或本报告引用的那几段完整区段）；空 = 只落地未读（一句话来自路径/标题，**不许当引文用**）。")
    lines.append("> 落地根目录 `build/gh-mine1/_raw/<owner>_<repo>/`；URL 前缀 `https://github.com/<owner>/<repo>/blob/<branch>/<path>`。")
    lines.append("> 有 **2 个 404**（`JustKernel` 的 `src/aworker/lab/skills/kernel-engineering/SKILL.md`、`cannbot` 的 `.../evolution-strategies/references/SKILL.md`），")
    lines.append("> 都是我猜路径猜错（真实文件在 `resources/skills/` 与上层目录，已抓到），**不是仓库缺内容**。\n")

    for key, slug, br in REPOS:
        lst = os.path.join(BASE, "_list_%s.txt" % key)
        paths = [l.strip() for l in io.open(lst, encoding="utf-8").read().split("\n")
                 if l.strip() and not l.strip().startswith("#")]
        root = os.path.join(RAW, slug.replace("/", "_"))
        star = sum(1 for p in paths if p in D and D[p][0] == "★")
        have = sum(1 for p in paths if os.path.exists(os.path.join(root, p.replace("/", os.sep))))
        miss = [p for p in paths if p not in D]
        lines.append("## %s — `%s` @ `%s`\n" % (key, slug, br))
        lines.append("落地 **%d / %d** 个文件（%d 个 404），逐字读过 **%d** 个。\n" % (have, len(paths), len(paths) - have, star))
        lines.append("| 文件 | 字节 | | 一句话 |")
        lines.append("|---|---:|---|---|")
        for p in paths:
            fp = os.path.join(root, p.replace("/", os.sep))
            if os.path.exists(fp):
                szs = "%d" % os.path.getsize(fp)
            else:
                szs = "—"
            mark, desc = D.get(p, ("", "（未在描述表中）"))
            lines.append("| `%s` | %s | %s | %s |" % (p, szs, mark, desc))
        if miss:
            lines.append("")
            lines.append("未编写描述的文件：%d 个（%s）" % (len(miss), ", ".join("`%s`" % m for m in miss[:5])))
        lines.append("")

    lines.append("---\n")
    lines.append("## 汇总\n")
    lines.append("| 仓 | 落地 | 精读 | 与 `radius` 的关系 |")
    lines.append("|---|---:|---:|---|")
    lines.append("| JustKernel | 35 | 5 | 一份真机验证的短行批量 DMA 内核 + 实验机纪律 |")
    lines.append("| 3yearsZ | 22 | 3 | 评测方法论：32 B 约束、核数、消融表、探针边界 |")
    lines.append("| cannbot | 70 | 15 | 手法库：V→S、批量小行、阈值纪律、profiler 字段 |")
    lines.append("| collab | 38 | 5 | 协作纪律：错数指纹、回滚闸、交替复测 |")
    lines.append("| 合计 | **165** | **28** | **四仓均无 radius/点云/BallQuery/kNN 任何内容** |")

    text = "\n".join(lines) + "\n"
    out = os.path.join(BASE, "INDEX.md")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    bad = sorted({c for c in text if ord(c) < 0x20 and c != "\n"})
    print("INDEX bytes=%d lines=%d CR=%d bad=%r" % (len(text.encode("utf-8")), text.count("\n"), text.count("\r"), bad))
    assert text.count("\r") == 0 and not bad


main()
