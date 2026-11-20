import gzip, sys, pathlib
sys.path.insert(0, str(pathlib.Path("build").resolve()))
import _devlab

ORACLE = r'''import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir, dt = sys.argv[6], sys.argv[7]
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)

def acc_of(i, yf, xf, n, D):
    d = xf - yf[i]
    a = np.zeros(n, np.float32)
    for j in range(D):
        a = (a + (d[:, j] * d[:, j]).astype(np.float32)).astype(np.float32)
    return a

# ---- pick r on a grid so that no query sits near the threshold (sampled queries only,
#      memory stays O(n) instead of O(m*n) no matter how large m is) ----
grid = np.arange(max(0.5, r - 1.0), r + 1.01, 0.02)
g2 = (grid * grid).astype(np.float32)
NS = min(m, 32)
marg = np.full(len(grid), np.inf, np.float32)
for i in range(NS):
    a = acc_of(i, yf, xf, n, D)
    marg = np.minimum(marg, np.min(np.abs(a[:, None] - g2[None, :]), axis=0))
best = int(np.argmax(marg))
r = float(grid[best]); r2 = np.float32(np.float32(r) * np.float32(r))

out = np.full((2, m * K), -1, np.int64)
filled = full = 0; worst = np.inf
for i in range(m):
    a = acc_of(i, yf, xf, n, D)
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
'''

gzb = gzip.compress(ORACLE.encode("utf-8"))
import base64
b64 = base64.b64encode(gzb).decode()
cmd = (
    "printf '%s' '" + b64 + "' | base64 -d > /tmp/o4.gz && "
    "gunzip -f /tmp/o4.gz && cp -f /tmp/o4 /workspace/dsh/bin/oracle3.py && "
    "wc -c /workspace/dsh/bin/oracle3.py && "
    "/usr/local/python3.12.16/bin/python3 -c 'import ast,io;ast.parse(io.open(\"/workspace/dsh/bin/oracle3.py\").read());print(\"SYNTAX OK\")'"
)
r = _devlab.sh(cmd, timeout=120)
print(r.get("out", ""))
print("ERR", str(r.get("err", ""))[:300])
