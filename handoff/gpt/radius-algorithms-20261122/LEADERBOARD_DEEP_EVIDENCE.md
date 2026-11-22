# Deep evidence review: leaderboard single-digit small cases

Date: 2026-11-22

This is a second-pass evidence review after repository archaeology. It narrows the earlier hypothesis list using actual repository records. It does not claim access to the leaderboard implementation.

## 1. Hardest direct evidence

### 1.1 A fast number can be wrong

The historical record for v299 reports TP1 Pass at 65.111 us, then TP2 WA at 11.000 us with precision 0.18125. The repository explicitly warns that low TP2 time is compatible with wrong or incomplete output. Therefore “single-digit/low-us” is not a performance target until exact OUTBIN, canaries, and complete output visibility are proven.

This directly raises H4 from a generic possibility to a first-class gate.

### 1.2 Current route for large judge-like shapes is actually GridScan

The devlab route forcing record compares automatic, forced-gating, forced-grid, and forced-reverse-scan arms on D=3 shapes:
- n=20000,m=4096,fp32: automatic 571 us, forced grid 568 us;
- n=60000,m=4096,fp16: automatic 1314 us, forced grid 1315 us;
- n=8000,m=4096,fp32: automatic 340 us, forced grid 336 us.

The repository conclusion is automatic == GridScan within about 1%. This rejects the idea that the measured large-case baseline secretly uses the reverse-scan or gating arm.

### 1.3 Dtype parity rejects a simple GM-bandwidth explanation

For the same n,m, changing fp32 to fp16 halves coordinate bytes but changes time by only +0.4% and +1.8% in the recorded pairs. This is strong evidence against “the missing 13x is simply fewer bytes or less GM traffic.” It points toward instruction/route work, but not yet to a specific optimization.

The repository later invalidates one cycle-per-pair calculation because a diagnostic arm contained a black-hole cost. Keep the dtype observation; discard that contaminated absolute roofline arithmetic.

### 1.4 The entry diagnostic is not a clean kernel-body decomposition

ENTRY_DECOMP reports:
- first-line/early-return and GridScan-entry measurements around the same 15-us scale;
- tabonly around +10 us at ntab=1024 in that probe;
- repeatability on the microsecond cells of roughly ±3.5 us, with some 5–9 us swings;
- a device floor around 3 us in the shared machine.

Later v540-plane A/B deleted the whole ix table for n=1024 and replaced it with strided DMA. The result was 10.22 -> 13.10 us for that cell, and 12 small fp32 cells summed 271.62 -> 274.36 us. This is a direct negative result against the simple “identity/index table costs 10 us” model. The repository labels the earlier +10.3-us probe as layout/volume tax and closes the table-removal line.

Therefore:
- “there is a fixed per-launch/measurement floor” remains plausible and supported;
- “CreateVecIndex/table construction is the source of the whole floor” is not supported;
- early-return decomposition on microsecond cells is not reliable enough for 1–3-us claims.

### 1.5 Seg instrumentation now has a valid order-control result

The original seg UB-vs-GM single-order result was invalidated by fp16 identical-code arms differing by 24–49 us, showing first-arm cold/TLB/cache contamination. The owner’s later same-binary reverse-order measurement fixed this:
- order 0,4: d0=279.900 us, d4=15.940 us;
- order 4,0: d0=279.940 us, d4=19.980 us;
- d0 differs only 0.04 us; d4 must be quoted as a 16–20-us interval.

This means d0 is usable as a single-arm measurement after calibration, but d4 is not a scalar and must not be used as a precise decomposition.

### 1.6 Small-case layout effects are real and deterministic

The v511-f2cast record is byte-correct and c4 is nearly unchanged, but c7/c8 move by -6.9%/-11.3%, producing almost all of the +0.659 score. The repository attributes this to a deterministic binary/layout response, not per-run lottery. This makes “different compiled binary/layout” a concrete H6 mechanism for microsecond cells, although it does not explain the large c4/c5/c6 gap.

## 2. Revised hypothesis ranking

### P0: measurement and correctness mismatch

Before looking for an algorithmic trick, prove that the leaderboard number includes the same scope and complete output. The v299 11-us WA is a standing counterexample. Required artifacts: event scope, synchronization point, output copy/visibility, exact OUTBIN, canaries, and full row coverage.

### P1: different shape-gated route or different input view

The current large-case automatic route is GridScan, but the leaderboard small case may have a different route. We have not observed its shape or hidden attributes. Also, historical TP2 analysis shows that Host/tiling/input-view, output-slot visibility, and algorithm semantics can coexist. A score aggregate cannot recover N/M/D/K, ptr batches, or ignoreSame.

### P2: deterministic binary/layout specialization

c7/c8 evidence proves harmless binary perturbations can move microsecond cells substantially. A fixed-shape template, different block/object layout, or alternate compiler lowering could plausibly matter. This is a route/compiler hypothesis, not yet a measured leaderboard fact.

### P3: reuse/cache/warm state

Still plausible, but no direct leaderboard evidence. It must be tested by cold process, warm repetitions, address changes, shape changes, and randomized order.

### P4: table/CreateVecIndex substitution

Still worth one isolated real-device A/B because it is the only clean remaining source-level variable already documented. But v540 makes it unlikely to account for the full single-digit gap. It must be run only after route/timing fingerprinting.

### Closed or downgraded

- “Just remove output writes”: devlab TP1-sized probe measured only about 4.5%, and the larger blocked-path write estimate was too small for the score target. Keep a correctness gate, but not primary.
- “Replace GridScan with reverse/gating arm”: direct forced-route tests show those arms 30–60x slower on representative large shapes.
- “Delete ix table and win 10 us”: v540 negative A/B closes this simple model.
- “One order-only seg result proves UB is slower”: invalidated by cold-arm contamination; owner reverse-order calibration supersedes it.
- “c4 8-cycle/pair” from the old m<512 probe: explicitly revoked because v536/v537 forgot to write tiling->spin.

## 3. What a real single-digit result would have to look like

At least one of these must be observed in an exact, byte-correct run:

1. Device event itself is <10 us and route fingerprint differs from current GridScan/seg.
2. Device event is <10 us only after warm-up or fixed addresses, proving reuse.
3. Device event is <10 us but synchronized end-to-end time is not, proving timing-scope mismatch.
4. Full output is not produced or not made visible, which makes the result invalid rather than an optimization.
5. A different binary/toolchain/layout produces a repeatable c7/c8-style improvement and survives source/object hashes and exact output checks.

Without one of these observations, “榜一的技巧” remains unlocalized.

## 4. Exact next experiment, not a broad wish list

Run one genuinely small case and one calibrated seg case with a single binary:

1. Fresh process, one call; then warm 10 and 50 calls.
2. Same shape, fresh input/output/workspace addresses.
3. Device event, host unsynchronized, host synchronized, and output-visible end-to-end timing.
4. Dump host tiling, blockDim/gridDim, route/branch, first GM read, first barrier, object SHA256, compiler flags, and GM read/write bytes.
5. Check exact OUTBIN and canaries after every arm.
6. Repeat in both arm orders with two non-timed warmups.
7. Change one shape dimension across each route boundary.
8. Only then run v358 CreateVecIndex A/B with all other fields unchanged.

### Stop rules

- If event <10 us but output is incomplete or any canary changes: mark invalid and stop optimizing it.
- If event and end-to-end are both >=16–20 us with the same route fingerprint: stop blaming a missing instruction; the leaderboard uses another route, scope, or environment.
- If changing address/process/shape removes the gain: classify as reuse, not general algorithmic speedup.
- If CreateVecIndex changes neither paired median nor fingerprint: close that hypothesis and return to route/compiler work.

## 5. Evidence boundaries

The repository does not contain the leaderboard implementation or a direct single-digit, byte-correct leaderboard trace. No claim here is a measured leaderboard result. The strongest present result is negative: several attractive explanations are now ruled out or downgraded, and any remaining claim must survive the route/timing/correctness fingerprint above.
