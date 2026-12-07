# -*- coding: utf-8 -*-
"""把真机 OUTBIN 与 golden 的**每查询填充数**并排打出来，找"多写/漏写"的规律。

    python -X utf8 -B build/_v549ab/_probe2.py <fx>

布局（已核实，见 _probe1 注释）：ref.bin / OUTBIN = `[row0 全 m*K][row1 全 m*K]`。
"""
import pathlib
import sys
from collections import Counter

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent


def main(argv):
    fx = argv[0]
    d = HERE / "fx" / fx
    meta = (d / "meta.txt").read_text(encoding="utf-8").split()
    m, K = int(meta[0]), int(meta[1])
    n, D, bx, by = (int(meta[i]) for i in range(2, 6))
    r = float(meta[6])
    dtype = meta[7]
    dt = np.float16 if dtype == "fp16" else np.float32
    x = np.fromfile(d / "x.bin", dtype=dt).reshape(n, D).astype(np.float32)
    y = np.fromfile(d / "y.bin", dtype=dt).reshape(m, D).astype(np.float32)
    px = np.fromfile(d / "ptrx.bin", dtype=np.int64)
    py = np.fromfile(d / "ptry.bin", dtype=np.int64)
    _g = np.fromfile(d / "_out.bin", dtype=np.int64)
    _w = np.fromfile(d / "ref.bin", dtype=np.int64)
    got = _g[m * K:].reshape(m, K)
    want = _w[m * K:].reshape(m, K)
    print("== %s m=%d K=%d n=%d D=%d bx=%d by=%d r=%g %s  px=%s py=%s"
          % (fx, m, K, n, D, bx, by, r, dtype, px.tolist(), py.tolist()))
    bad = int(np.sum(got != want))
    print("row1 错 %d/%d 元素（row0 错 %d）" % (bad, got.size, int(np.sum(_g[:m * K] != _w[:m * K]))))
    ng = (got >= 0).sum(axis=1)
    nw = (want >= 0).sum(axis=1)
    ndiff = 0
    for q in range(m):
        gq = [int(v) for v in got[q] if v >= 0]
        wq = [int(v) for v in want[q] if v >= 0]
        if gq == wq:
            continue
        ndiff += 1
        cg, cw = Counter(gq), Counter(wq)
        dup = [k for k, v in cg.items() if v > 1]
        extra = sorted((cg - cw).elements())
        miss = sorted((cw - cg).elements())
        # 命中的真值（用于判断多写的是不是"半径外"的点）
        d2 = np.sum((x - y[q]) ** 2, axis=1)
        r2 = np.float32(np.float32(r) * np.float32(r))
        inrad = np.flatnonzero(d2 <= r2)
        b = int(np.searchsorted(py, q, side="right") - 1)
        lo, hi = int(px[min(b, bx - 1)]), int(px[min(b, bx - 1) + 1])
        head = [j for j in inrad if lo <= j < hi]
        print(" q=%2d 内核填 %2d / golden 填 %2d | 全数组命中 %d (本批 %d)"
              % (q, int(ng[q]), int(nw[q]), inrad.size, len(head)))
        print("     内核=%s" % gq[:12])
        print("     gold=%s" % wq[:12])
        if dup:
            print("     **重复** %s" % [(k, cg[k]) for k in dup][:6])
        if extra:
            print("     多写 %s (d2/r2=%s)" % (extra[:6], ["%.4f" % (d2[e] / float(r2)) for e in extra[:6]]))
        if miss:
            print("     漏写 %s" % miss[:6])
        if ndiff >= 8:
            print(" ...（只打前 8 个异常查询）")
            break
    print("== 异常查询 %d / %d" % (ndiff, m))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
