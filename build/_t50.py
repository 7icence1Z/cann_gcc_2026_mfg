# -*- coding: utf-8 -*-
import io, re, sys
sys.path.insert(0, r"build\v2202_suite")
import run_suite as RS
for nm, txt in (("SHIMBASE", RS.SHIMBASE), ("SHIMTXT", RS.SHIMTXT)):
    print("=" * 20, nm, len(txt), "B")
    for i, ln in enumerate(txt.split("\n"), 1):
        s = ln.rstrip()
        if "g_n_vec" in s or "g_n_dc" in s:
            print("%4d | %s" % (i, s[:170]))
print("=" * 20, "DECL", RS.DECL.count(chr(10)))
print(RS.DECL)
