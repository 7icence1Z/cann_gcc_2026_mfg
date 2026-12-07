# -*- coding: utf-8 -*-
import io
K = io.open(r"ops\radius\v2345-veccost\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
tag = "v2345"
print("kernel 里 spin 命中：")
n = 0
for i, s in enumerate(K, 1):
    if "spin" in s:
        print("%5d | %s" % (i, s.rstrip()[:175]))
        n += 1
print("共 %d 行" % n)
print("\nradius_tiling.h：")
H = io.open(r"ops\radius\v2345-veccost\op_kernel\radius_tiling.h", encoding="utf-8", newline="").read()
print(H)
