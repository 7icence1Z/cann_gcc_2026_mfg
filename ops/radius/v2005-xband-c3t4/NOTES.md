# v2005-xband-c3t4 — Orthogonal Dual-Breakthrough Combo (c6 1D x-band CSR + c3 T=4 Query-Tile)

## Lineage
- Base: `v2000-c6-tb8` (`op_host/radius.cpp` md5 `c281f275527b9b83538cd82513bfc720`, `radius_tiling.h` `1036a15004028cf2b3069319c56a7618`, `tiling_key_radius.h` `c34c69a6ddb6e9922249c51e8a2a1e88` — all 3 byte-identical).
- Merged orthogonal arms into `op_kernel/radius.cpp` (md5 `5e9e2c09cf9c2a25a81185c2e595d016`, 303 998 B; total 4 files = 320 146 B < 390 KB, LF-only, workspace = 0):
  1. **c6 (`v2001-c6-xband`)**: `RadiusC6XBand<DD, FP16>` — `B=32` 1D x-bucketing CSR with 32 B aligned buckets, `CH=4096` streaming, contiguous narrow-band scan, `j`-ascending first-K restore, `GRP=16` `mkp` compaction. Added `PipeBarrier<PIPE_ALL>()` after `Duplicate(rowI/rowJ)` before scalar `SetValue`.
  2. **c3 (`v2004-c3-tile4`)**: `RadiusC3Tile4<DD, FP16>` — `T=4` query-tile inner loop (`d2b/ttb` 32 KB each, `WSLOT=2048`, total UB `158 272 B <= 188 KB`), merging `Mul/Mul/Add/CompareScalar` across 4 active queries per batch. Added `PipeBarrier<PIPE_V>()` right after `Cast(raw, rawH)` before `GatherMask` deinterleave.
- Why merged: strictly disjoint dispatch domains (`RadiusC6XBand`: `DD==2 && !FP16 && k<=32 && k%8!=0 && n<=8192`; `RadiusC3Tile4`: `DD==2 && k>=64 && k%8==0 && n>=4096 && nq<=32`). Neither touches c1/c2/c4/c5/c7/c8.

## Expected Gains (`[UNVERIFIED]`)
- **c6**: `260.9 µs → ~65–130 µs` (`6.71× → 1.7–3.3×`), `+2.5 ~ +4.5` avg pts.
- **c3**: `73–76 µs → ~45–52 µs` (`2.37× → 1.4–1.6×`), `+1.3 ~ +1.8` avg pts.
- **Combined target**: `35.7–36.3 → ~40–43+` avg pts.
- **Falsification criteria**:
  - `c6 >= 240 µs` → 1D x-band CSR does not beat 512-tier early exit on c6 real density;
  - `c3 >= 60 µs` → `nq > 32` or `o0 & 63 != 0` prevented entry or T=4 overhead negated savings.
- sid: 未发
