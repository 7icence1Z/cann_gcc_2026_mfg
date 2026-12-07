# -*- coding: utf-8 -*-
import io
L = io.open(r"build\v2202_suite\run_suite.py", encoding="utf-8", newline="").read().split("\n")
for i in range(505, 585):
    print("%5d | %s" % (i+1, L[i].rstrip()[:170]))
