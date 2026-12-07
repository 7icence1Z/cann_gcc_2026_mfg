# -*- coding: utf-8 -*-
import io
L = io.open(r"build\nhxprobe.py", encoding="utf-8", newline="").read().split("\n")
for i in range(109, len(L) + 1):
    print("%4d | %s" % (i, L[i-1].rstrip()[:180]))
print("=== real_shape_bn40 CASES + run")
L2 = io.open(r"build\real_shape_bn40.py", encoding="utf-8", newline="").read().split("\n")
for i in range(96, min(len(L2), 160) + 1):
    print("%4d | %s" % (i, L2[i-1].rstrip()[:180]))
