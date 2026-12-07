# -*- coding: utf-8 -*-
"""契约合法 fixture 生成器 —— 坐标一律落在 [0,1)（真机 wr driver 就是这么造的：`urand()`），
半径按同一公式 `r = cbrt(3*hits/(4*pi*n))`，`hits = round(0.12125*K)` 取 c1 的填充率。

为什么重造：`build/devlab/a2/gen_a2.py` 把远点铺在 `1e4`，d2 到 3e8 量级 —— 那**超出这份内核
的数值域**（真机输入坐标全在 [0,1)，d2 ≤ 3）。基线 v545 在那份 fixture 上就 verify=FAIL
（每查询只写 7 槽），说明它不适合当 oracle ⇒ 本脚本按真机口径重造。

语义（单批 px=[0,n]）：head = `[0,n)` 里 d2<=r² 的 j 升序取前 min(c,K) 个；
`xbe = n` ⇒ 尾段回绕为空 ⇒ 其余槽写 (-1,-1)。

    python -X utf8 -B build/_v549ab/gen_fx.py <outdir> m K n D [seed]
"""
import numpy as np
import pathlib
import sys

MARGIN = 3e-5   # 离阈值的最小距离：远大于 fp32 累加舍入（d2≈4e-3 时误差 ~1e-8）


def main():
    outdir = pathlib.Path(sys.argv[1])
    m, K, n, D = (int(sys.argv[i]) for i in range(2, 6))
    seed = int(sys.argv[6]) if len(sys.argv) > 6 else 20261122
    outdir.mkdir(parents=True, exist_ok=True)

    hits = int(round(0.12125 * K))
    hits = max(1, min(hits, K))
    r = float(np.cbrt(3.0 * hits / (4.0 * np.pi * n)))
    r2 = r * r

    for bump in range(400):
        rs = np.random.RandomState(seed + bump)
        x = rs.rand(n, D).astype(np.float32)          # 点
        y = rs.rand(m, D).astype(np.float32)          # 查询
        out = np.full((2, m * K), -1, np.int64)
        tot = 0
        fullq = 0
        worst = np.inf
        for i in range(m):
            d = x.astype(np.float64) - y[i].astype(np.float64)
            a32 = (d * d).sum(axis=1).astype(np.float32).astype(np.float64)   # 内核 fp32 累加口径
            h = np.nonzero(a32 <= r2)[0]
            worst = min(worst, float(np.min(np.abs(a32 - r2))))                # 离阈值最近的点（含两侧）
            if h.size > K:
                fullq += 1
            hh = h[:K]
            out[0, i * K:i * K + hh.size] = i
            out[1, i * K:i * K + hh.size] = hh
            tot += int(hh.size)
        if worst > MARGIN:                                 # 离阈值够远 ⇒ 累加顺序不会翻结论
            break
    else:
        raise SystemExit("找不到离阈值 >%g 的种子" % MARGIN)

    x.tofile(str(outdir / "x.bin"))
    y.tofile(str(outdir / "y.bin"))
    np.array([0, n], np.int64).tofile(str(outdir / "ptrx.bin"))
    np.array([0, m], np.int64).tofile(str(outdir / "ptry.bin"))
    out.tofile(str(outdir / "ref.bin"))
    (outdir / "r.txt").write_text("%.6f\n" % r)
    print("FX m=%d K=%d n=%d D=%d seed=%d r=%.6f  期望hits/查询=%d  实填槽=%d/%d  顶满K的查询=%d  阈值最近裕度=%.2e"
          % (m, K, n, D, seed + bump, r, hits, tot, m * K, fullq, worst))
    print("   x[0]=%s  y[0]=%s" % (x[0].tolist(), y[0].tolist()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
