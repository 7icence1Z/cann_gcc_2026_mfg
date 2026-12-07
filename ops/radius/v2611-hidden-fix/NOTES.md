# v2611-hidden-fix

Parent: v324-nospin. Only three semantic changes, all in op_kernel/radius.cpp:
1. Set probe = (bx > 1), bhead = false; remove gate322 and m*k==2400 routing.
2. For b >= bx set xb=0, xbe=0, xe=n without changing b. This disables v313 and scans [0,n) once; bx=1/by>1 also scans once for b=0.
3. RadiusScanQuery receives a.r and immediately fills every k slot with (-1,-1) and returns when r <= 0.

These fixes jointly repair routing and radius boundary behavior; no other semantic changes. Host and headers are copied unchanged. Header location is op_kernel/radius_tiling.h (the actual parent layout).

Expected outcome [UNVERIFIED]: submission-level Pass (15/15), eight public Pass results. Rejection criterion: any public failure or submission-level non-Pass. Local simulation provides no device performance evidence.

## File checks and MD5

```json
{
  "op_host/radius.cpp": {
    "parent_md5": "ff5cdc24e2af20312d066df027130287",
    "md5": "ff5cdc24e2af20312d066df027130287",
    "bytes": 7670,
    "CRLF": 0,
    "BOM": false
  },
  "op_kernel/radius_tiling.h": {
    "parent_md5": "691356ffb330a6858152dbf15fc76356",
    "md5": "691356ffb330a6858152dbf15fc76356",
    "bytes": 1181,
    "CRLF": 0,
    "BOM": false
  },
  "op_kernel/radius.cpp": {
    "parent_md5": "85b046086ec1c12acf9030c488bd5a9e",
    "md5": "9643d0aff858d862fda88eba126ffd77",
    "bytes": 35920,
    "CRLF": 0,
    "BOM": false
  },
  "op_kernel/tiling_key_radius.h": {
    "parent_md5": "617ecda0a215f355f7493123eb2fefc3",
    "md5": "617ecda0a215f355f7493123eb2fefc3",
    "bytes": 322,
    "CRLF": 0,
    "BOM": false
  }
}
```

workspace: currentWorkspace[0] = 0 (host); all four files LF-only, no BOM. Source total: 45093 B (<386 KB).

## Gates

- Actual pre-submit path: tools/pre_submit.py (build/pre_submit.py does not exist). `python -B tools/pre_submit.py ops/radius/v2611-hidden-fix --base ops/radius/v324-nospin`: FAIL. S1/S2 expect four additional packaging files; exact requested four-file package preserved. S4 reports 1209 mismatch events across 519 cases: frozen driver does not set original a.r; S6 no matching semantic cell. Full output: build/v2611_checks/pre_submit_utf8.log. Initial run also hit GBK console encoding; rerun with PYTHONIOENCODING=utf-8 captures complete results.
- `python -B build/v2202_suite/run_suite.py v2611-hidden-fix --keep`: FAIL before compile, absent RadiusSortCalib instrumentation anchor. Parent v324-nospin fails identically. Suite uses suffix-wrap and beyondclamp reference, NOT v313 or pure spec. Package-name CLI required (full path rejected).
- Isolated compatible core verification: `python -B build/v2611_verify_hidden.py`: candidate **384/384 PASS**, parent **287/384 PASS**, **97 improved cases, 0 regressions** against requested semantics. Covers fp16/fp32, D2/D3, K1/8/64, bx1/3, by1/4, r=-1/0/.75/2, ignore flag, empty x batch, alternating bn1/40. Explicitly sets original r and each package's inspected SetTiling routing. Evidence: build/v2611_checks/results.json. CPU semantic evidence only, no device performance claim.
- Judge submit dry-run: four payload fields, total 45093 B.

## Judge

Submitted via `python -B tools/cannjudge.py submit --problem radius --dir ops/radius/v2611-hidden-fix`.

sid: `6b151a2685ad43bbe09a56a2`

Submission-level status: **Wrong Answer**, NOT Pass. Score: **null**. API result count: 15. Hidden result[8..14] are marked Hidden with null precision/time; their verdicts are unavailable. Goal 15/15 Pass is **not achieved**.

Queried with `python -B tools/cannjudge.py query --sid 6b151a2685ad43bbe09a56a2 --wait 240`; raw API fetched independently with build/v2611_fetch_hidden.py. Evidence: build/v2611_checks/judge_raw.json.

| result index | verdict | precision_ratio | time_us |
|---|---|---:|---:|
| 0 | Pass | 1 | 52.635333333333335 |
| 1 | Pass | 1 | 13.023333333333333 |
| 2 | Pass | 1 | 4440.257 |
| 3 | Pass | 1 | 133014.49433333334 |
| 4 | Pass | 1 | 105243.8705 |
| 5 | Pass | 1 | 3361.744 |
| 6 | Pass | 1 | 80.55966666666667 |
| 7 | Wrong Answer | 0.5 | 36.56433333333333 |

No further source changes or submissions made after this result.
