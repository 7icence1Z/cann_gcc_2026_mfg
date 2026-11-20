# -*- coding: utf-8 -*-
"""① 蒙特卡洛交叉验证 DP；② 分岔的"更强"条件：cnt>=k+1 且 K 近集合 != 扫描序前 K。
   随机置换下 P(k 个最近的全部落在前 k 个索引位) = 1 / C(cnt, k)。"""
import math
import random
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


def p_exists_ge(M, n, kk):
    """P(存在某格 >= kk)，精确多项式"""
    return Decimal(1) - Decimal(count_all_le(M, n, kk - 1)) / Decimal(M ** n)


print("=== ① 蒙特卡洛交叉验证（每格独立泊松放置 291 个球）===")
random.seed(20261117)
NMC = 300000
for k in (4, 8, 16):
    M = E1 // k
    lam = HITS / M
    hit = 0
    for _ in range(NMC):
        cells = [0] * M
        for _ in range(HITS):
            cells[random.randrange(M)] += 1
        if max(cells) >= k:
            hit += 1
    print("k=%2d M=%3d  MC P(>=k) = %.5f   DP/精确 = %s"
          % (k, M, hit / NMC, f"{p_exists_ge(M, HITS, k):.4E}"))

print()
print("=== ② 分岔修正：需要 cnt>=k+1 且 1/C(cnt,k) 事件不成立 ===")
rows = []
for k in (4, 8, 16, 32):
    M = E1 // k
    lam = HITS / M
    p_ge_k1 = p_exists_ge(M, HITS, k + 1)          # P(存在 cnt>=k+1)
    p_ge_k2 = p_exists_ge(M, HITS, k + 2)          # P(存在 cnt>=k+2)
    p_eq_k1 = p_ge_k1 - p_ge_k2                     # 主导项：存在恰好 cnt=k+1
    # cnt=k+1 时 P(分岔) = 1 - 1/C(k+1,k) = 1 - 1/(k+1)
    p_split_dom = p_eq_k1 * Decimal(1 - Decimal(1) / (k + 1))
    rows.append((k, M, lam, p_ge_k1, p_eq_k1, p_split_dom))
    print("k=%2d M=%3d lambda=%.3f  P(存在cnt>=k+1)=%s  P(存在cnt=%d主导)=%s"
          "  ×(1-1/(k+1))=%.3f -> %s"
          % (k, M, lam, f"{p_ge_k1:.4E}", k + 1, f"{p_eq_k1:.4E}", 1 - 1 / (k + 1),
             f"{p_split_dom:.4E}"))

print()
print("=== ③ k=4 情形的分位构成（tail 主要来自 cnt=5 还是更大）===")
for c in (5, 6, 7, 8):
    print("  P(存在 cnt>=%d) = %s" % (c, f"{p_exists_ge(600, HITS, c):.4E}"))
