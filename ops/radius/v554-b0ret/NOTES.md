# v554-b0ret —— **B0 对照臂**：极简核入口天花板（不是一发）

> **sid：未发**。本目录**不是一发**，是 `v552-minuse` 实验的对照臂之一。

- 血统 / 唯一变量：与 [`v552-minuse`](../v552-minuse/NOTES.md) **逐字节相同**，只差内核 L116 的
  `#define RADIUS_MIN_MODE` 一个数字（**2**）。内核 md5 `4CFDAB363E4A9FB721221A1F1D316CA0`。
- 语义：**门开着**（`RadiusMinGate` 为真）但进 `RadiusRunRange` 即 `return` ⇒ 一个槽都不写
  ⇒ `verify=FAIL` 属预期。它测的是"极简核这条路走到底要付多少入口固定开销"——
  **与 A0 的差值 = 那 15 µs 里属于'内核结构'的那一份**。
- 判据：**B0 ≈ A0（在噪声内）⇒ 15 µs 与结构无关，本线关闭**；B0 显著低于 A0 ⇒ 结构确实是钱。
- 本地门禁：同源，`_suite_vec` 29/29 / `_suite_seg` 8/8 通过。

用法：`build/route_v552/run_ab.py` 里的 `B0` 臂。
