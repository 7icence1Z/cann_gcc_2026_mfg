# -*- coding: utf-8 -*-
"""v511 -> v530 的均分落差按格拆开（用与 _night9_means.py 相同的 tbest）。"""
import math

TB = [5.600, 4.640, 35.377, 103.879, 74.778, 58.321, 5.947, 4.947]
A = [18.547, 15.800, 71.146, 1332.853, 928.517, 421.570, 13.323, 12.603]  # v511
B = [18.713, 14.577, 72.162, 1357.421, 940.694, 453.251, 14.343, 13.307]  # v530
C = [22.837, 17.793, 71.851, 1332.373, 929.728, 454.029, 17.257, 13.033]  # v528


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


print("cell  v511    v530    dScore(=delta/8)   v528    dScore")
tot = 0.0
tot528 = 0.0
for i in range(8):
    d = (sc(B[i], TB[i]) - sc(A[i], TB[i])) / 8.0
    d528 = (sc(C[i], TB[i]) - sc(A[i], TB[i])) / 8.0
    tot += d
    tot528 += d528
    print("c%d  %8.3f %8.3f  %+7.4f        %8.3f %+7.4f" % (i + 1, A[i], B[i], d, C[i], d528))
print("total v530 = %+.4f   (mean %.4f -> %.4f)" % (tot, sum(sc(A[i], TB[i]) for i in range(8)) / 8, sum(sc(B[i], TB[i]) for i in range(8)) / 8))
print("total v528 = %+.4f" % tot528)
print("c6 absolute tax: v528 %+0.3f us, v530 %+0.3f us" % (C[5] - A[5], B[5] - A[5]))
# 32 us 落在各格时的相对涨幅
for i in range(8):
    print("  32us on c%d (t=%.1f) = +%.0f%%" % (i + 1, A[i], 32.0 / A[i] * 100))
