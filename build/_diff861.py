# -*- coding: utf-8 -*-
"""v848 vs v861 差异块清单（只报块边界与净行数，不贴全文）。"""
import difflib
import pathlib

a = pathlib.Path("ops/radius/v848-clamp-gridpair/op_kernel/radius.cpp").read_text(
    encoding="utf-8", errors="replace").split("\n")
b = pathlib.Path("ops/radius/v861-qtile/op_kernel/radius.cpp").read_text(
    encoding="utf-8", errors="replace").split("\n")
print("a lines", len(a), "b lines", len(b))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    n += 1
    print("--- hunk %d: %s  aL%d-%d  bL%d-%d  net %+d" %
          (n, tag, i1 + 1, i2, j1 + 1, j2, (j2 - j1) - (i2 - i1)))
    for k in range(i1, min(i2, i1 + 3)):
        print("      -A%d %s" % (k + 1, a[k].rstrip()[:120]))
    for k in range(j1, min(j2, j1 + 6)):
        print("      +B%d %s" % (k + 1, b[k].rstrip()[:120]))
print("hunks", n)
