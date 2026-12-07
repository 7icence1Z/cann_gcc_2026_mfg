# v1830-c3bin pre-registration arithmetic

| item | value | source |
|---|---|---|
| c3 baseline (v1791) | **71.541 us** | sid `6b09740885ad43bbe08b4efc`, 8/8 Pass |
| judge freq | 1803 cycle/us | repo constant |
| cores / m / n / k | 40 / 1792 / 20480 / 64 | assigned brief |
| queries per core | 44.80 | m/cores |
| baseline cycles/core | 128988.4 | 71.541 us x 1803 |
| baseline cycles/query | **2879.2** | /qpc |
| effective rho (point-pair) | 0.1406 cycle | baseline_cyc_q / n |
| F (cells arm per-query) | **1400 cycle** | v725 NOTES varA, fit from c5 |

## T_arm(cells) = F + n*(cells + 6m/cells)/m   [v725 formula, verbatim]

| cells | build term cycle/q | T_arm cycle/q | T_arm us | vs baseline |
|---|---|---|---|---|
| 16 | 7863 | 9263 | **230.2** | +221.7% |
| 32 | 4206 | 5606 | **139.3** | +94.7% |
| 40 | 3529 | 4929 | **122.5** | +71.2% |
| 64 | 2651 | 4051 | **100.7** | +40.7% |
| 80 | 2450 | 3850 | **95.7** | +33.7% |
| 104 | 2370 | 3770 | **93.7** | +30.9% |
| 128 | 2423 | 3823 | **95.0** | +32.8% |
| 192 | 2834 | 4234 | **105.2** | +47.1% |
| 256 | 3406 | 4806 | **119.4** | +66.9% |
| 512 | 6091 | 7491 | **186.1** | +160.2% |

`cells* = sqrt(6m) = 103.7` -> minimum over every geometry: **3770 cycle/q = 93.7 us** (+30.9% vs baseline).

## The assigned package: cells = 256 (side = 16), c3

- predicted **4806 cycle/query = 119.4 us** = **+66.9% slower** than 71.541 us
- the judge-measured instance of the same skeleton on c3 (v725, n>=12288 gate) is **161.896 us** = 2.26x baseline; the formula above is *optimistic* by ~1.7x at that point.

## Why the '<=8 vector ops per query' premise does not transfer to c3

- baseline costs 2879 cycle/query for n*rho = 2879 point-pair visits; there is no per-query fixed cost to remove, so the only way to win is to visit fewer point-pairs.
- any candidate-list (cells/bin) machine REPLACES that with F = 1400 cycle/query, i.e. 49% of the whole baseline budget, before a single candidate is tested.
- c3 has only 44.8 queries per core, so the build term n*(cells)/m never amortises: it is 2926 cycle/query at cells=256.

## Verdict

`v1830-c3bin` (nc=256 fixed, side=16, routed for c3) is predicted to be a **+67% regression** on all available evidence; do not build/fire. The ordering contract is *not* the blocker (the cells arm builds candidate lists by an in-order slab scan, so hits are already ascending and no sort is needed) -- the blocker is F.

## Two repo facts that change the assigned spec

1. **The ordering contract needs no sort.** The lead's spec assumed hits must be re-sorted
   (16-lane bitonic) because candidates come from up to 9 bins. That is true of a *CSR/table*
   machine, but the cells machine builds each cell's candidate list with an **in-order slab scan**
   (`RadiusCellRows` L1524 -> `RadiusCellGroup` L1678: `for st in 0..n step slab` with `GatherMask`
   compaction) => the compacted candidate array is ascending by global index, and
   `RadiusCellExact`'s `GatherMask` therefore emits hits already in scan order.
   Nothing to sort, no `h`-element network, no `<=12 op` budget problem from a sort.
   (Had the CSR version been built, a 64-lane sort is 21 compare-exchange stages; that alone is
   ~84 narrow ops and would have consumed the entire 8-op budget.)
2. **The 16x16 geometry is already locally green.** `ops/radius/v725x-probe256` (probe package,
   never fired) forces `nc=256` / D=2 `{16,16,1}` and passes `_suite_vec.py` **29/29**
   (its NOTES.md, 2026-11-24 02:24). So `freq[16]`/`cuts[3][16]`/`bin`/`ticket` are self-consistent
   at `width=16`; a new package would not have been buying that information.

## Shape cross-check (independent of the brief)

The assigned brief says c3 is `fp16, D=2, n in [16385,20480]`. `v725-qcells-ngate/NOTES.md` L12
infers the opposite ("c3 is not (fp16,D=2), it is fp32/D=2 like c4/c6, only n is small", n ~= 4700)
from a negative: its `!(FP16 && DD==2)` gate failed to exclude c3.

The arithmetic prefers the brief: with the calibrated effective price `rho = 0.1406 cycle/point-pair`,
`n ~= 4700` would put the baseline at `0.1406*4700 = 661 cycle/query = 16.4 us`, nowhere near the
measured **71.541 us**; `n ~= 20480` gives `2879 cycle/query = 71.5 us`, i.e. exactly the reading.
=> `n ~= 20480` (and the dtype/D question stays open -- it does not change any number above,
because `F` and the build term are dtype-independent).

If `n` were 4700 the arm would be *strictly worse*: the baseline shrinks 4.3x while `F = 1400`
does not move at all.

## What would actually beat 71.541 us on c3

Only two shapes of change survive this arithmetic:

* **cut `F`** (per-query 2x `PipeBarrier<PIPE_ALL>` + one `GatherMask` + per-hit `GetValue` V->S +
  2 scalar GM stores). `F` is 48.6% of the whole baseline budget. But note the *ceiling* first:
  the build term's minimum over all geometries is `2*sqrt(6m)*n/m = 2377 cycle/query = 59.1 us`,
  so **even with `F = 0` the best cells machine on c3 is only -17%** (c3 33.8 -> ~40.2 分,
  ~+0.6 均分 by the repo's own 0.037 均分/1% slope), and it is break-even at `F = 502`.
  With the measured `F = 1400` it is +34% at best. => this is not a "geometry" story at all;
  c3 cannot be served by the cells family at the current `F`. (Corrected in place: an earlier
  version of this line said `F < 400` would reach 2.0x -- it cannot, the build term alone is
  2377 = 0.83x baseline.)
* **visit fewer point-pairs without leaving the index-ordered scan** (block-AABB skipping): already
  a closed line (skip rate 0.000, points are spread uniformly).

