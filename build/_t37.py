import io, re
P = r"build\v2202_suite\_out\_tu_nhx_v2335-us4-fma.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("TU %d lines" % len(L))
for i, s in enumerate(L, 1):
    if re.search(r'get=|set=|"-get-|GET', s):
        print("%5d | %s" % (i, s.rstrip()[:176]))
