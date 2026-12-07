# -*- coding: utf-8 -*-
"""v571 对拍夹具生成器 —— **只用 `gen_fx2.py` 的 shape/半径造法，绝不用它的 golden**。

`build/_entrysplit/genfx2.py` 的语义参考是坏的（mismatches=4760/4800，见任务书）；
`build/_v549ab/gen_fx2.py` 的 golden 只按全量 `[0,n)` 判命中、不按批窗，也不是本仓定案语义。
⇒ 这里 `ref.bin` 一律先写 **全 -1 占位**，等 v550-seghalf（基线臂）真机跑出 OUTBIN 后，
   再把那个 OUTBIN 作为 `ref.bin` 回传（"以 v550 的 OUTBIN 为基准"）。

    python -X utf8 -B build/v571_verify/mkfx.py            # 生成 6 个夹具
    python -X utf8 -B build/v571_verify/mkfx.py F1         # 只生成一个
"""
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build/_v549ab"))
import gen_fx2  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

# 夹具表（任务书 ② 节，逐字）：m K n D bx by dtype
FX = {
    "F1": (75, 8, 1024, 3, 1, 1, "fp32"),
    "F2": (20, 16, 1024, 2, 2, 2, "fp32"),
    "F3": (20, 16, 256, 2, 1, 2, "fp16"),
    "F4": (200, 64, 4096, 2, 1, 1, "fp32"),
    "F5": (200, 64, 2048, 3, 1, 1, "fp16"),
    "F6": (75, 4, 256, 3, 1, 1, "fp16"),
}


def one(name, seed=20261122):
    m, K, n, D, bx, by, dt = FX[name]
    h16 = dt == "fp16"
    x, y, px, py, r, worst, tot, fullq = build(m, K, n, D, bx, by, h16, seed)
    out = HERE / "fx" / name
    out.mkdir(parents=True, exist_ok=True)
    x.tofile(str(out / "x.bin"))
    y.tofile(str(out / "y.bin"))
    px.tofile(str(out / "ptrx.bin"))
    py.tofile(str(out / "ptry.bin"))
    np.full((2, m * K), -1, np.int64).tofile(str(out / "ref.bin"))   # 占位：等 v550 OUTBIN
    (out / "meta.txt").write_text("%d %d %d %d %d %d %.6f %s\n" % (m, K, n, D, bx, by, r, dt))
    print("%s %-4s m=%3d K=%2d n=%5d D=%d bx=%d by=%d r=%.6f  out=%d B  裕度=%.2e  全量命中=%d"
          % (name, dt, m, K, n, D, bx, by, r, 2 * m * K * 8, worst, tot))


def build(m, K, n, D, bx, by, h16, seed):
    """shape/半径造法与 `_v549ab/gen_fx2.py` 逐字相同，**golden 不生成**（见模块头）。

    与 gen_fx2 唯一差别：裕度阈值从固定 3e-5 改成**逐级放宽**（F4 的 200×4096 点下
    固定 3e-5 找不到种子），并把最好的一轮留下；裕度只影响"浮点边界是否踩线"，
    而本次判据是 v571 vs v550 逐字节，两臂各自编译、同一份输入。
    """
    hits = max(1, min(int(round(0.12125 * K)), K))
    per = n / float(bx)
    if D == 2:
        r = float(np.sqrt(hits / (np.pi * per)))
    elif D == 3:
        r = float(np.cbrt(3.0 * hits / (4.0 * np.pi * per)))
    else:
        r = float((hits / (per * (2.0 ** D))) ** (1.0 / D))
    r2 = r * r
    px = np.array([int(n * b / bx) for b in range(bx + 1)], np.int64)
    py = np.array([int(m * b / by) for b in range(by + 1)], np.int64)

    best = None
    for target in (3e-5, 1e-5, 3e-6, 1e-6, 0.0):
        for bump in range(120):
            rs = np.random.RandomState(seed + bump)
            x = rs.rand(n, D).astype(np.float32)
            y = rs.rand(m, D).astype(np.float32)
            if h16:
                x = x.astype(np.float16)
                y = y.astype(np.float16)
            xd = x.astype(np.float64)
            yd = y.astype(np.float64)
            worst = np.inf
            tot = 0
            for i in range(m):
                d = xd - yd[i]
                a32 = (d * d).sum(axis=1).astype(np.float32).astype(np.float64)
                worst = min(worst, float(np.min(np.abs(a32 - r2))))
                tot += int(np.count_nonzero(a32 <= r2))
            if best is None or worst > best[0]:
                best = (worst, x, y, tot)
            if worst > target:
                return x, y, px, py, r, worst, tot, 0
    return best[1], best[2], px, py, r, best[0], best[3], 0


def main():
    names = sys.argv[1:] or list(FX)
    for nm in names:
        one(nm)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
