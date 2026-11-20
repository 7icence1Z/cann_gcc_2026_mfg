import io
L = io.open("ops/radius/v134-closedlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(259, 282):
    if n < len(L): print(n+1, L[n].rstrip()[:104])
print("---- window block ----")
for n in range(214, 232):
    if n < len(L): print(n+1, L[n].rstrip()[:104])
