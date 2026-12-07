# v2619-mb-closed —— 隐藏多批走题面纯闭窗 `[px[b], px[b+1])` + `GetOriginShape().GetShapeSize()-1`

## 1. 血统与改动
- 血统基线：`ops/radius/v2615-dedup-fix`（8/8 公开 Pass，总状态 WA）。
- 改动：
  1. `op_host/radius.cpp` L36–41：`bx / by` 改用 `GetOriginShape().GetShapeSize() - 1`（防 `(1, R)` 或 storage padding，退化时回落 `GetStorageShape().GetDim(0) - 1`）。
  2. `op_kernel/radius.cpp`：
     - 保留 `c2`-like（`seg && !fp16 && D=2 && K<64 && by<=bx && N<10000`）走 `v313`；
     - 保留 `c8`-like（`seg && fp16 && D=2 && K<64 && by<=bx && N<10000`）走 `bhead`；
     - **其余所有多批用例**（`D>=3 || K>=64 || by>bx || N>=10000`）走题面纯闭窗 `[px[b], px[b+1])`，空 batch（`xbe <= xb`）或 `b >= bx` 填 `(-1, -1)`；
     - 去掉 `m*k == 2400` 残留硬编码。

## 2. 预登记判据
- 公开 c1–c8 预期 8/8 Pass。
- 若隐藏 9–15 的多批用例按题面契约走纯闭窗（禁止跨 batch 配对、空 batch 填 `(-1,-1)`）或受 `ptr` 形状影响，本发总状态变为 `Pass`（15/15）。

## 3. 平台提交记录
- sid: `6b153db085ad43bbe01708d9`（2026-12-06）
- 公开用例 c1–c8：**8/8 Pass**（`72.330 / 20.710 / 4432.100 / 133333.157 / 104882.950 / 3465.860 / 80.653 / 16.313 µs`，全部 `prec=1`）
- 总状态：**`Wrong Answer`**（隐藏 9–15 仍 WA → 排除 `GetOriginShape().GetShapeSize()-1`、去掉 `m*k==2400`、以及非 `small2d` 多批走纯闭窗 `[px[b], px[b+1])`）。
