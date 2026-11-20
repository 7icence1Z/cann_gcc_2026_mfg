# -*- coding: utf-8 -*-
"""One-off: run the *real kernels* v115 and v195 on the same 12 IO cases and
diff their outputs element by element.

Rationale: the S6 matrix cannot answer "v195 == v115?" because no cell is exact
for either kernel's by>1 path; the hostsim --all stdout is also useless for it
(every FAIL line prints `got 0 want -1` = row0 only, so identical text proves
nothing).  Direct kernel-vs-kernel comparison is the only honest test.
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cell_diff  # noqa: E402
import numpy as np  # noqa: E402
import ref_api  # noqa: E402

KERNELS = [("v115", "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"),
           ("v195", "ops/radius/v195-nearestk/op_kernel/radius.cpp")]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def main():
    os.makedirs(os.path.join(ROOT, "build", "cell_diff"), exist_ok=True)
    cases = []
    for i, kw in enumerate(cell_diff.PLAN):
        case = ref_api.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(ROOT, "build", "cell_diff", "case%02d.txt" % i)
        ref_api.dump_case(case, cp)
        cases.append((i, kw, cp))

    outs = {}
    for tag, rel in KERNELS:
        kp = os.path.join(ROOT, rel)
        print("=== %s  md5=%s" % (tag, md5(kp)))
        if not cell_diff.build_once(kp, cases[0][2]):
            print("build failed for", tag)
            return 2
        odir = os.path.join(ROOT, "build", "_io_" + tag)
        os.makedirs(odir, exist_ok=True)
        row = []
        for i, kw, cp in cases:
            op = os.path.join(odir, "out%02d.txt" % i)
            if not cell_diff.run_case(cp, op):
                print("run failed", tag, i)
                return 2
            row.append(ref_api.load_out(op))
        outs[tag] = row

    print("\n用例  v195-vs-v115 逐元素不同数   (bp: by>1 且 K<=N 且 r>0)")
    tot = 0
    for (i, kw, _cp), a, b in zip(cases, outs["v115"], outs["v195"]):
        if a.shape != b.shape:
            n = -1
        else:
            n = int((a != b).sum())
        tot += max(n, 0)
        dense = (kw.get("by", kw["bx"]) > 1 and kw["k"] <= kw["n"]
                 and kw["r"] > 0)
        print("case%02d bx=%d by=%d D=%d k=%d n=%d m=%d r=%g %s -> %s"
              % (i, kw["bx"], kw.get("by", kw["bx"]), kw["d"], kw["k"],
                 kw["n"], kw["m"], kw["r"],
                 "DENSE" if dense else "     ", "SHAPE" if n < 0 else n))
    print("TOTAL =", tot)
    return 0 if tot == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
