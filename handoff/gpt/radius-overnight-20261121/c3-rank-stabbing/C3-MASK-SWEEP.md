# Query mask setup by interval endpoints

For each numeric axis, occupied bins contain actual assigned extrema. Ordered
minima and maxima make eligible occupied bins contiguous per query. Find the
first eligible bin from the lower side and first excluded bin from the upper
side using the original rounded FP32 subtraction and square predicates.
XOR the query bit into difference markers at both endpoints and prefix XOR;
restore zero masks to empty slots. Fewer than 12 occupied bins, fewer than
four active queries, or unordered extrema take the unchanged direct path.
None of the point routing, per-tile Cap128 fallback, indices, or FP32 exact
tests changes. This is not the point bitmap transpose.

Run python3 -B mask_sweep.py. 1,920 CPU axis-table cases agree, including
signed zeros, empty slots, disorder fallback and adjacent thresholds. The
48 paired replay cases produce identical two-row outputs vs dense oracle,
and exact candidate/overflow/point-distance counts per owner. The original
numeric results reproduce byte for byte.

| N=5800 M=240 Q=30 | Max axis predicates | Peak weighted total |
|---|---:|---:|
| Full-span sparse | 2880 → 1509 | 97936 → 94471 (-3.54%) |
| Full-span medium | 2880 → 1494 | 103446 → 99981 (-3.35%) |
| Clipped medium | 5130 → 1778 | 111666 → 102633 (-8.09%) |
| Clipped medium + outliers | 5190 → 1784 | 111846 → 102662 (-8.21%) |
| Clipped broad | 1292 → 654 | 140730 → 139232 (-1.06%) |

Totals use the existing CPU weights; substitute 3 per search decision,
1 per monotonicity check, marker toggle, initialization word, and sweep XOR.
Direct and search decisions and code generation can have very different
costs on hardware. Search does dependent indexed loads and could easily
lose versus direct. At 24.4 µs of old scan budget, even 8.21% of that entire
budget is ~2.0 µs; the held goal needs ~8.7 µs end to end versus v464 repeat.
This is a dependent optimization only, not an independent device or judge
candidate. No CANN compilation, device measurement or Judge submission.
