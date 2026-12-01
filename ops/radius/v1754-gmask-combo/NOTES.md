# v1754-gmask-combo —— `v1752` + `v1460-gmask`（`GatherMask` 自定义掩码替代 `Gather` 解交错）

**状态：`sid：未发`。基于 `v1752-c6wslot-c4grid10x8`（含新纪录 `v1750` 34.03 + c6 运行时 `WSLOT/segGate` + c4 `10×8` 网格），合入经 `shotlog.tsv` 排重确认从未发过的 `v1460-gmask` 解交错替换。**

## 1. 血统与排重
- 父包：`ops/radius/v1752-c6wslot-c4grid10x8`
- `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与 `v940-c2vec` 逐字节相同；唯一改动文件为 `op_kernel/radius.cpp`（`142,994 B`，`CRLF = 0`）。
- 排重确认：`v1460-gmask`（用 `GatherMask` 替代三处 `Gather` 解交错）在 `build/shotlog.tsv` 未发过（`v358-gmask` 是 `GatherMask` 压实命中，不是解交错）。

## 2. 机制与 UB 预算
- 在 `RadiusGridScan` 中一次性构造周期掩码 `pmsk`（`DD=2: 0x55555555 / 0xAAAAAAAA`，`DD=3: 0x49249249 / 0x92492492 / 0x24924924`，LSB-first 已真机证实），把 `Gather(c0/c1/c2, raw, ix, ...)` 替换为顺序流 `GatherMask`，消除 `RadiusGridScan` 中全部 `Gather` 间接取数（对 c3、c6、c1/c2/c7/c8 全受益）。
- 掩码构造位于 `v1750` MTE2 前移之后、第一次 `WaitFlag<MTE2_V>` 之前，继续与点数据 DMA 重叠。
- c6（`NB=512, DD=2`）下 `WSLOT=8192` + `oMSK(256 B)` + 64 float 余量总 UB 仍 `~157 KB <= 192,512 B`。

## 3. `[UNVERIFIED]` 预期收益与预登记判据
- 预期 `[UNVERIFIED]`：在 `v1752` 基础上进一步压低 c3（`73.7 µs`）、c6（`396 µs`）和 µs 四格的解交错开销，预期均分相对 `v1752` 再增 `+0.5 ~ +1.5`。
- 预登记判据：8/8 Pass 且 c3 `< 65 µs` 或 c1/c7 进一步下降为兑现；若变慢或 WA 则回退到 `v1752`。
