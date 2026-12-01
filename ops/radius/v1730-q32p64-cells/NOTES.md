# v1730-q32p64-cells —— `Q=32 × P=64`（2048-lane）2D-Tile 矩阵化 `RadiusCellExact`

**状态：`sid：未发`。本地全部门禁 PASS（CPU 桩，仅证语义，不证性能）。**

## 1. 血统

- 父包：`ops/radius/v940-c2vec`（整目录复制）
- 未改动文件（与 `v940-c2vec` 逐字节相同）：
  - `op_host/radius.cpp`：`12,394 B`，`md5 0EF3BB2B99F536484B11AAAA63611DA5`
  - `op_kernel/radius_tiling.h`：`1,562 B`，`md5 1036A15004028CF2B3069319C56A7618`
  - `op_kernel/tiling_key_radius.h`：`322 B`，`md5 617ECDA0A215F355F7493123EB2FEFC3`
- 唯一改动文件：`op_kernel/radius.cpp`（UB 末端维持 `182,272 B <= 192,512 B`，零新增 UB 字节）。

## 2. 唯一变量（具体到函数与行）

只改 `op_kernel/radius.cpp` 的 `RadiusCellExact<DD>`（L1568–L1640）及 `#if defined(FPGATE_LAND)` 本地 CPU shim 的 `Brcb` 桩（真机不编）：

1. **外层按 `P = 64` 候选点块**（`p = 0; p < used; p += 64`）：每 64 个候选点用 `Adds(xt, u.packed(d)[p], 0.0f, 64)` + 5 步倍增 `Adds` 铺满 2048 lane（复用 `u.plane(0..DD-1)` 死区），摊销到整组 `nq`（c4 ≈ 322 条查询）几乎为零。
2. **内层按 `Q = 32` 查询组**（`q0 = 0; q0 < nq; q0 += 32`）：
   - 每维用 2 步硬件 `Brcb(dst, src, repeat, BrcbRepeatParams{1, 8})`（真机先例：`refs/others/code/op_kernel/pinv_dsl_common.h:39`）把 32 条查询坐标广播成 `32 × 64 = 2048` float（`yTile = u.dist[2048]`，`brcbTmp = u.term[2048]`）；
   - 执行 `Sub` → `Mul` → `Add`（2048 lane，恰好贴在价格律膝点 `2028` 上）+ **单条 2048-lane `CompareScalar`**；
   - **彻底消灭逐查询 `CompareScalar` 与 `GatherMask`**：`u.mask` 前 256 B 恰好是 32 个 `uint64_t`（每条查询 1 个 `uint64_t`，LSB-first 已由 `v653-bitscan` 真机证实），按需用 `__builtin_ctzll` 依扫描序提出命中点写入输出。
3. **语义等价性**：`Sub(xt, yTile)` 与原 `Adds(packed(d), -y)` 在 IEEE 754 fp32 下逐位等价；`p` 外层升序 + `ctzll` 低位起序严格保持扫描序 first-K 截断契约。

## 3. 为什么不是已封方向

- 与 `v1610-exactq4`（已判负）的本质区别：`v1610` 只做 `TQ = 4`，未合并 `CompareScalar`、未消灭 `GatherMask`、且逐查询 `Duplicate` 坐标导致每查询 op 仍有 `4` 条；本包将 `Q = 32` 铺进 2048-lane，合并 `CompareScalar` 为 `1/32` 条、完全消灭 `GatherMask`（`0` 次）、用 `Brcb` 把坐标广播压到 `4/32` 条，每 64 点仅 `10/32 = 0.3125 op/查询`。
- 与 `v653-bitscan` 的本质区别：`v653` 标量扫单查询 32 个 `uint64_t` 换掉 1 次 `GatherMask`（237 vs 73 必亏）；本包每查询每 64 点仅读 1 个 `uint64_t`（7.4 cycle），换掉每查询 1 次 `GatherMask` + 1 次 `CompareScalar` + 5 次算术（511 cycle）。

## 4. `[UNVERIFIED]` 预期收益与预登记判据

- **预期收益 `[UNVERIFIED]`**：
  - c4（每 cell `used ≈ 512` = 8 个 64-点块）：`Exact` 算术+广播+比较由 `511 cycle/q` 降到 `~184 cycle/q`（+8 个 `uint64_t` 掩码读 `~59 cycle/q`，0 次 `GatherMask`），预计 c4 从 `585 µs → ~280–360 µs`（**1.6×–2.1× 提速**）；
  - c5（`DD=3, fp16`）：同步走 2D-Tile，预计 `267 µs → ~150–190 µs`（**1.4×–1.8× 提速**）；
  - 代码体积与 `v940` 相当（`~137 KB`），µs 四格与 c6 不受代码膨胀反噬。
- **预登记判据**：
  - 成功：8/8 Pass 且 c4 `< 450 µs` 或 c5 `< 210 µs` ⇒ 证明 2D-Tile + `Brcb` + 64-bit `ctzll` 算法族成立，下一步立即推广到 `RadiusGridScan`（攻克 c6 `385 µs` 与 c3 `69.7 µs`）并叠加 `v1720` 的 Q=8 向量落盘。
  - 反证：若 c4/c5 变慢 ⇒ 说明 `Brcb` 或 2048-lane `Sub/Mul` 在真机上有未预见的同步/标量回读代价，需测单步 `Brcb` 价。

## 5. 本地门禁结果

- `_suite_vec.py`：29/29 PASS
- `_suite_cells.py`：8/8 PASS
- `_suite_seg.py`：13/13 PASS
- `_golden_cmp.py v940-c2vec v1730-q32p64-cells`：8/8 逐字节相同
- `v1032_pc.py 40`：8/8 PASS
- `v1720_sparse_gate.py --ref=v940-c2vec --bn=40`：5/5 PASS（覆盖 c4 `h≈37 < k=64`、`ignSame`、零命中、c5 `D=3 fp16`、稠密）
- `host_syntax_check.py`：PASS
- `_prefire_check.py --parent=ops\radius\v940-c2vec`：0 err / 0 warn PASS
