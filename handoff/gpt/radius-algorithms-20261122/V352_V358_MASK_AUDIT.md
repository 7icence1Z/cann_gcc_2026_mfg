# v352 -> v358 mask-compaction audit (2026-11-22)

## Decision

The historical result is not evidence that the mask-word algorithm was semantically wrong. It is a controlled split:

- v352-maskword / v355-mkword-novec removed both GatherMask and CreateVecIndex, then scanned the uint32 mask words in scalar code. v355 is recorded as 8/8 Pass, with c3 13.24x faster than its preceding baseline.
- v358-gmask restored GatherMask only, while keeping CreateVecIndex absent and the UB layout unchanged. It is recorded as 8/8 Pass and improved c4/c5 from 3747/2598 us to 1569/1022 us (2.39x/2.54x).

Therefore the revert was a performance reversion, not a correctness reversion. GatherMask is exonerated by the v358 result; the earlier 507035 failures were caused by the combined GatherMask + CreateVecIndex shape, or by their interaction.

## What this closes

1. Do not spend a Judge shot re-testing the old scalar mask-word sweep as a c4/c5 speed candidate: the recorded controlled A/B already shows it loses to GatherMask by 2.4--2.5x on the dense arm.
2. Do not claim that GatherMask itself is a runtime-error mechanism: v358 is the direct counterexample.
3. Do not infer that CreateVecIndex is proven guilty in isolation. It is only the remaining suspect after v358; isolation still requires a no-other-change arm.

## Next falsifiable arm

If a real-device slot is available, the only worthwhile follow-up is a single-variable CreateVecIndex isolation:
- start from the known-pass v358 shape;
- replace only the existing scalar identity-table fill with the exact CreateVecIndex call form used by the historical failing arm;
- keep GatherMask, mask type, UB offsets, query order, and output writes byte-identical.

判定:
- 507035/RE => CreateVecIndex (or its exact argument/layout) is convicted; close this API.
- 8/8 Pass and c4/c5 materially lower => identity-table creation is the remaining fixed cost; retain only with measured dense-arm gain.
- 8/8 Pass but no c4/c5 gain => table construction is not on the critical path; close the line.
- WA => table order/layout mismatch; do not infer API cost.

This document is an audit artifact only; it is not a Judge candidate.
