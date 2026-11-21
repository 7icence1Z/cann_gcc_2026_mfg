# v504 F2: multi-tile scatter activation audit (CPU only)

Pinned source: team branch commit `28d554088f825ed19b7d2e35c7170a2c36bbfa36`,
`ops/radius/v504-f2bucket/op_kernel/radius.cpp` blob `3755c0048b887bcf53baedcd5658409fb25f3052`.
The count sibling is `9bb3bf7d32f3ebf3d2f0d97e834ca2cb5f4d35e7`. It enables a macro that bypasses the `ns >= 8` gate and overwrites result slots; it is not a submission or equivalent production activation test. This handoff does not use or modify that probe.

## Failure mode

- Lines 1619–1620 sum Pass A's population over **all** 2048-point tiles. At 1663–1674 every Pass B tile compares its own compressed count against this **global** population and destinations restart at the same bucket base. For finite, valid classified points with more than one tile, the very first tile must omit at least one point in a populated bucket, hence the equality check necessarily aborts somewhere in that tile (assuming no earlier admission fallback).
- CPU shim witnesses use legal D2 FP32 data and independently compare the entire two-row output. Same distribution at N=2048 enters the bucket path; N=4096 has bucket 0 count 128 in tile 0 vs 256 overall and falls back before any output write. A correct output does not witness bucket activation.

## Isolated CPU counterfactual, not a CANN candidate

`repair_scatter.py` adds a per-bucket running count so tile slices concatenate at increasing j, and checks that all bucket counts reconcile before any output writes. The shim driver confirms activation and independent output, including rows whose first K hits cross tiles. It instruments host stderr only. No CANN compile, real-device timing, or Judge activity.

```sh
python3 -B repair_scatter.py v504-f2bucket.cpp cpu_scatter.cpp
python3 -B check_scatter.py /path/to/04_sandbox v504-f2bucket.cpp
python3 -B check_scatter.py /path/to/04_sandbox cpu_scatter.cpp --cpu-repair
```

Do not use this CPU patch as-is on hardware. The original bucket starts are 32 B aligned; `base + used` is not generally aligned, and the shim cannot enforce target GatherMask destination alignment or model vector/scalar hazards. A target implementation should use aligned staging plus a proved legal drain into sorted storage, or a packed layout that never hands an unaligned address to GatherMask. Verify the last 64-lane-rounded read against allocation (current prefix admission only checks `acc`), and guard rounded GM tail loads before real-device replay. Keep all these tests on explicit inputs, not the judge.

## Timing verdict to use after repair

For the same legal fixture and original candidate geometry, measure stock and bucket A/B end-to-end, with separately verified entry and exact OUTBIN. Report each owner’s actual baseline lanes including early completion, the bucket path’s 64-rounded candidate lanes, number of nonempty segments and number of merge advances. Compare the slowest owner, not summed average. Hit density H/candidate alone cannot show pruning: all points may stay in the three-bucket window with zero hits if they fail on the other axis. If rounded candidates are not meaningfully below original active lanes, or the same-batch whole-op delta is inside A/A, park F2. No hypothetical speedup is measured here.
