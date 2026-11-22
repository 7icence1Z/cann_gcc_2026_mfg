# Small-case core/route follow-up matrix

Date: 2026-11-22
Branch: dot/radius-algorithms-20261122

## Scope

This handoff turns the latest 910B observations into one executable follow-up. It does not claim a new operator result or Judge result.

Observed hardware points from owner:
- empty-kernel calibration: 48 blockDim = 9.250 us; 1 core = 3.547 us
- full-path candidate: 8 core, tc2 = 8.49 us
- full-path candidate: tc8 = 9.40 us, presumed same 8-core protocol

The last two must be rechecked with the same fixture, timing scope, warm/cold state, repetition count, and OUTBIN/canary check before being treated as final.

## Experiment A: core-count sweep

Keep binary, input bytes, shape, workspace, launch order, and output comparison fixed. Sweep:
`core_count in {1,2,4,8,16,32,48}`

For each c2/c4/c5/c6:
1. discard a fixed warm-up prefix;
2. collect at least 10 groups x 50 repetitions, preserving pair order and recording reverse-order repeats;
3. report median and a robust spread, not the best run;
4. record host wall time and device/event time separately if available;
5. compare OUTBIN byte-for-byte and run canaries/guard regions.

Do not rank a route unless correctness is unchanged.

## Experiment B: route classification

For every candidate winner record:
- blockDim/core count and grid/tiling fields;
- first global-memory read and output-write range;
- whether a cross-core reduction/barrier occurs;
- selected kernel/branch and compile flags;
- cold versus warm timing;
- whether the timing includes launch, synchronization, or only device execution.

## Decision rules

- If c2 and c8 both have stable single-digit minima at the same low core count, prioritize a per-cell route table.
- If only c2 wins, do not generalize to c4/c5/c6.
- If host and device scopes disagree materially, classify the result as timing-boundary evidence, not operator speedup.
- If OUTBIN/canary differs, classify as invalid even if timing improves.
- If the optimum moves with input address or order, investigate cache/TLB/reuse before changing arithmetic.
- Only after this fingerprint is stable should CreateVecIndex be isolated as a single-variable A/B.

## Immediate deliverable

The next hardware return should be a compact table with rows c2/c4/c5/c6 and columns:
`core_count, median_us, spread_us, timing_scope, warm/cold, OUTBIN_equal, canary_ok, route_id`.

No main update, no Judge submission, and no new branch are implied by this handoff.
