import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    t = ln.strip()
    if "slot" in t and ("=" in t) and "o0" not in t and "o1" not in t:
        print(n+1, ln.rstrip()[:120])
