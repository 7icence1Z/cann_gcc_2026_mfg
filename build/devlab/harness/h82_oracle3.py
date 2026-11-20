import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir, dt = sys.argv[6], sys.argv[7]
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)


def acc_of(i):
    d = xf - yf[i]
    a = np.zeros(n, np.float32)
    for j in range(D):
        a = (a + (d[:, j] * d[:, j]).astype(np.float32)).astype(np.float32)
    return a


# Pick r on a grid so no query sits near the threshold.  Sampled over <=32 queries and
# streamed one query at a time, so memory stays O(n) even when m is 3720.
grid = np.arange(max(0.5, r - 1.0), r + 1.01, 0.02)
g2 = (grid * grid).astype(np.float32)
NS = min(m, 32)
marg = np.full(len(grid), np.inf, np.float32)
for i in range(NS):
    a = acc_of(i)
    marg = np.minimum(marg, np.min(np.abs(a[:, None] - g2[None, :]), axis=0))
best = int(np.argmax(marg))
r = float(grid[best]); r2 = np.float32(np.float32(r) * np.float32(r))

out = np.full((2, m * K), -1, np.int64)
filled = 0; full = 0; worst = np.inf
for i in range(m):
    a = acc_of(i)
    worst = min(worst, float(np.min(np.abs(a - r2))))
    h = np.nonzero(a <= r2)[0][:K]
    filled += len(h); full += int(len(h) == K)
    out[0, i * K:i * K + len(h)] = i
    out[1, i * K:i * K + len(h)] = h

x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % r)
print("ORACLE dt=%s m=%d K=%d n=%d D=%d r=%.3f margin_sampled=%.2e margin_all=%.2e filled=%d/%d full_q=%d"
      % (dt, m, K, n, D, r, marg[best], worst, filled, m * K, full))
