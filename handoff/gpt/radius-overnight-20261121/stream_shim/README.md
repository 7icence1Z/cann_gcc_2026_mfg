# Index-only sparse stream: source-shaped CPU A/B
This is a CPU replay, NOT a CANN build or performance result. The harness uses the provided 04_sandbox/harness/shim2dt.h; no production file is changed. A walks every original carrier. B compares the same carrier, compacts the existing signed offsets and rereads only survivors. The independent oracle uses original table values in reverse table order, with no compacted buffer.

Use a negative normal carrier, bit word `0xbf800000 | mask16`. Zero is exactly -1.0. Every nonzero mask compares LE -0x1.000002p+0f (the next representable binary32 toward -infinity). This avoids relying on an unverified CMPMODE::GT call; no additional vector negation. The carrier must never be used as a numeric mask downstream: recover just the low 16 bits. Preserve the same sign and LUT for both arms. Baseline v501-thin, RadiusGridScan, has float Gather with uint32 byte offsets, five-argument CompareScalar with CMPMODE::LE, PipeBarrier<PIPE_V>, and signed int32 GatherMask with valid nvu and {1,1,0,0}; the exact new operands and this combination still need a target build and exact device witness.

```bash
# Set SHIM to the directory containing shim2dt.h.
for mode in '' '-DSHIM_GMASK_MSB'; do
  g++ -std=c++17 -O2 -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover=all \
    $mode -I"$SHIM" replay.cpp -o replay && ./replay || exit
done
```

Both modes: 65,536 words checked, 8,196 streams each, 8,392,704 true records per mode. Test every length 0–2048 with zero, sparse, dense and mixed data plus live padded lanes. Exact ordered pairs, valid counts, post-output sentinel, and scalar GetValue counts (N versus 2S) are checked. CPU does not simulate target pipeline, mask encoding or buffer accesses. Total explicit standalone UB layout 41,280 B with five 8 KiB planes and a 320 B padded mask slot. Reusing stage B LUT/offset/carrier plus an already-live 8j table would leave only 8512 B extra, or less with proven lifetime reuse. This replay never claims such integration reuse has been demonstrated.

Next gate: on an authorized device, use explicit inputs only, stable index/mask output and in-bounds stores first (including a 65-point case with a poisoned tail), then same-batch A/A and A/B; do not remove the conservative fences in this A/B. If not byte-exact or the sparse arm fails to beat the A/A band, do not route production work through it. Dense/control remains on the scalar stream; when S >= N/2, index-only cannot even reduce the number of scalar reads.
