# v2648entry — entry-floor probe (cells arm)

**血统**: `devlab_tmp/v2646-fp16cells`（kernel md5 `98991d126591463ca9fc5c5b0bf14457`, 289 936 B）
**唯一变量**: `RadiusCellUB2D` 在 `RadiusCubUB u;` 之后立刻 `if (a.n >= 0) { return true; }`
⇒ 只测「进 cells 臂的门 + 进函数 + 声明 UB 张量」的代价，prep 之前返回。
**目的**: 把 `RadiusCellUB2D` 的时间拆成 floor / prep / 查询三段，给后续优化定预算。
**不是候选包**，不发判题。

## 读数（devlab 910B2, driver4, reps=15）
见 `devlab_tmp/RESULTS_2648.md`。
