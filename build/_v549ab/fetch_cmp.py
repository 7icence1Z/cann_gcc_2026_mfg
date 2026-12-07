# -*- coding: utf-8 -*-
"""取远端 OUTBIN 回来，与 fixture 的 ref.bin 逐槽比对，看清基线到底写了什么。"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab"
HERE = pathlib.Path(__file__).resolve().parent


def fetch(name, dst):
    local = HERE / dst
    _devlab.get("%s/%s" % (REM, name), str(local))
    print("fetched %s -> %s (%d B)" % (name, dst, local.stat().st_size))
    return local


def main():
    got = fetch(sys.argv[1], "out_" + sys.argv[1])
    ref = (HERE / "fxB/ref.bin").read_bytes()
    g = got.read_bytes()
    m, K = 75, 32
    import numpy as np
    a = np.frombuffer(g, np.int64)
    b = np.frombuffer(ref, np.int64)
    print("len got=%d ref=%d" % (a.size, b.size))
    neq = np.nonzero(a != b)[0]
    print("mismatch %d/%d" % (neq.size, a.size))
    # 每查询填充计数（row0 里 != -1 的槽）
    filled = (a[:m * K].reshape(m, K) != -1).sum(axis=1)
    print("filled per query: min=%d max=%d mean=%.1f  ref filled=%d"
          % (filled.min(), filled.max(), filled.mean(), (b[:m * K].reshape(m, K) != -1).sum()))
    print("第一个查询 got row0[:12] =", a[:12].tolist())
    print("第一个查询 ref row0[:12] =", b[:12].tolist())
    print("第一个查询 got row1[:12] =", a[m * K:m * K + 12].tolist())
    print("第一个查询 ref row1[:12] =", b[m * K:m * K + 12].tolist())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
