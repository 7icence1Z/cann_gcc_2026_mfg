# v738-probe-arman —— `armWorth` 门控探针（**只上真机做 A/B，不进判题**）

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）整目录复制。
- **唯一变量**：`op_kernel/radius.cpp` L2229-2231，原 `armWorth` 表达式之后追加一行
  `armWorth = true;`。其余所有源码逐字节相同。
- 作用：强制**开**臂：只要 `bx==1 && by==1` 就试 `RadiusQueryCells`（内层 `m>=512 / n>=1024 / k%8==0` 闸仍是 fail-closed）。
- 为什么不是已封方向：v722/v726 那条「128 空间格重扫」的实验**从没有在同一 shape 上与
  `RadiusGridScan` 直接对撞过** —— 判题只有 8 格、且窗口噪声 ±0.45 分，分不出这件事。
- 预期（`[UNVERIFIED]`，真机 median 判）：`v737` 在 m in [4500,8000] 的 c4-like 形状上应显著更快。
- 预登记判据：真机 `driver2` 40 reps 中位数，同 shape 下两包相差 >5% 才算两臂真不同。
- 判题：**未发**（探针包，不占额度）。
