# v2008-mega-c3c4c5 — Orthogonal Mega-Combo (c3 T=4 Any-nq + c4/c5 In-UB 1D x-Band CSR + c1/c7/c6 v2000 Base)

## Lineage
- Base: `v2000-c6-tb8` (c1 `7.123-7.500us`, c7 `7.753-7.757us`, c6 `260.913us` — `RadiusC6XBand` from `v2005` REMOVED).
- 3 untouched files byte-identical to `v2000-c6-tb8`:
  - `op_host/radius.cpp` (`13440 B`, md5 `c281f275527b9b83538cd82513bfc720`)
  - `op_kernel/radius_tiling.h` (`1562 B`, md5 `1036a15004028cf2b3069319c56a7618`)
  - `op_kernel/tiling_key_radius.h` (`1146 B`, md5 `c34c69a6ddb6e9922249c51e8a2a1e88`)
- `op_kernel/radius.cpp`: `293 925 B` (md5 `06209588b3ad08b0e4945e12ea93bee6`), total 4 files = `310 073 B < 390 KB`, LF-only, `workspace = 0`.

## Two Strictly Orthogonal Algorithmic Breakthroughs
1. **c3 (`v2007-c3-anynq`)**: `RadiusC3Tile4<DD, FP16>` upgraded with `kk >= 8` (fixing `v2004/v2005` dead gate `kk >= 64` since real c3 has `k <= 32`!), `n ∈ [1024, 65536]`, outer `qchunk = min(32, 2048/kk)` streaming loop, `WSLOT4 = 2048`, UB `158 272 B <= 188 KB`.
2. **c4 / c5 (`v2003-c4c5-xband`)**: `RadiusCellXBandExact<DD>` in-UB 1D x-band query bucketing + `GatherMask` candidate compaction inside `RadiusCellExactFast` (zero extra GM reads, zero new UB = `192 512 B`, preserves exact `j`-ascending order bit-for-bit, cuts scanned lanes to `0.406x` on c4-like and `0.165x` on c5-like).

## Expected Gains (`[UNVERIFIED]`)
- **c1 / c7 / c6**: retain `v2000` records (`7.12-7.50 / 7.75 / 260.9 µs`).
- **c3**: `74.1 µs → ~45–52 µs` (`+1.3 ~ +1.8` avg pts).
- **c4 / c5**: `543 / 218 µs → ~260–320 / ~100–150 µs` (`+2.0 ~ +3.5` avg pts).
- **Combined target**: `36.28 → 40–42+` avg pts.
- sid: 未发
