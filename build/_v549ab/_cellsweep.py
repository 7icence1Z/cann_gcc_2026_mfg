# -*- coding: utf-8 -*-
"""把真机 OUTBIN 与**所有 golden 格**对拍：找到底是内核错，还是我把「格」选错了。

    python -X utf8 -B build/_v549ab/_cellsweep.py <fx> [--pull]

`--pull` 先从真机把 `rep_<fx>_v574/1.bin` 取回来（8 KB 级，纯下载）。
判读：若某个 cell 与 OUTBIN **逐字节相同** ⇒ 内核在那个格上是对的、我原来的 `wrap-attrlocal-global-scan` 选错了；
全部 cell 都对不上 ⇒ 才是内核偏差，再进 `_slotdiff.py` 逐槽看。
"""
import importlib.util
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
sys.path.insert(0, str(HERE.parents[1] / "build"))
import _devlab  # noqa: E402

spec2 = importlib.util.spec_from_file_location("pr", HERE / "_putraw.py")
pr = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(pr)


def main(argv):
    fx = argv[0]
    d = HERE / "fx" / fx
    meta = (d / "meta.txt").read_text(encoding="utf-8").split()
    m, K, n, D, bx, by = (int(meta[i]) for i in range(6))
    r = float(meta[6])
    dtype = meta[7]
    dt = np.float16 if dtype == "fp16" else np.float32
    x = np.fromfile(d / "x.bin", dtype=dt).reshape(n, D)
    y = np.fromfile(d / "y.bin", dtype=dt).reshape(m, D)
    px = np.fromfile(d / "ptrx.bin", dtype=np.int64)
    py = np.fromfile(d / "ptry.bin", dtype=np.int64)

    ob = d / "_out.bin"
    if "--pull" in argv or not ob.exists():
        _devlab.get("%s/rep_%s_v574/1.bin" % (ab2.REM, fx), str(ob))
    got = np.fromfile(ob, dtype=np.int64)
    want = np.fromfile(d / "ref.bin", dtype=np.int64)
    print("== %s  m=%d K=%d n=%d D=%d bx=%d by=%d r=%g %s | OUTBIN %d elems"
          % (fx, m, K, n, D, bx, by, r, dtype, got.size))
    bad = np.nonzero(got != want)[0]
    print("原始格 wrap-attrlocal-global-scan: 错 %d/%d = %.4f" % (bad.size, want.size, bad.size / want.size))

    ref = pr.load_ref() if hasattr(pr, "load_ref") else None
    spec3 = importlib.util.spec_from_file_location("radius_ref", HERE.parents[1] / "tools" / "radius_ref.py")
    rr = importlib.util.module_from_spec(spec3)
    spec3.loader.exec_module(rr)
    case = rr._mk_case(x, y, r, K, px, py, ignore_same=False,
                       dtype="f16" if dtype == "fp16" else "f32")

    hit = []
    for c in rr.MATRIX:
        try:
            g = np.asarray(rr.golden(case, c), dtype=np.int64).reshape(-1)
        except Exception as e:      # noqa: BLE001
            print("   格 %-34s 抛错 %s" % (c["name"], str(e)[:40]))
            continue
        same = np.array_equal(g, got)
        nd = int(np.sum(g != got))
        if same:
            hit.append(c["name"])
        print("   格 %-34s 与 OUTBIN 差 %5d 元素 (%.4f)%s"
              % (c["name"], nd, nd / float(g.size), "   <== 完全相同" if same else ""))
    print("== 与 OUTBIN 逐字节相同的格：%s" % (hit or "无"))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
