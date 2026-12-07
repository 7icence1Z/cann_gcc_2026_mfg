# -*- coding: utf-8 -*-
import io
L = io.open(r"build\nhxprobe.py", encoding="utf-8", newline="").read().split("\n")
print("total lines", len(L))
for i in range(1, 110):
    print("%4d | %s" % (i, L[i-1].rstrip()[:180]))
