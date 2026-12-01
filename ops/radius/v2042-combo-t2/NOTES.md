# v2042-combo-t2 (T2 Grand Combo: c6 UbXBand + c3 Tile4 Batch + us4/c2 Slim)

- **Parent**: `v2032b-csr-sortpool-fix` (sid `6b0c38fe85ad43bbe057f254`, 8/8 Pass, 37.89)
- **Merged Disjoint Fronts** (zero overlapping code hunks, `op_host/radius.cpp` & `tiling_key` & `radius_tiling.h` byte-identical to `v2032b`):
  1. **c6 (`v2036-c6-ubxband`)**: `RadiusC6UbXBand` — 1D x-bucket UB-CSR (`nb <= 32`, `CP + 64 <= 8640`, UB peak 180,864 B <= 188 KB), 64-lane aligned `CompareScalar`, merged 3-bucket contiguous scan + 3-way merge of bucket-local ascending `j`.
  2. **c3 (`v2039-c3-fast`)**: `RadiusTile4Scan` — expand `sel` to `4*NB`, issue `na <= 4` independent `GatherMask` ops followed by 1× `HardEvent::V_S` instead of per-query `PipeBarrier<PIPE_ALL>()`.
  3. **c1/c2/c7/c8 (`v2040-us4-slim` incl. `v2035`)**: `RadiusSmallDirectSeg` for multi-batch fp32 (`c2`) + `RadiusSmallDirect` S1–S5 slimming (−4 `PIPE_ALL`, `V_MTE3`/`MTE3_V` DMA overlap, 5× int64 div → 2× uint32 div + bitmask).
- **Status**: `[UNVERIFIED]` on judge until submitted at T2 (>= 01:23 +08:00).
- **Local Gates**: `_prefire_check`, `host_syntax_check`, `test_ubxband40.py`, `test_c3_bn40.py`, `suite_us4_sort.py`, `suite_seg_sort.py`, `suite_stub.py`.
