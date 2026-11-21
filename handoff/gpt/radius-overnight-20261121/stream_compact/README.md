# Stage C: index-only versus packed sparse compaction
CPU-only independent comparison after the same existing flat lookup; `python3 -B verify_stream.py` needs NumPy and the adjacent handoffs. No CANN executable, benchmark timings, or Judge action.

| Arm | Vector work after mask plane | Scalar reads before iterating live bits |
| --- | --- | --- |
| Walk all | none | N carrier reads |
| Index-only | compare original carrier >1 then stable GatherMask of existing 8j offsets | 2S: selected offset and indexed original carrier |
| Tagged | same compare, add j<<16 into an independent int32 tile, stable GatherMask of tagged words | S: each word supplies both |

N = true valid lanes, S = nonzero masks. Index-only is the first target arm: it uses the existing offset table and avoids new shift/add, tag storage, and carrier-reuse ambiguity. Tagged may beat it only if the S eliminated dependent reads pay for those extra passes and allocations. CPU test compares both streams exactly against scalar order and checks every 16-bit mask at three j values, poisoned live tails, sign-bit masks, sum limits and empty streams. The unchanged FP32 exact box and final residual work are downstream.

In the same synthetic flat-table-eligible r6 sample, compare 228,000 valid records with 8,753 survivors (3.84%). Index-only avoids 210,494 scalar record reads before vector cost. At r30 (42.0% retained) the analogous gain is already down to 36,524. The r100 ordinary and dense-cluster controls retain 97.5–100%, so compaction should not be the default. This census holds owner/tile count fixed and does not model early query retirement, clocks or timing.

Compare on the original carrier before any integer tag addition; a tagged zero with j>0 is no longer 1.0. Pad Compare width only, keep the stable GatherMask valid count true N (never padded), validate returned count <=N, and skip zero-width invocation. Use separate aligned operands and proven producer/consumer waits before reuse; a compacted destination is a full-tile buffer even when only S are live. New packed tags/words/selected-dst can need 24 KiB plus metadata above the live carrier plane; slice liveness must be checked. Explicit sparse/dense negative controls, actual retained order and output, and same-batch A/A are required before target routing. Use only separately authorized hardware.
