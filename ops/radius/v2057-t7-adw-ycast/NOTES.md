# v2057-t7-adw-ycast (T7 Combo: v2055-c6-adw + v2054-us4-ycast)

- **Parent**: `v2053-t6-combo` (`6b0c8dbf85ad43bbe04420a1`, 8/8 Pass, `37.42`)
- **4-file size**: `391,758 B` (< 390 KiB = `399,360 B`, margin `7,602 B`), CRLF=0, `workspace=0`
- **MD5**:
  - `op_host/radius.cpp`: `7183ffb1ed` (unchanged from T6)
  - `op_kernel/radius.cpp`: `f71370ab81`
  - `op_kernel/radius_tiling.h`: `1036a15004` (unchanged)
  - `op_kernel/tiling_key_radius.h`: `afada4ae46` (unchanged)
- **Variables (2 orthogonal paths, disjoint functions)**:
  1. **c6 (`RadiusUbDirect`) — Adaptive Window `Wsel in {64, 128, 256, 512}` + real `AscendC::Brcb`** (from `v2055-c6-adw`):
     - `gb == 0` probes `p64/p128/p256` and locks `wsel` when `pN * 16 >= probed * 15`.
     - Real-HW fix A1: `mkidx`/`mkpad` in unused `uROWB+256/+768` (0 B UB growth, `uEndT = 185,856 B <= 192,512 B`) keeps `GatherMask` `src1Pattern` strictly 32 B aligned for `W < 256` (`Gather` byte offsets `* 4u`).
     - Real-HW fix A2: `PipeBarrier<PIPE_ALL>()` after `GatherMask` in `RadiusAdwHit` before returning `sv >= kk`.
  2. **us4 fp16 (`RadiusSmallDirect`) — Vector `Cast(rawYf, rawYh, CAST_NONE, ynd)`** (from `v2054-us4-ycast`):
     - Replaces per-query scalar `RadiusHalf2Float(rawYu.GetValue(...))` on fp16 `y` with a single vector `Cast` into dead `oRAWH` (0 B UB growth).
- **Local 40-thread verification (semantic only, `[UNVERIFIED]` on NPU)**:
  - `build/_prefire_check.py ops/radius/v2057-t7-adw-ycast`: `0 err / 0 warn -> RESULT: PASS`.
  - `build/v2057_t7/gate_v2057.py`:
    - `c3_fp16` (40 threads): `18/18 PASS` (`A==B` byte-exact, 10 cases `40/40` cores).
    - `c6_adw` (40 threads): `28/28 PASS` + all 4 `Wsel` tiers (`64/128/256/512`) HIT + `A==B` byte-exact + golden.
    - `csr40` (40 threads): `24/24 PASS` (`A==B` byte-exact).
- **Pre-registered verdict criteria**:
  - `c6 <= 150 us`: ADW fully realized; `150..190 us`: partial; `>= 200 us`: probe/overhead refutes ADW.
  - `c7/c8`: expect reduction from fp16 `y` vector `Cast` (exact magnitude `[UNVERIFIED]`).
  - Any WA/RE/CE: immediate rollback/diagnosis.
- **sid**: `6b0c9c7a85ad43bbe0662210` (submitted `2026-11-30 05:43:22 +08:00`, **8/8 Pass**, **38.43** pts):
  - `c1=7.117 (1.39x)` / `c2=6.673 (1.49x)` / `c3=71.618 (2.21x)` / `c4=445.159 (5.37x)` / `c5=200.750 (2.98x)` / `c6=226.974 (6.36x)` / `c7=7.427 (1.43x)` / `c8=6.963 (1.49x)`.
  - Verdict: **us4 y-Cast confirmed win** (`c7 7.943 -> 7.427 (-6.5%)`, `c8 7.200 -> 6.963 (-3.3%)`, `c1 7.473 -> 7.117`, `c2 6.923 -> 6.673`). **c6 ADW refuted** (`216.327 -> 226.974`, +10.6 us; probe overhead / fallback to W=512). Keep y-Cast, drop ADW for T8.
