"""oracle_x —— 精确 r 的 ground truth（稀疏 fixture 的唯一正道）。

和 h70 里的 oracle3.py 的区别：
  oracle3 会在 [max(0.5, r-1), r+1] 的网格上挑一个「离最近点对距离最远」的 r，
  ⇒ **它造不出稀疏 fixture**（网格下限 0.5，而我们需要的稀疏 r ≈ 0.1），
  且它会把 r 写进 r.txt，调用方必须用那个 r 去跑 driver2，否则全是 MM。
本脚本：完全用调用方给的 r，只做分块累加（避免 m×n 爆内存），first-K 按扫描序。

用法：oracle_x.py m K n D r outdir fp32|fp16
输出：x.bin y.bin ptrx.bin ptry.bin ref.bin r.txt，并打印命中率统计。
"""
import sys

import numpy as np

m, K, n, D = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
r = float(sys.argv[5])
outdir, dt = sys.argv[6], sys.argv[7]
npdt = np.float16 if dt == "fp16" else np.float32

rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf, yf = x.astype(np.float32), y.astype(np.float32)
r2 = np.float32(np.float32(r) * np.float32(r))

out = np.full((2, m * K), -1, np.int64)
filled = full = 0
CH = 256
for c0 in range(0, m, CH):
    c1 = min(m, c0 + CH)
    d = yf[c0:c1, None, :] - xf[None, :, :]          # (c, n, D) fp32
    acc = np.zeros((c1 - c0, n), np.float32)
    for j in range(D):
        acc = (acc + (d[:, :, j] * d[:, :, j]).astype(np.float32)).astype(np.float32)
    for t in range(c1 - c0):
        h = np.nonzero(acc[t] <= r2)[0][:K]
        i = c0 + t
        filled += len(h)
        full += int(len(h) == K)
        out[0, i * K:i * K + len(h)] = i
        out[1, i * K:i * K + len(h)] = h

x.tofile(outdir + "/x.bin")
y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%g\n" % r)
print("ORACLE_X dt=%s m=%d K=%d n=%d D=%d r=%g hits=%d/%d avg=%.1f/query full_q=%d fill_ratio=%.3f"
      % (dt, m, K, n, D, r, filled, m * K, filled / max(1, m), full, filled / float(m * K)))
