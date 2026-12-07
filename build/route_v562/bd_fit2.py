# -*- coding: utf-8 -*-
"""对 `build/route_bd/curve.csv` 自己再做一遍三参数拟合（`W = c0 + c1*B + c2*ceil(m/B)`），
并与 lead 的 `fitbd.py` 对照；同时给出「只用 ≥12 的点」这一稳健子集的结果（B=1/2 是极端点，权重大）。

为什么要自己再算一遍：`fitbd.py` 报的 `max残差` 在 c1/c7 上高达 2.3~3.3 µs，
而本轮本机共享时段（load ≈ 11.7）单点重复性就有 ±5 µs ⇒ 需要一个对极端点不敏感的交叉检验。
"""
import csv
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]


def solve(A, b):
    """最小二乘（正规方程，3 参数），返回系数或 None。"""
    n = len(A[0])
    M = [[sum(A[k][i] * A[k][j] for k in range(len(A))) for j in range(n)] for i in range(n)]
    v = [sum(A[k][i] * b[k] for k in range(len(A))) for i in range(n)]
    for i in range(n):  # 高斯消元
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        if abs(M[p][i]) < 1e-12:
            return None
        M[i], M[p] = M[p], M[i]
        v[i], v[p] = v[p], v[i]
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            for c in range(i, n):
                M[r][c] -= f * M[i][c]
            v[r] -= f * v[i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (v[i] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def fit(rows):
    A = [[1.0, float(b), float(-(-m // b))] for m, b, _ in rows]
    y = [w for _, _, w in rows]
    x = solve(A, y)
    if x is None:
        return None
    c0, c1, c2 = x
    res = max(abs(c0 + c1 * b + c2 * (-(-m // b)) - w) for m, b, w in rows)
    return c0, c1, c2, res


def main():
    p = ROOT / "build" / "route_bd" / "curve.csv"
    data = {}
    with p.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault(r["cell"], []).append((int(r["m"]), int(r["B"]), float(r["W"])))
    print("%-4s %-28s %8s %8s %8s %8s" % ("格", "点集", "c0", "c1/blk", "c2/查询", "max残差"))
    for cell, rows in data.items():
        rows.sort(key=lambda t: t[1])
        m = rows[0][0]
        for tag, sub in (("全部", rows), ("去掉 B=1,2", [r for r in rows if r[1] >= 12])):
            if len(sub) < 3:
                print("%-4s %-28s  (点太少)" % (cell, tag))
                continue
            c0, c1, c2, res = fit(sub)
            print("%-4s %-28s %8.3f %8.4f %8.3f %8.3f%s"
                  % (cell, tag, c0, c1, c2, res,
                     "   B*=%.1f" % ((c2 * m / c1) ** 0.5) if c1 > 1e-6 else "   B* 无意义(c1<=0)"))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
