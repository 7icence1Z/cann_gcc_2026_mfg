import io, os, re
P = "ops/radius/v169-fullscan/op_kernel/radius.cpp"
L = io.open(P, encoding="utf-8").read().splitlines()
print("== v169-fullscan %d 行 ==" % len(L))
for i, l in enumerate(L, 1):
    t = l.strip()
    if re.search(r"ignSame|args_\.seg|int64_t xb|int64_t xe|xe =|xb =|yb =", t) and not t.startswith("//"):
        print("%4d %s" % (i, t[:130]))
print()
print("== v115 210..250 ==")
L2 = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for i in range(209, 250):
    if i < len(L2): print("%4d %s" % (i + 1, L2[i].rstrip()))
