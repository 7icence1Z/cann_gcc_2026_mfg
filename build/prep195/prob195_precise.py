# -*- coding: utf-8 -*-
"""k=16/32 的精确尾概率在 float 下下溢 => 用 Decimal 高精度再算一遍，给出量级。"""
import math
from decimal import Decimal, getcontext

getcontext().prec = 60
E1, HITS = 2400, 291


def count_all_le(M, n, u):
    prev = [0] * (n + 1)
    prev[0] = 1
    for _ in range(M):
        cur = [0] * (n + 1)
        for s in range(n + 1):
            ps = prev[s]
            if ps == 0:
                continue
            for t in range(0, min(u, n - s) + 1):
                cur[s + t] += ps * math.comb(s + t, t)
        prev = cur
    return prev[n]


for k in (4, 8, 16, 32):
    M = E1 // k
    lam = HITS / M
    for u, tag in ((k - 1, ">=k"), (k, ">=k+1")):
        num = count_all_le(M, HITS, u)
        den = M ** HITS
        q = Decimal(num) / Decimal(den)          # P(全部 <= u)
        one_minus = Decimal(1) - q
        print("k=%2d M=%3d lambda=%.3f  P(存在 cnt %s) = %s   [%s]"
              % (k, M, lam, tag, f"{one_minus:.4E}", "精确多项式/Decimal"))
    print()
