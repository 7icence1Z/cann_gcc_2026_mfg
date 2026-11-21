# v468: owner-local 2×2 / 4×4 query boxes

**Implemented and CPU-checked. No CANN compile, NPU runtime or Judge claim.**
Baseline: `ops/radius/v468-mixaiv` at `d640922b6271576e84fb3608effeb681ad274f96`;
kernel Git blob `6216dbfb94d91964057a60887b8b6f6e1fbfaa69`.

## Build three isolated arms

Copy the full v468 package into three separate build roots. Keep base
unchanged. In the two other roots replace ONLY the kernel source by running:

```sh
python3 -B gen_qbox_v468.py /abs/v468/op_kernel/radius.cpp 2 /abs/qbox2/op_kernel/radius.cpp
python3 -B gen_qbox_v468.py /abs/v468/op_kernel/radius.cpp 4 /abs/qbox4/op_kernel/radius.cpp
```

Generator requires the exact LF Git blob. Use the other v468 files unchanged.
The candidate files are self-contained (no added header at target build time).
Expected generated Git blobs:

- 2×2: `589106b13cb2df501d21a772bf1dce17596b219d`
- 4×4: `ddbbe0f729f1d2c36fd3e827bf608d0bd477477e`

Only D2 FP32 single-batch GridScan with K≥64 and ≥128 queries **in the owner
strip**, and finite bounded query coordinates/positive bounded radius², uses
the new path. TP1/TP2 and other dtypes/routes take the original body.
Start with the large-Q, 2048-point NB arm; don't generalize to small K or FP16.
Other branches are semantic fallbacks, not a guarantee of unchanged binary
layout or timing. Each box gets actual member extrema, not cell boundaries.
Scalar linked lists use ~1.3 KiB at Q=512; compiler allocation/spill unknown.
Four additional disjoint, aligned UB planes (32,768 B) bring explicit
D2/NB2048 UB end to 172,480 B, under 188 KiB by 20,032 B; don't use that
difference as proof of compiler allocation.

X tile order and each selected original j stay ascending. Per-axis,
`max(x-hi,0) + min(x-lo,0)` picks the signed nearest endpoint displacement.
Use the original FP32 orientation, squares and sum, and retain ≤r².
If an axis is nonfinite and queries/r² meet admission, that lane cannot be
a true baseline hit; the exact residual still decides if the bound lets it
through. No hidden-case assumptions. Tightly bounded boxes are a superset
screen only. One indexed pack counts first, zero skips the group/tile;
coordinates are packed with the same bitmask only when padded work ≤½
and at least 16 live queries share the box. Count mismatch returns that
group to dense before any downstream write. Candidate keeps original q,
original global j, qct/qfl, early retirement, same-index exclusion, burst
guard, sink and -1 padding. API forms are reused from v468; stable
multi-plane GatherMask with i32 views and target fences must still be proved.

## Reproduce or falsify

```sh
python3 -B independent_oracle.py
python3 -B check_qbox_kernel.py /abs/04_sandbox /abs/v468.cpp /abs/v468-qbox2.cpp /abs/v468-qbox4.cpp --active
python3 -B replay_v468.py /abs/cluster cluster
python3 -B replay_v468.py /abs/uniform uniform
```

The package sandbox reports 29/29 for both generated source files. The
directed fake-Ascend harness uses the actual generated code and its own
separate diagnostic copies. It verifies both rows against v468 across
activation (127/128/129), slab tails, the NB boundary, sparse and dense
controls, nonfinite input, self exclusion and padding. Its branch counts
are not NPU timings. The 16-site test specifically shows the cost of
fragmentation: 4×4 can pack more boxes yet send more individual queries
through dense fallback than 2×2. Independent CPU oracle tests a separate
screen/compaction model; it is supporting evidence, not target validation.

On an authorized isolated DevLab device only, use the already-hardened h70
driver from the dot branch's `fresh-device/fp16` folder with literal `fp32`.
For each arm use the same legal fixture and full driver args:
`20480 64 4096 2 0.1875 0 /abs/fixture fp32`. First run reps=0, confirm
loaded .so and package, and compare both rows byte-for-byte. Confirm the
owner strip has ≥128 rows and the QBox path actually executes, with an
untimed diagnostic build if needed; equal output alone is not proof of
activation. The device replay uses aligned-size N and covers clustered and
uniform point sets. Both fixtures are synthetic, not reconstructed inputs.

After correctness, same-image A/A to characterize the noise; then run the
three complete arms interleaved on each fixture (same package build flags,
workspace, schedule, owner count, X data and timing method). Count build,
bounds, pack, fences, exact residual and writes in the measured invocation.
If full interval gains are inside A/A or the path isn't exercised, don't
claim acceleration. If 4×4 loses to 2×2, check live group counts and
candidate pack break-even, not just exact-lane fractions. A 2× claim needs
full output and measured interval ≤½ on that fixture. No Judge submission.
