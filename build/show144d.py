import io
L = io.open("ops/radius/v144-padprobe/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(215, 262):
    if n < len(L): print(n+1, L[n].rstrip()[:112])
