# 过夜交接：先测既有批次，只有需要时才加这组
本地和 dot 各写自己的分支，主文档/main 不变。上一批 `handoff/gpt/radius-device-batch-20261120-b/` 已发布；本文不替代它。先做 c4faith 与原批次的目标验证，不为此诊断花判题额度。

若 v392 早满/晚满对照明显而跨查询表现不稳，可用相同查询向量的两种排列隔离长尾。需要先确认 v392 的 D2 / 单块 / K64 快路实际激活且分核同 v373。每臂用其自己的 oracle，并固定真实发射参数/地址。此处没有芯片数据。建议结果记录只要：候选完整 SHA、基线、目标编译、OUTBIN、每轮配对读数、快路覆盖与判定。不要为交接格式延误测量。

## 配对夹具
`python3 v392_fixture.py --write /tmp/radius-v392-skew` exports the
short, CPU-checked pair. Optional
`--sandbox /path/to/04_sandbox [--candidate /path/to/v392/radius.cpp]`
compiles authentic sandbox vector paths and verifies each arm against
its oracle. Confirmed baseline v373 2/2 at 40 simulated aligned owner
intervals; v392 source unavailable in this workspace, not tested.
Parameters: N=2048, M=640, K=64, FP32 D2, r=.25, ignoreSame=false,
Bx=By=1. X first64=(0,0), last64=(2,2), remainder=(8,8).
Y arms have identical 576 early and 64 late queries; all outputs
exactly K. Cluster puts 15 late queries on each of its last four cores
and one each on its first four; spread distributes 2 to each of its
first 24 and 1 to each of its last 16. Each 16-query slab begins
with an early row, so even duplicated rows from a nonzero GM offset
and the row1 seam stay early. Expected maximum late work 15 vs 2,
total late work 64 vs 64, and baseline total query scans 640 both
aligned / 680 both unaligned. Use the same actual output pointer
during a pair; prefer 64B alignment and verify candidate runtime gate.

Run interleaved v373 cluster/spread first as negative control;
v373 has single block and both arms run equal full-width scans.
Then v392 cluster/spread against identical data, requiring oracle
agreement. Use median paired S=T(cluster)-T(spread) and compare
S(v392)-S(v373) against same-batch resolution. Positive reproducible
excess supports sensitivity to distribution of full-scan queries in
v392, not an NPU speed estimate from the model. If no reliable excess
(e.g. within ±1 µs on this local lab), despite separately confirming
all-early vs all-late changes candidate cost, per-core tail skew is not
material on this fixture. If all-early vs all-late shows no contrast,
don't interpret the skew null: candidate activation or timing floor
may make the experiment uninformative. Matched aggregate scan counts
do not exclude effects from output write timing or data-dependent
gather timing; differences present equally in v373 are controls,
not evidence for candidate skew. This is not a Judge-facing experiment.
