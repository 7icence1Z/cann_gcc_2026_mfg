# v2613-hidden-bundle

Baseline: v324-nospin. Only op_kernel/radius.cpp changes.

Four surgical fixes combined into one shot at explicit user request:
1. SetTiling: segmented fp16-only gate322; probe and bhead assignments retained.
2. RadiusRunRange: empty x batches normalize xb/xbe/xe to 0, then fill all owned slots (-1,-1) without scanning. seg=false unaffected.
3. RadiusRunRange: b>=bx no longer clamps; same empty fill.
4. RadiusDist2/RadiusRunRange/Process: DD=0 dynamic D fallback, args.d from td.d; D=2/3 retain specialized paths. Float32 accumulation, no unsigned/floating numeric casts.

Correctness repair, not a closed performance direction. Expected [UNVERIFIED]: Pass (15/15), public precision 1. Falsifier: any WA/RE/CE or public precision below 1.

Submission: 6b151ee285ad43bbe0ab335b; status Wrong Answer; score null.
- result[0]: Pass, precision 1, time 56.222 us.
- result[1]: Wrong Answer, precision 0.36250000000000004, time 13.05 us.
- result[2..7]: Skipped, precision 0, time null.
- Seven hidden results: Hidden, no precision/time disclosed.
- Raw evidence: build/v2613-hidden-bundle.raw.json.
- Standalone core checks passed: empty/missing x batch, seg=false unchanged, dynamic D=1/4/8 fp32/fp16.
- Existing _suite_vec cannot compile this older baseline: its driver assigns absent RadiusCoreArgs.qblk. No source adjustment made for that unrelated harness mismatch.

Checks: LF-only; BOM false; total source <55 KB; workspace[0]=0.

Baseline MD5 and new sizes:
- op_host/radius.cpp: ff5cdc24e2af20312d066df027130287; 7670 bytes
- op_kernel/radius_tiling.h: 691356ffb330a6858152dbf15fc76356; 1181 bytes
- op_kernel/radius.cpp: 85b046086ec1c12acf9030c488bd5a9e; 38158 bytes
- op_kernel/tiling_key_radius.h: 617ecda0a215f355f7493123eb2fefc3; 322 bytes
