# Large Radius output: roofline and isolated row0 final sink

**No Judge.** This is an off-device verified local diagnostic, not a scored
speedup. It distinguishes steady full-line emission from v382–v384's
per-query, per-input-tile append/tail mechanism. Does not change scanning,
first K, output format, q-group size, query scheduling, or scalar row1 order.

## Bytes and what the numbers do not prove

For E=M×K, contract materializes both int64 rows, including unfilled slots:
16E **logical output bytes**, while input payload is element_size×D×(N+M)
before possible repeated reads. A kernel with ordinary non-preinitialized
output has to logically define every output byte. 16E is not a DDR traffic
lower bound for the timed interval (cache residence, fusion/materialization,
and timer endpoint are unknown), nor "information entropy." Given a query id,
row0 needs only log2(K+1) bits to describe its prefix count; in an unsegmented
ordered scan with h known, row1's h distinct ascending j are encodable in
log2(C(N,h)) bits under the unrestricted subset model. Neither observation
permits compressing the judge's dense int64 contract.

T2 §1's reconstructed dimensions give the following *conditional* payload
rates (16E/t, decimal GB/s), using 11 §3 historical baselines and per-case
best times. Do not treat reconstructed E as independently observed.

| case | E | output MB | v373 | tbest | at v373−24% |
| --- | ---: | ---: | ---: | ---: | ---: |
| c4 | 3.19M | 51.04 | 32.46 | 251.06 | 42.71 |
| c5 | 2.08M | 33.28 | 32.49 | 265.14 | 42.75 |

The matching baseline rates **cannot** confirm the 35.6 cycle/slot law:
those E values were inferred under a writer model. A clean fixed-shape
writer replacement is necessary. c4/c5 at −24% both would add ~0.51
according to the pack's scoring calculation, not a promise from this probe.

## Why this primitive is different

- v372 ran on the segmented path, staging both complete rows before DMA;
  it provides a working call shape, not transferable GridScan performance.
  v382/v383/v384 spliced per-tile partial hit appends and fills, introducing
  alignment, over-write or unknown residual. T2's 64 B diagnostic only tests
  whether full-line isolation fixes that append path.
- New arm removes *only row0* eager GM scalar stores within an owned interior.
  The final count already exists in qct, so reconstruct row0 **once** after
  finished X scanning. Row1 stores and values stay as before. All slots on
  partially covered physical lines (across owner, qbase, or logical-row
  boundary) use only the baseline scalar path. No readback; no eventual
  overwrite assumption; no DMA applies to a partially valid line, regardless
  of how counts cross input tile boundaries.
- Let I=[qbase·K,(qbase+nq)·K)∩[a0,b0). Round endpoints inward to actual
  address mod 64 using o0 low bits; keep only nonempty span. Source is d2
  scratch after its vector lifetime, physical UB offset mod 64 = 0. Each
  chunk at most floor((NB/2)/8)·8 int64 values (8 KiB at NB=2048), with no
  additional allocated UB. Full-pipe fence before reuse; per chunk S→MTE3
  and MTE3→S use the v372 event forms. This uses known API forms, but the
  dead-buffer alias/8 KiB case is untested on CANN here.
- For slot s, let q=floor(s/K), rank=s−qK. In the result row0 is exactly
  q for rank<qct[q], otherwise −1. Substitution is exact even after self
  skip, early K, zero hits, cross-input-tile hits, or r=0. The stage loops
  run-start intervals so there's no extra division per slot. Baseline row0
  writes are suppressed only in the stage footprint, written once. Row1
  current value and ownership checks remain intact. K<64 and misaligned
  8-byte base stay on scalar sink, but identical time is not implied.

## Software verification and how to falsify it

- Pinned v373 kernel MD5 7cb9b829557423c8f0d011d845853aca. Apply diff only
  to a scratch copy using `git apply --check`, or generate with
  `python3 -B build_row0.py /path/to/baseline.cpp /fresh/path/radius.cpp`.
- The pack's sandbox passes 29/29 compiled scalar vs vector A/B. Independent
  `python3 -B audit_output.py` checks 368 ownership layouts, 824,528 deferred
  slots, 9,104 aligned bursts. Includes all eight phases, cores>queries,
  odd K/seams, counts from empty to full, and a group crossing QM=512.
  No CPU model can establish UB alias ordering, caches or device timing.
- One discriminating *local* A/B: exact baseline vs this arm, same shape,
  dtype, blockDim, GM phase and event timing. Use one c4-like and one c5-like
  fixed trace; prioritize observed shapes if available. Include two
  correctness fixtures: dense/full K64 with aligned base (positive coverage),
  and fp16 K65 split-owner/multi-tile hits plus offset/phased base (negative
  regression). Get both complete int64 outputs and canaries first. Any RE or
  mismatch kills this arm before timing. Record actual covered deferred slots
  and burst count by geometry from runtime phase and launch ownership, not
  reconstructed global case estimates.
- Once correctness passes and ≥90% of row0 is moved, do reps×5 interleaved
  on the same device/session and fixed input. ≥10% steady whole-kernel
  reduction on both large fixtures with no regression is evidence that
  writer destination/staging choice matters; not evidence for 35.6 cycles
  or the score gain. <5% or <4 µs positive delta with known coverage closes
  this primitive's large-case priority (5–10% is inconclusive for this gate).
  If coverage is low or shapes lack provenance, do not infer a bottleneck.
  A flat result does not rule out a bandwidth bottleneck or a faster row1
  writer; staging still writes one scalar UB value per deferred slot and
  delayed DMA sacrifices possible hide-under-scan overlap.
