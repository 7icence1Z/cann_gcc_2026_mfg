# -*- coding: utf-8 -*-
import io

IDX = """# docs/research/ —— 研究笔记（2026-11-16 ~ 11-17，subagent 产出）

> 这 14 篇是**过程资料**，不是结论：里面的数字都带时间戳，且**用例 2 的 golden 每次提交都重新随机**，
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
| [`v118_review.md`](v118_review.md) | `v118-ringsweep` 独立复核（01:55）：**判决不建议发**，照发了，读数 0.24 | ⚠️ 教训：复核说不发就别发 |
| [`v120_review.md`](v120_review.md) | `v120-yframej` 独立复核（02:2x），读数 0.38125 | ⭕ 历史 |

**这批文档的用途**：避免下一轮把"已经否掉的假设"再想一遍。凡是这里写了"不可行"的，
先在 [`../ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md) §7.2 核对是否已被炮火验证。
"""
io.open("docs/research/README.md", "w", encoding="utf-8", newline="\n").write(IDX)
print("wrote docs/research/README.md")

REF = """# refs/others/ —— 别人的提交与代码（原样归档，只读）

**来源**：CANNJudge 平台上另一支队伍的 `linalg_pinv`（矩阵求逆）提交包，从平台 `custom_template` /
提交记录里整包取回，**原样保存不改一个字节**。它跟 04 Radius 不是同一道题，价值在"别人的算子怎么组织"：

| 目录 | 说明 |
|---|---|
| `1_submission_1060506pinv/code/` | 一份提交包（27 文件，~900 KB） |
| `code/` | **与上面字节完全相同**的副本（md5 校验过）。留着是因为另一路镜像是按 `code/` 这个名字取的；去重没有收益，故不删。 |

## 可以看什么

- `op_kernel/pinv_dsl_*.h` 系列（17 个变体头，合计 ~700 KB）：同一个算子的**多策略实现 + tiling_key 分派**，
  是"一个包覆盖多种 shape，而不是一份硬编码"的实例（对照 `AGENTS.md` §5.7）。
- `op_kernel/tiling_key_linalg_pinv.h`：`ASCENDC_TPL` 的声明方式。
- `op_host/linalg_pinv.cpp`（22 KB）：`OpDef` / `InferShape` / `Tiling` 三段式，含 workspace=0 的写法。
- ⚠️ **注意它的包是 8 个文件以外的形式**：它自带一堆 `pinv_*.h` 头文件，靠 `#include "x"` 相对引用。
  我们的提交面**只上传 8 个文件**（见 `tools/README.md`），所以**不能照抄这种多头文件组织**——
  这正是 `pack_gate.py` A1i 要拦的东西。

逐文件的可抄清单见 [`../../docs/research/refs_others.md`](../../docs/research/refs_others.md)。

> 归档纪律：`refs/` 下的东西**不要改**，也不要按里面的绝对路径去找文件（那是别人机器上的路径）。
"""
io.open("refs/others/README.md", "w", encoding="utf-8", newline="\n").write(REF)
print("wrote refs/others/README.md")
