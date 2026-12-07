"""mb cell check (runs on the devlab machine):
    python3 _v414_mbcheck.py /workspace/dsh/harness/v414-faith/data_mb

Question it answers: did the multi-batch path really open?  With bx = by = 2 and
py = [0, 20, 40] the batched rule gives query i >= 20 a window of
[px[1], px[2]) = [2046, 4093); a plain single-batch full scan would give it hits
anywhere in [0, 4093).  So we just look at where the row1 indices actually land.
"""
import os
import sys

import numpy as np

d = sys.argv[1]
raw = open(os.path.join(d, "meta.txt")).read()
meta = {}
for line in raw.splitlines():
    p = line.split()
    if p:
        meta[p[0]] = p[1:]
px = np.array([int(v) for v in meta["px"]], dtype=np.int64)
py = np.array([int(v) for v in meta["py"]], dtype=np.int64)
n = int(meta["n"][0]); m = int(meta["m"][0]); k = int(meta["k"][0])
bx = len(px) - 1; by = len(py) - 1
out = np.fromfile(os.path.join(d, "cap_A_out.bin"), dtype=np.int64).reshape(2, m * k)
r0, r1 = out[0], out[1]

print("bx=%d by=%d px=%s py=%s n=%d m=%d k=%d" % (bx, by, list(px), list(py), n, m, k))
ok_row0 = ok_win = ok_asc = 0
tot = 0
for i in range(m):
    b = int(np.searchsorted(py, i, "right")) - 1
    b = min(b, by - 1)
    lo, hi = int(px[b]), int(px[b + 1])
    js = r1[i * k:(i + 1) * k]
    ii = r0[i * k:(i + 1) * k]
    filled = js >= 0
    tot += 1
    if np.all(ii[filled] == i):
        ok_row0 += 1
    if np.all((js[filled] >= lo) & (js[filled] < hi)):
        ok_win += 1
    if np.all(np.diff(js[filled]) > 0):
        ok_asc += 1
    if i in (0, 19, 20, 39):
        print("  q=%2d b=%d win=[%d,%d) filled=%2d j_min=%s j_max=%s" % (
            i, b, lo, hi, int(filled.sum()),
            js[filled].min() if filled.any() else "-",
            js[filled].max() if filled.any() else "-"))
# structural check: v373 ships the v313 "head = global F[0:c], tail = wrap from
# xbe" order, so the SET of written j must equal ALL global hits (both batches),
# while the ORDER is not ascending.  A plain single-batch full scan would be
# ascending AND the same set => the order is the discriminator.
xk = (np.fromfile(os.path.join(d, "x.bin"), dtype=np.float32).astype(np.float64)).reshape(n, -1)
yk = (np.fromfile(os.path.join(d, "y.bin"), dtype=np.float32).astype(np.float64)).reshape(m, -1)
r2 = np.float32(0.02) * np.float32(0.02)
r2 = float(r2)
same_set = 0
for i in range(m):
    dd = ((xk - yk[i]) ** 2).sum(axis=1)
    hits = np.nonzero(dd <= r2)[0]
    js = r1[i * k:(i + 1) * k]
    got = js[js >= 0]
    if len(got) == len(hits) and set(got.tolist()) == set(hits.tolist()):
        same_set += 1
    if i < 3:
        print("  q=%d  hits(all)=%s" % (i, hits.tolist()))
        print("        got      =%s" % (got.tolist(),))
print("set(j) == all global hits  %d/%d  (order differs from ascending => wrap)" % (same_set, tot))
print("row0==i          %d/%d" % (ok_row0, tot))
print("j inside window  %d/%d   <-- 0 here would mean seg did NOT open" % (ok_win, tot))
print("j ascending      %d/%d" % (ok_asc, tot))
