import struct
import numpy as np

x = np.fromfile(r"D:\cann_gcc_2026_mfg\devlab_tmp\c3x.bin", dtype=np.float16).astype(np.float64)
y = np.fromfile(r"D:\cann_gcc_2026_mfg\devlab_tmp\c3y.bin", dtype=np.float16).astype(np.float64)
xp = x.reshape(-1, 2)
yp = y.reshape(-1, 2)
print("n pts", xp.shape, "n q", yp.shape)
print("pt bbox x", xp[:, 0].min(), xp[:, 0].max(), " y", xp[:, 1].min(), xp[:, 1].max())
print("q  bbox x", yp[:, 0].min(), yp[:, 0].max(), " y", yp[:, 1].min(), yp[:, 1].max())
lo = xp.min(axis=0)
hi = xp.max(axis=0)
out = (yp[:, 0] < lo[0]) | (yp[:, 0] > hi[0]) | (yp[:, 1] < lo[1]) | (yp[:, 1] > hi[1])
idx = np.nonzero(out)[0]
print("queries outside point bbox:", len(idx), idx[:40])
print("rows 318..346 y:", np.round(yp[318:346], 3).tolist())
print("uniq grid step sample:", np.unique(np.round(np.diff(np.sort(xp[:, 0]))[:5], 6)))
