# v468: one-variable GatherMask V→S diagnostic, not a submission

The local `v503-c6` package in `a059518c` edits the common GridScan template.
It does not gate its ordering edits to c6. `sel` is the int32 view of
`tt` at oTT; the prior query's S read and the next query's V write touch the
same bytes. The original S_V pair is not interchangeable with V_S.
CPU shims implement events as no-ops, so a match does not prove this edge
retired in the right order. [Huawei GetValue ordering documentation](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/850/opdevg/Ascendcopdevg/atlas_ascendc_10_00031.html).

This starts from the pinned v468 blob and changes exactly one relationship:
the completion fence **after** per-query GatherMask, PIPE_ALL → V_S.
The original next S_V, d2→Compare, mask→GatherMask, and V_MTE2 block tail
fences retain their original placements. Tiling, MIX task type, burst and
the alias remain unchanged. Use the existing v468 V_S API form, not a new
API. The source change is intentionally independent of v501/v503.

    python3 -B gen_vs_only.py /abs/v468.cpp /abs/v468-vs-only.cpp
    python3 -B fixture.py /abs/fixture-f32 fp32
    python3 -B fixture.py /abs/fixture-f16 fp16
    python3 -B check_fixture.py /abs/04_sandbox /abs/v468.cpp /abs/v468-vs-only.cpp

Expected candidate blob: e2adf7b625fdb044e97e203058193e50d78adab1.
Stock 29/29 and 12 directed complete two-row comparisons are CPU only.
The independent fixture alternates adjacent queries with different hit
lists in each tile, with early saturation, fully empty and underfilled
sets and ordered boundary ties. True FP16 D2 K64/NB2048 has N=5800 and
M=240; true FP32 D2 K32/NB512 uses the same M,N. These are public-contract
synthetics, not assumptions about Judge inputs. D3 still requires a
separate full real-device stress case before promoting a common-template
change.

When authorized DevLab is available, build isolated v468 and v468-VS using
the same toolkit/image. Inspect the emitted ordering separately from the
output file: source-only token counts do not tell whether compiler added,
removed or coalesced barriers. Use hardened h70: for each arm and dtype
run args `240 <32 or 64> 5800 2 0.25 0 <fixture> <fp32 or fp16>` and
compare both rows with ref.bin after fresh poisoned output; repeat in
another process. A single wrong byte stops the time experiment. If valid,
do same-image A/A followed by interleaved full-owner A/B; no new guard or
layout in this A/B. Count only timing differences separated from A/A.
If there is no meaningful gain, do not infer that all v503 deletions are
safe or that synchronization cannot matter. This only prices the
full-vs-directional fence contrast at this exact program point.
