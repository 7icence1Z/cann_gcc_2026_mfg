# v2110-combo-us4-c6-runmerge (T28)

## Lineage
- Base: `ops/radius/v2104-combo-c3c6-csr` (T27 sid `6b0d696185ad43bbe0b9ed0b`, 8/8 Pass, avg 38.532)
- Merged orthogonal diffs:
  1. `v2107-us4-d3mask-tb8` (US4 thin path: `DD==3` period-3 `GatherMask` deinterleave + `Tb` cap 4->8 + `tvBy==1` guard)
  2. `v2108-c6-csr-unlock` (c6 `kS` CSR unlock: `k in {8,16,24}`, `n in [640, 8192]`, `m <= 163840`, with host outer `n >= (kS_h ? 640 : 1024)` alignment fix)
  3. `v2106-csr-runmerge-firstk` (3D CSR contiguous-run pool load merge `sRunSt/sRunCnt` + calibrated hierarchical first-K compaction, with per-query `u.tmp` pre-fill fix before fallback `GatherMask`)

## Upload Package Check
- `op_host/radius.cpp`: 25,414 B, md5 `c79cf0cc8fcb`, CR=0
- `op_kernel/radius_tiling.h`: 1,562 B, md5 `1036a1500402`, CR=0
- `op_kernel/radius.cpp`: 285,273 B, md5 `cb6d949a6c4c`, CR=0
- `op_kernel/tiling_key_radius.h`: 3,430 B, md5 `afada4ae46bf`, CR=0
- Total: 315,679 B (< 399,360 B), workspace = 0, LF-only.

## Local Verification (Semantic Only, [UNVERIFIED] for NPU timing)
- `build/_prefire_check.py ops/radius/v2110-combo-us4-c6-runmerge`: PASS (0 err, 0 warn)
- `build/v2110_verify.py` Part 1 (US4 thin path, `bn=40`): 4/4 PASS (`c1-d3-k32-f32`, `c7-d3-k32-f16`, `c1-d3-k64-ign`, `d2-k32-f32`, all `cmp=0`, `ok=40`)
- `build/v2110_verify.py` Part 2 (40-thread true-sync CSR, `bn=40`): 7/7 `A==B: True`, `ok=40/40`, `nqsum==m`, `unw=0/0`, `viol=0`, `bad_aln=0` across `c6-n640-k8` (Gs=8/Cp=64), `c6-n4k-k16` (Gs=32/Cp=1024), `c6-n4k-k24` (Gs=32/Cp=1024), `c5-d3-sparse`, `c5-d3-dense`, `c4-d2-k64`, `c3-f16-k32`.
- Note on fixed bug caught during combo verification: in `v2106` first-K fallback (`fk && nhx < kk`), `u.tmp` was pre-filled with `-1.0f` only once per batch, so a second fallback query in the same batch with fewer hits read stale values from the first fallback query; fixed by pre-filling `u.tmp` with `-1.0f` + `PipeBarrier<PIPE_V>()` before each fallback `GatherMask`.

## Expected Gains ([UNVERIFIED])
- c1/c7: US4 thin path `D=3` period-3 `GatherMask` + `Tb=8` reduces deinterleave and loop overhead.
- c6: unlocks `kS` (`k in {8,16,24}`) into 40-core CSR.
- c5: contiguous-run pool load merge + hierarchical first-K compaction.

## Submission
- T28 sid: `6b0dab8b85ad43bbe08b9c92` (2026-12-01 00:59:55+08:00, **8/8 Pass**, avg **36.28** vs v2104 38.532 / v2102 39.060)
- Per-case [REAL]: `[7.837, 6.823, 75.596, 447.254, 205.551, 223.546, 7.990, 7.270]` us
- vs v2104 `[6.940, 6.770, 71.575, 447.125, 199.641, 218.748, 7.393, 7.027]` us:
  - **c1 +0.897 us (+12.9%), c7 +0.597 us (+8.1%)**: `v2107` D=3 `GatherMask` (building 3 period-3 masks `dmsk` in UB + 3 `GatherMask` calls) is SLOWER than v2104's `ix`+`Gather` on small N! **REVERT v2107!**
  - **c3 +4.02 us (+5.6%), c5 +5.91 us (+3.0%), c6 +4.80 us (+2.2%)**: `v2106` run-merge / first-K fallback + extra code caused net regression on c3/c5/c6; and `v2108` `kS` (`k in {8,16,24}`) did NOT trigger on c6 (c6 stayed at 223.5 us -> c6 must have `k < 8` like `k=3/5/7`, or `n < 640`, or `m > 163840`!). **REVERT v2106 & v2108!**
- **Decision**: Revert base for T29 back to **`v2102-c3-csr-unlock`** (best 39.060) or `v2104-combo-c3c6-csr` (c4 447.1 / c5 199.6 / c6 218.7).
