import difflib
import io

A = r"ops/radius/v2335-us4-fma/op_kernel/radius.cpp"
B = r"ops/radius/v2366-c3cut/op_kernel/radius.cpp"

a = io.open(A, encoding="utf-8", newline="").read().split("\n")
b = io.open(B, encoding="utf-8", newline="").read().split("\n")
print("lines", len(a), "->", len(b))

sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    n += 1
    print("=" * 70)
    print("HUNK %d  %s  base[%d:%d] new[%d:%d]" % (n, tag, i1 + 1, i2, j1 + 1, j2))
    if tag in ("replace", "delete"):
        for k in range(max(i1, i2 - 14), i2):
            print("  - %6d %s" % (k + 1, a[k][:170]))
    if tag in ("replace", "insert"):
        for k in range(j1, min(j2, j1 + 14)):
            print("  + %6d %s" % (k + 1, b[k][:170]))
print("=" * 70)
print("TOTAL HUNKS", n)
