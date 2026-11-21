#!/usr/bin/env python3
"""A2 fixture generator -- remote 2d0348f3 point 3, "two matched cells".

Two arms over IDENTICAL point/query geometry, identical n/m/K/D/r/blockDim/layout,
both scanning EVERY tile (hit count stays below K, so the K-completion early exit
never fires in either arm):

  A : zero hits          -- every query sees 0 points inside r, all K slots empty (-1,-1)
  B : K-1 hits per query -- every query sees exactly K-1 points inside r, 1 slot empty

Same instruction path, same bytes moved; the only difference is whether the
GatherMask output is non-empty and how many scalar index reads / slot stores follow.
So wall(B) - wall(A) prices the hit path alone: index read + dedup check + store
position + the wait after it.

Geometry is chosen so no accidental neighbours exist: queries sit on a jittered
grid of pitch PITCH, hit points sit within NEAR of their own query, and
PITCH - 2*JIT - NEAR > r  (so a query can never see another query's points) and
NEAR < r (so its own points always hit).

usage: gen_a2.py <outdir> <m> <K> <n> <D> <arm:A|B>
"""
import sys
import numpy as np

outdir, m, K, n, D, arm = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6].upper()
assert arm in ("A", "B")
assert D in (2, 3)

R = np.float32(0.5)          # radius
NEAR = 0.04                  # max |delta| of a hit point from its query  (< R)
PITCH = 2.0                  # grid pitch
JIT = 0.2                    # query jitter
NHIT = K - 1 if arm == "B" else 0

rs = np.random.RandomState(20261121)
need = m * NHIT              # points consumed by the hit cluster
assert need <= n, "fixture impossible: m*(K-1)=%d > n=%d" % (need, n)

# ---- queries on a jittered grid, so pairwise distance is bounded below ----
side = int(np.ceil(np.sqrt(m)))
gx, gy = np.meshgrid(np.arange(side), np.arange(side))
grid = np.stack([gx.ravel()[:m], gy.ravel()[:m]], axis=1).astype(np.float32) * PITCH
y = np.zeros((m, D), np.float32)
y[:, :2] = grid + rs.uniform(-JIT, JIT, size=(m, 2)).astype(np.float32)
if D == 3:
    y[:, 2] = rs.uniform(0.0, 1.0, size=m).astype(np.float32)

# ---- points: NHIT cluster points per query + the rest parked far away ----
x = np.full((n, D), 1.0e4, np.float32)          # "far away" filler, never in range
d2_sep = (PITCH - 2.0 * JIT - NEAR) ** 2
xhit = np.zeros((need, D), np.float32)
for i in range(m):
    d = rs.uniform(-NEAR, NEAR, size=(NHIT, D)).astype(np.float32)
    xhit[i * NHIT:(i + 1) * NHIT] = y[i] + d
np.random.RandomState(7).shuffle(xhit)          # splay the hits across the whole j range
x[:need] = xhit                                 # hits occupy j < need, filler after

# ---- reference: row0 = global query id, row1 = j, empty slots -1 ----
out = np.full((2, m * K), -1, np.int64)


def acc_of(i):
    d = x.astype(np.float32) - y[i]
    a = np.zeros(n, np.float32)
    for c in range(D):
        a = a + (d[:, c] * d[:, c]).astype(np.float32)
    return a


r2 = np.float32(R * R)
filled = 0
full = 0
worst = np.inf
for i in range(m):
    a = acc_of(i)
    h = np.nonzero(a <= r2)[0]                  # already j-ascending
    assert len(h) == NHIT, "query %d sees %d hits, wanted %d (geometry leaked)" % (i, len(h), NHIT)
    assert np.min(np.abs(a - r2)) > 1e-3, "query %d sits on the threshold" % i
    worst = min(worst, float(np.min(np.abs(a - r2))))
    filled += len(h)
    full += int(len(h) == K)
    out[0, i * K:i * K + len(h)] = i
    out[1, i * K:i * K + len(h)] = h

assert full == 0, "some query reached K hits -- the early exit would fire and break the pairing"
assert filled == need

x.tofile(outdir + "/x.bin")
y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % R)
print("A2ARM arm=%s m=%d K=%d n=%d D=%d r=%.3f hits_per_query=%d total_hits=%d filled=%d/%d full_q=%d margin=%.2e"
      % (arm, m, K, n, D, R, NHIT, filled, filled, m * K, full, worst))
