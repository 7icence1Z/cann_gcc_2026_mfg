import io, re
P = r"build\v2202_suite\_out\_tu_nhx_v2335-us4-fma.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("=== g_n_get / g_n_set 的增减点 ===")
for i, s in enumerate(L, 1):
    if re.search(r"g_n_get|g_n_set", s):
        print("%5d | %s" % (i, s.rstrip()[:178]))
