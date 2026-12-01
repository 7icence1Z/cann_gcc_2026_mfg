# v1752-c6wslot-c4grid10x8 —— 新纪录 `v1750` + c6 运行时 `WSLOT/segGate` + c4 `10×8` 方正网格

**状态：`sid：未发`。基于新纪录 `v1750-win-combo`（34.03），叠加两项均经 `shotlog.tsv` 排重确认从未发过、且各打不同格子的正交优化。**

## 1. 血统与排重
- 父包：`ops/radius/v1750-win-combo`（`sid 6b0919c385ad43bbe08c8a65`，8/8 Pass，均分 **34.03**，新纪录）。
- 仅改动 `op_kernel/radius.cpp` 两处（`op_host`/`tiling_h`/`tiling_key_h` 与 `v940`/`v1750` 逐字节相同）。
- 排重确认：`v1604-wslot2` 与 `10×8` 网格在 `build/shotlog.tsv` 均 0 命中，从未发过。

## 2. 两项正交改动（分属 c6 与 c4，零耦合）
1. **c6 专属（`RadiusGridScan` L978–996，继承 `v1604-wslot2`）**：运行时按 `nslotMax = min(nq, QM) * kk` 扩容 `WSLOT`（c6 `512×16=8192`，UB 末端 `155,904 <= 192,512 B`），并令 `segGate = (nslotMax > WSLOT)` 同源 ⇒ c6 同时开启 UB 整段攒批 `DataCopyPad` 落盘与整掩码 `GatherMask` 成对 64-bit 取出；其余 7 格代数恒等。
2. **c4 专属（`RadiusQueryCells` L1775）**：`DD == 2, nc == 80` 切分由 `16 × 5`（长宽比 3.2:1，周长 `0.525 L`）改为 **`10 × 8`（长宽比 1.25:1，周长 `0.450 L`，周长 −14.3%）**，总格数 80 不变、扫描遍数不变、0 新增 UB/代码。

## 3. `[UNVERIFIED]` 预期收益与预登记判据
- 预期 `[UNVERIFIED]`：在 `v1750`（34.03）基础上，c6 吃 `v1604`（预期 `+0.14~+0.70` 均分）+ c4 吃 `10×8` 候选池缩减（预期 c4 `550 → ~505–525 µs`）⇒ 预期均分 **`34.5 ~ 35.2`**。
- 预登记判据：8/8 Pass，c6 `< 370 µs` 或 c4 `< 535 µs` 且均分 `> 34.3` 为兑现。
