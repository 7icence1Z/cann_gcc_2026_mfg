# -*- coding: utf-8 -*-
import io
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for ln in (4198, 4219, 4264, 4910, 4926, 4927, 4928, 4929, 4930, 5004, 5005, 5006, 5007):
    print("%5d | %s" % (ln, L[ln-1][:150]))
