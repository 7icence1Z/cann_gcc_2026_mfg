import io
for d in ["v151-closedby", "v125-closedglobal", "v134-closedlocal", "v115-suffixlocal"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    L = io.open(p, encoding="utf-8").read().splitlines()
    print("==", d)
    for n, l in enumerate(L):
        t = l.strip()
        if t.startswith("xb =") or t.startswith("xe =") or "xb =" in t and "int64_t" in t or t.startswith("const int64_t xb"):
            print("  ", n+1, t[:110])
