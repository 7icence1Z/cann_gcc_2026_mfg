# -*- coding: utf-8 -*-
"""v357 块 AABB 预筛：**按 N 扫描**的跳过率与预估提速（决定这一发该不该打）。

关键结构：块是**下标连续**的（不是空间分块）⇒ 每块的 AABB = 该块 2048 个随机点的包围盒。
  · N 小（块少）⇒ 每块都横跨整个域 ⇒ 盒与任何球都相交 ⇒ 跳过率 ≈ 0（**这一发就是白打**）。
  · N 大（块多）⇒ 每块只占域的一小部分 ⇒ 盒紧 ⇒ 跳过率很高（**这一发就是大赚**）。
域边长 E 按「r=1 内平均邻居数 = 目标值」反解：density = N / E^D，neigh = density · V_D · r^D。
"""
import sys
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
rng = np.random.default_rng(20261120)
NB = 2048


def vol_unit(D):
    return {2: np.pi, 3: 4.0 / 3.0 * np.pi}[D]


def trial(N, D, r=1.0, want_neigh=32.0, nq=200):
    E = (N * vol_unit(D) * r ** D / want_neigh) ** (1.0 / D)
    nb = N // NB
    X = rng.uniform(0.0, E, size=(N, D))
    Y = rng.uniform(0.0, E, size=(nq, D))
    Xb = X[: nb * NB].reshape(nb, NB, D)
    mn = Xb.min(axis=1)                      # (nb, D)
    mx = Xb.max(axis=1)
    rtest = r * r * 1.004
    # 盒距离（与 CPP 逐行同形），对每个查询、每个块
    lo = np.maximum(mn[None, :, :], Y[:, None, :])       # (nq, nb, D)
    hi = np.minimum(mx[None, :, :], Y[:, None, :])
    d2b = ((lo - hi) ** 2).clip(min=0.0).sum(axis=2)      # y 在盒内该维贡献 0
    skipped = d2b > rtest                                  # (nq, nb)
    frac = skipped.mean()
    # 真命中校验：抽样 40 个查询，逐块算真实是否命中，检查"跳过却没命中被漏"
    bad = 0
    for i in range(min(40, nq)):
        d2 = ((Xb - Y[i]) ** 2).sum(axis=2)               # (nb, NB)
        hit = (d2 <= r * r).any(axis=1)
        bad += int((skipped[i] & hit).sum())
    base = nq * nb * 0.109 * NB
    cost = 3.0 * N * 8.0                                   # 预算表：3N 次标量读
    new = nq * nb * (1.0 - frac) * 0.109 * NB + cost
    return E, nb, frac, bad, base / new


print('r=1.0，每查询平均 32 邻居（题面 attr 口径）；块宽固定 2048 点')
print('%-9s %-3s %-4s %-8s %-9s %-9s %-9s %s' % ('N', 'D', '块数', '域边长E', '块边长', 'skip率', '漏命中', '预估提速'))
for D in (2, 3):
    for N in (16384, 65536, 262144, 524288, 1000000):
        E, nb, frac, bad, sp = trial(N, D)
        w = E / nb ** (1.0 / D)
        print('%-9d %-3d %-4d %-8.1f %-9.2f %-9.3f %-9d %.2f×' % (N, D, nb, E, w, frac, bad, sp))
    print()

print('补充：若邻居数目标更低（稀疏云，更接近"答多为 -1"的情形），for D=3')
for want in (1.0, 4.0, 32.0):
    E, nb, frac, bad, sp = trial(1000000, 3, want_neigh=want, nq=120)
    print('  want_neigh=%-5.1f E=%-7.1f skip=%.3f 漏=%d 提速=%.2f×' % (want, E, frac, bad, sp))
