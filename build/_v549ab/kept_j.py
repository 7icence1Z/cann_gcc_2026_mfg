# -*- coding: utf-8 -*-
"""基线写的 j 落在哪一段？—— 统计 kept j 的最大值/直方图，验证「只扫了前 n/4」。"""
import numpy as np
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main():
    name, m, K = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    got = np.frombuffer((HERE / ("out_" + name)).read_bytes(), np.int64).reshape(2, m * K)
    j = np.sort(got[1][got[1] != -1])
    print("kept %d slots; j min=%d max=%d" % (j.size, j.min(), j.max()))
    print("前 20 个 j:", j[:20].tolist())
    print("后 10 个 j:", j[-10:].tolist())
    for bound in (256, 512, 1024, 2048, 3072, 4096):
        print("  j < %5d : %d" % (bound, int((j < bound).sum())))
    print("行0 与 j 对应关系抽查：", got[0][:6].tolist(), "/", got[1][:6].tolist())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
