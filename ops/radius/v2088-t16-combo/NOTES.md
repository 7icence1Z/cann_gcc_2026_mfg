# v2088-t16-combo (T16 Clean Combo)

- **sid**: `6b0d02d185ad43bbe0714e63` (submitted 2026-11-30 13:00 +08:00)
- **parent**: `ops/radius/v2072-t11-combo` (`op_kernel/radius.cpp` md5 `1337561687c5`, `op_host/radius.cpp` md5 `44e286f74326`)
- **child**: `ops/radius/v2088-t16-combo` (`op_kernel/radius.cpp` md5 `7023b88f630dc0c94793aee00541fde5`, 254,214 B, CRLF=0; 4 upload files total 278,297 B < 399,360 B)
- **clean base note**: Zero bytes inherited from `v2083-us4-slim` (which TLE'd on c2 due to `tvBx >= 1u` + event-flag changes). `RadiusSmallDirect` and `fastOK` (`tvBx == 1u`) are byte-identical to `v2072-t11-combo`.

## Orthogonal Changes Combined
1. **c6 (`RadiusUbDirect<2, false>`, L2885–L2979, from `v2085-c6-pfx256`)**:
   - Prefix early-exit window `B1: 512 -> 256` and batch width `TB: 8 -> 16` (`16 * 256 = 4096` fits existing `d2b`/`ttb`/`mkb8`, zero extra UB).
   - Cuts 512-bit `GatherMask` and per-group V→S overhead on dense c6 queries.
2. **c4 (`RadiusGlobalCSR` Stage 5, from `v2087-c4c5-o1s2`)**:
   - Query-lane batching width `TbB: 4 -> 8`, plus tail batch `nb = min(qm - q, TbB)` instead of dropping to 1.
3. **c4/c5 (`RadiusGlobalCSR` Stage 5, from `v2084-c4c5-batch`)**:
   - Batched `nh` drain: issue all `nb` `GatherMask` calls into disjoint `u.hits[tq * as]` segments (1 KB aligned), then a single `PipeBarrier<PIPE_ALL>()` per batch instead of per-query `PIPE_ALL`.

## Local Gates (Semantics Only, `[UNVERIFIED]` for NPU perf)
- `build/_prefire_check.py ops/radius/v2088-t16-combo --parent=ops/radius/v2072-t11-combo`: `RESULT: PASS (0 err / 0 warn)`, diff 95 lines.
- `build/v2088_gate/gate_v2088_csr.py`: 160/160 prefix unit PASS; 34/34 40-thread true-sync CSR cases PASS (`A==B: True`, `ok=40/40`, `Σ(nb-1) = 171,030`, 26/27 active batching).
- `build/v2088_gate/gate_v2088_c6.py`: 84/84 cases (`bn=1, 40, 20`) PASS (`B≡G`, `B≡A`, `fastMask` active 9,843 queries, all out-of-gate fail-closed).

## Pre-registered Criteria (`[UNVERIFIED]`)
- **c6**: `<145 µs` exceed / `145–170 µs` hit / `170–200 µs` partial / `>=200 µs` falsified.
- **c4**: `<420 µs` hit / `>445 µs` regress.
- **c1/c2/c7/c8**: unchanged vs `v2072-t11-combo` (within window noise).

## Judge Result (`[REAL PLATFORM]`, 2026-11-30T05:00:01Z)
- **Verdict**: **8/8 Pass**, **38.41** pts (live `tbest`: `5.130 / 4.477 / 32.367 / 82.826 / 67.390 / 34.024 / 5.197 / 4.660`, note `tbest_c6` dropped `35.668 -> 34.024`).
- **Per-case µs**: `c1 7.123 / c2 6.570 / c3 67.269 / c4 452.465 / c5 206.611 / c6 292.998 / c7 7.317 / c8 7.097`.
- **vs `v2072-t11-combo` (`7.590 / 7.023 / 68.721 / 439.072 / 199.451 / 218.551 / 7.763 / 7.487`)**:
  - **c6 FALSIFIED (+74.4 µs, +34.1% regression)**: `B1: 512 -> 256` + `TB: 8 -> 16` caused massive fallback to slow full-scan path because `c6` is sparse enough that prefix 256 does not reach `k` (or `B1=256` doubles prefix loop/fallback). **Revert `v2085` immediately.**
  - **c4/c5 FALSIFIED (+13.4 µs / +7.2 µs regression)**: `TbB=8` + `nh` drain batching regressed c4 (`439.07 -> 452.47`) and c5 (`199.45 -> 206.61`). **Revert `v2087` + `v2084`.**
  - **c1/c2/c3/c7/c8**: good window (`c2=6.570`, `c3=67.269`, `c7=7.317`, `c8=7.097`).
- **Decision**: Do **not** fork T17 from `v2088`; fork cleanly from `v2072-t11-combo`.
