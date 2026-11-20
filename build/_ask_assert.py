# -*- coding: utf-8 -*-
"""核 ASK_2 里写死的每一格 row0/row1（含修正后的填充规则）。"""
import sys

sys.path.insert(0, "tools")
import radius_ref as R

X = [[4, 0], [3, 0], [2, 0], [1, 0], [0, 0], [5, 0], [6, 0], [7, 0]]
Y = [[0, 0], [6, 0], [7, 0]]

EXPECT = {
    "closed-none-global-scan": (
        [0, 0, 0, 0, 1, 1, -1, -1, 2, -1, -1, -1],
        [0, 1, 2, 3, 5, 6, -1, -1, 7, -1, -1, -1],
    ),
    "suffix-none-global-scan": (
        [0, 0, 0, 0, 1, 1, 1, -1, 2, -1, -1, -1],
        [0, 1, 2, 3, 5, 6, 7, -1, 7, -1, -1, -1],
    ),
    "wrap-attrlocal-global-scan": (
        [0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2],
        [0, 1, 2, 3, 5, 6, 7, 0, 7, 0, 1, 2],
    ),
    "full-none-global-scan": (
        [0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2],
        [0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 2, 3],
    ),
}

case = R._mk_case(X, Y, 7.0, 4, [0, 5, 7, 8], [0, 1, 2, 3], ignore_same=False, dtype="f32")
ok = True
sigs = {}
for name, (e0, e1) in EXPECT.items():
    out = R.golden(case, name)
    r0 = [int(v) for v in out[0]]
    r1 = [int(v) for v in out[1]]
    a, b = r0 == e0, r1 == e1
    ok = ok and a and b
    sigs.setdefault((tuple(r0), tuple(r1)), []).append(name)
    print("%-30s row0 %-5s row1 %s" % (name, "OK" if a else "BAD %s" % r0, "OK" if b else "BAD %s" % r1))
print("  四组两两不同 =", len(sigs) == 4, "(独立签名 %d / 4)" % len(sigs))

caseB = R._mk_case(X, Y, 7.0, 4, [0, 5, 8], [0, 1, 2, 3], ignore_same=False, dtype="f32")
for name, e0, e1 in (
    ("beyond-empty", [-1, -1, -1, -1], [-1, -1, -1, -1]),
    ("beyond-clamp-last", [2, 2, 2, -1], [5, 6, 7, -1]),
):
    out = R.golden(caseB, name)
    q2r0 = [int(v) for v in out[0, 8:12]]
    q2r1 = [int(v) for v in out[1, 8:12]]
    q1r0 = [int(v) for v in out[0, 4:8]]
    q1r1 = [int(v) for v in out[1, 4:8]]
    a = q2r0 == e0 and q2r1 == e1
    ok = ok and a
    print("%-30s q2=%s/%s %-5s | q1=%s/%s" % (name, q2r0, q2r1, "OK" if a else "BAD", q1r0, q1r1))

print()
print("ALL_ASSERTS:", "PASS" if ok else "FAIL")
