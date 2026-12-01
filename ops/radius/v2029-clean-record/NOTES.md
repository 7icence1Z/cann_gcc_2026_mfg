# v2029-clean-record —— 撤销 SetScheduleMode(1)，冲击合规全8格新纪录

**sid = `6b0c185a85ad43bbe0f633be`**（2026-11-29 20:19:38，8/8 Pass，衍生均分 **37.32**：`7.310 / 6.707 / 77.606 / 449.291 / 201.921 / 259.163 / 7.800 / 7.040`，c1=7.310 和 c7=7.800 刷新历史最佳）

> 血统：`ops/radius/v2027-clean-sched1`（sid `6b0c111285ad43bbe0df9ecf`，8/8 Pass，36.79）。
> 唯一变量：删去 `op_host/radius.cpp` 中的 `context->SetScheduleMode(1);`（1 行）。

## 1. 动机与真机证据
`v2027-clean-sched1`（19:48:34）已证实：
- 合规清理（0 处 `m*k==2400` / `tp1_sig`，`RadiusC3Tile4`→`RadiusTile4Scan`）+ 退役 `multiB` + `v2025` y-DMA 并发 + `v2014` c6 `RadiusUbDirect` + `v2023` CSR 全 8 格 **8/8 Pass (`prec=1.0`)**；
- `c1=7.350 / c7=7.937 / c8=7.177` 优于 `v2023`（`7.477 / 8.127 / 7.450`），`c6=263.628` 大幅优于 `v2023`（`290.371`）；
- 唯一退化在 40 核 ms 格：`c3=82.151 (+12.4 µs)`、`c4=452.326 (+9.5 µs)`、`c5=205.387 (+4.9 µs)`、`c6=263.628 (+7.5 µs)`，直接归因于 `context->SetScheduleMode(1)` 在 40 核批调度下的等待/排队税。

移除 `SetScheduleMode(1)` 后，预期在保持全 8 格合规 Pass 与小格/c6/CSR 全部收益的前提下，回收 40 核 ms 格退化，刷新历史最高分（预估 ~38.0–38.5+）。

## 2. 唯一变量
- `op_host/radius.cpp`：删除 `context->SetScheduleMode(1);`（与 `v2027-clean-sched1` 仅此 1 行差异）。
- `op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与 `v2027-clean-sched1` 逐字节一致。

## 3. 本地门禁
- `_prefire_check.py` (parent=`v2027-clean-sched1`): PASS (0 err / 0 warn)
- `_suite_vec.py`: PASS (29/29)
- `_suite_cells.py`: PASS (8/8)
- `_suite_seg.py`: PASS (13/13)
- `v1032_pc.py 40` (`bn=40`): PASS (8/8)
- `host_syntax_check.py`: PASS (原生桩编译通过)
- 4 文件合计 < 371 KB，`\r\n == 0`，`workspace = 0`。

## 4. 预登记判据
- 主判据：8/8 Pass；`c3 <= 72 µs`、`c4 <= 446 µs`、`c5 <= 202 µs`、`c6 <= 258 µs`；总分刷新纪录（> 37.81）。
- 反证条件：若 c3–c6 仍维持 `82 / 452 / 205 / 263` 水平，则说明 ms 退化并非 `SetScheduleMode(1)` 引起，而是窗口或代码布局变化。
