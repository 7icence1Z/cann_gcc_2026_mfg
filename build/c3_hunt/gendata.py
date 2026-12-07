# -*- coding: utf-8 -*-
"""远端数据生成（在 devlab 上跑，避免逐块上传大文件）。

    python3 /workspace/dsh/wr/ab/c3bin/gendata.py /workspace/dsh/wr/ab/c3data
与 build/c3_hunt/gen.py 的 `data` 子命令**逐元素同源**（同 seed、同形状、同 dtype）。
"""
import pathlib
import sys

import numpy as np

N2 = 65536
N3 = 65536
M = 4096


def main(od):
    d = pathlib.Path(od)
    d.mkdir(parents=True, exist_ok=True)
    rs = np.random.RandomState(20261122)
    x2 = rs.rand(N2, 2).astype(np.float32)
    x3 = rs.rand(N3, 3).astype(np.float32)
    y2 = rs.rand(M, 2).astype(np.float32)
    y3 = rs.rand(M, 3).astype(np.float32)
    for nm, arr in [("x2f32", x2), ("x3f32", x3), ("y2f32", y2), ("y3f32", y3)]:
        arr.tofile(str(d / (nm + ".bin")))
    for nm, arr in [("x2f16", x2), ("x3f16", x3), ("y2f16", y2), ("y3f16", y3)]:
        arr.astype(np.float16).tofile(str(d / (nm + ".bin")))
    tot = sum(p.stat().st_size for p in d.glob("*.bin"))
    print("REMOTEDATA ok N2=%d N3=%d M=%d bytes=%d" % (N2, N3, M, tot))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
