import io
for d in ["v125-closedglobal", "v134-closedlocal", "v84-suffixwin"]:
    K = io.open("ops/radius/%s/op_kernel/radius.cpp" % d, encoding="utf-8").read().splitlines()
    print("=====", d)
    for n in range(262, min(len(K), 285)):
        print(f"{n+1}: {K[n].strip()[:120]}")
