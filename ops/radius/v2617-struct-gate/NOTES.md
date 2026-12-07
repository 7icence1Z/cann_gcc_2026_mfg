# v2617-struct-gate —— 唯一变量：去掉 gate322 的形状硬编码，改为纯结构分流 `td.by > td.bx`

## 1. 血统与唯一变量
- 血统基线：`ops/radius/v2615-dedup-fix`（8/8 公开 Pass，总状态 WA）。
- 唯一改动：`ops/radius/v2617-struct-gate/op_kernel/radius.cpp` L473–476：
  - 将 `gate322 = (bx>1||by>1) && (isFp16||k>=64||d>=3) && n<131072` 改为纯结构条件 `gate322 = (td.by > td.bx)`；
  - 将 `args_.probe` 去掉 `m*k == 2400` 残留硬编码，改为 `args_.probe = !gate322;`。
- 其余 3 文件逐字节不变。

## 2. 预期与预登记判据
- c1–c8 数学保证 8/8 Pass（c1/3/4/5/6/7 `bx=by=1`；c2 `by<=bx` 走 `v313`；c8 `by>bx` 走 `bhead`）。
- 若隐藏 9–15 的 WA 来自多批用例撞反了 `isFp16 / k>=64 / d>=3 / n<131072` 形状硬编码，本发总状态变为 `Pass`（15/15）。
- 若 c8 掉分，则反证 `c8` 并不满足 `by > bx`（而是 `by <= bx`）。

## 3. 平台提交记录
- sid: `6b152f5d85ad43bbe0e460ac`（2026-12-06）
- 公开用例 c1–c7：**7/7 Pass**（`prec=1`）；**c8 = `Wrong Answer`（`prec=0.5`, `36.705 µs`）**；总状态 `Wrong Answer`。
- 关键反证：`c8` **不满足 `by > bx`**（推翻旧文档 `C2_TRUTH.md` §7 的"`c8` 是 `bx=1, by>1`"假设）——`c2`（fp32）与 `c8`（fp16）均满足 `by <= bx` 且 `bx > 1`，但 `c2` 要求 `F[0:c]++C++A`、`c8` 要求 `B++A++C`。
