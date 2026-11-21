# C3 query routing: rank vs full span vs clipped radius bins

Verdict: keep numeric geometry as a workload-conditional research result, not a
device/testing queue entry. Full span wins the ordinary sparse/medium test;
clipped geometry wins medium-radius with outliers but fails on narrow radius
and on multimodal input. There is no one default binning policy here.

## Exactly one variable

From the existing cap128 v1 CPU model, inject a bin builder, keeping the point
traversal, stable candidate lists, dense fallback, active owner stripe, exact
FP32 comparison, ignore-self and full padded output fixed. Compare rank bins,
power-of-two full span, and 30 interior radius bins centered on a fixed nine
point sample plus separately summarized lower and upper exterior bins. Stdlib
and NumPy only. Run `python3 -B numeric_bins.py` in this directory.

For each occupied numeric bin, form the bounds from the actual assigned
points, not the formula's endpoints. These bounds enclose every member even
if encoding rounds across a cell boundary. With monotone rounded subtraction
and squaring, any point's true axis square is at least the nearest endpoint's
axis square (or zero inside); a square strictly above the rounded r² cannot
contribute to a passing nonnegative sum. Empty bins have zero mask. Clamping
precedes narrowing; no nonfinite input reaches the new builder. Fallback
starts with the old output/count and processes the whole tile, not a partial
prefix. Host oracle validates both rows, including ID order and padding.

## Results

42 fixtures, four arms exact against independent dense oracle. Logs show
peak padded distance lanes / planned-work proxy normalized to dense / max
fallback query-tiles per owner (each its own max). The synthetic 5800×240
fixture uses 30 queries/owner and is not a claim about hidden data.

| Geometry case | Rank | Full span | Clipped |
|---|---:|---:|---:|
| sparse | .619 | .561 | 1.413 |
| medium | .894 | .592 | .639 |
| medium + both signed outliers | 1.056 | 1.179 | .640 |
| medium + sampled outliers | .924 | .914 | .629 |
| bimodal | 1.346 | .596 | 1.176 |
| broad | 1.611 | 1.828 | 1.808 |
| late | .491 | .534 | .844 |

Proxy is not cycles: padded lanes + 4 per probe + 2 per rank record + 2 per
candidate event + 1 per range-test count + 3 per query-axis-bin test; numeric
arms add 6 per point for encoding/extrema, clipped adds 8 per sample scalar.
It excludes real queue building/Gather/transition/barrier cost and may
undercharge two-pass irregular min/max. Example medium exact padded lanes:
rank 73536, full span 6336, clipped 8192; two outliers: 104256, 115456, 8192.
At sparse radius, interior coverage is short; exterior bins become huge and
trigger 66 fallback query-tiles (vs 0 full span). There is no device gain
claim and no candidate for blind submission.

## Next gate

Use real legal representative replay, with exact output verification, and
price bin build and candidate emission separately. A stock v464 repeat
c3=72.637 µs needs to reach the held 63.931 µs target (+0.5 vs the first v464)
(~8.71 µs saving). If the local ~24.4 µs scan estimate on that replay transfers
and these changes touch only scan, the new scan including setup has at most
~15.7 µs. Even a uniform .639 proxy gives ~15.6 µs, leaving effectively no
margin; do not promote it without stronger routing/emission evidence.
If peak owner gains disappear after pricing or representative inputs hit
the broad/dense failure regime, stop this implementation, not all algorithms
that reduce the number of distance evaluations.
