import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir, dt = sys.argv[6], sys.argv[7]
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)
r2 = np.float32(np.float32(r) * np.float32(r))
# pick r on a grid that keeps every |d2 - r2| far above the fp32 rounding floor
grid = np.arange(max(0.5, r - 1.0), r + 1.01, 0.02)
allacc = []
for i in range(m):
    d = xf - yf[i]
    acc = np.zeros(n, np.float32)
    for j in range(D):
        acc = (acc + (d[:, j] * d[:, j]).astype(np.float32)).astype(np.float32)
    allacc.append(acc)
mins = [np.min(np.abs(a - (g * g).astype(np.float32))) for g in grid for a in allacc]
mins = np.array(mins).reshape(len(grid), m)
marg = mins.min(axis=1)
best = int(np.argmax(marg))
r = float(grid[best]); r2 = np.float32(np.float32(r) * np.float32(r))
out = np.full((2, m * K), -1, np.int64)
filled = full = 0
for i in range(m):
    h = np.nonzero(allacc[i] <= r2)[0][:K]
    filled += len(h); full += int(len(h) == K)
    out[0, i * K:i * K + len(h)] = i
    out[1, i * K:i * K + len(h)] = h
x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % r)
print("ORACLE dt=%s m=%d K=%d n=%d D=%d r=%.3f margin=%.2e filled=%d/%d full_queries=%d"
      % (dt, m, K, n, D, r, marg[best], filled, m * K, full))
