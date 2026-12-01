# v2053-t6-combo — T6 Disjoint 3-Front Combo (c3 FP16 + c6 rowI Template + c4/c5 CSR TOP-1/2)

- **Parent**: `ops/radius/v2045-csr-v4` (verified 8/8 Pass, 37.70, sid `6b0c72ff85ad43bbe004904e`)
- **Non-kernel files**: bit-identical to `v2045-csr-v4` (`workspace=0`).
- **Disjoint merged modules** (verified 0 overlapping hunks against `v2045-csr-v4`):
  1. `v2047-c3-fp16`: `RadiusTile4Scan<2, true>` FP16 coarse superset (`hR2Hi = half(r^2 * 1.02)`, `r2LoBits = bits(half(r^2 * 0.98))`) + FP32 exact verification (`RadiusBandHit<2>`) for `r in [0.01, 100.0]`. Targets c3 (`71.5 -> ~48 us`, `[UNVERIFIED]`).
  2. `v2052-c6-tmpl`: `RadiusUbDirect` constant `rowI` template (`tmpl`, 2048 B UB, `uEndT=185856 <= 192512`) replacing per-query `Duplicate(rowI)` + redundant end-of-batch `PIPE_ALL`. Targets c6 (`236 -> ~198 us`, `[UNVERIFIED]`).
  3. `v2051-csr-top12`: `RadiusGlobalCSR` TOP-1a (Stage 6 per-batch `V_S`), TOP-1b (Stage 5 `spOK` per-batch `V_S`), TOP-2 (`qn<8 && al64>=512 && !ignSame` 96-lane per-query `Sort32+MrgSort` with `nhx>96` fail-closed fallback). Zero extra UB (`DD=2: 188928 B`, `DD=3: 171520 B`). Targets c4 (`446 -> ~365 us`) and c5 (`202 -> ~120-165 us`, `[UNVERIFIED]`).
- **Pre-registered falsification**:
  - c3 >= 66 us -> FP16 chain did not yield expected speedup in Tile4Scan.
  - c6 >= 225 us -> per-query `Duplicate(rowI)` was hidden by pipeline.
  - c4 >= 425 us -> CSR P5/P6 `V_S` batching yielded <5%.
  - c5 >= 195 us -> c5 either did not hit `qsArm` (`qn<8`) or `nhx>96` fell back.
- **sid**: pending submission (T6).
