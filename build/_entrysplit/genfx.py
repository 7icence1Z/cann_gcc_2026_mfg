# -*- coding: utf-8 -*-
"""blockDim 扫描 fixture 生成器（空核探针专用，0 额度）。

`op_host` 里 `blockDim = min(GetCoreNumAiv(), m)`（`v552-entry-ret/op_host/radius.cpp:113`），
而 `m = shape_y->GetDim(0)` ⇒ **只改 fixture 的 m 就能扫 blockDim，不用重编译内核**。

    python -X utf8 -B build/_entrysplit/genfx.py
"""
import pathlib
import struct

HERE = pathlib.Path(__file__).resolve().parent
FX = HERE / "fx"
N = 1024
D = 2
K = 32
R = 0.02
MS = [1, 2, 4, 8, 16, 20, 24, 32, 40, 48]


def w(p, b):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def main():
    x = struct.pack("<%df" % (N * D), *[(i % 97) * 0.001 for i in range(N * D)])
    for m in MS:
        d = FX / ("bd%02d" % m)
        y = struct.pack("<%df" % (m * D), *[(i % 61) * 0.002 for i in range(m * D)])
        w(d / "x.bin", x)
        w(d / "y.bin", y)
        w(d / "ptrx.bin", struct.pack("<2q", 0, N))
        w(d / "ptry.bin", struct.pack("<2q", 0, m))
        w(d / "ref.bin", b"\0" * (2 * m * K * 8))
        w(d / "meta.txt", ("%d %d %d %d 1 1 %g fp32\n" % (m, K, N, D, R)).encode())
        print("fx/%s  m=%d K=%d n=%d D=%d bx=by=1 fp32  out=%d B"
              % (d.name, m, K, N, D, 2 * m * K * 8))


if __name__ == "__main__":
    main()
