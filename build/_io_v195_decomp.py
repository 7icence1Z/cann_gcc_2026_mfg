# -*- coding: utf-8 -*-
"""One-off: what IS v195's by>1 branch, cell-wise?

Compares the *saved* v195 kernel outputs (build/_io_v195/out*.txt) against
candidate cells, per case:
  A = suffix-attrlocal-global-dist    (the requested v195 hypothesis cell)
  B = suffix-attrlocal-global-scan    (v115's exact cell)
  C = full + attr(global j==i) + nearest-K + index-order emit  (my reading of
      RadiusScanQueryNear(i, 0, a.n, 0, ...))
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cell_diff  # noqa: E402
import numpy as np  # noqa: E402
import ref_api  # noqa: E402

C = dict(window="full", excl="attr", jframe="global", order="distidx",
         beyond="empty")

CELLS = [("A suffix-attrlocal-global-dist", "suffix-attrlocal-global-dist"),
         ("B suffix-attrlocal-global-scan", "suffix-attrlocal-global-scan"),
         ("C full-attr-global-distidx", C)]

print("case  bx by  k   n  m  r    %s" % "  ".join(n[:2] for n, _ in CELLS))
tot = {n: 0 for n, _ in CELLS}
for i, kw in enumerate(cell_diff.PLAN):
    case = ref_api.gen_case(seed=9000 + i, **kw)
    got = ref_api.load_out(os.path.join(ROOT, "build", "_io_v195",
                                        "out%02d.txt" % i))
    parts = []
    for nm, cell in CELLS:
        want = ref_api.golden(case, cell)
        d = -1 if got.shape != want.shape else int((got != want).sum())
        tot[nm] += max(d, 0)
        parts.append("%4d" % d)
    print("case%02d %2d %2d %3d %3d %2d %4g  %s"
          % (i, kw["bx"], kw.get("by", kw["bx"]), kw["k"], kw["n"], kw["m"],
             kw["r"], "  ".join(parts)))
print("\nTOTAL: " + "   ".join("%s=%d" % (n[:2], v) for n, v in tot.items()))
