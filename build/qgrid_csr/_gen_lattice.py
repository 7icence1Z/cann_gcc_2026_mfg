# -*- coding: utf-8 -*-
"""格点 fixture 生成器（专供 v576-qgrid-csr 的「臂能开」形状）。

    python -X utf8 -B build/qgrid_csr/_gen_lattice.py <outdir> m K n D bx by r [nl] [step]

为什么不用 `build/_v549ab/gen_fx2.py`：它的数据是 [0,1) 均匀云 + 半径按体积反解
⇒ `cand = ext/r = sqrt(pi*n/hits)`；要满足本臂的几何闸（`s >= r` ⇒ `cand >= 32`）
就必须 `hits` 小，而 c4like 那类「顶满 K」稠密形状 `cand ≈ 28 < 32` **结构性开不了**。
另外 `gen_fx2` 的 400 次 bump 求 `min|d2-r2| > MARGIN` 在小 r 上永不满足。

这里的坐标取 `0, step, 2*step, ...` 的格点 ⇒ `d2` 全是可精确表示的数，
`d2 == r*r` 的并列在两条臂上算法逐位一致（都用 `<=` 与同一套 fp32 运算）⇒ 无 fp32 抖动。
ref 语义与 `gen_fx2.py` 逐字相同（同一段循环）。
"""
import numpy as np
import pathlib
import sys


def build(m, K, n, D, bx, by, r, nl, step):
    px = np.array([int(n * b / bx) for b in range(bx + 1)], np.int64)
    py = np.array([int(m * b / by) for b in range(by + 1)], np.int64)
    r2 = r * r
    rs = np.random.RandomState(20261122)
    x = (rs.randint(0, nl, (n, D)) * step).astype(np.float32)
    y = (rs.randint(0, nl, (m, D)) * step).astype(np.float32)
    xd = x.astype(np.float64)
    yd = y.astype(np.float64)
    out = np.full((2, m * K), -1, np.int64)
    tot = 0
    fullq = 0
    worst = np.inf
    hist = []
    for i in range(m):
        d = xd - yd[i]
        a32 = (d * d).sum(axis=1).astype(np.float32).astype(np.float64)
        worst = min(worst, float(np.min(np.abs(a32 - r2))))
        h = np.nonzero(a32 <= r2)[0]
        hist.append(int(h.size))
        if h.size >= K:
            fullq += 1
        hh = h[:K]
        out[0, i * K:i * K + hh.size] = i
        out[1, i * K:i * K + hh.size] = hh
        tot += int(hh.size)
    return x, y, px, py, out, r, worst, tot, fullq, np.array(hist)


def main():
    outdir = pathlib.Path(sys.argv[1])
    m, K, n, D, bx, by = (int(sys.argv[i]) for i in range(2, 8))
    r = float(sys.argv[8])
    nl = int(sys.argv[9]) if len(sys.argv) > 9 else 800
    step = float(sys.argv[10]) if len(sys.argv) > 10 else 0.5
    outdir.mkdir(parents=True, exist_ok=True)
    x, y, px, py, out, r, worst, tot, fullq, hist = build(m, K, n, D, bx, by, r, nl, step)
    x.tofile(str(outdir / "x.bin"))
    y.tofile(str(outdir / "y.bin"))
    px.tofile(str(outdir / "ptrx.bin"))
    py.tofile(str(outdir / "ptry.bin"))
    out.tofile(str(outdir / "ref.bin"))
    (outdir / "meta.txt").write_text("%d %d %d %d %d %d %.6f fp32\n" % (m, K, n, D, bx, by, r))
    ext = float((nl - 1) * step)
    print("FX qgOpen m=%d K=%d n=%d D=%d bx=%d by=%d r=%.4f  域=%g  槽=%d/%d 顶满K=%d 裕度=%.3e"
          % (m, K, n, D, bx, by, r, ext, tot, m * K, fullq, worst))
    print("  cand=floor(域/r)=%d  nx=%s  hits: min/中位/max = %d/%d/%d"
          % (int(ext / r), "64" if ext / r >= 64 else ("32" if ext / r >= 32 else "拒绝"),
             hist.min(), int(np.median(hist)), hist.max()))
    print("  px=%s py=%s" % (px.tolist(), py.tolist()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
