# -*- coding: utf-8 -*-
import io, sys
sys.path.insert(0, r"build\v2202_suite")
import run_suite as RS

B = RS.SHIMBASE.split("\n")
def show(name, lines, lo, hi):
    print("---- %s %d-%d" % (name, lo, hi))
    for i in range(lo, hi + 1):
        print("%4d | %s" % (i, lines[i-1].rstrip()[:190]))

show("BASE", B, 158, 196)
show("BASE", B, 226, 240)
show("BASE", B, 330, 345)
show("BASE", B, 386, 400)
show("BASE", B, 405, 415)
show("BASE", B, 465, 475)

T = RS.SHIMTXT.split("\n")
for c in (90, 121, 159, 202):
    show("TXT", T, max(1, c-7), c+2)
