# -*- coding: utf-8 -*-
"""取回 OUTBIN，逐查询列出「基线写了什么 / 该写什么」，看漏掉的命中点长什么样。"""
import numpy as np
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab"
HERE = pathlib.Path(__file__).resolve().parent


def main():
    name, fx, m, K, D, r = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), float(sys.argv[6])
    local = HERE / ("out_" + name)
    _devlab.get("%s/%s" % (REM, name), str(local))
    got = np.frombuffer(local.read_bytes(), np.int64).reshape(2, m * K)
    ref = np.frombuffer((HERE / ("fx" + fx) / "ref.bin").read_bytes(), np.int64).reshape(2, m * K)
    x = np.fromfile(str(HERE / ("fx" + fx) / "x.bin"), np.float32).reshape(-1, D)
    y = np.fromfile(str(HERE / ("fx" + fx) / "y.bin"), np.float32).reshape(-1, D)
    r2 = r * r
    print("== %s : mismatch %d/%d" % (name, (got != ref).sum(), got.size))
    miss_tot = extra_tot = 0
    for i in range(m):
        g = got[1, i * K:(i + 1) * K]
        e = ref[1, i * K:(i + 1) * K]
        gj = [int(v) for v in g if v != -1]
        ej = [int(v) for v in e if v != -1]
        miss = [j for j in ej if j not in gj]
        extra = [j for j in gj if j not in ej]
        miss_tot += len(miss)
        extra_tot += len(extra)
        d = x.astype(np.float64) - y[i].astype(np.float64)
        a = (d * d).sum(axis=1)
        if miss or extra:
            print(" q%-3d 期望%d个 实得%d个  漏=%s  多=%s" % (i, len(ej), len(gj), miss, extra))
            for j in miss:
                print("      漏点 j=%-5d d2=%.8f  r2=%.8f  差=%.2e  j%%64=%d" % (j, a[j], r2, a[j] - r2, j % 64))
        if i >= 5:
            break
    print("前 6 查询：漏 %d 个 / 多 %d 个" % (miss_tot, extra_tot))
    print("全表：got 非空槽 %d   ref 非空槽 %d" % ((got[1] != -1).sum(), (ref[1] != -1).sum()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
