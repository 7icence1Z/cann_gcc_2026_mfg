import io, re
P = r"build\v2202_suite\_out\_tu_nhx_v2335-us4-fma.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i in range(6670, 6700):
    print("%5d | %s" % (i, L[i-1].rstrip()[:180]))
print("\n=== 反查计数变量 ===")
txt = "\n".join(L)
for m in re.finditer(r"fprintf\(stderr, \"STAT[^\n]*\n(?:[^\n]*\n)?", txt):
    print(m.group(0)[:600])
