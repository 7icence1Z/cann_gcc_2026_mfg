# -*- coding: utf-8 -*-
import io
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for ln in range(5104, 5150):
    print("%5d | %s" % (ln, L[ln-1][:160]))
print("...")
for ln in range(5344, 5372):
    print("%5d | %s" % (ln, L[ln-1][:160]))
