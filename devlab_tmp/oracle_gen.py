"""Fixture generator with exact r (no rewriting) + batch pointers + ignore_same_index.

usage: oracle_gen.py m K n D r outdir fp32|fp16 [bx] [by] [ignSame] [mode]
  bx, by  : number of x / y segments (default 1,1 == single batch [0,n]/[0,m])
  ignSame : if 1, skip the pair whose global index is equal (j == i)
  mode    : batch  (default) = pair only inside the same batch window
            global          = every query scans ALL n points
"""
import sys

import numpy as np

m, K, n, D, r = (int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]),
                 int(sys.argv[4]), float(sys.argv[5]))
outdir, dt = sys.argv[6], sys.argv[7]
bx = int(sys.argv[8]) if len(sys.argv) > 8 else 1
by = int(sys.argv[9]) if len(sys.argv) > 9 else 1
ign = int(sys.argv[10]) if len(sys.argv) > 10 else 0
mode = sys.argv[11] if len(sys.argv) > 11 else "batch"

npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf = x.astype(np.float32)
yf = y.astype(np.float32)
r2 = np.float32(np.float32(r) * np.float32(r))


def edges(total, parts):
    return [(total * i) // parts for i in range(parts + 1)]


px = edges(n, bx)
py = edges(m, by)
out = np.full((2, m * K), -1, np.int64)
filled = 0
worst = np.inf
for b in range(by):
    y0, y1 = py[b], py[b + 1]
    if mode == "batch":
        x0, x1 = px[min(b, bx - 1)], px[min(b, bx - 1) + 1]
    else:
        x0, x1 = 0, n
    xs = xf[x0:x1]
    for i in range(y0, y1):
        d = xs - yf[i]
        a = np.zeros(x1 - x0, np.float32)
        for j in range(D):
            a = (a + (d[:, j] * d[:, j]).astype(np.float32)).astype(np.float32)
        worst = min(worst, float(np.min(np.abs(a - r2))))
        idx = np.nonzero(a <= r2)[0]
        if ign:
            idx = idx[idx + x0 != i]
        h = idx[:K] + x0
        if len(h):
            out[0, i * K:i * K + len(h)] = i
            out[1, i * K:i * K + len(h)] = h
            filled += len(h)

x.tofile(outdir + "/x.bin")
y.tofile(outdir + "/y.bin")
np.array(px, np.int64).tofile(outdir + "/ptrx.bin")
np.array(py, np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
print(("ORACLE dt=%s m=%d K=%d n=%d D=%d r=%g bx=%d by=%d ign=%d mode=%s "
       "fill=%.4f margin=%.2e")
      % (dt, m, K, n, D, r, bx, by, ign, mode, filled / float(m * K), worst))
