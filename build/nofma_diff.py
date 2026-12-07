# -*- coding: utf-8 -*-
"""Show the full line diff between v2335 kernel and v2323 kernel (read-only)."""
import difflib, io, sys

A = r"ops\radius\v2323-v2202-best\op_kernel\radius.cpp"
B = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


a, b = load(A), load(B)
print("v2323 lines=%d  v2335 lines=%d" % (len(a), len(b)))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    print("=" * 78)
    print("%s  v2323[%d:%d]  ->  v2335[%d:%d]" % (tag, i1 + 1, i2, j1 + 1, j2))
    for k in range(i1, i2):
        print("- %5d | %s" % (k + 1, a[k]))
    for k in range(j1, j2):
        print("+ %5d | %s" % (k + 1, b[k]))
