# -*- coding: utf-8 -*-
"""ms 级**只测时间**的 fixture（不做 oracle）：`verify` 会必然 FAIL（ref 全填 -1），
只读 `TIMING`。为什么不用 gen_fx2：`gen_fx2` 要保证所有点对离阈值 >1e-5，
m·n 上到 5e6 时这个条件不可能满足（seed 搜索 200 次全落空）。

    python -X utf8 -B build/_v549ab/gen_long.py <outdir> m K n D bx by fp32|fp16 [r]
"""
import pathlib
import sys

import numpy as np


def main(argv):
    out = pathlib.Path(argv[0])
    m, K, n, D = int(argv[1]), int(argv[2]), int(argv[3]), int(argv[4])
    bx, by = int(argv[5]), int(argv[6])
    dtype = argv[7]
    r = float(argv[8]) if len(argv) > 8 else 0.0977
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261122)
    dt = np.float16 if dtype == "fp16" else np.float32
    x = rng.random((n, D)).astype(dt)
    y = rng.random((m, D)).astype(dt)
    x.tofile(out / "x.bin")
    y.tofile(out / "y.bin")
    px = np.linspace(0, n, bx + 1).round().astype(np.int64)
    py = np.linspace(0, m, by + 1).round().astype(np.int64)
    px.tofile(out / "ptrx.bin")
    py.tofile(out / "ptry.bin")
    (np.full(2 * m * K, -1, dtype=np.int64)).tofile(out / "ref.bin")
    (out / "meta.txt").write_text("%d %d %d %d %d %d %s %s"
                                  % (m, K, n, D, bx, by, r, dtype), encoding="utf-8")
    print("LONGFX %s m=%d K=%d n=%d D=%d bx=%d by=%d r=%g dtype=%s  x=%.1f KB y=%.1f KB ref=%.1f KB"
          % (out.name, m, K, n, D, bx, by, r, dtype,
             (out / "x.bin").stat().st_size / 1024, (out / "y.bin").stat().st_size / 1024,
             (out / "ref.bin").stat().st_size / 1024))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
