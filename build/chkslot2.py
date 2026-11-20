import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(100, 132):
    print(n+1, L[n].rstrip()[:130])
