# Leaderboard small-case investigation

Date: 2026-11-22

## Executive conclusion

A single-digit-microsecond leaderboard result is not explained by deleting a few instructions from the current RadiusGridScan/seg path. The owner's same-binary reverse-order measurement gives the current entry diagnostic (d4) as **16–20 us**, while (d0) is stable at 279.900/279.940 us. Therefore a claimed single-digit result most likely has a different timing boundary, a different route, or a reusable/precomputed state. It must not be compared to the current path until those dimensions are normalized.

This document is a falsifiable investigation plan, not a claim about the leaderboard implementation.

## Evidence already established

- Same binary, same fixture, fp16 D2, N=4097, M=20, K=16, bx=2, by=2, 10 rounds x 50:
  - order 0,4: d0=279.900 us, d4=15.940 us, d0 consistency 50/50.
  - order 4,0: d0=279.940 us, d4=19.980 us, d0 consistency 49/50.
- d0 order difference is 0.04 us, so a single-arm d0 reading is usable.
- d4 is order-sensitive by about 4 us and must be reported as a 16–20 us interval.
- The old ENTRY_DECOMP conclusion (entry ceiling about 16 us) is independently confirmed.
- Current known-pass v358 work has not yet produced an NPU compile/timing for the isolated CreateVecIndex substitution.

## Ranked hypotheses

### H1. Timing boundary or asynchronous accounting

The leaderboard may report a device event interval or kernel-only interval, while our number includes host tiling, launch, queue synchronization, or a return fence.

**Discriminator:** record all of:
1. host wall time, no explicit synchronization;
2. host wall time with an explicit synchronize;
3. device start/end event around the kernel;
4. end-to-end call including output visibility.

If event <10 us but synchronized wall time is 16–20 us or higher, the difference is accounting, not an algorithmic win.

### H2. Reuse or cache

A fixed shape, fixed address, resident identity table/workspace, compiled specialization, or warm queue can amortize work.

**Discriminator:** compare cold first call and warm calls 1/10/50; then change input/output addresses, shape, and process. Keep the same binary and fixture. A large degradation after address or shape changes indicates reuse. A stable event interval after those changes rejects simple cache reuse.

### H3. Shape-gated special route

The small case may bypass the current GridScan/seg entry and use a dedicated one-block, direct-formula, or vectorized route.

**Discriminator:** collect a route fingerprint for a shape neighborhood:
- kernel symbol/object hash and compile flags;
- blockDim and gridDim;
- complete tiling fields (n,m,d,k,bx,by,qblk,spin and any hidden fields);
- first GM read and first synchronization;
- branch/path identifier;
- GM read/write byte counts;
- output canary and exact OUTBIN.

A discontinuity at a shape boundary, or a route fingerprint different from GridScan/seg, confirms this hypothesis.

### H4. Degenerate input/output or incomplete writeback

The measured case may have duplicate, zero, diagonal, or otherwise easy data, or may not force the full K/M result to be written.

**Discriminator:** use deterministic random inputs, duplicate-heavy inputs, all-zero, diagonal/self, full-hit, no-hit, tail and cross-block fixtures. Require complete output rows, canaries, exact byte comparison, and measured GM write bytes. Any timing collapse only for degenerate inputs or incomplete writes is not a general small-case route.

### H5. Batch amortization or benchmark protocol

Several cases may be launched together, or warm-up and compilation may be outside the reported interval.

**Discriminator:** compare one isolated case in a fresh process, one case repeated, and a batch of identical/different cases. Randomize order and report per-case device events and total wall time. A low number only after batching is not a single-case result.

### H6. Different binary/toolchain/device state

Different SOC, frequency, CANN/AscendC version, compiler flags, object hash, or runtime mode can move the baseline.

**Discriminator:** record SOC, frequency/clock mode, driver/runtime/CANN versions, source commit, binary/object SHA256, build flags, tiling dump, and queue mode. Rebuild A/B from the same source and compare diagnostics. Do not attribute a delta to an algorithm until these match.

## Complete experiment matrix

For each representative small case and its one-parameter neighbors (N, M, K, d, fp16/fp32, bx/by):

1. **Cold baseline:** fresh process, one call, output synchronized.
2. **Warm baseline:** 1, 10, and 50 calls; report median and p10/p90.
3. **Reverse order:** interleave route A/B and run both orderings, as required by d4 contamination.
4. **Address perturbation:** same shape with fresh input/output/workspace addresses.
5. **Shape perturbation:** neighboring N/M/K and boundary values.
6. **Input perturbation:** random, no-hit, full-hit, duplicate, self/ignoreSame, tail and cross-block.
7. **Batch control:** isolated single call versus batch of identical and heterogeneous cases.
8. **Timing views:** host unsynchronized, host synchronized, device event, and end-to-end visibility.
9. **Route fingerprint:** all fields and byte counts listed under H3.
10. **Correctness gate:** exact OUTBIN, output canaries, first-K order, empty/full/tail/self/cross-block.

Use paired interleaved medians; never promote an isolated best value. A result is only comparable when timing scope, binary, fixture, and correctness are identical.

## Decision table

- Device event <10 us and full output survives all perturbations: prioritize H3, then H2; preserve the route fingerprint and isolate its source.
- Device event <10 us but synchronized wall >=16–20 us: H1, timing boundary.
- Address/shape changes restore the old cost: H2, reuse/cache.
- Only degenerate inputs or reduced writes are fast: H4, invalid general claim.
- Only batch mode is fast: H5, amortization.
- Fingerprint/toolchain differs: H6, normalize environment before algorithm conclusions.
- All fingerprints match current GridScan/seg and event remains >=16 us: leaderboard result is not from an unexplained missing instruction; close instruction-micro-optimization speculation and focus on route/measurement mismatch.

## Immediate implementation handoff

1. Add a route-fingerprint dump to the existing small-case harness without changing kernel behavior.
2. Add four timing scopes and an explicit synchronize control.
3. Add address/shape/cold-warm/batch switches.
4. Add exact OUTBIN/canary and GM byte counters.
5. Run the matrix on the same active fixture, starting with the owner's calibrated d4 case and a genuinely small case.
6. Only after the fingerprint is known, run the isolated v358 CreateVecIndex A/B described in CREATEVECINDEX_ISOLATION.md.

## Non-claims

No leaderboard implementation has been inspected. No new NPU timing, compiler result, Judge result, or device access is claimed here. The purpose is to prevent a single-digit number from being explained by an unverified CPU model or by mixing incompatible timing scopes.
