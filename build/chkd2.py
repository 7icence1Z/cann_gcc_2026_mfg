import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    t = ln.strip()
    if ("Half2Float" in t) or ("d2" in t and ("=" in t)) or ("FP16" in t and "template" in t):
        print(n+1, ln.rstrip()[:116])
