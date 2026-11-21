# Index-only sparse stream: source-shaped CPU A/B/C
This is a CPU replay, NOT a CANN build or performance result. The harness uses the provided 04_sandbox/harness/shim2dt.h; no production file is changed. A walks every original carrier. B compares the same carrier, compacts the existing signed offsets and rereads only survivors. C reads ascending mask words and visits selected carriers directly, with no GatherMask or selected-index plane. The independent oracle uses original table values in reverse table order, with no compacted buffer.

Use a negative normal carrier, bit word `0xbf800000 | mask16`. Zero is exactly -1.0. Every nonzero mask compares LE -0x1.000002p+0f (the next representable binary32 toward -infinity). This avoids relying on an unverified CMPMODE::GT call; no additional vector negation. The carrier must never be used as a numeric mask downstream: recover just the low 16 bits. Preserve the same sign and LUT for both arms. Baseline v501-thin, RadiusGridScan, has float Gather with uint32 byte offsets, five-argument CompareScalar with CMPMODE::LE, PipeBarrier<PIPE_V>, and signed int32 GatherMask with valid nvu and {1,1,0,0}; the exact new operands and this combination still need a target build and exact device witness.

```bash
# Set SHIM to the directory containing shim2dt.h.
for mode in '' '-DSHIM_GMASK_MSB' '-DPORTABLE_BITS' '-DSHIM_GMASK_MSB -DPORTABLE_BITS'; do
  g++ -std=c++17 -O2 -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover=all \
    $mode -I"$SHIM" replay.cpp -o replay && ./replay || exit
done
```

Each of four builds: 65,536 carrier words, 2,048 one-hot lane checks, 8,196 streams, and 8,392,704 true records. Test every length 0–2048 with zero, sparse, dense and mixed data plus live padded lanes. Exact ordered pairs, valid counts, post-output sentinel, and scalar GetValue counts (N versus 2S versus ceil(N/32)+S) are checked. CPU does not simulate target pipeline, mask encoding or buffer accesses. Total explicit standalone UB layout 41,280 B with five 8 KiB planes and a 320 B padded mask slot. Reusing stage B LUT/offset/carrier plus an already-live 8j table would leave only 8512 B extra, or less with proven lifetime reuse. This replay never claims such integration reuse has been demonstrated.

Next gate: on an authorized device, use explicit inputs only, stable index/mask output and in-bounds stores first (including a 65-point case with a poisoned tail), then same-batch A/A and A/B; do not remove the conservative fences in this A/B. If not byte-exact or the sparse arm fails to beat the A/A band, do not route production work through it. Dense/control remains on the scalar stream; when S >= N/2, index-only cannot even reduce the number of scalar reads.

## Direct bitmap arm
In the r6 model the same 228,000 records and 8,753 survivors take 228,000 scalar reads for A, 17,506 for B, or 15,913 for C (7,160 word reads + 8,753 carrier reads). This prices neither the bit loop nor fences. C can omit the 8 KiB selected buffer; standalone C also does not need the separate 8j input if nothing else uses it. Do not claim that reuse until checked in an integrated kernel. For very sparse full tiles (S/N < 1/32), B actually uses fewer scalar reads; at dense S/N near 1, A can avoid Compare as well as the word loop.

Target witness first: run one-hot lanes 0,7,8,31,32,63,64,2047 plus a poisoned lane above true N=65. Verify that uint32 reads equal the four bytes assembled in little-endian order (CANN Community 9.0 documents the bitmap order; not a verification of the signed/unsigned alias or scalar lowering on this target). If not, price explicit byte loads as a separate arm, do not silently reverse/repackage. Check assembly for nonzero ctz (or equivalent) before timing. Portable five-step lookup above only supplies CPU-verified semantics; it is not assumed faster. Preserve producer ordering before Compare, V-to-S before reads, and ensure all S readers have finished before the next V overwrite. Price B/C on the same mask, then A/B/C end-to-end with natural work in each. If C loses the sparse OUTBIN contract, or its paired timings fail to beat A/A, retain B/A; no Judge is required.
