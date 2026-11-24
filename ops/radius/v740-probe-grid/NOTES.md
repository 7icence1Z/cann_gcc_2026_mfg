# v740-probe-grid —— 解锁 `RadiusGridScan` 在大 m 上（**只上真机，不进判题**）

- 血统：`v735-qcells-ncby-n`（md5 `DEDA94B5A45279914314F687E144A922`）整目录复制。
- **两个唯一变量**（同一件事的两半，缺一不能单独测 —— 这是复合改动的理由）：
  1. `op_kernel/radius.cpp` L2229-2231 后追加 `armWorth = false;` ⇒ 永不走 cells 臂；
  2. L995 `const bool segGate = ((qs1-qs0)*a.k > 4096);` 改成 `const bool segGate = false;` ⇒
     回退到 v648 之前的整块 `GatherMask` 压实。
- 为什么能拆：拆开测没有意义 —— 只关 1（v737）在 m>=4500 崩 507035，只关 2 则 cells 臂仍然接管
  ⇒ 永远测不到 grid 臂的大 m 行为。
- 依据：v737/v739 真机读数（崩/不崩与 `segGate` 翻转点逐点吻合）；grid 臂在 m=3000/n=20000 上
  160.88 µs，而 cells 臂同 shape 332.66 µs（**2.07x**）。
- 预期（`[UNVERIFIED]`）：若崩因是段压实路径，则本包在 m>=4500 全部 rc=0，且比 cells 臂快 ~2x。
- 判题：**未发**。
