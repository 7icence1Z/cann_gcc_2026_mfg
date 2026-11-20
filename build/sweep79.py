import io
L = io.open("ops/radius/v125-closedglobal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(252, 292):
    if n < len(L): print(n+1, L[n].rstrip()[:110])
