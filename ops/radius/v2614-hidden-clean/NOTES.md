# v2614-hidden-clean

Baseline: v324-nospin. One combined hidden-axis shot explicitly requested by user.

1. Kernel SetTiling: gate322 is segmented fp16 only; original probe/bhead retained.
2. Exact v2613 DD==0 dynamic-D distance/query plumbing and dispatch, args.d=td.d; D=2/3 retain specialized arithmetic.
3. Host: K%8!=0 forces block_dim=1. Public K in {8,32,64}: no-op.

Original empty-batch behavior retained: no xbe<=xb short-circuit. b>=bx still clamps to last x batch, guarded by a.bx>0. No other batch/window changes.

Expected [UNVERIFIED]: public c1..c8 precision=1, hidden robustness improved. Falsifier: any public non-Pass or precision<1. Combined fixes cover three disjoint hidden axes in one expressly authorized shot; not a performance experiment.

Submission: 6b15218d85ad43bbe0b4aa07; status Wrong Answer. Raw API has no submission-level score field (score lookup returns null); theory_score=0.
Public c1..c8: 8/8 Pass, all precision_ratio=1.
Exact times (us), result[0..7]: 62.711, 19.2335, 4459.236166666667, 133457.5835, 105612.77, 131301.92666666667, 81.24166666666666, 26.467333333333332.
Seven remaining result entries: Hidden; precision/time null. Thus public preservation succeeded, but combined hidden-axis repair did not resolve submission-level WA.
Raw JSON: build/v2614-hidden-clean.raw.json.

Checks: four source files <55 KB total; LF-only, no BOM; workspace[0]=0; no unsigned/floating numeric casts added.
Baseline MD5 / final bytes:
- op_host/radius.cpp: ff5cdc24e2af20312d066df027130287; 7715 bytes
- op_kernel/radius.cpp: 85b046086ec1c12acf9030c488bd5a9e; 38916 bytes
- op_kernel/radius_tiling.h: 691356ffb330a6858152dbf15fc76356; 1181 bytes
- op_kernel/tiling_key_radius.h: 617ecda0a215f355f7493123eb2fefc3; 322 bytes
