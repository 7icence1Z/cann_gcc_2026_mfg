# -*- coding: utf-8 -*-
"""数值核验 H_local 的闭式：p = (1+f0)/2 (只 row1 局部) / p = f0 (row0+row1 都局部)。

模型（全部为假设，只为验证代数，不证明现实）：
  golden: 每个查询 i 落批 b = 用 ptr_y 二分; 扫描窗 = 本批 [px[b], px[b+1]) 或后缀 [px[b], n);
          输出 row0/row1 取 global 或 batch-local; 空槽 (-1,-1)
  我们  : 同一个窗/起点, row0/row1 取 global (≡ v115 的后缀窗路径)
判分  : 逐元素, 每槽 2 分, p = matched / (2*M*K)
"""
import numpy as np

M, K, D = 40, 4, 3
N = M  # 本脚本先只测 n == m 的情形


def golden(x, y, px, py, r2, k, ign, window, row0_mode, row1_mode):
    n = x.shape[0]
    out = np.full((M, K, 2), -1, dtype=np.int64)
    for i in range(M):
        b = int(np.searchsorted(py, i, side="right") - 1)
        b = max(b, 0)
        if window == "closed":
            xs, xe = int(px[b]), int(px[b + 1])
        elif window == "suffix":
            xs, xe = int(px[b]), n
        else:
            xs, xe = 0, n
        base_x, base_y = int(px[b]), int(py[b])
        j = xs
        cnt = 0
        while j < xe and cnt < k:
            if not (ign and (j - base_x) == (i - base_y)):
                if np.sum((x[j] - y[i]) ** 2) <= r2:
                    g0 = i - base_y if row0_mode == "local" else i
                    g1 = j - base_x if row1_mode == "local" else j
                    out[i, cnt, 0] = g0
                    out[i, cnt, 1] = g1
                    cnt += 1
            j += 1
    return out


def ours(x, y, px, py, r2, k, ign, window, row1_mode="global", row0_mode="global"):
    return golden(x, y, px, py, r2, k, ign, window, row0_mode, row1_mode)


def score(a, b):
    m = int(np.sum(a == b))
    return m / (2 * a.shape[0] * a.shape[1])


def make(seed, by=2, n=N, d=D, frac=0.995):
    rng = np.random.default_rng(seed)
    x = rng.random((n, d))
    y = rng.random((M, d))
    if by == 1:
        px, py = np.array([0, n]), np.array([0, M])
    else:
        cx = int(rng.integers(1, n))
        cy = int(rng.integers(1, M))
        px = np.array([0, cx, n])
        py = np.array([0, cy, M])
    # r2 调到"每查询命中数 ≈ frac*n"的稠密区：取所有 d2 的 frac 分位
    d2 = ((x[None, :, :] - y[:, None, :]) ** 2).sum(-1)
    r2 = float(np.quantile(d2, frac))
    return x, y, px, py, r2


print(f"{'win':7s} {'golden':22s} {'ours':16s} {'p':>10s} {'f0':>7s}  预测")
rows = []
for window in ("closed", "suffix", "full"):
    for seed in (1, 2, 3):
        x, y, px, py, r2 = make(seed)
        f0 = (py[1] - py[0]) / M
        g = golden(x, y, px, py, r2, K, 0, window, "global", "global")
        for rm0, rm1, tag in (("global", "global", "v115(=golden)"),
                              ("global", "local", "row1 local"),
                              ("local", "local", "both local")):
            o = ours(x, y, px, py, r2, K, 0, window, row1_mode=rm1, row0_mode=rm0)
            p = score(o, g)
            if tag == "v115(≡golden)":
                pred = "1.0"
            elif tag == "row1 local":
                pred = f"(1+f0)/2 = {(1+f0)/2:.4f}"
            else:
                pred = f"f0 = {f0:.4f}"
            print(f"{window:7s} {tag:22s} {rm0+'/'+rm1:16s} {p:10.5f} {f0:7.4f}  {pred}")
        print()
