# cannjudge / cann-bench 测试点是否相同 —— 全算子详细分析

结论：**这些点不一样**，分三个层面都不相同。

## 层面一：cann-bench 每个算子内部的 20 个点 —— 全部有差异
- 113 个算子，**内部点完全相同的算子 = 0**，有差异的 = 113。
- 每算子 20 点，含 11–20 种不同 shape、1–14 种 dtype 组合、不同 attrs。
- 例：Exp 20 点有 19 种 shape、3 种 dtype；LSTM 20 点有 12 种 dtype 组合；Dilation2D 20 点 shape 全不同但 dtype 单一。
- 设计意图：覆盖不同规模/精度/参数，防止针对单一 shape 特化。

## 层面二：cannjudge 首点 vs cann-bench 全量点 —— 同名算子也不重合
- 356 题中 17 题与 cann-bench 同名；其中 5 题有公开首点可逐点比对：
  | 算子 | cannjudge 首点 | cann-bench 点 | 完全相同点 |
  |---|---|---|---|
  | mish | (1,) fp16 | 20 点(1024²/2048²/4096²…) | 无 |
  | softmax | (1,4,2,2) fp16 | 20 点(大形状) | 无 |
  | cummin | (2,4,8) fp16 | 20 点 | 无 |
  | dilation2d | (1,4,4,3)+(3,3,3) fp16 | 20 点(2,64,64,64…) | 无 |
  | exp | (1,4,2,2) fp32 | 20 点(1024²…) | 无 |
- 其余 12 题 cannjudge 只公开 golden、无首点 shape，无法逐点比对。
- 规模特征对比：
  - cannjudge 首点输入元素数：中位数 **16**，96% ≤1024 元素 → 小功能样例。
  - cann-bench 点输入元素数：中位数 **153296**，38% ≥1M 元素 → 大性能基准。
- 即便算子名相同，两边是**不同的测试矩阵**（样例点 vs 性能点），不能互相当作赛题用例。

## 层面三：cannjudge 隐藏点 —— 服务端固定但不公开
- 每题的判题矩阵在服务端固定（50 点题=5 可见+45 Hidden；15 点题全回显），但公开接口/工程包只给首点。
- 检索确认无任何公开合法镜像：官方赛事仓只有 README shape 范围+2~3 示例；ops-math 是算子库冒烟用例（非赛题矩阵）；唯一完整开源集是独立的 cann-bench。

## 全量 dtype / rank 分布（cann-bench 2260 点）
- dtype：bfloat16 2032、float16 1916、float32 1725、int32 497、int8 229、int64 217、uint8 29、int16 26、bool 24。
- rank：rank1 1257、rank2 2156、rank3 1409、rank4 1446、rank5 300。
- cannjudge 首点 dtype：float32 224、float16 155、int32 47、int64 12…（以 fp32 小样例为主）。

## 数据文件
- cann_bench_all_cases.csv/.json：113 算子 2260 点逐点 shape/rank/dtype/attrs/value_range/baseline。
- cann_bench_operators.json：113 算子 schema+golden+desc。
- cannjudge_problems_full.json：356 题元数据+golden+首点+cann-bench 对照。
- cannjudge_sample_points.csv：356 题首点明细。
- point_comparison.csv：17 同名算子逐点比对表。
- point_analysis.txt：113 算子内部多样性明细。