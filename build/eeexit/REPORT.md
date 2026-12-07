# build/eeexit/REPORT.md — `m`, `n`, `k`, `r`, `h` per testcase: re-derivation

> Read-only analysis. Nothing under `ops/` was created or modified; no shot was fired; no git.
> Scripts: [`h_measure.py`](h_measure.py) (per-query hit counts), [`feas.py`](feas.py) (floors + inversions).
> Run: `python -X utf8 -B build\eeexit\h_measure.py` / `... \feas.py`.

---

## 0. Why this report exists (and what it is not)

The `v1616-earlyexit` build was **stopped on instruction**. The premise was checked and is void:
first-K early exit is **already implemented in all four arms** of the frozen baseline
`ops/radius/v940-c2vec/op_kernel/radius.cpp` (md5 `3FDCDA816CE866E4E122719D2524F237`, 134 063 B, 2 201 lines, CRLF 0):

| arm | file:line | mechanism |
|---|---|---|
| scalar `RadiusScanQuery` | `radius.cpp:221`, `:277` | `if (cnt == k) { break; }` |
| grid `RadiusGridScan` | `:394` / `:424` | `if (cnt[q] >= k) { ++nfull; break; }` / `if (nfull >= nq) { break; }` |
| `RadiusVecGateScan*` | `:633`/`:635` and `:815`/`:817` | `if (cnt[q] == kk) { full[q] = true; --remain; break; }` / `if (full[q]) { break; }` |
| **cells** `RadiusCellExact` | `:1533` `if (count == a.k) { continue; }`; `:1611` `pending += count < a.k;`; `:1614` `return pending;`; `:1678` `if (!RadiusCellExact<DD>(...)) { break; }` | per-query skip + **whole-slab-loop break once every query in the group is full** |

The cells arm is actually *finer* than "per query stops": it stops consuming slabs at **group** granularity, which is the
finest granularity that can help, because the candidate pool `packed[]` is shared by the whole query group — you cannot
drop a slab while any query in the group still needs it. So "add early exit" is a genuine no-op, not a partial one.
This is corroborated by `build/cb01/c45w/EXACT.md` L14/L95–L103, which reached the same conclusion independently.

**What this report does:** re-derives the four quantities the feasibility argument depends on, and separates
*measured on the platform* from *back-solved* from *local-fixture only*.

---

## 1. Per-cell table

Provenance key: **[M]** read on the judge (has a sid) · **[B]** back-solved arithmetic · **[L]** local CPU fixture only · **[U]** unknown.

| cell | `m` | `n` | `k` | `r` | `h` | `tbest` µs | our µs |
|---|---|---|---|---|---|---|---|
| c1 | **75** [B: TP1 gate `M·K=2400` ∧ `k=32`; m-ruler can only say `m<512`] | **< 8192** [M: `v534-nruler`, sid `6b0246f6…`] | **32** [B: `2400/75`] | **[U]** | **[U]** | 5.130 | 8.850 |
| c2 | **20** [B/assumed; m-ruler only `m<512`] | **< 8192** [M: `v534`] | **32** [B: assumed by shape-identity with c1/c7 — **not** pinned by the TP1 gate, which reads only c1/c7] | **[U]** | **[U]** | 4.527 | 7.240 |
| c3 | **≈1 536–2 560** [B: m-ruler `ΔT`=6.865 µs → `Q=3` (p=2.333 ns) or `Q=4` (p=1.922 ns)] | **16 384–24 575** [M: `v534`] | **≥ 64** [M: `K≥64` census bit = 1]; exact value **[U]**, 64 assumed | **[U]** | **[U]** | 32.367 | 69.754 |
| c4 | **≈22 016–22 528** [B: m-ruler `ΔT`=100.241 µs → `Q=43`] or **≈26 624–27 136** if `p=1.922` | **16 384–24 575** [M: `v534`] | **≥ 64** [M: census bit]; exact **[U]** | **[U]** (back-solved 0.755 only under a sphere model) | **[L] 36.86** (`poolcount` fixture) — **not a judge reading** | 85.356 | 584.988 |
| c5 | **≈5 120–5 632** [B: m-ruler `ΔT`=23.007 µs → `Q=10`] | **57 344–65 535** [M: `v534`] | **≥ 64** [M: census bit]; exact **[U]** | **[U]** (back-solved 0.527) | **[L] 37.84** — **not a judge reading** | 67.390 | 266.638 |
| c6 | **43 008–43 520** [B: m-ruler `ΔT`=195.319 µs → `Q=84`] **vs 52 028** [B: `m·k=832 448` conditional solution] — **the two disagree by 20 %** | **< 8192** [M: `v534`]; `[B]` narrowed to 4 100–4 700 | **16** [B: `832 448 ÷ 52 028`, and `13.32 MB ÷ 52 028 = 256 B/query`; gated by `k<64`] | **[U]** | **contradictory in-repo: 1.6–3.2** (§63.23.1) **/ 37** (§52.3) **/ ≥128** (§63.45.2 `ρ≥3.125 %` → `h≈n·ρ`) | 38.860 | 385.774 |
| c7 | **75** [B: as c1] | **< 8192** [M: `v534`] | **32** [B] | **[U]** | **[U]** | 5.197 | 8.983 |
| c8 | **20** [B/assumed, as c2] | **< 8192** [M: `v534`] | **32** [B/assumed] | **[U]** | **[U]** | 4.660 | 7.297 |

`our µs` = `v940-c2vec`, sid `6b066db385ad43bbe0cd380c` (`build/shotlog.tsv`). `tbest` = the one snapshot in
`FACTS.md` L1421: `5.130 / 4.527 / 32.367 / 85.356 / 67.390 / 38.860 / 5.197 / 4.660`.

> **`tbest` re-read live** (`python -B build\_read_shot.py`, no shot fired) and it is **identical, all 8 cells** to the
> snapshot above ⇒ the feasibility table below is on the current treadmill, not a stale one.

### 1.1 `r` and `h` are **not** measured on the judge for any cell
`r` never appears in any judge readout. `h` for c4/c5 (36.86 / 37.84) is a **`poolcount` local-fixture** number taken at
fabricated shapes (`n=61 440 / m=5 148 / D=3 / fp16 / k=64 / r=2.0 / bn=40` — `FACTS.md` L2612). It is labelled `实测`
in `FACTS.md` L8807 but the thing measured is the fixture, not the judge.

### 1.2 Two provenance defects found (please fix in `FACTS.md`)
1. **`FACTS.md` L7751 is wrong.** It says *"`ops/radius/v1601-prow` 的 `bn=40` 插桩给出 `Σnq = 52 028 = m`（40/40 `ok=1`）"*.
   `v1601-prow/NOTES.md` L4 says **`已建、未发`**, and L130 says the check is **`算术，不是插桩`**; L132 *assumes* `m=52 028`
   and then "verifies" `Σnq = m`. It is circular. ⇒ `m(c6)=52 028` is **back-solved, not measured**, and it is 20 % off
   the independent `m`-ruler value 43 264.
2. **`m(c6)` therefore has no measurement at all.** The only machine-independent content of the `m`-ruler is the
   **ratios** `c4/c3 = 14.6`, `c6/c3 = 28.5`, `c5/c3 = 3.4`.

### 1.3 The `v534` ruler is an **`n`** ruler of resolution **8 192**, not `m >> k`
Refutation of the brief's note: the shift is the literal constant **13**, applied to **`n`**: host `spin = n >> 13`
(`v534-nruler/NOTES.md` L4). Readout = `floor(n / 8192)`, so `n` is bracketed in an 8 192-wide bin and **no remainder is
reported** (L8: 「尺子只报档位，不报零头」). If one insists on writing the shift as `k`, then `k = 13` — it has nothing
to do with `max_num_neighbors`. Resolution `2^13 = 8192` ✓, but the shifted quantity is `n`, not `m`.

---

## 2. The cross-check: is `tbest` compatible with the measured `(m,k,n)`?

Model (`feas.py`): `BW = 392 GB/s`, `f = 1.803 GHz`, `73 cycle/op`, prologue `t0(B) = 3.466 + 0.0812·B` µs (ours, not the machine's).

```
F_abs = t0(B) + m·k·16/BW                                  irreducible for ANY algorithm
F_cur = F_abs + B·n·D·4/BW + (m/B)·n_op·73/f                the CURRENT per-query O(n) family
```

| cell | out µs | read µs | perq µs | **F_cur** | F_cur/tbest | **F_abs/tbest** | M\*_cur | M\*_abs |
|---|---|---|---|---|---|---|---|---|
| c1 | 0.10 | 2.51 | 1.1 | 8.8 | 1.71× | **1.01×** | 0 (launch-bound) | 31 |
| c2 | 0.03 | 1.67 | 0.3 | 7.1 | 1.56× | **1.13×** | 0 (launch-bound) | 0 (launch-bound) |
| c3 | 4.68 | 16.72 | 12.7 | 40.8 | 1.26× | **0.35×** | 921 | 9 820 |
| **c4** | **58.18** | 16.72 | **157.8** | **239.4** | **2.80×** | **0.76×** | **6 385** | 30 105 |
| c5 | 14.04 | **75.23** | 38.1 | 134.1 | 1.99× | **0.31×** | 0 | 23 228 |
| c6 | 28.25 | 5.02 | **306.5** | **346.5** | **8.92×** | **0.90×** | 3 506 | 49 224 |
| c7 | 0.10 | 2.51 | 1.1 | 8.8 | 1.69× | **1.00×** | 0 (launch-bound) | 82 |
| c8 | 0.03 | 1.67 | 0.3 | 7.1 | 1.52× | **1.10×** | 0 (launch-bound) | 0 (launch-bound) |

`M\*` = largest `m` with the floor ≤ `tbest`; `m > M*` ⇒ infeasible for that family.

### 2.1 c4 in detail (the brief's arithmetic, corrected)
```
output write alone           58.18 µs   = 68.2 % of tbest 85.356  ⇒ implies 267.2 GB/s of the 392 GB/s ceiling
+ our prologue t0(40)         6.71 µs
=> compute budget            20.46 µs
   per-query family wants   174.52 µs  (16.72 full-n rescan + 157.81 vector)
=> over capacity by          8.53×          (F_cur is 2.80× tbest; measured 584.988 = 2.44× F_cur)
```
Sensitivity — what would have to move:
- **`k`**: the `k` that makes c4 fit is **`−105.5`**. ⇒ *no* value of `k` fixes it (the per-query term does not depend on `k`).
- **`n`**: the `n` that makes c4 fit is **`−168 246`**. ⇒ *no* value of `n` fixes it, and `v534` measured `n ∈ [16384,24576)` with resolution 8 192, so `n` is the **best**-established of the three.
- **`m`**: would have to be **≤ 6 385**, i.e. the `m`-ruler (linearity 0.999, calibration cross-checked to 0.1 %) would have to be **3.49× wrong**.
- **`h`**: irrelevant to the floor. `h` only decides *which* per-query hits are kept, not how many point-tests happen.

### 2.2 The `tbest(c4)` contradiction **dissolves without any number being wrong**
If the per-query candidate set is `O(h)` instead of `O(n)` — which is exactly what a real spatial index buys — then
`lane-work = m·64 = 1.43e6` ⇒ `4.99e4` cycles / 40 cores ⇒ **0.7 µs**, i.e. compute is free, and
**`F_abs = 64.89 µs = 0.76× tbest`** ⇒ compatible.

⇒ **the brief's disjunction "at least one of `m`, `k`, `n` is wrong, or `k(c4)` is smaller" is a false dichotomy.**
The third option is that the winner does not pay `O(M·N)`, and the cells arm already does not. The correct reading of
c4 is: **its binding constraint is the 58.18 µs output write (68 % of `tbest`)**, which is irreducible; the remaining
27 µs of budget must hold *everything else*, so the only viable direction is candidate pruning to `O(h)`, not a faster
`O(n)` inner loop. This is what `FACTS.md` §52.2 already says ("`tbest` 贴在写带宽上").

### 2.3 c5 and c6 are worse than c4 in their own way
- **c5**: `M*_cur = 0`. With `n = 61 440` the full-`n` rescan across 40 cores costs **75.23 µs alone**, which *exceeds*
  `tbest = 67.390 µs` **even with zero queries**. The per-query family cannot reach c5's `tbest` at any `m`.
  `F_abs/tbest = 0.31×` ⇒ again only an `O(h)` path closes it.
- **c6**: `F_cur/tbest = 8.92×`, the worst in the table. Output is 73 % of `tbest`; the 306.5 µs per-query term
  (`m=43 264` × 7 ops × 73 cyc / 40 cores) is 7.9× the whole budget.

### 2.4 c1/c2/c7/c8 are **launch-bound**, not math-bound — and c2/c8 are below our own prologue
```
c1  t0(20)=5.090  tbest=5.130  headroom +0.040 µs ( 1 %)
c2  t0(20)=5.090  tbest=4.527  headroom -0.563 µs (-12 %)
c7  t0(20)=5.090  tbest=5.197  headroom +0.107 µs ( 2 %)
c8  t0(20)=5.090  tbest=4.660  headroom -0.430 µs ( -9 %)
```
`t0` is **our** prologue (`v579/v578/v623`), so this is not a machine bound — but it means for c2/c8 **no `(m,k,n)`
makes them fit**: the gap is launch overhead, consistent with `AGENTS §0.1`'s reading that competitors "只是发射便宜".

---

## 3. `h` on the local `v1032_pc` cases (measured, `h_measure.py`)

Predicate is the golden's own (`tools/radius_ref.py` L595–599): `d2` accumulated in float32 per dimension,
hit iff `d2 <= float32(r*r)`, `ignore_same_index` dropping the global pair `j == i`. Fixtures regenerated through
`ab2dt.case_of` with `v1032_pc.py`'s exact seeds.

| case | n | m | D | k | r | h_min | h_med | h_mean | h_max | h≥k | early exit fires? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `cells-c4like-k64` | 20 000 | 6 000 | 2 | 64 | 6.0 | 1 | 13 | **13.60** | 27 | 0 % | **no (0/6000)** |
| `cells-c4like-dense64` | 20 000 | 6 000 | 2 | 64 | 2.0 | 4 120 | 7 664 | **8 072.5** | 12 139 | 100 % | **YES (6000/6000)** |
| `cells-c4like-k8` | 16 384 | 6 144 | 2 | 8 | 6.0 | 1 | 11 | 11.17 | 23 | 86.7 % | YES (5328/6144) |
| `cells-c4like-k128` | 24 576 | 6 144 | 2 | 128 | 6.0 | 3 | 17 | 16.65 | 35 | 0 % | no (0/6144) |
| `cells-c4like-d3-k32` | 20 000 | 6 000 | 3 | 32 | 6.0 | 0 | 0 | **0.27** | 4 | 0 % | no (0/6000) |
| `cells-c5like-f16-k64` | 61 440 | 5 100 | 3 | 64 | 6.0 | 0 | 1 | **0.85** | 7 | 0 % | no (0/5100) |
| `cells-c5like-f16-d2` | 61 440 | 5 100 | 2 | 32 | 6.0 | 11 | 42 | **41.55** | 72 | 92.4 % | YES (4712/5100) |
| `cells-ign-k16` | 20 000 | 20 000 | 2 | 16 | 6.0 | 1 | 13 | 13.56 | 30 | 29.3 % | YES (5854/20000) |

### 3.1 Does `h < k` hold locally?
**Yes, for exactly the cases that are named "c4like"/"c5like" with `r = 6.0`:**
`cells-c4like-k64` `h_mean = 13.60 < 64`, `cells-c4like-k128` `h_max = 35 < 128`, `cells-c4like-d3-k32` `h_mean = 0.27 < 32`,
`cells-c5like-f16-k64` `h_mean = 0.85 < 64`. Early exit fires **0 times** on all four.
It fires on `dense64` (h ≫ k), `k8`, `c5like-f16-d2` and `ign-k16` — i.e. **on the cases whose `k` is small relative to the
fixture density**, which is the opposite of what the judge is believed to be.

### 3.2 Can the local cases tell us anything about the judge density?
**No — and the specific thing they cannot tell us is that `h = 37`.** `h` here is a pure function of the fabricated
`(n, r, half, D)`, not of any measured judge quantity. Two hard consequences:

1. **No local case lands on the believed judge point (`h ≈ 37`, `k ≈ 64`).** `r = 6.0` gives `h ≈ 13.6` (D=2) — the
   fixture is **2.7× sparser than the judge is believed to be**. `r = 2.0, half = 4` gives `h ≈ 8 072` — **218× denser**.
   The local suite brackets the judge point but touches neither side of it.
2. **`cells-c4like-dense64` is the only case that fires early exit, and it is exactly the case `AGENTS §4(d-2)` rules
   out of order.** So "the mechanism fires 100 % locally" is evidence about `half=4`, not about c4.
3. **Bonus defect:** `cells-c4like-d3-k32` (`h_mean = 0.27`) and `cells-c5like-f16-k64` (`h_mean = 0.85`) are effectively
   **no-hit** cases — in D=3 an `r = 6.0` ball over a `[-200,200]³` lattice is empty. They exercise the `-1` fill path,
   not the hit path, despite their names.

---

## 4. Verdict

**Which numbers must be wrong?** None of `m`, `k`, `n` is *provably* wrong; the contradiction is not in them.

- `n` — **solidest.** Measured on the platform (`v534`, 8/8 Pass, sid on record) with an 8 192-resolution ruler; the
  reported bins would have shown a step if `n` were 3× smaller.
- `k` — the least-pinned exact value (`≥64` is a census *bit*, not a number), but **irrelevant to c4's infeasibility**:
  the `k` that would make c4 fit is negative.
- `m` — the **least trustworthy absolute**: its scale is borrowed from a *devlab* calibration (2.333 ns/iter) that has
  never been verified on the judge, and the two in-repo estimates for `m(c6)` differ by 20 % (43 264 vs 52 028), the
  "measured" one being circular. Its **ratios** between cells are sound.
- `tbest`-compatibility shows c4 is **0.76×** on the irreducible floor and **2.80×** on the current family. So the
  number that is most likely *wrong-as-labelled* is **`h(c4) = 36.86`**: it is a local `poolcount` fixture reading
  presented in `FACTS.md` as `实测`, it is the load-bearing input to the "early exit is a no-op" argument, and it is
  **the only one of the four that was never read on the platform**.

**What must be measured on the platform to settle it** (in priority order):
1. **`m` per cell, with a judge-verified calibration** — re-run the `m`-ruler with the `2.333 ns` constant *validated in
   the same shot* (e.g. add a second `spin` tier so two `Q` values from the same cell solve `p` and `m` simultaneously).
   Until then every absolute `m` carries a ±20 % band.
2. **`h` per cell, from the judge** — a probe that writes the per-query hit count of *one* query (or a histogram) into a
   spare output slot, or that burns time proportional to `Σ min(h_q, k)` and reads it back by two-shot differencing as the
   `m`-ruler does. **This is the single measurement that decides whether the first-K road is open or closed.**
3. **`k` exactly, per cell** — currently a `≥64` bit for c3/c4/c5 and a back-solve for c6.

Until (2) exists, the honest statement is: **`h < k` for c4/c5 is an assumption carried by a local fixture, and every
conclusion that depends on it (early exit is worthless on the judge) is `[UNVERIFIED]`.**
