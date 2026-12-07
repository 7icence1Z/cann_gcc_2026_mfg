# -*- coding: utf-8 -*-
"""多批 fixture 生成器（c2 / c8 用）—— 坐标 ∈[0,1)、半径按真机口径。

    python -X utf8 -B build/_v549ab/gen_fx2.py <outdir> m K n D bx by fp32|fp16 [seed]

语义（真机 `wr driver` 与 AGENTS 定案口径）：
  b  = 满足 py[b] <= i < py[b+1] 的批号（自然落在 [0,by)）
  bb = min(b, bx-1)                     # bx==1 时 b>=bx 被钳回批 0 ⇒ 窗口恒 [0,n)
  head = [xb,xbe) 里 d2<=r² 的 j 升序取前 min(c,K) 个，c = 该窗口命中数
  tail = 从 xbe 回绕 [xbe,n) ++ [0,xb) 升序，补满 K
  空槽两行都写 (-1,-1)

px = n*b/bx（b=0..bx）、py = m*b/by（b=0..by）—— 与真机 driver 的造法逐字相同。
"""
import numpy as np
import pathlib
import sys

MARGIN = 3e-5


def build(m, K, n, D, bx, by, h16, seed):
    hits = max(1, min(int(round(0.12125 * K)), K))
    # 每查询只扫 1/bx 的点 ⇒ 半径按窗口长度算；**按维数取体积公式**（D=2 用 πr²，D=3 用 4/3πr³）
    per = n / float(bx)
    if D == 2:
        r = float(np.sqrt(hits / (np.pi * per)))
    elif D == 3:
        r = float(np.cbrt(3.0 * hits / (4.0 * np.pi * per)))
    else:
        r = float((hits / (per * (2.0 ** D))) ** (1.0 / D))
    r2 = r * r
    MARGIN = 3e-5 if per <= 1024 else 1e-6
    px = np.array([int(n * b / bx) for b in range(bx + 1)], np.int64)
    py = np.array([int(m * b / by) for b in range(by + 1)], np.int64)

    for bump in range(4000):
        rs = np.random.RandomState(seed + bump)
        x = rs.rand(n, D).astype(np.float32)
        y = rs.rand(m, D).astype(np.float32)
        if h16:
            x = x.astype(np.float16)
            y = y.astype(np.float16)
        xd = x.astype(np.float64)
        yd = y.astype(np.float64)
        out = np.full((2, m * K), -1, np.int64)
        tot = 0
        fullq = 0
        worst = np.inf
        for i in range(m):
            d = xd - yd[i]
            a32 = (d * d).sum(axis=1).astype(np.float32).astype(np.float64)
            worst = min(worst, float(np.min(np.abs(a32 - r2))))
            h = np.nonzero(a32 <= r2)[0]
            if h.size > K:
                fullq += 1
            hh = h[:K]
            out[0, i * K:i * K + hh.size] = i
            out[1, i * K:i * K + hh.size] = hh
            tot += int(hh.size)
        if worst > MARGIN:
            break
    else:
        raise SystemExit("找不到离阈值 >%g 的种子" % MARGIN)
    return x, y, px, py, out, r, worst, tot, fullq


def main():
    outdir = pathlib.Path(sys.argv[1])
    m, K, n, D, bx, by = (int(sys.argv[i]) for i in range(2, 8))
    dt = sys.argv[8]
    seed = int(sys.argv[9]) if len(sys.argv) > 9 else 20261122
    h16 = dt == "fp16"
    outdir.mkdir(parents=True, exist_ok=True)
    x, y, px, py, out, r, worst, tot, fullq = build(m, K, n, D, bx, by, h16, seed)
    x.tofile(str(outdir / "x.bin"))
    y.tofile(str(outdir / "y.bin"))
    px.tofile(str(outdir / "ptrx.bin"))
    py.tofile(str(outdir / "ptry.bin"))
    out.tofile(str(outdir / "ref.bin"))
    (outdir / "meta.txt").write_text("%d %d %d %d %d %d %.6f %s\n" % (m, K, n, D, bx, by, r, dt))
    print("FX %s m=%d K=%d n=%d D=%d bx=%d by=%d r=%.6f  槽=%d/%d 顶满K=%d 裕度=%.2e px=%s py=%s"
          % (dt, m, K, n, D, bx, by, r, tot, m * K, fullq, worst, px.tolist(), py.tolist()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
