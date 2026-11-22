# Algorithm branches from the small-case timing baseline

Date: 2026-11-22
Branch: dot/radius-algorithms-20261122

This note deliberately avoids repeating the owner's core-count and timing-stability work. It turns the current timing pattern into algorithmic hypotheses to test after the baseline is stable.

## Baseline to explain

- Small cells c1/c2/c7/c8 can reach roughly 7–10 us in the favorable 8-core configuration.
- Larger cells c3/c4/c5/c6 remain hundreds of us to milliseconds and are sensitive to B/configuration.
- Therefore a single universal GridScan route is unlikely to explain the leaderboard.

## Algorithm A: query-owner direct top-k for small m

For small m (for example m=20) assign one query or a small query group to each active core. Keep the full candidate scan local to the owner and maintain only K=16 candidates using a fixed-size selection network or bounded heap.

Avoid:
- global candidate materialization;
- a global sort;
- cross-core merge when the query group is already complete;
- generic index-table construction if direct coordinate access is possible.

Correctness gate: compare exact OUTBIN for every query, including ties and equal-distance cases.

## Algorithm B: hierarchical partial top-k for large m

For c3/c4/c5/c6, use two levels:
1. each block scans its candidate tile and emits only K' >= K partial winners;
2. a small merge kernel combines partial winners per query.

K' must be measured, not assumed. Start with K'=K, 2K, and 4K. This limits global traffic while preserving exactness and avoids a full candidate matrix.

## Algorithm C: fused distance + selection

Fuse distance calculation, threshold/selection, and final writeback so intermediate distances do not round-trip through GM. Keep the current precision and tie-breaking semantics unchanged. Compare:
- distance-only + existing select;
- fused distance/select;
- fused select + writeback.

This is an algorithm change, not a blockDim tweak.

## Algorithm D: shape-gated special route

Use a narrow dispatch table keyed by verified shape facts (n, m, K, dtype, and layout):
- small m/K: Algorithm A;
- large m: Algorithm B;
- unsupported shapes: retain known-good GridScan.

Do not dispatch on timing alone. Every gate must be derivable from input metadata and have an exact-output fallback.

## Experiment order

1. Implement a devlab-only direct top-k prototype for the known small c2/c8 shape.
2. Validate byte-identical OUTBIN and canaries before timing.
3. Compare against the same binary/fixture under the owner's core sweep.
4. Only then prototype hierarchical partial top-k for one large cell.
5. Keep CreateVecIndex isolated; do not mix it into the first algorithm comparison.

## Stop conditions

- Any output mismatch, tie-break change, or canary failure closes the route.
- If the direct route helps only one cell, retain it as a per-cell dispatch, not a global replacement.
- If the route's speedup disappears under isolated synchronized timing, classify it as accounting contamination.
