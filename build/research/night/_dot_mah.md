# Radius multi-algorithm handoff

Date: 2026-11-22
Branch: `dot/radius-algorithms-20261122`
Base checked before write: `543b3380a401635696f64fe22ac7d5f0932cb13e`

This handoff contains only CPU/semantic research and device-test gates. It is not a Judge candidate and does not claim NPU speed.

## Existing CPU artifacts

The branch already contains independently byte-checked research arms:

- `stream_shim/`: stable index-only stream replay and direct bitmap word walk.
- `inverse_pages/`: aligned paged candidate arena with exact ordered output and fail-closed overflow.
- `inverse_rint/`: signed-boundary/nearest-cell classifier audit.
- `flat_mask/`: one-plane mask representation control.
- `stream_compact/`: stable index-only compaction control.

These preserve ordered first-K semantics in CPU/UBSan tests only. No AscendC intrinsic or device result is implied.

## Algorithm family A: closed window, no ignoreSame

Hypothesis: on a real active multi-batch fallback fixture, the closed x-window may remove work when `ignoreSame=false`, without changing output order.

Oracle A (golden):
1. Find q batch b by `py`.
2. Enumerate only `j in [px[b], px[b+1])`.
3. Keep `d2 <= r2`, in ascending global j.
4. Take first K and fill `(-1,-1)`.

Oracle B must be the proposed kernel path, not a directory-name proxy. Compare every output int64 byte.

Required counterfactual: swap y batch labels while preserving coordinates. Oracle A must change with the closed boundary. A suffix/full-scan implementation must not be called equivalent.

Promotion gate: precision=1.0 on the active fixture and paired device c4 improvement >=5% versus v511, median over >=10 rounds x 30 reps. Otherwise close the line.

## Algorithm family B: cell-list / candidate compression

Use deterministic uniform cells with cell size r. Inspect the query cell and its 3^D neighboring cells. Candidate IDs must be merged by ascending global j before distance filtering and K truncation. Never stop merely because K candidates have been found: a later cell can contain a smaller global j.

CPU gate before any device implementation:
- sparse control: cell_candidates / full_pairs <= 0.20;
- dense control: cell_candidates / full_pairs >= 0.80;
- exact ordered output equals the full-scan oracle.

Device gate:
- sparse active fixture c4 decreases >=30%;
- dense control does not regress by >3%;
- precision remains 1.0.

If candidate count falls but c4 does not, close this line as fixed block/UB overhead.

## Algorithm family C: stable sparse stream

Use the existing `stream_compact/` and `stream_shim/` controls only as a pre-stage. They remove redundant selected-index/scalar carrier traffic while preserving source order. Device work is justified only after family B's candidate census proves sparse occupancy; otherwise the extra mask/compaction traffic is a negative control.

## Entry decomposition package

The overnight v532 instrument is the next measurement, not a speed candidate:

- bit0: skip hit writes;
- bit1: skip empty-slot fill;
- bit2: return immediately after tiling read;
- bit3 proposal: in active `RadiusBucketScan`, return after pass B's barrier and before query loop;
- bit4 proposal: after that arm's first `DataCopy(raw,gx[...])` and matching `WaitFlag<MTE2_V>`; label this `first-F2-load`, not global first GM read.

For bit3/4 use paired medians only. Early-return output hashes and precision are invalid because the driver reuses output memory. First compile/verify diag=0 output byte-for-byte against v511, then measure 0/3/4 on the same binary. Do not submit Judge.

## Closed conclusions

The latest v532 real-device result on the overnight branch measured write-end ceiling about 4.5% (hit writes approximately free; empty-slot fill dominates) and immediate-return savings about 3.06 us in the small cells. Therefore do not spend another iteration on bulk write-back or small-cell algorithm claims before the entry decomposition is measured.
