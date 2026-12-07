# -*- coding: utf-8 -*-
import io
p = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(p, encoding="utf-8", newline="").read().split("\n")
print("v2335 kernel %d 行" % len(L))
for i in range(4960, 5012):
    print("%5d | %s" % (i, L[i-1].rstrip()[:172]))
print("\n--- spOK / kW / haloG 全仓命中（只列关键字行）---")
for i, s in enumerate(L, 1):
    if "spOK = " in s or "kW =" in s or "haloG =" in s or "spCal =" in s:
        print("%5d | %s" % (i, s.rstrip()[:150]))
