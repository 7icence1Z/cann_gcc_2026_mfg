# Radius T2 实验包：64 B 隔离 vs 32 B 对照

**只用于真机 OUTBIN 正确性诊断，不是提速候选，不提交 Judge。** 两臂保留相同的 GridScan、命中攒批位置、空槽标量路径、归属检查及 DMA 调用形式，只改 `lineSlots` 一处。该常量统一决定物理起点对齐、最小可搬长度和完整行取整：64 B 臂只让 DMA 写独占的整物理行；32 B 臂有意保留半行写入风险。不能用它们评估真正的按查询组汇聚速度。

## 血统及应用顺序

基线是 `ops/radius/v373-ntab/op_kernel/radius.cpp`，MD5 `7cb9b829557423c8f0d011d845853aca`。在**各自独立的基线副本**根目录（其中存在 `op_kernel/radius.cpp`）检查、应用。不要改原始基线包，也不要把这里的补丁直接应用到 v384 上。

1. **64 B 臂**：先执行 `git apply --check /path/to/patches/02-t2-64b-insurance.diff`，通过后用 `git apply /path/to/patches/02-t2-64b-insurance.diff`。
2. **32 B 臂**：从第二份基线副本重复步骤 1，再同样检查、应用 `patches/03-t2-32b-local-only.diff`。这一步依据的是已打 64 B 补丁的文件，不是裸基线。
3. 不借旧炮 sid；两臂均**未发、未做 NPU 编译或 OUTBIN**。这里的两份 29/29 是 CPU A/B，每臂都要单独 `bisheng` 构建和真机输出比较才能下硬件结论。

首先读 [OUTBIN 手册](T2-OUTBIN.md)。缺少可验证的 `blockDim=1` 和设备输出指针相位，不算有效实验。只在已有设备测试器中使用 fixture；这个包没有 NPU 启动器。运行记录模板是 `t2_runs.csv`，用 `python -B t2_fixtures.py generate fixtures` 生成数据及 `fixtures/MANIFEST.json`。预先检验配套文件可用 `python -B t2_fixtures.py selftest`。
