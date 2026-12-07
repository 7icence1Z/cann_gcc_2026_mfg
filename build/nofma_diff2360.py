# -*- coding: utf-8 -*-
"""v2360-uspipe vs v2335-us4-fma 的完整行 diff + 与 FMA hunk 的重叠检查（只读）。"""
import difflib
import io

A = "ops/radius/v2335-us4-fma/op_kernel/radius.cpp"
B = "ops/radius/v2360-uspipe/op_kernel/radius.cpp"
FMA_LO, FMA_HI = 2625, 2645   # v2335 的 FMA hunk


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


a, b = load(A), load(B)
print("v2335 lines=%d   v2360 lines=%d" % (len(a) - 1, len(b) - 1))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
touched = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    print("=" * 78)
    print("%s  v2335[%d:%d]  ->  v2360[%d:%d]" % (tag, i1 + 1, i2, j1 + 1, j2))
    for k in range(i1, i2):
        print("- %5d | %s" % (k + 1, a[k]))
    for k in range(j1, j2):
        print("+ %5d | %s" % (k + 1, b[k]))
    touched.append((i1 + 1, i2, j1 + 1, j2))

print("\n--- 重叠检查：FMA hunk（v2335 L%d-%d）---" % (FMA_LO, FMA_HI))
lo = min(t[0] for t in touched)
hi = max(t[1] for t in touched)
print("v2360 改动的 v2335 行覆盖范围 = L%d..L%d" % (lo, hi))
print("重叠 = %s" % ("是（危险）" if (lo <= FMA_HI and hi >= FMA_LO) else "否"))
