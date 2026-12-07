# -*- coding: utf-8 -*-
import io
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i in range(5060, 5105):
    print("%5d | %s" % (i+1, L[i].rstrip()[:165]))
