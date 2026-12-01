# v2058-t8-halo2d-ycast (T8 Candidate: v2056-csr-halo2d + v2054-us4-ycast, ADW dropped)

- **Parent**: `v2053-t6-combo` (`6b0c8dbf85ad43bbe04420a1`, 8/8 Pass, `37.42`) / `v2057-t7-adw-ycast` (`6b0c9c7a85ad43bbe0662210`, 8/8 Pass, `38.43`)
- **4-file size**: `387,317 B` (< 390 KiB = `399,360 B`, margin `12,043 B`), CRLF=0, `workspace=0`
- **MD5**:
  - `op_host/radius.cpp`: `7183ffb1ed`
  - `op_kernel/radius.cpp`: `a892bcc3b4`
  - `op_kernel/radius_tiling.h`: `1036a15004`
  - `op_kernel/tiling_key_radius.h`: `afada4ae46`
- **Variables (2 orthogonal paths, disjoint functions)**:
  1. **c4 (`RadiusGlobalCSR<2>`) — 2D Halo zero-sort + dynamic `S` partition** (from `v2056-csr-halo2d`):
     - `cB/cE` uses actual cell count `S = (DD == 2) ? gxy : (gx * gy * gz)` instead of static `C`.
     - Padded 2D grid (`gxa = align8(gx+2)`, `gp = gxa*(gy+2) <= 1360`), separable 1D 3x3 convolution via `Gather` (byte offsets `4p`), 9-neighbor scatter into `o0` (`9n` slots, fail-closed if `oTot + 32 > 8*m*k`), Stage 5 uses 3 contiguous `DataCopyPad` + `spOK = true` (zero sort, skips `RadiusSortPoolG`/`RadiusSortCalib`/96-lane sort).
     - All 4 real-HW fixes applied (`B = gHOff + H1` after pass1, `bid == 0` DMA for `gHO/gHC`, `Gather` byte offsets, Stage-4 `u.spB` zeroing avoiding `qAcc` aliasing at `gp = 1360`).
  2. **us4 fp16 (`RadiusSmallDirect`) — Vector `Cast(rawYf, rawYh, CAST_NONE, ynd)`** (from `v2054-us4-ycast`, verified on T7: `c7 7.943 -> 7.427`, `c8 7.200 -> 6.963`).
  3. **c6 (`RadiusUbDirect`)**: Reverted to T6 (`v2053-t6-combo`) — ADW from T7 (`216.3 -> 227.0 us`) dropped.
- **Local 40-thread verification (semantic only, `[UNVERIFIED]` on NPU)**:
  - `build/_prefire_check.py ops/radius/v2058-t8-halo2d-ycast`: `0 err / 0 warn -> RESULT: PASS`.
  - `build/v2058_t8/gate_v2058.py`:
    - `halo2d` (40 threads): `16/16 PASS` (`halo-c4-real` id5=256 `sort32=0`, `halo-c4-gp1360` id5=1022 `sort32=0`, `c5-d3` id5=0 `sort32=4263`, `nofit-n20k-m2k` fail-closed).
    - `c3_fp16` (40 threads): `18/18 PASS` (`A==B` byte-exact, 10 cases `40/40` cores).
    - `us4_69` (`bn=1/20/40`): `69/69 PASS` (`REF==B==T`).
- **Pre-registered verdict criteria**:
  - `c4 < 300 us`: 2D Halo major win; `300..400 us`: partial win (9-write scatter overhead); `>= 420 us`: refuted.
  - `c6`: expect return to `~216 us` after dropping ADW.
  - `c7/c8`: expect retain `~7.4 / ~7.0 us` from y-Cast.
- **sid**: pending T8 submission (`>= 06:23:22 +08:00`).
