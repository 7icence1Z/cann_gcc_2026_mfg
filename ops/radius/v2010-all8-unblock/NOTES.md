# v2010-all8-unblock — All-8 Orthogonal Combo (v2006 µs4-fast + v2009 c4/c5 Tb+batchCompare + Unblocked c3 T=4)

## Lineage
- Base: `v2009-us4-cells-tb` (which is based on `v2006-us4-fast` → `v2000-c6-tb8`).
- 3 untouched files byte-identical to `v2000-c6-tb8`:
  - `op_host/radius.cpp` (`13 440 B`, md5 `c281f275527b9b83538cd82513bfc720`)
  - `op_kernel/radius_tiling.h` (`1 562 B`, md5 `1036a15004028cf2b3069319c56a7618`)
  - `op_kernel/tiling_key_radius.h` (`1 146 B`, md5 `c34c69a6ddb6e9922249c51e8a2a1e88`)
- `op_kernel/radius.cpp`: `298 915 B` (md5 `7d848fd8bfd8bb67c322307c095d1edc`), total 4 files = `315 063 B < 390 KB`, LF-only (`\r\n == 0`), `workspace = 0`.

## Three Strictly Orthogonal Speedups
1. **µs4 (`v2006-us4-fast`, `RadiusSmallDirect`)**:
   - Single `DataCopyPad` batch-load of `y` into UB (cuts `nq*D` × 73 cyc GM scalar reads → 7.4 cyc UB reads);
   - Unlocked `batchMask` for all `al % 64 == 0` via `as = align256(al)` (32 B aligned mask slices; fixes `v1998` dead branch on `al = 448`);
   - Batched `ignSame` poison (2 barriers/batch vs `2*nq`);
   - `D == 2` `GatherMask` deinterleave (`D == 3` keeps `Gather`).
2. **c4 / c5 (`v2009-us4-cells-tb`, `RadiusCellExactFast`)**:
   - Reverted `v2003` bucketing (proven negative on judge due to instruction-issue bound);
   - Unlocked `canB` (`Tb` batching + wide tail) for `DD == 3` (c5);
   - Batched `CompareScalar` across `Tb` queries using `as = align256(al)` (32 B aligned mask slices, zero extra `GatherMask`).
3. **c3 (`v2007-c3-anynq` + `diag-c3-73us` 1-line fix, `RadiusC3Tile4`)**:
   - Removed dead `|| a.probe` blocker (`SetTiling` sets `probe = true` on c3 while `!seg` ignores `probe` per L472 — this was the true blocker preventing c3 from ever entering `RadiusC3Tile4` in `v2004/v2005/v2007/v2008`!);
   - Supports `kk >= 8`, `n ∈ [1024, 65536]`, any `nq` via `qchunk = min(32, 2048/kk)`, UB `158 272 B <= 188 KB`.

## Expected Gains (`[UNVERIFIED]`)
- **c1 / c7 / c8**: `-0.4 ~ -0.9 µs` (`+2.0 ~ +3.2` avg pts);
- **c3**: `73.7 → ~50–60 µs` (`+0.8 ~ +1.5` avg pts);
- **c4 / c5**: `-3 ~ -8%` (`+0.3 ~ +0.7` avg pts);
- **c6**: retains `v2008` record `257–260 µs`;
- **Combined target**: `36.62 → 39.5–42.0+` avg pts.
- sid: 未发
