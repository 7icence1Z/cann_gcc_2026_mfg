import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
# find call sites of the sort helpers + all Sort32/MrgSort occurrences, and qblk/pblk loops in main
pats = ["RadiusSort256(", "RadiusSortGP(", "Sort32(", "MrgSort<", "for (int32_t qb", "for (int32_t b", "qblk", "P5", "阶段", "stage"]
for i in range(4198, 5040):
    s = L[i-1]
    t = s.strip()
    if any(p in s for p in pats):
        print("%5d %s" % (i, t[:170]))
