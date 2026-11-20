import io
L = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(116, 187):
    print(f"{n}: {L[n-1][:145]}")
