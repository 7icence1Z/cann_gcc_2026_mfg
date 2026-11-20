import io
for d in ["v125-closedglobal", "v134-closedlocal"]:
    p = "ops/radius/%s/op_host/radius.cpp" % d
    L = io.open(p, encoding="utf-8").read().splitlines()
    print("=====", d)
    for n, l in enumerate(L, 1):
        if "seg" in l or "ignSame" in l:
            print(f"{n}: {l.strip()[:110]}")
    k = "ops/radius/%s/op_kernel/radius.cpp" % d
    K = io.open(k, encoding="utf-8").read().splitlines()
    print("--- kernel window ---")
    for n in range(214, 232):
        print(f"{n+1}: {K[n].strip()[:110]}")
