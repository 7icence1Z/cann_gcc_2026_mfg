# -*- coding: utf-8 -*-
"""band.py —— 量化「展开形式 vs 朴素链」的 bit 不一致率与跨界(flip)率。
无 NPU，纯 numpy float32 复现两种舍入序列：
  朴素链  d2n = fl(fl(a*a) + fl(b*b))                 a=fl(x0-y0) b=fl(x1-y1)
  展开式  d2e = fl(fl(fl(x0*x0)+fl(y0*y0)) - fl(2*x0*y0) ... )  —— 取结构最省 op 的写法：
          d2e = fl(fl(x2 + y2) + fl(-2*fl(x0*y0+x1*y1)))?  这里按实际可实现的 3-op 形态：
          t = fl(fl(x0*y0) + fl(x1*y1));  d2e = fl(fl(x2+y2) - fl(t+t))
  （x2/y2 是按块/按查询预计算的，故不计入每查询 op）
判据：d2n 与 d2e 相等 ⇒ 该点必然同判；不等 ⇒ 只有当它与 r2 落在同一 ulp 带里才会 flip。
"""
import numpy as np

rng = np.random.default_rng(20261129)


def f32(a):
    return np.float32(a)


def naive(x0, y0, x1, y1):
    a = (x0 - y0).astype(np.float32)
    b = (x1 - y1).astype(np.float32)
    return (a * a).astype(np.float32) + (b * b).astype(np.float32)


def expand(x0, y0, x1, y1, x2, y2):
    t = (x0 * y0).astype(np.float32) + (x1 * y1).astype(np.float32)
    tt = (t + t).astype(np.float32)
    return ((x2 + y2).astype(np.float32) - tt).astype(np.float32)


def run(name, x0, x1, y0, y1, r, loose=0.0):
    x0 = x0.astype(np.float32); x1 = x1.astype(np.float32)
    y0 = y0.astype(np.float32); y1 = y1.astype(np.float32)
    x2 = (x0 * x0).astype(np.float32) + (x1 * x1).astype(np.float32)
    y2 = (y0 * y0).astype(np.float32) + (y1 * y1).astype(np.float32)
    dn = naive(x0, y0, x1, y1)
    de = expand(x0, y0, x1, y1, x2, y2)
    r2 = np.float32(r) * np.float32(r)
    hd = dn <= r2
    he = de <= r2
    neq = (dn != de)
    flip = (hd != he)
    # 一个“保守放大门”能救多少：de <= r2*(1+loose) 的上升沿
    hit_n = int(hd.sum())
    print("%-26s N=%d  r=%.3f  不等率=%.3e  命中率=%.3e  flip=%d  (flip/命中=%.3e)"
          % (name, dn.size, r, neq.mean(), hd.mean(), int(flip.sum()),
             flip.sum() / max(hit_n, 1)))
    if neq.any():
        i = int(np.argmax(neq))
        print("      首个不等点 x=(%.9g,%.9g) y=(%.9g,%.9g) naive=%.9g expand=%.9g"
              % (x0[i], x1[i], y0[i], y1[i], dn[i], de[i]))
    return int(flip.sum())


N = 400000
# 1) 均匀 [-1,1]，r=0.126（µs 四格量级）
x0 = rng.uniform(-1, 1, N); x1 = rng.uniform(-1, 1, N)
y0 = rng.uniform(-1, 1, N); y1 = rng.uniform(-1, 1, N)
tot = 0
for r in (0.126, 1.0, 6.0):
    tot += run("uniform[-1,1]", x0, x1, y0, y1, r)
# 2) 整数格点（题面若不排除）
xi = rng.integers(-3, 4, N).astype(np.float32); yi = rng.integers(-3, 4, N).astype(np.float32)
xj = rng.integers(-3, 4, N).astype(np.float32); yj = rng.integers(-3, 4, N).astype(np.float32)
tot += run("int grid [-3,3]", xi, xj, yi, yj, 2.0)
# 3) 半格点 0.5
hx = (rng.integers(-6, 7, N) * 0.5).astype(np.float32)
hy = (rng.integers(-6, 7, N) * 0.5).astype(np.float32)
hx2 = (rng.integers(-6, 7, N) * 0.5).astype(np.float32)
hy2 = (rng.integers(-6, 7, N) * 0.5).astype(np.float32)
tot += run("half grid 0.5", hx, hx2, hy, hy2, 1.0)
# 4) 大坐标偏移（c4 的 r=6、坐标范围更大）—— 检验 (C/w)^2 放大
x0b = rng.uniform(-100, 100, N); x1b = rng.uniform(-100, 100, N)
y0b = rng.uniform(-100, 100, N); y1b = rng.uniform(-100, 100, N)
tot += run("uniform[-100,100]", x0b, x1b, y0b, y1b, 6.0)
print("TOTAL flips = %d" % tot)
