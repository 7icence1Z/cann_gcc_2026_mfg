# v739-probe-f2off —— 定位 `armWorth=false` 路径上的 507035 越界（**只上真机，不进判题**）

- 血统：`v737-probe-armoff`（= v735 + `armWorth=false`），本包在它之上再改一处。
- **唯一变量**：`op_kernel/radius.cpp` 里把 `RadiusBucketScan` 的调用整段 `#ifndef V504_F2_OFF ... #endif`
  换成 `#if 0 ... #endif`（即 **F2 一维桶臂完全编掉**）。
- 与 v737 一起构成二分：v737 崩 / v739 不崩 ⇒ 越界在 `RadiusBucketScan`；两者都崩 ⇒ 在 `RadiusGridScan`。
- 判题：**未发**。
