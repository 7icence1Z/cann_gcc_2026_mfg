# -*- coding: utf-8 -*-
"""v195 在用例 1 上的分岔概率：只要有一个查询的命中数 cnt > k，新路径就可能 WA。"""
import math
from fractions import Fraction

E1 = 2400          # m*k = 2400
HITS = 291         # golden 填 291 槽 => 命中（query, 邻居）对总数（若无查询超过 k）


def multinomial_all_le(M, n, u):
    """n 个球随机落入 M 个格子，每格 <= u 的方案数（n 个球是有标号的）。"""
    cap = u
    prev = [0] * (n + 1)
    prev[0] = 1
    for _m in range(M):
        cur = [0] * (n + 1)
        for s in range(n + 1):
            if prev[s] == 0:
                continue
            for t in range(0, min(cap, n - s) + 1):
                cur[s + t] += prev[s] * math.comb(s + t, t)
        prev = cur
        if all(v == 0 for v in prev):
            return 0
    return prev[n]


def multinomial_pmf_le(M, n, u):
    """P(所有格子的球数 <= u | 总球数 = n, M 个格子等概率)"""
    total = M ** n
    return Fraction(multinomial_all_le(M, n, u), total)


def pois_le(lam, u):
    """P(X <= u), X ~ Poisson(lam)"""
    s = 0.0
    term = math.exp(-lam)
    for t in range(u + 1):
        if t > 0:
            term *= lam / t
        s += term
    return s


rows = []
for k in (4, 8, 16, 32):
    M = E1 // k
    lam = HITS / M
    # 模型 1：精确多项式（固定总数 291），分岔门槛 cnt > k 与 cnt >= k
    p_le_k_strict = multinomial_pmf_le(M, HITS, k)        # all cnt <= k
    p_le_kminus = multinomial_pmf_le(M, HITS, k - 1)      # all cnt <= k-1
    p_ge_k_exact = 1.0 - float(p_le_kminus)               # exists cnt >= k
    p_ge_k1_exact = 1.0 - float(p_le_k_strict)            # exists cnt >= k+1 (真正可能分岔)
    # 模型 2：独立泊松（每查询 ~ Pois(lambda)）
    p_pois_ge_k = 1.0 - pois_le(lam, k - 1) ** M
    p_pois_ge_k1 = 1.0 - pois_le(lam, k) ** M
    # 单查询/期望支数（便于理解量级）
    one_ge_k1_pois = 1.0 - pois_le(lam, k)
    rows.append((k, M, lam, p_ge_k_exact, p_pois_ge_k, p_ge_k1_exact, p_pois_ge_k1,
                 one_ge_k1_pois, one_ge_k1_pois * M))

hdr = ("k", "M=2400/k", "lambda=291/M", "P(>=k)_exact", "P(>=k)_pois",
       "P(>=k+1)_exact", "P(>=k+1)_pois", "单查询P(>=k+1)_pois", "期望支数")
print("\t".join(hdr))
for r in rows:
    print("%d\t%d\t%.4f\t%.3e\t%.3e\t%.3e\t%.3e\t%.3e\t%.3f" % r)

print()
print("--- 逐条明细（exact = 固定总数 291 的多项模型；pois = 独立泊松近似） ---")
for r in rows:
    k, M, lam = r[0], r[1], r[2]
    print("k=%2d  M=%3d  lambda=%.3f   P(存在 cnt>=k)=%.4e(exact) %.4e(pois)"
          "   P(存在 cnt>=k+1)=%.4e(exact) %.4e(pois)"
          % (k, M, lam, r[3], r[4], r[5], r[6]))

print()
print("--- 乘积/上界检查：291 个球落到 M 个格子的最大格子数（期望） ---")
for k in (4, 8, 16, 32):
    M = E1 // k
    lam = HITS / M
    # P(某指定查询 >= k+1)，用二项近似 Bin(291, 1/M) 对照
    pbin = 1.0 - sum(math.comb(HITS, t) * (1 / M) ** t * (1 - 1 / M) ** (HITS - t)
                     for t in range(k + 1))
    print("k=%2d M=%3d lambda=%.3f  P(指定查询>=k+1) 泊松=%.3e 二项=%.3e  M*该值=%.3e"
          % (k, M, lam, 1.0 - pois_le(lam, k), pbin, M * pbin))
