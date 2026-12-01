# v1774-us4-slim —— `v1770-splitkey` + `SMALL_US == true` 独立内核编译期极简瘦身

**状态：`sid：未发`。基于已真机 8/8 Pass 验通二维 `tiling_key` 的 `v1770-splitkey`，专门为 `SMALL_US == true`（c1/c2/c7/c8）做编译期瘦身，ms 四格（`SMALL_US == false`）代码逐字节不变。**

## 1. 血统与唯一变量
- 父包：`ops/radius/v1770-splitkey`；`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与父包逐字节相同；唯一改动文件 `op_kernel/radius.cpp`（`149,237 B`, LF-only, `prefire 0 err / 0 warn`）。
- 仅在 `SMALL_US == true` 时生效的四项编译期瘦身：
  1. `segGate` 恒为 `false`（编译期裁掉分段压实 `else` 整块代码）；
  2. `WSLOT = 1024`（退 48 KB UB），`WCHUNK = WSLOT`，落盘改为单次两行 `DataCopyPad`；
  3. `QM = 64`（退 7 KB UB），查询坐标直接落 `float qyS0/qyS1/qyS2[64]` 栈数组（内层消除 `qy0/1/2.GetValue` UB 标量读）；
  4. 透传 `SMALL_US` 至 `RadiusRunSegVecF32` 与 `RadiusGridScan`。
- 风险预登记：栈数组 `3×64×4 = 768 B` 为本仓新量级，若真机 RE/WA 第一嫌疑即此，回滚至 `v1770-splitkey`。

## 2. `[UNVERIFIED]` 预期收益
- 预期在保住 `v1765` 四大真机赢家（c4 `544 µs` / c5 `223.6 µs`）的基础上，进一步把 µs 四格（c1/c2/c7/c8）二进制瘦身并压低内层 `qy` UB 读开销，预期均分冲向 **`34.5 – 35.5+`**。
