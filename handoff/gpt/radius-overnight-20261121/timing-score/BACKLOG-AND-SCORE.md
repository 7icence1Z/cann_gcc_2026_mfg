# 21:33 handoff: local backlog result, exact score thresholds

Base evidence: local `d640922b6271576e84fb3608effeb681ad274f96`,
`build/research/entry/PARADOX.md` §14.9–14.10.

- At HBK=8 the reported 66.69 µs host injection has zero event slope;
  at HBK=0 the slope is 1.05. This supports hiding host enqueue gaps on
  that workload and stream. It does not identify Judge mode: the full
  local-to-Judge delta is 1.763 µs, the empty delta is 0.663 µs, and the
  full and empty shapes/configurations are not pinned equivalent.
  Use HBK=8 for an additional *local*, matched comparison, not a conversion
  to predicted Judge time. A1=8.50 and A2=10.56 do not price tiling.
- `entry_backlog.sh` compiles through `head` and an existing `driver_bl`
  can survive compiler failure. HBK submits to the same output for all
  launches, so correct final bytes can come from a backlog launch even
  if the event-enclosed launch writes nothing. Before using it to select
  variants, require fresh uniquely named build output, explicit checked
  statuses, and an independent cold poisoned-output verification for
  each variant outside the event loop. For a per-launch witness, use a
  separate untimed run with dedicated backlog and target output buffers.
- Retain the full production operator in the next block-dim A/B and
  include the current dim plus a single 4-block arm on the same legal
  small fixture. Empty A3/A1 may inform dispatch but cannot predict the
  load imbalance/serial scan cost. Use unsaturated queries, check both
  rows, and do not reuse the FP32 timing as the FP16 baseline. If the
  complete 4-block arm does not improve beyond same-image A/A, stop
  pursuing that route for this fixture.
- The local score tool uses a first-order derivative for a finite +4
  cell points; use the exact inverse `t*=tbest*1.5**(100/(S+4)-1)`.
  Run `python3 -B score_exact.py` or pass eight timings from one revision.
  With its same mixed data, historical c4 needs −818.735 µs, not −1512;
  c1 needs −2.868 µs, not −3.56. The mixed snapshot is not v468.
  On one complete v464 vector and the same frozen tbest, c3 needs
  −7.349 µs and c4–c6 all halved would give +1.946 mean. A hypothetical
  +1.946 is not an achievable candidate or a reason to spend quota.
