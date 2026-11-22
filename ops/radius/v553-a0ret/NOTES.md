# v553-a0ret —— **A0 对照臂**：老路入口天花板（不是一发）

> **sid：未发**。本目录**不是一发**，是 `v552-minuse` 实验的对照臂之一。

- 血统 / 唯一变量：与 [`v552-minuse`](../v552-minuse/NOTES.md) **逐字节相同**，只差内核 L116 的
  `#define RADIUS_MIN_MODE` 一个数字（**3**）。内核 md5 `F817FAFEDC2E334568F7CBAD7106DA55`。
- 语义：**输出必然是垃圾**（进 `RadiusGridScan` 即 `return true`，一个槽都不写）⇒ `verify=FAIL` 属预期。
  它只用来测**老路的入口固定开销**，等价于第 167/170 炮那个 `ret0` 探针（当时读 15.17 µs）。
- 为什么必须重新测：容器重启过，**跨会话读数不可比** ⇒ A0 必须与 B0 **同一台机、同一时间窗**配对测。
- 本地门禁：与 `v552-minuse` 同源，`_suite_vec` 29/29 / `_suite_seg` 8/8 通过（mode 3 只是提前 return）。

用法：`build/route_v552/run_ab.py` 里的 `A0` 臂。
