# -*- coding: utf-8 -*-
"""对单个查询，把「内核写了什么」与几种候选命中集直接对照，钉住差在窗口、在半径、还是在尾段。

    python -X utf8 -B build/_v549ab/_probe1.py <fx> <q>
"""
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent


def main(argv):
    fx, q = argv[0], int(argv[1])
    d = HERE / "fx" / fx
    meta = (d / "meta.txt").read_text(encoding="utf-8").split()
    m, K, n, D, bx, by = (int(meta[i]) for i in range(6))
    r = float(meta[6])
    dtype = meta[7]
    dt = np.float16 if dtype == "fp16" else np.float32
    x = np.fromfile(d / "x.bin", dtype=dt).reshape(n, D).astype(np.float32)
    y = np.fromfile(d / "y.bin", dtype=dt).reshape(m, D).astype(np.float32)
    px = np.fromfile(d / "ptrx.bin", dtype=np.int64)
    py = np.fromfile(d / "ptry.bin", dtype=np.int64)
    # ref.bin / OUTBIN 的布局是 [row0 全 m*K][row1 全 m*K]（**不是**逐槽交错的 (row0,row1)）
    _g = np.fromfile(d / "_out.bin", dtype=np.int64)
    _w = np.fromfile(d / "ref.bin", dtype=np.int64)
    got = np.stack([_g[:m * K].reshape(m, K), _g[m * K:].reshape(m, K)])
    want = np.stack([_w[:m * K].reshape(m, K), _w[m * K:].reshape(m, K)])

    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    d2 = np.sum((x.astype(np.float32) - y[q].astype(np.float32)) ** 2, axis=1)
    b = int(np.searchsorted(py, q, side="right") - 1)
    print("== %s q=%d  b=%d  px=%s py=%s  r=%g r2=%.9g" % (fx, q, b, px.tolist(), py.tolist(), r, r2))
    inside = np.flatnonzero(d2 <= r2)
    print("全数组命中 %d 个；前 20 个 idx=%s" % (inside.size, inside[:20].tolist()))
    if b < len(px) - 1:
        lo, hi = int(px[b]), int(px[b + 1])
    else:
        lo, hi = int(px[-1]), n
    print("本批窗口 [%d,%d) 内命中 %d 个：%s" % (lo, hi, int(((inside >= lo) & (inside < hi)).sum()),
                                             inside[(inside >= lo) & (inside < hi)][:12].tolist()))
    print("内核槽 row0 = %s" % got[0, q, :].tolist())
    print("golden槽 row0 = %s" % want[0, q, :].tolist())
    print("内核 row1   = %s" % got[1, q, :].tolist())
    print("golden row1 = %s" % want[1, q, :].tolist())
    # 内核写的每个槽，其 d2 是多少（相对 r2 的比值）
    for j in range(K):
        gi, gj = int(got[0, q, j]), int(got[1, q, j])
        if gi < 0:
            continue
        if 0 <= gi < n:
            ratio = float(d2[gi]) / float(r2)
        else:
            ratio = float("nan")
        mark = "" if (want[q, j, 0] == got[q, j, 0] and want[q, j, 1] == got[q, j, 1]) else "  <<< 差"
        print("   槽%2d 内核=(%d,%d) golden=(%d,%d)  d2/r2=%.6f%s"
              % (j, gi, gj, want[0, q, j], want[1, q, j], ratio, mark))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
