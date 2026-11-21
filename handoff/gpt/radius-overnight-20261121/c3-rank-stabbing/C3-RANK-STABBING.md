# c3: point-driven, owner-local rank stabbing

**Different algorithm; conditional candidate only.** Reverse the scan: build a small index of the queries, then visit reference points once in original j order. Do not build a reference index, group queries into shared boxes, or merge sorted reference hits. Keep v464's distance expression, output ownership, and burst writer fixed on any future port. Only the single-batch finite FP16/D2 arm with positive normal r² is modeled; everything else uses baseline.

For a resident X tile, transform each binary16 coordinate word into monotonically ordered integer rank (negative bitwise complement, nonnegative flips sign bit). Use min/max of actual points per axis and a power-of-two shift to assign up to 32 bins per axis. The inverse transform supplies the finite extremal represented coordinate in each bin. A query enters that bin's 64-bit query mask only if its nearest endpoint distance, computed with the same rounded subtract and square, passes r². If the two endpoint differences straddle zero, its axis lower bound is zero. A true full-vector hit must pass both necessary axis tests because original FP32 left-to-right sum of nonnegative terms cannot be below either term. Thus the intersection of two lookup masks contains every true pair. Bin mapping never relies on approximate y±r or reinterprets NaN; exact FP32 distance is evaluated on each resulting pair. Keep ascending original j, skip global self, and preserve both rows and padding.

Two independent execution policies in the model:
- Scan X in 256-point stripes, append candidates per query in original j, run exact stages on each nonempty list, retire K-saturated queries only at stripe boundaries.
- **Cap128**: one list per query per resident tile, 128 tile-local uint16 IDs. On 129th candidate invalidate the provisional list before writing any outputs, disable that query from further routing, and run original dense math for that query only. Others receive one exact scan on their stable list. Current CPU stages charge 64-lane padding, not ideal candidate counts. Cap64 is a negative control for the cost of frequent overflow.

## Reproduce (CPU, not a device speed measurement)

`python -B prototype.py` (NumPy). 54 fixtures: independent per-query oracle plus three variants yield identical complete two-row output. Cases include reference width 129, seam at 2047/2048/2049, multi-tile 5800 and 8193, nonfinite/r=0 exact fallback, highly filled and sparse cases, and an owner with one part deliberately overflowing. The 5800 line uses 240 synthetic queries over eight 30-query owners, for a transparent max-owner comparison, not reconstructed hidden data.

| 5800 fixture | Old max padded exact lanes | Cap128 max padded exact lanes | Illustrative charged Cap128 / old |
|---|---:|---:|---:|
| sparse | 174720 | 32128 | 61.9% |
| mid | 174720 | 73536 | 89.4% |
| wide uniform | 77824 | 72064 | 161.1% |
| late fill | 174720 | 20160 | 49.1% |
| explicit mixed overflow | 148288 | 49536 | 83.2% |
| dense | 61440 | 61440 | 135.6% (fixed stripes control 61.3%) |

Charged proxy on each owner, then max: padded exact + 4×point routing probes + 2×rank records + 2×candidate events + extent scalar-comps proxy + 3×axis-bin/query tests. These weights are illustrative, not device rates, and do not include gather traffic, output, synchronization or dispatch. Preserve the independent execution policies; do not report a cherry-picked best policy for every input. This c3 score gate on v464 is 71.280→≤63.931 µs (same stored tbest), not a promise the row above achieves it. For the sparse weighted .619 proxy, ≥27.1% of baseline time must actually scale with the priced work even if no other costs are added.

## Device gate

Q64 × 128 × 2 B = 16 KiB list IDs; two 32×u64 tables = 512 B. If rank pairs are fully materialized (two uint16 per X) add 8 KiB for NB2048, plus 1.5 KiB minimum for one prepared exact candidate batch of coordinates and original indices. With nominal c3 v464 burst buffers this is about 174.5 kB before remaining alignments/counters, not a verified UB layout. Tail clips during exact Gather must be retained.

Admission cost and worst critical owner decide this family, not semantic passes. On already-authorized representative workloads, tally actual owner budgets, fallback rate and original output. First compare cap128 vs exact v464, same owner/fixture, as a CPU decision only. If populated lists are mostly full, or charged scenario has no margin, stop there. No NPU or contest slot authorized or used; a target port must first price bitset OR/bit enumeration and stable small gathers in real A/B rather than assume scalar lookups are as cheap as old vector lanes. If exact fallback can be frequent, require a conservative pre-admission policy with no new output writes, or keep generic dispatch off.
