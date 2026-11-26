# v1012-cellcmpt2 —— S2 单独：解交错跨 cell 共享（y 侧 slab 外层、cell 内层）

## 血统

| | 包 | 内核 md5 | 内核字节 | 整包字节 |
|---|---|---|---|---|
| 父 | `ops/radius/v940-c2vec`（判题基线，**无 S1**） | `3FDCDA816CE866E4E122719D2524F237` | 134 063 | 157 351 |
| 本 | `ops/radius/v1012-cellcmpt2`（= 父 + S2） | `D0FDF1A467C8CE278AD042CDC3D7D9D7` | 136 183（+2 120） | 150 461 |
| 合成兄弟 | `ops/radius/v1013-cellcmpt3`（= `v1010` + S2 = **S1+S2**） | `C93A547C0D7A37438D347B7BB9FF8C77` | 136 879 | 151 157 |

- `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与父包**逐字节相同**
  （host md5 `0EF3BB2B99F536484B11AAAA63611DA5`）。整包 150 461 B ≪ 390 KB 编译悬崖。
- **sid：未发**。本机无 NPU/CANN ⇒ 一切时间数字 `[UNVERIFIED]`。

## 唯一变量

**S2 = 把 y 侧（查询点集 `a.y`）的循环倒过来：slab 外层、cell 内层。**
一个核的 `nc=4` 个 cell 扫的是**同一份查询点集**，而解交错（`RadiusCellLoad` 里的 3 次 `Gather`）
**只依赖 slab、不依赖 cell** ⇒ 每核解交错 lane 数从 `4 格 × 10 slab × 2048 × 2 面 = 163 840`
降到 `10 slab × 2048 × 2 = 40 960`，**−122 880 permute lane/核**（DESIGN.md §11 的口径）。

本包刻意**不包含 S1**（`RadiusCellGroup` 的压实段保持 `v940` 原样，即 `DD+1` 次 `GatherMask`），
文件行号与 v1013 逐项对齐，差别**只有那 11 行压实段**
⇒ `v1012` 与 `v1013` 构成一次干净的 A/B，可反解 S1 的边际贡献，不必额外发炮。

改动位置（本包内核 2 257 行，与 v1013 同构）：

| 位置 | 内容 |
|---|---|
| `RadiusCellUB` L1435–1478 | `slab 2048→512`、新增 `xslab=1024 / nc=4 / packet=256 / capacity=1344 / rowsPer=2048`；`packed(c,d)` 4 格×4 面；`ysOf/countsOf/rowsOf` 按格分区；`i32/o0row/o1row` 从 `plane(0)` 死区迁出 |
| `RadiusCellRows` → **`RadiusCellScan` L1514–1546** | slab 外层：`Load+解交错一次`，然后 `for cell { 合掩码; GatherMask; 记行 }` |
| `RadiusCellExact` L1557 / `RadiusCellGroup` L1653 | 各加 `int c`（格槽号）；点集循环 `st += xslab(1024)` |
| `RadiusQueryCells` L1786–1826 | 本核格区间两端点 → 按 `u.nc=4` 分批 → 每批 `Scan` 一次 → 溢出 fail-closed → 逐格 `Group` |

## UB 偏移账

与 `v1013` **完全相同**（同一份 `RadiusCellUB`）：合计 **184 832 B ≤ 192 512 B**，余 7 680 B；
父包 182 272 B ⇒ 净 **+2 560 B**（= `i32` 1 024 + `o0row` 2 048 + `o1row` 2 048 迁出死区 − 旧死区余量）。
逐项偏移表见 `ops/radius/v1013-cellcmpt3/NOTES.md` 的"UB 偏移账"一节（两包同表）。

## 语义等价性

与 `v1013` 同一套论证：每格行表仍按点号升序（slab 递增 + `GatherMask` 保序）⇒ 与父包"逐 cell 全量
重扫"逐项相同；候选仍按 slab 升序追加、刷新条件不变 ⇒ 每个查询看到的候选集合与顺序不变；
`ticket` 单调 ⇒ 本核格连续；`used < packet=256` 且单次追加 ≤ `xslab=1024` ⇒ `used' ≤ 1 280 ≤ capacity=1 344`。

## 本地门禁（`[VERIFIED-LOCAL]`，只证语义）

| 门 | 命令 | 结果 |
|---|---|---|
| cells 臂套件 | `python -B build\_suite_cells.py v1012-cellcmpt2` | **PASS 8/8** |
| vec 套件 | `python -B build\_suite_vec.py v1012-cellcmpt2` | **PASS 29/29** |
| golden 跨包对拍 | `python -B build\_golden_cmp.py v940-c2vec v1012-cellcmpt2` | **PASS 8/8 逐字节相同** |
| 预火焰（差分） | `python -B build\_prefire_check.py ops\radius\v1012-cellcmpt2 --parent=ops\radius\v940-c2vec` | **0 err / 0 warn** |
| AICore 强转 lint | `python -B build\freesmall-tabfloat\lint_aicore_cast.py ops\radius\v1012-cellcmpt2` | **OK（0 err）** |

## 覆盖声明

与 `v1013` 同一份变异测试（`build/s2impl/cover_mut.py`，注入点在 S2 代码上，两包同构）：

- 8 个 cells 用例**全部进了 `RadiusQueryCells`**，其中 **7 个**走到 S2 的新循环；
- `cells-c4like-k8` 在既有入口闸（L1743–L1786，父包逐字节相同）`return false`，对 S2 零覆盖；
- `_suite_vec.py` 的 29 个用例 `armWorth` 为负，**零覆盖**（与父包相同）。

明细与逐用例读数：`build/s2impl/COVERAGE.md`。

## 预期增益 + 预登记判据（`[UNVERIFIED]`）

本包**只有 S2**（无 S1）⇒ 相对判题基线 `v940-c2vec`（c4 = 584.988 µs）：

- 删 122 880 permute lane/核。按 `build/pb2/DIAG.md` §2 单价 1.19 cycle/lane 与 `v1010` 用过的
  折算时钟 ≈1.8 GHz ⇒ **−146 000 cycle ≈ −81 µs/核**；扣掉 `xslab` 减半带来的迭代/DMA 次数 ×2
  （估 +6 µs）⇒ 预期 **c4 585 → ≈ 500 µs（区间 490–525）**，c5 同向 −8~10%。

| 读数 | 反证条件 |
|---|---|
| c4 | **≥ 560** ⇒ "解交错占建候选 78%"被推翻，S2 整族停线 |
| c4 | **与 585 持平** ⇒ 固定项（DMA/屏障）吃光了 lane 收益 |
| c1/c2/c3/c6/c7/c8 | 动了 ⇒ UB 布局移位误伤别的臂，作废 |

**与 `v1013` 的关系**：若 `v1013` 兑现而 `v1012` 不兑现，说明 S1 与 S2 必须同时在场
（S2 削掉的 lane 只有在压实段变便宜后才被看见）；两者都兑现则收益可加。

## 残余风险

同 `v1013` NOTES 的 1–5 条：`xslab` 1024（点集迭代/DMA ×2）、`slab` 512（y 侧 DMA ×4）、
`packed` 每格 1 344 槽（稠密下刷新更频繁）、`rowsPer=2048`（倾斜数据 fail-closed 回标量链）、
UB 净增 2 560 B。本机无 NPU ⇒ 一条都没法验。
