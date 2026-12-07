# CANN 算子学习数据集

用于 Ascend C 算子开发学习的完整测试点数据集，来源于公开渠道（cann-bench 开源评测集 + cannjudge.cn 开放题库公开信息）。

## 数据文件

### 1. 逐点全量明细（cann-bench 开源矩阵，113 算子 / 2260 点）
- `learning_points_full.json` — 每个点的完整嵌套记录：输入/输出张量各自带 name / shape / rank / dtype / path / value_range，外加 attrs / golden 公式 / 4 硬件 baseline / 来源路径。
- `learning_points_flat.csv` — 10196 行张量明细（每行一个输入/输出张量）。
- `learning_points_cases.csv` — 2260 行用例总表。
- `cann_bench_all_cases.json/.csv` — 逐点 shape / rank / dtype / attrs / value_range / baseline。
- `cann_bench_operators.json` — 113 算子 schema + golden.py + desc.md。
- `cann-bench/` — 开源原始数据（cases.yaml / golden.py / proto.yaml / desc.md），CANN Open Software License 2.0。

### 2. 开放题库算子设计空间（cannjudge.cn/problems，356 题）
- `open_operator_specs.json/.csv` — 327 题输入输出约束表（每张量 shape 模式 / dtype 支持）+ 257 题维度/属性取值范围 + 对齐约束 + 数学公式。这是"生成测试点的规则"。
- `cannjudge_problems_full.json` — 356 题元数据 + 283 题 golden + 215 题首点 + cann-bench 对照。
- `cannjudge_sample_points.csv` — 356 题首点明细。
- `unique_problems.json` / `contests.json` — 公开题目/赛事元数据。

### 3. 分析报告
- `FIRST_PRINCIPLES_COVERAGE.md` — **第一性原理深度分析**：搭多少个点能覆盖全部点、本地优化评测如何逼近平台最优（含不可能性定理/泛化保证/组合覆盖点数推导）。
- `points_analysis_report.md` — 测试点是否相同的全算子分析。
- `point_comparison.csv` — 17 同名算子 cannjudge↔cann-bench 逐点比对。
- `identical_points.csv` — cann-bench 两赛季绝对相同的 24 算子。
- `commonality.txt` / `point_analysis.txt` — 点的本质共性 / 内部多样性。

### 4. 生成脚本
- `build_learning_dataset.py` — 生成逐点全量学习数据集。
- `extract_open_specs.py` — 从开放题库 desc 提取算子设计空间。
- `parse_bench.py` / `parse_judge.py` — 解析 cann-bench / cannjudge 模板。

## 测试点设计原理（6 条）
1. 对齐 vs 非对齐/质数 ↔ 搬运与计算粒度（cube 16×16 / vector 32-128 字节对齐）
2. 规模 S/M/L ↔ 存储层次 + tiling + 流水线
3. dtype ↔ 精度与 fp32 累加
4. 值域 ↔ 数值稳定性（下溢/溢出）
5. attrs ↔ kernel 语义分支
6. HAP 性能指标 ↔ 相对基线归一化加速

## 数据边界说明
- cann-bench 是独立开源评测集，与 cannjudge 赛题仅约 22 算子名重合，逐点 0 精确匹配。
- cannjudge 开放题库公开"设计空间规则 + golden + 首点"；其服务端隐藏判题矩阵的逐点 shape 不公开。
- 本仓库不含任何账号凭据、登录令牌或平台专有前端代码。