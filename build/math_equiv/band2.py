# -*- coding: utf-8 -*-
"""band2.py —— 分块搜 flip：把「展开式 vs 朴素链」的不等点里，真正跨过 r^2 的找出来，
给出**每对采样**的 flip 经验率，再用它乘各格实际评估对数量算「一发 WA 概率」。
"""
import numpy as np

rng = np.random.default_rng(7)


def f32(x):
    return x.astype(np.float32)


def stats(N, L, r):
    """坐标 uniform[-L,L]，返回 (不等率, flip率, 命中率)"""
    tot_neq = tot_flip = tot_hit = 0
    r1 = np.float32(r); r2 = np.float32(r1 * r1)
    for _ in range(N // 2000000):
        x0 = f32(rng.uniform(-L, L, 2000000)); x1 = f32(rng.uniform(-L, L, 2000000))
        y0 = f32(rng.uniform(-L, L, 2000000)); y1 = f32(rng.uniform(-L, L, 2000000))
        a = f32(x0 - y0); b = f32(x1 - y1)
        dn = f32(f32(a * a) + f32(b * b))
        x2 = f32(f32(x0 * x0) + f32(x1 * x1))
        y2 = f32(f32(y0 * y0) + f32(y1 * y1))
        t = f32(f32(x0 * y0) + f32(x1 * y1))
        de = f32(f32(x2 + y2) - f32(t + t))
        tot_neq += int((dn != de).sum())
        tot_flip += int(((dn <= r2) != (de <= r2)).sum())
        tot_hit += int((dn <= r2).sum())
    n = (N // 2000000) * 2000000
    return tot_neq / n, tot_flip / n, tot_hit / n, tot_flip


for (L, r, tag) in [(-1, 0.126, "us4 (r=0.126)"), (1, 1.0, "mid  (r=1)"),
                    (100, 6.0, "c4-like (r=6, L=100)"), (1000, 6.0, "wide (r=6, L=1000)")]:
    L = abs(L)
    neq, fl, hit, nf = stats(20_000_000, L, r)
    print("%-22s N=2e7  不等率=%.4f  flip率=%.3e  命中率=%.4f  实到 flip=%d"
          % (tag, neq, fl, hit, nf))
