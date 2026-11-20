import io
L = io.open("ops/radius/v148-pyslice/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(255, 280):
    if n < len(L): print(n+1, L[n].rstrip()[:110])
