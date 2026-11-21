# v468 QBox: reduce coordinate pack overhead in one isolated arm

Use only after the pinned QBox baseline passes the device correctness gate.
`swap_pack.py` checks the exact generated QBox2 or QBox4 Git blob from
fc965d1c. It replaces only the two full-width coordinate GatherMask calls
with two indexed Gather calls on still-live resident interleaved X. The
existing stable original-offset pack and all gates, tail fill, scratch
positions, exact residual, writer, early stop, and host source are retained.
This is a separate compaction implementation knob, not a third grid choice.

    python3 -B swap_pack.py /abs/v468-qbox4.cpp /abs/v468-qbox4g.cpp

Offsets before the gather are the original 8*j tile byte offsets; offsets
0 and 4 are the two input planes, and the count is the true packed count
rather than the 64-aligned distance tail. The two Gather signatures
already exist in v468 GridScan and receive an aligned index tensor. Sparse
packed indices live in an independent aligned UB area; target irregular
gather throughput and ordering remain unverified. No CANN compile or NPU
measurements. It is not a reason to spend Judge quota.

Measure on same authorized image and fixture after both output rows compare
against an independent oracle. Compare QBox4 vs QBox4g, not QBox2 vs QBox4g.
No gain above same-image A/A: keep the simpler reference. If outputs differ,
do not time: inspect true count, byte offsets, event order and the count's
round-up tail. Branch counts in directed.log are CPU hooks only.
