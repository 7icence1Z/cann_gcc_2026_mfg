import io
L = io.open("ops/radius/v134-closedlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(216, 229):
    print(n+1, repr(L[n]))
