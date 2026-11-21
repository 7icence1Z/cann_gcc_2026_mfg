# v501-thin: defer row0 burst generation and free 32 KiB explicit UB

As requested in the next research handoff, this is a capacity change, not a
new performance bid. Baseline: v501-thin at overnight commit
`8a47e0b1e869374cfe1d9f8ca589b6e4f0853581`, Git kernel blob
`147880f1feb4d3c161d941279cbca2f816b72702`.
That baseline, not this candidate, is the team-reported 8/8 24.740 build.

```sh
python3 -B gen_recycle_row0.py /abs/v501/op_kernel/radius.cpp /abs/recycle/op_kernel/radius.cpp
python3 -B check_recycle.py /abs/04_sandbox /abs/v501/op_kernel/radius.cpp /abs/recycle/op_kernel/radius.cpp
```

Copy all other v501 package files unchanged. Generator requires its raw LF
Git blob. Output kernel blob: `99f27578f0994dc77141998cead8c83ef69d1c67`.

## Invariant and scope

The two output rows retain original owners, slot numbering and values.
Only an original burst-eligible owner strip and NB=2048 may defer row0.
Keep the original fit test, slot cap and ownership/alignment guards even
though the new upper bound is smaller. Non-burst and NB=512 retain original
behavior. At K64 a 512-query strip cannot burst: only ≤64-query strips can.

- During scanning, write only row1 using the original relative slot. Row0
  must never be written to oC0 while scan tensors are live.
- After the complete scan (including possible r=0 no-scan path), drain
  PipeBarrier<PIPE_ALL> across existing buffer users. Reconstruct row0 at
  UB index q*K+c using the final qct: absolute qbase+q below qct, -1 after.
  qct, index storage, resident raw X and row1 are outside the reused range.
- Keep S_MTE3 before both DMAs, MTE3_S after them, and the existing full
  fence at the next strip's query initialization. No address recycling
  before the reader DMA has finished. Nothing changes GM destinations.

For NB=2048 the old explicit wEnd→new wEnd (bytes) is 139712→106944
(D2 FP32), 147904→115136 (D2 FP16), 158016→125248 (D3 FP32), and
170304→137536 (D3 FP16). The D2/D3 visible interval from oC0 up to oIX
contains 32832/40960 bytes, both sufficient for 32768. Actual compiler
allocation and lifetime scheduling are not inferred from this. This does
not save row0 writes: every slot still receives one, relocated to tail.
The added drain could cost time. Do not spend a Judge slot on it alone.

## Gate

- Stock CPU package 29/29. Directed fake-Ascend test: 18 full-buffer
  matches to an independent oracle (nine shapes/controls × two arms).
  Trace attests activation on FP32/FP16 and D2/D3, nonzero qbase, 4096-cap
  full chunk and later chunk, and mixed/empty/r=0 output. Misalignment,
  over-cap and NB512 do not activate. The shim does not model real fences
  or temporal UB aliasing.
- First local target test only when a later candidate needs this memory:
  source/binary provenance, independent poisoned exact two rows across
  repeated launches and multiple query strips with actual activation and
  aligned output, then compare v501 vs recycle in the same image. The
  above 240-query FP16 D2 stress replay under sibling `vs-only/` is a start
  if burst eligibility is attested; use a separate no-burst negative
  control and a multi-strip tail case. If any byte differs, retain
  original layout. Check actual generated UB allocation and drain order.
  No CANN compile, own NPU run or Judge submission for this candidate.
