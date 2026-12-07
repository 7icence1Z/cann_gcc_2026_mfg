# -*- coding: utf-8 -*-
"""v557-tabonly 探针 fixture 生成器（零额度）。

三臂靠 `n % 4` 在核内选：
  n % 4 == 2  -> 入口臂（UB 布局算完、造表之前 return）        e2_4098 / e3_4098 / g3_4098
  n % 4 == 0  -> 造表臂（造完表即 return）                      t2_4096 / t3_4096 / t3_8192 / gt_4096
  奇数 n      -> 正常全核（= 基线 v551 行为）                    f2_4097 / f3_4097 / f3_8193 / gf_4097

关键：全部 K=32（<64）⇒ `RadiusBucketScan`（v504 F2，路由里**先于** GridScan 被试）在 L1694
`if (a.k < 64) return false` 处直接退出 ⇒ 保证一律落进 `RadiusGridScan`，探针臂才真的执行。
NB 由模板决定：D=2 且 fp32 且 k<64 ⇒ NB=512（所以 ntab=512）；D=3 ⇒ NB=2048（ntab=2048）。

    python -X utf8 -B build/_entrysplit/genfx2.py
"""
import pathlib
import struct

HERE = pathlib.Path(__file__).resolve().parent
FX = HERE / "fx"
K = 32
R = 0.02

# (name, m, n, D)
CASES = [
    ("c1n1024", 75, 1024, 3),
    ("h3_4099", 20, 4099, 3),
    ("gh_4103", 75, 4103, 3),
    ("e2_4098", 20, 4098, 2),
    ("e3_4098", 20, 4098, 3),
    ("t2_4096", 20, 4096, 2),
    ("t3_4096", 20, 4096, 3),
    ("t3_8192", 20, 8192, 3),
    ("f2_4097", 20, 4097, 2),
    ("f3_4097", 20, 4097, 3),
    ("f3_8193", 20, 8193, 3),
    ("g3_4098", 75, 4098, 3),
    ("gt_4096", 75, 4096, 3),
    ("gf_4097", 75, 4097, 3),
]


def w(p, b):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def main():
    for name, m, n, D in CASES:
        d = FX / name
        x = struct.pack("<%df" % (n * D), *[(i % 97) * 0.001 for i in range(n * D)])
        y = struct.pack("<%df" % (m * D), *[(i % 61) * 0.002 for i in range(m * D)])
        w(d / "x.bin", x)
        w(d / "y.bin", y)
        w(d / "ptrx.bin", struct.pack("<2q", 0, n))
        w(d / "ptry.bin", struct.pack("<2q", 0, m))
        w(d / "ref.bin", b"\0" * (2 * m * K * 8))
        w(d / "meta.txt", ("%d %d %d %d 1 1 %g fp32\n" % (m, K, n, D, R)).encode())
        arm = {2: "ENTRY", 0: "TABONLY", 3: "HOLLOW", 1: "FULL"}[n % 4]
        print("fx/%-9s m=%-3d K=%d n=%-5d D=%d  arm=%-7s out=%d B"
              % (name, m, K, n, D, arm, 2 * m * K * 8))


if __name__ == "__main__":
    main()
