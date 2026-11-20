# -*- coding: utf-8 -*-
"""v357 块 AABB 预筛的**离线模型**：验证「盒距离 > r ⇒ 该块零命中」这条等价性，
并估计不同数据分布下的**跳过率**（决定这一发值不值得）。

注意：这不是 AscendC 仿真，它只验数学（等价性 + 收益量级），代码层只能靠 `_syn342.py` 与逐行读。
"""
import sys
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')

rng = np.random.default_rng(20261120)


def run(D=2, NB=2048, nblk=8, r=1.0, mode='uniform', nq=4000):
    N = NB * nblk
    E = 1000.0                      # 域边长
    if mode == 'uniform':
        X = rng.uniform(0.0, E, size=(N, D))
    elif mode == 'clustered':
        X = rng.normal(0.0, E * 0.05, size=(N, D))
        X[: N // 10] = rng.uniform(0.0, E, size=(N // 10, D))   # 10% 撒全场
    elif mode == 'line':
        X = np.zeros((N, D))
        X[:, 0] = rng.uniform(0.0, E, N)
        X[:, 1:] = rng.uniform(0.0, E * 0.001, size=(N, D - 1))
    Y = rng.uniform(0.0, E, size=(nq, D))
    rtest = r * r * 1.004

    mn = np.empty((nblk, D))
    mx = np.empty((nblk, D))
    for b in range(nblk):
        blk = X[b * NB:(b + 1) * NB]
        mn[b] = blk.min(axis=0)
        mx[b] = blk.max(axis=0)

    skip = 0
    bad = 0
    for i in range(nq):
        y = Y[i]
        for b in range(nblk):
            blk = X[b * NB:(b + 1) * NB]
            d2 = ((blk - y) ** 2).sum(axis=1)
            has_hit = bool((d2 <= r * r).any())
            # 代码里的盒距离（与 CPP 逐行同形）
            d2b = 0.0
            for k in range(D):
                if y[k] < mn[b][k]:
                    t = mn[b][k] - y[k]
                    d2b += t * t
                elif y[k] > mx[b][k]:
                    t = y[k] - mx[b][k]
                    d2b += t * t
            skipped = d2b > rtest
            if skipped:
                skip += 1
                if has_hit:
                    bad += 1                      # 漏命中 = 致命 bug
    frac = skip / float(nq * nblk)
    # 稠密扫成本模型：每 (查询,块) = 0.109*NB cycle；预算表 = 3*N 次标量读 * 8 cycle
    base = nq * nblk * 0.109 * NB
    new = nq * nblk * (1.0 - frac) * 0.109 * NB + 3.0 * N * 8.0 * 1.0
    return frac, bad, base, new


print('%-10s %-3s %-8s %-8s %-9s %-9s %s' % ('mode', 'D', 'skip率', '漏命中', '基线cycles', '预筛cycles', '预估提速'))
for mode in ('uniform', 'clustered', 'line'):
    for D in (2, 3):
        f, bad, base, new = run(D=D, mode=mode)
        print('%-10s %-3d %-8.3f %-8d %-9.3e %-9.3e %.2f×' % (mode, D, f, bad, base, new, base / new))

print()
print('r 扫描（uniform, D=3, 8 块）：')
for r in (0.5, 1.0, 5.0, 20.0, 50.0, 100.0, 200.0):
    f, bad, base, new = run(D=3, r=r, mode='uniform')
    print('  r=%6.1f  skip=%.3f  漏=%d  提速=%.2f×' % (r, f, bad, base / new))
