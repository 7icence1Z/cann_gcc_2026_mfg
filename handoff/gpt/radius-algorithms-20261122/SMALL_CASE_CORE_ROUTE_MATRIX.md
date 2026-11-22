# Small-case core/route follow-up matrix

Date: 2026-11-22
Branch: dot/radius-algorithms-20261122

## Scope

This handoff turns the 910B observations into an executable follow-up. It does not claim a new operator result or Judge result.

Latest overnight corrections:
- v597 and v598 were not identical host declarations; do not use them as a same-code repeat.
- The empty-kernel multi-process sweep found a floor around 6.3 us with no reliable block-count slope. Retire the earlier 0.121 us/block model and any optimum-core formula derived from it.
- c2/c8 are already near that floor (6.804 / 7.278 us in the corrected report). Core-count work on those cells is low priority.
- The remaining algorithmic opportunity is primarily the W term of c3/c4/c5/c6, not another global small-cell core sweep.

## Valid declaration separation

Keep these comparisons separate:
1. v597 hard cap=20 versus v598 mixed cap branches: declaration effect.
2. v598 versus v600: same declaration comparison; investigate why c4/c5/c6 and c1 still differ.
3. Algorithmic changes: compare only after the declaration and effective execution width are controlled.

## Algorithmic experiment targets

For c2/c8, do not spend another broad core sweep unless a new route changes the work itself. Candidate work-changing routes are:
- query-owner direct top-k with fixed K selection;
- fused distance + selection + writeback;
- shape-gated dispatch with a known-good fallback.

For c3/c4/c5/c6, prioritize algorithms that reduce W:
- hierarchical partial top-k with K, 2K, and 4K partial winners;
- tile reuse and fused distance/select to reduce GM round-trips;
- layout/inline changes only when tied to a measured reduction in the W-like term.

Every candidate requires exact OUTBIN, tie-break preservation, canaries, and synchronized timing.

## Compact return format

For each algorithm and cell report:
`cell, route_id, declaration, effective_width_if_observable, median_us, p90_us, timing_scope, OUTBIN_equal, canary_ok`.

No main update, no Judge submission, and no new branch are implied by this handoff.
