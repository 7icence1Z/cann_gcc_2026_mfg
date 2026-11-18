# v177-nullkernel —— 空核探针（只量地板，**不是交付物**）

## 一句话

v115 基线**一个字节都没改**，只在核函数入口"取完 tiling"之后插 `return;`
⇒ 这一炮的读数 = **启动 + 取 tiling + launch + 空 kernel**，也就是"把活全搬到 host"能拿到的下界。

## 为什么要它

`RADIUS_PROBE_SPIN_US` 那一炮（v175）已经证明：**tiling 里 ~1 ms 的 host 时间不进读数**
（47.460 µs vs 同夜 v115 44.165 µs）。所以 TP1 的 40 µs 量级全在 kernel 侧。
但在花炮去打"CPU 代算"之前，必须先知道**地板在哪**：

| 地板读数 | 含义 | 下一步 |
|---|---|---|
| ~10 µs | 40 µs 里约 30 µs 是 kernel 真工作量 | 搬走有 3.5× 空间（但 D2H 路线无 API 先例，见 `build/cpuhost/REPORT.md`） |
| ~40 µs | 40 µs 几乎全是启动/同步开销 | **任何** kernel 侧优化都救不了 TP1，得换思路 |

## 改了什么

`op_kernel/radius.cpp` **两处**，都是探针专用：

1. `#include "kernel_operator.h"` 之后加 `#define RADIUS_PROBE_NULL 1`（+ 说明注释）；
2. 核函数里 `GET_TILING_DATA_WITH_STRUCT(...)` 之后加

```cpp
#if RADIUS_PROBE_NULL
    (void)tiling_data;
    return;
#endif
```

**刻意没有按"入口第一行"插**：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 和
`REGISTER_TILING_DEFAULT` 放在 `return` 前面，是为了让**核的调度形态与 v115 完全一致**
（若这两句被跳过、核被当成 MIX 唤醒，读数会被污染）；而 `GET_TILING_DATA_WITH_STRUCT`
保留在 `return` 之前，是因为"取 tiling"本来就是地板的组成部分。

## 没有改的东西（都是风险源，一个都没碰）

- `op_host/radius.cpp`：与 v115 逐字节相同（不改 tiling 字段、不改 `blockDim`、不改 `m`）
- `op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`：逐字节相同
- `CMakeLists.txt` ×3：逐字节相同
- 不新增头文件、不新增函数、不碰任何新 API

## 预期读数与判据

- 预期 **WA**（输出一次 GM 写都没有，precision 必然不是 1.0）—— 这是探针，不是提交。
- 只跑 `python tools/pack_gate.py ops/radius/v177-nullkernel --strict-warn`；
  **不要跑 `pre_submit`**（S6 语义比对照样会失败，因为 kernel 已经不实现任何语义）。

## 注意

`RADIUS_PROBE_NULL` 就是这一炮的全部：**改成 0 即退回 v115 的逐字节等价实现**，
不需要回滚文件。
## §5 提交读数（补记 2026-11-18 05:47）

| 项 | 值 |
|---|---|
| sid | `6afbe8a96bd0f9be37e3ed3a` |
| 提交时间 | `2026-11-17 13:39:53` |
| 用例 1 | `WA 0.000625 13.283 µs` |
| 用例 2 | `Skipped prec=0` |
| 用例 3–8 | `Skipped`（台账 note：`Wrong Answer`） |

> 本条为 2026-11-18 收口时从 `build/shotlog.tsv` 机械补记（原始读数见台账与 `build/overnight/FIRE_1118.md`），
> 未重新判题、未做任何换算。
