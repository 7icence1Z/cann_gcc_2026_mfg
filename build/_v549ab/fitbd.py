# -*- coding: utf-8 -*-
"""fitbd.py —— µs 四格的 blockDim 曲线拟合（v581-bdshape 备料，等 route 的实测曲线）

模型（每格独立，3 参数）：

    W(B) = c0 + c1*B + c2*ceil(m/B)          # µs
           ^^^^  ^^^^^^  ^^^^^^^^^^^^^
           |     |       └─ 每核查询数 * 每查询成本 Q（关键路径 = 最多查询的那个核）
           |     └───────── 每核成本 = 派发税 0.121 + 每核固定装填 F
           └───────────── 平台地板 3.55（B=1 空核实测 3.547）

最优核数： dW/dB = c1 - c2*m/B² = 0  ⇒  B* = sqrt(c2*m/c1)，再取整并夹在 [1, min(核数, m)]。

用法：把 route 的曲线写成 CSV（首行表头），然后
    python -X utf8 -B build/_v549ab/fitbd.py curve.csv

CSV 列（多余列忽略，顺序无所谓）：
    cell,m,n,B,W
    c1,75,1024,48,17.923
    c1,75,1024,24,?
    ...

注：`ceil(m/B)` 用整数上限，因为核内区间是按 `q0 = m*bid/bn` 切，"最多查询的核"才决定关键路径
（m=75,B=48 ⇒ 27 个核拿 2 条、21 个核拿 1 条 ⇒ 关键路径是 2 条，不是 1.56）。
"""
import sys, csv, math


def fit(points):
    """最小二乘：W = c0 + c1*B + c2*ceil(m/B)。返回 (c0,c1,c2) 与残差。"""
    rows = []
    for m, n, B, W in points:
        rows.append((1.0, float(B), float(math.ceil(m / B)), W))
    if len(rows) < 3:
        return None, float('inf')
    # 正规方程（3x3）
    import itertools
    A = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    b = [sum(r[i] * r[3] for r in rows) for i in range(3)]
    # 高斯消元
    M = [A[i][:] + [b[i]] for i in range(3)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None, float('inf')
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        M[col] = [v / pv for v in M[col]]
        for r in range(3):
            if r != col and abs(M[r][col]) > 0:
                f = M[r][col]
                M[r] = [M[r][k] - f * M[col][k] for k in range(4)]
    c = [M[i][3] for i in range(3)]
    res = 0.0
    for m, n, B, W in points:
        pred = c[0] + c[1] * B + c[2] * math.ceil(m / B)
        res = max(res, abs(pred - W))
    return c, res


def main(path):
    per = {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            cell = row['cell'].strip()
            m = int(float(row['m']))
            B = int(float(row['B']))
            W = float(row['W'])
            per.setdefault(cell, (m, []))[1].append((B, W))
    print('%-4s %6s %4s %8s %8s %8s %8s' % ('格', 'm', 'pts', 'c0', 'c1/blk', 'c2/查询', 'max残差'))
    for cell, (m, pts) in per.items():
        c, res = fit([(m, 0, B, W) for B, W in pts])
        if c is None:
            print('%-4s %6d %4d  (点数不足 3，无法拟合)' % (cell, m, len(pts)))
            continue
        print('%-4s %6d %4d %8.3f %8.4f %8.4f %8.3f' % (cell, m, len(pts), c[0], c[1], c[2], res))
        if c[1] > 0 and c[2] > 0:
            bstar = math.sqrt(c[2] * m / c[1])
            print('      ⇒ B* = sqrt(c2*m/c1) = %.1f（按整格 W 再验：' % bstar, end='')
            best = None
            for B in range(1, min(64, max(1, m)) + 1):
                W = c[0] + c[1] * B + c[2] * math.ceil(m / B)
                if best is None or W < best[1]:
                    best = (B, W)
            print('最优点 B=%d, W=%.2f µs）' % best)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1])
