# -*- coding: utf-8 -*-
"""Serially re-verify (no concurrent jobs!): v195 kernel vs two semantic cells.

Reuses tools/cell_diff.py machinery but prints per-case diffs against BOTH
'suffix-attrlocal-global-scan'  (old path, first-K by scan order)
'suffix-attrlocal-global-dist'  (new path, K nearest by d2, emitted by index)
and also records the kernel md5 so the reading is attributable.
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cell_diff  # noqa: E402

KP = os.path.join(ROOT, "ops/radius/v195-nearestk/op_kernel/radius.cpp")
OUT = os.path.join(ROOT, "build", "audit195", "out")


def main():
    ref = cell_diff.load_ref()
    md5 = hashlib.md5(open(KP, "rb").read()).hexdigest()
    print("kernel = %s\nmd5    = %s" % (os.path.relpath(KP, ROOT), md5))
    os.makedirs(cell_diff.WORK, exist_ok=True)
    cases = []
    for i, kw in enumerate(cell_diff.PLAN[:12]):
        p = os.path.join(cell_diff.WORK, "case%02d.txt" % i)
        ref.dump_case(ref.gen_case(seed=9000 + i, **kw), p)
        cases.append((i, kw, p))
    if not cell_diff.build_once(KP, cases[0][2]):
        print("BUILD FAILED")
        return 2
    os.makedirs(OUT, exist_ok=True)
    print("\ncase  bx by k   n   m  r     scan  distidx  gate")
    tot = {"scan": 0, "distidx": 0}
    for i, kw, cp in cases:
        op = os.path.join(OUT, "out%02d.txt" % i)
        if not cell_diff.run_case(cp, op, 1):
            print("RUN FAILED case%02d" % i)
            return 2
        got = ref.load_out(op)
        row = {}
        for tag, name in (("scan", "suffix-attrlocal-global-scan"),
                          ("distidx", "suffix-attrlocal-global-dist")):
            want = ref.golden(ref.gen_case(seed=9000 + i, **kw), name)
            row[tag] = -1 if got.shape != want.shape else int((got != want).sum())
            tot[tag] += max(0, row[tag])
        print("case%02d %2d %2d %2d %4d %3d %4g  %5d  %6d   %s"
              % (i, kw["bx"], kw["by"], kw["k"], kw["n"], kw["m"], kw["r"],
                 row["scan"], row["distidx"],
                 "old(scan)" if row["scan"] == 0 else
                 ("new(distidx)" if row["distidx"] == 0 else "NEITHER")))
    print("\ntotals: scan=%d distidx=%d" % (tot["scan"], tot["distidx"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
