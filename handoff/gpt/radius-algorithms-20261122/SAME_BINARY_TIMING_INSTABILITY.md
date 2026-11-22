# Same-binary timing instability note

Date: 2026-11-22
Branch: dot/radius-algorithms-20261122

## Observed pair

Two executions of the same code both passed 8/8 with 0.00% output error. Reported aggregate time changed in opposite directions for two groups:

| case group | run A (us) | run B (us) | best time A/B (us) |
|---|---:|---:|---:|
| c1/c2/c7/c8 | 21.50 / 15.98 / 13.90 / 13.06 | 9.89 / 6.80 / 10.26 / 7.28 | 5.13 / 4.56 / 5.20 / 4.66 (unchanged) |
| c3/c4/c5/c6 | 71.21 / 1330 / 928.27 / 423.57 | 109.18 / 2620 / 1780 / 814.85 | 34.61 / 94.30 / 72.10 / 38.86 (unchanged) |

These figures are evidence of unstable aggregate timing or contaminated accounting, not evidence that identical code changed its algorithmic cost. The invariant best-time column plus changing aggregate column is the key discriminator.

## Required follow-up

Run each case in isolation and retain raw per-repetition samples. Report:
- min, p50, p90, p99, max;
- exact timing scope (host wall, device event, or synchronized end-to-end);
- warm-up count and explicit device synchronization;
- fixed and reversed case order;
- queue/stream identity and whether concurrent work is present;
- OUTBIN byte equality and canary status.

Interpretation:
- only p90/p99 move: queue, synchronization, cache/TLB, or background work;
- all quantiles move together: device state or configuration changed;
- c1/c2/c7/c8 and c3/c4/c5/c6 remain two stable groups: shape/workload route split;
- best time changes while all other quantiles do not: best-of-N reporting artifact.

Until this is resolved, do not compare a single aggregate “用时” as an optimization result and do not attribute the difference to core count alone.
