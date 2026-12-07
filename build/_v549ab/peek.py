# -*- coding: utf-8 -*-
"""多批（c2/c8）输出逐查询对照：把 OUTBIN 与 ref 的每查询槽位摊开看，判断 oracle 候选错在哪。

    python -X utf8 -B build/_v549ab/peek.py out_v545_c2n1024.bin c2n1024 [前几查询]
"""
import numpy as np
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main():
    name, fx = sys.argv[1], sys.argv[2]
    show = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    meta = (HERE / "fx" / fx / "meta.txt").read_text().split()
    m, K, n, D, bx, by = (int(meta[i]) for i in range(6))
    got = np.frombuffer((HERE / name).read_bytes(), np.int64).reshape(2, m * K)
    ref = np.frombuffer((HERE / "fx" / fx / "ref.bin").read_bytes(), np.int64).reshape(2, m * K)
    px = np.fromfile(str(HERE / "fx" / fx / "ptrx.bin"), np.int64)
    py = np.fromfile(str(HERE / "fx" / fx / "ptry.bin"), np.int64)
    print("meta m=%d K=%d n=%d D=%d bx=%d by=%d  px=%s py=%s" % (m, K, n, D, bx, by, px.tolist(), py.tolist()))
    print("总槽 %d  实写 %d  ref写 %d" % (got.size, int((got[1] != -1).sum()), int((ref[1] != -1).sum())))
    for i in range(show):
        g = got[:, i * K:(i + 1) * K]
        e = ref[:, i * K:(i + 1) * K]
        print(" q%-2d got row0=%s" % (i, g[0].tolist()[:8]))
        print("      got row1=%s" % (g[1].tolist()[:16]))
        print("      ref row0=%s" % (e[0].tolist()[:8]))
        print("      ref row1=%s" % (e[1].tolist()[:16]))
    # 每查询实写槽数
    cnt = np.array([int((got[1, i * K:(i + 1) * K] != -1).sum()) for i in range(m)])
    print("每查询实写槽数:", cnt.tolist())
    print("row0 取值集合:", sorted(set(got[0][got[0] != -1].tolist()))[:10], "… 共", len(set(got[0][got[0] != -1].tolist())))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
