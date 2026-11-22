# Power-of-two core specialization: research candidate (2026-11-22)

## Hypothesis

For GridScan-dominant c4/c5 (m=4096), assign each query to exactly one owner core and keep the complete point scan plus K=64 state on that owner. Specialize the owner count to a small set of powers of two. This preserves output order and avoids cross-core top-K merge. It is different from merely changing blockDim: the query-owner mapping and shape gate must be fixed together.

For c6 or small m, the same mapping may leave cores idle; use a separate point-block owner only if a measured shape gate proves it. Never mix the two mappings in one candidate.

## Evidence and limits

- Existing diagnostics cover caps at 1/4/8/16 cores but do not establish a useful 32/20-core point.
- c4/c5 are GridScan and dtype-insensitive in the latest devlab evidence, so the opportunity is scheduling/ALU utilization, not GM bandwidth.
- The K/ignoreSame/cross-block rules prohibit local top-K plus concatenation. The safe first arm has no cross-core merge.

## One-variable experiment

From a known-pass package, change only the owner count/mapping. Run devlab on c4 20000x4096 fp32, c5 same shape, and c6; test 1/4/8/16 cores, then 32 only if the runtime accepts it. Keep code path, mask, UB offsets, and writes unchanged.

Promote only if c4 and c5 both improve by at least 8% and c6 regresses by no more than 5%. A gain in one cell only is a shape gate, not a general algorithm. Any WA/RE closes the mapping until the exact ownership/output proof is repaired.

This is a research candidate, not a Judge submission.
