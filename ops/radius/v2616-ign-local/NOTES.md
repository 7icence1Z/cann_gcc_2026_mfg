# v2616-ign-local —— 唯一变量：批内 ignore_same_index（`(t - xb) == (i - yb)`）

## 1. 血统与唯一变量
- 血统基线：`ops/radius/v2615-dedup-fix`（8/8 公开 Pass，总状态 WA）。
- 唯一改动：`ops/radius/v2616-ign-local/op_kernel/radius.cpp` 中将 `ignore_same_index` 剔除条件从全局 `t == i` 改为批内偏移相等 `t == xb + (i - yb)`（按 `data/statements.md` L254；单批 `xb = yb = 0` 自动退化为 `t == i`）。其余 3 文件逐字节不变。

## 2. 预登记判据
- 若总状态变 `Pass`（15/15）：定位成功，立刻合入快线 `v2597` 冲刺 `tbest`。
- 若 c2/c8 掉分：实锤公开多批开了 `ignore_same_index=True` 且使用全局 `t == i`。
- 若仍 8/8 公开 Pass + 总状态 WA：彻底排除 `ignore_same_index` 差异，下一步只攻多批 `gate322` 结构分流。

## 3. 平台提交记录
- sid: `6b152e4685ad43bbe0e0a5b3`（2026-12-06）
- 公开用例 c1–c8：**8/8 Pass**（`70.073 / 17.343 / 4259.493 / 127664.227 / 100104.650 / 2923.370 / 83.783 / 14.177 µs`，全部 `prec=1`）
- 总状态：**`Wrong Answer`**（隐藏 9–15 仍 WA → 彻底排除 `ignore_same_index` 批内/全局差异）
