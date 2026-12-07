# v2612-hidden-r0

Goal: keep public `c1..c8` at the v324-nospin 8/8 Pass, and test whether two hidden-case
contract fixes flip submission-level `status` from **Wrong Answer** to **Pass (15/15)**.

Parent: `ops/radius/v324-nospin` (op_kernel/radius.cpp md5 `85b046086ec1c12acf9030c488bd5a9e`).
All four files copied byte-for-byte from the parent; only `op_kernel/radius.cpp` differs.

## Changes (exactly two, both in `op_kernel/radius.cpp`)

1. **Fix 1 — `r <= 0` exact contract** (`RadiusScanQuery`, after `slot`/`cnt` init, parent L220):
   before any scanning, `if (r <= 0.0f)` writes `(-1, -1)` to all `k` slots `[slot, slot+k)`
   through `RadiusPut(...)` (so the `RadiusSeg` row bounds still apply) and `return;`.
   Rationale: statement L271 requires *r = 0 ⇒ no hits, every slot of that query = (-1,-1)*.
   The parent already short-circuits `r == 0` indirectly through the scan gate
   `r > 0.0f || r2 > 0.0f` plus the empty-slot fill, but that result depends on `r2` being 0.
   A caller that passes `r < 0` with `r2 = r*r > 0` would still scan and produce hits.
   The explicit guard makes the contract independent of `r2`. `r > 0` path is byte-identical
   (the new branch is never entered), so no public case can move.
2. **Fix 2 — remove `&& td.n < 131072u` from `gate322`** (`SetTiling`, parent L482–484):
   `const bool gate322 = ((td.bx > 1u || td.by > 1u) && (td.isFp16 != 0u || td.k >= 64u || td.d >= 3u));`
   All eight public cases have `n < 131072` (AGENTS §0.3 ③ "`N >= 131072` all 0"), so the deleted
   conjunct was always true there ⇒ **byte-identical routing for c1..c8**. Hidden cases with
   `n >= 131072` now use the same `bhead` write order as the other gated cases instead of falling
   back to the v313 three-zone probe path.

`a.probe`, `a.bhead`, the `b >= a.bx` clamp (v318), the `seg` gate (v317) and every other line of
`SetTiling`/`Process` are inherited **unchanged** from v324-nospin, by construction.

## Not changed

Host `op_host/radius.cpp`, `op_kernel/radius_tiling.h`, `op_kernel/tiling_key_radius.h` are
byte-identical to the parent. No workspace, no new tiling key, no device-only API.

## Expected outcome [UNVERIFIED]

Public c1..c8: 8/8 Pass (constructive: both edits are no-ops for `n < 131072` and for `r > 0`).
Submission level: target `Pass` (15/15); rejection criterion = any public case failing or
submission-level status not `Pass`. No device performance claim is made here.

## File checks

| file | bytes | CRLF | BOM | md5 |
|---|---|---|---|---|
| `op_host/radius.cpp` | 7670 | 0 | False | `ff5cdc24e2af20312d066df027130287` |
| `op_kernel/radius_tiling.h` | 1181 | 0 | False | `691356ffb330a6858152dbf15fc76356` |
| `op_kernel/radius.cpp` | 38772 | 0 | False | `e0657d712065c1f1a18a08f85fff88cb` |
| `op_kernel/tiling_key_radius.h` | 322 | 0 | False | `617ecda0a215f355f7493123eb2fefc3` |

`workspace[0] = 0` (inherited host L95–96, verified by reading the copied file).
Diff vs parent = +11 lines (one 9-line `if` block + 3 comment lines) and the single `td.n < 131072u`
conjunct removed; produced/verified by `build/v2612_apply.py`.

## Submitted result

- sid: `6b151c8e85ad43bbe0a2e88d`
- Submission-level status: **Wrong Answer** (score `null`, 15 results)
- Public `result[0..7]`: **8/8 Pass, precision 1** each —
  `53.139 / 12.334 / 4424.067 / 133320.828 / 104937.037 / 3379.538 / 82.279 / 12.564 us`
- `result[8..14]`: `Hidden`, null precision/time (API withholds hidden verdicts)
- Verdict: **the two fixes do not flip the submission to Pass.** Public 8/8 is preserved exactly
  (Fix 2 is a routing no-op for `n < 131072`; Fix 1 is unreachable for `r > 0`), so the remaining
  hidden failures are not caused by `r <= 0` handling or the `n >= 131072` gate322 exclusion alone.
- Raw JSON: `build/v2612_checks/judge_raw_6b151c8e85ad43bbe0a2e88d.json`
  (brief: `build/v2612_checks/judge_brief_6b151c8e85ad43bbe0a2e88d.json`), via `build/v2612_fetch.py`.
- Note: the `Hidden` rows carry no `msg`, so which of `result[8..14]` fails stays unobservable.
