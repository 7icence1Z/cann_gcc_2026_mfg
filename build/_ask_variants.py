# -*- coding: utf-8 -*-
"""为两问补期望输出：A2/A3（自剔除）/ B（by>bx，越界批）。"""
import sys

sys.path.insert(0, "tools")
import radius_ref as R

X = [[4, 0], [3, 0], [2, 0], [1, 0], [0, 0], [5, 0], [6, 0], [7, 0]]
Y = [[0, 0], [6, 0], [7, 0]]

CASES = [
    ("A2 ign=True  r=7   K=4", X, Y, 7.0, 4, [0, 5, 7, 8], [0, 1, 2, 3], True),
    ("A3 ign=True  r=4.5 K=5", X, Y, 4.5, 5, [0, 5, 7, 8], [0, 1, 2, 3], True),
    ("B  by=3>bx=2 r=7   K=4", X, Y, 7.0, 4, [0, 5, 8], [0, 1, 2, 3], False),
]
CELLS = [
    "closed-none-global-scan",
    "suffix-none-global-scan",
    "wrap-attrlocal-global-scan",
    "full-none-global-scan",
    "beyond-empty",
    "beyond-clamp-last",
]

for tag, x, y, r, k, px, py, ign in CASES:
    case = R._mk_case(x, y, r, k, px, py, ignore_same=ign, dtype="f32")
    m = len(y)
    print("== %s   (m=%d, K=%d, r=%g, ignore_same=%s, ptr_x=%s, ptr_y=%s)" % (tag, m, k, r, ign, px, py))
    for name in CELLS:
        try:
            out = R.golden(case, name)
        except Exception as e:  # noqa: BLE001
            print("   %-30s ERR %s" % (name, e))
            continue
        segs = []
        for q in range(m):
            segs.append(list(int(v) for v in out[1, q * k:(q + 1) * k]))
        print("   %-30s row0(q=每个查询首槽)=%s" % (name, [int(out[0, q * k]) for q in range(m)]))
        print("   %-30s row1=%s" % ("", segs))
    print()
