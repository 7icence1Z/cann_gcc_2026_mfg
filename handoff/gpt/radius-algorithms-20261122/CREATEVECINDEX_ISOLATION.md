# CreateVecIndex isolation: next real-device experiment

Date: 2026-11-22

## Why this is the next clean variable

The v352/v355 versus v358 audit shows that restoring GatherMask alone recovered 8/8 correctness and reduced c4/c5 by about 2.39x/2.54x. Therefore GatherMask is not the remaining explanation for the old regression. The remaining narrow hypothesis is the identity-table construction: the known-pass v358 path should be kept intact while only the CreateVecIndex form and its layout/parameterization are substituted.

This is a hypothesis, not a timing result.

## Device A/B protocol

- Start from the known-pass v358 package and the same active GridScan fixture.
- Keep source path, tiling, block dimensions, UB offsets, mask/compaction, barriers, writes, compiler flags, and output buffers unchanged.
- A: current v358 identity-table fill.
- B: exactly one historical CreateVecIndex form, with the same element count, 32-bit operand type, and 32-byte-aligned local destination.
- Build A and B independently; record compiler diagnostics and object/binary identity.
- Run fixed c4 and c5 fixtures with paired interleaved rounds, plus one c6 control. Capture exact OUTBIN and canaries before accepting timing.
- Compare paired medians, not isolated best values.

## Correctness and promotion gates

1. Both A and B pass the complete CPU/oracle and device byte comparison, including empty, full, tail, ignoreSame, and cross-block first-K cases.
2. Any compile error, WA, RE, changed output, or changed tiling semantics closes this variant.
3. Only if B is byte-identical and c4/c5 both improve materially in paired measurements should it advance to a broader shape sweep. No Judge submission is implied by this note.
4. If c4/c5 remain unchanged, close the CreateVecIndex hypothesis and return to GridScan fixed instruction/compaction work.

## What is known versus unknown

Known: official CANN 9.0 documentation supports CreateVecIndex on Atlas A2 AI Core with 32-bit operands and aligned local destinations, but gives no timing guarantee.

Unknown: the exact historical parameter/layout interaction and whether the target compiler lowers it differently from the v358 fill. No NPU compile or timing has been performed by the dot.
