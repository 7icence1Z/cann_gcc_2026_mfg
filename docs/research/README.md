# docs/research/ —— 研究笔记（2026-11-16 ~ 11-17，subagent 产出）

> 这 15 篇是**过程资料**，不是结论：里面的数字都带时间戳，且**用例 2 的 golden 每次提交都重新随机**，
> 所以"某变体 0.70"这类读数只在该时刻成立。结论请看 [`../ops/radius/LEDGER.md`](../ops/radius/LEDGER.md)
> 与 [`../ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md)。
> 二次引用前**核对原文**（本目录由 subagent 产出，未逐篇复核；AGENTS.md §8.2 的纪律适用于这里）。

| 文件 | 内容 | 现在还有用吗 |
|---|---|---|
| [`contract_oracle.md`](contract_oracle.md) | 04 Radius 契约的独立核验（对象 `v114`），把题面 8 条契约写成 CPU 参考 | ✅ 契约侧仍有效 |
| [`robustness_matrix.md`](robustness_matrix.md) | 契约 × 我们行为的矩阵（`v102` 审计），逐条找"我们哪里会错" | ✅ 退化情形清单的源头 |
| [`shape_recon.md`](shape_recon.md) | 8 用例 `M·N` 规模反演（只读公开数据） | ⭕ 量级参考，未证实 |
| [`judge_economics.md`](judge_economics.md) | 判题经济学：时间语义 / 用例量级 / 单发信息量 / 连射计划 / 失败代价 | ⭕ 方法论 |
| [`judge_economics_econ2.md`](judge_economics_econ2.md) | 同上，独立第二版（`time_us` 口径、单发拆账） | ⭕ 与上篇交叉验证 |
| [`us_roofline.md`](us_roofline.md) | 用例 1 的指令级 roofline：为什么 µs 级只有一条路 | ✅ 支撑"启动开销"这条线 |
| [`us_engineering.md`](us_engineering.md) | 把用例 1 从 42.5 µs 压到 ≤15 µs 的工程手段清单 | ✅ **未执行**，下一轮打用例 1 时先读 |
| [`vector_api.md`](vector_api.md) | CANN 9.0.0 / Atlas A2 AIV 向量 API 核实表 + Radius 向量化骨架 | ✅ 写向量代码前必查 |
| [`agent_audit.md`](agent_audit.md) | 29 个 subagent 交付物的清点 / 去重 / 决策价值筛查 | ⭕ 复盘用 |
| [`refs_others.md`](refs_others.md) | `refs/others` 两份参考代码审阅 + 对 04 的可抄清单 | ✅ 抄手法时读 |
| [`v114_review.md`](v114_review.md) | `v114-suffixskip` 独立复核（00:55） | ⭕ 历史 |
| [`v116_review.md`](v116_review.md) | `v116-suffixlocalj` 独立复核（01:05） | ⭕ 历史 |
| [`v118_review.md`](v118_review.md) | `v118-ringsweep` 独立复核（01:55）：**判决不建议发**，仍照发了，读数 **0.3875** | ⚠️ 教训：复核说不发就别发（这炮确实是当夜最差的四个之一） |
| [`v120_review.md`](v120_review.md) | `v120-yframej` 独立复核（02:2x），读数 0.38125 | ⭕ 历史 |
| [`v117b_review.md`](v117b_review.md) | `v117b-vec-suffix`（向量块路径）独立复核（10:1x）：7 项检查 3 项 FAIL —— `WholeReduceMax` 多 repeat 的 `dstRepStride=1` 全仓无先例、`gg`(`:234`) 从未初始化且 `:346` 读未初始化 UB、解交错循环复用 `raw` 缺 `V→MTE2` WAR、块级门控可能丢命中、`:332` 复现的是 `d2<r2` 而契约要求 `<=` | ⚠️ **判决不建议发**；该包 03:32 已上机读 **0.955625 / 27.86 µs**（case 1 WA）。与 `v118_review.md` 同一条教训：复核说不发就别发 |

**这批文档的用途**：避免下一轮把"已经否掉的假设"再想一遍。凡是这里写了"不可行"的，
先在 [`../ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md) §7.2 核对是否已被炮火验证。
