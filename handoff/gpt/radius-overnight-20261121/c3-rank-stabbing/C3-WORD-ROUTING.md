# C3 emitter transpose: not a device candidate

Keep bin geometry, bounds, Cap128 per original tile, fallback, exact distance
and output unchanged. Build one original-order bitmap per declared bin per
axis. For each query OR admitted bins on each axis, then intersect X and Y.
Visit words and set bits ascending. When running popcount crosses 128, use
the dense query before any visible output. Point scatter is the control.

Run python3 -B word_emit.py. 48 paired fixtures match independent dense oracle
on both rows. Exact-pair, padded-lane and fallback counts agree per owner.
Both previous CPU logs (54 original, 42 numeric) reproduce byte for byte.

At N=5800, M=240, Q=30, full-span geometry:
- Sparse: 25,536 → 36,362 route proxy (+42%).
- Medium: 30,578 → 47,897 (+57%); 12,649 bitmap word loads, 11,600 bin
  updates and 2,730 intersections on the arm's worst owner.
- Diagonal X / cross-quadrant queries: both axis masks populated but their
  intersection is empty. Zero candidate appends in both arms; route proxy
  23,200 → 31,374 (+35%).
- All 48 comparisons favor point scatter at the declared weights: 4/probe,
  2/emit, one per bitmap zero, bin update, query membership test, word-load +
  OR, word intersection and nonzero popcount. Not NPU prices. Counting a
  scalar read-modify-write as one and load+OR as one favors the transpose.

Only reopen if a device implementation can build both bitmap tables without
per-point scalar read-modify-write and beat point scattering including all
setup/extraction on the busiest owner. A prefix XOR over query bits would
change setup only, not this point emission mechanism.
