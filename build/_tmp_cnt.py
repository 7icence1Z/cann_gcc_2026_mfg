import io, numpy as np
p = r"build/v2202_suite/_out/c4ilv_c4-n24576-m1280.txt"
t = io.open(p).read().split()
E = int(t[0]); m = E // 64
a = np.array([int(x) for x in t[1:]], dtype=np.int64).reshape(2, E)
idx = a[0].reshape(m, 64)
nohit = int(((idx == -1).all(axis=1)).sum())
print("E=%d m=%d 全 -1 行=%d  %d" % (E, m, nohit, m - nohit))
cnt = (idx != -1).sum(axis=1)
print("命中数分布: min=%d max=%d mean=%.1f  cnt==64 的行=%d" % (cnt.min(), cnt.max(), cnt.mean(), int((cnt==64).sum())))
print("前 20 行命中数:", cnt[:20].tolist())
print("row1 (dist) 前 8 个:", a[1][:8].tolist())
