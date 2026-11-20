# -*- coding: utf-8 -*-
"""Dump greps of our v202 kernel and the ops-gnn python wrapper to a text file."""
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "solhunt", "raw", "greps.txt")

TARGETS = [
    (os.path.join(ROOT, "ops", "radius", "v202-faithful", "op_kernel", "radius.cpp"),
     r"xb|xe|seg|row1|row0|for \(|\<=|kept|ptr"),
    (os.path.join(ROOT, "build", "solhunt", "raw", "opsgnn_radius.py"),
     r"def |batch|ptr|max_num|sort|return|shape|label"),
]

lines = []
for path, pat in TARGETS:
    lines.append("===== " + path)
    L = io.open(path, encoding="utf-8").read().splitlines()
    lines.append("lines %d" % len(L))
    for i, l in enumerate(L, 1):
        if re.search(pat, l):
            lines.append("%4d %s" % (i, l[:160]))
io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
print("wrote", OUT, len(lines))
