# -*- coding: utf-8 -*-
"""主控自查：v195 修成单变量后，两个分支是否各自精确等于一格。

  by > 1 的用例  ⟹ 必须逐元素 == suffix-attrlocal-global-dist  （只换了"选哪 K 个"）
  by == 1 的用例 ⟹ 必须逐元素 == suffix-attrlocal-global-scan  （老路，用例 1 靠它）

两个都 0 才说明：窗/剔除/坐标系全都没动，唯一变量是 K 的选择准则 ⟹ 真机读数可归因。
任何一个不为 0 ⟹ 不许发炮。
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cell_diff  # noqa: E402
import ref_api  # noqa: E402

KP = os.path.join(ROOT, "ops/radius/v195-nearestk/op_kernel/radius.cpp")
CELL_DIST = "suffix-attrlocal-global-dist"
CELL_SCAN = "suffix-attrlocal-global-scan"


def main():
    print("kernel md5 = %s" % hashlib.md5(open(KP, "rb").read()).hexdigest())
    os.makedirs(os.path.join(ROOT, "build", "cell_diff"), exist_ok=True)
    cases = []
    for i, kw in enumerate(cell_diff.PLAN):
        case = ref_api.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(ROOT, "build", "cell_diff", "case%02d.txt" % i)
        ref_api.dump_case(case, cp)
        cases.append((i, kw, cp))

    if not cell_diff.build_once(KP, cases[0][2]):
        print("BUILD FAILED")
        return 2
    odir = os.path.join(ROOT, "build", "_io_v195fix")
    os.makedirs(odir, exist_ok=True)

    print("\ncase  bx by D k   n  m  r     cell                     diff")
    bad = 0
    for i, kw, cp in cases:
        op = os.path.join(odir, "out%02d.txt" % i)
        if not cell_diff.run_case(cp, op):
            print("RUN FAILED case%02d" % i)
            return 2
        got = ref_api.load_out(op)
        by = kw.get("by", kw["bx"])
        cell = CELL_DIST if by > 1 else CELL_SCAN
        want = ref_api.golden(ref_api.gen_case(seed=9000 + i, **kw), cell)
        d = -1 if got.shape != want.shape else int((got != want).sum())
        if d != 0:
            bad += 1
        print("case%02d %2d %2d %d %2d %4d %2d %4g  %-24s %s"
              % (i, kw["bx"], by, kw["d"], kw["k"], kw["n"], kw["m"],
                 kw["r"], cell, "SHAPE" if d < 0 else d))
    print("\n%s（%d 个用例不吻合）"
          % ("全部逐元素相等 ✓" if bad == 0 else "有分支不吻合 ✗", bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
