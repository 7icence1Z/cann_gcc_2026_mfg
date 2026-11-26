
import sys, math
from pathlib import Path
import numpy as np
d, dtype, rs, n, m, k, D, fill = sys.argv[1:9]
n, m, k, D = int(n), int(m), int(k), int(D)
r = np.float32(float(rs)); fill = float(fill)
t = np.float16 if dtype == "fp16" else np.float32
if D == 2:
    S = math.sqrt(math.pi * float(r) ** 2 * n / (fill * k))
else:
    S = (4.0 / 3.0 * math.pi * float(r) ** 3 * n / (fill * k)) ** (1.0 / 3.0)
rng = np.random.RandomState(2026)
x = (rng.rand(n, D) * S).astype(t)
y = (rng.rand(m, D) * S).astype(t)
xf = x.astype("f4"); yf = y.astype("f4")
r2 = np.float32(r) * np.float32(r)
ref = np.full((2, m, k), -1, np.int64)
for i in range(m):
    v = ((xf - yf[i]) ** 2).sum(1)
    ids = np.flatnonzero(v <= r2)[:k]
    ref[0, i, :len(ids)] = i
    ref[1, i, :len(ids)] = ids
p = Path(d); p.mkdir(parents=True, exist_ok=True)
x.tofile(p / "x.bin"); y.tofile(p / "y.bin"); ref.tofile(p / "ref.bin")
np.array([0, n], "i8").tofile(p / "ptrx.bin"); np.array([0, m], "i8").tofile(p / "ptry.bin")
(p / "r.txt").write_text(rs + "\n")
print(d, "fill=%.3f" % (np.count_nonzero(ref[1] >= 0) / float(m * k)), "S=%.3f" % S)

